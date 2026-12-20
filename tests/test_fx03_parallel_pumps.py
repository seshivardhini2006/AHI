"""FX03: parallel pumps through shared suction/discharge headers."""

from __future__ import annotations

import pytest

from ahi.domain import DriveType, PumpState
from ahi.simulation import EpanetAdapter
from support import (
    linear_efficiency,
    quadratic_curve,
    station_network,
)

DEMAND_M3_S = 0.06
RHO = 998.2
G = 9.80665


def test_fx03_identical_parallel_pumps_split_flow_and_share_head() -> None:
    curve = quadratic_curve(45.0, 7500.0)
    result = EpanetAdapter().simulate(
        station_network(
            curve_a=curve,
            curve_b=curve,
            efficiency_curve=linear_efficiency(max_flow_m3_s=0.1),
            motor_efficiency=0.93,
            drive_efficiency=0.97,
            drive_type=DriveType.VFD,
        )
    )

    pump_a = result.pumps["PA"]
    pump_b = result.pumps["PB"]
    expected_individual_flow = DEMAND_M3_S / 2.0
    expected_head = curve.head_at_flow(expected_individual_flow)

    assert pump_a.flow_m3_s == pytest.approx(expected_individual_flow, rel=1e-6)
    assert pump_b.flow_m3_s == pytest.approx(expected_individual_flow, rel=1e-6)
    assert pump_a.head_gain_m == pytest.approx(expected_head, abs=1e-6)
    assert pump_b.head_gain_m == pytest.approx(expected_head, abs=1e-6)
    assert result.summary.total_pump_flow_m3_s == pytest.approx(DEMAND_M3_S, rel=1e-6)
    assert result.summary.total_demand_m3_s == pytest.approx(DEMAND_M3_S)

    # The station head gain is not the sum of the individual pump heads.
    assert pump_a.head_gain_m == pytest.approx(pump_b.head_gain_m)
    assert result.summary.total_hydraulic_power_w == pytest.approx(
        RHO * G * DEMAND_M3_S * expected_head,
        rel=1e-6,
    )
    assert result.summary.total_electrical_power_w == pytest.approx(
        2.0 * (pump_a.electrical_power_w or 0.0),
        rel=1e-6,
    )
    assert result.feasibility.is_feasible
    assert result.feasibility.notes == ()


def test_fx03_one_stopped_pump_has_zero_flow_and_zero_head_gain() -> None:
    curve = quadratic_curve(45.0, 7500.0)
    result = EpanetAdapter().simulate(
        station_network(
            curve_a=curve,
            curve_b=curve,
            demand_m3_s=0.03,
            state_b=PumpState.STOPPED,
        )
    )
    pump_a = result.pumps["PA"]
    pump_b = result.pumps["PB"]
    assert pump_a.flow_m3_s == pytest.approx(0.03, abs=1e-7)
    assert pump_a.head_gain_m > 0.0
    assert pump_b.flow_m3_s == pytest.approx(0.0, abs=1e-12)
    assert pump_b.head_gain_m == 0.0
    assert pump_b.hydraulic_power_w == 0.0
    assert pump_b.solver_status == "closed"
    assert result.feasibility.is_feasible


def test_fx03_standby_pump_is_closed_and_reported() -> None:
    curve = quadratic_curve(45.0, 7500.0)
    result = EpanetAdapter().simulate(
        station_network(
            curve_a=curve,
            curve_b=curve,
            demand_m3_s=0.03,
            state_b=PumpState.STANDBY,
        )
    )
    assert result.pumps["PB"].state is PumpState.STANDBY
    assert result.pumps["PB"].flow_m3_s == pytest.approx(0.0, abs=1e-12)
    assert any("standby" in warning.lower() for warning in result.warnings)
    assert any("standby" in note.lower() for note in result.feasibility.notes)


def test_fx03_incomplete_energy_boundary_does_not_partially_report_totals() -> None:
    from ahi.domain import (
        Junction,
        Network,
        Pipe,
        Pump,
        PumpStation,
        Reservoir,
    )

    curve = quadratic_curve(45.0, 7500.0)
    efficiency = linear_efficiency(max_flow_m3_s=0.1)
    network = Network(
        id="PARTIAL",
        nodes=(
            Reservoir("R", 10.0),
            Junction("S", 0.0, 0.0),
            Junction("D", 0.0, 0.0),
            Junction("J", 0.0, DEMAND_M3_S),
        ),
        pipes=(
            Pipe("PS", "R", "S", 10.0, 0.4, 1.0e-4),
            Pipe("PD", "D", "J", 100.0, 0.3, 1.0e-4),
        ),
        pumps=(
            Pump(
                "PA",
                "S",
                "D",
                curve,
                efficiency_curve=efficiency,
                motor_efficiency=0.93,
            ),
            Pump("PB", "S", "D", curve),
        ),
        stations=(PumpStation("ST", "S", "D", ("PA", "PB")),),
    )
    result = EpanetAdapter().simulate(network)
    assert result.pumps["PA"].electrical_power_w is not None
    assert result.pumps["PB"].electrical_power_w is None
    assert result.summary.total_hydraulic_power_w is not None
    assert result.summary.total_shaft_power_w is None
    assert result.summary.total_electrical_power_w is None
    assert result.summary.total_specific_energy_kwh_per_m3 is None
