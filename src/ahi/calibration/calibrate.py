"""WP04 calibration orchestration.

Pipeline: baseline evaluation -> normalized sensitivity -> identifiability
assessment -> bounded robust fit -> boundary/residual checks -> withheld-window
validation -> structured result.  An optimizer result alone never implies
acceptance.
"""

from __future__ import annotations

import platform
from collections.abc import Mapping
from importlib.metadata import PackageNotFoundError, version

from ahi.calibration.fitting import bound_active_ids, fit_parameters
from ahi.calibration.forward import ForwardBatch, ForwardModel, HydraulicAdapter
from ahi.calibration.identifiability import (
    IdentifiabilityDiagnostics,
    assess_identifiability,
)
from ahi.calibration.problems import network_revision_map
from ahi.calibration.residuals import ResidualStatistics, ResidualVector, build_residuals
from ahi.calibration.results import (
    CalibrationResult,
    OptimizationDiagnostics,
    ParameterEstimate,
    ValidationMetrics,
)
from ahi.calibration.sensitivity import SensitivityResult, compute_sensitivity
from ahi.calibration.types import (
    CalibrationConfig,
    CalibrationParameter,
    CalibrationProblem,
    CalibrationStatus,
    RejectionReason,
)
from ahi.calibration.validation import evaluate_validation


def _dependency_versions() -> tuple[tuple[str, str], ...]:
    entries: list[tuple[str, str]] = [("python", platform.python_version())]
    for name in ("numpy", "scipy", "wntr", "pyarrow"):
        try:
            entries.append((name, version(name)))
        except PackageNotFoundError:
            continue
    return tuple(entries)


def _estimates(
    problem: CalibrationProblem,
    *,
    values: Mapping[str, float] | None = None,
    normalized: tuple[float, ...] | None = None,
    bound_active: tuple[str, ...] = (),
) -> tuple[ParameterEstimate, ...]:
    normalized_by_id = (
        {}
        if normalized is None
        else {
            parameter.parameter_id: normalized[index]
            for index, parameter in enumerate(problem.eligible_parameters)
        }
    )
    estimates: list[ParameterEstimate] = []
    for parameter in problem.parameters:
        estimated = None if values is None else values.get(parameter.parameter_id)
        estimates.append(
            ParameterEstimate(
                parameter_id=parameter.parameter_id,
                kind=parameter.kind.value,
                unit=parameter.unit,
                reference_value=parameter.reference_value,
                estimated_value=estimated,
                lower_bound=parameter.bounds.lower,
                upper_bound=parameter.bounds.upper,
                at_bound=parameter.parameter_id in bound_active,
                normalized_value=normalized_by_id.get(parameter.parameter_id),
            )
        )
    return tuple(estimates)


def _solver_reference(batch: ForwardBatch) -> str | None:
    for evaluation in batch.evaluations:
        if evaluation.solver:
            return evaluation.solver
    return None


def _revisions(problem: CalibrationProblem) -> tuple[str, ...]:
    windows = problem.calibration_windows + problem.validation_windows
    return tuple(dict.fromkeys(value for _, value in network_revision_map(windows)))


def _observations(problem: CalibrationProblem) -> tuple[str, ...]:
    return tuple(
        observation.observation_id
        for window in problem.calibration_windows
        for observation in window.observations
    )


def _finish(
    problem: CalibrationProblem,
    *,
    status: CalibrationStatus,
    parameters: tuple[ParameterEstimate, ...],
    sensitivity: SensitivityResult | None = None,
    identifiability: IdentifiabilityDiagnostics | None = None,
    post_fit_sensitivity: SensitivityResult | None = None,
    post_fit_identifiability: IdentifiabilityDiagnostics | None = None,
    residual: ResidualVector | None = None,
    optimization: OptimizationDiagnostics | None = None,
    bound_active: tuple[str, ...] = (),
    validation: ValidationMetrics | None = None,
    solver: str | None = None,
    warnings: tuple[str, ...] = (),
    reasons: tuple[RejectionReason, ...] = (),
    message: str = "",
) -> CalibrationResult:
    statistics = None if residual is None else residual.statistics()
    return CalibrationResult(
        problem_id=problem.problem_id,
        status=status,
        parameters=parameters,
        sensitivity=sensitivity,
        identifiability=identifiability,
        post_fit_sensitivity=post_fit_sensitivity,
        post_fit_identifiability=post_fit_identifiability,
        singular_values=() if sensitivity is None else sensitivity.singular_values,
        numerical_rank=None if sensitivity is None else sensitivity.numerical_rank,
        condition_number=None if sensitivity is None else sensitivity.condition_number,
        residual_statistics=statistics,
        optimization=optimization,
        bound_active=bound_active,
        validation=validation,
        observation_ids=_observations(problem),
        network_revisions=_revisions(problem),
        solver=solver,
        dependency_versions=_dependency_versions(),
        warnings=warnings,
        rejection_reasons=reasons,
        message=message,
    )


