"""Reduced-order microkinetic models, Cantera-compatible. STUB.

The physics-based end of the palette. Sub-objective 1b and milestone M9 -- three
or more identifiable rate constants with uncertainty bounds, at least one
correlating with a measured catalyst property -- are measured against this branch.

Cantera-compatible on purpose. It means the mechanism is a portable artifact
rather than a Python object graph, so PSU can inspect and edit a mechanism without
running GT's code, and a published mechanism outlives this codebase.

Two things the body must get right:

**Identifiability reporting is not optional.** A microkinetic model will happily
return values for twelve rate constants when the data constrains four. Returning
twelve numbers and calling it mechanism recovery is the failure mode M9 is worded
to exclude. Whatever fits this must report which parameters the data actually
pinned down, and by what criterion.

**Thermodynamic consistency.** Fitted rate constants that violate detailed balance
produce excellent fits and no mechanism. Constraints belong in the parameterisation
rather than being checked afterwards.
"""

from __future__ import annotations

from typing import Any

from . import get_model


def from_cantera(*args: Any, **kwargs: Any) -> Any:
    raise NotImplementedError(
        "microkinetic.from_cantera is a stub in tcat-analysis 0.1.0. "
        f"Blocked on: {get_model('reduced-mkm').blocked_on}"
    )


def simulate(*args: Any, **kwargs: Any) -> Any:
    raise NotImplementedError(
        "microkinetic.simulate is a stub in tcat-analysis 0.1.0. "
        f"Blocked on: {get_model('reduced-mkm').blocked_on}"
    )
