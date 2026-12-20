"""Domain-model validation, curve semantics and topology constraints."""

from __future__ import annotations

import math

import pytest

from ahi.domain import (
    DriveType,
    EfficiencyCurve,
    EfficiencyCurvePoint,
    Junction,
    Network,
    Pipe,
    Pump,
    PumpControlMode,
    PumpCurve,
    PumpCurvePoint,
    PumpEnvelope,
    PumpState,
    PumpStation,
    Reservoir,
)
from ahi.errors import OutsideOperatingEnvelopeError, ValidationError
from support import fx01_network, quadratic_curve


def _simple_pump(**overrides: object) -> Pump:
    values: dict[str, object] = {
        "id": "PU",
        "suction_node_id": "R",
        "discharge_node_id": "J",
        "curve": quadratic_curve(45.0, 7500.0),
    }
    values.update(overrides)
    return Pump(**values)  # type: ignore[arg-type]


def test_valid_network_and_indexes() -> None:
    network = fx01_network()
    assert network.node_by_id["R"] == Reservoir("R", 60.0)
    assert set(network.junction_by_id) == {"J"}
    assert set(network.reservoir_by_id) == {"R"}
    assert network.total_demand_m3_s == pytest.approx(0.04)
    assert network.pipe_by_id["P"].roughness_m == 1.0e-4


def test_duplicate_ids_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicated") as caught:
        Network(
            id="DUP",
            nodes=(
                Reservoir("R", 10.0),
                Junction("J", 0.0, 0.01),
                Junction("J", 0.0, 0.02),
            ),
            pipes=(Pipe("P", "R", "J", 10.0, 0.1, 1.0e-4),),
            pumps=(),
        )
    assert caught.value.code == "duplicate_id"


def test_missing_pipe_node_is_rejected() -> None:
    with pytest.raises(ValidationError, match="missing start node") as caught:
        Network(
            id="MISSING",
            nodes=(Reservoir("R", 10.0), Junction("J", 0.0, 0.01)),
            pipes=(Pipe("P", "X", "J", 10.0, 0.1, 1.0e-4),),
            pumps=(),
        )
    assert caught.value.code == "missing_pipe_node"


def test_disconnected_demand_is_rejected() -> None:
    with pytest.raises(ValidationError, match="not reachable") as caught:
        Network(
            id="DISCONNECTED",
            nodes=(Reservoir("R", 10.0), Junction("J", 0.0, 0.01)),
            pipes=(),
            pumps=(),
        )
    assert caught.value.code == "disconnected_demand"


def test_disconnected_zero_demand_node_is_rejected() -> None:
    with pytest.raises(ValidationError) as caught:
        Network(
            id="DISCONNECTED_EMPTY",
            nodes=(Reservoir("R", 10.0), Junction("J", 0.0, 0.0)),
            pipes=(),
            pumps=(),
        )
    assert caught.value.code == "disconnected_node"


def test_network_requires_reservoir_and_junction() -> None:
    with pytest.raises(ValidationError, match="reservoir"):
        Network(
            id="NO_RES",
            nodes=(Junction("J", 0.0, 0.0),),
            pipes=(),
            pumps=(),
        )
    with pytest.raises(ValidationError, match="junction"):
        Network(
            id="NO_JUNCTION",
            nodes=(Reservoir("R", 10.0),),
            pipes=(),
            pumps=(),
        )


def test_pump_station_header_mismatch_is_rejected() -> None:
    with pytest.raises(ValidationError, match="suction does not match") as caught:
        Network(
            id="BAD_STATION",
            nodes=(
                Reservoir("R", 10.0),
                Junction("S", 0.0, 0.0),
                Junction("D", 0.0, 0.0),
                Junction("X", 0.0, 0.0),
                Junction("J", 0.0, 0.05),
            ),
            pipes=(Pipe("PS", "R", "S", 10.0, 0.4, 1.0e-4),),
            pumps=(_simple_pump(id="PA", suction_node_id="S", discharge_node_id="D"),),
            stations=(PumpStation("ST", "X", "D", ("PA",)),),
        )
    assert caught.value.code == "station_header_mismatch"


