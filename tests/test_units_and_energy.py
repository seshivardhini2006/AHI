"""Unit conversions and independent energy calculations.

The 0.04 m3/s and 33 m vectors below are arithmetic checks inherited from an
earlier FX02 variant. They are not the final FX02 fixture, which operates at
0.03 m3/s and 38.25 m in tests/test_fx02_single_pump.py.
"""

from __future__ import annotations

import math

import pytest

from ahi.engineering import (
    FlowUnit,
    PressureUnit,
    electrical_input_power_w,
    flow_from_si,
    flow_to_si,
    head_to_pressure_pa,
    hydraulic_power_w,
    pressure_to_head_m,
    pressure_to_si_pa,
    pump_efficiency,
    shaft_power_w,
    specific_energy_consumption_j_per_m3,
    specific_energy_consumption_kwh_per_m3,
    specific_energy_from_power_and_flow_kwh_per_m3,
    total_head_m,
    wire_to_water_efficiency,
)
from ahi.errors import ValidationError


def test_flow_conversions_are_exact_si() -> None:
    assert flow_to_si(1.0, FlowUnit.CUBIC_METRE_PER_SECOND) == pytest.approx(1.0)
    assert flow_to_si(3600.0, FlowUnit.CUBIC_METRE_PER_HOUR) == pytest.approx(1.0)
    assert flow_to_si(1000.0, FlowUnit.LITRE_PER_SECOND) == pytest.approx(1.0)
    assert flow_to_si(60000.0, FlowUnit.LITRE_PER_MINUTE) == pytest.approx(1.0)
    assert flow_to_si(1.0, FlowUnit.US_GALLON_PER_MINUTE) == pytest.approx(
        3.785411784e-3 / 60.0,
        rel=1e-12,
    )
    for unit in FlowUnit:
        assert flow_from_si(flow_to_si(0.037, unit), unit) == pytest.approx(0.037)


def test_pressure_conversions_are_exact_si() -> None:
    assert pressure_to_si_pa(1.0, PressureUnit.KILOPASCAL) == pytest.approx(1000.0)
    assert pressure_to_si_pa(1.0, PressureUnit.BAR) == pytest.approx(100000.0)
    assert pressure_to_si_pa(1.0, PressureUnit.PSI) == pytest.approx(6894.757293168)
    assert pressure_to_si_pa(1.0, PressureUnit.METRE_WATER) == pytest.approx(9806.65)

    head = pressure_to_head_m(
        9806.65,
        density_kg_m3=1000.0,
        gravity_m_s2=9.80665,
    )
    assert head == pytest.approx(1.0)
    assert head_to_pressure_pa(
        head,
        density_kg_m3=1000.0,
        gravity_m_s2=9.80665,
    ) == pytest.approx(9806.65)


def test_total_head_combines_elevation_and_pressure_head() -> None:
    assert total_head_m(
        12.0,
        49033.25,
        density_kg_m3=1000.0,
        gravity_m_s2=9.80665,
    ) == pytest.approx(17.0)


@pytest.mark.parametrize("bad_value", [math.nan, math.inf, -math.inf])
def test_non_finite_conversions_are_rejected(bad_value: float) -> None:
    with pytest.raises(ValidationError, match="finite"):
        flow_to_si(bad_value, FlowUnit.LITRE_PER_SECOND)
    with pytest.raises(ValidationError, match="finite"):
        pressure_to_si_pa(bad_value, PressureUnit.BAR)


def test_zero_density_or_gravity_is_rejected() -> None:
    with pytest.raises(ValidationError, match="density"):
        pressure_to_head_m(1000.0, density_kg_m3=0.0, gravity_m_s2=9.80665)
    with pytest.raises(ValidationError, match="gravity"):
        head_to_pressure_pa(1.0, density_kg_m3=1000.0, gravity_m_s2=0.0)


def test_hydraulic_power_matches_rho_g_q_h() -> None:
    # Independent arithmetic vector from the superseded 0.04 m3/s FX02 case.
    power = hydraulic_power_w(998.2, 9.80665, 0.04, 33.0)
    assert power == pytest.approx(998.2 * 9.80665 * 0.04 * 33.0, rel=1e-15)


@pytest.mark.parametrize(
    ("flow", "head"),
    [(-0.001, 10.0), (0.001, -1.0)],
)
def test_hydraulic_power_rejects_non_physical_inputs(flow: float, head: float) -> None:
    with pytest.raises(ValidationError):
        hydraulic_power_w(998.2, 9.80665, flow, head)


def test_hydraulic_power_is_zero_at_zero_flow_or_zero_head() -> None:
    assert hydraulic_power_w(998.2, 9.80665, 0.0, 10.0) == 0.0
    assert hydraulic_power_w(998.2, 9.80665, 0.001, 0.0) == 0.0


def test_pump_and_wire_to_water_efficiency_are_distinct() -> None:
    hydraulic = 12921.478314188835
    shaft = 17822.728665725914
    pump = pump_efficiency(hydraulic, shaft)
    assert pump == pytest.approx(hydraulic / shaft, rel=1e-15)
    assert pump == pytest.approx(0.725, rel=1e-8)
    combined = wire_to_water_efficiency(
        pump,
        motor_efficiency=0.93,
        drive_efficiency=0.97,
    )
    assert combined == pytest.approx(pump * 0.93 * 0.97)
    assert combined < pump

    shaft_roundtrip = shaft_power_w(hydraulic, pump)
    assert shaft_roundtrip == pytest.approx(shaft, rel=1e-12)

    electrical = electrical_input_power_w(
        shaft_roundtrip,
        motor_efficiency=0.93,
        drive_efficiency=0.97,
    )
    assert electrical == pytest.approx(19756.93234200855, rel=1e-12)


def test_efficiency_rejects_non_physical_boundaries() -> None:
    with pytest.raises(ValidationError, match="greater than zero"):
        pump_efficiency(100.0, 0.0)
    with pytest.raises(ValidationError, match="non-physical"):
        pump_efficiency(101.0, 100.0)
    with pytest.raises(ValidationError, match="0, 1"):
        shaft_power_w(100.0, 0.0)
    with pytest.raises(ValidationError, match="0, 1"):
        electrical_input_power_w(100.0, motor_efficiency=1.01)


def test_specific_energy_consumption() -> None:
    assert specific_energy_consumption_j_per_m3(3.6e6, 10.0) == pytest.approx(3.6e5)
    assert specific_energy_consumption_kwh_per_m3(1.0, 10.0) == pytest.approx(0.1)
    electrical_power = 19756.93234200855
    flow = 0.04
    assert specific_energy_from_power_and_flow_kwh_per_m3(
        electrical_power,
        flow,
    ) == pytest.approx(electrical_power / (flow * 3.6e6), rel=1e-15)

    with pytest.raises(ValidationError, match="greater than zero"):
        specific_energy_consumption_j_per_m3(1.0, 0.0)
    with pytest.raises(ValidationError, match="greater than zero"):
        specific_energy_from_power_and_flow_kwh_per_m3(1000.0, 0.0)
