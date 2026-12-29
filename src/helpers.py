
def _clamp(value, lo=0.0, hi=100.0):
    """Limit a command to the legal actuator range [lo, hi]."""
    return max(lo, min(hi, value))
