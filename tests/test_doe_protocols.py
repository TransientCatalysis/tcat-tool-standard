"""Candidate experiments.

The point being defended: the thing designed and the thing run are the SAME
representation. So candidates validate against the data standard's protocol
schema rather than a separate design-side format that would drift.
"""

from __future__ import annotations

import pytest

from tcat_analysis.sdk.protocols import Candidate, enumerate_grid

PRBS = Candidate(
    protocol="prbs",
    parameters={
        "species": "C3H8", "low_mol_frac": 0.005, "high_mol_frac": 0.02,
        "waveform": {
            "form": "lfsr", "register_length": 7, "taps": [7, 6], "seed": 1,
            "bit_period_s": 2.0, "n_bits": 127,
        },
    },
    base_conditions={"temperature_K": 723.0, "pressure_kPa": 101.3},
)


def test_a_candidate_validates_against_the_data_standard():
    """One representation, not two. If design had its own schema, the designed and
    the executed experiment would drift apart and closing the loop would need a
    translator."""
    assert PRBS.validate().ok


def test_an_incomplete_candidate_fails_the_same_schema_real_data_does():
    bad = Candidate(protocol="prbs", parameters={"species": "C3H8"},
                    base_conditions={"temperature_K": 723.0, "pressure_kPa": 101.3})
    report = bad.validate()
    assert not report.ok
    assert any("waveform" in p.message for p in report.errors)


def test_round_trip_through_a_dict():
    assert Candidate.from_dict(PRBS.to_dict()).to_dict() == PRBS.to_dict()


def test_chemical_looping_is_a_multi_pulse_candidate():
    """The M6 milestone's held-out target: an extended propane pulse followed by
    an extended O2 re-oxidation pulse."""
    looping = Candidate(
        protocol="multi_pulse",
        parameters={
            "segments": [
                {"species": "C3H8", "duration_s": 120.0, "mol_frac": 0.05, "label": "reduction"},
                {"species": "He", "duration_s": 30.0, "mol_frac": 1.0, "label": "purge"},
                {"species": "O2", "duration_s": 180.0, "mol_frac": 0.10, "label": "reoxidation"},
            ],
            "cycles": 3,
        },
        base_conditions={"temperature_K": 723.0, "pressure_kPa": 101.3},
    )
    assert looping.validate().ok


def test_describe_is_readable():
    text = PRBS.describe()
    assert "prbs" in text and "723" in text


# ---- design space -----------------------------------------------------


def test_every_protocol_declares_a_design_space():
    from tcat_analysis.sdk.protocols import DESIGN_SPACE
    from tcat_standard import load_schema

    schema_protocols = set(load_schema("protocol")["properties"]["protocol"]["enum"])
    assert schema_protocols == set(DESIGN_SPACE), (
        "a protocol the schema accepts but design cannot describe is a protocol "
        "that silently cannot be designed over"
    )


def test_design_space_bounds_are_absent_rather_than_guessed():
    """A guessed bound produces a designed experiment nobody can actually run."""
    space = PRBS.design_space()
    assert space["waveform.bit_period_s"]["bounds"] is None
    assert "residence time" in space["waveform.bit_period_s"]["note"]


# ---- enumeration ------------------------------------------------------


def test_grid_enumeration_produces_the_cartesian_product():
    candidates = list(enumerate_grid(
        "prbs",
        {"temperature_K": 723.0, "pressure_kPa": 101.3},
        {"waveform.bit_period_s": [1.0, 2.0, 4.0], "high_mol_frac": [0.01, 0.02]},
        fixed={"species": "C3H8", "low_mol_frac": 0.005,
               "waveform.form": "lfsr", "waveform.n_bits": 127,
               "waveform.register_length": 7, "waveform.taps": [7, 6],
               "waveform.seed": 1},
    ))
    assert len(candidates) == 6
    assert all(c.validate().ok for c in candidates)


def test_a_grid_can_generate_nonsense_so_candidates_must_be_validated():
    """Documented rather than silently prevented: a pulse wider than its own period
    is a legal grid point and a physically meaningless experiment."""
    candidates = list(enumerate_grid(
        "pulse_train",
        {"temperature_K": 723.0, "pressure_kPa": 101.3},
        {"period_s": [1.0], "width_s": [5.0]},
        fixed={"species": "O2", "amplitude_mol_frac": 0.02, "count": 10},
    ))
    # The schema does not catch it -- it is a relationship between two fields, not
    # a field constraint -- which is exactly why the docstring says to validate
    # before proposing and why a criterion has to respect the relationship.
    assert candidates[0].parameters["width_s"] > candidates[0].parameters["period_s"]

# ---- criteria live in the hub's capability registry now ----------------
#
# The criterion implementations moved out of this repository: the hub declares the
# NAMES (because they are hashed into artifact ids) and a spoke implements them.
# See tests/test_declarations.py for the registry checks, and
# `tcat-tools capabilities design-criteria` for what each one needs.


def test_the_criteria_a_design_tool_accepts_are_declared_in_the_hub():
    """The parameter's legal values come from a capability registry rather than a
    Python dict, so adding one is a reviewable contract change -- which it must be,
    since the value ends up in an artifact id."""
    from tcat_analysis.declare import capability_values, tool

    params = {p["name"]: p for p in tool("tcat-design")["parameters"]}
    assert params["criterion"]["capability"] == "design-criteria"
    assert {"d-optimal", "a-optimal", "e-optimal", "eig"} <= set(
        capability_values("design-criteria")
    )


def test_criteria_declare_whether_they_need_a_sampled_posterior():
    """So an implementation can refuse an asymptotic ensemble before doing any
    work, rather than silently treating a Laplace approximation as a posterior."""
    from tcat_analysis.declare import capability

    entries = {e["name"]: e for e in capability("design-criteria")["entries"]}
    assert entries["eig"]["needs_sampled_posterior"] is True
    assert entries["d-optimal"]["needs_sampled_posterior"] is False
