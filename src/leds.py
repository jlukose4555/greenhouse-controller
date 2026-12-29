"""LED control for the GHU-2 greenhouse (percent intensity, 0 to 100)."""
from .helpers import _clamp

def control_leds(readings, setpoints, dt, state) -> float:
    """Return the LED intensity for this tick, a number in [0, 100].

    Parameters
    ----------
    readings : SensorReadings
        temperature_c, rh_pct, co2_ppm_primary (K30), co2_ppm_backup (SCD41),
        soil_vwc, par_umol_m2_s.
    setpoints : Setpoints
        temperature_c (day and night aware), co2_ppm, rh_pct, soil_vwc,
        is_daytime.
    dt : float
        The length of this tick in seconds (60 by default).
    state : dict
        A plain dictionary you may use to remember values between ticks.
        All four actuator files share this one dictionary, so start every
        key you use with this file's name (for example, state["leds_total"]).
        Two files that both write state["total"] overwrite each other.

    Returns
    -------
    float
        LED intensity percent, from 0 to 100.
    """
    current_par = readings.par_umol_m2_s
    target_par = 150.0
    kp_led = 0.75
    par_error = target_par - current_par

    led_output = kp_led * par_error

    if readings.temperature_c < setpoints.temperature_c:
        led_output += 15.0

    return _clamp(led_output, 0.0, 100.0)