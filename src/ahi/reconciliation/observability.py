"""Observability and confounding assessment for WP05.

This reuses the accepted WP04 sensitivity and identifiability machinery.  No
second hydraulic solver and no separate sensitivity implementation is created.
Missing-observation percentage is never used as an observability metric.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ahi.calibration import (
    CalibrationConfig,
    IdentifiabilityDiagnostics,
    RejectionReason,
    SensitivityResult,
    assess_identifiability,
    compute_sensitivity,
)
from ahi.calibration.forward import ForwardModel, HydraulicAdapter
from ahi.calibration.types import CalibrationProblem
from ahi.reconciliation.types import ReconciliationStatus

_INSUFFICIENT_REASONS = frozenset(
    {
        RejectionReason.NO_ELIGIBLE_PARAMETERS,
        RejectionReason.PARAMETER_INELIGIBLE,
        RejectionReason.INSUFFICIENT_OBSERVATIONS,
        RejectionReason.FAILED_PERTURBATION,
    }
)
_FAILED_REASONS = frozenset({RejectionReason.SOLVER_FAILED})


@dataclass(frozen=True, slots=True)
class ObservabilityAssessment:
    """Whether available sensors and sensitivities support reconciliation."""

    status: ReconciliationStatus
    sensitivity: SensitivityResult | None
    identifiability: IdentifiabilityDiagnostics | None
    reasons: tuple[RejectionReason, ...]
    message: str

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "status": self.status.value,
            "sensitivity": None if self.sensitivity is None else self.sensitivity.to_dict(),
            "identifiability": (
                None if self.identifiability is None else self.identifiability.to_dict()
            ),
            "reasons": [reason.value for reason in self.reasons],
            "message": self.message,
        }


def _assessment(
    problem: CalibrationProblem,
    sensitivity: SensitivityResult,
    config: CalibrationConfig,
    *,
    stage: str,
) -> ObservabilityAssessment:
    identifiability = assess_identifiability(problem, sensitivity, config)
    if identifiability.is_identifiable:
        return ObservabilityAssessment(
            status=ReconciliationStatus.VALID,
            sensitivity=sensitivity,
            identifiability=identifiability,
            reasons=(),
            message=f"Parameters are observable at the {stage} point",
        )

    reasons = identifiability.reasons
    if any(reason in _FAILED_REASONS for reason in reasons):
        status = ReconciliationStatus.FAILED
    elif any(reason in _INSUFFICIENT_REASONS for reason in reasons):
        status = ReconciliationStatus.INSUFFICIENT_EVIDENCE
    else:
        status = ReconciliationStatus.NON_IDENTIFIABLE
    return ObservabilityAssessment(
        status=status,
        sensitivity=sensitivity,
        identifiability=identifiability,
        reasons=reasons,
        message=(
            f"Parameters cannot be separated at the {stage} point: "
            + ", ".join(reason.value for reason in reasons)
        ),
    )


def assess_observability(
    problem: CalibrationProblem,
    config: CalibrationConfig,
    *,
    adapter: HydraulicAdapter | None = None,
    forward: ForwardModel | None = None,
) -> ObservabilityAssessment:
    """Evaluate rank, conditioning, sensitivity and confounding at reference values."""

    if not problem.eligible_parameters:
        return ObservabilityAssessment(
            status=ReconciliationStatus.INSUFFICIENT_EVIDENCE,
            sensitivity=None,
            identifiability=None,
            reasons=(RejectionReason.NO_ELIGIBLE_PARAMETERS,),
            message="No eligible uncertainty parameters with supporting observations",
        )
    sensitivity = compute_sensitivity(problem, config, adapter=adapter, forward=forward)
    return _assessment(problem, sensitivity, config, stage="reference")


def assess_post_fit_identifiability(
    problem: CalibrationProblem,
    values: Mapping[str, float],
    config: CalibrationConfig,
    *,
    adapter: HydraulicAdapter | None = None,
    forward: ForwardModel | None = None,
) -> ObservabilityAssessment:
    """Re-evaluate the Jacobian and identifiability criteria at fitted values."""

    sensitivity = compute_sensitivity(
        problem,
        config,
        adapter=adapter,
        forward=forward,
        center_values=values,
    )
    return _assessment(problem, sensitivity, config, stage="fitted estimate")
