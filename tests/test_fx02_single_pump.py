"""FX02: single-pump analytical fixture and explicit energy boundaries."""

from __future__ import annotations

import pytest

from ahi.domain import (
    DriveType,
    Junction,
    Network,
    Pipe,
    Pump,
    PumpControlMode,
    Reservoir,
)
from ahi.simulation import EpanetAdapter
from support import (
    EPANET_VISCOSITY_M2_S,
    fx02_network,
    linear_efficiency,
    quadratic_curve,
    reference_head_loss,
)

DEMAND_M3_S = 0.03
SHUTOFF_HEAD_M = 45.0
CURVE_COEFFICIENT = 7500.0
EXPECTED_HEAD_GAIN_M = 38.25
EXPECTED_DISCHARGE_HEAD_M = 10.0 + EXPECTED_HEAD_GAIN_M
EXPECTED_EFFICIENCY = 0.71875
RHO = 998.2
G = 9.80665


def test_fx02_flow_head_hydraulic_power_and_electrical_power() -> None:
    result = EpanetAdapter().simulate(
        fx02_network(
            efficiency_curve=linear_efficiency(),
            motor_efficiency=0.93,
            drive_efficiency=0.97,
            drive_type=DriveType.VFD,
        )
    )

    pump = result.pumps["PU"]
    discharge = result.junctions["D"]
    delivery = result.junctions["J"]

    assert pump.flow_m3_s == pytest.approx(DEMAND_M3_S, rel=1e-6)
    assert pump.head_gain_m == pytest.approx(EXPECTED_HEAD_GAIN_M, abs=1e-6)
    assert pump.head_gain_m == pytest.approx(
        quadratic_curve(SHUTOFF_HEAD_M, CURVE_COEFFICIENT).head_at_flow(pump.flow_m3_s),
        abs=1e-6,
    )
    assert pump.suction_head_m == pytest.approx(10.0)
    assert pump.discharge_head_m == pytest.approx(EXPECTED_DISCHARGE_HEAD_M)

    # A pump head gain is not a discharge pressure head.
    assert discharge.head_m == pytest.approx(EXPECTED_DISCHARGE_HEAD_M)
    assert discharge.pressure_m == pytest.approx(EXPECTED_DISCHARGE_HEAD_M)
    assert pump.head_gain_m != pytest.approx(discharge.pressure_m)

    reference = reference_head_loss(
        pump.flow_m3_s,
        length_m=200.0,
        diameter_m=0.25,
        roughness_m=1.0e-4,
        minor_loss_coefficient=0.5,
        viscosity_m2_s=EPANET_VISCOSITY_M2_S,
    )
    assert discharge.head_m - delivery.head_m == pytest.approx(
        reference.total_loss_m,
        rel=5.0e-3,
    )
    assert delivery.demand_m3_s == pytest.approx(DEMAND_M3_S, rel=1e-6)

    expected_hydraulic = RHO * G * DEMAND_M3_S * EXPECTED_HEAD_GAIN_M
    assert pump.hydraulic_power_w == pytest.approx(expected_hydraulic, rel=1e-6)
    assert pump.pump_efficiency == pytest.approx(EXPECTED_EFFICIENCY, rel=1e-8)
    expected_shaft = expected_hydraulic / EXPECTED_EFFICIENCY
    expected_electrical = expected_shaft / (0.93 * 0.97)
    assert pump.shaft_power_w == pytest.approx(expected_shaft, rel=1e-6)
    assert pump.electrical_power_w == pytest.approx(expected_electrical, rel=1e-6)
    assert pump.wire_to_water_efficiency == pytest.approx(EXPECTED_EFFICIENCY * 0.93 * 0.97)
    assert pump.specific_energy_kwh_per_m3 == pytest.approx(
        expected_electrical / (DEMAND_M3_S * 3.6e6),
        rel=1e-6,
    )

    assert result.summary.total_hydraulic_power_w == pytest.approx(
        expected_hydraulic,
        rel=1e-6,
    )
    assert result.summary.total_electrical_power_w == pytest.approx(
        expected_electrical,
        rel=1e-6,
    )
    assert result.provenance.value == "simulated_hydraulics_with_calculated_energy"
    assert result.feasibility.is_feasible


