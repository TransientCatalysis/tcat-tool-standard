"""Uncertainty. Three kinds, kept separate because they have different shapes.

1. **Data uncertainty** rides with the data (per-point sigma plus a declared
   noise model) and lives in the data standard, not here.
2. **Parameter uncertainty** is this package: a sample, not a summary.
3. **Calibration uncertainty** propagates but belongs to neither. It is its own
   artifact, cited in the chain, and handled in ``tcat_analysis.sensors``.

Working: ``ensemble`` (container, validation, round-trip).
Stubs:   ``laplace``, ``bootstrap``, ``summarize``.
"""

from .bootstrap import bootstrap_ensemble
from .ensemble import METHOD_FAMILIES, Ensemble, EnsembleError
from .laplace import laplace_ensemble
from .summarize import covariance, intervals

__all__ = [
    "METHOD_FAMILIES",
    "Ensemble",
    "EnsembleError",
    "bootstrap_ensemble",
    "covariance",
    "intervals",
    "laplace_ensemble",
]
