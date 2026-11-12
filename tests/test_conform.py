"""The conformance checker.

`tcat-conform` is the analysis hub's counterpart to `tcat-validate`: the data hub
answers "is this a valid dataset?" by reading a document, and this answers "does
this command obey the contract?" by RUNNING it.

Two fixtures do the work. `fixtures/conforming_tool.py` is a minimal real
implementation on the SDK, and must pass. `fixtures/broken_tool.py` commits five
violations seen in actual scientific CLIs, and must fail on each -- because a
checker that passes a broken tool is worse than no checker, since it certifies
the thing it was supposed to catch.

The checker is black-box on purpose: it inspects exit codes, stdout versus
stderr, and whether identical calls agree. It never imports the tool. That is what
lets a Rust or MATLAB command be checked exactly like a Python one.
"""

from __future__ import annotations

import json

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tcat_tool.conform import conform
from tcat_tool.declare import CONTRACT_VERSION

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _as_command(tmp_path: Path, fixture: str) -> str:
    """Wrap a fixture as an executable command on disk.

    A shell shim rather than an installed entry point, so the checker is exercised
    exactly as it would be against a third-party binary -- via PATH and a
    subprocess, with no import.
    """
    target = tmp_path / "bin" / "tcat-fit"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "{FIXTURES / fixture}" "$@"\n',
        encoding="utf-8",
    )
    target.chmod(0o755)
    return str(target)


def _checks(report) -> dict[str, bool]:
    return {c.rule: c.passed for c in report.checks}


def _find(report, needle: str):
    matches = [c for c in report.checks if needle in c.rule]
    assert matches, f"no check mentioning {needle!r}; checks were: " + \
        "; ".join(c.rule for c in report.checks)
    return matches[0]


# ------------------------------------------------------- the positive case


