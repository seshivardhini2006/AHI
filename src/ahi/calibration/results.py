"""Structured result contract for WP04 calibration attempts."""

from __future__ import annotations

from dataclasses import dataclass

from ahi.calibration.identifiability import IdentifiabilityDiagnostics
from ahi.calibration.residuals import ResidualStatistics
from ahi.calibration.sensitivity import SensitivityResult
from ahi.calibration.types import CalibrationStatus, RejectionReason
from ahi.errors import ValidationError


@dataclass(frozen=True, slots=True)
class ParameterEstimate:
    """One parameter's reference and estimated value with its bounds."""

    parameter_id: str
    kind: str
    unit: str
    reference_value: float
    estimated_value: float | None
    lower_bound: float
    upper_bound: float
    at_bound: bool
    normalized_value: float | None

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "parameter_id": self.parameter_id,
            "kind": self.kind,
            "unit": self.unit,
            "reference_value": self.reference_value,
            "estimated_value": self.estimated_value,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "at_bound": self.at_bound,
            "normalized_value": self.normalized_value,
        }


@dataclass(frozen=True, slots=True)
class OptimizationDiagnostics:
    """Termination and boundary diagnostics from the bounded solver."""

    success: bool
    status_code: int | None
    message: str
    nfev: int | None
    cost: float | None
    optimality: float | None
    active_mask: tuple[int, ...]
    converged: bool

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "success": self.success,
            "status_code": self.status_code,
            "message": self.message,
            "nfev": self.nfev,
            "cost": self.cost,
            "optimality": self.optimality,
            "active_mask": list(self.active_mask),
            "converged": self.converged,
        }


@dataclass(frozen=True, slots=True)
class ValidationMetrics:
    """Withheld-window validation and optional parameter recovery."""

    calibration_count: int
    validation_count: int
    calibration_scaled_rms: float | None
    validation_scaled_rms: float | None
    validation_max_abs: float | None
    rms_ratio: float | None
    passed: bool
    parameter_recovery: tuple[tuple[str, float], ...] = ()
    message: str = ""

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "calibration_count": self.calibration_count,
            "validation_count": self.validation_count,
            "calibration_scaled_rms": self.calibration_scaled_rms,
            "validation_scaled_rms": self.validation_scaled_rms,
            "validation_max_abs": self.validation_max_abs,
            "rms_ratio": self.rms_ratio,
            "passed": self.passed,
            "parameter_recovery": dict(self.parameter_recovery),
            "message": self.message,
        }


@dataclass(frozen=True, slots=True)
class CalibrationResult:
    """Complete, auditable outcome of one WP04 calibration attempt.

    No uncertainty interval is reported: WP04 does not implement a justified
    uncertainty estimator.
    """

    problem_id: str
    status: CalibrationStatus
    parameters: tuple[ParameterEstimate, ...]
    sensitivity: SensitivityResult | None
    identifiability: IdentifiabilityDiagnostics | None
    singular_values: tuple[float, ...]
    numerical_rank: int | None
    condition_number: float | None
    residual_statistics: ResidualStatistics | None
    optimization: OptimizationDiagnostics | None
    bound_active: tuple[str, ...]
    validation: ValidationMetrics | None
    observation_ids: tuple[str, ...]
    network_revisions: tuple[str, ...]
    solver: str | None
    dependency_versions: tuple[tuple[str, str], ...]
    warnings: tuple[str, ...] = ()
    rejection_reasons: tuple[RejectionReason, ...] = ()
    message: str = ""
    post_fit_sensitivity: SensitivityResult | None = None
    post_fit_identifiability: IdentifiabilityDiagnostics | None = None

    def __post_init__(self) -> None:
        if self.status is CalibrationStatus.ACCEPTED:
            if self.rejection_reasons:
                raise ValidationError(
                    "An accepted calibration result cannot carry rejection reasons"
                )
            if self.optimization is None or not self.optimization.success:
                raise ValidationError(
                    "An accepted calibration result requires a successful optimization"
                )
            if (
                self.validation is None
                or not self.validation.passed
                or self.validation.validation_count == 0
            ):
                raise ValidationError(
                    "An accepted calibration result requires passing withheld validation"
                )
            if (
                self.post_fit_identifiability is not None
                and not self.post_fit_identifiability.is_identifiable
            ):
                raise ValidationError(
                    "An accepted calibration result requires post-fit identifiability"
                )
            if not any(parameter.estimated_value is not None for parameter in self.parameters):
                raise ValidationError(
                    "An accepted calibration result must estimate at least one parameter"
                )
        elif not self.rejection_reasons:
            raise ValidationError(
                "A non-accepted calibration result must state an explicit rejection reason"
            )

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation of the full contract."""

        return {
            "problem_id": self.problem_id,
            "status": self.status.value,
            "parameters": [parameter.to_dict() for parameter in self.parameters],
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
            "singular_values": list(self.singular_values),
            "numerical_rank": self.numerical_rank,
            "condition_number": self.condition_number,
            "residual_statistics": (
                None if self.residual_statistics is None else self.residual_statistics.to_dict()
            ),
            "optimization": (None if self.optimization is None else self.optimization.to_dict()),
            "bound_active": list(self.bound_active),
            "validation": None if self.validation is None else self.validation.to_dict(),
            "observation_ids": list(self.observation_ids),
            "network_revisions": list(self.network_revisions),
            "solver": self.solver,
            "dependency_versions": dict(self.dependency_versions),
            "warnings": list(self.warnings),
            "rejection_reasons": [reason.value for reason in self.rejection_reasons],
            "message": self.message,
            "uncertainty_interval": None,
        }
