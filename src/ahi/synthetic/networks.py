"""Parametric Stage 2 network families used by the synthetic data factory.

Each sampled configuration is a physically valid Stage 2 network: pump curves
keep their strictly decreasing shape, pipe parameters stay positive, and every
constructed :class:`~ahi.domain.models.Network` passes domain validation.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace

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
from ahi.synthetic.config import ParameterRanges, content_hash
from ahi.synthetic.types import NetworkFamily

# Base curves are analytical seed shapes, not OEM performance data.
_BASE_CURVES: dict[NetworkFamily, tuple[tuple[float, float], ...]] = {
    NetworkFamily.SINGLE_PUMP: ((0.0, 45.0), (0.03, 38.25), (0.06, 18.0)),
    NetworkFamily.PARALLEL_IDENTICAL: ((0.0, 45.0), (0.03, 38.25), (0.06, 18.0)),
    NetworkFamily.PARALLEL_DISSIMILAR: ((0.0, 45.0), (0.03, 39.6), (0.06, 23.4)),
}
_DISSIMILAR_PUMP_B = ((0.0, 35.0), (0.03, 31.4), (0.06, 20.6))
_NOMINAL_DEMAND_M3_S = {
    NetworkFamily.SINGLE_PUMP: 0.03,
    NetworkFamily.PARALLEL_IDENTICAL: 0.06,
    NetworkFamily.PARALLEL_DISSIMILAR: 0.06,
}


@dataclass(frozen=True, slots=True)
class NetworkParameters:
    """One sampled physical network configuration."""

    family: NetworkFamily
    configuration_id: str
    seed: int
    source_head_m: float
    nominal_demand_m3_s: float
    pipe_length_m: float
    pipe_diameter_m: float
    pipe_roughness_m: float
    minor_loss_coefficient: float
    pump_a_points: tuple[PumpCurvePoint, ...]
    pump_b_points: tuple[PumpCurvePoint, ...] | None
    efficiency_points: tuple[EfficiencyCurvePoint, ...]
    motor_efficiency: float
    drive_efficiency: float | None
    drive_type: DriveType
    required_pressure_m: float
    envelope_max_flow_a_m3_s: float
    envelope_max_flow_b_m3_s: float | None

    @property
    def pump_a_curve(self) -> PumpCurve:
        """Return pump A's validated head-flow curve."""

        return PumpCurve(self.pump_a_points)

    @property
    def pump_b_curve(self) -> PumpCurve | None:
        """Return pump B's validated head-flow curve, if the family has one."""

        if self.pump_b_points is None:
            return None
        return PumpCurve(self.pump_b_points)

    @property
    def efficiency_curve(self) -> EfficiencyCurve:
        """Return the validated pump efficiency curve."""

        return EfficiencyCurve(self.efficiency_points)

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able description of the configuration."""

        return {
            "configuration_id": self.configuration_id,
            "family": self.family.value,
            "seed": self.seed,
            "source_head_m": self.source_head_m,
            "nominal_demand_m3_s": self.nominal_demand_m3_s,
            "pipe": {
                "length_m": self.pipe_length_m,
                "diameter_m": self.pipe_diameter_m,
                "absolute_roughness_m": self.pipe_roughness_m,
                "minor_loss_coefficient": self.minor_loss_coefficient,
            },
            "pump_a_curve_m3_s_m": [
                [point.flow_m3_s, point.head_m] for point in self.pump_a_points
            ],
            "pump_b_curve_m3_s_m": (
                None
                if self.pump_b_points is None
                else [[point.flow_m3_s, point.head_m] for point in self.pump_b_points]
            ),
            "efficiency_curve_m3_s_fraction": [
                [point.flow_m3_s, point.efficiency] for point in self.efficiency_points
            ],
            "motor_efficiency": self.motor_efficiency,
            "drive_efficiency": self.drive_efficiency,
            "drive_type": self.drive_type.value,
            "required_pressure_m": self.required_pressure_m,
            "envelope_max_flow_a_m3_s": self.envelope_max_flow_a_m3_s,
            "envelope_max_flow_b_m3_s": self.envelope_max_flow_b_m3_s,
            "unit_system": "SI",
            "synthetic": True,
        }

    def topology(self) -> dict[str, object]:
        """Return the physical graph without operating conditions."""

        if self.family is NetworkFamily.SINGLE_PUMP:
            nodes = [
                {"id": "R", "kind": "reservoir", "role": "source"},
                {"id": "D", "kind": "junction", "elevation_m": 0.0},
                {"id": "J", "kind": "junction", "elevation_m": 0.0, "role": "delivery"},
            ]
            pipes = [
                {
                    "id": "P",
                    "start_node_id": "D",
                    "end_node_id": "J",
                    "length_m": self.pipe_length_m,
                    "diameter_m": self.pipe_diameter_m,
                    "absolute_roughness_m": self.pipe_roughness_m,
                    "minor_loss_coefficient": self.minor_loss_coefficient,
                }
            ]
            pumps = [{"id": "PU", "suction_node_id": "R", "discharge_node_id": "D"}]
            stations: list[dict[str, object]] = []
        else:
            nodes = [
                {"id": "R", "kind": "reservoir", "role": "source"},
                {"id": "S", "kind": "junction", "elevation_m": 0.0, "role": "suction_header"},
                {"id": "D", "kind": "junction", "elevation_m": 0.0, "role": "discharge_header"},
                {"id": "J", "kind": "junction", "elevation_m": 0.0, "role": "delivery"},
            ]
            pipes = [
                {
                    "id": "PS",
                    "start_node_id": "R",
                    "end_node_id": "S",
                    "length_m": 10.0,
                    "diameter_m": 0.4,
                    "absolute_roughness_m": 1.0e-4,
                    "minor_loss_coefficient": 0.0,
                },
                {
                    "id": "PD",
                    "start_node_id": "D",
                    "end_node_id": "J",
                    "length_m": self.pipe_length_m,
                    "diameter_m": self.pipe_diameter_m,
                    "absolute_roughness_m": self.pipe_roughness_m,
                    "minor_loss_coefficient": self.minor_loss_coefficient,
                },
            ]
            pumps = [
                {"id": "PA", "suction_node_id": "S", "discharge_node_id": "D"},
                {"id": "PB", "suction_node_id": "S", "discharge_node_id": "D"},
            ]
            stations = [{"id": "ST", "suction_header_id": "S", "discharge_header_id": "D"}]
        return {"nodes": nodes, "pipes": pipes, "pumps": pumps, "stations": stations}


def _scale_curve(
    points: tuple[tuple[float, float], ...],
    *,
    head_scale: float,
    flow_scale: float,
) -> tuple[PumpCurvePoint, ...]:
    return tuple(PumpCurvePoint(flow * flow_scale, head * head_scale) for flow, head in points)


def sample_configuration(
    family: NetworkFamily,
    *,
    index: int,
    seed: int,
    ranges: ParameterRanges,
) -> NetworkParameters:
    """Sample one validated physical configuration deterministically."""

    rng = random.Random(seed)
    head_scale = rng.uniform(*ranges.head_scale)
    flow_scale = rng.uniform(*ranges.flow_scale)
    resistance_scale = rng.uniform(*ranges.resistance_scale)

    pump_a_points = _scale_curve(
        _BASE_CURVES[family],
        head_scale=head_scale,
        flow_scale=flow_scale,
    )
    pump_b_points: tuple[PumpCurvePoint, ...] | None = None
    if family is NetworkFamily.PARALLEL_IDENTICAL:
        pump_b_points = pump_a_points
    elif family is NetworkFamily.PARALLEL_DISSIMILAR:
        pump_b_points = _scale_curve(
            _DISSIMILAR_PUMP_B,
            head_scale=head_scale * rng.uniform(0.85, 1.0),
            flow_scale=flow_scale * rng.uniform(0.9, 1.1),
        )

    efficiency_zero = rng.uniform(*ranges.efficiency_min)
    efficiency_peak = max(rng.uniform(*ranges.efficiency_max), efficiency_zero + 0.01)
    efficiency_max_flow = rng.uniform(0.09, 0.12)
    efficiency_points = (
        EfficiencyCurvePoint(0.0, efficiency_zero),
        EfficiencyCurvePoint(efficiency_max_flow, efficiency_peak),
    )

    drive_type = DriveType.VFD if rng.random() < 0.5 else DriveType.DIRECT_MOTOR
    drive_efficiency = (
        rng.uniform(*ranges.drive_efficiency) if drive_type is DriveType.VFD else None
    )

    pipe_length = rng.uniform(*ranges.pipe_length_m)
    pipe_diameter = rng.uniform(*ranges.pipe_diameter_m)
    pipe_roughness = rng.uniform(*ranges.roughness_mm) * 1.0e-3
    minor_loss = 0.5 * resistance_scale
    motor_efficiency = rng.uniform(*ranges.motor_efficiency)
    required_pressure = rng.uniform(*ranges.required_pressure_m)

    curve_a = PumpCurve(pump_a_points)
    curve_b = PumpCurve(pump_b_points) if pump_b_points is not None else None

    core = {
        "family": family.value,
        "pump_a_curve": [[point.flow_m3_s, point.head_m] for point in pump_a_points],
        "pump_b_curve": (
            None
            if pump_b_points is None
            else [[point.flow_m3_s, point.head_m] for point in pump_b_points]
        ),
        "pipe_length_m": pipe_length,
        "pipe_diameter_m": pipe_diameter,
        "pipe_roughness_m": pipe_roughness,
        "minor_loss_coefficient": minor_loss,
        "efficiency_curve": [[point.flow_m3_s, point.efficiency] for point in efficiency_points],
        "motor_efficiency": motor_efficiency,
        "drive_efficiency": drive_efficiency,
        "drive_type": drive_type.value,
        "required_pressure_m": required_pressure,
    }
    configuration_id = f"{family.value}-C{index:03d}-{content_hash(core)[:10]}"

    return NetworkParameters(
        family=family,
        configuration_id=configuration_id,
        seed=seed,
        source_head_m=rng.uniform(*ranges.source_head_m),
        nominal_demand_m3_s=_NOMINAL_DEMAND_M3_S[family],
        pipe_length_m=pipe_length,
        pipe_diameter_m=pipe_diameter,
        pipe_roughness_m=pipe_roughness,
        minor_loss_coefficient=minor_loss,
        pump_a_points=pump_a_points,
        pump_b_points=pump_b_points,
        efficiency_points=efficiency_points,
        motor_efficiency=motor_efficiency,
        drive_efficiency=drive_efficiency,
        drive_type=drive_type,
        required_pressure_m=required_pressure,
        envelope_max_flow_a_m3_s=curve_a.max_flow_m3_s,
        envelope_max_flow_b_m3_s=curve_b.max_flow_m3_s if curve_b is not None else None,
    )


def _pump(
    pump_id: str,
    suction: str,
    discharge: str,
    curve: PumpCurve,
    parameters: NetworkParameters,
    *,
    speed: float,
    state: PumpState,
    envelope_max_flow_m3_s: float,
    variable_speed: bool,
) -> Pump:
    variable = variable_speed or speed != 1.0
    return Pump(
        pump_id,
        suction,
        discharge,
        curve,
        efficiency_curve=parameters.efficiency_curve,
        control_mode=(PumpControlMode.VARIABLE_SPEED if variable else PumpControlMode.FIXED_SPEED),
        speed=speed,
        min_speed=0.75 if variable else 1.0,
        max_speed=1.0,
        state=state,
        envelope=PumpEnvelope(max_flow_m3_s=envelope_max_flow_m3_s),
        motor_efficiency=parameters.motor_efficiency,
        drive_efficiency=parameters.drive_efficiency,
        drive_type=parameters.drive_type,
    )


def build_network(
    parameters: NetworkParameters,
    *,
    demand_m3_s: float,
    source_head_m: float,
    speed: float = 1.0,
    state_a: PumpState = PumpState.RUNNING,
    state_b: PumpState = PumpState.RUNNING,
    variable_speed: bool = False,
) -> Network:
    """Build and validate a Stage 2 network for one operating point."""

    curve_a = parameters.pump_a_curve
    network_id = f"SYN-{content_hash(parameters.configuration_id)[:12]}"
    if parameters.family is NetworkFamily.SINGLE_PUMP:
        return Network(
            id=network_id,
            nodes=(
                Reservoir("R", source_head_m),
                Junction("D", 0.0, 0.0),
                Junction("J", 0.0, demand_m3_s, parameters.required_pressure_m),
            ),
            pipes=(
                Pipe(
                    "P",
                    "D",
                    "J",
                    parameters.pipe_length_m,
                    parameters.pipe_diameter_m,
                    parameters.pipe_roughness_m,
                    parameters.minor_loss_coefficient,
                ),
            ),
            pumps=(
                _pump(
                    "PU",
                    "R",
                    "D",
                    curve_a,
                    parameters,
                    speed=speed,
                    state=state_a,
                    envelope_max_flow_m3_s=parameters.envelope_max_flow_a_m3_s,
                    variable_speed=variable_speed,
                ),
            ),
        )

    curve_b = parameters.pump_b_curve
    if curve_b is None or parameters.envelope_max_flow_b_m3_s is None:
        raise ValueError("Parallel family requires a second pump curve")
    return Network(
        id=network_id,
        nodes=(
            Reservoir("R", source_head_m),
            Junction("S", 0.0, 0.0),
            Junction("D", 0.0, 0.0),
            Junction("J", 0.0, demand_m3_s, parameters.required_pressure_m),
        ),
        pipes=(
            Pipe("PS", "R", "S", 10.0, 0.4, 1.0e-4),
            Pipe(
                "PD",
                "D",
                "J",
                parameters.pipe_length_m,
                parameters.pipe_diameter_m,
                parameters.pipe_roughness_m,
                parameters.minor_loss_coefficient,
            ),
        ),
        pumps=(
            _pump(
                "PA",
                "S",
                "D",
                curve_a,
                parameters,
                speed=speed,
                state=state_a,
                envelope_max_flow_m3_s=parameters.envelope_max_flow_a_m3_s,
                variable_speed=variable_speed,
            ),
            _pump(
                "PB",
                "S",
                "D",
                curve_b,
                parameters,
                speed=speed,
                state=state_b,
                envelope_max_flow_m3_s=parameters.envelope_max_flow_b_m3_s,
                variable_speed=variable_speed,
            ),
        ),
        stations=(PumpStation("ST", "S", "D", ("PA", "PB")),),
    )


def with_envelope(
    parameters: NetworkParameters,
    *,
    max_flow_a_m3_s: float | None = None,
    max_flow_b_m3_s: float | None = None,
) -> NetworkParameters:
    """Return a copy with tightened pump envelopes (used by validation tests)."""

    return replace(
        parameters,
        envelope_max_flow_a_m3_s=(
            parameters.envelope_max_flow_a_m3_s if max_flow_a_m3_s is None else max_flow_a_m3_s
        ),
        envelope_max_flow_b_m3_s=(
            parameters.envelope_max_flow_b_m3_s if max_flow_b_m3_s is None else max_flow_b_m3_s
        ),
    )
