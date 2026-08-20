"""``tcat-fit``: concentration traces + model -> uncertainty ensemble. STUB BODY.

Consumes:  a concentration-trace artifact id, a model specification, and a method
Emits:     an uncertainty-ensemble artifact plus provenance
Requires:  stiff ODE integration, and resumability

Two properties the body must have when it is written:

**Resumable, committing only on success.** A long solver run writes into the
staging directory and is committed by an atomic rename. A killed solver must never
poison the cache with a partial artifact under a valid id -- that failure is
silent and it propagates, which makes it the worst one available. The contract
already provides this; the body must not work around it by writing directly into
the store.

**Emits a sample, not a summary.** Even a maximum-likelihood fit emits its point
estimate plus a bootstrap or Laplace-approximated ensemble, in the same shape a
sampler would use. That is what lets experiment design consume one shape
regardless of how the fit was done, instead of needing two design pathways. The
``method`` and ``method_family`` fields keep the distinction honest, so nobody
reads an asymptotic approximation as a sampled posterior.

The graded tool palette this eventually dispatches over -- neural ODEs, reactive
SINDy, reduced-order microkinetic models, RMG scaffolding -- lives in
``tcat_analysis.models``. In 0.1.0 the registry exists and every entry is a stub.
"""

from __future__ import annotations

import argparse
from typing import Any

from ..contract import Tool, entry_point
from ..models import MODEL_REGISTRY
from ..uncertainty.ensemble import METHOD_FAMILIES


def _add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--model",
        default=None,
        choices=sorted(MODEL_REGISTRY),
        help="model to fit. Every entry is a stub in 0.1.0.",
    )
    p.add_argument(
        "--method",
        default=None,
        choices=sorted(METHOD_FAMILIES),
        help="uncertainty method. Determines method_family on the emitted ensemble.",
    )
    p.add_argument(
        "--resume-from",
        default=None,
        metavar="ARTIFACT_ID",
        help="resume from an ephemeral checkpoint artifact. Does NOT enter the hash: "
             "resuming must produce the same id as running straight through, or the "
             "cache would treat a resumed fit as a different result.",
    )


def _hashed_parameters(args: argparse.Namespace, params: dict[str, Any]) -> dict[str, Any]:
    """Fold --model and --method into the hash; deliberately exclude --resume-from.

    Excluding the checkpoint is the subtle one. A fit resumed from hour six and a
    fit run straight through are the same computation and must land on the same
    id -- otherwise resuming silently forks the result space and the cache stops
    meaning anything.
    """
    out = dict(params)
    if args.model:
        out["model"] = args.model
    if args.method:
        out["method"] = args.method
    return out


TOOL = Tool(
    name="tcat-fit",
    prefix="fit",
    help=__doc__.split("\n")[0],
    epilog=(
        "STUB: the body is not implemented; --dry-run works.\n"
        "Note that --resume-from is deliberately excluded from the artifact hash."
    ),
    run=None,
    stub_reason=(
        "every entry in the model registry is a stub, and the first real target is "
        "the PSU legacy CO-oxidation PRBS dataset with its existing MATLAB "
        "microkinetic fit as the head-to-head benchmark (milestone M3). Fitting "
        "synthetic data first would validate the plumbing and prove nothing about "
        "the science"
    ),
    min_inputs=1,
    add_arguments=_add_arguments,
    hashed_parameters=_hashed_parameters,
    default_durability="durable",
    notes=(
        "Uncertainty ensemble. Stores the sample, not the summary; covariance is a "
        "derived summary artifact."
    ),
)

main = entry_point(TOOL)
