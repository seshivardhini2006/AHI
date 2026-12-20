"""Operating-constraint assessment for simulated AHI results."""

from __future__ import annotations

from ahi.domain.models import Junction, Network
from ahi.domain.types import PumpState
from ahi.simulation.results import (
    FeasibilityConstraints,
    FeasibilityReport,
    SimulationResult,
    Violation,
    ViolationKind,
)


def _pressure_violations(
    network: Network,
    result: SimulationResult,
    constraints: FeasibilityConstraints,
) -> list[Violation]:
    violations: list[Violation] = []
    for junction in network.nodes:
        if not isinstance(junction, Junction):
            continue
        node_result = result.junctions[junction.id]
        required = max(
            constraints.min_pressure_m,
            junction.required_pressure_m or 0.0,
        )
        if node_result.pressure_m < required - constraints.pressure_tolerance_m:
            violations.append(
                Violation(
                    kind=ViolationKind.LOW_PRESSURE,
                    element_id=junction.id,
                    message=(
                        f"Junction {junction.id!r} pressure {node_result.pressure_m:.3f} m "
                        f"is below the required {required:.3f} m"
                    ),
                    actual=node_result.pressure_m,
                    limit=required,
                    unit="m",
                )
            )
        if (
            constraints.max_pressure_m is not None
            and node_result.pressure_m
            > constraints.max_pressure_m + constraints.pressure_tolerance_m
        ):
            violations.append(
                Violation(
                    kind=ViolationKind.HIGH_PRESSURE,
                    element_id=junction.id,
                    message=(
                        f"Junction {junction.id!r} pressure {node_result.pressure_m:.3f} m "
                        f"exceeds the allowed {constraints.max_pressure_m:.3f} m"
                    ),
                    actual=node_result.pressure_m,
                    limit=constraints.max_pressure_m,
                    unit="m",
                )
            )
    return violations


def _pipe_violations(
    network: Network,
    result: SimulationResult,
    constraints: FeasibilityConstraints,
) -> list[Violation]:
    if constraints.max_velocity_m_s is None:
        return []
    violations: list[Violation] = []
    for pipe in network.pipes:
        pipe_result = result.pipes[pipe.id]
        velocity = abs(pipe_result.velocity_m_s)
        if velocity > constraints.max_velocity_m_s + 1e-9:
            violations.append(
                Violation(
                    kind=ViolationKind.HIGH_VELOCITY,
                    element_id=pipe.id,
                    message=(
                        f"Pipe {pipe.id!r} velocity {velocity:.3f} m/s exceeds "
                        f"{constraints.max_velocity_m_s:.3f} m/s"
                    ),
                    actual=velocity,
                    limit=constraints.max_velocity_m_s,
                    unit="m/s",
                )
            )
    return violations


