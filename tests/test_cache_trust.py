"""A cache hit is served only when it IS the planned computation.

Four ways the cache used to serve the wrong bytes, each with no error:
``--force`` on a later day committed under today's id while every later plain
call kept finding the older one; a 24-bit short-hash collision returned another
computation's artifact; an ephemeral or dirty hit answered a durable request;
and a typo'd ``--param`` key minted a new id for an unchanged computation.
"""

from __future__ import annotations

import datetime
import json

import pytest

from tcat_tool.sdk.contract import AUTONOMY_ENV, RunContext, Tool
from tcat_tool.sdk.store import LocalStore


@pytest.fixture
def committed(monkeypatch):
    """A clean tree, so durability is decided by the request, not the checkout."""
    monkeypatch.setattr("tcat_tool.version.git_sha", lambda *a, **k: "abc1234")


def _counting_tool(**overrides):
    calls = {"n": 0}

    def run(ctx: RunContext) -> None:
        calls["n"] += 1
        (ctx.workdir / "out.txt").write_text(f"run {calls['n']}\n", encoding="utf-8")

    kwargs = dict(name="tcat-toy", prefix="toy", help="a toy tool", run=run,
                  spoke="tcat-analysis-test", version="0.1.0")
    kwargs.update(overrides)
    return Tool(**kwargs), calls


def _rewrite_provenance(store: LocalStore, aid: str, edit) -> None:
    path = store.path_for(aid) / "provenance.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    edit(record)
    path.write_text(json.dumps(record), encoding="utf-8")


# ---- --force replaces the identity-equal hit -----------------------------


def test_force_on_a_later_day_replaces_the_hit_that_later_calls_serve(
        capsys, tmp_path, monkeypatch, committed):
    from tcat_tool.sdk import ids as sdk_ids

    tool, calls = _counting_tool()
    store = LocalStore(tmp_path)
    tool.main(["--store", str(tmp_path)])
    first = capsys.readouterr().out.strip()

    monkeypatch.setattr(sdk_ids, "today_utc", lambda: datetime.date(2099, 1, 2))
    assert tool.main(["--store", str(tmp_path), "--force"]) == 0
    forced = capsys.readouterr().out.strip()
    assert forced == first, "a forced recompute lands on the id downstream records cite"

    monkeypatch.setattr(sdk_ids, "today_utc", lambda: datetime.date(2099, 1, 3))
    tool.main(["--store", str(tmp_path)])
    served = capsys.readouterr().out.strip()
    assert calls["n"] == 2
    assert served == first
    assert (store.get(served) / "out.txt").read_text() == "run 2\n", (
        "a plain call after --force serves the forced payload, not the pre-force one")
    assert [a for a in store.iter_ids("toy")] == [first], "no day-stamped duplicate"


# ---- a hit must describe the planned computation ------------------------


@pytest.mark.parametrize("field,edit", [
    ("parameters", lambda r: r.__setitem__("parameters", {"other": 1})),
    ("inputs", lambda r: r.__setitem__("inputs", ["toy-x-2026-01-01-abcdef"])),
    ("tool.version", lambda r: r["tool"].__setitem__("version", "9.9.9")),
    ("tool.source_digest", lambda r: r["tool"].__setitem__("source_digest", "0" * 64)),
    ("tool.name", lambda r: r["tool"].__setitem__("name", "tcat-other")),
])
def test_a_hit_whose_provenance_differs_from_the_plan_is_refused_by_field(
        capsys, tmp_path, committed, field, edit):
    tool, calls = _counting_tool()
    store = LocalStore(tmp_path)
    tool.main(["--store", str(tmp_path)])
    aid = capsys.readouterr().out.strip()
    _rewrite_provenance(store, aid, edit)

    assert tool.main(["--store", str(tmp_path)]) == 2
    out = capsys.readouterr()
    assert out.out == "", "a refused hit prints no id"
    assert field in out.err and "nothing was reused" in out.err
    assert calls["n"] == 1

    assert tool.main(["--store", str(tmp_path), "--dry-run"]) == 2, (
        "--dry-run plans what the run would do, so it refuses too")


def test_a_matching_hit_is_still_served(capsys, tmp_path, committed):
    tool, calls = _counting_tool()
    tool.main(["--store", str(tmp_path), "--param", "species=[\"CO\", \"O2\"]"])
    tool.main(["--store", str(tmp_path), "--param", "species=[\"CO\", \"O2\"]"])
    assert calls["n"] == 1
    assert "cache hit" in capsys.readouterr().err


