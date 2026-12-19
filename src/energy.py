"""Station energy calculations for steady operating conditions."""

from math import isfinite


def specific_energy(power_kw: float, flow_m3_h: float) -> float:
    """Return electrical energy in kWh/m³ for matching station readings."""
    if not isfinite(flow_m3_h) or flow_m3_h <= 0:
        raise ValueError("Flow must be finite and positive")
    if not isfinite(power_kw) or power_kw < 0:
        raise ValueError("Power must be finite and nonnegative")
    return power_kw / flow_m3_h
