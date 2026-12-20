"""WP05 end-to-end reconciliation on the WP03 synthetic data factory."""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import timedelta
from typing import ClassVar

import pytest

from ahi.calibration import (
    CalibrationConfig,
    CalibrationParameter,
    CalibrationProblem,
    ForwardBatch,
    ForwardEvaluation,
    ParameterBounds,
    ParameterKind,
    RejectionReason,
    pipe_resistance_parameter,
    pump_efficiency_parameter,
)
from ahi.errors import SimulationError
from ahi.reconciliation import (
    FreshnessPolicy,
    ReconciliationConfig,
    ReconciliationStatus,
    assess_observability,
    assess_post_fit_identifiability,
    reconcile,
    reconcile_from_dataset,
)
from ahi.synthetic import SplitName
from calibration_support import analytic_window
from reconciliation_support import (
    delay_arrivals,
    filter_quantities,
    map_values,
    set_quality,
    small_dataset,
    split_windows,
)


class _FailingAdapter:
    def simulate(self, network):
        raise SimulationError("injected solver failure", code="injected_failure")


@pytest.fixture(scope="module")
def dataset():
    return small_dataset()


@pytest.fixture(scope="module")
def train(dataset):
    return split_windows(dataset, SplitName.TRAIN)


@pytest.fixture(scope="module")
def validation(dataset):
    return split_windows(dataset, SplitName.VALIDATION)


@pytest.fixture(scope="module")
def complete(train, validation):
    return reconcile(train, validation_windows=validation)


def test_complete_coverage_is_reconciled(complete) -> None:
    assert complete.status is ReconciliationStatus.RECONCILED
    assert not complete.abstention_reasons
    assert all(item.estimated_value is not None for item in complete.parameter_estimates)
    assert complete.validation is not None and complete.validation.passed
    estimated = [
        item for item in complete.quantities if item.status is ReconciliationStatus.ESTIMATED
    ]
    assert estimated
    assert all(item.source_observation_ids for item in estimated)
    assert all(check.passed for check in complete.consistency)
    assert complete.solver is not None and "EPANET" in complete.solver


def test_sparse_pressure_observations_do_not_force_parameters(train, validation) -> None:
    windows = filter_quantities(train, frozenset({"pressure"}))
    result = reconcile(windows, validation_windows=validation)

    assert result.status is ReconciliationStatus.NON_IDENTIFIABLE
    assert all(item.estimated_value is None for item in result.parameter_estimates)
    assert result.abstention_reasons


def test_sparse_flow_observations_do_not_force_parameters(train, validation) -> None:
    windows = filter_quantities(train, frozenset({"flow"}))
    result = reconcile(windows, validation_windows=validation)

    assert result.status is ReconciliationStatus.NON_IDENTIFIABLE
    assert all(item.estimated_value is None for item in result.parameter_estimates)


def test_noisy_reconciliation_is_honest(train, validation) -> None:
    rng = random.Random(4)
    noisy = map_values(train, lambda item: item.value + rng.gauss(0.0, item.noise_sigma))
    result = reconcile(noisy, validation_windows=validation)

    assert result.status in {
        ReconciliationStatus.RECONCILED,
        ReconciliationStatus.NON_IDENTIFIABLE,
        ReconciliationStatus.PHYSICALLY_INCONSISTENT,
    }
    if result.status is ReconciliationStatus.RECONCILED:
        assert result.validation is not None and result.validation.passed


def test_constant_pressure_bias_is_not_estimated(train, validation) -> None:
    # Documented limitation: WP05 has no sensor-bias parameter.  A 1 m bias is
    # currently absorbed because per-observation and aggregate residuals stay
    # below their thresholds.  The test pins the observed behaviour.
    biased = map_values(
        train, lambda item: item.value + 1.0 if item.quantity == "pressure" else item.value
    )
    result = reconcile(biased, validation_windows=validation)

    assert all(item.kind != "sensor_bias" for item in result.parameter_estimates)
    assert result.status is ReconciliationStatus.RECONCILED


