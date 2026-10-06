"""Provenance records and chain walking.

``test_a_record_validates_against_the_data_standard`` is the only place the two
repositories are wired together, and it is the test that would catch the two
drifting apart -- which matters because the analysis hub changes constantly and
the data standard is supposed not to.
"""

from __future__ import annotations

import pytest

from tcat_tool.sdk import provenance as prov
from tcat_data.validate import ValidationError, validate_provenance


def _commit(store, aid, *, tool="tcat-fit", inputs=(), durability="durable"):
    with store.staging() as work:
        (work / "out.csv").write_text("x\n", encoding="utf-8")
        prov.write_record(
            prov.build_record(tool_version="0.0.0",
                artifact_id=aid, tool_name=tool, inputs=list(inputs),
                parameters={}, durability=durability, site=store.site,
            ),
            work,
        )
        store.put(work, aid, durability=durability)


# ---- the record -------------------------------------------------------


def test_a_record_validates_against_the_data_standard():
    """The seam between the two repositories. If this fails, one moved."""
    record = prov.build_record(tool_version="0.0.0",
        artifact_id="fit-x-2026-08-20-abc123",
        tool_name="tcat-fit",
        inputs=["conc-x-2026-08-20-aaaaaa"],
        parameters={"solver": "radau", "rtol": 1e-8},
        durability="durable",
    )
    assert validate_provenance(record).ok


def test_the_tool_stamps_its_own_version_and_code_identity():
    """Never trust manual logging -- it is the first thing to rot."""
    record = prov.build_record(tool_version="0.0.0",
        artifact_id="fit-x-2026-08-20-abc123", tool_name="tcat-fit",
        inputs=[], parameters={}, durability="durable",
    )
    assert record["tool"]["version"]
    assert record["tool"]["git_sha"] in {"dirty", "unknown"} or len(record["tool"]["git_sha"]) >= 7
    assert record["data_schema_version"]


def test_timestamps_are_utc():
    record = prov.build_record(tool_version="0.0.0",
        artifact_id="fit-x-2026-08-20-abc123", tool_name="tcat-fit",
        inputs=[], parameters={}, durability="durable",
    )
    assert record["created_at"].endswith("Z")


def test_environment_is_optional_and_off_by_default():
    """On every ephemeral intermediate it is noise on the artifacts nobody audits."""
    plain = prov.build_record(tool_version="0.0.0",
        artifact_id="fit-x-2026-08-20-abc123", tool_name="tcat-fit",
        inputs=[], parameters={}, durability="ephemeral",
    )
    rich = prov.build_record(tool_version="0.0.0",
        artifact_id="fit-x-2026-08-20-abc123", tool_name="tcat-fit",
        inputs=[], parameters={}, durability="durable", include_environment=True,
    )
    assert "environment" not in plain
    assert rich["environment"]["python"]


def test_a_durable_record_names_the_library_versions_that_ran(tmp_path):
    """A jax or scipy release can move a number under an unchanged artifact id,
    because identity hashes our source and not theirs; the record is how a
    disputed number is traced to the library that moved."""
    from importlib import metadata

    import jsonschema  # noqa: F401 -- imported, so it ran in this process

    record = prov.build_record(tool_version="0.0.0",
        artifact_id="fit-x-2026-08-20-abc123", tool_name="tcat-fit",
        inputs=[], parameters={}, durability="durable", include_environment=True,
    )
    packages = record["environment"]["packages"]
    assert packages["jsonschema"] == metadata.version("jsonschema")
    assert all(isinstance(v, str) and v for v in packages.values())
    prov.write_record(record, tmp_path)  # validates against the schema first


def test_an_invalid_record_is_never_written(tmp_path):
    """Validation happens before writing, so a bad record cannot reach the store."""
    bad = {"artifact_id": "fit-x-2026-08-20-abc123"}  # missing everything else
    with pytest.raises(ValidationError):
        prov.write_record(bad, tmp_path)
    assert not (tmp_path / "provenance.json").exists()


