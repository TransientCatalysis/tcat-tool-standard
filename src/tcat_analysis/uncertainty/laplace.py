"""Laplace approximation around a maximum-likelihood optimum. STUB.

Emits an ensemble with ``method="laplace"``, ``method_family="asymptotic"`` -- in
the same shape a sampler would produce, so experiment design consumes one format
regardless of how the fit was done.

Cheapest useful uncertainty for a stiff-ODE fit, and the honest caveats are worth
writing down before the code exists, because they are easy to forget once it does:

* It is a local quadratic approximation. Kinetic parameter posteriors are
  routinely banana-shaped from rate-constant correlations, and a Gaussian centred
  on the optimum will understate that badly.
* It needs the Hessian at the optimum, which for a stiff ODE means either
  adjoint sensitivities or finite differences whose step size is its own problem.
* It says nothing about identifiability. Three parameters with a flat direction
  between them produce a near-singular Hessian, and the resulting ensemble looks
  confident in exactly the direction it should not.

Which is why the M9 milestone is stated in terms of *identifiable* rate constants
with uncertainty bounds. Profile likelihood, not this, is what answers that --
this is the fast path for design.
"""

from __future__ import annotations

from typing import Any

from .ensemble import Ensemble


def laplace_ensemble(*args: Any, **kwargs: Any) -> Ensemble:
    raise NotImplementedError(
        "laplace_ensemble is a stub in tcat-analysis 0.1.0. Blocked on: a fitting "
        "body in tcat_analysis.models, which is blocked on the PSU legacy "
        "CO-oxidation dataset (milestone M3). The Ensemble container it will "
        "return is implemented and tested."
    )