def test_station_pump_must_exist_and_be_unique_to_a_station() -> None:
    with pytest.raises(ValidationError, match="missing pump"):
        Network(
            id="MISSING_PUMP",
            nodes=(
                Reservoir("R", 10.0),
                Junction("S", 0.0, 0.0),
                Junction("J", 0.0, 0.01),
            ),
            pipes=(Pipe("PS", "R", "S", 10.0, 0.4, 1.0e-4),),
            pumps=(_simple_pump(id="PA", suction_node_id="S", discharge_node_id="J"),),
            stations=(PumpStation("ST", "S", "J", ("PA", "PX")),),
        )

    with pytest.raises(ValidationError, match="more than one station"):
        Network(
            id="TWO_STATIONS",
            nodes=(
                Reservoir("R", 10.0),
                Junction("S", 0.0, 0.0),
                Junction("J", 0.0, 0.01),
            ),
            pipes=(Pipe("PS", "R", "S", 10.0, 0.4, 1.0e-4),),
            pumps=(_simple_pump(id="PA", suction_node_id="S", discharge_node_id="J"),),
            stations=(
                PumpStation("ST1", "S", "J", ("PA",)),
                PumpStation("ST2", "S", "J", ("PA",)),
            ),
        )


def test_pump_curve_requires_strictly_decreasing_head_and_increasing_flow() -> None:
    with pytest.raises(ValidationError, match="strictly increasing"):
        PumpCurve(
            (
                PumpCurvePoint(0.0, 45.0),
                PumpCurvePoint(0.03, 40.0),
                PumpCurvePoint(0.03, 35.0),
            )
        )
    with pytest.raises(ValidationError, match="strictly decreasing"):
        PumpCurve(
            (
                PumpCurvePoint(0.0, 45.0),
                PumpCurvePoint(0.03, 40.0),
                PumpCurvePoint(0.06, 42.0),
            )
        )
    with pytest.raises(ValidationError, match="zero flow"):
        PumpCurve((PumpCurvePoint(0.01, 45.0), PumpCurvePoint(0.06, 20.0)))
    with pytest.raises(ValidationError, match="at least two points"):
        PumpCurve((PumpCurvePoint(0.0, 45.0),))
    with pytest.raises(ValidationError, match="shutoff"):
        PumpCurve((PumpCurvePoint(0.0, 0.0), PumpCurvePoint(0.06, 20.0)))


def test_pump_curve_interpolation_and_affinity_laws() -> None:
    curve = quadratic_curve(45.0, 7500.0)
    assert curve.head_at_flow(0.03) == pytest.approx(38.25)
    assert curve.head_at_flow(0.045) == pytest.approx(28.125)
    assert curve.head_at_speed(0.024, 0.8) == pytest.approx(0.8**2 * curve.head_at_flow(0.03))
    with pytest.raises(OutsideOperatingEnvelopeError):
        curve.head_at_flow(0.061)
    with pytest.raises(OutsideOperatingEnvelopeError):
        curve.head_at_speed(0.06, 0.8)


def test_efficiency_curve_validation_and_lookup() -> None:
    curve = EfficiencyCurve(
        (
            EfficiencyCurvePoint(0.0, 0.65),
            EfficiencyCurvePoint(0.04, 0.80),
            EfficiencyCurvePoint(0.08, 0.70),
        )
    )
    assert curve.efficiency_at_flow(0.02) == pytest.approx(0.725)
    assert curve.efficiency_at_flow(0.08) == pytest.approx(0.70)
    with pytest.raises(OutsideOperatingEnvelopeError):
        curve.efficiency_at_flow(0.09)
    with pytest.raises(ValidationError, match=r"\[0, 1\]"):
        EfficiencyCurvePoint(0.01, 1.2)
    with pytest.raises(ValidationError, match="greater than zero"):
        EfficiencyCurvePoint(0.01, 0.0)


