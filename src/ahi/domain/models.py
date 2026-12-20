"""Typed, solver-independent hydraulic network domain models.

All lengths are metres, flows m^3/s, heads metres, pressures pascals, and
efficiency fractions.  WNTR and EPANET objects are intentionally absent.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import TypeAlias

from ahi.domain.types import (
    DriveType,
    EfficiencyCurve,
    NodeKind,
    PumpControlMode,
    PumpCurve,
    PumpEnvelope,
    PumpState,
)
from ahi.errors import ValidationError

_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,31}$")


def _validate_id(value: str, name: str) -> str:
    if not isinstance(value, str) or not _ID_PATTERN.fullmatch(value):
        raise ValidationError(
            f"{name} must be 1-31 characters of letters, digits, '_', '.', ':' or '-'; "
            f"received {value!r}",
            code="invalid_id",
        )
    return value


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


@dataclass(frozen=True, slots=True)
class Junction:
    """A demand or flow-boundary node with a fixed elevation."""

    id: str
    elevation_m: float
    demand_m3_s: float = 0.0
    required_pressure_m: float | None = None

    def __post_init__(self) -> None:
        _validate_id(self.id, "Junction id")
        _require_finite(self.elevation_m, "elevation_m")
        _require_non_negative(self.demand_m3_s, "demand_m3_s")
        if self.required_pressure_m is not None:
            _require_non_negative(self.required_pressure_m, "required_pressure_m")

    @property
    def kind(self) -> NodeKind:
        """Node kind discriminator."""

        return NodeKind.JUNCTION


@dataclass(frozen=True, slots=True)
class Reservoir:
    """A fixed total hydraulic-head boundary.

    ``head_m`` is total head, not pressure.  Use
    :func:`ahi.engineering.units.pressure_to_head_m` plus elevation to derive a
    total head from a pressure boundary.
    """

    id: str
    head_m: float

    def __post_init__(self) -> None:
        _validate_id(self.id, "Reservoir id")
        _require_finite(self.head_m, "head_m")

    @property
    def kind(self) -> NodeKind:
        """Node kind discriminator."""

        return NodeKind.RESERVOIR


NetworkNode: TypeAlias = Junction | Reservoir


@dataclass(frozen=True, slots=True)
class Pipe:
    """A circular pipe with Darcy-Weisbach absolute roughness in metres."""

    id: str
    start_node_id: str
    end_node_id: str
    length_m: float
    diameter_m: float
    roughness_m: float
    minor_loss_coefficient: float = 0.0

    def __post_init__(self) -> None:
        _validate_id(self.id, "Pipe id")
        _validate_id(self.start_node_id, "Pipe start_node_id")
        _validate_id(self.end_node_id, "Pipe end_node_id")
        if self.start_node_id == self.end_node_id:
            raise ValidationError(f"Pipe {self.id!r} cannot connect a node to itself")
        _require_positive(self.length_m, "length_m")
        _require_positive(self.diameter_m, "diameter_m")
        _require_positive(self.roughness_m, "roughness_m")
        _require_non_negative(self.minor_loss_coefficient, "minor_loss_coefficient")


@dataclass(frozen=True, slots=True)
class Pump:
    """A head-curve pump with explicit state, speed and efficiency boundaries.

    ``suction_node_id`` and ``discharge_node_id`` are the pump connection
    points.  Pumps may share those nodes with other pumps to form a parallel
    station.  A pump head-flow curve never supplies electrical efficiency.

    ``drive_type`` selects direct-motor or VFD operation.  VFD operation
    requires both ``motor_efficiency`` and ``drive_efficiency``; direct-motor
    operation has no separate drive and therefore rejects a drive efficiency.
    """

    id: str
    suction_node_id: str
    discharge_node_id: str
    curve: PumpCurve
    efficiency_curve: EfficiencyCurve | None = None
    control_mode: PumpControlMode = PumpControlMode.FIXED_SPEED
    speed: float = 1.0
    min_speed: float = 1.0
    max_speed: float = 1.0
    state: PumpState = PumpState.RUNNING
    envelope: PumpEnvelope | None = None
    motor_efficiency: float | None = None
    drive_efficiency: float | None = None
    drive_type: DriveType = DriveType.DIRECT_MOTOR

    def __post_init__(self) -> None:
        _validate_id(self.id, "Pump id")
        _validate_id(self.suction_node_id, "Pump suction_node_id")
        _validate_id(self.discharge_node_id, "Pump discharge_node_id")
        if self.suction_node_id == self.discharge_node_id:
            raise ValidationError(f"Pump {self.id!r} cannot connect a node to itself")

        _require_positive(self.speed, "speed")
        _require_positive(self.min_speed, "min_speed")
        _require_positive(self.max_speed, "max_speed")
        if self.max_speed < self.min_speed:
            raise ValidationError("max_speed must be greater than or equal to min_speed")
        if self.control_mode is PumpControlMode.FIXED_SPEED:
            if not math.isclose(self.speed, 1.0, abs_tol=1e-12):
                raise ValidationError("A fixed-speed pump must have speed = 1.0")
            if not (
                math.isclose(self.min_speed, 1.0, abs_tol=1e-12)
                and math.isclose(self.max_speed, 1.0, abs_tol=1e-12)
            ):
                raise ValidationError("A fixed-speed pump must have min_speed = max_speed = 1.0")
        elif not self.min_speed <= self.speed <= self.max_speed:
            raise ValidationError(
                "Variable-speed pump speed must lie between min_speed and max_speed"
            )

        if self.motor_efficiency is not None:
            _require_efficiency(self.motor_efficiency, "motor_efficiency")
        if self.drive_efficiency is not None:
            _require_efficiency(self.drive_efficiency, "drive_efficiency")

        if self.drive_type is DriveType.VFD:
            if self.motor_efficiency is None:
                raise ValidationError(
                    f"Pump {self.id!r} is configured for VFD operation and requires an "
                    "explicit motor_efficiency boundary; no motor efficiency is inferred."
                )
            if self.drive_efficiency is None:
                raise ValidationError(
                    f"Pump {self.id!r} is configured for VFD operation and requires an "
                    "explicit drive_efficiency boundary; no default or 100% drive "
                    "efficiency is assumed."
                )
        elif self.drive_efficiency is not None:
            raise ValidationError(
                f"Pump {self.id!r} supplies drive_efficiency but drive_type is "
                "'direct_motor'. Direct-motor operation has no separate drive; set "
                "drive_type=DriveType.VFD to model a VFD."
            )

        envelope = self.effective_envelope
        if envelope.max_flow_m3_s is None or envelope.min_flow_m3_s >= envelope.max_flow_m3_s:
            raise ValidationError("Pump operating envelope has no positive flow range")

    @property
    def is_running(self) -> bool:
        """Whether the pump is modelled as running in this scenario."""

        return self.state is PumpState.RUNNING

    @property
    def electrical_boundary_available(self) -> bool:
        """Whether explicit efficiency boundaries permit an electrical result."""

        if self.motor_efficiency is None:
            return False
        return self.drive_type is not DriveType.VFD or self.drive_efficiency is not None

    @property
    def effective_envelope(self) -> PumpEnvelope:
        """Return the envelope with missing bounds resolved from the pump curve."""

        envelope = self.envelope or PumpEnvelope()
        max_flow = (
            self.curve.max_flow_m3_s if envelope.max_flow_m3_s is None else envelope.max_flow_m3_s
        )
        max_head = self.curve.shutoff_head_m if envelope.max_head_m is None else envelope.max_head_m
        if max_flow > self.curve.max_flow_m3_s + 1e-12:
            raise ValidationError(
                f"Pump {self.id!r} envelope max flow exceeds the supplied pump curve"
            )
        if max_head > self.curve.shutoff_head_m + 1e-9:
            raise ValidationError(
                f"Pump {self.id!r} envelope max head exceeds the pump shutoff head"
            )
        return PumpEnvelope(
            min_flow_m3_s=envelope.min_flow_m3_s,
            max_flow_m3_s=max_flow,
            min_head_m=envelope.min_head_m,
            max_head_m=max_head,
        )


@dataclass(frozen=True, slots=True)
class PumpStation:
    """A group of pumps sharing suction and discharge header nodes."""

    id: str
    suction_header_id: str
    discharge_header_id: str
    pump_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_id(self.id, "PumpStation id")
        _validate_id(self.suction_header_id, "suction_header_id")
        _validate_id(self.discharge_header_id, "discharge_header_id")
        if self.suction_header_id == self.discharge_header_id:
            raise ValidationError("Pump station suction and discharge headers must differ")
        if not self.pump_ids:
            raise ValidationError("Pump station must contain at least one pump")
        if len(set(self.pump_ids)) != len(self.pump_ids):
            raise ValidationError("Pump station pump_ids must be unique")


@dataclass(frozen=True, slots=True)
class Network:
    """A complete steady-state pressurized water pumping network.

    Construction immediately runs structural and topology validation.  Tanks,
    extended-period controls, multi-station coupling and water quality are
    outside the Stage 2 domain.
    """

    id: str
    nodes: tuple[NetworkNode, ...]
    pipes: tuple[Pipe, ...]
    pumps: tuple[Pump, ...]
    stations: tuple[PumpStation, ...] = ()

    def __post_init__(self) -> None:
        _validate_id(self.id, "Network id")
        from ahi.domain.validation import validate_network

        validate_network(self)

    @property
    def node_by_id(self) -> dict[str, NetworkNode]:
        """Mapping of node IDs to node definitions."""

        return {node.id: node for node in self.nodes}

    @property
    def junction_by_id(self) -> dict[str, Junction]:
        """Mapping of junction IDs to junction definitions."""

        return {node.id: node for node in self.nodes if isinstance(node, Junction)}

    @property
    def reservoir_by_id(self) -> dict[str, Reservoir]:
        """Mapping of reservoir IDs to reservoir definitions."""

        return {node.id: node for node in self.nodes if isinstance(node, Reservoir)}

    @property
    def pipe_by_id(self) -> dict[str, Pipe]:
        """Mapping of pipe IDs to pipe definitions."""

        return {pipe.id: pipe for pipe in self.pipes}

    @property
    def pump_by_id(self) -> dict[str, Pump]:
        """Mapping of pump IDs to pump definitions."""

        return {pump.id: pump for pump in self.pumps}

    @property
    def station_by_id(self) -> dict[str, PumpStation]:
        """Mapping of pump-station IDs to station definitions."""

        return {station.id: station for station in self.stations}

    @property
    def total_demand_m3_s(self) -> float:
        """Sum of fixed junction demands in m^3/s."""

        return sum(node.demand_m3_s for node in self.nodes if isinstance(node, Junction))
