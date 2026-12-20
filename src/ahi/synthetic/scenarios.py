"""Deterministic scenario and operating-trajectory definitions.

A scenario is one causal trajectory over one sampled physical configuration.
Every operating point is a complete steady-state condition that the Stage 2
solver can evaluate independently; the factory never invents solvable-looking
hydraulic numbers.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from ahi.domain import PumpState
from ahi.errors import ValidationError
from ahi.synthetic.config import GENERATOR_VERSION, ScenarioConfig, derive_seed
from ahi.synthetic.networks import NetworkParameters, sample_configuration
from ahi.synthetic.types import NetworkFamily, TrajectoryKind

_TRAJECTORIES: dict[NetworkFamily, tuple[TrajectoryKind, ...]] = {
    NetworkFamily.SINGLE_PUMP: (
        TrajectoryKind.CONSTANT,
        TrajectoryKind.RAMP,
        TrajectoryKind.STEP,
        TrajectoryKind.MULTI_STEP,
        TrajectoryKind.SOURCE_CHANGE,
        TrajectoryKind.SPEED_CHANGE,
    ),
    NetworkFamily.PARALLEL_IDENTICAL: (
        TrajectoryKind.CONSTANT,
        TrajectoryKind.STEP,
        TrajectoryKind.RAMP,
        TrajectoryKind.MULTI_STEP,
        TrajectoryKind.SOURCE_CHANGE,
        TrajectoryKind.STATUS_CHANGE,
        TrajectoryKind.SPEED_CHANGE,
    ),
    NetworkFamily.PARALLEL_DISSIMILAR: (
        TrajectoryKind.CONSTANT,
        TrajectoryKind.STEP,
        TrajectoryKind.RAMP,
        TrajectoryKind.MULTI_STEP,
        TrajectoryKind.SOURCE_CHANGE,
        TrajectoryKind.STATUS_CHANGE,
        TrajectoryKind.SPEED_CHANGE,
    ),
}


@dataclass(frozen=True, slots=True)
class OperatingPoint:
    """One steady-state operating condition inside a trajectory."""

    timestamp: datetime
    time_s: float
    demand_m3_s: float
    source_head_m: float
    speed: float
    state_a: PumpState
    state_b: PumpState | None

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "timestamp": self.timestamp.isoformat(),
            "time_s": self.time_s,
            "demand_m3_s": self.demand_m3_s,
            "source_head_m": self.source_head_m,
            "speed": self.speed,
            "state_a": self.state_a.value,
            "state_b": None if self.state_b is None else self.state_b.value,
        }


@dataclass(frozen=True, slots=True)
class Scenario:
    """A reproducible causal trajectory on one physical configuration."""

    scenario_id: str
    configuration_id: str
    parent_trajectory_id: str
    family: NetworkFamily
    generator_version: str
    seed: int
    trajectory_kind: TrajectoryKind
    demand_scale: float
    parameters: NetworkParameters
    operating_points: tuple[OperatingPoint, ...]
    unit_system: str = "SI"
    provenance: str = "synthetic_scenario_definition"

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation used for reproducibility checks."""

        return {
            "scenario_id": self.scenario_id,
            "configuration_id": self.configuration_id,
            "parent_trajectory_id": self.parent_trajectory_id,
            "family": self.family.value,
            "generator_version": self.generator_version,
            "seed": self.seed,
            "trajectory_kind": self.trajectory_kind.value,
            "demand_scale": self.demand_scale,
            "operating_points": [point.to_dict() for point in self.operating_points],
            "unit_system": self.unit_system,
            "provenance": self.provenance,
        }


def build_configurations(config: ScenarioConfig) -> tuple[NetworkParameters, ...]:
    """Sample all physical configurations for a scenario configuration."""

    configurations: list[NetworkParameters] = []
    for family in config.families:
        for index in range(config.configurations_per_family):
            seed = derive_seed(config.seed, family.value, f"configuration-{index}")
            configurations.append(
                sample_configuration(family, index=index, seed=seed, ranges=config.ranges)
            )
    return tuple(configurations)


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    return min(max(value, bounds[0]), bounds[1])


