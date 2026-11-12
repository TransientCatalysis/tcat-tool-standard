"""Check that an actual installed command obeys the tool contract.

    tcat-conform tcat-fit
    tcat-conform my-custom-fitter --as tcat-fit
    tcat-conform ./target/release/prbs-fit --as tcat-fit --json

This is the analysis hub's counterpart to ``tcat-validate``: the data hub answers
"is this a valid dataset?" by reading a document, and this answers "does this
command obey the contract?" by *running it*.

Deliberately black-box. It invokes the command as a subprocess and inspects
behaviour only -- exit codes, what lands on stdout versus stderr, whether two
identical calls agree. It knows nothing about the language, the framework, or
whether the SDK was used, because the contract is behavioural and a Rust binary
that prints one artifact id conforms exactly as well as a Python one.

The checks are ordered so the cheapest and most diagnostic run first. A command
that cannot answer ``--version`` will fail everything else too, and saying so in
one line is more useful than fifteen cascading failures.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from tcat_data.ids import is_valid_artifact_id

from .declare import (CONTRACT_VERSION, DeclarationError, is_utility, tool, tools,
                      validate_declaration)

#: Long enough for a real tool to start up and compute an id; short enough that a
#: command waiting on stdin fails fast rather than hanging a CI job.
TIMEOUT_S = 60


@dataclass
class Check:
    """One contract rule, and whether the command obeys it."""

    rule: str
    passed: bool
    required: bool = True
    detail: str = ""

    @property
    def symbol(self) -> str:
        if self.passed:
            return "PASS"
        return "FAIL" if self.required else "warn"


@dataclass
class Report:
    command: str
    declared_as: str
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.passed for c in self.checks if c.required)

    def add(self, rule: str, passed: bool, detail: str = "", *, required: bool = True) -> None:
        self.checks.append(Check(rule, passed, required, detail))

    def render(self) -> str:
        head = (
            f"{'CONFORMS' if self.ok else 'DOES NOT CONFORM'}  {self.command}"
            f"  (contract {CONTRACT_VERSION}, declared as {self.declared_as})"
        )
        lines = [head]
        for c in self.checks:
            lines.append(f"  {c.symbol}  {c.rule}")
            if c.detail and not c.passed:
                for line in c.detail.strip().splitlines():
                    lines.append(f"          {line}")
        failed = [c for c in self.checks if c.required and not c.passed]
        lines.append(
            f"  {len(self.checks) - len(failed)}/{len(self.checks)} checks passed"
            + (f", {len(failed)} required failure(s)" if failed else "")
        )
        return "\n".join(lines)


def _run(argv: Sequence[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """Invoke the command with stdin CLOSED.

    Closing stdin rather than inheriting it is deliberate: a tool that reads stdin
    when it was not asked to will hang here, which is exactly the bug this should
    catch. Inheriting a terminal would hide it.
    """
    return subprocess.run(
        list(argv),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S,
        env={**os.environ, **(env or {})},
        check=False,
    )


def _synthetic_inputs(declaration: dict[str, Any], n: int) -> list[str]:
    """Well-formed artifact ids for dry-run checks.

    They name nothing, which is fine: ``--dry-run`` computes an id from its inputs
    without fetching them, and a tool that tries to fetch during a dry run has
    already broken the property that makes pipelines plannable.
    """
    roles = declaration.get("inputs", {}).get("roles", [])
    ids = []
    for i in range(n):
        role = roles[i]["role"] if i < len(roles) else f"input{i}"
        slug = re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-") or f"input{i}"
        ids.append(f"synth-{slug}-2026-01-01-{'abcdef'[i % 6] * 6}")
    return ids


def _path_roles(declaration: dict[str, Any]) -> bool:
    return any(r.get("accepts") == "path" for r in declaration.get("inputs", {}).get("roles", []))


def _write_fixture(fixture: dict[str, Any], directory: Path) -> None:
    """Write a declaration's inline fixture files under ``directory``."""
    for rel, content in (fixture.get("files") or {}).items():
        target = (directory / rel).resolve()
        if directory.resolve() not in target.parents:
            raise ValueError(f"conformance.fixture.files: {rel!r} escapes the fixture directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            target.write_text(content, encoding="utf-8")
        else:
            target.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")


def _dry_run_argv(command: str, declaration: dict[str, Any], store: Path,
                  fixture_dir: Path | None = None) -> list[str] | None:
    """Assemble a dry-run invocation, or None if the tool needs a path input and
    neither its declaration nor the caller supplies a fixture for it."""
    fixture = (declaration.get("conformance") or {}).get("fixture")
    if _path_roles(declaration) and (fixture is None or fixture_dir is None):
        return None
    roles = declaration.get("inputs", {}).get("roles", [])
    n = declaration.get("inputs", {}).get("min", 0)
    n_ids = sum(1 for r in roles[:n] if r.get("accepts") != "path") if roles else n
    argv = [command, "--dry-run", "--store", str(store)]
    for aid in _synthetic_inputs(declaration, n_ids):
        argv += ["--in", aid]
    if fixture is not None and fixture_dir is not None:
        argv += [a.replace("{fixture}", str(fixture_dir)) for a in fixture["argv"]]
    return argv


#: Parameter types the checker can probe with a value of its own choosing.
PROBEABLE_TYPES = ("string", "integer", "number", "enum", "boolean")


def _refused_by_name(run: subprocess.CompletedProcess, name: str) -> bool:
    """A non-zero exit whose message names the parameter: a legitimate refusal.

    A tool may refuse a value it does not implement (an unimplemented solver), or
    a key it derives itself (a manifest's own checksum); what it must not do is
    accept the value and ignore it, or refuse without saying which field."""
    return run.returncode != 0 and name in (run.stderr + run.stdout)


def conform(command: str, declared_as: str | None = None,
            declaration: dict[str, Any] | None = None,
            fixture_dir: str | Path | None = None) -> Report:
    """Run the conformance suite against ``command``.

    ``declaration``: a LOCAL declaration, for a tool the hub does not declare --
    a spoke outside the collaboration, in another domain, that uses the contract
    without connecting to the hub. It is held to the hub's tool schema, and it may
    not borrow a hub tool's name: two interfaces under one name is the collision a
    declaration exists to prevent.

    ``fixture_dir``: a directory holding the files a path-input tool's
    ``conformance.fixture.argv`` names, for a fixture the declaration does not
    carry inline.
    """
    if declaration is not None:
        name = declaration.get("name") or declared_as or Path(command).name
        report = Report(command=command, declared_as=name)
        problems = validate_declaration(declaration)
        report.add("the local declaration is valid against the hub's tool schema",
                   not problems, "; ".join(problems[:5]))
        if name in tools():
            report.add("the local declaration does not claim a hub tool's name", False,
                       f"{name!r} is declared by the hub; a local tool takes its own name "
                       "(or check it --as the hub declaration it implements)")
        if not report.ok:
            return report
    else:
        name = declared_as or Path(command).name
        try:
            declaration = tool(name)
        except DeclarationError as exc:
            report = Report(command=command, declared_as=name)
            report.add("a declaration exists for this tool", False, str(exc))
            return report

    report = Report(command=command, declared_as=name)

    # -- 0. it exists -----------------------------------------------------
    resolved = shutil.which(command) or (command if Path(command).is_file() else None)
    report.add(
        "command is on PATH or is an executable file",
        resolved is not None,
        f"{command!r} not found. Install the implementing spoke first.",
    )
    if resolved is None:
        return report

    if is_utility(declaration):
        return _conform_utility(command, declaration, report)

    # -- 1. --version and --help ------------------------------------------
    version = _run([command, "--version"])
    report.add(
        "--version exits 0 and prints something",
        version.returncode == 0 and bool(version.stdout.strip() or version.stderr.strip()),
        f"exit {version.returncode}; stdout {version.stdout!r}",
    )
    # Contract 0.2.0: identity is <version>+<digest8>, and --version is where a
    # caller (or a campaign pinning its tools) reads it. Checked black-box, so a
    # Rust or MATLAB tool conforms by printing the same shape.
    printed = (version.stdout + version.stderr)
    report.add(
        "--version prints the identity as <semver>+<8 hex>",
        bool(re.search(r"\b\d+\.\d+\.\d+\+[0-9a-f]{8}\b", printed)),
        f"expected e.g. `0.1.0+3b637ab5` in {printed.strip()!r}; the digest is what "
        "distinguishes this build's artifacts from the last one's",
    )

    help_out = _run([command, "--help"])
    report.add("--help exits 0", help_out.returncode == 0, f"exit {help_out.returncode}")
    help_text = help_out.stdout + help_out.stderr
    for flag in ("--dry-run", "--param", "--store"):
        report.add(
            f"--help documents {flag}",
            flag in help_text,
            f"{flag} absent from help output. An agent reads --help to learn the "
            f"interface; an undocumented flag is an unusable one.",
        )
    if declaration["inputs"]["max"] != 0:
        report.add("--help documents --in", "--in" in help_text, "")

    # -- 2. dry-run: the load-bearing behaviour ---------------------------
    with tempfile.TemporaryDirectory(prefix="tcat-conform-") as tmp:
        store = Path(tmp) / "store"
        fixture = (declaration.get("conformance") or {}).get("fixture")
        where: Path | None = None
        if fixture is not None:
            if fixture_dir is not None:
                where = Path(fixture_dir).resolve()
            elif fixture.get("files"):
                where = Path(tmp) / "fixture"
                where.mkdir()
                _write_fixture(fixture, where)
        argv = _dry_run_argv(command, declaration, store, where)

        if argv is None:
            report.add(
                "dry-run checked (skipped: tool takes a path input and no fixture)",
                True,
                required=False,
                detail="This tool sits at the raw boundary and needs a real file. Declare "
                       "`conformance.fixture` (inline files, or argv plus --fixture-dir) "
                       "so the dry-run, determinism and hashed-parameter checks run.",
            )
            return report

        first = _run(argv)
        report.add(
            "--dry-run exits 0",
            first.returncode == 0,
            f"exit {first.returncode}\nstderr: {first.stderr.strip()[:400]}",
        )
        if first.returncode != 0:
            return report

        stdout_lines = first.stdout.strip().splitlines()
        report.add(
            "stdout carries exactly one line",
            len(stdout_lines) == 1,
            f"got {len(stdout_lines)} line(s): {stdout_lines[:5]}\n"
            f"Everything human-facing belongs on stderr. One stray print breaks "
            f"every pipeline that captures this with $(...).",
        )
        artifact = stdout_lines[0].strip() if stdout_lines else ""
        report.add(
            "stdout is a well-formed artifact id",
            is_valid_artifact_id(artifact),
            f"got {artifact!r}; expected <tool>-<name>-<YYYY-MM-DD>-<hash>",
        )
        if is_valid_artifact_id(artifact):
            report.add(
                f"artifact id uses the declared prefix {declaration['prefix']!r}",
                artifact.split("-")[0] == declaration["prefix"],
                f"got prefix {artifact.split('-')[0]!r}. The prefix is what makes a "
                f"store listing and a shell pipeline readable.",
            )

        # -- 3. determinism ------------------------------------------------
        second = _run(argv)
        report.add(
            "--dry-run is deterministic",
            second.stdout.strip() == first.stdout.strip(),
            f"two identical calls returned {first.stdout.strip()!r} and "
            f"{second.stdout.strip()!r}. Without this, content addressing does not "
            f"hold and the cross-site cache never hits.",
        )

        # -- 4. dry-run writes nothing ------------------------------------
        wrote = list(store.rglob("provenance.json")) if store.exists() else []
        report.add(
            "--dry-run commits no artifact",
            not wrote,
            f"found {len(wrote)} provenance record(s). --dry-run must compute an id "
            f"and exit; that is what lets a pipeline be planned and staged before "
            f"anything expensive is scheduled.",
        )

        # -- 5. EVERY hashed parameter changes the id, or is refused by name --
        # Probing only the first one let a tool hash its first parameter and
        # ignore the rest; a declared-but-unhashed manifest passed that way.
        hashed = [p for p in declaration.get("parameters", []) if p["hashed"]]
        checkable = [p for p in hashed if p["type"] in PROBEABLE_TYPES]
        own = implementation_defaults(declaration, command)
        for param in checkable:
            if param["name"] in own:
                # The implementation's OWN default is what an unparameterised call
                # runs; probing it would read "same id" as "ignored".
                param = {**param, "default": own[param["name"]]}
            # An enum with no declared default may have an implementation default
            # that the tool canonicalises away -- passing it IS the unparameterised
            # call, the same computation and the same id. So each other option is
            # tried in turn, and only an enum none of whose values moves the id
            # (or is refused by name) fails.
            for value in _probe_values(param):
                probe = _run([*argv, "--param", f"{param['name']}={value}"])
                changed = probe.returncode == 0 and probe.stdout.strip() != first.stdout.strip()
                refused = _refused_by_name(probe, param["name"])
                if changed or refused:
                    break
            report.add(
                f"a changed hashed parameter changes the id ({param['name']})"
                + (" -- refused by name" if refused else ""),
                changed or refused,
                f"passing --param {param['name']}={value} produced "
                f"{probe.stdout.strip()!r} versus {first.stdout.strip()!r} (exit "
                f"{probe.returncode}; stderr {probe.stderr.strip()[-300:]!r}).\n"
                f"A parameter that affects the output but not the id makes the cache "
                f"serve a stale artifact under an id that looks correct -- silently, at "
                f"every institution. A refusal must name the parameter.",
            )
        unprobed = [p["name"] for p in hashed if p["type"] not in PROBEABLE_TYPES]
        if unprobed:
            report.add(
                f"hashed parameters of structured type not probed ({', '.join(unprobed)})",
                True,
                required=False,
            )
        if not hashed:
            report.add("hashed parameters checked (the declaration hashes none)", True,
                       required=False)

        # -- 6. a path where an id belongs is rejected ---------------------
        if declaration["inputs"]["min"] > 0 and not _path_roles(declaration):
            bad = _run([command, "--dry-run", "--store", str(store), "--in", "./some/file.csv"])
            report.add(
                "rejects a file path where an artifact id belongs",
                bad.returncode != 0,
                "exited 0 on './some/file.csv'. A path is meaningful on one machine "
                "and says nothing about what produced the bytes.",
            )

            missing = _run([command, "--dry-run", "--store", str(store)])
            report.add(
                "exits non-zero when a required input is missing",
                missing.returncode != 0,
                f"exited {missing.returncode} with no --in given, though the "
                f"declaration requires {declaration['inputs']['min']}.",
            )

        # -- 7. does not read stdin unless asked ---------------------------
        # _run closes stdin, so a tool that blocks on it has already timed out
        # above. This records the property explicitly.
        report.add(
            "does not block on stdin",
            True,
            required=False,
            detail="Every invocation above ran with stdin closed. A tool that reads "
                   "stdin unasked hangs in CI, cron, and any subprocess.",
        )

    return report


def implementation_defaults(declaration: dict[str, Any], command: str) -> dict[str, Any]:
    """The `defaults` of the implementation entry that names this command (its
    `conformance.command`, else its `spoke`), or {} when no entry matches."""
    name = Path(command).name
    for impl in declaration.get("implementations") or []:
        if (impl.get("conformance") or {}).get("command") == name or impl.get("spoke") == name:
            return dict(impl.get("defaults") or {})
    return {}


def _conform_utility(command: str, declaration: dict[str, Any], report: Report) -> Report:
    """The checks that apply to a NON-MINTING UTILITY (`utility: true`).

    It commits no artifact, so there is no id to print, no dry run to plan with and
    no hashed parameter to probe. What still applies is the command-line half of the
    contract: it answers --version and --help, it fails with a non-zero exit when
    given a bad flag or a path where an artifact id belongs, a failure prints
    nothing on stdout (a caller capturing stdout must never mistake an error for
    output), and it does not read stdin unasked."""
    version = _run([command, "--version"])
    report.add("--version exits 0 and prints something",
               version.returncode == 0 and bool(version.stdout.strip() or version.stderr.strip()),
               f"exit {version.returncode}; stdout {version.stdout!r}")
    help_out = _run([command, "--help"])
    report.add("--help exits 0", help_out.returncode == 0, f"exit {help_out.returncode}")
    help_text = help_out.stdout + help_out.stderr
    report.add("--help documents --store", "--store" in help_text,
               "--store absent from help output; a utility that reads the store must say how "
               "to point it at one.")
    bad_flag = _run([command, "--tcat-conform-no-such-flag"])
    report.add("an unknown flag exits non-zero with nothing on stdout",
               bad_flag.returncode != 0 and not bad_flag.stdout.strip(),
               f"exit {bad_flag.returncode}; stdout {bad_flag.stdout.strip()[:200]!r}")
    if declaration["inputs"]["max"] != 0:
        report.add("--help documents --in", "--in" in help_text, "")
        with tempfile.TemporaryDirectory(prefix="tcat-conform-") as tmp:
            bad = _run([command, "--store", str(Path(tmp) / "store"), "--in", "./some/file.csv"])
        report.add("rejects a file path where an artifact id belongs, with nothing on stdout",
                   bad.returncode != 0 and not bad.stdout.strip(),
                   f"exit {bad.returncode}; stdout {bad.stdout.strip()[:200]!r}. A path is "
                   "meaningful on one machine and says nothing about what produced the bytes.")
    report.add("artifact checks not applicable (a non-minting utility: no id, no dry run, "
               "no hashed parameter)", True, required=False)
    report.add("does not block on stdin", True, required=False,
               detail="Every invocation above ran with stdin closed.")
    return report


def _probe_values(param: dict[str, Any]) -> list[str]:
    """Values to probe in turn: every non-default option of an enum, otherwise one."""
    if param["type"] == "enum":
        from .declare import capability_values

        options = param.get("enum") or (
            capability_values(param["capability"]) if param.get("capability") else []
        )
        others = [o for o in options if o != param.get("default")]
        if others:
            return others
    return [_probe_value(param)]


def _probe_value(param: dict[str, Any]) -> str:
    """A value guaranteed to differ from the default, for the id-change check."""
    default = param.get("default")
    if param["type"] == "boolean":
        return "false" if default is True else "true"
    if param["type"] == "integer":
        return str((int(default) + 7) if isinstance(default, (int, float)) else 7)
    if param["type"] == "number":
        return str((float(default) * 3 + 1) if isinstance(default, (int, float)) else 0.5)
    if param["type"] == "enum":
        from .declare import capability_values

        options = param.get("enum") or (
            capability_values(param["capability"]) if param.get("capability") else []
        )
        for option in options:
            if option != default:
                return option
        return "unlikely-value"
    return "tcat-conform-probe" if default != "tcat-conform-probe" else "other"