def test_pump_fixed_and_variable_speed_rules() -> None:
    _simple_pump()
    variable = _simple_pump(
        control_mode=PumpControlMode.VARIABLE_SPEED,
        speed=0.8,
        min_speed=0.5,
        max_speed=1.0,
    )
    assert variable.speed == 0.8

    with pytest.raises(ValidationError, match=r"speed = 1\.0"):
        _simple_pump(speed=0.9)
    with pytest.raises(ValidationError, match=r"min_speed = max_speed"):
        _simple_pump(min_speed=0.5, max_speed=1.0)
    with pytest.raises(ValidationError, match="greater than zero"):
        _simple_pump(
            control_mode=PumpControlMode.VARIABLE_SPEED,
            speed=0.0,
            min_speed=0.5,
            max_speed=1.0,
        )
    with pytest.raises(ValidationError, match="between min_speed and max_speed"):
        _simple_pump(
            control_mode=PumpControlMode.VARIABLE_SPEED,
            speed=1.2,
            min_speed=0.5,
            max_speed=1.0,
        )
    with pytest.raises(ValidationError, match="max_speed"):
        _simple_pump(
            control_mode=PumpControlMode.VARIABLE_SPEED,
            speed=0.8,
            min_speed=1.0,
            max_speed=0.5,
        )


def test_pump_electrical_boundary_and_envelope_rules() -> None:
    pump = _simple_pump(
        motor_efficiency=0.93,
        drive_efficiency=0.97,
        drive_type=DriveType.VFD,
    )
    assert pump.electrical_boundary_available
    assert pump.drive_efficiency == 0.97
    with pytest.raises(ValidationError, match="drive_type"):
        _simple_pump(drive_efficiency=0.97)
    with pytest.raises(ValidationError, match="0, 1"):
        _simple_pump(motor_efficiency=0.0)
    with pytest.raises(ValidationError, match="exceeds the supplied pump curve"):
        _simple_pump(envelope=PumpEnvelope(max_flow_m3_s=0.07))
    with pytest.raises(ValidationError, match="exceeds the pump shutoff"):
        _simple_pump(envelope=PumpEnvelope(max_head_m=50.0))
    with pytest.raises(ValidationError, match="max_flow_m3_s"):
        PumpEnvelope(min_flow_m3_s=0.05, max_flow_m3_s=0.04)


def test_pump_states_are_preserved() -> None:
    pump = _simple_pump(state=PumpState.STANDBY)
    assert pump.state is PumpState.STANDBY
    assert not pump.is_running
    running = _simple_pump(state=PumpState.RUNNING)
    assert running.is_running


def test_junction_and_pipe_validation() -> None:
    with pytest.raises(ValidationError, match="demand_m3_s"):
        Junction("J", 0.0, -0.01)
    with pytest.raises(ValidationError, match="required_pressure_m"):
        Junction("J", 0.0, 0.01, required_pressure_m=-1.0)
    with pytest.raises(ValidationError, match="length_m"):
        Pipe("P", "A", "B", 0.0, 0.1, 1.0e-4)
    with pytest.raises(ValidationError, match="diameter_m"):
        Pipe("P", "A", "B", 1.0, -0.1, 1.0e-4)
    with pytest.raises(ValidationError, match="roughness_m"):
        Pipe("P", "A", "B", 1.0, 0.1, -1.0e-6)
    with pytest.raises(ValidationError, match="minor_loss"):
        Pipe("P", "A", "B", 1.0, 0.1, 1.0e-4, minor_loss_coefficient=-1.0)


def test_invalid_ids_and_non_finite_values_are_rejected() -> None:
    with pytest.raises(ValidationError, match="Junction id"):
        Junction("bad id", 0.0)
    with pytest.raises(ValidationError, match="finite"):
        Junction("J", math.nan)
    with pytest.raises(ValidationError, match="finite"):
        Reservoir("R", math.inf)


def test_station_requires_pumps_and_distinct_headers() -> None:
    with pytest.raises(ValidationError, match="at least one pump"):
        PumpStation("ST", "S", "D", ())
    with pytest.raises(ValidationError, match="unique"):
        PumpStation("ST", "S", "D", ("PA", "PA"))
    with pytest.raises(ValidationError, match="must differ"):
        PumpStation("ST", "S", "S", ("PA",))
