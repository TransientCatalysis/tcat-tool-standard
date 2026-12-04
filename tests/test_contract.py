"""The tool contract.

Two properties here are load-bearing for everything downstream and are tested
directly rather than trusted:

* **stdout carries exactly one artifact id and nothing else**, so ``$(...)``
  capture works. A single stray print in a solver breaks every pipeline, which is
  why this is a test and not a comment asking people to be careful.
* **a stub still computes a correct id under --dry-run**, so pipelines can be
  planned and staged for before any body exists.
"""

from __future__ import annotations

import argparse

import pytest

from tcat_tool.sdk.contract import RunContext, Tool, ToolError, parse_param
from tcat_data.ids import is_valid_artifact_id, parse_artifact_id


def _toy(**overrides) -> Tool:
    def run(ctx: RunContext) -> None:
        ctx.log("working")
        (ctx.workdir / "out.csv").write_text("value\n42\n", encoding="utf-8")

    kwargs = dict(name="tcat-toy", prefix="toy", help="a toy tool", run=run,
                  spoke="tcat-analysis-test", version="0.1.0")
    kwargs.update(overrides)
    return Tool(**kwargs)


def _stub(**overrides) -> Tool:
    kwargs = {"run": None, "stub_reason": "nothing; it is a test double"}
    kwargs.update(overrides)
    return _toy(**kwargs)


# ---- parameter parsing ------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("rtol=1e-8", ("rtol", 1e-8)),
        ("count=30", ("count", 30)),
        ("verbose=true", ("verbose", True)),
        ("model=lh-two-site", ("model", "lh-two-site")),
        ('species=["CO","O2"]', ("species", ["CO", "O2"])),
        ("nested={\"a\":1}", ("nested", {"a": 1})),
        ("empty=", ("empty", "")),
        ("path=a=b", ("path", "a=b")),
    ],
)
def test_param_parsing(text, expected):
    assert parse_param(text) == expected


def test_int_and_float_stay_distinct():
    """They hash differently, deliberately. Coercing them here would hide that."""
    assert parse_param("n=1")[1] == 1 and isinstance(parse_param("n=1")[1], int)
    assert isinstance(parse_param("n=1.0")[1], float)


@pytest.mark.parametrize("bad", ["noequals", "=novalue"])
def test_malformed_params_are_rejected(bad):
    with pytest.raises(argparse.ArgumentTypeError):
        parse_param(bad)


# ---- stdout purity ----------------------------------------------------


def test_stdout_is_exactly_one_id_on_dry_run(capsys, tmp_path):
    code = _stub().main(["--dry-run", "--store", str(tmp_path)])
    out, err = capsys.readouterr()
    assert code == 0
    assert len(out.strip().splitlines()) == 1
    assert is_valid_artifact_id(out.strip())
    assert err, "human-facing progress belongs on stderr"


def test_stdout_is_exactly_one_id_on_a_real_run(capsys, tmp_path):
    code = _toy().main(["--store", str(tmp_path)])
    out, _ = capsys.readouterr()
    assert code == 0
    assert len(out.strip().splitlines()) == 1
    assert is_valid_artifact_id(out.strip())


def test_a_chatty_body_cannot_pollute_stdout(capsys, tmp_path):
    """ctx.log must go to stderr even when a body is verbose."""
    def noisy(ctx: RunContext) -> None:
        for i in range(5):
            ctx.log(f"step {i}")
        (ctx.workdir / "out.csv").write_text("x\n", encoding="utf-8")

    _toy(run=noisy).main(["--store", str(tmp_path)])
    out, err = capsys.readouterr()
    assert len(out.strip().splitlines()) == 1
    assert "step 4" in err


# ---- dry run ----------------------------------------------------------


def test_dry_run_computes_the_id_a_real_run_would(capsys, tmp_path):
    args = ["--param", "a=1", "--store", str(tmp_path)]
    _stub().main(["--dry-run", *args])
    planned = capsys.readouterr().out.strip()

    _toy().main(args)
    actual = capsys.readouterr().out.strip()
    assert planned == actual, (
        "if these differ, --dry-run cannot be used to plan or stage a pipeline"
    )


def test_dry_run_works_on_a_stub(capsys, tmp_path):
    """The one mode that always works. It is what makes a pipeline plannable
    before any body exists."""
    assert _stub().main(["--dry-run", "--store", str(tmp_path)]) == 0
    assert is_valid_artifact_id(capsys.readouterr().out.strip())


