"""Candidate experiments.

The point being defended: the thing designed and the thing run are the SAME
representation. So candidates validate against the data standard's protocol
schema rather than a separate design-side format that would drift.
"""

from __future__ import annotations

import pytest

from tcat_analysis.doe import CRITERIA, Candidate, enumerate_grid, get_criterion, rank
from tcat_analysis.uncertainty import Ensemble

PRBS = Candidate(
    protocol="prbs",
    parameters={
        "species": "C3H8", "bit_period_s": 2.0, "n_bits": 127, "register_length": 7,
        "taps": [7, 6], "seed": 1, "low_mol_frac": 0.005, "high_mol_frac": 0.02,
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
    assert any("seed" in p.message for p in report.errors)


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
    from tcat_analysis.doe.protocols import DESIGN_SPACE
    from tcat_standard import load_schema

    schema_protocols = set(load_schema("protocol")["properties"]["protocol"]["enum"])
    assert schema_protocols == set(DESIGN_SPACE), (
        "a protocol the schema accepts but design cannot describe is a protocol "
        "that silently cannot be designed over"
    )


def test_design_space_bounds_are_absent_rather_than_guessed():
    """A guessed bound produces a designed experiment nobody can actually run."""
    space = PRBS.design_space()
    assert space["bit_period_s"]["bounds"] is None
    assert "residence time" in space["bit_period_s"]["note"]


# ---- enumeration ------------------------------------------------------


def test_grid_enumeration_produces_the_cartesian_product():
    candidates = list(enumerate_grid(
        "prbs",
        {"temperature_K": 723.0, "pressure_kPa": 101.3},
        {"bit_period_s": [1.0, 2.0, 4.0], "high_mol_frac": [0.01, 0.02]},
        fixed={"species": "C3H8", "n_bits": 127, "register_length": 7, "seed": 1,
               "low_mol_frac": 0.005},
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


# ---- criteria are plug-ins -------------------------------------------


def test_every_criterion_is_registered_with_its_requirements():
    for name, spec in CRITERIA.items():
        assert spec.name == name
        assert spec.description
        assert spec.blocked_on
        assert isinstance(spec.needs_sampled_posterior, bool)


def test_swapping_a_criterion_is_a_named_argument_not_a_code_change():
    """Which is what makes designs from different criteria comparable against the
    same posterior."""
    assert {"d-optimal", "a-optimal", "e-optimal", "eig"} <= set(CRITERIA)


def test_an_unknown_criterion_names_the_registered_ones():
    with pytest.raises(KeyError, match="d-optimal"):
        get_criterion("z-optimal")


def test_a_criterion_needing_a_posterior_refuses_an_approximation():
    """Before it does any work, and with a message that says what to do instead --
    so an asymptotic approximation is never silently treated as a posterior."""
    laplace = Ensemble(
        method="laplace", parameter_names=["k"], point_estimate=[1.0], samples=[[1.0]]
    )
    with pytest.raises(ValueError, match="needs a sampled posterior"):
        get_criterion("eig").score(laplace, PRBS)


def test_a_criterion_needing_only_second_moments_accepts_an_approximation():
    """It gets as far as the unimplemented body, which is the correct failure."""
    laplace = Ensemble(
        method="laplace", parameter_names=["k"], point_estimate=[1.0], samples=[[1.0]]
    )
    with pytest.raises(NotImplementedError, match="stub"):
        get_criterion("d-optimal").score(laplace, PRBS)


def test_rank_is_a_stub_that_says_what_it_is_blocked_on():
    ens = Ensemble(method="nuts", parameter_names=["k"], point_estimate=[1.0], samples=[[1.0]])
    with pytest.raises(NotImplementedError, match="Blocked on"):
        rank(ens, [PRBS], "eig")


def test_criteria_record_their_affiliated_backend():
    """So the mapping to discopt-doe lives in code rather than only in prose --
    see AFFILIATED-TOOLS.md."""
    assert "discopt" in CRITERIA["d-optimal"].backend
