"""Calibration interpolation.

The property that matters: a single-entry calibration works through the general
code path, with no branch. That is what makes "a fixed calibration is the
degenerate case of a drifting one" true in code rather than only in a design
document -- and it is why nothing downstream needs a special case either.
"""

from __future__ import annotations

import pytest

from tcat_analysis.sensors.interpolation import (
    InterpolationError,
    apply_rule,
    hold_constant,
    linear,
)


def _entry(when, m44=1.24e-9, sigma=3.1e-11, extra=None):
    e = {
        "valid_from": when,
        "channels": {"m44": {"sensitivity": m44, "sensitivity_sigma": sigma,
                             "units": "A/(mol/m^3)"}},
    }
    if extra:
        e.update(extra)
    return e


FIXED = [_entry("2026-09-01T09:00:00Z")]
BRACKET = [_entry("2026-09-01T09:00:00Z", 1.20e-9), _entry("2026-09-11T09:00:00Z", 1.30e-9)]


# ---- the degenerate case ----------------------------------------------


@pytest.mark.parametrize("rule", ["hold_constant", "linear"])
def test_a_single_entry_calibration_works_under_every_rule(rule):
    """No branch, no special case, under either rule."""
    got = apply_rule(rule, FIXED, "2026-09-05T12:00:00Z")
    assert got["channels"]["m44"]["sensitivity"] == pytest.approx(1.24e-9)


@pytest.mark.parametrize("rule", ["hold_constant", "linear"])
def test_switching_rules_cannot_break_a_fixed_calibration(rule):
    """The property that makes the general shape safe to adopt before it is needed."""
    assert apply_rule(rule, FIXED, "2026-12-01T00:00:00Z") == hold_constant(
        FIXED, "2026-12-01T00:00:00Z"
    )


# ---- hold_constant ----------------------------------------------------


def test_hold_constant_is_a_step_function():
    """A calibration is measured at an instant and asserted to hold until the next
    measurement. Interpolating invents values nobody observed."""
    assert hold_constant(BRACKET, "2026-09-06T00:00:00Z")["channels"]["m44"][
        "sensitivity"
    ] == pytest.approx(1.20e-9)
    assert hold_constant(BRACKET, "2026-09-12T00:00:00Z")["channels"]["m44"][
        "sensitivity"
    ] == pytest.approx(1.30e-9)


def test_hold_constant_uses_the_entry_valid_at_the_boundary():
    assert hold_constant(BRACKET, "2026-09-11T09:00:00Z")["channels"]["m44"][
        "sensitivity"
    ] == pytest.approx(1.30e-9)


def test_out_of_order_entries_are_sorted_not_trusted():
    assert hold_constant(list(reversed(BRACKET)), "2026-09-06T00:00:00Z")["channels"][
        "m44"
    ]["sensitivity"] == pytest.approx(1.20e-9)


def test_extrapolating_before_the_first_entry_is_refused():
    """A judgement call, so it is refused rather than guessed."""
    with pytest.raises(InterpolationError, match="no calibration entry is valid"):
        hold_constant(BRACKET, "2026-08-01T00:00:00Z")


def test_an_expired_entry_with_no_successor_is_refused():
    entries = [_entry("2026-09-01T09:00:00Z", extra={"valid_until": "2026-09-02T09:00:00Z"})]
    with pytest.raises(InterpolationError, match="expired"):
        hold_constant(entries, "2026-09-05T00:00:00Z")


def test_an_empty_calibration_is_refused():
    with pytest.raises(InterpolationError, match="no entries"):
        hold_constant([], "2026-09-05T00:00:00Z")


# ---- linear -----------------------------------------------------------


def test_linear_interpolates_the_midpoint():
    got = linear(BRACKET, "2026-09-06T09:00:00Z")  # exactly halfway
    assert got["channels"]["m44"]["sensitivity"] == pytest.approx(1.25e-9)
    assert got["interpolated"] is True
    assert got["interpolated_between"] == [BRACKET[0]["valid_from"], BRACKET[1]["valid_from"]]


def test_linear_interpolates_uncertainty_too():
    entries = [_entry("2026-09-01T09:00:00Z", sigma=2.0e-11),
               _entry("2026-09-11T09:00:00Z", sigma=4.0e-11)]
    got = linear(entries, "2026-09-06T09:00:00Z")
    assert got["channels"]["m44"]["sensitivity_sigma"] == pytest.approx(3.0e-11)


def test_linear_degenerates_to_hold_constant_past_the_last_entry():
    assert linear(BRACKET, "2026-10-01T00:00:00Z")["channels"]["m44"][
        "sensitivity"
    ] == pytest.approx(1.30e-9)


def test_a_channel_present_in_only_one_bracket_is_refused():
    """Means the instrument configuration changed between calibrations. That is a
    conversation with the instrument owner, not an interpolation."""
    a = _entry("2026-09-01T09:00:00Z")
    b = _entry("2026-09-11T09:00:00Z")
    b["channels"]["m28"] = {"sensitivity": 1.1e-9, "units": "A/(mol/m^3)"}
    with pytest.raises(InterpolationError, match="appear in only one"):
        linear([a, b], "2026-09-06T09:00:00Z")


def test_differing_artifact_references_cannot_be_interpolated():
    """Two fragmentation matrices cannot be averaged. Interpolating a reference to
    an artifact is meaningless, so the ambiguity is surfaced."""
    a = _entry("2026-09-01T09:00:00Z", extra={"fragmentation_matrix_ref": "art://frag-a-2026-09-01-aaaaaa"})
    b = _entry("2026-09-11T09:00:00Z", extra={"fragmentation_matrix_ref": "art://frag-b-2026-09-11-bbbbbb"})
    with pytest.raises(InterpolationError, match="cannot be interpolated"):
        linear([a, b], "2026-09-06T09:00:00Z")


def test_a_shared_artifact_reference_passes_through():
    ref = "art://frag-a-2026-09-01-aaaaaa"
    a = _entry("2026-09-01T09:00:00Z", extra={"fragmentation_matrix_ref": ref})
    b = _entry("2026-09-11T09:00:00Z", extra={"fragmentation_matrix_ref": ref})
    assert linear([a, b], "2026-09-06T09:00:00Z")["fragmentation_matrix_ref"] == ref


# ---- timestamps -------------------------------------------------------


def test_naive_timestamps_are_refused():
    with pytest.raises(InterpolationError, match="no timezone"):
        hold_constant([_entry("2026-09-01T09:00:00")], "2026-09-05T12:00:00Z")


def test_non_utc_offsets_are_handled():
    """A PSU export in local time and a BNL export in UTC must compare correctly."""
    entries = [_entry("2026-09-01T05:00:00-04:00")]  # 09:00Z
    assert hold_constant(entries, "2026-09-01T09:00:00Z")


def test_an_unknown_rule_names_the_known_ones():
    with pytest.raises(InterpolationError, match="hold_constant"):
        apply_rule("cubic_spline", FIXED, "2026-09-05T12:00:00Z")
