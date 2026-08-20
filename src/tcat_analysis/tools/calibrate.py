"""``tcat-calibrate``: canonical signal + calibration -> concentrations. STUB BODY.

Consumes:  a canonical raw-signal artifact id AND a calibration artifact id
Emits:     a derived concentration-trace artifact, plus provenance citing BOTH
           inputs and the interpolation rule
Handles:   the single-entry (fixed) calibration as a special case of the
           time-indexed general form -- which is to say, not as a special case at
           all

That last point is the whole reason calibrations are time-indexed from the start.
A fixed calibration is the degenerate case of a drifting one. Code written
against the general shape needs no change the day someone hands over a
before/after bracket, whereas code written against the single-entry case grows a
branch -- and that branch is what breaks.

The interpolation rule goes into the hashed parameters and therefore into
provenance, so ``hold_constant`` versus ``linear`` is an auditable choice
producing distinct artifacts, rather than a default buried in a function
signature.

Input ORDER is significant: signal first, calibration second. Reversing them is a
different call and produces a different id, because the roles are positional.
"""

from __future__ import annotations

import argparse
from typing import Any

from ..contract import Tool, entry_point
from ..sensors.interpolation import INTERPOLATION_RULES


def _add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--interpolation",
        default="hold_constant",
        choices=sorted(INTERPOLATION_RULES),
        help="how to interpolate between time-indexed calibration entries "
             "(default: hold_constant). Recorded in provenance, so the choice is "
             "auditable rather than buried in code.",
    )


def _hashed_parameters(args: argparse.Namespace, params: dict[str, Any]) -> dict[str, Any]:
    out = dict(params)
    # --param interpolation=... and --interpolation must not disagree silently.
    out["interpolation"] = out.get("interpolation", args.interpolation)
    return out


TOOL = Tool(
    name="tcat-calibrate",
    prefix="conc",
    help=__doc__.split("\n")[0],
    epilog=(
        "Inputs are positional: --in SIGNAL --in CALIBRATION.\n"
        "STUB: the body is not implemented; --dry-run works."
    ),
    run=None,
    stub_reason=(
        "the MS sensor model (sensitivity plus fragmentation matrix) is a stub, and "
        "writing it needs the Rioux lab's answers on export format, whether ion "
        "currents are already background-subtracted, and MS/reactor clock alignment"
    ),
    min_inputs=2,
    max_inputs=2,
    add_arguments=_add_arguments,
    hashed_parameters=_hashed_parameters,
    default_durability="durable",
    notes=(
        "Derived concentrations. Provenance cites both the signal and the "
        "calibration artifact; that pairing is what lets one calibration id be "
        "swapped to re-derive every affected trace."
    ),
)

main = entry_point(TOOL)
