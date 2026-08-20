"""Bootstrap resampling. STUB.

Emits ``method="bootstrap"``, ``method_family="resampled"``.

More expensive than Laplace and more trustworthy: it makes no quadratic
assumption, so it can represent the banana-shaped posteriors that rate-constant
correlations produce.

The transient-kinetics-specific trap, worth recording now: **naive resampling of
time points is wrong.** A PRBS trace is autocorrelated, so resampling individual
points destroys the temporal structure that carries the kinetic information and
produces cheerfully tight, meaningless confidence intervals. The correct unit of
resampling is a block -- plausibly one PRBS period -- or a residual bootstrap
that preserves the model's own dynamics.

This interacts with `batch_id` and `lineage_id`: resampling must respect the same
grouping that prevents leakage in a train/test split, for the same reason.
"""

from __future__ import annotations

from typing import Any

from .ensemble import Ensemble


def bootstrap_ensemble(*args: Any, **kwargs: Any) -> Ensemble:
    raise NotImplementedError(
        "bootstrap_ensemble is a stub in tcat-analysis 0.1.0. Blocked on: a fitting "
        "body, and a decision on the resampling unit -- block bootstrap over PRBS "
        "periods versus residual bootstrap. Point resampling is not an option: a "
        "PRBS trace is autocorrelated, and resampling points destroys the structure "
        "that carries the kinetic information."
    )
