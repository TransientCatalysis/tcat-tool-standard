"""The local store, and the guarantee the whole cache rests on.

The important test in this file is ``test_a_killed_write_leaves_no_artifact``.
Everything else in the design assumes that an artifact either does not exist or
is complete. If that breaks, a solver killed at hour six leaves a truncated
result under a valid id, every downstream consumer reads it, content addressing
insists it is exactly what it claims to be, and nothing reports a problem. That
is the worst failure available here, because it is silent and it propagates.
"""

from __future__ import annotations

import json

import pytest

from tcat_tool.sdk import provenance as prov
from tcat_tool.sdk.store import ArtifactStore, LocalStore


def _stage(store, aid, *, durability="durable", payload=b"x", tool="tcat-ingest",
           inputs=(), parameters=None, replace=False):
    with store.staging() as work:
        (work / "data.csv").write_bytes(payload)
        prov.write_record(
            prov.build_record(tool_version="0.0.0",
                artifact_id=aid,
                tool_name=tool,
                inputs=list(inputs),
                parameters=dict(parameters or {}),
                durability=durability,
                site=store.site,
            ),
            work,
        )
        store.put(work, aid, durability=durability, replace=replace)


# ---- the interface ----------------------------------------------------


def test_local_store_satisfies_the_protocol(store):
    """A structural check, so a signature drift is caught here rather than by a
    backend that fails to substitute later."""
    assert isinstance(store, ArtifactStore)


def test_the_protocol_has_exactly_four_methods():
    """'Resist adding to it' as an assertion rather than a comment. Every method
    added is one every future backend must implement, and the pressure to add is
    constant."""
    surface = {m for m in vars(ArtifactStore) if not m.startswith("_")}
    assert surface == {"exists", "get", "put", "stat"}


# ---- round trip -------------------------------------------------------


def test_put_get_exists_stat(store):
    aid = "canon-x-2026-08-20-abc123"
    assert not store.exists(aid)
    _stage(store, aid, payload=b"time_s,m44\n0.0,1e-9\n")
    assert store.exists(aid)

    path = store.get(aid)
    assert (path / "data.csv").is_file()

    meta = store.stat(aid)
    assert meta.artifact_id == aid
    assert meta.n_files == 2, "payload plus its provenance record"
    assert meta.size_bytes > 0
    assert meta.sites == ["test-site"]
    assert meta.durability == "durable"
    assert not meta.is_ephemeral


def test_get_on_a_missing_artifact_says_what_to_do(store):
    with pytest.raises(KeyError, match="not in the store"):
        store.get("fit-nope-2026-08-20-abcdef")


def test_malformed_ids_fail_at_the_store_boundary(store):
    """Rather than creating a directory named after a typo."""
    with pytest.raises(ValueError):
        store.exists("not-an-artifact-id")


# ---- the atomicity guarantee -----------------------------------------


def test_a_killed_write_leaves_no_artifact(store):
    """The guarantee the cache rests on.

    Simulates a solver dying mid-write: the payload is in the staging directory
    but was never committed. Nothing must be visible.
    """
    aid = "fit-interrupted-2026-08-20-abc123"
    tmp = store._incoming()
    tmp.mkdir(parents=True)
    (tmp / "partial.csv").write_text("time_s,m44\n0.0,", encoding="utf-8")  # truncated

    assert not store.exists(aid)
    assert not store.path_for(aid).exists()
    with pytest.raises(KeyError):
        store.get(aid)


def test_an_artifact_without_provenance_does_not_exist(store):
    """A hand-created directory must not masquerade as a computed result."""
    aid = "fit-handmade-2026-08-20-abc123"
    target = store.path_for(aid)
    target.mkdir(parents=True)
    (target / "data.csv").write_text("x\n", encoding="utf-8")
    assert not store.exists(aid)


def test_put_refuses_a_payload_with_no_provenance(store, tmp_path):
    """Every tool writes a record on every run, so its absence means the tool did
    not finish."""
    orphan = tmp_path / "orphan"
    orphan.mkdir()
    (orphan / "data.csv").write_text("x\n", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="provenance"):
        store.put(orphan, "canon-x-2026-08-20-abc123", durability="durable")


def test_put_refuses_a_bare_file(store, tmp_path):
    lone = tmp_path / "data.csv"
    lone.write_text("x\n", encoding="utf-8")
    with pytest.raises(NotADirectoryError, match="directories"):
        store.put(lone, "canon-x-2026-08-20-abc123", durability="durable")


def test_put_across_filesystems_still_commits_atomically(store, tmp_path, monkeypatch):
    """When rename fails (a different filesystem), the copy goes to a staging dir
    and THEN renames -- so the transfer is not atomic but the commit still is."""
    import os

    aid = "canon-crossfs-2026-08-20-abc123"
    source = tmp_path / "elsewhere"
    source.mkdir()
    (source / "data.csv").write_text("x\n", encoding="utf-8")
    prov.write_record(
        prov.build_record(tool_version="0.0.0",
            artifact_id=aid, tool_name="tcat-ingest", inputs=[], parameters={},
            durability="durable",
        ),
        source,
    )

    real_rename = os.rename
    calls = {"n": 0}

    def flaky_rename(a, b):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError(18, "Invalid cross-device link")
        return real_rename(a, b)

    monkeypatch.setattr(os, "rename", flaky_rename)
    store.put(source, aid, durability="durable")
    assert store.exists(aid)


# ---- durability -------------------------------------------------------


