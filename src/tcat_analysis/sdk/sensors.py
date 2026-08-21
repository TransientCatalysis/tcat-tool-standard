"""The sensor-model contract.

A sensor model maps an instrument signal to a physical state variable. It is the
thing that changes the QUANTITY -- ion current to concentration, absorbance to
surface coverage, edge position to fraction reduced. A converter changes the
container; a sensor model changes the meaning.

Where these live, and why
-------------------------
Only the PROTOCOL lives here. The data hub owns the schema for a valid
calibration -- what fields one must declare. The hub's `sensor-models` capability
registry owns the NAMES, because a sensor model name is hashed into artifact ids.
The physics lives in an analysis spoke, where it can be argued about and revised
without touching an artifact three institutions build against.

Sensor models clear a tighter promotion gate than fitting tools, because
everything downstream depends on them. See PROMOTION.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable


@dataclass
class SensorResult:
    """What a sensor model returns.

    ``channels`` is schema-shaped and describes the OUTPUT quantity, which differs
    from the input's: that difference is the entire reason sensor models are
    separate, citable artifacts.
    """

    values: Any
    channels: dict[str, dict[str, Any]]
    calibration_id: str
    interpolation_rule: str
    warnings: list[str] = field(default_factory=list)


@runtime_checkable
class SensorModel(Protocol):
    """Signal -> physical state variable."""

    name: str
    quantity_in: str
    quantity_out: str

    def apply(
        self,
        signal: Any,
        calibration: Mapping[str, Any],
        *,
        when: str,
        interpolation: str = "hold_constant",
    ) -> SensorResult:
        """Map signal to state variable using a calibration evaluated at ``when``.

        Implementations MUST propagate calibration uncertainty into the output
        rather than dropping it. Calibration uncertainty belongs to neither data
        nor parameter uncertainty; it is its own contribution, and silently
        discarding it makes a derived trace look more certain than it is.
        """
        ...
