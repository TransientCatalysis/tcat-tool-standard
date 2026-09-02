#!/usr/bin/env python3
"""A minimal CONFORMING implementation of tcat-fit, built on the SDK.

Used by test_conform.py as the positive case, and doubles as the shortest possible
worked example of what a spoke has to do. The body is a toy -- it fabricates an
ensemble rather than solving anything -- but the contract behaviour is real, which
is the only thing tcat-conform inspects.
"""

from __future__ import annotations

import argparse
import sys

from tcat_analysis.sdk.contract import RunContext, Tool


def _add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--model", default="lh-two-site")
    p.add_argument("--method", default="laplace")
    p.add_argument("--solver", default="radau")
    p.add_argument("--rtol", type=float, default=1e-8)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--resume-from", default=None)


def _hashed_parameters(args, params):
    """Fold every output-affecting flag into the hash, and deliberately NOT
    --resume-from: a resumed fit and one run straight through are the same
    computation and must land on the same id."""
    out = dict(params)
    out.setdefault("model", args.model)
    out.setdefault("method", args.method)
    out.setdefault("solver", args.solver)
    out.setdefault("rtol", args.rtol)
    if args.seed is not None:
        out.setdefault("seed", args.seed)
    return out


def _run(ctx: RunContext) -> None:
    from tcat_analysis.sdk.ensemble import Ensemble

    ctx.log("toy fit: fabricating an ensemble, solving nothing")
    Ensemble(
        method=ctx.parameters.get("method", "laplace"),
        parameter_names=["log10_k"],
        parameter_units=["log10(1/s)"],
        parameter_transform="log10",
        point_estimate=[0.0],
        samples=[[0.0], [0.1], [-0.1]],
        notes="TOY. Produced by a conformance-test fixture; no solve was performed.",
    ).write(ctx.workdir)


TOOL = Tool(
    spoke="tcat-analysis-fixture",
    version="0.1.0",
    name="tcat-fit",
    prefix="fit",
    help="Toy conforming implementation of tcat-fit, for conformance tests.",
    run=_run,
    min_inputs=1,
    add_arguments=_add_arguments,
    hashed_parameters=_hashed_parameters,
    default_durability="durable",
    notes="Conformance-test fixture.",
)

if __name__ == "__main__":
    sys.exit(TOOL.main())
