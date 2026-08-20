"""IR absorbance -> surface coverage. STUB.

Transient IR watches surface species, which makes it the most directly
mechanistic observable in the project -- and the hardest sensor model, because
the map from band area to coverage needs an extinction coefficient that is often
unknown and site-dependent.

Two transformations that must NOT be folded in here, each getting its own
artifact:

**Background subtraction.** Which background, acquired when, under what gas.
Referenced from the calibration as ``background_ref``.

**Reference spectrum selection.** Which reference defines the band assignment.
Referenced as ``reference_spectrum_ref``.

Both are judgement calls that get revisited, and both change the answer. Folding
either into the sensor model means a later revision cannot be traced to the
traces it affected.

For modulation-excitation IR there is a third: phase-sensitive demodulation,
whose phase convention must be recorded. Phase is where the mechanistic content
lives, so an unrecorded convention makes the result uninterpretable rather than
merely imprecise.

Needed before this can be written:
  * real IR exports and the export format (OPUS, SPA, JCAMP-DX, text)
  * whether the instrument already ratios against a background
  * band assignments and, where they exist, extinction coefficients
  * whether the wavenumber axis is identical across runs
"""

from __future__ import annotations

from .base import NotImplementedSensorModel


class IRSensorModel(NotImplementedSensorModel):
    name = "ir-coverage"
    quantity_in = "absorbance"
    quantity_out = "surface_coverage"
    blocked_on = (
        "band assignments and extinction coefficients, plus a decision on whether "
        "background ratioing happens on the instrument -- in which case the "
        "background becomes its own cited artifact"
    )
