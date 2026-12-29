"""CO2 valve control for the GHU-2 greenhouse (percent open, 0 to 100)."""

from .helpers import _clamp

def control_co2(readings, setpoints, dt, state) -> float:
    co2_setpoint = setpoints.co2_ppm
    co2_k30 = readings.co2_ppm_primary
    co2_scd41 = readings.co2_ppm_backup
    co2_pr = 1.5

    prev_k30 = state.get("co2_prev_k30")
    prev_scd41 = state.get("co2_prev_scd41")

    k30_count = state.get("co2_k30_frozen_count", 0)
    scd41_count = state.get("co2_scd41_frozen_count", 0)

    if prev_k30 is not None and co2_k30 == prev_k30:
        k30_count += 1
    else:
        k30_count = 0

    if prev_scd41 is not None and co2_scd41 == prev_scd41:
        scd41_count += 1
    else:
        scd41_count = 0

    state["co2_prev_k30"] = co2_k30
    state["co2_prev_scd41"] = co2_scd41
    state["co2_k30_frozen_count"] = k30_count
    state["co2_scd41_frozen_count"] = scd41_count

    if k30_count >= 5 and scd41_count < 5:
        itr = co2_scd41
    else:
        itr = co2_k30

    co2_offset = max(0, co2_setpoint - itr)
    co2_output = co2_offset * co2_pr

    return _clamp(co2_output, 0.0, 100.0)

    

   