def test_physically_inconsistent_observations_are_reported(train, validation) -> None:
    absurd = map_values(
        train,
        lambda item: item.value + 1000.0 if item.quantity == "pressure" else item.value,
    )
    result = reconcile(absurd, validation_windows=validation)

    assert result.status is ReconciliationStatus.PHYSICALLY_INCONSISTENT
    assert RejectionReason.RESIDUAL_TOO_LARGE in result.abstention_reasons


def test_delayed_arrivals_cannot_enter_an_earlier_state(train, validation) -> None:
    delayed = delay_arrivals(train, timedelta(hours=2))
    result = reconcile(delayed, validation_windows=validation)

    assert result.status is ReconciliationStatus.INSUFFICIENT_EVIDENCE
    assert result.observations
    assert all(item.status is ReconciliationStatus.LATE for item in result.observations)


def test_stale_observations_are_retained_and_excluded(train, validation) -> None:
    config = ReconciliationConfig(freshness=FreshnessPolicy(max_age_s=1.0))
    result = reconcile(train, config=config, validation_windows=validation)

    stale = [item for item in result.observations if item.status is ReconciliationStatus.STALE]
    assert stale
    stale_ids = {item.observation_id for item in stale}
    measured_sources = {
        source
        for item in result.quantities
        if item.status is ReconciliationStatus.MEASURED
        for source in item.source_observation_ids
    }
    assert not stale_ids & measured_sources


def test_masked_observations_cannot_be_reconciled(train, validation) -> None:
    masked = set_quality(train, "masked")
    result = reconcile(masked, validation_windows=validation)

    assert result.status is ReconciliationStatus.INSUFFICIENT_EVIDENCE
    assert all(item.status is ReconciliationStatus.UNAVAILABLE for item in result.observations)


def test_solver_failure_never_produces_a_reconciled_state(train) -> None:
    result = reconcile(train, adapter=_FailingAdapter())

    assert result.status is ReconciliationStatus.FAILED
    assert RejectionReason.SOLVER_FAILED in result.abstention_reasons
    assert not [item for item in result.quantities if item.status is ReconciliationStatus.ESTIMATED]


def test_two_parameters_on_one_observation_are_confounded(train) -> None:
    power_only = filter_quantities(train, frozenset({"power"}))[:1]
    parameters = (
        pipe_resistance_parameter(("P",)),
        pump_efficiency_parameter(("PU",), bounds=ParameterBounds(0.8, 1.05)),
    )
    result = reconcile(power_only, parameters)

    assert result.status in {
        ReconciliationStatus.NON_IDENTIFIABLE,
        ReconciliationStatus.INSUFFICIENT_EVIDENCE,
    }
    assert all(item.estimated_value is None for item in result.parameter_estimates)
    assert result.identifiability is not None
    assert {
        "rank_deficient",
        "confounded_parameters",
        "insufficient_observations",
    } & {reason.value for reason in result.abstention_reasons}


def test_validation_does_not_influence_parameter_estimates(train, validation, complete) -> None:
    corrupted = tuple(
        replace(
            window,
            observations=tuple(
                replace(item, value=item.value + 1000.0)
                for item in window.observations
                if item.value is not None
            ),
        )
        for window in validation
    )
    corrupted_result = reconcile(train, validation_windows=corrupted)

    assert [item.estimated_value for item in corrupted_result.parameter_estimates] == [
        item.estimated_value for item in complete.parameter_estimates
    ]


def test_reconciliation_is_deterministic(train, validation, complete) -> None:
    again = reconcile(train, validation_windows=validation)
    assert again.to_dict() == complete.to_dict()


def test_dataset_reconciliation_excludes_the_test_split(dataset) -> None:
    result = reconcile_from_dataset(dataset)
    test_observations = {
        observation.observation_id
        for observation in dataset.observations
        if dataset.splits.scenarios[observation.scenario_id] is SplitName.TEST
    }

    assert test_observations
    assert not {item.observation_id for item in result.observations} & test_observations


def test_missing_withheld_validation_is_not_reconciled(train) -> None:
    result = reconcile(train)

    assert result.status is ReconciliationStatus.INSUFFICIENT_EVIDENCE
    assert RejectionReason.NO_VALIDATION_DATA in result.abstention_reasons
    assert result.validation is None


