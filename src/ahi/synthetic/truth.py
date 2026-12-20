"""Solver-derived simulated physical truth for WP03.

Every truth value comes from an executed Stage 2 EPANET simulation.  No value
in this module is fabricated, interpolated or copied from a pump curve.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ahi.domain import Network, PumpState
from ahi.errors import SimulationError, ValidationError
from ahi.simulation import (
    EpanetAdapter,
    SimulationResult,
    SolverInfo,
    ViolationKind,
)
from ahi.synthetic.networks import build_network
from ahi.synthetic.scenarios import OperatingPoint, Scenario
from ahi.synthetic.types import ElementType, TrajectoryKind

TRUTH_PROVENANCE = "synthetic_simulated_truth"

# These violations mean the operating point is not a usable sample.  Low
# pressure is not rejected: it is a legitimate DDA outcome and stays flagged.
_REJECTING_VIOLATIONS = frozenset(
    {
        ViolationKind.PUMP_OUTSIDE_ENVELOPE,
        ViolationKind.NEGATIVE_PUMP_FLOW,
        ViolationKind.PUMP_SPEED_OUT_OF_RANGE,
        ViolationKind.STOPPED_PUMP_FLOW,
        ViolationKind.PUMP_NOT_ADDING_HEAD,
    }
)


@dataclass(frozen=True, slots=True)
class TruthRecord:
    """One element of simulated truth at one timestamp.

    The table is long-format: ``element_type`` and ``element_id`` identify the
    row, and fields that do not apply to that element are ``None``.
    """

    timestamp: datetime
    scenario_id: str
    configuration_id: str
    family: str
    trajectory_kind: str
    element_type: str
    element_id: str
    pump_state: str | None = None
    speed: float | None = None
    flow_m3_s: float | None = None
    head_m: float | None = None
    pressure_m: float | None = None
    pressure_ok: bool | None = None
    head_gain_m: float | None = None
    head_loss_m: float | None = None
    velocity_m_s: float | None = None
    hydraulic_power_w: float | None = None
    pump_efficiency: float | None = None
    shaft_power_w: float | None = None
    motor_efficiency: float | None = None
    drive_efficiency: float | None = None
    drive_type: str | None = None
    electrical_power_w: float | None = None
    solver_status: str = "n/a"
    feasible: bool | None = None
    violations: str = ""
    warnings: str = ""
    unit_system: str = "SI"
    provenance: str = TRUTH_PROVENANCE

    def to_row(self) -> dict[str, object]:
        """Return a column-name to value mapping for Parquet export."""

        return {
            "timestamp": self.timestamp,
            "scenario_id": self.scenario_id,
            "configuration_id": self.configuration_id,
            "family": self.family,
            "trajectory_kind": self.trajectory_kind,
            "element_type": self.element_type,
            "element_id": self.element_id,
            "pump_state": self.pump_state,
            "speed": self.speed,
            "flow_m3_s": self.flow_m3_s,
            "head_m": self.head_m,
            "pressure_m": self.pressure_m,
            "pressure_ok": self.pressure_ok,
            "head_gain_m": self.head_gain_m,
            "head_loss_m": self.head_loss_m,
            "velocity_m_s": self.velocity_m_s,
            "hydraulic_power_w": self.hydraulic_power_w,
            "pump_efficiency": self.pump_efficiency,
            "shaft_power_w": self.shaft_power_w,
            "motor_efficiency": self.motor_efficiency,
            "drive_efficiency": self.drive_efficiency,
            "drive_type": self.drive_type,
            "electrical_power_w": self.electrical_power_w,
            "solver_status": self.solver_status,
            "feasible": self.feasible,
            "violations": self.violations,
            "warnings": self.warnings,
            "unit_system": self.unit_system,
            "provenance": self.provenance,
        }


@dataclass(frozen=True, slots=True)
class GenerationFailure:
    """A recorded simulation failure or rejected operating point."""

    scenario_id: str
    configuration_id: str
    timestamp: datetime
    reason: str
    code: str
    message: str
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "scenario_id": self.scenario_id,
            "configuration_id": self.configuration_id,
            "timestamp": self.timestamp.isoformat(),
            "reason": self.reason,
            "code": self.code,
            "message": self.message,
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True, slots=True)
class TruthDiagnostics:
    """Aggregate numerical diagnostics for the truth dataset."""

    scenarios_total: int
    scenarios_complete: int
    scenarios_with_failures: int
    points_attempted: int
    points_accepted: int
    points_failed: int
    min_pressure_m: float | None = None
    max_pressure_m: float | None = None
    max_velocity_m_s: float | None = None
    max_abs_pump_flow_m3_s: float | None = None
    max_pump_head_gain_m: float | None = None
    max_electrical_power_w: float | None = None

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "scenarios_total": self.scenarios_total,
            "scenarios_complete": self.scenarios_complete,
            "scenarios_with_failures": self.scenarios_with_failures,
            "points_attempted": self.points_attempted,
            "points_accepted": self.points_accepted,
            "points_failed": self.points_failed,
            "min_pressure_m": self.min_pressure_m,
            "max_pressure_m": self.max_pressure_m,
            "max_velocity_m_s": self.max_velocity_m_s,
            "max_abs_pump_flow_m3_s": self.max_abs_pump_flow_m3_s,
            "max_pump_head_gain_m": self.max_pump_head_gain_m,
            "max_electrical_power_w": self.max_electrical_power_w,
        }


@dataclass(frozen=True, slots=True)
class TruthGenerationResult:
    """Truth records plus everything that failed or was rejected."""

    records: tuple[TruthRecord, ...]
    failures: tuple[GenerationFailure, ...]
    diagnostics: TruthDiagnostics
    solver: SolverInfo | None
    scenarios: tuple[Scenario, ...]


def _warnings_text(result: SimulationResult) -> str:
    return " | ".join(result.warnings)


def _violations_text(result: SimulationResult) -> str:
    return " | ".join(
        f"{violation.kind.value}:{violation.element_id}:{violation.message}"
        for violation in result.feasibility.violations
    )


def _record(
    scenario: Scenario,
    point: OperatingPoint,
    element_type: ElementType,
    element_id: str,
    *,
    pump_state: str | None = None,
    speed: float | None = None,
    flow_m3_s: float | None = None,
    head_m: float | None = None,
    pressure_m: float | None = None,
    pressure_ok: bool | None = None,
    head_gain_m: float | None = None,
    head_loss_m: float | None = None,
    velocity_m_s: float | None = None,
    hydraulic_power_w: float | None = None,
    pump_efficiency: float | None = None,
    shaft_power_w: float | None = None,
    motor_efficiency: float | None = None,
    drive_efficiency: float | None = None,
    drive_type: str | None = None,
    electrical_power_w: float | None = None,
    solver_status: str = "n/a",
    feasible: bool | None = None,
    violations: str = "",
    warnings: str = "",
) -> TruthRecord:
    return TruthRecord(
        timestamp=point.timestamp,
        scenario_id=scenario.scenario_id,
        configuration_id=scenario.configuration_id,
        family=scenario.family.value,
        trajectory_kind=scenario.trajectory_kind.value,
        element_type=element_type.value,
        element_id=element_id,
        pump_state=pump_state,
        speed=speed,
        flow_m3_s=flow_m3_s,
        head_m=head_m,
        pressure_m=pressure_m,
        pressure_ok=pressure_ok,
        head_gain_m=head_gain_m,
        head_loss_m=head_loss_m,
        velocity_m_s=velocity_m_s,
        hydraulic_power_w=hydraulic_power_w,
        pump_efficiency=pump_efficiency,
        shaft_power_w=shaft_power_w,
        motor_efficiency=motor_efficiency,
        drive_efficiency=drive_efficiency,
        drive_type=drive_type,
        electrical_power_w=electrical_power_w,
        solver_status=solver_status,
        feasible=feasible,
        violations=violations,
        warnings=warnings,
    )


def _records_for_point(
    scenario: Scenario,
    point: OperatingPoint,
    result: SimulationResult,
) -> tuple[TruthRecord, ...]:
    warnings = _warnings_text(result)
    violations = _violations_text(result)
    records: list[TruthRecord] = [
        _record(
            scenario,
            point,
            ElementType.NETWORK,
            result.network_id,
            flow_m3_s=result.summary.total_pump_flow_m3_s,
            hydraulic_power_w=result.summary.total_hydraulic_power_w,
            shaft_power_w=result.summary.total_shaft_power_w,
            electrical_power_w=result.summary.total_electrical_power_w,
            solver_status="simulated",
            feasible=result.feasibility.is_feasible,
            violations=violations,
            warnings=warnings,
        )
    ]

    for pump in result.pumps.values():
        records.append(
            _record(
                scenario,
                point,
                ElementType.PUMP,
                pump.id,
                pump_state=pump.state.value,
                speed=pump.speed,
                flow_m3_s=pump.flow_m3_s,
                head_m=pump.discharge_head_m,
                head_gain_m=pump.head_gain_m,
                hydraulic_power_w=pump.hydraulic_power_w,
                pump_efficiency=pump.pump_efficiency,
                shaft_power_w=pump.shaft_power_w,
                motor_efficiency=pump.motor_efficiency,
                drive_efficiency=pump.drive_efficiency,
                drive_type=pump.drive_type.value,
                electrical_power_w=pump.electrical_power_w,
                solver_status=pump.solver_status,
                warnings=warnings,
            )
        )

    for pipe in result.pipes.values():
        records.append(
            _record(
                scenario,
                point,
                ElementType.PIPE,
                pipe.id,
                flow_m3_s=pipe.flow_m3_s,
                head_loss_m=pipe.head_loss_m,
                velocity_m_s=pipe.velocity_m_s,
                warnings=warnings,
            )
        )

    for junction in result.junctions.values():
        records.append(
            _record(
                scenario,
                point,
                ElementType.JUNCTION,
                junction.id,
                flow_m3_s=junction.demand_m3_s,
                head_m=junction.head_m,
                pressure_m=junction.pressure_m,
                pressure_ok=junction.pressure_ok,
                warnings=warnings,
            )
        )

    for reservoir in result.reservoirs.values():
        records.append(
            _record(
                scenario,
                point,
                ElementType.RESERVOIR,
                reservoir.id,
                flow_m3_s=reservoir.net_outflow_m3_s,
                head_m=reservoir.head_m,
                warnings=warnings,
            )
        )

    return tuple(records)


def _rejection(result: SimulationResult) -> str | None:
    rejecting = [
        violation
        for violation in result.feasibility.violations
        if violation.kind in _REJECTING_VIOLATIONS
    ]
    if not rejecting:
        return None
    return " | ".join(f"{item.kind.value}:{item.element_id}:{item.message}" for item in rejecting)


def _diagnostics(
    scenarios: tuple[Scenario, ...],
    records: tuple[TruthRecord, ...],
    failures: tuple[GenerationFailure, ...],
) -> TruthDiagnostics:
    pressures = [
        record.pressure_m
        for record in records
        if record.element_type == ElementType.JUNCTION.value and record.pressure_m is not None
    ]
    velocities = [
        record.velocity_m_s
        for record in records
        if record.element_type == ElementType.PIPE.value and record.velocity_m_s is not None
    ]
    pump_rows = [record for record in records if record.element_type == ElementType.PUMP.value]
    pump_flows = [abs(row.flow_m3_s) for row in pump_rows if row.flow_m3_s is not None]
    head_gains = [row.head_gain_m for row in pump_rows if row.head_gain_m is not None]
    electrical = [row.electrical_power_w for row in pump_rows if row.electrical_power_w is not None]

    failed_scenarios = {failure.scenario_id for failure in failures}
    accepted_scenarios = {record.scenario_id for record in records}
    complete = sum(
        1
        for scenario in scenarios
        if scenario.scenario_id in accepted_scenarios
        and scenario.scenario_id not in failed_scenarios
    )
    points_attempted = sum(len(scenario.operating_points) for scenario in scenarios)
    points_failed = len({(failure.scenario_id, failure.timestamp) for failure in failures})

    return TruthDiagnostics(
        scenarios_total=len(scenarios),
        scenarios_complete=complete,
        scenarios_with_failures=len(failed_scenarios),
        points_attempted=points_attempted,
        points_accepted=points_attempted - points_failed,
        points_failed=points_failed,
        min_pressure_m=min(pressures) if pressures else None,
        max_pressure_m=max(pressures) if pressures else None,
        max_velocity_m_s=max(velocities) if velocities else None,
        max_abs_pump_flow_m3_s=max(pump_flows) if pump_flows else None,
        max_pump_head_gain_m=max(head_gains) if head_gains else None,
        max_electrical_power_w=max(electrical) if electrical else None,
    )


def generate_truth(
    scenarios: tuple[Scenario, ...],
    *,
    adapter: EpanetAdapter | None = None,
) -> TruthGenerationResult:
    """Simulate every operating point and collect solver-derived truth.

    Simulation errors, invalid networks and operating-limit rejections are
    recorded as :class:`GenerationFailure` entries; they are never emitted as
    successful truth rows.
    """

    hydraulic_adapter = adapter or EpanetAdapter()
    records: list[TruthRecord] = []
    failures: list[GenerationFailure] = []
    solver: SolverInfo | None = None

    for scenario in scenarios:
        for point in scenario.operating_points:
            try:
                network = build_network_for_point(scenario, point)
                result = hydraulic_adapter.simulate(network)
            except ValidationError as exc:
                failures.append(
                    GenerationFailure(
                        scenario_id=scenario.scenario_id,
                        configuration_id=scenario.configuration_id,
                        timestamp=point.timestamp,
                        reason="domain_validation_error",
                        code=exc.code,
                        message=str(exc),
                    )
                )
                continue
            except SimulationError as exc:
                failures.append(
                    GenerationFailure(
                        scenario_id=scenario.scenario_id,
                        configuration_id=scenario.configuration_id,
                        timestamp=point.timestamp,
                        reason="simulation_error",
                        code=exc.code,
                        message=str(exc),
                        warnings=exc.warnings,
                    )
                )
                continue

            if solver is None:
                solver = result.solver
            rejection = _rejection(result)
            if rejection is not None:
                failures.append(
                    GenerationFailure(
                        scenario_id=scenario.scenario_id,
                        configuration_id=scenario.configuration_id,
                        timestamp=point.timestamp,
                        reason="operating_limit_violation",
                        code="operating_limit_violation",
                        message=rejection,
                        warnings=result.warnings,
                    )
                )
                continue
            records.extend(_records_for_point(scenario, point, result))

    record_tuple = tuple(records)
    failure_tuple = tuple(failures)
    return TruthGenerationResult(
        records=record_tuple,
        failures=failure_tuple,
        diagnostics=_diagnostics(scenarios, record_tuple, failure_tuple),
        solver=solver,
        scenarios=scenarios,
    )


def build_network_for_point(scenario: Scenario, point: OperatingPoint) -> Network:
    """Build one validated network from a scenario and operating point."""

    return build_network(
        scenario.parameters,
        demand_m3_s=point.demand_m3_s,
        source_head_m=point.source_head_m,
        speed=point.speed,
        state_a=point.state_a,
        state_b=point.state_b or PumpState.RUNNING,
        variable_speed=scenario.trajectory_kind is TrajectoryKind.SPEED_CHANGE,
    )