def _factors(kind: TrajectoryKind, count: int) -> list[float]:
    if kind is TrajectoryKind.CONSTANT or kind is TrajectoryKind.SOURCE_CHANGE:
        return [1.0] * count
    if kind is TrajectoryKind.STEP:
        half = max(1, count // 2)
        return [1.0] * half + [1.2] * (count - half)
    if kind is TrajectoryKind.RAMP:
        if count == 1:
            return [1.0]
        return [0.8 + 0.5 * index / (count - 1) for index in range(count)]
    if kind is TrajectoryKind.MULTI_STEP:
        pattern = (1.0, 1.2, 0.9, 1.1)
        return [pattern[index % len(pattern)] for index in range(count)]
    if kind is TrajectoryKind.SPEED_CHANGE:
        if count == 1:
            return [1.0]
        return [1.0 - 0.2 * index / (count - 1) for index in range(count)]
    if kind is TrajectoryKind.STATUS_CHANGE:
        pattern = (1.0, 0.6, 0.6, 1.0)
        return [pattern[index % len(pattern)] for index in range(count)]
    raise AssertionError(f"Unhandled trajectory kind {kind!r}")


def _speeds(kind: TrajectoryKind, count: int, bounds: tuple[float, float]) -> list[float]:
    if kind is not TrajectoryKind.SPEED_CHANGE:
        return [1.0] * count
    if count == 1:
        return [1.0]
    return [_clamp(1.0 - 0.25 * index / (count - 1), bounds) for index in range(count)]


def _states(kind: TrajectoryKind, count: int, family: NetworkFamily) -> list[PumpState | None]:
    if family is NetworkFamily.SINGLE_PUMP:
        return [None] * count
    if kind is not TrajectoryKind.STATUS_CHANGE:
        return [PumpState.RUNNING] * count
    pattern = (PumpState.RUNNING, PumpState.STANDBY, PumpState.STANDBY, PumpState.RUNNING)
    return [pattern[index % len(pattern)] for index in range(count)]


def _operating_points(
    kind: TrajectoryKind,
    *,
    count: int,
    config: ScenarioConfig,
    parameters: NetworkParameters,
    demand_scale: float,
) -> tuple[OperatingPoint, ...]:
    ranges = config.ranges
    factors = _factors(kind, count)
    speeds = _speeds(kind, count, ranges.speed_ratio)
    states = _states(kind, count, parameters.family)
    demand_bounds = (
        parameters.nominal_demand_m3_s * ranges.demand_scale[0],
        parameters.nominal_demand_m3_s * ranges.demand_scale[1],
    )
    points: list[OperatingPoint] = []
    for index in range(count):
        time_s = index * config.interval_s
        timestamp = config.start_time + timedelta(seconds=time_s)
        if kind is TrajectoryKind.SOURCE_CHANGE and count > 1:
            source_offset = -4.0 + 8.0 * index / (count - 1)
        else:
            source_offset = 0.0
        demand = _clamp(
            parameters.nominal_demand_m3_s * demand_scale * factors[index],
            demand_bounds,
        )
        source = _clamp(parameters.source_head_m + source_offset, ranges.source_head_m)
        point = OperatingPoint(
            timestamp=timestamp,
            time_s=time_s,
            demand_m3_s=demand,
            source_head_m=source,
            speed=speeds[index],
            state_a=PumpState.RUNNING,
            state_b=states[index],
        )
        if point.demand_m3_s <= 0.0:
            raise ValidationError("Generated demand must be positive")
        if not ranges.speed_ratio[0] <= point.speed <= ranges.speed_ratio[1]:
            raise ValidationError("Generated speed is outside the configured range")
        if not ranges.source_head_m[0] <= point.source_head_m <= ranges.source_head_m[1]:
            raise ValidationError("Generated source head is outside the configured range")
        points.append(point)
    return tuple(points)


def build_scenarios(
    config: ScenarioConfig,
    configurations: tuple[NetworkParameters, ...],
) -> tuple[Scenario, ...]:
    """Build all trajectories for the supplied configurations."""

    scenarios: list[Scenario] = []
    family_positions: dict[NetworkFamily, int] = {}
    for parameters in configurations:
        position = family_positions.get(parameters.family, 0)
        family_positions[parameters.family] = position + 1
        kinds = _TRAJECTORIES[parameters.family]
        for index in range(config.trajectories_per_configuration):
            seed = derive_seed(
                config.seed,
                parameters.configuration_id,
                f"trajectory-{index}",
            )
            rng = random.Random(seed)
            kind = kinds[(position * config.trajectories_per_configuration + index) % len(kinds)]
            demand_scale = rng.uniform(*config.ranges.demand_scale)
            scenario_id = f"{parameters.configuration_id}-T{index:02d}-{kind.value}"
            scenarios.append(
                Scenario(
                    scenario_id=scenario_id,
                    configuration_id=parameters.configuration_id,
                    parent_trajectory_id=scenario_id,
                    family=parameters.family,
                    generator_version=GENERATOR_VERSION,
                    seed=seed,
                    trajectory_kind=kind,
                    demand_scale=demand_scale,
                    parameters=parameters,
                    operating_points=_operating_points(
                        kind,
                        count=config.timestamps_per_trajectory,
                        config=config,
                        parameters=parameters,
                        demand_scale=demand_scale,
                    ),
                )
            )
    return tuple(scenarios)
