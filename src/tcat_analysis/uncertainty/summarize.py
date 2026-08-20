"""Derived summaries OF an ensemble. STUB.

Direction of the arrow: an ensemble is the primary record and a summary is
derived FROM it. Never the reverse.

A summary is its own artifact, cited from the ensemble via ``summary_ref``, so
that computing a covariance matrix does not overwrite or replace the sample it
came from. The alternative -- storing the covariance and discarding the sample --
throws away the correlation structure that experimental design needs, and it
cannot be recovered.

Planned summaries: covariance matrix, marginal credible or confidence intervals,
correlation matrix, and a Fisher-information summary for design criteria that
consume one directly.
"""

from __future__ import annotations

from typing import Any

from .ensemble import Ensemble


def covariance(ensemble: Ensemble, **kwargs: Any) -> Any:
    raise NotImplementedError(
        "covariance is a stub in tcat-analysis 0.1.0. It is a small amount of numpy "
        "and is not blocked on data -- it is unwritten only because nothing consumes "
        "it yet, and the design criteria that will (tcat_analysis.doe.criteria) are "
        "themselves stubs. Note the direction: the summary is derived from the "
        "ensemble and cited via summary_ref; it never replaces it."
    )


def intervals(ensemble: Ensemble, level: float = 0.95, **kwargs: Any) -> Any:
    raise NotImplementedError(
        "intervals is a stub in tcat-analysis 0.1.0. When written it must report "
        "which method_family produced the ensemble alongside the interval: a 95% "
        "interval from a Laplace approximation and one from an HMC posterior are not "
        "the same claim."
    )