def _pump_violations(
    network: Network,
    result: SimulationResult,
    constraints: FeasibilityConstraints,
) -> list[Violation]:
    violations: list[Violation] = []
    for pump in network.pumps:
        pump_result = result.pumps[pump.id]
        if pump.state is not PumpState.RUNNING:
            if abs(pump_result.flow_m3_s) > constraints.flow_tolerance_m3_s:
                violations.append(
                    Violation(
                        kind=ViolationKind.STOPPED_PUMP_FLOW,
                        element_id=pump.id,
                        message=(
                            f"Pump {pump.id!r} is {pump.state.value} but has flow "
                            f"{pump_result.flow_m3_s:.6f} m3/s"
                        ),
                        actual=pump_result.flow_m3_s,
                        limit=0.0,
                        unit="m3/s",
                    )
                )
            continue

        if pump_result.flow_m3_s < -constraints.flow_tolerance_m3_s:
            violations.append(
                Violation(
                    kind=ViolationKind.NEGATIVE_PUMP_FLOW,
                    element_id=pump.id,
                    message=f"Pump {pump.id!r} has negative flow {pump_result.flow_m3_s:.6f} m3/s",
                    actual=pump_result.flow_m3_s,
                    limit=0.0,
                    unit="m3/s",
                )
            )
        if pump_result.head_gain_m <= 0.0:
            violations.append(
                Violation(
                    kind=ViolationKind.PUMP_NOT_ADDING_HEAD,
                    element_id=pump.id,
                    message=(
                        f"Pump {pump.id!r} head gain {pump_result.head_gain_m:.3f} m "
                        "is not positive"
                    ),
                    actual=pump_result.head_gain_m,
                    limit=0.0,
                    unit="m",
                )
            )

        if constraints.check_pump_envelope:
            envelope = pump.effective_envelope
            if not envelope.contains_flow(pump_result.flow_m3_s) or not envelope.contains_head(
                pump_result.head_gain_m
            ):
                limit = envelope.max_flow_m3_s or pump_result.flow_m3_s
                violations.append(
                    Violation(
                        kind=ViolationKind.PUMP_OUTSIDE_ENVELOPE,
                        element_id=pump.id,
                        message=(
                            f"Pump {pump.id!r} operating point "
                            f"(Q={pump_result.flow_m3_s:.6f} m3/s, "
                            f"H={pump_result.head_gain_m:.3f} m) is outside its envelope"
                        ),
                        actual=pump_result.flow_m3_s,
                        limit=limit,
                        unit="m3/s",
                    )
                )

        if not pump.min_speed - 1e-9 <= pump_result.speed <= pump.max_speed + 1e-9:
            violations.append(
                Violation(
                    kind=ViolationKind.PUMP_SPEED_OUT_OF_RANGE,
                    element_id=pump.id,
                    message=(
                        f"Pump {pump.id!r} speed {pump_result.speed:.3f} is outside "
                        f"[{pump.min_speed:.3f}, {pump.max_speed:.3f}]"
                    ),
                    actual=pump_result.speed,
                    limit=pump.max_speed,
                    unit="relative speed",
                )
            )
    return violations


def _demand_violations(
    network: Network,
    result: SimulationResult,
    constraints: FeasibilityConstraints,
) -> list[Violation]:
    violations: list[Violation] = []
    for junction in network.nodes:
        if not isinstance(junction, Junction):
            continue
        actual = result.junctions[junction.id].demand_m3_s
        expected = junction.demand_m3_s
        tolerance = max(constraints.flow_tolerance_m3_s, 1e-6 * max(abs(expected), 1.0))
        if abs(actual - expected) > tolerance:
            violations.append(
                Violation(
                    kind=ViolationKind.DEMAND_NOT_MET,
                    element_id=junction.id,
                    message=(
                        f"Junction {junction.id!r} delivered demand {actual:.6f} m3/s "
                        f"does not match the defined {expected:.6f} m3/s"
                    ),
                    actual=actual,
                    limit=expected,
                    unit="m3/s",
                )
            )
    return violations


def _notes(network: Network, result: SimulationResult) -> list[str]:
    notes: list[str] = []
    for pump in network.pumps:
        pump_result = result.pumps[pump.id]
        if pump.state is PumpState.RUNNING and pump_result.hydraulic_power_w is not None:
            if pump_result.pump_efficiency is None:
                notes.append(
                    f"Electrical power for pump {pump.id!r} is unavailable: no "
                    "operating-point pump efficiency was available."
                )
            elif pump_result.electrical_power_w is None:
                notes.append(
                    f"Electrical power for pump {pump.id!r} is unavailable: no explicit "
                    "motor/electrical efficiency boundary was supplied."
                )
    if any(pump.state is PumpState.STANDBY for pump in network.pumps):
        notes.append(
            "Standby pumps are treated as closed in the steady-state scenario; no automatic "
            "changeover is modelled."
        )
    return notes


def evaluate_feasibility(
    network: Network,
    result: SimulationResult,
    constraints: FeasibilityConstraints | None = None,
) -> FeasibilityReport:
    """Assess pressure, velocity, demand and pump operating constraints.

    The assessment is performed on AHI-owned result types only.  It does not
    call the hydraulic solver again.
    """

    effective_constraints = constraints or FeasibilityConstraints()
    violations = [
        *_pressure_violations(network, result, effective_constraints),
        *_pipe_violations(network, result, effective_constraints),
        *_pump_violations(network, result, effective_constraints),
        *_demand_violations(network, result, effective_constraints),
    ]
    return FeasibilityReport(
        violations=tuple(violations),
        notes=tuple(_notes(network, result)),
    )
