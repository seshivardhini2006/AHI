"""Pump hydraulic, shaft and electrical power calculations.

Every function in this module is a *calculation*.  None of the returned values
is a measurement, and an electrical result is only produced when an explicit
efficiency boundary is supplied.  A pump head-flow curve alone never implies
electrical power.
"""

from __future__ import annotations

import math

from ahi.engineering.constants import KWH_TO_J
from ahi.errors import ValidationError


def _require_finite(value: float, name: str) -> float:
    if not math.isfinite(value):
        raise ValidationError(f"{name} must be finite; received {value!r}", code="non_finite")
    return value


def _require_positive(value: float, name: str) -> float:
    _require_finite(value, name)
    if value <= 0.0:
        raise ValidationError(f"{name} must be greater than zero; received {value!r}")
    return value


def _require_non_negative(value: float, name: str) -> float:
    _require_finite(value, name)
    if value < 0.0:
        raise ValidationError(f"{name} must be non-negative; received {value!r}")
    return value


def _require_efficiency(value: float, name: str) -> float:
    _require_finite(value, name)
    if not 0.0 < value <= 1.0:
        raise ValidationError(f"{name} must be in (0, 1]; received {value!r}")
    return value


def hydraulic_power_w(
    density_kg_m3: float,
    gravity_m_s2: float,
    flow_m3_s: float,
    head_m: float,
) -> float:
    """Return hydraulic power ``P = rho * g * Q * H`` in watts.

    ``head_m`` is the *pump head gain* (total discharge head minus total
    suction head), not a discharge pressure head.
    """

    _require_positive(density_kg_m3, "density_kg_m3")
    _require_positive(gravity_m_s2, "gravity_m_s2")
    _require_non_negative(flow_m3_s, "flow_m3_s")
    _require_non_negative(head_m, "head_m")
    return density_kg_m3 * gravity_m_s2 * flow_m3_s * head_m


def pump_efficiency(hydraulic_power_w_value: float, input_power_w: float) -> float:
    """Return fractional efficiency ``hydraulic power / input power``.

    The caller must state the power boundary represented by ``input_power_w``:
    pump-shaft input and wire-to-water electrical input are different
    quantities.  Results greater than 1 are rejected as non-physical.
    """

    _require_non_negative(hydraulic_power_w_value, "hydraulic_power_w")
    _require_positive(input_power_w, "input_power_w")
    efficiency = hydraulic_power_w_value / input_power_w
    if efficiency > 1.0 + 1e-9:
        raise ValidationError(
            "efficiency greater than 1 is non-physical; check the power boundary",
            code="non_physical_efficiency",
        )
    return min(efficiency, 1.0)


def shaft_power_w(
    hydraulic_power_w_value: float,
    pump_efficiency_fraction: float,
) -> float:
    """Return pump shaft input power from hydraulic power and pump efficiency."""

    _require_non_negative(hydraulic_power_w_value, "hydraulic_power_w")
    efficiency = _require_efficiency(pump_efficiency_fraction, "pump_efficiency")
    return hydraulic_power_w_value / efficiency


def electrical_input_power_w(
    shaft_power_w_value: float,
    *,
    motor_efficiency: float,
    drive_efficiency: float | None = None,
) -> float:
    """Return electrical input power at the motor terminals.

    ``P_electrical = P_shaft / (motor_efficiency * drive_efficiency)`` for VFD
    operation.  Direct-motor operation omits ``drive_efficiency`` and uses the
    motor efficiency alone.  There is no implicit unity drive default: a VFD
    caller must pass an explicit drive efficiency.
    """

    _require_non_negative(shaft_power_w_value, "shaft_power_w")
    motor = _require_efficiency(motor_efficiency, "motor_efficiency")
    if drive_efficiency is None:
        return shaft_power_w_value / motor
    drive = _require_efficiency(drive_efficiency, "drive_efficiency")
    return shaft_power_w_value / (motor * drive)


def wire_to_water_efficiency(
    pump_efficiency_fraction: float,
    *,
    motor_efficiency: float,
    drive_efficiency: float | None = None,
) -> float:
    """Return combined wire-to-water efficiency fraction.

    This is deliberately separate from the pump hydraulic efficiency.  If the
    motor boundary is unknown, do not call this function and do not report an
    electrical result.  For direct-motor operation omit ``drive_efficiency``;
    for VFD operation pass the explicit drive efficiency.
    """

    pump = _require_efficiency(pump_efficiency_fraction, "pump_efficiency")
    motor = _require_efficiency(motor_efficiency, "motor_efficiency")
    if drive_efficiency is None:
        return pump * motor
    drive = _require_efficiency(drive_efficiency, "drive_efficiency")
    return pump * motor * drive


def specific_energy_consumption_j_per_m3(energy_j: float, volume_m3: float) -> float:
    """Return specific energy consumption ``energy / volume`` in J/m^3."""

    _require_non_negative(energy_j, "energy_j")
    _require_positive(volume_m3, "volume_m3")
    return energy_j / volume_m3


def specific_energy_consumption_kwh_per_m3(
    energy_kwh: float,
    volume_m3: float,
) -> float:
    """Return specific energy consumption in kWh/m^3."""

    _require_non_negative(energy_kwh, "energy_kwh")
    return specific_energy_consumption_j_per_m3(energy_kwh * KWH_TO_J, volume_m3) / KWH_TO_J


def specific_energy_from_power_and_flow_kwh_per_m3(
    electrical_power_w: float,
    flow_m3_s: float,
) -> float:
    """Return steady-state SEC ``P/(Q)`` in kWh/m^3.

    ``P`` must be electrical input power, not hydraulic power.  The result is
    undefined for zero flow.
    """

    power = _require_non_negative(electrical_power_w, "electrical_power_w")
    flow = _require_positive(flow_m3_s, "flow_m3_s")
    return power / (flow * KWH_TO_J)