def test_a_durable_request_recomputes_an_ephemeral_hit_under_the_same_id(
        capsys, tmp_path, committed):
    tool, calls = _counting_tool()
    store = LocalStore(tmp_path)
    tool.main(["--store", str(tmp_path), "--ephemeral"])
    ephemeral = capsys.readouterr().out.strip()
    assert store.stat(ephemeral).durability == "ephemeral"

    tool.main(["--store", str(tmp_path)])
    durable = capsys.readouterr().out.strip()
    assert calls["n"] == 2
    assert durable == ephemeral
    assert store.stat(durable).durability == "durable"


def test_a_durable_request_recomputes_a_hit_made_by_dirty_code(capsys, tmp_path, committed):
    tool, calls = _counting_tool()
    store = LocalStore(tmp_path)
    tool.main(["--store", str(tmp_path)])
    aid = capsys.readouterr().out.strip()
    _rewrite_provenance(store, aid, lambda r: r["tool"].__setitem__("git_sha", "dirty"))

    tool.main(["--store", str(tmp_path)])
    assert calls["n"] == 2
    assert store.provenance(aid)["tool"]["git_sha"] == "abc1234"


def test_an_ephemeral_request_reuses_an_ephemeral_hit(capsys, tmp_path, committed):
    tool, calls = _counting_tool()
    tool.main(["--store", str(tmp_path), "--ephemeral"])
    tool.main(["--store", str(tmp_path), "--ephemeral"])
    assert calls["n"] == 1


# ---- autonomy level ------------------------------------------------------


def test_the_autonomy_level_is_read_from_the_environment_and_not_hashed(
        capsys, tmp_path, monkeypatch, committed):
    tool, _ = _counting_tool()
    monkeypatch.delenv(AUTONOMY_ENV, raising=False)
    tool.main(["--store", str(tmp_path / "a")])
    plain = capsys.readouterr().out.strip()

    monkeypatch.setenv(AUTONOMY_ENV, "A3")
    tool.main(["--store", str(tmp_path / "b")])
    agent = capsys.readouterr().out.strip()
    assert agent == plain, "who started a computation does not change what it is"
    assert LocalStore(tmp_path / "a").provenance(plain)["autonomy_level"] == "A1"
    assert LocalStore(tmp_path / "b").provenance(agent)["autonomy_level"] == "A3"


def test_an_autonomy_level_off_the_scale_is_refused_by_name(capsys, tmp_path, monkeypatch):
    tool, calls = _counting_tool()
    monkeypatch.setenv(AUTONOMY_ENV, "A9")
    assert tool.main(["--store", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert AUTONOMY_ENV in err and "A0" in err
    assert calls["n"] == 0


# ---- unknown parameters (opt-in) ----------------------------------------


def test_an_opted_in_tool_refuses_an_undeclared_param_key_by_name(capsys, tmp_path):
    tool, calls = _counting_tool(known_parameters={"solver", "rtol"})
    assert tool.main(["--store", str(tmp_path), "--param", "solvr=radau"]) == 2
    err = capsys.readouterr().err
    assert "solvr" in err and "rtol, solver" in err
    assert tool.main(["--store", str(tmp_path), "--dry-run", "--param", "solvr=radau"]) == 2
    assert calls["n"] == 0
    assert tool.main(["--store", str(tmp_path), "--param", "solver=radau"]) == 0


def test_a_tool_that_does_not_opt_in_accepts_any_key(capsys, tmp_path):
    tool, _ = _counting_tool()
    assert tool.main(["--store", str(tmp_path), "--param", "anything=1"]) == 0


def test_known_parameters_can_be_read_from_the_hub_declaration(capsys, tmp_path):
    from tcat_tool.declare import parameter_names

    assert "model" in parameter_names("tcat-fit")
    tool, _ = _counting_tool(name="tcat-fit", prefix="fit", known_parameters="declaration")
    assert tool.main(["--store", str(tmp_path), "--dry-run", "--param", "model=microkinetic"]) == 0
    assert tool.main(["--store", str(tmp_path), "--dry-run", "--param", "modle=microkinetic"]) == 2
    assert "modle" in capsys.readouterr().err


# ---- the public short-name helper ---------------------------------------


@pytest.mark.parametrize("text,expected", [
    ("CO-ox_Run 3", "co-ox-run-3"),
    ("--a--b--", "a-b"),
    ("", "artifact"),
    ("___", "artifact"),
])
def test_short_name_makes_any_text_a_valid_name_segment(text, expected):
    from tcat_tool.sdk import short_name

    assert short_name(text) == expected
