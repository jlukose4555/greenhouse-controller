"""Pump control for the GHU-2 greenhouse (percent speed, 0 to 100)."""

from .helpers import _clamp

def control_pump(readings, setpoints, dt, state) -> float:
    soilMoisture = readings.soil_vwc

    if soilMoisture < 0.1:
        pumpOutput = 100
    elif soilMoisture > 0.15:
        pumpOutput = 0
    else:
        pumpOutput = 0

    return _clamp(pumpOutput, 0, 100)