def test_dry_run_writes_nothing(tmp_path):
    _stub().main(["--dry-run", "--store", str(tmp_path)])
    store_root = tmp_path
    committed = [p for p in store_root.rglob("provenance.json")]
    assert committed == []


# ---- determinism and invalidation -------------------------------------


def test_the_same_call_produces_the_same_id(capsys, tmp_path):
    for _ in range(2):
        _stub().main(["--dry-run", "--param", "a=1", "--store", str(tmp_path)])
    ids = capsys.readouterr().out.split()
    assert ids[0] == ids[1]


def test_a_changed_parameter_changes_the_id(capsys, tmp_path):
    _stub().main(["--dry-run", "--param", "a=1", "--store", str(tmp_path)])
    _stub().main(["--dry-run", "--param", "a=2", "--store", str(tmp_path)])
    first, second = capsys.readouterr().out.split()
    assert first != second


def test_parameter_order_on_the_command_line_does_not_matter(capsys, tmp_path):
    _stub().main(["--dry-run", "--param", "a=1", "--param", "b=2", "--store", str(tmp_path)])
    _stub().main(["--dry-run", "--param", "b=2", "--param", "a=1", "--store", str(tmp_path)])
    first, second = capsys.readouterr().out.split()
    assert first == second


def test_input_order_does_matter(capsys, tmp_path):
    a, b = "canon-a-2026-08-20-aaaaaa", "cal-b-2026-08-20-bbbbbb"
    tool = _stub(min_inputs=2, max_inputs=2)
    tool.main(["--dry-run", "--in", a, "--in", b, "--store", str(tmp_path)])
    tool.main(["--dry-run", "--in", b, "--in", a, "--store", str(tmp_path)])
    first, second = capsys.readouterr().out.split()
    assert first != second, "input roles are positional; reversing them is a different call"


def test_a_tool_version_bump_invalidates_the_cache(tmp_path):
    """So fixing a bug in a tool does not leave wrong results in the cache under
    ids that still look valid."""
    from tcat_tool.sdk.ids import artifact_id

    common = dict(prefix="toy", name="x", tool_name="tcat-toy", inputs=[], parameters={})
    assert artifact_id(**common, tool_version="0.1.0") != artifact_id(**common, tool_version="0.1.1")


# ---- caching ----------------------------------------------------------


def test_a_cache_hit_short_circuits(capsys, tmp_path):
    calls = {"n": 0}

    def counting(ctx: RunContext) -> None:
        calls["n"] += 1
        (ctx.workdir / "out.csv").write_text("x\n", encoding="utf-8")

    tool = _toy(run=counting)
    for _ in range(3):
        tool.main(["--store", str(tmp_path)])
    out = capsys.readouterr()
    assert calls["n"] == 1, "an identical id is an identical computation"
    assert "cache hit" in out.err
    assert len(set(out.out.split())) == 1, "every run prints the same id"


def test_the_cache_survives_a_date_change(capsys, tmp_path, monkeypatch):
    """The mint date is unhashed, so the same command on a later day computes
    the same hash under a new date. That must be a cache hit under the ORIGINAL
    id -- otherwise the cache expires at midnight, every consumer's hash shifts
    with its input strings, and an unchanged pipeline recomputes end to end."""
    import datetime

    from tcat_tool.sdk import ids as sdk_ids

    calls = {"n": 0}

    def counting(ctx: RunContext) -> None:
        calls["n"] += 1
        (ctx.workdir / "out.csv").write_text("x\n", encoding="utf-8")

    tool = _toy(run=counting)
    tool.main(["--store", str(tmp_path)])
    first = capsys.readouterr().out.strip()

    monkeypatch.setattr(sdk_ids, "today_utc",
                        lambda: datetime.date(2099, 1, 2))
    tool.main(["--store", str(tmp_path)])
    out = capsys.readouterr()
    assert calls["n"] == 1
    assert out.out.strip() == first, (
        "the hit is reported under the id downstream records already cite")
    assert "same computation" in out.err

    code = tool.main(["--store", str(tmp_path), "--dry-run"])
    out = capsys.readouterr()
    assert code == 0 and out.out.strip() == first, (
        "--dry-run plans with the id the run would actually return")


def test_force_recomputes(tmp_path):
    calls = {"n": 0}

    def counting(ctx: RunContext) -> None:
        calls["n"] += 1
        (ctx.workdir / "out.csv").write_text("x\n", encoding="utf-8")

    tool = _toy(run=counting)
    tool.main(["--store", str(tmp_path)])
    tool.main(["--store", str(tmp_path), "--force"])
    assert calls["n"] == 2