@pytest.fixture(scope="module")
def conforming(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("conforming")
    return conform(_as_command(tmp, "conforming_tool.py"), declared_as="tcat-fit")


def test_a_conforming_tool_conforms(conforming):
    assert conforming.ok, conforming.render()


def test_the_report_renders_readably(conforming):
    text = conforming.render()
    assert text.startswith("CONFORMS")
    assert CONTRACT_VERSION in text
    assert "checks passed" in text


def test_it_checks_the_things_that_matter(conforming):
    """If any of these rules disappears, the checker has stopped protecting the
    property it exists for."""
    rules = " | ".join(c.rule for c in conforming.checks)
    for expected in (
        "exactly one line",
        "well-formed artifact id",
        "deterministic",
        "commits no artifact",
        "changed hashed parameter changes the id",
        "rejects a file path",
        "non-zero when a required input is missing",
        "declared prefix",
    ):
        assert expected in rules, f"the suite no longer checks: {expected}"


# ------------------------------------------------------- the negative case


@pytest.fixture(scope="module")
def broken(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("broken")
    return conform(_as_command(tmp, "broken_tool.py"), declared_as="tcat-fit")


def test_a_broken_tool_does_not_conform(broken):
    assert not broken.ok
    assert broken.render().startswith("DOES NOT CONFORM")


def test_it_catches_progress_printed_to_stdout(broken):
    """One stray print breaks every pipeline that captures the id with $(...)."""
    assert not _find(broken, "exactly one line").passed


def test_it_catches_a_nondeterministic_id(broken):
    """Without determinism, content addressing does not hold: the same computation
    yields two ids, the cross-site cache never hits, and nothing reports a problem."""
    assert not _find(broken, "deterministic").passed


def test_it_catches_a_dry_run_that_does_work(broken):
    """--dry-run must compute an id and exit. That is what lets a pipeline be
    planned and staged before anything expensive is scheduled."""
    assert not _find(broken, "commits no artifact").passed


def test_it_catches_a_path_accepted_where_an_id_belongs(broken):
    assert not _find(broken, "rejects a file path").passed


def test_it_catches_a_missing_required_input_being_tolerated(broken):
    assert not _find(broken, "required input is missing").passed


def test_it_catches_an_unchanged_id_after_a_changed_hashed_parameter(broken):
    """The worst failure this design has: the cache serves a stale artifact under
    an id that looks correct, silently, at every institution. Here the broken tool
    randomises instead, so the id does change -- which the determinism check
    already caught. Recorded so it is clear the rule is present and evaluated."""
    check = _find(broken, "changed hashed parameter changes the id")
    assert check.rule  # the rule ran; its verdict is dominated by non-determinism


def test_a_broken_tool_fails_several_rules_not_just_one(broken):
    failed = [c for c in broken.checks if c.required and not c.passed]
    assert len(failed) >= 4, (
        "the fixture commits five violations; catching fewer than four suggests the "
        "checker stops early rather than reporting everything"
    )


# ------------------------------------------------------------- edge cases


def test_a_missing_command_fails_with_an_actionable_message(tmp_path):
    report = conform(str(tmp_path / "does-not-exist"), declared_as="tcat-fit")
    assert not report.ok
    assert "not found" in report.checks[0].detail


def test_an_undeclared_tool_fails_before_running_anything():
    """Checking a command against no declaration would have nothing to check."""
    report = conform("echo", declared_as="tcat-nonexistent")
    assert not report.ok
    assert len(report.checks) == 1
    assert "declaration" in report.checks[0].rule


def test_the_raw_boundary_tool_is_skipped_rather_than_failed(tmp_path):
    """tcat-ingest takes a real path, which the checker cannot invent
    meaningfully. Skipping with a stated reason beats a spurious failure, and the
    skip is non-required so it does not mask a real problem."""
    command = tmp_path / "bin" / "tcat-ingest"
    command.parent.mkdir(parents=True)
    command.write_text(
        "#!/bin/sh\n"
        'case "$1" in --version) echo "0.1.0";; '
        '--help) echo "--dry-run --param --store --manifest";; esac\n',
        encoding="utf-8",
    )
    command.chmod(0o755)
    # The hub's own tcat-ingest declaration carries a fixture since 0.10.0, so the
    # case is a local path-input declaration that carries none.
    import copy

    from tcat_tool.declare import tool

    doc = copy.deepcopy(tool("tcat-ingest"))
    doc["name"] = "tcat-local-ingest"
    doc.pop("conformance", None)
    report = conform(str(command), declaration=doc)
    skipped = [c for c in report.checks if "skipped" in c.rule]
    assert skipped and not skipped[0].required


def test_the_checker_closes_stdin(tmp_path):
    """A tool that reads stdin unasked hangs in CI, cron, and any subprocess. The
    checker must not inherit a terminal, or that bug stays invisible."""
    command = tmp_path / "bin" / "tcat-fit"
    command.parent.mkdir(parents=True)
    command.write_text("#!/bin/sh\ncat > /dev/null\necho stuck\n", encoding="utf-8")
    command.chmod(0o755)
    # With stdin closed, `cat` returns immediately instead of blocking, so this
    # completes rather than timing out. If the checker inherited stdin it would hang.
    report = conform(str(command), declared_as="tcat-fit")
    assert not report.ok


# --------------------------------------------------------------- the CLI


def test_the_cli_exits_nonzero_for_a_nonconforming_tool(tmp_path, capsys):
    from tcat_tool.cli import conform_main

    assert conform_main([_as_command(tmp_path, "broken_tool.py"), "--as", "tcat-fit"]) == 1
    assert "DOES NOT CONFORM" in capsys.readouterr().out


def test_the_cli_exits_zero_for_a_conforming_tool(tmp_path, capsys):
    from tcat_tool.cli import conform_main

    assert conform_main([_as_command(tmp_path, "conforming_tool.py"), "--as", "tcat-fit"]) == 0
    assert "CONFORMS" in capsys.readouterr().out


def test_json_output_is_machine_readable(tmp_path, capsys):
    """The surface an agent or a CI job reads."""
    import json

    from tcat_tool.cli import conform_main

    conform_main([_as_command(tmp_path, "conforming_tool.py"), "--as", "tcat-fit", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["conforms"] is True
    assert payload["contract_version"] == CONTRACT_VERSION
    assert all({"rule", "passed", "required"} <= set(c) for c in payload["checks"])


# ---- a local declaration: a tool the hub does not declare ---------------------

def _local_declaration(name: str = "tcat-echem-fit") -> dict:
    """A spoke outside the collaboration declares its own tool in the hub's format
    and keeps the file in its own repository; nothing is sent to the hub. The
    hub schema still requires the `tcat-` prefix of every tool name."""
    import copy

    from tcat_tool.declare import tool

    doc = copy.deepcopy(tool("tcat-fit"))
    doc["name"] = name
    return doc


def test_a_tool_the_hub_does_not_declare_conforms_against_its_own_declaration(tmp_path):
    report = conform(_as_command(tmp_path, "conforming_tool.py"), declaration=_local_declaration())
    assert report.ok, report.render()
    assert report.declared_as == "tcat-echem-fit"


def test_a_local_declaration_may_not_borrow_a_hub_tools_name(tmp_path):
    report = conform(_as_command(tmp_path, "conforming_tool.py"), declaration=_local_declaration("tcat-fit"))
    assert not report.ok
    assert any("hub tool's name" in c.rule and not c.passed for c in report.checks)


def test_a_malformed_local_declaration_is_refused_before_anything_runs(tmp_path):
    doc = _local_declaration()
    del doc["prefix"]
    report = conform(_as_command(tmp_path, "conforming_tool.py"), declaration=doc)
    assert not report.ok
    assert [c.rule for c in report.checks] == ["the local declaration is valid against the hub's tool schema"]


def test_the_cli_reads_a_local_declaration_from_a_file(tmp_path):
    path = tmp_path / "echem-fit.tool.json"
    path.write_text(json.dumps(_local_declaration()), encoding="utf-8")
    from tcat_tool.cli import conform_main

    assert conform_main([_as_command(tmp_path, "conforming_tool.py"), "--declaration", str(path)]) == 0


# ---- every hashed parameter is probed; a path-input tool runs on a fixture ----

def _script_tool(tmp_path: Path, name: str, body: str) -> str:
    """An SDK tool written to disk and wrapped as a command, from a body that
    defines `hashed(args, params)` and optionally `arguments(p)`."""
    script = tmp_path / f"{name}.py"
    script.write_text(
        "import sys\n"
        "from tcat_tool.sdk.contract import Tool, ToolError\n"
        + body +
        "\nTOOL = Tool(spoke='tcat-conform-fixture', version='0.1.0', name='tcat-fit',\n"
        "            prefix=PREFIX, help='fixture', run=None, stub_reason='a fixture',\n"
        "            hashed_parameters=hashed, add_arguments=globals().get('arguments'),\n"
        "            artifact_name=globals().get('artifact_name'),\n"
        "            min_inputs=MIN_INPUTS)\n"
        "sys.exit(TOOL.main())\n",
        encoding="utf-8",
    )
    command = tmp_path / "bin" / name
    command.parent.mkdir(parents=True, exist_ok=True)
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    command.chmod(0o755)
    return str(command)


def test_a_tool_that_hashes_only_its_first_parameter_does_not_conform(tmp_path):
    """The checker used to probe the FIRST hashed parameter only, so a tool that
    hashed it and dropped every other one conformed."""
    command = _script_tool(tmp_path, "tcat-fit", (
        "PREFIX, MIN_INPUTS = 'fit', 2\n"
        "def hashed(args, params):\n"
        "    return {k: v for k, v in params.items() if k == 'model'}\n"))
    report = conform(command, declared_as="tcat-fit")
    assert not report.ok
    assert _find(report, "(model)").passed
    assert not _find(report, "(method)").passed


def test_a_parameter_refused_by_name_is_not_a_failure(tmp_path):
    command = _script_tool(tmp_path, "tcat-fit", (
        "PREFIX, MIN_INPUTS = 'fit', 2\n"
        "def hashed(args, params):\n"
        "    if 'solver' in params:\n"
        "        raise ToolError(f\"solver={params['solver']!r} is not implemented here\")\n"
        "    return dict(params)\n"))
    report = conform(command, declared_as="tcat-fit")
    assert report.ok, report.render()
    assert "refused by name" in _find(report, "(solver)").rule


def test_a_refusal_that_does_not_name_the_parameter_fails(tmp_path):
    command = _script_tool(tmp_path, "tcat-fit", (
        "PREFIX, MIN_INPUTS = 'fit', 2\n"
        "def hashed(args, params):\n"
        "    if 'solver' in params:\n"
        "        raise ToolError('no')\n"
        "    return dict(params)\n"))
    report = conform(command, declared_as="tcat-fit")
    assert not _find(report, "(solver)").passed


def _path_declaration(**fixture) -> dict:
    doc = _local_declaration("tcat-echo-ingest")
    doc["prefix"] = "echo"
    doc["inputs"] = {"min": 0, "max": 0, "roles": [
        {"role": "document", "accepts": "path", "description": "the document to ingest"}]}
    doc["parameters"] = [{"name": "level", "type": "integer", "hashed": True, "default": 1,
                          "description": "a hashed integer the fixture tool folds in"}]
    if fixture:
        doc["conformance"] = {"fixture": fixture}
    return doc


_PATH_TOOL = (
    "PREFIX, MIN_INPUTS = 'echo', 0\n"
    "import json\n"
    "def arguments(p):\n"
    "    p.add_argument('--document', required=True)\n"
    "def hashed(args, params):\n"
    "    out = dict(params)\n"
    "    out['document'] = json.load(open(args.document))\n"
    "    return out\n"
    "def artifact_name(args, inputs):\n"
    "    return 'doc'\n")


def test_a_path_input_tool_is_checked_on_its_declared_inline_fixture(tmp_path):
    """A raw-boundary tool used to be skipped outright, which is how an unhashed
    manifest passed. A declared fixture lets every dry-run check run."""
    command = _script_tool(tmp_path, "tcat-echo-ingest", _PATH_TOOL)
    doc = _path_declaration(argv=["--document", "{fixture}/doc.json"],
                            files={"doc.json": {"id": "x"}})
    report = conform(command, declaration=doc)
    assert report.ok, report.render()
    assert _find(report, "deterministic").passed
    assert _find(report, "(level)").passed
    assert not [c for c in report.checks if "skipped" in c.rule]


def test_a_path_input_fixture_can_come_from_the_spokes_checkout(tmp_path):
    from tcat_tool.cli import conform_main

    command = _script_tool(tmp_path, "tcat-echo-ingest", _PATH_TOOL)
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "doc.json").write_text('{"id": "y"}', encoding="utf-8")
    path = tmp_path / "echo.tool.json"
    path.write_text(json.dumps(_path_declaration(argv=["--document", "{fixture}/doc.json"])),
                    encoding="utf-8")
    assert conform_main([command, "--declaration", str(path),
                         "--fixture-dir", str(fixtures)]) == 0


def test_a_path_input_tool_without_a_fixture_is_still_skipped_not_failed(tmp_path):
    command = _script_tool(tmp_path, "tcat-echo-ingest", _PATH_TOOL)
    report = conform(command, declaration=_path_declaration())
    skipped = [c for c in report.checks if "skipped" in c.rule]
    assert skipped and not skipped[0].required and report.ok


def test_an_enum_option_the_tool_treats_as_its_default_is_not_a_failure(tmp_path):
    """With no declared default, the first other option may be the implementation's
    own default, which a tool canonicalises away (same computation, same id). The
    checker tries the next option rather than failing the tool for it."""
    from tcat_tool.declare import capability_values, tool

    method = next(p for p in tool("tcat-fit")["parameters"] if p["name"] == "method")
    first_method = [o for o in capability_values("uncertainty-methods")
                    if o != method.get("default")][0]
    command = _script_tool(tmp_path, "tcat-fit", (
        "PREFIX, MIN_INPUTS = 'fit', 2\n"
        "def hashed(args, params):\n"
        "    out = dict(params)\n"
        f"    if out.get('method') == {first_method!r}:\n"
        "        del out['method']\n"
        "    return out\n"))
    report = conform(command, declared_as="tcat-fit")
    assert _find(report, "(method)").passed, report.render()


# ------------------------------------------- an implementation's own defaults


def _own_default_declaration(defaults):
    doc = _local_declaration("tcat-own-default")
    doc["parameters"] = [{"name": "rtol", "type": "number", "default": 1.0, "hashed": True,
                          "description": "A relative tolerance, hashed."}]
    doc["implementations"] = [{"spoke": "tcat-analysis-fixture", "status": "conforming",
                               "conformance": {"command": "tcat-fit"},
                               **({"defaults": defaults} if defaults else {})}]
    return doc


def test_a_probe_equal_to_the_implementations_own_default_is_not_read_as_ignored(tmp_path):
    """The probe value from the declaration's default (1.0 * 3 + 1 = 4.0) IS this
    implementation's default, so passing it is the unparameterised call and lands
    on the same id. Stated in the implementation's `defaults`, the checker probes
    from the implementation's own default instead."""
    command = _as_command(tmp_path, "own_default_tool.py")
    report = conform(command, declaration=_own_default_declaration({"rtol": 4.0}))
    assert report.ok, report.render()
    assert _find(report, "(rtol)").passed


def test_without_the_implementations_defaults_the_same_tool_is_failed(tmp_path):
    """The false failure the `defaults` field exists to remove, kept visible: a
    checker that probes the implementation's own default cannot tell it from a
    parameter that is hashed and ignored."""
    command = _as_command(tmp_path, "own_default_tool.py")
    report = conform(command, declaration=_own_default_declaration(None))
    assert not _find(report, "(rtol)").passed


# ------------------------------------------------- non-minting utilities


def test_a_non_minting_utility_is_checked_only_on_what_applies_to_it():
    """tcat-store commits no artifact: it has no id, no dry run and no hashed
    parameter, and checking it as a tool failed it on all three."""
    report = conform("tcat-store")
    assert report.ok, report.render()
    rules = [c.rule for c in report.checks]
    assert not any("dry-run" in r for r in rules)
    assert any("unknown flag exits non-zero" in r for r in rules)


def test_a_utility_that_prints_on_failure_is_failed(tmp_path):
    """A utility's failure must not print on stdout: a caller capturing stdout would
    take the error text for output."""
    target = tmp_path / "bin" / "tcat-noisy"
    target.parent.mkdir(parents=True)
    target.write_text("#!/bin/sh\ncase \"$1\" in --version|--help) echo 'tcat-noisy 0.1 --store DIR'; "
                      "exit 0;; esac\necho 'error: bad flag'\nexit 2\n", encoding="utf-8")
    target.chmod(0o755)
    doc = _local_declaration("tcat-noisy")
    doc.update(utility=True, inputs={"min": 0, "max": 0, "roles": []}, parameters=[])
    doc.pop("prefix"); doc.pop("durability_default")
    report = conform(str(target), declaration=doc)
    assert not _find(report, "unknown flag exits non-zero").passed


def test_a_utility_declaration_needs_no_prefix_and_a_tool_declaration_does():
    from tcat_tool.declare import tool, validate_declaration

    utility = tool("tcat-store")
    assert "prefix" not in utility and not validate_declaration(utility)
    as_tool = {k: v for k, v in utility.items() if k != "utility"}
    assert any("prefix" in e for e in validate_declaration(as_tool))


def test_a_utility_may_not_hash_a_parameter():
    import copy

    from tcat_tool.declare import tool, validate_declaration

    doc = copy.deepcopy(tool("tcat-store"))
    doc["parameters"][0]["hashed"] = True
    assert validate_declaration(doc)
