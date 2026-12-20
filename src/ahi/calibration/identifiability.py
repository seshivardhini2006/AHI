"""Identifiability and confounding assessment for WP04.

A parameter is never accepted merely because a numerical optimizer returned a
value.  Rank, conditioning, sensitivity, confounding and failed perturbations
are assessed explicitly before fitting.
"""

from __future__ import annotations

from dataclasses import dataclass

from ahi.calibration.sensitivity import (
    ConfoundingPair,
    FailedPerturbation,
    SensitivityResult,
)
from ahi.calibration.types import (
    CalibrationConfig,
    CalibrationProblem,
    RejectionReason,
)


@dataclass(frozen=True, slots=True)
class IdentifiabilityDiagnostics:
    """Structured identifiability evidence for one calibration problem."""

    parameter_count: int
    observation_count: int
    numerical_rank: int
    min_singular_value: float
    condition_number: float
    max_parameter_cosine: float
    parameter_sensitivities: tuple[tuple[str, float | None], ...]
    confounding_pairs: tuple[ConfoundingPair, ...]
    bias_confounded: tuple[tuple[str, float], ...]
    demand_confounded: tuple[tuple[str, float], ...]
    failed_perturbations: tuple[FailedPerturbation, ...]
    reasons: tuple[RejectionReason, ...]
    is_identifiable: bool

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "parameter_count": self.parameter_count,
            "observation_count": self.observation_count,
            "numerical_rank": self.numerical_rank,
            "min_singular_value": self.min_singular_value,
            "condition_number": self.condition_number,
            "max_parameter_cosine": self.max_parameter_cosine,
            "parameter_sensitivities": dict(self.parameter_sensitivities),
            "confounding_pairs": [pair.to_dict() for pair in self.confounding_pairs],
            "bias_confounded": dict(self.bias_confounded),
            "demand_confounded": dict(self.demand_confounded),
            "failed_perturbations": [failure.to_dict() for failure in self.failed_perturbations],
            "reasons": [reason.value for reason in self.reasons],
            "is_identifiable": self.is_identifiable,
        }


def assess_identifiability(
    problem: CalibrationProblem,
    sensitivity: SensitivityResult,
    config: CalibrationConfig,
) -> IdentifiabilityDiagnostics:
    """Assess whether the available evidence can distinguish the parameters."""

    parameters = problem.eligible_parameters
    parameter_count = len(parameters)
    observation_count = len(sensitivity.observation_ids)
    reasons: list[RejectionReason] = []

    if parameter_count == 0:
        reasons.append(RejectionReason.NO_ELIGIBLE_PARAMETERS)
    if sensitivity.baseline_failure is not None:
        reasons.append(RejectionReason.SOLVER_FAILED)
    if observation_count < max(
        parameter_count,
        config.min_observations_per_parameter * parameter_count,
    ):
        reasons.append(RejectionReason.INSUFFICIENT_OBSERVATIONS)
    if sensitivity.failed_perturbations:
        reasons.append(RejectionReason.FAILED_PERTURBATION)
    if parameter_count and sensitivity.numerical_rank < parameter_count:
        reasons.append(RejectionReason.RANK_DEFICIENT)
    if (
        parameter_count
        and sensitivity.numerical_rank >= parameter_count
        and sensitivity.min_singular_value < config.min_singular_value
    ):
        reasons.append(RejectionReason.INSUFFICIENT_SENSITIVITY)
    if parameter_count and sensitivity.condition_number > config.max_condition_number:
        reasons.append(RejectionReason.POOR_CONDITIONING)
    if any(
        value is not None and value < config.min_parameter_sensitivity
        for _, value in sensitivity.parameter_sensitivities
    ):
        reasons.append(RejectionReason.INSUFFICIENT_SENSITIVITY)
    if sensitivity.confounding_pairs:
        reasons.append(RejectionReason.CONFOUNDED_PARAMETERS)
    if any(
        cosine >= config.bias_confounding_threshold for _, cosine in sensitivity.bias_confounding
    ):
        reasons.append(RejectionReason.CONFOUNDED_WITH_SENSOR_BIAS)
    if any(
        cosine >= config.demand_confounding_threshold
        for _, cosine in sensitivity.demand_confounding
    ):
        reasons.append(RejectionReason.CONFOUNDED_WITH_DEMAND)

    unique_reasons = tuple(dict.fromkeys(reasons))
    return IdentifiabilityDiagnostics(
        parameter_count=parameter_count,
        observation_count=observation_count,
        numerical_rank=sensitivity.numerical_rank,
        min_singular_value=sensitivity.min_singular_value,
        condition_number=sensitivity.condition_number,
        max_parameter_cosine=sensitivity.max_parameter_cosine,
        parameter_sensitivities=sensitivity.parameter_sensitivities,
        confounding_pairs=sensitivity.confounding_pairs,
        bias_confounded=sensitivity.bias_confounding,
        demand_confounded=sensitivity.demand_confounding,
        failed_perturbations=sensitivity.failed_perturbations,
        reasons=unique_reasons,
        is_identifiable=not unique_reasons,
    )