# ---- input validation -------------------------------------------------


def test_file_paths_are_rejected_where_ids_belong(capsys, tmp_path):
    code = _stub(min_inputs=1).main(["--in", "./raw/run-014.csv", "--dry-run",
                                     "--store", str(tmp_path)])
    assert code == 2
    assert "artifact ids, not file paths" in capsys.readouterr().err


def test_too_few_inputs_is_an_error(capsys, tmp_path):
    code = _stub(min_inputs=2).main(["--in", "canon-a-2026-08-20-aaaaaa", "--dry-run",
                                     "--store", str(tmp_path)])
    assert code == 2
    assert "at least 2" in capsys.readouterr().err


def test_too_many_inputs_is_an_error(capsys, tmp_path):
    code = _stub(max_inputs=1).main([
        "--in", "canon-a-2026-08-20-aaaaaa", "--in", "cal-b-2026-08-20-bbbbbb",
        "--dry-run", "--store", str(tmp_path),
    ])
    assert code == 2
    assert "at most 1" in capsys.readouterr().err


def test_a_missing_input_is_reported_before_any_work(capsys, tmp_path):
    calls = {"n": 0}

    def counting(ctx: RunContext) -> None:
        calls["n"] += 1

    code = _toy(run=counting, min_inputs=1).main(
        ["--in", "canon-absent-2026-08-20-aaaaaa", "--store", str(tmp_path)]
    )
    assert code == 2
    assert calls["n"] == 0
    assert "not in the store" in capsys.readouterr().err


def test_a_non_interactive_run_does_not_block_on_stdin(tmp_path):
    """Regression. An earlier version read stdin whenever it was not a tty, which
    hangs forever in CI, cron, a Makefile, or any subprocess -- all of which have a
    non-tty stdin. Stdin is now read only for an explicit '-'."""
    import subprocess
    import sys

    code = subprocess.run(
        [sys.executable, "-c",
         "from tcat_tool.sdk.contract import Tool;"
         "import sys;"
         "sys.exit(Tool(name='tcat-toy', prefix='toy', help='h', run=None, spoke='tcat-analysis-test', version='0.1.0',"
         " stub_reason='test').main(['--dry-run', '--store', %r]))" % str(tmp_path)],
        stdin=subprocess.PIPE,   # a pipe, deliberately: this is the hanging case
        capture_output=True,
        timeout=20,
    )
    assert code.returncode == 0


def test_stdin_is_read_when_asked_explicitly(tmp_path):
    import subprocess
    import sys

    script = (
        "from tcat_tool.sdk.contract import Tool;"
        "import sys;"
        "sys.exit(Tool(name='tcat-toy', prefix='toy', help='h', run=None, spoke='tcat-analysis-test', version='0.1.0',"
        " stub_reason='test', min_inputs=1).main(['--in','-','--dry-run','--store', %r]))"
        % str(tmp_path)
    )
    done = subprocess.run(
        [sys.executable, "-c", script],
        input=b"canon-piped-2026-08-20-aaaaaa\n",
        capture_output=True,
        timeout=20,
    )
    assert done.returncode == 0
    assert is_valid_artifact_id(done.stdout.decode().strip())


# ---- stubs are honest -------------------------------------------------


def test_a_stub_fails_loudly_and_names_what_it_needs(capsys, tmp_path):
    code = _stub(stub_reason="real MS exports from the instrument's owner").main(
        ["--store", str(tmp_path)]
    )
    err = capsys.readouterr().err
    assert code == 2
    assert "stub" in err
    assert "real MS exports" in err
    assert "--dry-run" in err, "tell the user the one thing that does work"


def test_a_failed_run_commits_nothing(tmp_path):
    def explodes(ctx: RunContext) -> None:
        (ctx.workdir / "partial.csv").write_text("half a", encoding="utf-8")
        raise RuntimeError("solver diverged")

    with pytest.raises(RuntimeError):
        _toy(run=explodes).main(["--store", str(tmp_path)])

    assert list(tmp_path.rglob("provenance.json")) == []


# ---- durability and provenance --------------------------------------


@pytest.fixture
def committed(monkeypatch):
    """Pretend the working tree is clean.

    Durability now depends on it -- a dirty tree can only mint ephemeral
    artifacts -- so a test about durability must control the sha rather than
    inherit whatever the developer's tree happens to be. Without this, these
    tests pass on CI and fail on every machine mid-edit, which is the worst of
    both.
    """
    monkeypatch.setattr("tcat_tool.version.git_sha", lambda *a, **k: "abc1234")


