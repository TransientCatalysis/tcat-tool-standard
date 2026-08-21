"""Interpolation between time-indexed calibration entries. WORKING.

Small, and load-bearing out of proportion to its size. This is the module that
makes "a fixed calibration is the degenerate case of a drifting one" true in code
rather than in a design document: every rule here handles a single-entry
calibration without a branch, so nothing downstream needs one either.

The chosen rule is recorded in provenance by ``tcat-calibrate``, which is what
makes ``hold_constant`` versus ``linear`` an auditable decision producing
distinct artifacts, rather than a default nobody can find later.
"""

from __future__ import annotations

import bisect
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence


class InterpolationError(ValueError):
    """The calibration cannot be evaluated at the requested time."""


def _parse(stamp: str) -> datetime:
    """Parse an ISO 8601 UTC timestamp. Naive stamps are rejected upstream by the
    schema; rejected again here because this module is also called directly."""
    text = stamp.replace("Z", "+00:00")
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        raise InterpolationError(
            f"calibration timestamp {stamp!r} has no timezone. Three institutions in "
            "two time zones plus a synchrotron cannot align on a wall clock."
        )
    return dt


def _sorted_entries(entries: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    if not entries:
        raise InterpolationError("calibration has no entries")
    return sorted(entries, key=lambda e: _parse(e["valid_from"]))


def hold_constant(
    entries: Sequence[Mapping[str, Any]], when: str | datetime
) -> Mapping[str, Any]:
    """Use the latest entry valid at or before ``when``. Step function.

    The right default. A calibration is measured at an instant and asserted to
    hold until the next measurement; interpolating between two measurements
    invents intermediate values nobody observed. Choose ``linear`` only when there
    is a physical reason to believe the drift is smooth.
    """
    ordered = _sorted_entries(entries)
    target = when if isinstance(when, datetime) else _parse(when)
    stamps = [_parse(e["valid_from"]) for e in ordered]

    index = bisect.bisect_right(stamps, target) - 1
    if index < 0:
        raise InterpolationError(
            f"no calibration entry is valid at {target.isoformat()}; the earliest "
            f"begins {stamps[0].isoformat()}. Extrapolating backwards past the first "
            "calibration is a judgement call, so it is refused rather than guessed."
        )

    entry = ordered[index]
    until = entry.get("valid_until")
    if until and target > _parse(until):
        raise InterpolationError(
            f"the entry valid from {entry['valid_from']} expired at {until}, and no "
            f"later entry covers {target.isoformat()}"
        )
    return entry


def linear(
    entries: Sequence[Mapping[str, Any]], when: str | datetime
) -> Mapping[str, Any]:
    """Linearly interpolate channel coefficients between bracketing entries.

    Degenerates correctly: with one entry, or at or after the last entry, this
    returns the same thing ``hold_constant`` would. That is the property that
    matters -- it means switching rules cannot break a fixed calibration.

    Uncertainties are interpolated the same way and NOT inflated to account for
    the interpolation itself. That is a real limitation: an interpolated
    sensitivity is less certain than a measured one, and this does not say so.
    Recorded rather than papered over, because inflating it correctly requires
    knowing the drift model, which is exactly what nobody has yet.
    """
    ordered = _sorted_entries(entries)
    target = when if isinstance(when, datetime) else _parse(when)
    stamps = [_parse(e["valid_from"]) for e in ordered]

    if len(ordered) == 1 or target >= stamps[-1]:
        return hold_constant(ordered, target)

    index = bisect.bisect_right(stamps, target) - 1
    if index < 0:
        raise InterpolationError(
            f"no calibration entry is valid at {target.isoformat()}; the earliest "
            f"begins {stamps[0].isoformat()}"
        )

    lo, hi = ordered[index], ordered[index + 1]
    span = (stamps[index + 1] - stamps[index]).total_seconds()
    if span <= 0:
        return lo
    frac = (target - stamps[index]).total_seconds() / span

    blended: dict[str, Any] = {
        "valid_from": target.isoformat().replace("+00:00", "Z"),
        "channels": {},
        "interpolated": True,
        "interpolated_between": [lo["valid_from"], hi["valid_from"]],
    }

    lo_ch, hi_ch = lo.get("channels", {}), hi.get("channels", {})
    shared = set(lo_ch) & set(hi_ch)
    dropped = (set(lo_ch) | set(hi_ch)) - shared
    if dropped:
        # Refuse rather than silently drop. A channel present in one bracket and
        # not the other means the instrument configuration changed, which is a
        # conversation with the instrument owner, not an interpolation.
        raise InterpolationError(
            "cannot interpolate: channel(s) " + ", ".join(sorted(dropped)) +
            f" appear in only one of the bracketing entries ({lo['valid_from']}, "
            f"{hi['valid_from']}). The instrument configuration changed between "
            "them; use hold_constant, or ask the instrument owner for a calibration "
            "that covers this run."
        )

    for name in sorted(shared):
        a, b = lo_ch[name], hi_ch[name]
        merged = dict(a)
        for key in ("sensitivity", "sensitivity_sigma", "offset", "offset_sigma"):
            if key in a and key in b:
                merged[key] = a[key] + frac * (b[key] - a[key])
        blended["channels"][name] = merged

    for passthrough in ("fragmentation_matrix_ref", "background_ref", "reference_spectrum_ref"):
        if lo.get(passthrough) and lo.get(passthrough) == hi.get(passthrough):
            blended[passthrough] = lo[passthrough]
        elif lo.get(passthrough) != hi.get(passthrough):
            # Two different fragmentation matrices cannot be averaged. Interpolating
            # a reference to a matrix is meaningless, so the ambiguity is surfaced.
            raise InterpolationError(
                f"bracketing entries cite different {passthrough} values; these are "
                "artifacts, not numbers, and cannot be interpolated. Use hold_constant."
            )

    return blended


#: Rules a tool may name. Adding one is a provenance-visible change, since the
#: rule name is a hashed parameter, so an old artifact keeps meaning what it meant.
INTERPOLATION_RULES: dict[str, Callable[..., Mapping[str, Any]]] = {
    "hold_constant": hold_constant,
    "linear": linear,
}


def apply_rule(
    rule: str, entries: Sequence[Mapping[str, Any]], when: str | datetime
) -> Mapping[str, Any]:
    """Evaluate a calibration at a time using a named rule."""
    try:
        fn = INTERPOLATION_RULES[rule]
    except KeyError:
        raise InterpolationError(
            f"unknown interpolation rule {rule!r}; known rules: "
            + ", ".join(sorted(INTERPOLATION_RULES))
        ) from None
    return fn(entries, when)
