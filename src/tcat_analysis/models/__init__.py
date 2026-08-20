"""The graded tool palette: data-driven to physics-based. ALL STUBS in 0.1.0.

The premise of the GT thrust is that no single model class is right for every
question, so the agent holds a palette and picks the cheapest representation that
still generalises. Sub-objective 1a (prediction) pulls toward the data-driven end;
1b (mechanism) pulls toward the physics-based end. Carrying both is what lets one
pipeline serve both aims and expose the trade-off between them explicitly rather
than hiding it in a modelling choice nobody revisits.

    data-driven  <------------------------------------------->  physics-based
    neural ODE / RNN    reactive SINDy    reduced MKM    RMG scaffolding

Every entry is a stub. The registry is real, and it is what ``tcat-fit --model``
validates against, so adding a model is a one-line registration rather than a
change to the fitting tool.

What every model must provide when implemented
----------------------------------------------
* ``parameter_names`` and ``parameter_units`` -- a rate constant without a unit is
  not a rate constant
* a stiff-capable forward solve, given a protocol and initial state
* a way to produce an ensemble, not just a point estimate (see
  ``tcat_analysis.uncertainty``)
* honest reporting of which parameters the data actually constrained: the M9
  milestone is stated in terms of IDENTIFIABLE rate constants, and a model that
  returns three numbers without saying which of them the data pinned down has not
  met it
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ModelSpec:
    """Declarative description of a model in the palette."""

    name: str
    family: str
    """``data_driven``, ``sparse_regression``, ``microkinetic``, or ``generated``."""

    description: str
    interpretable: bool
    """Whether fitted parameters carry mechanistic meaning. Drives whether a fit
    can serve sub-objective 1b at all."""

    stiff: bool
    """Whether the forward problem needs a stiff integrator."""

    blocked_on: str
    parameter_names: tuple[str, ...] = ()
    references: tuple[str, ...] = field(default_factory=tuple)
    backend: str = ""
    """Affiliated package expected to provide the numerics. Recorded here rather
    than only in prose so that ``tcat-fit --model X`` can report what it would
    need installed. See AFFILIATED-TOOLS.md. A back-end is a hashed parameter,
    not a code path: swapping one produces a new artifact."""

    def fit(self, *args: Any, **kwargs: Any) -> Any:
        raise NotImplementedError(
            f"model {self.name!r} is a stub in tcat-analysis 0.1.0. "
            f"Blocked on: {self.blocked_on}"
        )


_LEGACY_BENCHMARK = (
    "the PSU legacy CO-oxidation PRBS dataset, which has an existing MATLAB "
    "microkinetic fit and a neural-network baseline and is therefore the "
    "head-to-head benchmark for milestone M3"
)

MODEL_REGISTRY: dict[str, ModelSpec] = {
    "neural-ode": ModelSpec(
        name="neural-ode",
        family="data_driven",
        description=(
            "Neural ODE on concentration-time traces. Differentiable reactor "
            "surrogate. Cheapest path to sub-objective 1a; carries no mechanism."
        ),
        interpretable=False,
        stiff=True,
        blocked_on=_LEGACY_BENCHMARK,
        references=("10.48550/arXiv.1806.07366",),
        backend="cqbax (differentiable stiff DAE integration in JAX)",
    ),
    "rnn": ModelSpec(
        name="rnn",
        family="data_driven",
        description="Recurrent network on concentration-time traces. The NN baseline to beat.",
        interpretable=False,
        stiff=False,
        blocked_on=_LEGACY_BENCHMARK,
    ),
    "reactive-sindy": ModelSpec(
        name="reactive-sindy",
        family="sparse_regression",
        description=(
            "Sparse-regression rate-law discovery. Recovers compact, interpretable "
            "rate expressions without prescribing the mechanism in advance. The "
            "middle of the palette: interpretable without a full elementary-step network."
        ),
        interpretable=True,
        stiff=False,
        blocked_on=_LEGACY_BENCHMARK
        + "; also needs a decision on the derivative estimator, since differentiating "
          "a noisy PRBS trace is where reactive SINDy usually fails",
        references=("10.1063/1.5066099", "10.1073/pnas.1517384113"),
        backend="pounce (sparse regression via NLP/conic solve)",
    ),
    "lh-two-site": ModelSpec(
        name="lh-two-site",
        family="microkinetic",
        description=(
            "Langmuir-Hinshelwood on two site types. The smallest model with real "
            "mechanistic content, and the integration-test target for the worked "
            "example in examples/."
        ),
        interpretable=True,
        stiff=True,
        blocked_on="a stiff solver body; the parameterisation itself is settled",
        parameter_names=("k_ads", "k_des", "k_rxn", "theta_max_a", "theta_max_b"),
        backend="cqbax, or scipy for the toy case",
    ),
    "reduced-mkm": ModelSpec(
        name="reduced-mkm",
        family="microkinetic",
        description=(
            "Reduced-order microkinetic model in Cantera-compatible form. The "
            "physics-based end of the palette, and what sub-objective 1b and "
            "milestone M9 are actually measured against."
        ),
        interpretable=True,
        stiff=True,
        blocked_on=(
            "the Phase I catalyst down-select (supported vanadium oxides for propane "
            "ODH) and a candidate elementary-step network from PSU"
        ),
        references=("10.5281/zenodo.170284",),
        backend=(
            "cqbax for the forward solve and adjoint gradients (its stated primary "
            "application is exactly this), pounce for the estimation NLP"
        ),
    ),
    "rmg-scaffold": ModelSpec(
        name="rmg-scaffold",
        family="generated",
        description=(
            "Automated mechanism generation for hypothesis scaffolding. Proposes "
            "candidate networks for the reduced MKM to fit and stress-test."
        ),
        interpretable=True,
        stiff=True,
        blocked_on=(
            "the catalyst down-select, and a judgement on whether RMG's surface "
            "chemistry is mature enough for supported vanadium oxides"
        ),
        references=("10.1021/acs.jcim.0c01480",),
    ),
}


def get_model(name: str) -> ModelSpec:
    try:
        return MODEL_REGISTRY[name]
    except KeyError:
        raise KeyError(
            f"unknown model {name!r}; registered: " + ", ".join(sorted(MODEL_REGISTRY))
        ) from None


__all__ = ["MODEL_REGISTRY", "ModelSpec", "get_model"]
