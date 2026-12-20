"""WP05 sparse-observation reconciliation orchestration.

Pipeline: observation policies -> usable evidence -> observability/confounding
(WP04) -> bounded robust fit (WP04) -> Stage 2 state at reconciled parameters ->
independent consistency checks -> explicit statuses and abstention.
"""

from __future__ import annotations

import math
import platform
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version

from ahi.calibration import (
    CalibrationObservation,
    CalibrationParameter,
    IdentifiabilityDiagnostics,
    OptimizationDiagnostics,
    ParameterEstimate,
    RejectionReason,
    ResidualStatistics,
    SensitivityResult,
    apply_proposal,
    bound_active_ids,
    fit_parameters,
)
from ahi.calibration.forward import HydraulicAdapter, extract_prediction, network_revision
from ahi.errors import SimulationError, ValidationError
from ahi.reconciliation.consistency import check_physical_consistency
from ahi.reconciliation.observability import (
    assess_observability,
    assess_post_fit_identifiability,
)
from ahi.reconciliation.observations import (
    assess_observations,
    network_elements_from_windows,
    usable_observations,
)
from ahi.reconciliation.problem import (
    ParameterTargetError,
    build_calibration_problem,
    default_parameters,
    observation_scale,
)
from ahi.reconciliation.types import (
    ConsistencyCheck,
    ObservationAssessment,
    ReconciledQuantity,
    ReconciliationConfig,
    ReconciliationResult,
    ReconciliationStatus,
    ReconciliationWindow,
    SparseObservation,
    ValidationSummary,
)
from ahi.simulation import EpanetAdapter, SimulationResult


def _dependency_versions() -> tuple[tuple[str, str], ...]:
    entries: list[tuple[str, str]] = [("python", platform.python_version())]
    for name in ("numpy", "scipy", "wntr", "pyarrow"):
        try:
            entries.append((name, version(name)))
        except PackageNotFoundError:
            continue
    return tuple(entries)


def _as_of(
    windows: tuple[ReconciliationWindow, ...], config: ReconciliationConfig
) -> datetime | None:
    if config.freshness.as_of is not None:
        return config.freshness.as_of
    times = [item.event_timestamp for window in windows for item in window.observations]
    return max(times) if times else None


