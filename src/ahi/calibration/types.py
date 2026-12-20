"""Typed contracts for WP04 parameter identifiability and robust calibration.

All values are SI unless a field explicitly names a different unit.  A
calibration parameter is never assumed: it carries its physical meaning, unit,
reference value, bounds, scaling, eligibility and evidence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Literal

from ahi.domain import Network
from ahi.errors import ValidationError

SUPPORTED_QUANTITIES: tuple[str, ...] = ("pressure", "head", "flow", "power", "head_loss")


class ParameterKind(StrEnum):
    """Supported grouped calibration parameter families."""

    PIPE_RESISTANCE_MULTIPLIER = "pipe_resistance_multiplier"
    PUMP_EFFICIENCY_MULTIPLIER = "pump_efficiency_multiplier"


class ParameterTransform(StrEnum):
    """Scaling transform used for bounded normalized coordinates."""

    LINEAR = "linear"
    LOG = "log"


class CalibrationStatus(StrEnum):
    """Outcome of one calibration attempt."""

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    FAILED = "failed"


class RejectionReason(StrEnum):
    """Explicit reason why a calibration is not accepted."""

    NO_ELIGIBLE_PARAMETERS = "no_eligible_parameters"
    PARAMETER_INELIGIBLE = "parameter_ineligible"
    INSUFFICIENT_OBSERVATIONS = "insufficient_observations"
    INVALID_OBSERVATION = "invalid_observation"
    INSUFFICIENT_SENSITIVITY = "insufficient_sensitivity"
    RANK_DEFICIENT = "rank_deficient"
    POOR_CONDITIONING = "poor_conditioning"
    CONFOUNDED_PARAMETERS = "confounded_parameters"
    CONFOUNDED_WITH_SENSOR_BIAS = "confounded_with_sensor_bias"
    CONFOUNDED_WITH_DEMAND = "confounded_with_demand"
    FAILED_PERTURBATION = "failed_perturbation"
    SOLVER_FAILED = "solver_failed"
    OPTIMIZER_FAILED = "optimizer_failed"
    RESIDUAL_TOO_LARGE = "residual_too_large"
    BOUND_ACTIVE = "bound_active"
    VALIDATION_FAILED = "validation_failed"
    PARAMETER_NOT_RECOVERED = "parameter_not_recovered"
    NO_VALIDATION_DATA = "no_validation_data"


class CalibrationError(RuntimeError):
    """Raised when a WP04 invariant cannot be satisfied at runtime."""


@dataclass(frozen=True, slots=True)
class ParameterBounds:
    """Inclusive physical bounds for one parameter."""

    lower: float
    upper: float

    def __post_init__(self) -> None:
        for name, value in (("lower", self.lower), ("upper", self.upper)):
            if not math.isfinite(value):
                raise ValidationError(f"Parameter bound {name} must be finite; got {value!r}")
        if self.lower >= self.upper:
            raise ValidationError(
                f"Parameter lower bound must be below upper bound; got [{self.lower}, {self.upper}]"
            )

    def contains(self, value: float) -> bool:
        """Return whether a value lies inside the bounds (inclusive)."""

        return self.lower <= value <= self.upper


@dataclass(frozen=True, slots=True)
class ParameterScale:
    """Scaling transform for normalized calibration coordinates."""

    transform: ParameterTransform = ParameterTransform.LINEAR

    def validate(self, bounds: ParameterBounds) -> None:
        """Validate that the transform is compatible with the bounds."""

        if self.transform is ParameterTransform.LOG and bounds.lower <= 0.0:
            raise ValidationError(
                "Log parameter scaling requires strictly positive bounds; "
                f"got [{bounds.lower}, {bounds.upper}]"
            )


def _transform(value: float, transform: ParameterTransform) -> float:
    return math.log(value) if transform is ParameterTransform.LOG else value


def _inverse(value: float, transform: ParameterTransform) -> float:
    return math.exp(value) if transform is ParameterTransform.LOG else value


def normalize_parameter(
    value: float,
    bounds: ParameterBounds,
    scale: ParameterScale,
) -> float:
    """Map a physical value from ``[lower, upper]`` to normalized ``[-1, 1]``."""

    if not math.isfinite(value):
        raise ValidationError(f"Parameter value must be finite; got {value!r}")
    if not bounds.contains(value):
        raise ValidationError(
            f"Parameter value {value!r} is outside bounds [{bounds.lower}, {bounds.upper}]"
        )
    scale.validate(bounds)
    low = _transform(bounds.lower, scale.transform)
    high = _transform(bounds.upper, scale.transform)
    transformed = _transform(value, scale.transform)
    normalized = (2.0 * transformed - low - high) / (high - low)
    # Bounds map exactly to +/-1 analytically; clamp floating-point overshoot.
    return min(max(normalized, -1.0), 1.0)


def denormalize_parameter(
    normalized: float,
    bounds: ParameterBounds,
    scale: ParameterScale,
) -> float:
    """Map normalized ``u`` back to a physical value, clamped to the bounds."""

    if not math.isfinite(normalized):
        raise ValidationError(f"Normalized parameter must be finite; got {normalized!r}")
    scale.validate(bounds)
    clipped = min(max(normalized, -1.0), 1.0)
    low = _transform(bounds.lower, scale.transform)
    high = _transform(bounds.upper, scale.transform)
    transformed = low + (clipped + 1.0) * 0.5 * (high - low)
    return _inverse(transformed, scale.transform)


@dataclass(frozen=True, slots=True)
class CalibrationParameter:
    """One candidate unknown with explicit physical and numerical metadata."""

    parameter_id: str
    kind: ParameterKind
    physical_meaning: str
    unit: str
    reference_value: float
    bounds: ParameterBounds
    scale: ParameterScale = ParameterScale()
    element_type: str = "pipe"
    element_ids: tuple[str, ...] = ()
    eligible: bool = True
    eligibility_evidence: str = ""

    def __post_init__(self) -> None:
        if not self.parameter_id:
            raise ValidationError("parameter_id must not be empty")
        if not self.physical_meaning:
            raise ValidationError("physical_meaning must not be empty")
        if not self.unit:
            raise ValidationError("unit must not be empty")
        if not math.isfinite(self.reference_value):
            raise ValidationError("reference_value must be finite")
        if not self.bounds.contains(self.reference_value):
            raise ValidationError(
                f"reference_value {self.reference_value} is outside bounds "
                f"[{self.bounds.lower}, {self.bounds.upper}]"
            )
        self.scale.validate(self.bounds)
        if self.element_type not in {"pipe", "pump"}:
            raise ValidationError("element_type must be 'pipe' or 'pump'")
        if not self.element_ids:
            raise ValidationError("At least one target element id is required")
        if len(set(self.element_ids)) != len(self.element_ids):
            raise ValidationError("Target element ids must be unique")

    def normalized(self, value: float) -> float:
        """Normalize a physical value with this parameter's bounds and scale."""

        return normalize_parameter(value, self.bounds, self.scale)

    def physical(self, normalized: float) -> float:
        """Denormalize a value with this parameter's bounds and scale."""

        return denormalize_parameter(normalized, self.bounds, self.scale)


