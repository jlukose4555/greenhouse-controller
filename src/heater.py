"""Heater control for the GHU-2 greenhouse (percent power, 0 to 100)."""

from .helpers import _clamp

def control_heater(readings, setpoints, dt, state) -> float:
    Kp = 12
    Ki = 0.07
    integral_limit = 100
    error = setpoints.temperature_c - readings.temperature_c
    state["heater_total"] = state.get("heater_total", 0.0) + (dt*error)
    state["heater_total"] = max((-1*integral_limit), min(integral_limit, state["heater_total"]))
    command = error*Kp + (Ki*state["heater_total"])
    return _clamp(command, 0.0, 100.0)