def test_failed_withheld_validation_is_not_reconciled(train, validation) -> None:
    corrupted = tuple(
        replace(
            window,
            observations=tuple(
                replace(item, value=item.value + 1000.0)
                for item in window.observations
                if item.value is not None
            ),
        )
        for window in validation
    )
    result = reconcile(train, validation_windows=corrupted)

    assert result.status is ReconciliationStatus.PHYSICALLY_INCONSISTENT
    assert RejectionReason.VALIDATION_FAILED in result.abstention_reasons
    assert result.validation is not None
    assert not result.validation.passed


def test_invalid_withheld_validation_is_not_reconciled(train, validation) -> None:
    broken = tuple(
        replace(
            window,
            observations=tuple(
                replace(item, element_type="junction", element_id="DOES-NOT-EXIST")
                for item in window.observations
            ),
        )
        for window in validation
    )
    result = reconcile(train, validation_windows=broken)

    assert result.status is ReconciliationStatus.INSUFFICIENT_EVIDENCE
    assert RejectionReason.NO_VALIDATION_DATA in result.abstention_reasons


def test_partial_invalid_withheld_validation_reports_excluded_count(train, validation) -> None:
    first = validation[0]
    broken_first = replace(
        first,
        observations=tuple(
            replace(item, element_type="junction", element_id="DOES-NOT-EXIST")
            for item in first.observations
        ),
    )
    result = reconcile(train, validation_windows=(broken_first, *validation[1:]))

    assert result.status is ReconciliationStatus.RECONCILED
    assert result.validation is not None
    assert result.validation.count > 0
    assert result.validation.excluded_count > 0
    assert any("excluded by policy" in warning for warning in result.warnings)


def test_invalid_declared_parameter_target_has_precise_reason(train, validation) -> None:
    parameters = (pipe_resistance_parameter(("DOES-NOT-EXIST",)),)
    result = reconcile(train, parameters, validation_windows=validation)

    assert result.status is ReconciliationStatus.INSUFFICIENT_EVIDENCE
    assert RejectionReason.PARAMETER_INELIGIBLE in result.abstention_reasons
    assert RejectionReason.INSUFFICIENT_OBSERVATIONS not in result.abstention_reasons


def test_post_fit_identifiability_is_recorded(complete) -> None:
    assert complete.post_fit_sensitivity is not None
    assert complete.post_fit_identifiability is not None
    assert complete.post_fit_identifiability.is_identifiable


def test_post_fit_identifiability_degradation_is_detected() -> None:
    parameter = CalibrationParameter(
        parameter_id="p1",
        kind=ParameterKind.PIPE_RESISTANCE_MULTIPLIER,
        physical_meaning="test resistance",
        unit="dimensionless",
        reference_value=1.0,
        bounds=ParameterBounds(0.5, 2.5),
        element_ids=("P",),
    )
    problem = CalibrationProblem(
        "P",
        (parameter,),
        (analytic_window("W", ("A", "B", "C")),),
    )

    class Quadratic:
        coefficients: ClassVar[dict[str, float]] = {"A": 1.0, "B": 0.3, "C": 0.1}

        def __init__(self, windows):
            self.windows = windows

        def evaluate(self, values):
            offset = (values["p1"] - 1.5) ** 2
            evaluations = []
            for window in self.windows:
                predictions = tuple(
                    (
                        item.observation_id,
                        10.0 + self.coefficients[item.observation_id] * offset,
                    )
                    for item in window.observations
                )
                evaluations.append(
                    ForwardEvaluation(
                        window.window_id,
                        predictions,
                        solver_status="analytic",
                    )
                )
            return ForwardBatch(tuple(sorted(values.items())), tuple(evaluations))

    forward = Quadratic(problem.calibration_windows)
    config = CalibrationConfig()
    pre = assess_observability(problem, config, forward=forward)
    post = assess_post_fit_identifiability(problem, {"p1": 1.5}, config, forward=forward)

    assert pre.status is ReconciliationStatus.VALID
    assert post.status is not ReconciliationStatus.VALID
    assert post.identifiability is not None
    assert not post.identifiability.is_identifiable
    assert post.reasons
