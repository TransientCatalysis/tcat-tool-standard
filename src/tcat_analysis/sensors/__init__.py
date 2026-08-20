"""Sensor models: signal -> physical state variable.

Working: ``interpolation`` (time-indexed calibration evaluation).
Stubs:   ``ms``, ``ir``, ``xas``.
"""

from .base import NotImplementedSensorModel, SensorModel, SensorResult
from .interpolation import INTERPOLATION_RULES, InterpolationError, apply_rule
from .ir import IRSensorModel
from .ms import MSSensorModel
from .xas import XASSensorModel

#: Registry, keyed by name. A sensor model's name is recorded in provenance, so
#: renaming one is a breaking change for every artifact that cites it.
SENSOR_MODELS = {
    m.name: m for m in (MSSensorModel(), IRSensorModel(), XASSensorModel())
}

__all__ = [
    "INTERPOLATION_RULES",
    "IRSensorModel",
    "InterpolationError",
    "MSSensorModel",
    "NotImplementedSensorModel",
    "SENSOR_MODELS",
    "SensorModel",
    "SensorResult",
    "XASSensorModel",
    "apply_rule",
]