def test_durability_must_be_one_of_two_values(store, tmp_path):
    d = tmp_path / "p"
    d.mkdir()
    (d / "data.csv").write_text("x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="marked at creation"):
        store.put(d, "canon-x-2026-08-20-abc123", durability="probably")


def test_ephemeral_artifacts_are_identifiable_after_the_fact(store):
    """Which is the point of marking it at creation: without it, nothing can tell
    solver scratch from a fitted result, and gigabytes of scratch get shipped
    between institutions."""
    _stage(store, "fit-eph-2026-08-20-abc123", durability="ephemeral")
    _stage(store, "fit-dur-2026-08-20-abcdef", durability="durable")
    assert store.stat("fit-eph-2026-08-20-abc123").is_ephemeral
    assert not store.stat("fit-dur-2026-08-20-abcdef").is_ephemeral


# ---- caching ----------------------------------------------------------


def test_committing_the_same_id_twice_is_a_no_op(store):
    """An identical id is an identical computation, so this is a cache hit rather
    than a conflict -- and re-writing would open a window in which the artifact
    does not exist."""
    aid = "canon-x-2026-08-20-abc123"
    _stage(store, aid, payload=b"first")
    first = (store.get(aid) / "data.csv").read_bytes()
    _stage(store, aid, payload=b"first")
    assert (store.get(aid) / "data.csv").read_bytes() == first
    # DIFFERENT bytes under one deterministic id are a defect, not a cache hit
    # (contract 0.7.0, #22): refused, and the committed payload is untouched.
    from tcat_tool.sdk.store.local import ArtifactCollision

    with pytest.raises(ArtifactCollision):
        _stage(store, aid, payload=b"second")
    assert (store.get(aid) / "data.csv").read_bytes() == first


def test_a_forced_commit_replaces_the_committed_payload(store):
    """--force promises recompute-and-replace. Without replace semantics a forced
    run recomputes and then silently keeps the stale payload, which is the one
    way a tool bug fix cannot reach the store."""
    aid = "canon-x-2026-08-20-abc123"
    _stage(store, aid, payload=b"buggy")
    _stage(store, aid, payload=b"fixed", replace=True)
    assert (store.get(aid) / "data.csv").read_bytes() == b"fixed"
    assert store.exists(aid)
    leftovers = [p.name for p in store.get(aid).parent.iterdir()
                 if p.name.startswith(".")]
    assert leftovers == []


# ---- maintenance ------------------------------------------------------


def test_iter_ids_lists_only_committed_artifacts(store):
    _stage(store, "canon-a-2026-08-20-aaaaaa")
    _stage(store, "fit-b-2026-08-20-bbbbbb")
    tmp = store._incoming()
    tmp.mkdir(parents=True)
    (tmp / "junk").write_text("x", encoding="utf-8")

    ids = set(store.iter_ids())
    assert ids == {"canon-a-2026-08-20-aaaaaa", "fit-b-2026-08-20-bbbbbb"}
    assert set(store.iter_ids("fit")) == {"fit-b-2026-08-20-bbbbbb"}


def test_sweep_removes_abandoned_writes_but_not_artifacts(store):
    _stage(store, "canon-a-2026-08-20-aaaaaa")
    for _ in range(3):
        store._incoming().mkdir(parents=True)
    report = store.sweep_incoming(min_age_s=0)
    assert len(report.removed) == 3
    assert store.exists("canon-a-2026-08-20-aaaaaa")


def test_sweep_never_removes_a_live_runs_staging_directory(store):
    """The reproduced defect: a sweep during a run deleted its scratch, and the
    run then failed at its commit. A live owner on this host keeps it, at any age."""
    import time

    with store.staging() as workdir:
        (workdir / "partial.csv").write_text("x\n", encoding="utf-8")
        report = store.sweep_incoming(min_age_s=0, now=time.time() + 10 * 365 * 86400)
        assert workdir.is_dir(), "the live run's scratch survived the sweep"
        assert report.removed == []
        assert len(report.skipped) == 1 and "live" in report.skipped[0][1]
    assert not any((store.root / ".incoming").iterdir()), "the owner record goes with the run"


def test_sweep_removes_a_write_whose_owner_process_is_gone(store, monkeypatch):
    import json
    import socket

    tmp = store._incoming()
    tmp.mkdir(parents=True)
    tmp.with_name(tmp.name + ".owner").write_text(json.dumps(
        {"pid": 999999, "host": socket.gethostname(), "started": 0}), encoding="utf-8")
    monkeypatch.setattr("tcat_tool.sdk.store.local._pid_alive", lambda pid: False)
    report = store.sweep_incoming()
    assert report.removed == [tmp.name]
    assert not tmp.with_name(tmp.name + ".owner").exists()


def test_sweep_skips_a_young_write_it_cannot_attribute(store):
    import json

    unowned = store._incoming()
    unowned.mkdir(parents=True)
    remote = store._incoming()
    remote.mkdir(parents=True)
    remote.with_name(remote.name + ".owner").write_text(json.dumps(
        {"pid": 1, "host": "another-host.invalid", "started": __import__("time").time()}),
        encoding="utf-8")
    report = store.sweep_incoming()
    assert report.removed == []
    reasons = dict(report.skipped)
    assert "no owner record" in reasons[unowned.name]
    assert "another-host.invalid" in reasons[remote.name]


def test_tcat_store_sweep_reports_what_it_skipped(store, capsys):
    from tcat_tool.tools.store_cli import main

    with store.staging():
        assert main(["--store", str(store.root), "sweep", "--min-age-hours", "0"]) == 0
    err = capsys.readouterr().err
    assert "skipped" in err and "live" in err
    assert "removed 0" in err


def test_store_root_comes_from_the_environment(tmp_path, monkeypatch):
    """So tools do not each invent their own flag, and a job script can point the
    whole pipeline at scratch with one variable."""
    monkeypatch.setenv("TCAT_STORE", str(tmp_path / "from-env"))
    assert LocalStore().root == tmp_path / "from-env"