@dataclass(frozen=True, slots=True)
class CalibrationObservation:
    """One measured quantity with explicit unit, scale and provenance."""

    observation_id: str
    window_id: str
    quantity: str
    element_type: str
    element_id: str
    measured_value: float
    unit: str
    scale: float
    scenario_id: str | None = None
    configuration_id: str | None = None
    timestamp: datetime | None = None
    provenance: str = "synthetic_observation"
    operating_demand_m3_s: float | None = None

    def __post_init__(self) -> None:
        if not self.observation_id or not self.window_id:
            raise ValidationError("observation_id and window_id must not be empty")
        if self.quantity not in SUPPORTED_QUANTITIES:
            raise ValidationError(
                f"Unsupported observation quantity {self.quantity!r}; "
                f"expected one of {SUPPORTED_QUANTITIES}"
            )
        if not self.unit:
            raise ValidationError("Observation unit must not be empty")
        if not math.isfinite(self.measured_value):
            raise ValidationError(f"measured_value must be finite; got {self.measured_value!r}")
        if not math.isfinite(self.scale) or self.scale <= 0.0:
            raise ValidationError(f"scale must be finite and positive; got {self.scale!r}")


@dataclass(frozen=True, slots=True)
class CalibrationWindow:
    """A network operating window and its observations."""

    window_id: str
    network: Network
    observations: tuple[CalibrationObservation, ...]
    scenario_id: str | None = None
    configuration_id: str | None = None
    timestamp: datetime | None = None
    group_id: str | None = None

    def __post_init__(self) -> None:
        if not self.window_id:
            raise ValidationError("window_id must not be empty")
        if not self.observations:
            raise ValidationError(f"Window {self.window_id!r} has no observations")
        ids = [observation.observation_id for observation in self.observations]
        if len(set(ids)) != len(ids):
            raise ValidationError(f"Window {self.window_id!r} has duplicate observation ids")
        for observation in self.observations:
            if observation.window_id != self.window_id:
                raise ValidationError(
                    f"Observation {observation.observation_id!r} belongs to "
                    f"{observation.window_id!r}, not {self.window_id!r}"
                )


