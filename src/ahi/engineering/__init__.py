"""Independent engineering calculations and SI unit conversions."""

from __future__ import annotations

from ahi.engineering.constants import (
    EPANET_DEFAULT_KINEMATIC_VISCOSITY_M2_S,
    STANDARD_GRAVITY_M_S2,
    WATER_DENSITY_20C_KG_M3,
    WATER_KINEMATIC_VISCOSITY_20C_M2_S,
)
from ahi.engineering.energy import (
    electrical_input_power_w,
    hydraulic_power_w,
    pump_efficiency,
    shaft_power_w,
    specific_energy_consumption_j_per_m3,
    specific_energy_consumption_kwh_per_m3,
    specific_energy_from_power_and_flow_kwh_per_m3,
    wire_to_water_efficiency,
)
from ahi.engineering.hydraulics import (
    DarcyWeisbachResult,
    FlowRegime,
    darcy_weisbach_head_loss,
    friction_factor,
    reynolds_number,
    velocity_m_s,
)
from ahi.engineering.units import (
    FlowUnit,
    PressureUnit,
    flow_from_si,
    flow_to_si,
    head_to_pressure_pa,
    pressure_to_head_m,
    pressure_to_si_pa,
    total_head_m,
)

__all__ = [
    "EPANET_DEFAULT_KINEMATIC_VISCOSITY_M2_S",
    "STANDARD_GRAVITY_M_S2",
    "WATER_DENSITY_20C_KG_M3",
    "WATER_KINEMATIC_VISCOSITY_20C_M2_S",
    "DarcyWeisbachResult",
    "FlowRegime",
    "FlowUnit",
    "PressureUnit",
    "darcy_weisbach_head_loss",
    "electrical_input_power_w",
    "flow_from_si",
    "flow_to_si",
    "friction_factor",
    "head_to_pressure_pa",
    "hydraulic_power_w",
    "pressure_to_head_m",
    "pressure_to_si_pa",
    "pump_efficiency",
    "reynolds_number",
    "shaft_power_w",
    "specific_energy_consumption_j_per_m3",
    "specific_energy_consumption_kwh_per_m3",
    "specific_energy_from_power_and_flow_kwh_per_m3",
    "total_head_m",
    "velocity_m_s",
    "wire_to_water_efficiency",
]