def _revisions(windows: tuple[ReconciliationWindow, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(network_revision(window.network) for window in windows))


def _parameter_estimates(
    parameters: tuple[CalibrationParameter, ...],
    *,
    values: Mapping[str, float] | None = None,
    normalized: tuple[float, ...] | None = None,
    bound_active: tuple[str, ...] = (),
) -> tuple[ParameterEstimate, ...]:
    normalized_by_id = (
        {}
        if normalized is None
        else {
            parameter.parameter_id: normalized[index] for index, parameter in enumerate(parameters)
        }
    )
    return tuple(
        ParameterEstimate(
            parameter_id=parameter.parameter_id,
            kind=parameter.kind.value,
            unit=parameter.unit,
            reference_value=parameter.reference_value,
            estimated_value=None if values is None else values.get(parameter.parameter_id),
            lower_bound=parameter.bounds.lower,
            upper_bound=parameter.bounds.upper,
            at_bound=parameter.parameter_id in bound_active,
            normalized_value=normalized_by_id.get(parameter.parameter_id),
        )
        for parameter in parameters
    )


def _state_value(result: SimulationResult, observation: SparseObservation) -> float | None:
    temporary = CalibrationObservation(
        observation_id=observation.observation_id,
        window_id="state",
        quantity=observation.quantity,
        element_type=observation.element_type,
        element_id=observation.element_id,
        measured_value=0.0 if observation.value is None else observation.value,
        unit=observation.unit,
        scale=observation_scale(observation),
    )
    return extract_prediction(result, temporary)


@dataclass(frozen=True, slots=True)
class _StateBundle:
    states: tuple[tuple[str, SimulationResult], ...]
    failures: tuple[tuple[str, str, str], ...]


def _simulate_states(
    windows: tuple[ReconciliationWindow, ...],
    parameters: tuple[CalibrationParameter, ...],
    values: Mapping[str, float],
    adapter: HydraulicAdapter,
) -> _StateBundle:
    states: list[tuple[str, SimulationResult]] = []
    failures: list[tuple[str, str, str]] = []
    for window in windows:
        try:
            network = apply_proposal(window.network, parameters, values)
            result = adapter.simulate(network)
        except (ValidationError, SimulationError) as exc:
            failures.append((window.window_id, getattr(exc, "code", "error"), str(exc)))
            continue
        states.append((window.window_id, result))
    return _StateBundle(tuple(states), tuple(failures))


def _freshness_text(age_s: float | None) -> str:
    return "unknown" if age_s is None else f"age_s={age_s:.3f}"


def _observed_quantity(
    observation: SparseObservation,
    assessment: ObservationAssessment,
    result: SimulationResult | None,
    *,
    window_id: str | None,
    max_residual: float,
    fallback_status: ReconciliationStatus,
    fallback_reason: str,
) -> ReconciledQuantity:
    model_value = None if result is None else _state_value(result, observation)
    if not assessment.usable:
        return ReconciledQuantity(
            quantity=observation.quantity,
            element_type=observation.element_type,
            element_id=observation.element_id,
            status=assessment.status,
            value=None,
            unit=observation.unit,
            window_id=window_id,
            timestamp=observation.event_timestamp,
            source_observation_ids=(observation.observation_id,),
            method="excluded_by_policy",
            quality=observation.quality,
            freshness=_freshness_text(assessment.age_s),
            applicable=assessment.applicable,
            reason=assessment.reason,
        )
    if model_value is None:
        return ReconciledQuantity(
            quantity=observation.quantity,
            element_type=observation.element_type,
            element_id=observation.element_id,
            status=fallback_status,
            value=observation.value,
            unit=observation.unit,
            window_id=window_id,
            timestamp=observation.event_timestamp,
            source_observation_ids=(observation.observation_id,),
            method="direct_measurement_without_reconciled_state",
            quality=observation.quality,
            freshness=_freshness_text(assessment.age_s),
            applicable=assessment.applicable,
            warnings=(fallback_reason,),
            reason=fallback_reason,
        )
    assert observation.value is not None
    residual = observation.value - model_value
    scaled = residual / observation_scale(observation)
    status = (
        ReconciliationStatus.MEASURED
        if abs(scaled) <= max_residual
        else ReconciliationStatus.PHYSICALLY_INCONSISTENT
    )
    return ReconciledQuantity(
        quantity=observation.quantity,
        element_type=observation.element_type,
        element_id=observation.element_id,
        status=status,
        value=observation.value,
        unit=observation.unit,
        window_id=window_id,
        timestamp=observation.event_timestamp,
        source_observation_ids=(observation.observation_id,),
        method="direct_measurement_vs_reconciled_state",
        model_value=model_value,
        residual=residual,
        scaled_residual=scaled,
        quality=observation.quality,
        freshness=_freshness_text(assessment.age_s),
        applicable=assessment.applicable,
        reason=None
        if status is ReconciliationStatus.MEASURED
        else "observation_residual_exceeds_tolerance",
    )


def _model_rows(
    window: ReconciliationWindow,
    result: SimulationResult | None,
    *,
    status: ReconciliationStatus,
    source_ids: tuple[str, ...],
    reason: str | None,
) -> tuple[ReconciledQuantity, ...]:
    rows: list[ReconciledQuantity] = []

    def add(
        quantity: str, element_type: str, element_id: str, value: float | None, unit: str
    ) -> None:
        rows.append(
            ReconciledQuantity(
                quantity=quantity,
                element_type=element_type,
                element_id=element_id,
                status=(status if value is not None else ReconciliationStatus.UNAVAILABLE),
                value=value,
                unit=unit,
                window_id=window.window_id,
                timestamp=window.timestamp,
                source_observation_ids=source_ids,
                method=(
                    "stage2_forward_at_reconciled_parameters" if value is not None else "abstained"
                ),
                model_value=value,
                quality="derived",
                freshness=("derived_from_reconciled_state" if value is not None else "unknown"),
                applicable=True,
                reason=reason,
            )
        )

    if result is not None:
        for junction in result.junctions.values():
            add("pressure", "junction", junction.id, junction.pressure_m, "m")
            add("head", "junction", junction.id, junction.head_m, "m")
        for pump in result.pumps.values():
            add("flow", "pump", pump.id, pump.flow_m3_s, "m3/s")
            add("head", "pump", pump.id, pump.discharge_head_m, "m")
            add("head_gain", "pump", pump.id, pump.head_gain_m, "m")
            add("hydraulic_power", "pump", pump.id, pump.hydraulic_power_w, "W")
            add("power", "pump", pump.id, pump.electrical_power_w, "W")
        for pipe in result.pipes.values():
            add("flow", "pipe", pipe.id, pipe.flow_m3_s, "m3/s")
            add("head_loss", "pipe", pipe.id, pipe.head_loss_m, "m")
        for reservoir in result.reservoirs.values():
            add("head", "reservoir", reservoir.id, reservoir.head_m, "m")
    else:
        for node in window.network.nodes:
            add(
                "pressure" if node.kind.value == "junction" else "head",
                node.kind.value,
                node.id,
                None,
                "m",
            )
        for domain_pump in window.network.pumps:
            add("flow", "pump", domain_pump.id, None, "m3/s")
        for domain_pipe in window.network.pipes:
            add("flow", "pipe", domain_pipe.id, None, "m3/s")
    return tuple(rows)


def _make_result(
    *,
    status: ReconciliationStatus,
    as_of: datetime | None,
    revisions: tuple[str, ...],
    assessments: tuple[ObservationAssessment, ...],
    quantities: tuple[ReconciledQuantity, ...],
    parameter_estimates: tuple[ParameterEstimate, ...] = (),
    sensitivity: SensitivityResult | None = None,
    identifiability: IdentifiabilityDiagnostics | None = None,
    residual_statistics: ResidualStatistics | None = None,
    optimization: OptimizationDiagnostics | None = None,
    bound_active: tuple[str, ...] = (),
    consistency: tuple[ConsistencyCheck, ...] = (),
    validation: ValidationSummary | None = None,
    warnings: tuple[str, ...] = (),
    abstention_reasons: tuple[RejectionReason, ...] = (),
    solver: str | None = None,
    post_fit_sensitivity: SensitivityResult | None = None,
    post_fit_identifiability: IdentifiabilityDiagnostics | None = None,
) -> ReconciliationResult:
    return ReconciliationResult(
        problem_id="WP05-RECONCILIATION",
        status=status,
        as_of=as_of,
        network_revisions=revisions,
        observations=assessments,
        quantities=quantities,
        parameter_estimates=parameter_estimates,
        sensitivity=sensitivity,
        identifiability=identifiability,
        residual_statistics=residual_statistics,
        optimization=optimization,
        bound_active=bound_active,
        consistency=consistency,
        validation=validation,
        warnings=warnings,
        abstention_reasons=abstention_reasons,
        solver=solver,
        dependency_versions=_dependency_versions(),
        metadata=(
            ("test_split_used", "false"),
            ("event_time_authoritative", "true"),
            ("hidden_truth_used", "false"),
        ),
        post_fit_sensitivity=post_fit_sensitivity,
        post_fit_identifiability=post_fit_identifiability,
    )


def _solver_name(states: tuple[tuple[str, SimulationResult], ...]) -> str | None:
    for _, result in states:
        return f"{result.solver.solver_name} (EPANET {result.solver.epanet_version})"
    return None


def _validation_summary(
    validation_windows: tuple[ReconciliationWindow, ...],
    parameters: tuple[CalibrationParameter, ...],
    values: Mapping[str, float],
    config: ReconciliationConfig,
    adapter: HydraulicAdapter,
) -> ValidationSummary | None:
    if not validation_windows:
        return None
    elements = network_elements_from_windows(validation_windows)
    all_observations = tuple(
        observation for window in validation_windows for observation in window.observations
    )
    assessments = assess_observations(all_observations, config, elements)
    usable = usable_observations(all_observations, assessments)
    usable_ids = {observation.observation_id for observation in usable}
    excluded_count = len(all_observations) - len(usable)
    if not usable:
        return ValidationSummary(
            0,
            None,
            None,
            (),
            False,
            "No usable withheld observations",
            excluded_count,
        )

    by_quantity: dict[str, list[float]] = {}
    failures: list[str] = []
    for window in validation_windows:
        try:
            result = adapter.simulate(apply_proposal(window.network, parameters, values))
        except (ValidationError, SimulationError) as exc:
            failures.append(f"{window.window_id}:{getattr(exc, 'code', 'error')}")
            continue
        for observation in window.observations:
            if observation.observation_id not in usable_ids or observation.value is None:
                continue
            simulated = _state_value(result, observation)
            if simulated is None:
                continue
            by_quantity.setdefault(observation.quantity, []).append(
                (observation.value - simulated) / observation_scale(observation)
            )

    all_residuals = [value for values_ in by_quantity.values() for value in values_]
    if not all_residuals:
        return ValidationSummary(
            0,
            None,
            None,
            (),
            False,
            "No computable withheld residuals",
            excluded_count,
        )
    scaled_rms = math.sqrt(sum(value * value for value in all_residuals) / len(all_residuals))
    max_abs = max(abs(value) for value in all_residuals)
    per_quantity = tuple(
        (
            quantity,
            len(values_),
            math.sqrt(sum(value * value for value in values_) / len(values_)),
        )
        for quantity, values_ in sorted(by_quantity.items())
    )
    passed = not failures and scaled_rms <= config.calibration.max_scaled_rms_residual
    message = "Withheld evaluation passed" if passed else "Withheld evaluation failed"
    if excluded_count:
        message += f"; {excluded_count} withheld observations excluded by policy"
    if failures:
        message += f"; solver failures: {', '.join(failures)}"
    return ValidationSummary(
        count=len(all_residuals),
        scaled_rms=scaled_rms,
        max_abs=max_abs,
        per_quantity=per_quantity,
        passed=passed,
        message=message,
        excluded_count=excluded_count,
    )


def reconcile(
    windows: tuple[ReconciliationWindow, ...],
    parameters: tuple[CalibrationParameter, ...] | None = None,
    config: ReconciliationConfig | None = None,
    *,
    validation_windows: tuple[ReconciliationWindow, ...] = (),
    adapter: HydraulicAdapter | None = None,
) -> ReconciliationResult:
    """Reconcile sparse observations into an evidence-supported state.

    The caller is responsible for supplying validation windows that are truly
    withheld from fitting.  Fitted values retained on a rejected result are
    diagnostic evidence, not accepted parameter estimates.
    """

    settings = config or ReconciliationConfig()
    hydraulic_adapter = adapter or EpanetAdapter()
    all_windows = windows + validation_windows
    elements = network_elements_from_windows(all_windows)
    all_observations = tuple(
        observation for window in windows for observation in window.observations
    )
    window_by_observation = {
        observation.observation_id: window.window_id
        for window in windows
        for observation in window.observations
    }
    assessments = assess_observations(all_observations, settings, elements)
    assessment_by_id = {item.observation_id: item for item in assessments}
    usable = usable_observations(all_observations, assessments)
    as_of = _as_of(windows, settings)
    revisions = _revisions(all_windows)

    if not usable:
        quantities = tuple(
            _observed_quantity(
                observation,
                assessment_by_id[observation.observation_id],
                None,
                window_id=window_by_observation[observation.observation_id],
                max_residual=settings.max_observation_residual,
                fallback_status=ReconciliationStatus.INSUFFICIENT_EVIDENCE,
                fallback_reason="no_usable_observations",
            )
            for observation in all_observations
        )
        return _make_result(
            status=ReconciliationStatus.INSUFFICIENT_EVIDENCE,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=quantities,
            abstention_reasons=(RejectionReason.INSUFFICIENT_OBSERVATIONS,),
            warnings=("No usable observations after policy assessment",),
        )

    declared = parameters or default_parameters(windows, usable)
    try:
        problem = build_calibration_problem(windows, usable, declared)
    except ParameterTargetError as exc:
        return _make_result(
            status=ReconciliationStatus.INSUFFICIENT_EVIDENCE,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=(),
            abstention_reasons=(RejectionReason.PARAMETER_INELIGIBLE,),
            warnings=(str(exc),),
        )
    except ValidationError as exc:
        return _make_result(
            status=ReconciliationStatus.INSUFFICIENT_EVIDENCE,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=(),
            abstention_reasons=(RejectionReason.INSUFFICIENT_OBSERVATIONS,),
            warnings=(str(exc),),
        )

    observability = assess_observability(problem, settings.calibration, adapter=hydraulic_adapter)
    if observability.status is not ReconciliationStatus.VALID:
        quantities_list: list[ReconciledQuantity] = [
            _observed_quantity(
                observation,
                assessment_by_id[observation.observation_id],
                None,
                window_id=window_by_observation[observation.observation_id],
                max_residual=settings.max_observation_residual,
                fallback_status=observability.status,
                fallback_reason=observability.message,
            )
            for observation in all_observations
        ]
        for window in windows:
            observed = {
                (item.quantity, item.element_type, item.element_id) for item in window.observations
            }
            quantities_list.extend(
                row
                for row in _model_rows(
                    window,
                    None,
                    status=observability.status,
                    source_ids=tuple(item.observation_id for item in usable),
                    reason=observability.message,
                )
                if (row.quantity, row.element_type, row.element_id) not in observed
            )
        return _make_result(
            status=observability.status,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=tuple(quantities_list),
            parameter_estimates=_parameter_estimates(declared),
            sensitivity=observability.sensitivity,
            identifiability=observability.identifiability,
            abstention_reasons=observability.reasons,
            warnings=(observability.message,),
        )

    outcome = fit_parameters(
        problem,
        problem.eligible_parameters,
        settings.calibration,
        adapter=hydraulic_adapter,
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
        quantities = tuple(
            _observed_quantity(
                observation,
                assessment_by_id[observation.observation_id],
                None,
                window_id=window_by_observation[observation.observation_id],
                max_residual=settings.max_observation_residual,
                fallback_status=ReconciliationStatus.FAILED,
                fallback_reason="optimizer_failed",
            )
            for observation in all_observations
        )
        return _make_result(
            status=ReconciliationStatus.FAILED,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=quantities,
            parameter_estimates=_parameter_estimates(declared),
            sensitivity=observability.sensitivity,
            identifiability=observability.identifiability,
            optimization=optimization,
            abstention_reasons=(RejectionReason.OPTIMIZER_FAILED,),
            warnings=(outcome.message,),
        )

    values = dict(outcome.values)
    normalized = outcome.normalized
    bound_active = bound_active_ids(
        problem.eligible_parameters,
        normalized,
        outcome.active_mask,
        settings.calibration.bound_tolerance,
    )
    statistics: ResidualStatistics | None = (
        None if outcome.residual is None else outcome.residual.statistics()
    )
    if bound_active:
        quantities = tuple(
            _observed_quantity(
                observation,
                assessment_by_id[observation.observation_id],
                None,
                window_id=window_by_observation[observation.observation_id],
                max_residual=settings.max_observation_residual,
                fallback_status=ReconciliationStatus.INSUFFICIENT_EVIDENCE,
                fallback_reason="parameter_at_bound",
            )
            for observation in all_observations
        )
        return _make_result(
            status=ReconciliationStatus.INSUFFICIENT_EVIDENCE,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=quantities,
            parameter_estimates=_parameter_estimates(
                declared, values=values, normalized=normalized, bound_active=bound_active
            ),
            sensitivity=observability.sensitivity,
            identifiability=observability.identifiability,
            residual_statistics=statistics,
            optimization=optimization,
            bound_active=bound_active,
            abstention_reasons=(RejectionReason.BOUND_ACTIVE,),
            warnings=(f"Parameters at a bound: {', '.join(bound_active)}",),
        )

    post_fit = assess_post_fit_identifiability(
        problem,
        values,
        settings.calibration,
        adapter=hydraulic_adapter,
    )
    if post_fit.status is not ReconciliationStatus.VALID:
        quantities = tuple(
            _observed_quantity(
                observation,
                assessment_by_id[observation.observation_id],
                None,
                window_id=window_by_observation[observation.observation_id],
                max_residual=settings.max_observation_residual,
                fallback_status=ReconciliationStatus.INSUFFICIENT_EVIDENCE,
                fallback_reason="post_fit_identifiability_failed",
            )
            for observation in all_observations
        )
        return _make_result(
            status=post_fit.status,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=quantities,
            parameter_estimates=_parameter_estimates(
                declared, values=values, normalized=normalized
            ),
            sensitivity=observability.sensitivity,
            identifiability=observability.identifiability,
            post_fit_sensitivity=post_fit.sensitivity,
            post_fit_identifiability=post_fit.identifiability,
            residual_statistics=statistics,
            optimization=optimization,
            abstention_reasons=post_fit.reasons,
            warnings=("Identifiability degraded at the fitted estimate: " + post_fit.message,),
        )

    if (
        statistics is None
        or statistics.rms is None
        or statistics.rms > settings.calibration.max_scaled_rms_residual
    ):
        quantities = tuple(
            _observed_quantity(
                observation,
                assessment_by_id[observation.observation_id],
                None,
                window_id=window_by_observation[observation.observation_id],
                max_residual=settings.max_observation_residual,
                fallback_status=ReconciliationStatus.PHYSICALLY_INCONSISTENT,
                fallback_reason="scaled_rms_residual_too_large",
            )
            for observation in all_observations
        )
        return _make_result(
            status=ReconciliationStatus.PHYSICALLY_INCONSISTENT,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=quantities,
            parameter_estimates=_parameter_estimates(
                declared, values=values, normalized=normalized
            ),
            sensitivity=observability.sensitivity,
            identifiability=observability.identifiability,
            residual_statistics=statistics,
            optimization=optimization,
            abstention_reasons=(RejectionReason.RESIDUAL_TOO_LARGE,),
            warnings=("Scaled RMS residual exceeds the configured limit",),
        )

    bundle = _simulate_states(windows, problem.eligible_parameters, values, hydraulic_adapter)
    states = dict(bundle.states)
    if bundle.failures:
        codes = ", ".join(f"{window}:{code}" for window, code, _ in bundle.failures)
        quantities = tuple(
            _observed_quantity(
                observation,
                assessment_by_id[observation.observation_id],
                None,
                window_id=window_by_observation[observation.observation_id],
                max_residual=settings.max_observation_residual,
                fallback_status=ReconciliationStatus.FAILED,
                fallback_reason="solver_failed",
            )
            for observation in all_observations
        )
        return _make_result(
            status=ReconciliationStatus.FAILED,
            as_of=as_of,
            revisions=revisions,
            assessments=assessments,
            quantities=quantities,
            parameter_estimates=_parameter_estimates(
                declared, values=values, normalized=normalized
            ),
            sensitivity=observability.sensitivity,
            identifiability=observability.identifiability,
            residual_statistics=statistics,
            optimization=optimization,
            abstention_reasons=(RejectionReason.SOLVER_FAILED,),
            warnings=(f"Solver failures: {codes}",),
            solver=_solver_name(bundle.states),
        )

    source_ids = tuple(item.observation_id for item in usable)
    quantities_list = []
    consistency: list[ConsistencyCheck] = []
    for window in windows:
        result = states.get(window.window_id)
        observed_keys = {
            (observation.quantity, observation.element_type, observation.element_id)
            for observation in window.observations
        }
        for observation in window.observations:
            quantities_list.append(
                _observed_quantity(
                    observation,
                    assessment_by_id[observation.observation_id],
                    result,
                    window_id=window.window_id,
                    max_residual=settings.max_observation_residual,
                    fallback_status=ReconciliationStatus.FAILED,
                    fallback_reason="no_state_for_window",
                )
            )
        quantities_list.extend(
            row
            for row in _model_rows(
                window,
                result,
                status=ReconciliationStatus.ESTIMATED,
                source_ids=source_ids,
                reason=None,
            )
            if (row.quantity, row.element_type, row.element_id) not in observed_keys
        )
        if result is not None:
            consistency.extend(
                check_physical_consistency(
                    window.network,
                    result,
                    head_tolerance_m=settings.head_tolerance_m,
                    flow_tolerance_m3_s=settings.flow_tolerance_m3_s,
                )
            )

    inconsistent = [
        row for row in quantities_list if row.status is ReconciliationStatus.PHYSICALLY_INCONSISTENT
    ]
    failed_checks = [check for check in consistency if not check.passed]
    validation = _validation_summary(
        validation_windows,
        problem.eligible_parameters,
        values,
        settings,
        hydraulic_adapter,
    )
    status_reasons: list[RejectionReason] = []
    warnings: list[str] = []
    if validation is not None and validation.excluded_count and validation.count > 0:
        warnings.append(
            f"{validation.excluded_count} withheld validation observations were excluded by policy"
        )
    if inconsistent:
        warnings.append(f"{len(inconsistent)} observations exceed the residual tolerance")
    if failed_checks:
        warnings.append(f"{len(failed_checks)} physical consistency checks failed")
    if inconsistent or failed_checks:
        status_reasons.append(RejectionReason.RESIDUAL_TOO_LARGE)
    if validation is None or validation.count == 0:
        status_reasons.append(RejectionReason.NO_VALIDATION_DATA)
        warnings.append("No valid withheld validation; the result cannot be reconciled")
    elif not validation.passed:
        status_reasons.append(RejectionReason.VALIDATION_FAILED)
        warnings.append(validation.message)

    if any(reason is not RejectionReason.NO_VALIDATION_DATA for reason in status_reasons):
        status = ReconciliationStatus.PHYSICALLY_INCONSISTENT
    elif status_reasons:
        status = ReconciliationStatus.INSUFFICIENT_EVIDENCE
    else:
        status = ReconciliationStatus.RECONCILED

    return _make_result(
        status=status,
        as_of=as_of,
        revisions=revisions,
        assessments=assessments,
        quantities=tuple(quantities_list),
        parameter_estimates=_parameter_estimates(declared, values=values, normalized=normalized),
        sensitivity=observability.sensitivity,
        identifiability=observability.identifiability,
        post_fit_sensitivity=post_fit.sensitivity,
        post_fit_identifiability=post_fit.identifiability,
        residual_statistics=statistics,
        optimization=optimization,
        consistency=tuple(consistency),
        validation=validation,
        warnings=tuple(warnings),
        abstention_reasons=tuple(dict.fromkeys(status_reasons)),
        solver=_solver_name(bundle.states),
    )


def reconcile_from_dataset(
    dataset: object,
    parameters: tuple[CalibrationParameter, ...] | None = None,
    config: ReconciliationConfig | None = None,
    *,
    adapter: HydraulicAdapter | None = None,
) -> ReconciliationResult:
    """Reconcile the WP03 train split and evaluate on the validation split."""

    from ahi.synthetic.dataset import SyntheticDataset
    from ahi.synthetic.types import SplitName

    if not isinstance(dataset, SyntheticDataset):
        raise TypeError("reconcile_from_dataset expects a SyntheticDataset")
    from ahi.reconciliation.problem import windows_from_dataset

    windows = windows_from_dataset(dataset, split=SplitName.TRAIN)
    validation = windows_from_dataset(dataset, split=SplitName.VALIDATION)
    return reconcile(
        windows,
        parameters,
        config,
        validation_windows=validation,
        adapter=adapter,
    )