def _validate_parameter_applicability(
    parameters: tuple[CalibrationParameter, ...],
    calibration_windows: tuple[CalibrationWindow, ...],
    all_windows: tuple[CalibrationWindow, ...],
) -> None:
    """Check targets exist in calibration data and efficiency bounds are valid."""

    calibration_pipes = {pipe.id for window in calibration_windows for pipe in window.network.pipes}
    calibration_pumps = {pump.id for window in calibration_windows for pump in window.network.pumps}
    for parameter in parameters:
        if not parameter.eligible:
            continue
        available = calibration_pipes if parameter.element_type == "pipe" else calibration_pumps
        missing = [
            element_id for element_id in parameter.element_ids if element_id not in available
        ]
        if missing:
            raise ValidationError(
                f"Parameter {parameter.parameter_id!r} targets "
                f"{parameter.element_type} elements {missing} that are absent from "
                "the calibration windows; validation-only targets cannot be fitted"
            )
        if parameter.kind is not ParameterKind.PUMP_EFFICIENCY_MULTIPLIER:
            continue
        pumps = {
            pump.id: pump
            for window in all_windows
            for pump in window.network.pumps
            if pump.id in parameter.element_ids
        }
        for pump_id, pump in sorted(pumps.items()):
            if pump.efficiency_curve is None:
                raise ValidationError(
                    f"Pump {pump_id!r} has no efficiency curve for an efficiency multiplier"
                )
            maximum = max(point.efficiency for point in pump.efficiency_curve.points)
            if maximum * parameter.bounds.upper > 1.0 + 1e-12:
                raise ValidationError(
                    f"Parameter {parameter.parameter_id!r} upper bound "
                    f"{parameter.bounds.upper} would scale pump {pump_id!r} "
                    f"efficiency above 1.0 (curve maximum {maximum})"
                )


