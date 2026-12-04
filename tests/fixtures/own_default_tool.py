#!/usr/bin/env python3
"""A conforming tool whose OWN default for a hashed number differs from the
declaration's, and which canonicalises that default away (an explicit value equal
to the default is the unparameterised call: same computation, same id).

The declaration says `rtol` defaults to 1.0; this implementation runs 4.0. The
conformance probe for a number is `default * 3 + 1`, which from the declaration's
default is exactly 4.0 -- so without the implementation's `defaults` the checker
read "same id" as "parameter ignored" and failed a correct tool."""

from __future__ import annotations

import sys

from tcat_tool.sdk.contract import RunContext, Tool

OWN_RTOL = 4.0


def _hashed_parameters(args, params):
    out = dict(params)
    if "rtol" in out and float(out["rtol"]) == OWN_RTOL:
        del out["rtol"]
    elif "rtol" in out:
        out["rtol"] = float(out["rtol"])
    return out


def _run(ctx: RunContext) -> None:
    from tcat_tool.sdk.ensemble import Ensemble

    Ensemble(method="laplace", parameter_names=["log10_k"], parameter_units=["log10(1/s)"],
             parameter_transform="log10", point_estimate=[0.0], samples=[[0.0], [0.1]],
             notes="TOY conformance fixture; nothing is solved.").write(ctx.workdir)


TOOL = Tool(
    spoke="tcat-analysis-fixture",
    version="0.1.0",
    name="tcat-own-default",
    prefix="fit",
    help="Toy tool whose own default differs from its declaration's, for conformance tests.",
    run=_run,
    min_inputs=1,
    hashed_parameters=_hashed_parameters,
    known_parameters=("rtol",),
    default_durability="durable",
    notes="Conformance-test fixture.",
)

if __name__ == "__main__":
    sys.exit(TOOL.main())
