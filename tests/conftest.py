"""Shared fixtures for the analysis hub.

Every test gets its own store under ``tmp_path``, so nothing touches the real
one at ``$TCAT_STORE`` or ``~/.tcat/store``.
"""

from __future__ import annotations

import pytest

from tcat_analysis.sdk.store import LocalStore


@pytest.fixture
def store(tmp_path) -> LocalStore:
    return LocalStore(tmp_path / "store", site="test-site")


@pytest.fixture
def committed(store):
    """Commit a small artifact and return (store, artifact_id).

    Goes through the real provenance writer, so the fixture also asserts that a
    record we build validates against the data standard -- if it did not, every
    test using this would fail at setup, which is the right place to find out.
    """
    from tcat_analysis.sdk import provenance as prov

    aid = "canon-fixture-2026-08-20-aaaaaa"
    with store.staging() as work:
        (work / "data.csv").write_text("time_s,m44\n0.0,1.2e-9\n", encoding="utf-8")
        prov.write_record(
            prov.build_record(tool_version="0.0.0",
                artifact_id=aid,
                tool_name="tcat-ingest",
                inputs=[],
                parameters={"converter": "ms-csv"},
                durability="durable",
                site=store.site,
            ),
            work,
        )
        store.put(work, aid, durability="durable")
    return store, aid