@dataclass(frozen=True, slots=True)
class CalibrationProblem:
    """Calibration and withheld-validation windows for one identifiability study."""

    problem_id: str
    parameters: tuple[CalibrationParameter, ...]
    calibration_windows: tuple[CalibrationWindow, ...]
    validation_windows: tuple[CalibrationWindow, ...] = ()
    metadata: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.problem_id:
            raise ValidationError("problem_id must not be empty")
        if not self.calibration_windows:
            raise ValidationError("At least one calibration window is required")
        parameter_ids = [parameter.parameter_id for parameter in self.parameters]
        if len(set(parameter_ids)) != len(parameter_ids):
            raise ValidationError("Parameter ids must be unique")
        window_ids = [window.window_id for window in self.calibration_windows] + [
            window.window_id for window in self.validation_windows
        ]
        if len(set(window_ids)) != len(window_ids):
            raise ValidationError("Window ids must be unique across calibration and validation")
        calibration_obs = {
            observation.observation_id
            for window in self.calibration_windows
            for observation in window.observations
        }
        validation_obs = {
            observation.observation_id
            for window in self.validation_windows
            for observation in window.observations
        }
        overlap = calibration_obs & validation_obs
        if overlap:
            raise ValidationError(
                "Calibration and validation observations must be disjoint; "
                f"overlap: {sorted(overlap)[:5]}"
            )
        _validate_parameter_applicability(
            self.parameters,
            self.calibration_windows,
            self.calibration_windows + self.validation_windows,
        )

    @property
    def eligible_parameters(self) -> tuple[CalibrationParameter, ...]:
        """Parameters whose evidence marks them eligible."""

        return tuple(parameter for parameter in self.parameters if parameter.eligible)

    @property
    def observation_count(self) -> int:
        """Number of calibration observations."""

        return sum(len(window.observations) for window in self.calibration_windows)


@dataclass(frozen=True, slots=True)
class CalibrationConfig:
    """Numerical and diagnostic settings for WP04.

    The singular-value, condition-number and residual thresholds are
    provisional engineering settings, not validated universal limits.
    """

    sensitivity_step: float = 1.0e-3
    min_singular_value: float = 1.0e-3
    max_condition_number: float = 1.0e6
    max_scaled_rms_residual: float = 3.0
    min_observations_per_parameter: int = 2
    min_parameter_sensitivity: float = 1.0e-6
    confounding_cosine_threshold: float = 0.95
    bias_confounding_threshold: float = 0.95
    demand_confounding_threshold: float = 0.95
    loss: Literal["linear", "soft_l1", "huber", "cauchy", "arctan"] = "soft_l1"
    f_scale: float = 1.0
    optimizer_diff_step: float = 1.0e-3
    max_nfev: int = 200
    ftol: float = 1.0e-8
    xtol: float = 1.0e-8
    gtol: float = 1.0e-8
    bound_tolerance: float = 1.0e-6
    validation_rms_ratio: float = 2.0
    validation_ratio_floor: float = 0.0
    parameter_recovery_rtol: float = 0.05

    def __post_init__(self) -> None:
        if not 0.0 < self.sensitivity_step < 0.5:
            raise ValidationError("sensitivity_step must lie in (0, 0.5)")
        for name in (
            "min_singular_value",
            "max_condition_number",
            "max_scaled_rms_residual",
            "min_parameter_sensitivity",
            "f_scale",
            "validation_rms_ratio",
            "parameter_recovery_rtol",
        ):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0.0:
                raise ValidationError(f"{name} must be finite and positive")
        if self.min_observations_per_parameter < 1:
            raise ValidationError("min_observations_per_parameter must be at least 1")
        for name in (
            "confounding_cosine_threshold",
            "bias_confounding_threshold",
            "demand_confounding_threshold",
        ):
            value = getattr(self, name)
            if not 0.0 < value <= 1.0:
                raise ValidationError(f"{name} must lie in (0, 1]")
        if self.loss not in {"linear", "soft_l1", "huber", "cauchy", "arctan"}:
            raise ValidationError(f"Unsupported robust loss {self.loss!r}")
        if not 0.0 < self.optimizer_diff_step < 0.5:
            raise ValidationError("optimizer_diff_step must lie in (0, 0.5)")
        if self.max_nfev < 1:
            raise ValidationError("max_nfev must be positive")
        for name in ("ftol", "xtol", "gtol"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0.0:
                raise ValidationError(f"{name} must be finite and non-negative")
        if self.bound_tolerance < 0.0:
            raise ValidationError("bound_tolerance must be non-negative")
        if not math.isfinite(self.validation_ratio_floor) or self.validation_ratio_floor < 0.0:
            raise ValidationError("validation_ratio_floor must be finite and non-negative")
