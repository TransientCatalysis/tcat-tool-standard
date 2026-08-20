"""MS ion current -> gas-phase concentration. STUB.

The canonical example of why sensor models are separate artifacts. Two pieces:

**Sensitivity factors** map ion current to partial pressure, per m/z channel.

**A fragmentation matrix** unmixes overlapping channels. This is the part that
cannot be skipped and cannot be inlined: propane, propene, CO, CO2, and O2 in a
propane-ODH product stream contribute to shared m/z channels, so a per-channel
sensitivity alone gives systematically wrong concentrations. The matrix is
revised independently of the sensitivities -- hence a cited artifact reference in
the calibration schema rather than an inline table that would get edited in place.

Uncertainty propagation is not optional here. Inverting a fragmentation matrix
amplifies uncertainty, badly when channels are nearly collinear, and a derived
concentration that reports only detector noise is claiming a precision it does
not have.

Needed before this can be written:
  * the Rioux lab's fragmentation/cracking patterns for the actual product slate
  * whether exported ion currents are already background-subtracted (if so, that
    background is a transformation and needs its own artifact)
  * MS/reactor clock alignment, and to what precision
"""

from __future__ import annotations

from .base import NotImplementedSensorModel


class MSSensorModel(NotImplementedSensorModel):
    name = "ms-sensitivity"
    quantity_in = "ion_current"
    quantity_out = "concentration"
    blocked_on = (
        "fragmentation patterns for the propane-ODH product slate, and an answer on "
        "whether exported ion currents are already background-subtracted"
    )
