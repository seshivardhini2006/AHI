"""Withheld-window validation for WP04.

Validation windows are disjoint from calibration windows and are evaluated
only after fitting.  Validation statistics never reuse calibration
observations.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from ahi.calibration.forward import ForwardModel, HydraulicAdapter
from ahi.calibration.residuals import ResidualVector, build_residuals
from ahi.calibration.results import ValidationMetrics
from ahi.calibration.types import CalibrationConfig, CalibrationProblem


@dataclass(frozen=True, slots=True)
class ValidationOutcome:
    """Validation metrics plus the underlying residual vectors."""

    metrics: ValidationMetrics
    calibration_residual: ResidualVector | None
    validation_residual: ResidualVector | None


def _ratio(validation: float | None, calibration: float | None) -> float | None:
    if validation is None:
        return None
    if calibration is None or calibration <= 0.0:
        return 1.0 if validation <= 0.0 else math.inf
    return validation / calibration


def evaluate_validation(
    problem: CalibrationProblem,
    values: Mapping[str, float],
    config: CalibrationConfig,
    *,
    adapter: HydraulicAdapter | None = None,
    true_parameter_values: Mapping[str, float] | None = None,
) -> ValidationOutcome:
    """Evaluate fitted values on calibration and withheld validation windows."""

    parameters = problem.eligible_parameters
    calibration_batch = ForwardModel(problem.calibration_windows, parameters, adapter).evaluate(
        values
    )
    calibration_residual = (
        None
        if calibration_batch.failed
        else build_residuals(problem.calibration_windows, calibration_batch)
    )
    calibration_rms = (
        None if calibration_residual is None else calibration_residual.statistics().rms
    )

    validation_residual: ResidualVector | None = None
    validation_rms: float | None = None
    validation_max: float | None = None
    passed = True
    messages: list[str] = []

    if problem.validation_windows:
        validation_batch = ForwardModel(problem.validation_windows, parameters, adapter).evaluate(
            values
        )
        if validation_batch.failed:
            passed = False
            messages.append(
                f"Validation forward evaluation failed: {validation_batch.failures[0].code}"
            )
        else:
            validation_residual = build_residuals(problem.validation_windows, validation_batch)
            if validation_residual.invalid_entries:
                passed = False
                messages.append(
                    "Validation produced invalid residuals for "
                    f"{len(validation_residual.invalid_entries)} observations"
                )
            statistics = validation_residual.statistics()
            validation_rms = statistics.rms
            validation_max = statistics.max_abs
            if validation_residual.count == 0:
                passed = False
                messages.append("Validation produced no valid residuals")
    else:
        passed = False
        messages.append("No withheld validation windows were supplied")

    ratio = _ratio(validation_rms, calibration_rms)
    if validation_rms is not None and validation_rms > config.max_scaled_rms_residual:
        passed = False
        messages.append(
            f"Validation scaled RMS {validation_rms:.6g} exceeds "
            f"{config.max_scaled_rms_residual:.6g}"
        )
    if (
        ratio is not None
        and ratio > config.validation_rms_ratio
        and (validation_rms is not None and validation_rms > config.validation_ratio_floor)
    ):
        passed = False
        messages.append(
            f"Validation/calibration RMS ratio {ratio:.6g} exceeds "
            f"{config.validation_rms_ratio:.6g} above the {config.validation_ratio_floor:.6g} floor"
        )

    recovery: list[tuple[str, float]] = []
    if true_parameter_values:
        estimates = dict(values)
        for parameter_id, true_value in sorted(true_parameter_values.items()):
            estimate = estimates.get(parameter_id)
            if estimate is None or true_value == 0.0:
                continue
            relative_error = abs(estimate - true_value) / abs(true_value)
            recovery.append((parameter_id, relative_error))
            if relative_error > config.parameter_recovery_rtol:
                passed = False
                messages.append(
                    f"Parameter {parameter_id!r} recovered as {estimate:.6g} "
                    f"vs true {true_value:.6g} (relative error {relative_error:.3g})"
                )

    if passed:
        messages.append("Validation criteria passed")

    metrics = ValidationMetrics(
        calibration_count=0 if calibration_residual is None else calibration_residual.count,
        validation_count=0 if validation_residual is None else validation_residual.count,
        calibration_scaled_rms=calibration_rms,
        validation_scaled_rms=validation_rms,
        validation_max_abs=validation_max,
        rms_ratio=ratio,
        passed=passed,
        parameter_recovery=tuple(recovery),
        message="; ".join(messages),
    )
    return ValidationOutcome(
        metrics=metrics,
        calibration_residual=calibration_residual,
        validation_residual=validation_residual,
    )