def calibrate(
    problem: CalibrationProblem,
    config: CalibrationConfig | None = None,
    *,
    adapter: HydraulicAdapter | None = None,
    true_parameter_values: Mapping[str, float] | None = None,
) -> CalibrationResult:
    """Run the full WP04 identifiability and calibration pipeline."""

    settings = config or CalibrationConfig()
    parameters = problem.eligible_parameters
    ineligible = tuple(parameter for parameter in problem.parameters if not parameter.eligible)

    if not parameters:
        reasons = [RejectionReason.NO_ELIGIBLE_PARAMETERS]
        if ineligible:
            reasons.append(RejectionReason.PARAMETER_INELIGIBLE)
        return _finish(
            problem,
            status=CalibrationStatus.INSUFFICIENT_EVIDENCE,
            parameters=_estimates(problem),
            reasons=tuple(reasons),
            message="No eligible calibration parameters with supporting evidence",
        )

    model = ForwardModel(problem.calibration_windows, parameters, adapter)
    reference_values = {
        parameter.parameter_id: parameter.reference_value for parameter in parameters
    }
    baseline_batch = model.evaluate(reference_values)
    if baseline_batch.failed:
        failure = baseline_batch.failures[0]
        return _finish(
            problem,
            status=CalibrationStatus.FAILED,
            parameters=_estimates(problem),
            reasons=(RejectionReason.SOLVER_FAILED,),
            warnings=(f"{failure.code}: {failure.message}", *failure.warnings),
            message="Forward evaluation failed at the reference parameter values",
        )
    baseline_residual = build_residuals(problem.calibration_windows, baseline_batch)

    sensitivity = compute_sensitivity(
        problem,
        settings,
        forward=model,
    )
    identifiability = assess_identifiability(problem, sensitivity, settings)
    if not identifiability.is_identifiable:
        return _finish(
            problem,
            status=CalibrationStatus.INSUFFICIENT_EVIDENCE,
            parameters=_estimates(problem),
            sensitivity=sensitivity,
            identifiability=identifiability,
            residual=baseline_residual,
            solver=_solver_reference(baseline_batch),
            warnings=tuple(
                f"{entry.observation_id}: {entry.reason}"
                for entry in baseline_residual.invalid_entries
            ),
            reasons=identifiability.reasons,
            message=(
                "Identifiability diagnostics are insufficient; no parameter "
                "estimate is justified by the available evidence"
            ),
        )

    outcome = fit_parameters(
        problem,
        parameters,
        settings,
        forward=model,
    )
    optimization = OptimizationDiagnostics(
        success=outcome.success,
        status_code=outcome.status_code,
        message=outcome.message,
        nfev=outcome.nfev,
        cost=outcome.cost,
        optimality=outcome.optimality,
        active_mask=outcome.active_mask,
        converged=outcome.success,
    )
    if not outcome.success:
        return _finish(
            problem,
            status=CalibrationStatus.FAILED,
            parameters=_estimates(problem),
            sensitivity=sensitivity,
            identifiability=identifiability,
            residual=outcome.residual,
            optimization=optimization,
            reasons=(RejectionReason.OPTIMIZER_FAILED,),
            message=f"Bounded robust least-squares failed: {outcome.message}",
        )

    post_fit_sensitivity = compute_sensitivity(
        problem,
        settings,
        forward=model,
        center_values=dict(outcome.values),
    )
    post_fit_identifiability = assess_identifiability(problem, post_fit_sensitivity, settings)

    bound_active = bound_active_ids(
        parameters,
        outcome.normalized,
        outcome.active_mask,
        settings.bound_tolerance,
    )
    validation_outcome = evaluate_validation(
        problem,
        dict(outcome.values),
        settings,
        adapter=adapter,
        true_parameter_values=true_parameter_values,
    )
    validation = validation_outcome.metrics
    residual = outcome.residual or validation_outcome.calibration_residual
    statistics: ResidualStatistics | None = None if residual is None else residual.statistics()

    fit_reasons: list[RejectionReason] = []
    evidence_reasons: list[RejectionReason] = []
    warnings: list[str] = []
    if bound_active:
        fit_reasons.append(RejectionReason.BOUND_ACTIVE)
        warnings.append(f"Parameters at a bound: {', '.join(bound_active)}")
    if statistics is None or statistics.rms is None:
        fit_reasons.append(RejectionReason.INVALID_OBSERVATION)
    elif statistics.rms > settings.max_scaled_rms_residual:
        fit_reasons.append(RejectionReason.RESIDUAL_TOO_LARGE)
    if not post_fit_identifiability.is_identifiable:
        evidence_reasons.extend(post_fit_identifiability.reasons)
        warnings.append(
            "Identifiability degraded at the fitted estimate: "
            + ", ".join(reason.value for reason in post_fit_identifiability.reasons)
        )
    if not problem.validation_windows or validation.validation_count == 0:
        evidence_reasons.append(RejectionReason.NO_VALIDATION_DATA)
        warnings.append("No valid withheld validation data; the calibration cannot be accepted")
    elif not validation.passed:
        fit_reasons.append(RejectionReason.VALIDATION_FAILED)
        if validation.parameter_recovery and any(
            error > settings.parameter_recovery_rtol for _, error in validation.parameter_recovery
        ):
            fit_reasons.append(RejectionReason.PARAMETER_NOT_RECOVERED)
    if residual is not None and residual.invalid_entries:
        warnings.extend(
            f"{entry.observation_id}: {entry.reason}" for entry in residual.invalid_entries
        )

    if evidence_reasons:
        status = CalibrationStatus.INSUFFICIENT_EVIDENCE
    elif fit_reasons:
        status = CalibrationStatus.REJECTED
    else:
        status = CalibrationStatus.ACCEPTED
    all_reasons = tuple(dict.fromkeys([*evidence_reasons, *fit_reasons]))
    return _finish(
        problem,
        status=status,
        parameters=_estimates(
            problem,
            values=dict(outcome.values),
            normalized=outcome.normalized,
            bound_active=bound_active,
        ),
        sensitivity=sensitivity,
        identifiability=identifiability,
        post_fit_sensitivity=post_fit_sensitivity,
        post_fit_identifiability=post_fit_identifiability,
        residual=residual,
        optimization=optimization,
        bound_active=bound_active,
        validation=validation,
        solver=_solver_reference(baseline_batch),
        warnings=tuple(dict.fromkeys(warnings)),
        reasons=all_reasons,
        message=(
            "Calibration accepted: identifiability, residual and withheld-validation "
            "criteria passed"
            if status is CalibrationStatus.ACCEPTED
            else f"Calibration {status.value}: " + ", ".join(reason.value for reason in all_reasons)
        ),
    )


def calibrate_from_dataset(
    dataset: object,
    parameters: tuple[CalibrationParameter, ...],
    config: CalibrationConfig | None = None,
    *,
    problem_id: str = "WP04-PROBLEM",
    true_parameter_values: Mapping[str, float] | None = None,
) -> CalibrationResult:
    """Convenience wrapper for a WP03 dataset.

    The import is local so that the calibration core does not depend on the
    synthetic-data package at module load time.
    """

    from ahi.synthetic.dataset import SyntheticDataset

    if not isinstance(dataset, SyntheticDataset):
        raise TypeError("calibrate_from_dataset expects a SyntheticDataset")
    from ahi.calibration.problems import problem_from_dataset

    problem = problem_from_dataset(dataset, parameters, problem_id=problem_id)
    return calibrate(
        problem,
        config,
        true_parameter_values=true_parameter_values,
    )
