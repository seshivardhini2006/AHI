"""AHI-owned simulation and assessment result types.

These types are deliberately independent of WNTR/EPANET.  Every result is
labelled ``SIMULATED`` or ``CALCULATED``; no Stage 2 value is a measurement.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from ahi.domain.types import DriveType, PumpState


class Provenance(StrEnum):
    """Origin of a result value."""

    SIMULATED = "simulated"
    CALCULATED = "calculated"
    SIMULATED_WITH_CALCULATED_ENERGY = "simulated_hydraulics_with_calculated_energy"


class ViolationKind(StrEnum):
    """Operating-constraint violation categories."""

    LOW_PRESSURE = "low_pressure"
    HIGH_PRESSURE = "high_pressure"
    HIGH_VELOCITY = "high_velocity"
    PUMP_OUTSIDE_ENVELOPE = "pump_outside_envelope"
    PUMP_NOT_ADDING_HEAD = "pump_not_adding_head"
    NEGATIVE_PUMP_FLOW = "negative_pump_flow"
    PUMP_SPEED_OUT_OF_RANGE = "pump_speed_out_of_range"
    STOPPED_PUMP_FLOW = "stopped_pump_flow"
    DEMAND_NOT_MET = "demand_not_met"
    NEGATIVE_PIPE_HEAD_LOSS = "negative_pipe_head_loss"


@dataclass(frozen=True, slots=True)
class Violation:
    """One constraint violation with an auditable actual value and limit."""

    kind: ViolationKind
    element_id: str
    message: str
    actual: float
    limit: float
    unit: str


@dataclass(frozen=True, slots=True)
class FeasibilityConstraints:
    """Operating constraints evaluated after a hydraulic simulation.

    A junction-specific ``required_pressure_m`` takes precedence when it is
    greater than the global minimum.  Pump envelope checks use each pump's
    resolved :class:`~ahi.domain.types.PumpEnvelope`.
    """

    min_pressure_m: float = 0.0
    max_pressure_m: float | None = None
    max_velocity_m_s: float | None = None
    check_pump_envelope: bool = True
    pressure_tolerance_m: float = 1e-6
    flow_tolerance_m3_s: float = 1e-9


@dataclass(frozen=True, slots=True)
class FeasibilityReport:
    """Result of assessing operating constraints."""

    violations: tuple[Violation, ...] = ()
    notes: tuple[str, ...] = ()

    @property
    def is_feasible(self) -> bool:
        """Whether no constraint violations were found."""

        return not self.violations

    @classmethod
    def empty(cls) -> FeasibilityReport:
        """Return an empty report."""

        return cls()


@dataclass(frozen=True, slots=True)
class SolverInfo:
    """Solver identity, version and relevant input configuration."""

    solver_name: str
    wntr_version: str
    epanet_version: str
    epanet_numeric_version: int
    input_file_version: str
    headloss_model: str
    friction_formula: str
    demand_model: str
    input_flow_units: str
    duration_s: int
    kinematic_viscosity_m2_s: float
    relative_viscosity: float
    density_kg_m3: float
    gravity_m_s2: float
    trials: int
    accuracy: float
    checkfreq: int
    maxcheck: int
    damplimit: float


@dataclass(frozen=True, slots=True)
class JunctionResult:
    """Simulated junction state and pressure assessment."""

    id: str
    elevation_m: float
    head_m: float
    pressure_m: float
    pressure_pa: float
    demand_m3_s: float
    required_pressure_m: float
    pressure_ok: bool


@dataclass(frozen=True, slots=True)
class ReservoirResult:
    """Simulated fixed-head boundary state."""

    id: str
    head_m: float
    net_outflow_m3_s: float


@dataclass(frozen=True, slots=True)
class PipeResult:
    """Simulated pipe state.

    ``head_loss_m`` is signed by flow direction (positive from start to end);
    ``head_loss_magnitude_m`` is always non-negative.  EPANET's reported
    friction factor includes minor losses as an equivalent friction gradient,
    so it is preserved as ``solver_friction_factor`` rather than presented as
    a pure Darcy friction factor.
    """

    id: str
    start_node_id: str
    end_node_id: str
    flow_m3_s: float
    velocity_m_s: float
    head_loss_m: float
    head_loss_magnitude_m: float
    head_loss_gradient: float
    solver_friction_factor: float
    status: str


@dataclass(frozen=True, slots=True)
class PumpResult:
    """Simulated pump state plus explicitly bounded calculated energy values."""

    id: str
    state: PumpState
    flow_m3_s: float
    suction_head_m: float
    discharge_head_m: float
    head_gain_m: float
    speed: float
    solver_status: str
    hydraulic_power_w: float | None
    pump_efficiency: float | None
    shaft_power_w: float | None
    motor_efficiency: float | None
    drive_efficiency: float | None
    drive_type: DriveType
    wire_to_water_efficiency: float | None
    electrical_power_w: float | None
    specific_energy_kwh_per_m3: float | None


@dataclass(frozen=True, slots=True)
class SimulationSummary:
    """Network-level totals derived from one steady-state simulation."""

    total_demand_m3_s: float
    total_pump_flow_m3_s: float
    total_hydraulic_power_w: float | None
    total_shaft_power_w: float | None
    total_electrical_power_w: float | None
    total_specific_energy_kwh_per_m3: float | None


@dataclass(frozen=True, slots=True)
class SimulationResult:
    """Complete AHI-owned result of one steady-state hydraulic simulation."""

    network_id: str
    solver: SolverInfo
    junctions: Mapping[str, JunctionResult]
    reservoirs: Mapping[str, ReservoirResult]
    pipes: Mapping[str, PipeResult]
    pumps: Mapping[str, PumpResult]
    summary: SimulationSummary
    warnings: tuple[str, ...]
    feasibility: FeasibilityReport = field(default_factory=FeasibilityReport.empty)
    assumptions: tuple[str, ...] = ()
    provenance: Provenance = Provenance.SIMULATED_WITH_CALCULATED_ENERGY
