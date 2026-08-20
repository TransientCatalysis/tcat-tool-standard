"""Langmuir-Hinshelwood on two site types. STUB.

The smallest model with genuine mechanistic content, and the target for the
worked example: it is what makes the end-to-end pipeline demonstrable without
waiting for a real catalyst down-select.

Sketch of the intended form -- adsorption and desorption of a reactant on two
site types with different binding, plus a surface reaction between them::

    dtheta_a/dt = k_ads_a * P * (1 - theta_a) - k_des_a * theta_a - k_rxn * theta_a * theta_b
    dtheta_b/dt = k_ads_b * P * (1 - theta_b) - k_des_b * theta_b - k_rxn * theta_a * theta_b
    rate        = k_rxn * theta_a * theta_b

Stiff, because adsorption and reaction routinely differ by orders of magnitude in
rate -- which is exactly why the solver choice belongs in the hashed parameters
rather than in a default.

Parameters are fit in log10 space. That is not a detail: rate constants span many
decades, and a fit in linear space wastes its step budget and reports meaningless
uncertainties. Whatever fits this must set ``parameter_transform="log10"`` on the
emitted ensemble.
"""

from __future__ import annotations

from typing import Any

from . import get_model


def simulate(*args: Any, **kwargs: Any) -> Any:
    raise NotImplementedError(
        "lh_two_site.simulate is a stub in tcat-analysis 0.1.0. "
        f"Blocked on: {get_model('lh-two-site').blocked_on}. "
        "This is the least-blocked model in the palette -- it needs only a stiff "
        "solver body, not a catalyst down-select -- so it is the right first thing "
        "to write, and it is what turns the worked example in examples/ from an "
        "xfail into a passing integration test."
    )