def test_write_then_read_round_trips(tmp_path):
    record = prov.build_record(tool_version="0.0.0",
        artifact_id="fit-x-2026-08-20-abc123", tool_name="tcat-fit",
        inputs=["conc-x-2026-08-20-aaaaaa"], parameters={"method": "laplace"},
        durability="durable",
    )
    prov.write_record(record, tmp_path)
    assert prov.read_record(tmp_path) == record


def test_the_interpolation_rule_is_recordable_as_a_parameter():
    """So the choice is auditable rather than buried in code."""
    record = prov.build_record(tool_version="0.0.0",
        artifact_id="conc-x-2026-08-20-abc123", tool_name="tcat-calibrate",
        inputs=["canon-x-2026-08-20-aaaaaa", "cal-y-2026-08-20-bbbbbb"],
        parameters={"interpolation": "hold_constant"}, durability="durable",
    )
    assert validate_provenance(record).ok
    assert record["parameters"]["interpolation"] == "hold_constant"


def test_a_derived_artifact_cites_both_signal_and_calibration():
    """The pairing that is the entire audit story: it is what lets one calibration
    id be swapped to re-derive every affected trace."""
    record = prov.build_record(tool_version="0.0.0",
        artifact_id="conc-x-2026-08-20-abc123", tool_name="tcat-calibrate",
        inputs=["canon-x-2026-08-20-aaaaaa", "cal-msq1-2026-08-20-bbbbbb"],
        parameters={}, durability="durable",
    )
    assert len(record["inputs"]) == 2
    assert any(i.startswith("cal-") for i in record["inputs"])


# ---- chain walking ----------------------------------------------------


def test_chain_walks_back_to_the_raw_boundary(store):
    _commit(store, "canon-x-2026-08-20-aaaaaa", tool="tcat-ingest")
    _commit(store, "cal-y-2026-08-20-bbbbbb", tool="tcat-calibrate")
    _commit(store, "conc-x-2026-08-20-cccccc", tool="tcat-calibrate",
            inputs=["canon-x-2026-08-20-aaaaaa", "cal-y-2026-08-20-bbbbbb"])
    _commit(store, "fit-x-2026-08-20-dddddd", tool="tcat-fit",
            inputs=["conc-x-2026-08-20-cccccc"])

    tree = prov.chain(store, "fit-x-2026-08-20-dddddd")
    assert tree["artifact_id"] == "fit-x-2026-08-20-dddddd"

    conc = tree["inputs"][0]
    assert conc["artifact_id"] == "conc-x-2026-08-20-cccccc"

    leaves = {n["artifact_id"] for n in conc["inputs"]}
    assert leaves == {"canon-x-2026-08-20-aaaaaa", "cal-y-2026-08-20-bbbbbb"}, (
        "the calibration must appear in the chain, not just the signal"
    )


def test_a_missing_ancestor_is_reported_not_hidden(store):
    """A silently-truncated chain would look complete, which is worse than a
    visible gap."""
    _commit(store, "fit-x-2026-08-20-dddddd", inputs=["conc-gone-2026-08-20-cccccc"])
    tree = prov.chain(store, "fit-x-2026-08-20-dddddd")
    assert tree["inputs"][0]["missing"] is True


def test_chain_on_an_absent_artifact_is_a_missing_leaf(store):
    assert prov.chain(store, "fit-nope-2026-08-20-abcdef")["missing"] is True


def test_a_hand_edited_cycle_does_not_hang(store):
    """Cycles are impossible by construction -- an id is a hash of its inputs, so
    an artifact cannot be its own ancestor. The guard exists because a hand-edited
    record could produce one, and an infinite loop in the tool that explains what
    happened is a bad way to find out."""
    import json

    aid = "fit-self-2026-08-20-aaaaaa"
    _commit(store, aid)
    path = store.get(aid) / "provenance.json"
    record = json.loads(path.read_text())
    record["inputs"] = [aid]
    path.write_text(json.dumps(record))

    tree = prov.chain(store, aid)
    assert tree["inputs"][0].get("cycle") is True
