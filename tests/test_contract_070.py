"""Contract 0.7.0: what an id promises, and a record that names no machine.

PI decisions of 2026-10-11 on #16, #17, #18 and #22.
"""

from __future__ import annotations

import argparse
import json

import pytest

from tcat_data import validate_provenance

from tcat_tool.sdk import provenance as prov
from tcat_tool.sdk.contract import Tool
from tcat_tool.sdk.store.local import ArtifactCollision, LocalStore, payload_digest


def _record(aid, **extra):
    return prov.build_record(tool_version="0.0.0", artifact_id=aid, tool_name="tcat-fit",
                             inputs=[], parameters={}, durability="durable", **extra)


def _commit(store, aid, payload: bytes, **extra):
    with store.staging() as work:
        (work / "data.csv").write_bytes(payload)
        prov.write_record(_record(aid, content_sha256=payload_digest(work), **extra), work)
        store.put(work, aid, durability="durable")


# ---- provenance (#17, #16, #22) -------------------------------------------


def test_a_record_names_the_architecture_and_not_the_machine():
    record = _record("fit-x-2026-10-12-abc123")
    assert "host" not in record
    assert record["arch"] and record["determinism"] == "deterministic"
    assert validate_provenance(record).ok


def test_the_tools_own_digest_is_recorded_beside_the_combined_one():
    record = _record("fit-x-2026-10-12-abc123", source_digest="ab" * 32, package_digest="cd" * 32)
    assert record["tool"]["package_digest"] == "cd" * 32
    assert record["tool"]["source_digest"] == "ab" * 32
    assert validate_provenance(record).ok


def test_payload_digest_ignores_the_record_and_realizations(tmp_path):
    (tmp_path / "data.csv").write_bytes(b"x")
    d = payload_digest(tmp_path)
    (tmp_path / "provenance.json").write_text("{}")
    (tmp_path / "realizations" / "abc").mkdir(parents=True)
    (tmp_path / "realizations" / "abc" / "data.csv").write_bytes(b"y")
    assert payload_digest(tmp_path) == d
    (tmp_path / "data.csv").write_bytes(b"xx")
    assert payload_digest(tmp_path) != d


# ---- the store's collision rule (#22) --------------------------------------


@pytest.fixture
def store(tmp_path):
    return LocalStore(tmp_path / "store", site="test-site")


def test_identical_bytes_under_one_id_are_a_cache_hit(store):
    aid = "fit-x-2026-10-12-abc123"
    _commit(store, aid, b"same")
    _commit(store, aid, b"same")
    assert (store.get(aid) / "data.csv").read_bytes() == b"same"
    assert not (store.get(aid) / "realizations").exists()


def test_a_deterministic_id_with_different_bytes_is_refused(store):
    aid = "fit-x-2026-10-12-abc123"
    _commit(store, aid, b"first")
    with pytest.raises(ArtifactCollision, match="one id must mean one result"):
        _commit(store, aid, b"second")
    assert (store.get(aid) / "data.csv").read_bytes() == b"first"       # nothing written


def test_a_stochastic_id_keeps_its_realizations_side_by_side(store):
    aid = "fit-x-2026-10-12-abc123"
    _commit(store, aid, b"first", determinism="stochastic")
    _commit(store, aid, b"second", determinism="stochastic")
    primary = store.get(aid)
    assert (primary / "data.csv").read_bytes() == b"first"               # get() returns the first
    slots = sorted((primary / "realizations").iterdir())
    assert len(slots) == 1
    rec = json.loads((slots[0] / "provenance.json").read_text())
    assert rec["determinism"] == "stochastic" and slots[0].name == rec["content_sha256"][:12]
    assert (slots[0] / "data.csv").read_bytes() == b"second"


# ---- durability (#18) -------------------------------------------------------


class _Identity:
    own_digest = "0" * 64
    def __init__(self, sha): self._sha = sha
    def dirty_repositories(self): return []
    def git_sha(self): return self._sha


@pytest.mark.parametrize("sha, expected", [("4c1a09e", "durable"), ("unknown", "ephemeral")])
def test_no_git_metadata_mints_ephemeral_like_a_dirty_tree(sha, expected, capsys):
    tool = Tool(name="tcat-toy", prefix="toy", help="h", run=None, spoke="tcat-analysis-test",
                version="0.1.0", stub_reason="test")
    tool.__dict__["_identity"] = _Identity(sha)
    assert tool._durability(argparse.Namespace(durability=None)) == expected
    if expected == "ephemeral":
        assert "no git metadata" in capsys.readouterr().err


def test_a_tool_declares_its_determinism_and_defaults_to_deterministic():
    tool = Tool(name="tcat-toy", prefix="toy", help="h", run=None, spoke="s", version="0.1.0",
                stub_reason="test")
    assert tool.determinism == "deterministic"
    assert Tool(name="tcat-toy", prefix="toy", help="h", run=None, spoke="s", version="0.1.0",
                stub_reason="test", determinism="stochastic").determinism == "stochastic"


def test_a_run_may_record_itself_stochastic_over_the_tools_declaration(tmp_path, capsys):
    """Stage 2 of #22: the tool measured machine sensitivity on THIS run."""
    def run(ctx):
        (ctx.workdir / "out.csv").write_text("value\n42\n", encoding="utf-8")
        ctx.determinism = "stochastic"

    def quiet(ctx):
        (ctx.workdir / "out.csv").write_text("value\n42\n", encoding="utf-8")

    for body, expected in ((run, "stochastic"), (quiet, "deterministic")):
        tool = Tool(name="tcat-toy", prefix="toy", help="h", run=body, spoke="tcat-analysis-test",
                    version="0.1.0")
        store = LocalStore(tmp_path / expected)
        tool.main(["--store", str(store.root), "--param", f"which={expected}"])
        aid = capsys.readouterr().out.strip()
        record = json.loads((store.get(aid) / "provenance.json").read_text())
        assert record["determinism"] == expected