def test_durability_defaults_and_can_be_overridden(capsys, tmp_path, committed):
    from tcat_tool.sdk.store import LocalStore

    store = LocalStore(tmp_path)
    _toy().main(["--store", str(tmp_path)])
    durable = capsys.readouterr().out.strip()
    assert store.stat(durable).durability == "durable"

    _toy().main(["--store", str(tmp_path), "--ephemeral", "--param", "x=1"])
    ephemeral = capsys.readouterr().out.strip()
    assert store.stat(ephemeral).durability == "ephemeral"


def test_provenance_is_written_and_stamped(capsys, tmp_path):
    from tcat_tool.sdk.store import LocalStore

    _toy().main(["--store", str(tmp_path), "--param", "solver=radau"])
    aid = capsys.readouterr().out.strip()
    record = LocalStore(tmp_path).provenance(aid)

    assert record["artifact_id"] == aid
    assert record["tool"]["name"] == "tcat-toy"
    assert record["tool"]["version"], "tools stamp their own version"
    assert record["tool"]["git_sha"], "and their own code identity"
    assert record["parameters"] == {"solver": "radau"}
    assert record["data_schema_version"], "and the schema version they validated against"
    assert record["autonomy_level"] == "A1"
    assert record["created_at"].endswith("Z"), "UTC, always"
    assert "runtime_s" in record


def test_the_id_in_provenance_matches_the_id_on_stdout(capsys, tmp_path):
    from tcat_tool.sdk.store import LocalStore

    _toy().main(["--store", str(tmp_path)])
    aid = capsys.readouterr().out.strip()
    assert LocalStore(tmp_path).provenance(aid)["artifact_id"] == aid


def test_the_id_prefix_matches_the_tool(capsys, tmp_path):
    _toy(prefix="conc").main(["--dry-run", "--store", str(tmp_path)])
    assert parse_artifact_id(capsys.readouterr().out.strip()).tool == "conc"


# --- a dirty tree cannot mint a durable artifact ---------------------------

def test_a_dirty_tree_downgrades_durable_to_ephemeral(capsys, tmp_path, monkeypatch):
    """Development must not be able to fill a shared registry with results
    nobody can reproduce.

    Two rules that already existed and were simply not connected: `git_sha:
    dirty` disqualifies a result, and ephemeral artifacts are never registered
    or synced. So uncommitted code produces ephemeral artifacts, automatically.
    """
    from tcat_tool.sdk.store import LocalStore

    monkeypatch.setattr("tcat_tool.version.git_sha", lambda *a, **k: "dirty")
    store = LocalStore(tmp_path)
    _toy().main(["--store", str(tmp_path)])
    aid = capsys.readouterr().out.strip()
    assert store.stat(aid).durability == "ephemeral"


def test_the_downgrade_says_why_and_how_to_get_a_durable_one(capsys, tmp_path, monkeypatch):
    """A silent downgrade would be its own trap -- somebody would wonder for an
    afternoon why nothing could be registered."""
    monkeypatch.setattr("tcat_tool.version.git_sha", lambda *a, **k: "dirty")
    _toy().main(["--store", str(tmp_path)])
    err = capsys.readouterr().err
    assert "EPHEMERAL" in err and "commit" in err


def test_an_unknown_sha_downgrades_like_a_dirty_tree(capsys, tmp_path, monkeypatch):
    """Contract 0.7.0 (#18): a package without git metadata is as unrecoverable as
    a dirty checkout, and PROMOTION.md promised only committed code mints
    durable. Until 0.6.0 `unknown` minted durable on the wheel argument."""
    from tcat_tool.sdk.store import LocalStore

    monkeypatch.setattr("tcat_tool.version.git_sha", lambda *a, **k: "unknown")
    store = LocalStore(tmp_path)
    _toy().main(["--store", str(tmp_path)])
    out, err = capsys.readouterr()
    assert store.stat(out.strip()).durability == "ephemeral"
    assert "no git metadata" in err


def test_an_explicit_ephemeral_request_is_untouched(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr("tcat_tool.version.git_sha", lambda *a, **k: "dirty")
    _toy().main(["--store", str(tmp_path), "--ephemeral"])
    assert "EPHEMERAL rather than durable" not in capsys.readouterr().err
