"""MES-XAS -> oxidation state and coordination. STUB.

Maps modulation-excitation XAS to the state variables the kinetic model needs:
fraction reduced metal, coordination number, active-site population. This is the
route from spectra to materials descriptors, and therefore the thing that makes
the M9 milestone -- a rate constant correlating with an independently measured
catalyst property -- reachable at all.

Transformations that stay separate and cited:

**Energy alignment** against a reference standard (``reference_spectrum_ref``).
**Background removal** and normalisation (``background_ref``).
**Linear-combination fitting** against reference standards, whose selection is a
judgement call that changes the answer.
**Phase-sensitive demodulation**, with an explicit phase convention. For MES this
is not preprocessing: the phase lag between the perturbation and the spectral
response is the mechanistic signal.

Beamline data is also the one modality this project does not own end to end.
Large-facility data follows the facility's own policies; what belongs in a spoke
is the converted derivative plus enough metadata to find the original.

Needed before this can be written:
  * which NSLS-II beamline and endstation, and its export format
  * whether fast-scan raw form is individual scans or an already-binned array
  * beamline/reactor clock alignment
  * NSLS-II's data policy on what we retain versus link
"""

from __future__ import annotations

from .base import NotImplementedSensorModel


class XASSensorModel(NotImplementedSensorModel):
    name = "xas-state"
    quantity_in = "normalized_absorption"
    quantity_out = "fraction_reduced"
    blocked_on = (
        "beamline assignment, a sample export from the Frenkel group, and NSLS-II's "
        "answer on what we retain versus link"
    )
