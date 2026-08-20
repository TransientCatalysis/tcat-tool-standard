"""Experiment specification and model-based design.

Working: candidate construction, validation against the data standard's protocol
schema, design-space declaration, grid enumeration.

Stub: the criteria. Interfaces are specified so they do not have to be retrofitted;
implementation is deferred.
"""

from .criteria import CRITERIA, CriterionSpec, get_criterion, rank
from .protocols import DESIGN_SPACE, Candidate, enumerate_grid

__all__ = [
    "CRITERIA",
    "DESIGN_SPACE",
    "Candidate",
    "CriterionSpec",
    "enumerate_grid",
    "get_criterion",
    "rank",
]