def test_fx02_without_motor_boundary_has_no_electrical_or_sec_result() -> None:
    result = EpanetAdapter().simulate(fx02_network(efficiency_curve=linear_efficiency()))
    pump = result.pumps["PU"]
    assert pump.hydraulic_power_w is not None
    assert pump.shaft_power_w is not None
    assert pump.electrical_power_w is None
    assert pump.wire_to_water_efficiency is None
    assert pump.specific_energy_kwh_per_m3 is None
    assert result.summary.total_electrical_power_w is None
    assert result.summary.total_specific_energy_kwh_per_m3 is None
    assert any("no explicit motor" in note for note in result.feasibility.notes)


def test_fx02_without_efficiency_curve_has_no_shaft_or_electrical_result() -> None:
    result = EpanetAdapter().simulate(fx02_network(motor_efficiency=0.93))
    pump = result.pumps["PU"]
    assert pump.hydraulic_power_w is not None
    assert pump.pump_efficiency is None
    assert pump.shaft_power_w is None
    assert pump.electrical_power_w is None
    assert result.summary.total_shaft_power_w is None
    assert any("no operating-point pump efficiency" in note for note in result.feasibility.notes)


def test_fx02_efficiency_outside_curve_disables_electrical_result() -> None:
    small_efficiency_curve = linear_efficiency(max_flow_m3_s=0.02)
    result = EpanetAdapter().simulate(
        fx02_network(
            efficiency_curve=small_efficiency_curve,
            motor_efficiency=0.93,
        )
    )
    pump = result.pumps["PU"]
    assert pump.flow_m3_s == pytest.approx(DEMAND_M3_S, rel=1e-6)
    assert pump.hydraulic_power_w is not None
    assert pump.pump_efficiency is None
    assert pump.electrical_power_w is None
    assert any("outside the supplied efficiency curve" in warning for warning in result.warnings)


def test_fx02_variable_speed_pump_follows_affinity_laws() -> None:
    curve = quadratic_curve(SHUTOFF_HEAD_M, CURVE_COEFFICIENT)
    speed = 0.8
    variable_speed_demand_m3_s = 0.024
    network = Network(
        id="FX02-VS",
        nodes=(
            Reservoir("R", 10.0),
            Junction("D", 0.0, 0.0),
            Junction("J", 0.0, variable_speed_demand_m3_s),
        ),
        pipes=(Pipe("P", "D", "J", 200.0, 0.25, 1.0e-4, 0.5),),
        pumps=(
            Pump(
                "PU",
                "R",
                "D",
                curve,
                control_mode=PumpControlMode.VARIABLE_SPEED,
                speed=speed,
                min_speed=0.5,
                max_speed=1.0,
            ),
        ),
    )
    result = EpanetAdapter().simulate(network)
    pump = result.pumps["PU"]
    expected_head = speed**2 * curve.head_at_flow(variable_speed_demand_m3_s / speed)
    assert pump.speed == pytest.approx(speed)
    assert pump.flow_m3_s == pytest.approx(variable_speed_demand_m3_s, rel=1e-6)
    assert pump.head_gain_m == pytest.approx(expected_head, abs=1e-6)
    assert expected_head == pytest.approx(24.48)


def test_fx02_insufficient_delivery_pressure_is_reported_not_silently_accepted() -> None:
    result = EpanetAdapter().simulate(fx02_network(required_pressure_m=50.0))
    delivery = result.junctions["J"]
    assert delivery.pressure_m < 50.0
    assert not delivery.pressure_ok
    assert result.feasibility.violations
    assert any(
        violation.kind.value == "low_pressure" for violation in result.feasibility.violations
    )
