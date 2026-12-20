"""Typed contracts for WP05 sparse-observation reconciliation.

Measured, estimated, unavailable, stale and rejected quantities stay
distinguishable.  Every reconciled value carries its source observation IDs,
method, quality, freshness, applicability and abstention reason.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from ahi.calibration import (
    CalibrationConfig,
    IdentifiabilityDiagnostics,
    OptimizationDiagnostics,
    ParameterEstimate,
    RejectionReason,
    ResidualStatistics,
    SensitivityResult,
)
from ahi.domain import Network
from ahi.errors import ValidationError

SUPPORTED_UNITS: dict[str, frozenset[str]] = {
    "pressure": frozenset({"m"}),
    "head": frozenset({"m"}),
    "flow": frozenset({"m3/s"}),
    "power": frozenset({"W"}),
    "head_loss": frozenset({"m"}),
}


class ReconciliationStatus(StrEnum):
    """Status of the overall result, one observation or one quantity."""

    RECONCILED = "reconciled"
    VALID = "valid"
    MEASURED = "measured"
    ESTIMATED = "estimated"
    STALE = "stale"
    LATE = "late"
    UNAVAILABLE = "unavailable"
    INVALID = "invalid"
    DUPLICATE = "duplicate"
    CONFLICTING = "conflicting"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    NON_IDENTIFIABLE = "non_identifiable"
    PHYSICALLY_INCONSISTENT = "physically_inconsistent"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class FreshnessPolicy:
    """Explicit event-time and arrival-time freshness policy.

    ``as_of`` is the reconciliation decision time.  If omitted, the latest
    observation event time is used.  An observation is usable only when its
    event time is not in the future, its arrival time is not in the future
    (when required), and its age is within ``max_age_s``.
    """

    as_of: datetime | None = None
    max_age_s: float = 3600.0
    require_arrival_before_as_of: bool = True

    def __post_init__(self) -> None:
        if not math.isfinite(self.max_age_s) or self.max_age_s < 0.0:
            raise ValidationError("max_age_s must be finite and non-negative")
        if self.as_of is not None and self.as_of.tzinfo is None:
            raise ValidationError("as_of must be timezone-aware")


@dataclass(frozen=True, slots=True)
class ConflictPolicy:
    """Explicit duplicate and conflict policy.

    The physical identity key is scenario, configuration, event time, element
    type, element id, quantity and unit.  Conflicts are assessed first across
    all sensors that report the same physical identity: values beyond
    ``conflict_tolerance_sigma`` exclude every observation in that group.  Only
    then are repeats from the *same* sensor treated as duplicates, keeping the
    lexicographically first observation ID.  Independent sensors are never
    deduplicated merely because their values agree.
    """

    conflict_tolerance_sigma: float = 3.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.conflict_tolerance_sigma) or self.conflict_tolerance_sigma <= 0.0:
            raise ValidationError("conflict_tolerance_sigma must be finite and positive")


@dataclass(frozen=True, slots=True)
class ReconciliationConfig:
    """Complete WP05 policy and numerical configuration."""

    freshness: FreshnessPolicy = FreshnessPolicy()
    conflicts: ConflictPolicy = ConflictPolicy()
    calibration: CalibrationConfig = field(default_factory=CalibrationConfig)
    max_observation_residual: float = 5.0
    head_tolerance_m: float = 1.0e-6
    flow_tolerance_m3_s: float = 1.0e-6

    def __post_init__(self) -> None:
        for name in (
            "max_observation_residual",
            "head_tolerance_m",
            "flow_tolerance_m3_s",
        ):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0.0:
                raise ValidationError(f"{name} must be finite and positive")


@dataclass(frozen=True, slots=True)
class SparseObservation:
    """One observation with identity, timing, quality and uncertainty preserved."""

    observation_id: str
    sensor_id: str
    scenario_id: str
    configuration_id: str
    quantity: str
    element_type: str
    element_id: str
    value: float | None
    unit: str
    event_timestamp: datetime
    arrival_timestamp: datetime
    quality: str
    source: str
    noise_sigma: float
    bias: float = 0.0
    provenance: str = ""

    def __post_init__(self) -> None:
        if not self.observation_id or not self.sensor_id:
            raise ValidationError("observation_id and sensor_id must not be empty")
        if self.quantity not in SUPPORTED_UNITS:
            raise ValidationError(f"Unsupported quantity {self.quantity!r}")
        if self.event_timestamp.tzinfo is None or self.arrival_timestamp.tzinfo is None:
            raise ValidationError("Observation timestamps must be timezone-aware")
        if self.arrival_timestamp < self.event_timestamp:
            raise ValidationError("arrival_timestamp cannot precede event_timestamp")
        if self.value is not None and not math.isfinite(self.value):
            raise ValidationError("Observation value must be finite when present")
        if not math.isfinite(self.noise_sigma) or self.noise_sigma < 0.0:
            raise ValidationError("noise_sigma must be finite and non-negative")
        if not math.isfinite(self.bias):
            raise ValidationError("bias must be finite")


@dataclass(frozen=True, slots=True)
class ReconciliationWindow:
    """One network operating window with its observations."""

    window_id: str
    network: Network
    observations: tuple[SparseObservation, ...]
    scenario_id: str | None = None
    configuration_id: str | None = None
    timestamp: datetime | None = None
    group_id: str | None = None

    def __post_init__(self) -> None:
        if not self.window_id:
            raise ValidationError("window_id must not be empty")
        ids = [observation.observation_id for observation in self.observations]
        if len(set(ids)) != len(ids):
            raise ValidationError(f"Window {self.window_id!r} has duplicate observation ids")


@dataclass(frozen=True, slots=True)
class ObservationAssessment:
    """Policy outcome for one source observation."""

    observation_id: str
    sensor_id: str
    status: ReconciliationStatus
    usable: bool
    age_s: float | None
    applicable: bool
    reason: str | None = None
    duplicate_of: str | None = None
    conflicting_with: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "observation_id": self.observation_id,
            "sensor_id": self.sensor_id,
            "status": self.status.value,
            "usable": self.usable,
            "age_s": self.age_s,
            "applicable": self.applicable,
            "reason": self.reason,
            "duplicate_of": self.duplicate_of,
            "conflicting_with": list(self.conflicting_with),
        }


@dataclass(frozen=True, slots=True)
class ReconciledQuantity:
    """One reconciled, measured, estimated or unavailable physical quantity."""

    quantity: str
    element_type: str
    element_id: str
    status: ReconciliationStatus
    value: float | None
    unit: str
    window_id: str | None = None
    timestamp: datetime | None = None
    source_observation_ids: tuple[str, ...] = ()
    method: str = ""
    model_value: float | None = None
    residual: float | None = None
    scaled_residual: float | None = None
    quality: str = ""
    freshness: str = ""
    applicable: bool = True
    warnings: tuple[str, ...] = ()
    reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "quantity": self.quantity,
            "element_type": self.element_type,
            "element_id": self.element_id,
            "status": self.status.value,
            "value": self.value,
            "unit": self.unit,
            "window_id": self.window_id,
            "timestamp": None if self.timestamp is None else self.timestamp.isoformat(),
            "source_observation_ids": list(self.source_observation_ids),
            "method": self.method,
            "model_value": self.model_value,
            "residual": self.residual,
            "scaled_residual": self.scaled_residual,
            "quality": self.quality,
            "freshness": self.freshness,
            "applicable": self.applicable,
            "warnings": list(self.warnings),
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class ConsistencyCheck:
    """One independent physical consistency check on the reconciled state."""

    check_id: str
    element_type: str
    element_id: str
    passed: bool
    residual: float | None
    tolerance: float
    unit: str
    message: str = ""

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "check_id": self.check_id,
            "element_type": self.element_type,
            "element_id": self.element_id,
            "passed": self.passed,
            "residual": self.residual,
            "tolerance": self.tolerance,
            "unit": self.unit,
            "message": self.message,
        }


@dataclass(frozen=True, slots=True)
class ValidationSummary:
    """Independent evaluation on withheld observations (never used for fitting).

    ``excluded_count`` records observations removed by the freshness, quality,
    applicability or unit policies before residuals were computed.  A nonzero
    value means the validation result is based on a reduced subset; callers must
    not treat it as full validation coverage.
    """

    count: int
    scaled_rms: float | None
    max_abs: float | None
    per_quantity: tuple[tuple[str, int, float], ...]
    passed: bool
    message: str = ""
    excluded_count: int = 0

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "count": self.count,
            "scaled_rms": self.scaled_rms,
            "max_abs": self.max_abs,
            "per_quantity": [
                {"quantity": quantity, "count": count, "scaled_rms": rms}
                for quantity, count, rms in self.per_quantity
            ],
            "passed": self.passed,
            "message": self.message,
            "excluded_count": self.excluded_count,
        }


@dataclass(frozen=True, slots=True)
class ReconciliationResult:
    """Complete outcome of one WP05 reconciliation attempt."""

    problem_id: str
    status: ReconciliationStatus
    as_of: datetime | None
    network_revisions: tuple[str, ...]
    observations: tuple[ObservationAssessment, ...]
    quantities: tuple[ReconciledQuantity, ...]
    parameter_estimates: tuple[ParameterEstimate, ...] = ()
    sensitivity: SensitivityResult | None = None
    identifiability: IdentifiabilityDiagnostics | None = None
    residual_statistics: ResidualStatistics | None = None
    optimization: OptimizationDiagnostics | None = None
    bound_active: tuple[str, ...] = ()
    consistency: tuple[ConsistencyCheck, ...] = ()
    validation: ValidationSummary | None = None
    warnings: tuple[str, ...] = ()
    abstention_reasons: tuple[RejectionReason, ...] = ()
    solver: str | None = None
    dependency_versions: tuple[tuple[str, str], ...] = ()
    metadata: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    post_fit_sensitivity: SensitivityResult | None = None
    post_fit_identifiability: IdentifiabilityDiagnostics | None = None

    def __post_init__(self) -> None:
        if self.status is not ReconciliationStatus.RECONCILED and not self.abstention_reasons:
            raise ValidationError(
                "A non-reconciled result must carry at least one structured "
                "abstention/rejection reason"
            )
        if self.status is ReconciliationStatus.RECONCILED and (
            self.validation is None or not self.validation.passed or self.validation.count == 0
        ):
            raise ValidationError(
                "A reconciled result requires passing withheld validation with at "
                "least one valid observation"
            )

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation of the full contract."""

        return {
            "problem_id": self.problem_id,
            "status": self.status.value,
            "as_of": None if self.as_of is None else self.as_of.isoformat(),
            "network_revisions": list(self.network_revisions),
            "observations": [item.to_dict() for item in self.observations],
            "quantities": [item.to_dict() for item in self.quantities],
            "parameter_estimates": [item.to_dict() for item in self.parameter_estimates],
            "sensitivity": None if self.sensitivity is None else self.sensitivity.to_dict(),
            "identifiability": (
                None if self.identifiability is None else self.identifiability.to_dict()
            ),
            "post_fit_sensitivity": (
                None if self.post_fit_sensitivity is None else self.post_fit_sensitivity.to_dict()
            ),
            "post_fit_identifiability": (
                None
                if self.post_fit_identifiability is None
                else self.post_fit_identifiability.to_dict()
            ),
            "residual_statistics": (
                None if self.residual_statistics is None else self.residual_statistics.to_dict()
            ),
            "optimization": (None if self.optimization is None else self.optimization.to_dict()),
            "bound_active": list(self.bound_active),
            "consistency": [item.to_dict() for item in self.consistency],
            "validation": None if self.validation is None else self.validation.to_dict(),
            "warnings": list(self.warnings),
            "abstention_reasons": [reason.value for reason in self.abstention_reasons],
            "solver": self.solver,
            "dependency_versions": dict(self.dependency_versions),
            "metadata": dict(self.metadata),
        }
