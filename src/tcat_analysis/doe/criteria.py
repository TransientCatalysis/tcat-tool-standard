"""Design criteria, as plug-ins. STUB.

Model-based design of experiments is the least developed part of the pathway, so
the interface is kept maximally flexible: the design tool consumes an
**uncertainty ensemble** plus a **candidate experiment space**, and the criterion
is a **named argument recorded in provenance**.

The consequence is worth stating plainly: swapping D-optimal for expected
information gain is a **new artifact, not a code change**. Designs from different
criteria become comparable against the same posterior, which is what makes it
possible to find out which criterion is actually worth using rather than
defending whichever one got implemented first.

Design optimises **within one protocol at a time.** Comparing across protocols is
running the criterion separately per protocol and ranking the results. This is a
deliberate limitation: a single objective over a union of differently-shaped
parameter spaces is a much harder problem for very little gain, since the ranking
answers the question anyway.

Why every criterion consumes an ensemble and not a covariance matrix: a Gaussian
summary discards the correlation structure that drives design, and for kinetic
parameters that structure is the whole story. That is also why frequentist fits
emit an ensemble in the same shape a sampler would -- one design pathway, not two.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from ..uncertainty.ensemble import Ensemble
from .protocols import Candidate


@dataclass(frozen=True)
class CriterionSpec:
    """A named design criterion."""

    name: str
    description: str
    needs_sampled_posterior: bool
    """True when the criterion is only meaningful on a genuinely sampled posterior
    rather than an asymptotic approximation. Checked against the ensemble's
    ``method_family`` before it runs, so an approximation is not silently treated
    as a posterior."""

    blocked_on: str
    backend: str = ""
    """Affiliated package expected to provide the implementation. See
    AFFILIATED-TOOLS.md: `discopt-doe` already advertises D/A/E-optimality,
    identifiability, and model discrimination, so these are integration targets
    rather than implementation targets."""

    def score(self, ensemble: Ensemble, candidate: Candidate, **kwargs: Any) -> float:
        if self.needs_sampled_posterior and not ensemble.is_posterior_sample:
            raise ValueError(
                f"criterion {self.name!r} needs a sampled posterior, but the ensemble "
                f"was produced by {ensemble.method!r} (family "
                f"{ensemble.method_family!r}). Use a sampler, or pick a criterion "
                "that only needs second moments."
            )
        raise NotImplementedError(
            f"criterion {self.name!r} is a stub in tcat-analysis 0.1.0. "
            f"Blocked on: {self.blocked_on}"
        )


_NEEDS_A_FIT = (
    "a working fit that emits a real ensemble; criteria cannot be tested against "
    "a posterior that does not exist yet"
)

#: Every classical criterion here is already implemented upstream in
#: `discopt-doe` (see AFFILIATED-TOOLS.md), which reframes this module: the work
#: is adapting an ensemble into whatever `discopt-doe` consumes and recording the
#: criterion name in provenance, NOT writing optimality criteria from scratch.
#: Two caveats before committing to that: `discopt-doe` declares no license, and
#: its criteria are stated over a Fisher-information matrix, so the sampled-posterior
#: criteria below may still need their own path.
_DISCOPT = "discopt-doe (upstream implementation exists)"

CRITERIA: dict[str, CriterionSpec] = {
    "d-optimal": CriterionSpec(
        name="d-optimal",
        description=(
            "Maximise the determinant of the Fisher information -- shrink the overall "
            "volume of the parameter uncertainty. Cheap, and the standard baseline."
        ),
        needs_sampled_posterior=False,
        blocked_on=_NEEDS_A_FIT,
        backend=_DISCOPT,
    ),
    "a-optimal": CriterionSpec(
        name="a-optimal",
        description=(
            "Minimise the trace of the covariance -- shrink average parameter "
            "variance. Differs from D-optimal when parameters are strongly "
            "correlated, which for kinetic parameters is the normal case rather "
            "than the exception."
        ),
        needs_sampled_posterior=False,
        blocked_on=_NEEDS_A_FIT,
        backend=_DISCOPT,
    ),
    "e-optimal": CriterionSpec(
        name="e-optimal",
        description=(
            "Maximise the smallest eigenvalue -- attack the worst-constrained "
            "direction. The right criterion when the goal is identifiability, and "
            "therefore the one most aligned with milestone M9."
        ),
        needs_sampled_posterior=False,
        blocked_on=_NEEDS_A_FIT,
        backend=_DISCOPT + "; also the criterion most aligned with milestone M9, "
                           "since discopt advertises identifiability analysis",
    ),
    "eig": CriterionSpec(
        name="eig",
        description=(
            "Expected information gain: expected KL divergence from prior to "
            "posterior. Principled, makes no Gaussian assumption, and expensive -- "
            "it needs the full sample, which is exactly why ensembles store the "
            "sample rather than a summary."
        ),
        needs_sampled_posterior=True,
        blocked_on=_NEEDS_A_FIT + "; also needs a nested-Monte-Carlo budget decision",
        backend="no upstream match -- discopt-doe is Fisher-information based, so "
                "expected information gain over a sample needs its own path",
    ),
    "max-discrimination": CriterionSpec(
        name="max-discrimination",
        description=(
            "Maximise predicted divergence between competing MECHANISMS rather than "
            "shrinking parameters within one. The criterion that matches "
            "sub-objective 1b, and the one least served by standard MBDoE tooling."
        ),
        needs_sampled_posterior=True,
        blocked_on=_NEEDS_A_FIT + "; also needs at least two candidate mechanisms",
        backend="discopt-doe advertises model discrimination -- confirm whether its "
                "formulation covers competing mechanisms or only competing models "
                "within one structure",
    ),
}


def get_criterion(name: str) -> CriterionSpec:
    try:
        return CRITERIA[name]
    except KeyError:
        raise KeyError(
            f"unknown criterion {name!r}; registered: " + ", ".join(sorted(CRITERIA))
        ) from None


def rank(
    ensemble: Ensemble,
    candidates: Sequence[Candidate],
    criterion: str,
    **kwargs: Any,
) -> list[tuple[float, Candidate]]:
    """Score and rank candidates. STUB body; the signature is the contract.

    Within one protocol. Cross-protocol comparison is calling this once per
    protocol and merging the rankings.
    """
    spec = get_criterion(criterion)
    raise NotImplementedError(
        f"doe.rank is a stub in tcat-analysis 0.1.0. Blocked on: {spec.blocked_on}. "
        f"Candidate enumeration (doe.protocols.enumerate_grid) works, so the "
        f"candidate space is already available -- {len(candidates)} candidates were "
        f"passed here."
    )
