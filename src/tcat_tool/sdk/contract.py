"""The tool contract. Get this exactly right once; the rest is copying.

Every CLI in the analysis hub obeys it:

    tcat-<verb> [--in ARTIFACT_ID ...] [--param KEY=VALUE ...] [--dry-run]
                [--durable|--ephemeral]

Four properties, each with a reason:

**Inputs are artifact ids, never file paths.** A path is only meaningful on one
machine, and it carries no statement about what produced the bytes. An id is
meaningful everywhere and is a claim about provenance.

**stdout carries exactly one artifact id and nothing else.** That is what makes
``FIT=$(tcat-fit ...)`` work. Every human-facing word goes to stderr. A single
stray ``print`` in a solver breaks every pipeline downstream, which is why there
is a test asserting stdout purity rather than a comment asking people to be
careful.

**Pipe references, not payloads.** Stiff solver runs and fitting ensembles are
far too slow and too large for true Unix piping. Bytes live in the store; only
ids move through pipes.

**Caching is free and therefore load-bearing.** The id is a hash of inputs, tool
version, and parameters, so if it already exists in the store the tool prints it
and exits immediately. Agents can speculatively re-run whole pipelines and pay
only for what changed. This only works if the atomic-commit guarantee in
``store/local.py`` holds -- otherwise the cache eventually serves a truncated
result, silently.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from tcat_data.ids import parse_artifact_id

from . import provenance as prov
from .ids import artifact_id as compute_id
from .ids import short_name_from
from .store import ArtifactStore, LocalStore
from .store.local import payload_digest
from ..version import __version__


def same_computation(store: "ArtifactStore", aid: str) -> str | None:
    """The committed id that IS this computation, or None.

    The hash covers tool, version, ordered inputs, and canonical parameters;
    the date records only the day the work happened to run and is deliberately
    unhashed. Without this lookup the cache silently expires at midnight:
    every root artifact re-mints under the new date, every consumer's hash
    shifts with its input id strings, and an unchanged pipeline recomputes end
    to end -- observed as a 19-minute five-fit rerun that forked day-stamped
    duplicates of identical results.

    When identity-equal duplicates already exist (that rerun left some), the
    OLDEST is returned even over an exact string match: it is the id every
    downstream record already cites, so reruns converge back onto the
    canonical chain instead of propagating the fork. For the same reason a
    ``--force`` recompute is committed under THIS id, replacing it: committed
    under today's id instead, every later plain call would keep finding and
    serving the older, pre-force payload.
    """
    try:
        want = parse_artifact_id(aid)
    except ValueError:
        return None
    matches = []
    for existing in store.iter_ids(prefix=want.tool):
        try:
            got = parse_artifact_id(existing)
        except ValueError:
            continue
        if (got.name, got.short_hash) == (want.name, want.short_hash):
            matches.append(existing)
    # Identity-equal ids differ only in the date segment, so the string
    # minimum is the earliest mint.
    return min(matches) if matches else None


class ToolError(Exception):
    """A tool failed in a way the user can act on. Printed without a traceback."""


class CacheCollision(ToolError):
    """A cache hit whose provenance does not describe the planned computation.

    The store looks a hit up by (tool prefix, name, short hash), and the short
    hash is 24 bits: across a few thousand artifacts of one tool and name, two
    different computations sharing one is likely, not exotic. Serving the hit
    would return another computation's bytes under this computation's id with no
    error anywhere, so the hit's record is compared with the plan first and a
    mismatch is refused, naming the fields that differ.
    """


#: Environment variable a supervising process sets to record how autonomously a
#: run was started (the TRACE-AI scale, A0-A5). Recorded in provenance and NEVER
#: hashed: the same computation started by a person or by an agent is the same
#: computation and must mint the same id.
AUTONOMY_ENV = "TCAT_AUTONOMY_LEVEL"
AUTONOMY_LEVELS = ("A0", "A1", "A2", "A3", "A4", "A5")


def autonomy_level() -> str:
    """The autonomy level for this run: ``$TCAT_AUTONOMY_LEVEL``, else the default.

    Refused by name when set to anything outside A0-A5, rather than recorded:
    a record claiming an autonomy level the scale does not have cannot be
    audited against it.
    """
    raw = os.environ.get(AUTONOMY_ENV)
    if raw is None or raw.strip() == "":
        return prov.DEFAULT_AUTONOMY_LEVEL
    level = raw.strip().upper()
    if level not in AUTONOMY_LEVELS:
        raise ToolError(
            f"{AUTONOMY_ENV}={raw!r} is not an autonomy level; expected one of "
            f"{', '.join(AUTONOMY_LEVELS)} (unset means {prov.DEFAULT_AUTONOMY_LEVEL})"
        )
    return level


def _canonical_json(value: Any) -> str:
    from tcat_data.ids import _canonical

    return json.dumps(_canonical(value), sort_keys=True)


def hit_mismatches(record: Mapping[str, Any], *, tool_name: str, inputs: Sequence[str],
                   parameters: Mapping[str, Any], tool_version: str,
                   source_digest: str) -> list[str]:
    """The fields in which a cache hit's provenance differs from the plan.

    Empty means the hit IS this computation. Compared field by field, rather
    than by recomputing the hash, so the refusal can name what differs.
    """
    tool = record.get("tool") or {}
    problems = []
    if tool.get("name") != tool_name:
        problems.append(f"tool.name ({tool.get('name')!r} on the hit, {tool_name!r} planned)")
    if list(record.get("inputs") or []) != list(inputs):
        problems.append("inputs")
    try:
        same_parameters = (_canonical_json(record.get("parameters") or {})
                           == _canonical_json(dict(parameters)))
    except TypeError:
        same_parameters = False
    if not same_parameters:
        problems.append("parameters")
    if tool.get("version") != tool_version:
        problems.append(f"tool.version ({tool.get('version')!r} on the hit, "
                        f"{tool_version!r} planned)")
    digest = tool.get("source_digest")
    if digest is None:
        problems.append("tool.source_digest (absent on the hit)")
    elif digest != source_digest:
        problems.append(f"tool.source_digest ({digest[:8]} on the hit, "
                        f"{source_digest[:8]} planned)")
    return problems


def parse_param(text: str) -> tuple[str, Any]:
    """Parse one ``--param key=value``.

    Values are parsed as JSON when possible and left as strings otherwise, so::

        --param rtol=1e-8         -> 1e-08   (float)
        --param count=30          -> 30      (int)
        --param verbose=true      -> True    (bool)
        --param model=microkinetic -> "microkinetic"  (str)
        --param species='["CO"]'  -> ["CO"]  (list)

    The int/float distinction is real and affects the artifact hash: ``n=1`` and
    ``n=1.0`` produce different ids. That is documented in
    ``tcat_data.ids`` and is deliberate -- guessing that a caller meant them
    to be the same is how a cache starts returning the wrong artifact.
    """
    if "=" not in text:
        raise argparse.ArgumentTypeError(
            f"--param expects KEY=VALUE, got {text!r}"
        )
    key, _, raw = text.partition("=")
    key = key.strip()
    if not key:
        raise argparse.ArgumentTypeError(f"--param has an empty key: {text!r}")
    try:
        return key, json.loads(raw)
    except json.JSONDecodeError:
        return key, raw


@dataclass
class RunContext:
    """What a tool body gets. Everything it needs, nothing it should not touch."""

    artifact_id: str
    workdir: Path
    """Scratch directory to write the artifact's payload into. Committed
    atomically on success; discarded on failure."""

    inputs: list[str]
    parameters: dict[str, Any]
    durability: str
    store: ArtifactStore
    args: argparse.Namespace

    determinism: str | None = None
    """A run's own override of the tool's declared determinism (contract
    0.7.0, tcat-tool-standard#22 stage 2). A tool that measures its result to
    be machine-sensitive -- `tcat-fit`'s jitter probe finding another rank or
    another held set from a 1e-10 nudge -- sets `ctx.determinism = "stochastic"`
    and that run is recorded so, whatever the declaration says. None means the
    declaration stands."""

    def input_path(self, index: int = 0) -> Path:
        """Materialise the nth input, pulling it if the store supports that."""
        try:
            return Path(self.store.get(self.inputs[index]))
        except IndexError:
            raise ToolError(
                f"this tool needs at least {index + 1} input(s); got {len(self.inputs)}. "
                "Pass them with --in <artifact-id>."
            ) from None

    def log(self, message: str) -> None:
        """Progress, to stderr. Never stdout -- stdout is the artifact id."""
        print(message, file=sys.stderr)


@dataclass
class Tool:
    """Declarative description of one CLI.

    A tool declares what it consumes, what its id looks like, and what goes into
    the hash. The contract handles everything else -- argument parsing, the cache
    check, dry-run, atomic commit, provenance -- so a new tool is a short file and
    cannot get the contract subtly wrong in its own private way.
    """

    name: str
    """Executable name, e.g. ``tcat-fit``. Recorded in provenance and hashed."""

    prefix: str
    """Short id segment, e.g. ``fit``. Human-facing; carries no authority."""

    help: str

    run: Callable[[RunContext], None] | None = None
    """The body. Writes the payload into ``ctx.workdir``. None means a stub: the
    CLI, id computation, and --dry-run all work, but --dry-run is the only mode
    that succeeds."""

    min_inputs: int = 0
    max_inputs: int | None = None

    add_arguments: Callable[[argparse.ArgumentParser], None] | None = None
    """Tool-specific flags beyond the common contract."""

    hashed_parameters: Callable[[argparse.Namespace, dict[str, Any]], dict[str, Any]] | None = None
    """Map parsed args plus ``--param`` values to the dict that enters the hash.
    Defaults to the ``--param`` values alone. A tool with its own flags MUST fold
    them in here, or two different invocations will collide on one id."""

    artifact_name: Callable[[argparse.Namespace, list[str]], str] | None = None
    """The human-facing name segment. Defaults to the first input's name."""

    default_durability: str = "durable"

    stub_reason: str = ""
    """Why the body is missing, and what is needed to write it."""

    notes: str = ""
    """Recorded in provenance for every run of this tool."""

    spoke: str = ""
    """The repository implementing this tool. PART OF THE IDENTITY, not a label.

    Together with `version` it forms the `tool_version` that is hashed into every
    artifact id this tool mints. It has to be, for two reasons that were both
    live bugs until 2026-09-02:

    A declared tool may have SEVERAL implementations -- CONTRACT.md 10 says so
    and calls comparing them a legitimate experiment. With only the declared name
    and the hub's version in the hash, two spokes implementing `tcat-fit`
    produced the SAME id for the same inputs, and the store served one spoke's
    bytes for the other's computation.

    And a fix inside a spoke changed nothing the hash could see, so a warm store
    returned the pre-fix artifact under an id that looked correct. That is
    exactly fragile point 2's worst-available failure, and it is why the
    corrected CO-oxidation numbers only appeared against a FRESH store."""

    version: str = ""
    #: The tcat-* LIBRARY packages this tool imports (by import name, e.g.
    #: ``("tcat_kinetics",)``). Their installed source digests are folded into this
    #: tool's identity, so a fix in a library re-hashes every tool that lists it
    #: -- which is correct, their outputs changed -- and nothing else. Declared
    #: rather than discovered: a runtime import walk misses lazy imports and sees
    #: whatever else the process loaded. A spoke asserts declared >= measured in
    #: its own tests (``tcat_tool.sdk.identity.import_closure`` measures it).
    libraries: tuple[str, ...] = ()
    """The implementing package's own version, e.g. `tcat_fit.__version__`.

    NOT the hub's. Hashed via `tool_version`, so bumping it is what makes older
    artifacts stale instead of silently reused. If a change alters what this tool
    outputs, it needs a new version -- and `tcat-spoke fingerprint --check`
    enforces that mechanically rather than trusting anyone to remember."""

    epilog: str = ""

    known_parameters: Any = None
    """The ``--param`` keys this tool accepts, or None to accept any (the default).

    Opt-in. A collection of names, or the string ``"declaration"`` for every
    parameter the hub declaration of ``name`` lists
    (``tcat_tool.declare.parameter_names``). An unknown key is refused by name
    before the id is computed: accepted silently, a typo (``--param solvr=...``)
    enters the hash, mints a new id, and runs the default it meant to change."""

    determinism: str = "deterministic"
    """What one artifact id of this tool promises about its bytes (contract 0.7.0).

    `deterministic`: the same id implies the same content, so a store that
    receives one id with different bytes has found a defect and refuses it.
    `stochastic`: the same id means the same COMPUTATION; each output is one
    realization, told apart by `content_sha256`, and a collection keeps them
    side by side. An MCMC sampler or an unseeded multistart declares itself
    stochastic. Recorded in provenance; never part of the id."""

    # -- parser -----------------------------------------------------------

    def build_parser(self) -> argparse.ArgumentParser:
        p = argparse.ArgumentParser(
            prog=self.name,
            description=self.help,
            epilog=self.epilog or None,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        p.add_argument(
            "--in",
            dest="inputs",
            action="append",
            default=[],
            metavar="ARTIFACT_ID",
            help="input artifact id; repeatable. ORDER IS SIGNIFICANT -- it is part "
                 "of the hash, because input roles are positional. Pass '-' to read "
                 "ids from stdin (only when asked explicitly, so a non-interactive "
                 "run never blocks).",
        )
        p.add_argument(
            "--param",
            dest="params",
            action="append",
            default=[],
            type=parse_param,
            metavar="KEY=VALUE",
            help="parameter; repeatable. Parsed as JSON when possible, else a string.",
        )
        p.add_argument(
            "--dry-run",
            action="store_true",
            help="print the artifact id this call WOULD produce, then exit. Lets a "
                 "pipeline be planned and cache-checked before anything expensive "
                 "is scheduled.",
        )
        durability = p.add_mutually_exclusive_group()
        durability.add_argument(
            "--durable",
            dest="durability",
            action="store_const",
            const="durable",
            help="fitted parameters, processed datasets, calibrations: synced between sites",
        )
        durability.add_argument(
            "--ephemeral",
            dest="durability",
            action="store_const",
            const="ephemeral",
            help="checkpoints and intermediates: garbage-collectable, never synced",
        )
        p.set_defaults(durability=None)
        p.add_argument(
            "--store",
            default=None,
            metavar="DIR",
            help=f"artifact store root (default: $TCAT_STORE, else ~/.tcat/store)",
        )
        p.add_argument(
            "--force",
            action="store_true",
            help="recompute even on a cache hit, replacing the committed artifact. "
                 "Almost never right: an identical id means an identical computation. "
                 "Use it to test the tool, not to fix a wrong result -- a wrong result "
                 "means the hash is missing an input.",
        )
        # The SPOKE's version, not the hub's. `--version` on a spoke command that
        # reported the hub's number told you nothing about the code that would
        # run -- and it is now the number that decides whether your artifacts are
        # stale, so it is the one worth printing.
        p.add_argument(
            "--version", action="version",
            version=f"{self.name} {self.tool_version} ({self.spoke}"
                    + "".join(f"; {e['name']} {e['version']}+{e['digest'][:8]}"
                              for e in self.identity.libraries_record())
                    + f"; tcat-tool-standard {__version__})",
        )
        if self.add_arguments:
            self.add_arguments(p)
        return p

    # -- plumbing ---------------------------------------------------------

    def __post_init__(self) -> None:
        # Where this Tool is DEFINED, captured from the constructing frame. The
        # identity digest is taken over that module's package (or that file),
        # not over `run`: a stub (`run=None`) declared beside its implementation
        # must plan the same id the implementation mints, or `--dry-run` cannot
        # stage a pipeline. Dataclass-generated __init__ frames report "<string>";
        # skip those and this file to reach the caller.
        # Skip frames belonging to THIS module -- the dataclass-generated __init__
        # runs with this module's globals (its code object says "<string>"), so the
        # module name is the reliable test, and a `python -c` caller, whose
        # filename is also "<string>", is correctly kept.
        frame = sys._getframe(1)
        while frame is not None and frame.f_globals.get("__name__") == __name__:
            frame = frame.f_back
        if frame is not None:
            self.__dict__["_defined_in"] = (frame.f_globals.get("__name__", ""), frame.f_code.co_filename)
        # Required rather than defaulted, so that omitting them is impossible
        # rather than merely discouraged. A default here would silently restore
        # the collision and the stale-cache bug for any tool that forgot.
        if not self.spoke or not self.version:
            raise ValueError(
                f"{self.name}: a Tool must declare `spoke` and `version` -- they "
                "are hashed into every artifact id it mints. Without them a fix "
                "in this package does not invalidate its cached artifacts, and "
                "two spokes implementing the same declared tool collide."
            )

    @property
    def identity(self):
        """The code that ran, derived from the source: see ``sdk.identity``."""
        from .identity import ToolIdentity

        cached = self.__dict__.get("_identity")
        if cached is None:
            cached = ToolIdentity.of(self)
            self.__dict__["_identity"] = cached
        return cached

    @property
    def tool_version(self) -> str:
        """What gets hashed, and what provenance records as the tool's version.

        `<version>+<digest8>`: the CONTRACT version a human maintains, plus the
        first eight hex of a digest derived from the tool's own source and the
        source of every library it declares, with docstrings and comments
        stripped. A code change anywhere in that closure moves the id; a comment
        does not; two working trees with different source cannot mint one id;
        and nobody bumps a version for a bug fix. The spoke is no longer in the
        string -- the digest already distinguishes two implementations of one
        declared tool -- and provenance records the spoke beside it.

        The data standard's hash rule is untouched; this only makes the value it
        hashes describe the code."""
        return f"{self.version}+{self.identity.digest[:8]}"

    def _collect_inputs(self, args: argparse.Namespace) -> list[str]:
        """Gather input ids from flags, and from stdin only when asked explicitly.

        ``--in -`` reads ids from stdin, so ``tcat-ingest ... | tcat-calibrate --in -``
        works -- the shape people reach for, even though ids rather than payloads
        are what flow.

        Stdin is read ONLY for an explicit ``-``. An earlier version also read it
        whenever stdin was not a tty, on the theory that a pipe implies piped
        input. That hangs: every non-interactive invocation -- CI, cron, a
        Makefile, a subprocess -- has a non-tty stdin, so a tool with no piped
        input blocks forever waiting for EOF. Requiring the explicit ``-`` costs
        four characters and removes the whole failure class.
        """
        ids = list(args.inputs)
        if "-" in ids:
            if self.max_inputs == 0:
                raise ToolError(
                    f"{self.name} takes no artifact inputs, so there is nothing to "
                    "read from stdin"
                )
            ids = [i for i in ids if i != "-"]
            ids.extend(sys.stdin.read().split())

        for candidate in ids:
            try:
                parse_artifact_id(candidate)
            except ValueError as exc:
                raise ToolError(
                    f"{exc}. Inputs are artifact ids, not file paths -- a path is only "
                    "meaningful on one machine and says nothing about what produced "
                    "the bytes."
                ) from None

        if len(ids) < self.min_inputs:
            raise ToolError(
                f"{self.name} needs at least {self.min_inputs} input(s), got {len(ids)}"
            )
        if self.max_inputs is not None and len(ids) > self.max_inputs:
            raise ToolError(
                f"{self.name} accepts at most {self.max_inputs} input(s), got {len(ids)}"
            )
        return ids

    def _known_parameters(self) -> frozenset[str] | None:
        known = self.known_parameters
        if known is None:
            return None
        if isinstance(known, str):
            if known != "declaration":
                raise ValueError(
                    f"{self.name}: known_parameters={known!r}; expected a collection "
                    "of names or the string 'declaration'")
            from ..declare import parameter_names

            return parameter_names(self.name)
        return frozenset(known)

    def _parameters(self, args: argparse.Namespace) -> dict[str, Any]:
        known = self._known_parameters()
        if known is not None:
            unknown = sorted({key for key, _ in args.params} - known)
            if unknown:
                raise ToolError(
                    f"unknown parameter(s) {', '.join(unknown)}: {self.name} accepts "
                    f"{', '.join(sorted(known)) or 'no --param keys'}. Refused rather than "
                    "hashed, because an unread parameter mints a new id for an unchanged "
                    "computation."
                )
        base = dict(args.params)
        if self.hashed_parameters:
            return self.hashed_parameters(args, base)
        return base

    def _name(self, args: argparse.Namespace, inputs: list[str]) -> str:
        if self.artifact_name:
            return self.artifact_name(args, inputs)
        return short_name_from(inputs, fallback=self.prefix)

    def _durability(self, args: argparse.Namespace) -> str:
        """Resolve durability, and REFUSE to call an artifact durable when the
        code that made it cannot be recovered.

        A dirty working tree means uncommitted code, which means `git_sha:
        dirty`, which PROMOTION.md already says disqualifies a result. Two
        existing rules were simply not connected: ephemeral artifacts are never
        registered and never synced between institutions, so downgrading is
        exactly the right consequence -- development stops being able to fill a
        shared registry with results nobody can reproduce.

        DOWNGRADE, NOT REFUSE. You are supposed to run tools while developing,
        and blocking that breaks the loop this is meant to protect. You still get
        the artifact and you still get caching; what you cannot do is register it
        or promote it. Nobody has to remember anything, which is the point --
        this must hold for students and for agents, and neither will read a
        convention.

        `unknown` ALSO downgrades since contract 0.7.0 (tcat-tool-standard#18):
        a tree installed without git metadata and without a recorded commit is
        unrecoverable, and PROMOTION.md promises that only committed code mints
        durable. A non-editable install is NOT unknown when it recorded its
        commit: a `git+https://...@<sha>` install records it under PEP 610, and a
        wheel built by a tcat build hook carries it as package data
        (`sdk.identity.BUILD_RECORD`). Such an install mints durable; a wheel
        built from a dirty tree records `dirty` and downgrades.
        """
        requested = args.durability or self.default_durability
        if requested != "durable":
            return requested

        # The tool's OWN repository and each library's -- not the analysis hub's.
        # Until 2026-09-08 this read the hub, which cannot see a spoke at all, so
        # a spoke running edited source minted `durable` on the strength of the
        # hub being clean. `unknown` (no git metadata and
        # no PEP 610 commit) downgrades too, since contract 0.7.0 (#18).
        dirty = self.identity.dirty_repositories()
        if not dirty and self.identity.git_sha() == "unknown":
            print(
                f"{self.name}: no git metadata for the tool's package (git_sha "
                "'unknown'), so this artifact is EPHEMERAL rather than durable.\n"
                "  The code behind it could not be recovered, so it must not enter a "
                "registry or sync between institutions. Install the tool from a git "
                "checkout (`pip install -e`), a `git+https://...@<sha>` URL, or a wheel "
                "whose build recorded its commit, to mint a durable one. "
                "`--ephemeral` to silence this.",
                file=sys.stderr,
            )
            return "ephemeral"
        if not dirty:
            return requested

        print(
            f"{self.name}: working tree is dirty ({', '.join(dirty)}), so this "
            "artifact is EPHEMERAL rather than durable.\n"
            "  Its provenance would record git_sha 'dirty' -- the code behind it "
            "could not be recovered -- so it must not enter a registry or sync "
            "between institutions.\n"
            "  It is still written and still cached; commit and re-run to mint a "
            "durable one. `--ephemeral` to silence this.",
            file=sys.stderr,
        )
        return "ephemeral"

    def plan(self, args: argparse.Namespace) -> tuple[str, list[str], dict[str, Any]]:
        """Compute the id this call would produce, without doing any work."""
        inputs = self._collect_inputs(args)
        parameters = self._parameters(args)
        aid = compute_id(
            prefix=self.prefix,
            name=self._name(args, inputs),
            tool_name=self.name,
            inputs=inputs,
            parameters=parameters,
            tool_version=self.tool_version,
        )
        return aid, inputs, parameters

    # -- entry point ------------------------------------------------------

    def main(self, argv: Sequence[str] | None = None) -> int:
        parser = self.build_parser()
        args = parser.parse_args(argv)

        try:
            return self._main(args)
        except ToolError as exc:
            print(f"{self.name}: {exc}", file=sys.stderr)
            return 2
        except KeyboardInterrupt:
            print(f"{self.name}: interrupted; no artifact was committed", file=sys.stderr)
            return 130

    def _main(self, args: argparse.Namespace) -> int:
        store = LocalStore(args.store)
        aid, inputs, parameters = self.plan(args)
        durability = self._durability(args)
        autonomy = autonomy_level()

        # The committed id that IS this computation, verified. A hit whose record
        # describes another computation is refused (CacheCollision); a hit that
        # cannot serve a durable request (ephemeral, or made by uncommitted code)
        # is recomputed IN PLACE, under its own id, like --force: a recompute
        # under today's id would leave every later lookup finding the old one.
        hit = same_computation(store, aid)
        reuse = hit
        if hit is not None:
            try:
                record = store.provenance(hit)
            except (OSError, ValueError) as exc:
                raise CacheCollision(
                    f"{hit} is in the store under this computation's id hash, but its "
                    f"provenance cannot be read ({exc}); nothing was reused or written."
                ) from None
            problems = hit_mismatches(
                record, tool_name=self.name, inputs=inputs, parameters=parameters,
                tool_version=self.version, source_digest=self.identity.digest)
            if problems:
                raise CacheCollision(
                    f"{hit} is in the store under this computation's id hash, but its "
                    f"provenance differs in {'; '.join(problems)}. Two computations share "
                    "one short hash; nothing was reused or written. Move the old artifact "
                    "aside (`tcat-store path`) or change the artifact name."
                )
            if durability == "durable" and (
                    record.get("durability") != "durable"
                    or (record.get("tool") or {}).get("git_sha") == "dirty"):
                print(f"{self.name}: cached {hit} is not durable "
                      f"({record.get('durability')}, git_sha "
                      f"{(record.get('tool') or {}).get('git_sha')}); recomputing it durable",
                      file=sys.stderr)
                reuse = None
            if args.force:
                reuse = None
        target = hit or aid

        if args.dry_run:
            # The one mode that always works, including for stubs. It is what makes
            # a pipeline plannable: ids can be computed and staged for before any
            # expensive work is scheduled.
            print(f"would {'reuse cached ' + reuse if reuse else 'compute ' + target}",
                  file=sys.stderr)
            print(target)
            return 0

        if reuse:
            # Caching, for free. An identical id is an identical computation --
            # and so is the same hash under another mint date, which is why the
            # lookup goes by identity rather than the exact string.
            note = "" if reuse == aid else " (same computation, other mint date)"
            print(f"cache hit: {reuse}{note}", file=sys.stderr)
            print(reuse)
            return 0

        if self.run is None:
            raise ToolError(
                f"{self.name} is a stub in tcat-tool-standard {__version__}: the CLI, "
                f"id computation, and --dry-run work, but there is no body yet.\n"
                f"  Blocked on: {self.stub_reason or 'not stated'}\n"
                f"  The id it would produce is {target} -- run with --dry-run to get it "
                f"on stdout."
            )

        missing = [i for i in inputs if not store.exists(i)]
        if missing:
            raise ToolError(
                "input(s) not in the store: " + ", ".join(missing) +
                f"\nStore root: {store.root}"
            )

        started = time.monotonic()
        with store.staging() as workdir:
            ctx = RunContext(
                artifact_id=target,
                workdir=workdir,
                inputs=inputs,
                parameters=parameters,
                durability=durability,
                store=store,
                args=args,
            )
            ctx.log(f"{self.name}: computing {target}")
            self.run(ctx)

            # Provenance is written last, inside the payload directory, because
            # store.exists() requires it. So an interrupted run leaves scratch --
            # never an artifact that looks complete.
            record = prov.build_record(
                artifact_id=target,
                tool_name=self.name,
                inputs=inputs,
                parameters=parameters,
                durability=durability,
                autonomy_level=autonomy,
                # The RECORD keeps the two apart -- `tool.version` stays a plain
                # semver, as the schema requires, and `tool.spoke` carries the
                # rest. The HASH uses the pair (see `tool_version`). A reader can
                # reconstruct what was hashed from the two fields; a composite
                # string in `version` would have meant relaxing the standard's
                # semver constraint to record something derivable.
                #
                # Note this also corrects what was recorded before: a spoke tool
                # used to stamp the HUB's version here, which described neither
                # the code that ran nor anything a reader could act on.
                tool_version=self.version,
                spoke=self.spoke or None,
                source_digest=self.identity.digest,
                libraries=self.identity.libraries_record(),
                git_sha_value=self.identity.git_sha(),
                package_digest=self.identity.own_digest,
                determinism=ctx.determinism or self.determinism,
                # The payload's digest, before the record joins it (the record
                # cannot contain its own digest). Realizations of a stochastic
                # artifact are told apart by it; a deterministic collision is
                # detected by it (store/local.py).
                content_sha256=payload_digest(workdir),
                site=store.site,
                runtime_s=time.monotonic() - started,
                notes=self.notes or None,
                include_environment=(durability == "durable"),
            )
            prov.write_record(record, workdir)

            # Replace whenever a hit is being recomputed: under --force, and when a
            # durable request supersedes an ephemeral or dirty hit.
            store.put(workdir, target, durability=durability, replace=hit is not None)
            # The staging context would delete workdir on exit; put() renamed it
            # away already, so recreate the (now absent) path is unnecessary --
            # but guard against a copy-based put leaving it behind.
            if workdir.exists():
                shutil.rmtree(workdir, ignore_errors=True)

        ctx.log(f"{self.name}: committed {target} ({durability})")
        print(target)
        return 0


def entry_point(tool: Tool) -> Callable[[], int]:
    """Wrap a Tool as a console-script entry point."""

    def _main() -> int:
        return tool.main()

    _main.__name__ = tool.name.replace("-", "_")
    _main.__doc__ = tool.help
    return _main
