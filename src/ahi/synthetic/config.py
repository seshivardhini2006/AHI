"""Configuration, deterministic seeding and canonical hashing for WP03.

The synthetic data factory is deterministic: every random draw comes from a
:class:`random.Random` instance seeded from an explicit base seed and a stable
string key.  The same configuration therefore reproduces the same scenarios and
observations.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, fields, is_dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from ahi.errors import ValidationError
from ahi.synthetic.types import NetworkFamily

GENERATOR_NAME = "ahi-synthetic-data-factory"
GENERATOR_VERSION = "0.3.0"

DEFAULT_START_TIME = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)


def _require_range(value: tuple[float, float], name: str, *, positive: bool = True) -> None:
    low, high = value
    for bound in (low, high):
        if not math.isfinite(bound):
            raise ValidationError(f"{name} bounds must be finite; received {value!r}")
        if positive and bound <= 0.0:
            raise ValidationError(f"{name} bounds must be positive; received {value!r}")
    if low > high:
        raise ValidationError(f"{name} minimum must not exceed maximum; received {value!r}")


@dataclass(frozen=True, slots=True)
class ParameterRanges:
    """Bounded experimental parameter ranges.

    These are configurable sampling proposals for synthetic experiments.  They
    are not customer, OEM or field-verified operating limits.
    """

    head_scale: tuple[float, float] = (0.7, 1.3)
    flow_scale: tuple[float, float] = (0.7, 1.3)
    speed_ratio: tuple[float, float] = (0.75, 1.0)
    pipe_length_m: tuple[float, float] = (100.0, 500.0)
    pipe_diameter_m: tuple[float, float] = (0.2, 0.3)
    roughness_mm: tuple[float, float] = (0.01, 0.3)
    resistance_scale: tuple[float, float] = (0.7, 1.3)
    demand_scale: tuple[float, float] = (0.6, 1.4)
    source_head_m: tuple[float, float] = (15.0, 25.0)
    efficiency_min: tuple[float, float] = (0.65, 0.75)
    efficiency_max: tuple[float, float] = (0.72, 0.85)
    motor_efficiency: tuple[float, float] = (0.90, 0.96)
    drive_efficiency: tuple[float, float] = (0.94, 0.98)
    required_pressure_m: tuple[float, float] = (8.0, 20.0)

    def __post_init__(self) -> None:
        for item in fields(self):
            _require_range(getattr(self, item.name), item.name)
        for name in ("efficiency_min", "efficiency_max", "motor_efficiency", "drive_efficiency"):
            high = getattr(self, name)[1]
            if high > 1.0:
                raise ValidationError(f"{name} bounds must not exceed 1.0; received {high!r}")


@dataclass(frozen=True, slots=True)
class ScenarioConfig:
    """Controls deterministic scenario and trajectory generation."""

    seed: int = 20260101
    families: tuple[NetworkFamily, ...] = (
        NetworkFamily.SINGLE_PUMP,
        NetworkFamily.PARALLEL_IDENTICAL,
        NetworkFamily.PARALLEL_DISSIMILAR,
    )
    configurations_per_family: int = 2
    trajectories_per_configuration: int = 2
    timestamps_per_trajectory: int = 4
    start_time: datetime = DEFAULT_START_TIME
    interval_s: float = 300.0
    ranges: ParameterRanges = ParameterRanges()

    def __post_init__(self) -> None:
        if self.seed < 0:
            raise ValidationError("seed must be non-negative")
        if not self.families:
            raise ValidationError("At least one network family is required")
        if self.configurations_per_family <= 0:
            raise ValidationError("configurations_per_family must be positive")
        if self.trajectories_per_configuration <= 0:
            raise ValidationError("trajectories_per_configuration must be positive")
        if self.timestamps_per_trajectory < 2:
            raise ValidationError("timestamps_per_trajectory must be at least 2")
        if not math.isfinite(self.interval_s) or self.interval_s <= 0.0:
            raise ValidationError("interval_s must be finite and positive")
        if self.start_time.tzinfo is None:
            raise ValidationError("start_time must be timezone-aware")


@dataclass(frozen=True, slots=True)
class ObservationConfig:
    """Controls synthetic sensor imperfections.

    Imperfections are applied only to observations, never to simulated truth.
    """

    seed: int = 20260102
    noise_enabled: bool = True
    bias_scale: float = 0.5
    dropout_probability: float = 0.05
    delay_probability: float = 0.2
    max_delay_s: float = 120.0
    outage_probability: float = 0.5
    outage_points: int = 1
    masked_sensor_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.seed < 0:
            raise ValidationError("observation seed must be non-negative")
        if not 0.0 <= self.bias_scale <= 2.0:
            raise ValidationError("bias_scale must lie in [0, 2]")
        for name, value in (
            ("dropout_probability", self.dropout_probability),
            ("delay_probability", self.delay_probability),
            ("outage_probability", self.outage_probability),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValidationError(f"{name} must lie in [0, 1]; received {value!r}")
        if not math.isfinite(self.max_delay_s) or self.max_delay_s < 0.0:
            raise ValidationError("max_delay_s must be finite and non-negative")
        if self.outage_points <= 0:
            raise ValidationError("outage_points must be positive")


@dataclass(frozen=True, slots=True)
class SplitConfig:
    """Group-level dataset split configuration."""

    seed: int = 20260103
    train_fraction: float = 0.6
    validation_fraction: float = 0.2

    def __post_init__(self) -> None:
        if self.seed < 0:
            raise ValidationError("split seed must be non-negative")
        if not 0.0 <= self.train_fraction < 1.0:
            raise ValidationError("train_fraction must lie in [0, 1)")
        if not 0.0 <= self.validation_fraction < 1.0:
            raise ValidationError("validation_fraction must lie in [0, 1)")
        if self.train_fraction + self.validation_fraction >= 1.0:
            raise ValidationError("train_fraction + validation_fraction must be below 1")


@dataclass(frozen=True, slots=True)
class GeneratorConfig:
    """Complete WP03 generator configuration."""

    scenarios: ScenarioConfig = ScenarioConfig()
    observations: ObservationConfig = ObservationConfig()
    splits: SplitConfig = SplitConfig()


def derive_seed(base_seed: int, *parts: str) -> int:
    """Derive a stable 64-bit seed from a base seed and string parts."""

    key = ":".join((str(base_seed), *parts)).encode("utf-8")
    return int.from_bytes(hashlib.sha256(key).digest()[:8], "big")


def _jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {item.name: _jsonable(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValidationError("Cannot serialize a naive datetime")
        return value.astimezone(UTC).isoformat()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def to_jsonable(value: Any) -> Any:
    """Convert dataclasses, enums, datetimes and containers to JSON values."""

    return _jsonable(value)


def canonical_json(value: Any) -> str:
    """Return a deterministic JSON encoding used for hashing and manifests."""

    return json.dumps(to_jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256_text(value: str) -> str:
    """Return the hexadecimal SHA-256 digest of a string."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def content_hash(value: Any) -> str:
    """Return a stable SHA-256 hash of any JSON-able configuration value."""

    return sha256_text(canonical_json(value))


def config_dict(config: GeneratorConfig) -> dict[str, Any]:
    """Return a JSON-able representation of a generator configuration."""

    return {
        "scenarios": to_jsonable(config.scenarios),
        "observations": to_jsonable(config.observations),
        "splits": to_jsonable(config.splits),
    }


def config_hash(config: GeneratorConfig) -> str:
    """Return the canonical configuration hash recorded in the manifest."""

    return content_hash(config)
