"""WP04 scientific integration: real-solver recovery, rejection and validation."""

from __future__ import annotations

from dataclasses import replace

import pytest

from ahi.calibration import (
    CalibrationConfig,
    CalibrationStatus,
    ParameterBounds,
    RejectionReason,
    calibrate,
    calibrate_from_dataset,
    pipe_resistance_parameter,
    problem_from_dataset,
    pump_efficiency_evidence,
    pump_efficiency_parameter,
)
from ahi.domain import Network, PumpState
from ahi.errors import SimulationError
from ahi.synthetic import (
    GeneratorConfig,
    NetworkFamily,
    ObservationConfig,
    ScenarioConfig,
    SplitConfig,
    SplitName,
    build_dataset,
)
from calibration_support import make_mismatch_problem, make_recovery_problem

RESISTANCE_QUANTITIES = (
    ("pressure", "junction", "J", 0.25),
    ("flow", "pipe", "P", 4.0e-4),
    ("head_loss", "pipe", "P", 0.02),
)
EFFICIENCY_QUANTITIES = (
    ("power", "pump", "PU", 80.0),
    ("flow", "pump", "PU", 4.0e-4),
    ("head", "pump", "PU", 0.15),
)


class _AlwaysFailingAdapter:
    def simulate(self, network):
        raise SimulationError("injected baseline failure", code="injected_failure")


def _resistance_problem(
    *,
    true_value: float = 1.25,
    bounds: tuple[float, float] = (0.5, 2.0),
    noise_fraction: float = 0.0,
):
    return make_recovery_problem(
        (pipe_resistance_parameter(("P",), bounds=ParameterBounds(*bounds)),),
        {"pipe_resistance": true_value},
        RESISTANCE_QUANTITIES,
        noise_fraction=noise_fraction,
    )


@pytest.fixture(scope="module")
def resistance_problem():
    return _resistance_problem()


@pytest.fixture(scope="module")
def resistance_result(resistance_problem):
    return calibrate(
        resistance_problem,
        CalibrationConfig(),
        true_parameter_values={"pipe_resistance": 1.25},
    )


def test_resistance_multiplier_is_recovered_with_withheld_validation(
    resistance_result,
) -> None:
    assert resistance_result.status is CalibrationStatus.ACCEPTED
    assert resistance_result.parameters[0].estimated_value == pytest.approx(1.25, rel=0.05)
    assert resistance_result.validation is not None
    assert resistance_result.validation.passed
    assert dict(resistance_result.validation.parameter_recovery)["pipe_resistance"] <= 0.05
    assert resistance_result.numerical_rank == 1
    assert resistance_result.singular_values
    assert resistance_result.solver is not None and "EPANET" in resistance_result.solver
    assert dict(resistance_result.dependency_versions)["scipy"]
    assert resistance_result.observation_ids
    assert resistance_result.network_revisions


def test_efficiency_multiplier_is_recovered() -> None:
    parameter = pump_efficiency_parameter(("PU",), bounds=ParameterBounds(0.8, 1.15))
    problem = make_recovery_problem(
        (parameter,),
        {"pump_efficiency": 1.1},
        EFFICIENCY_QUANTITIES,
    )
    result = calibrate(
        problem,
        CalibrationConfig(),
        true_parameter_values={"pump_efficiency": 1.1},
    )

    assert result.status is CalibrationStatus.ACCEPTED
    assert result.parameters[0].estimated_value == pytest.approx(1.1, rel=0.05)


def test_noise_present_is_handled_honestly() -> None:
    problem = _resistance_problem(noise_fraction=0.1)
    result = calibrate(
        problem,
        CalibrationConfig(),
        true_parameter_values={"pipe_resistance": 1.25},
    )

    assert result.status in {CalibrationStatus.ACCEPTED, CalibrationStatus.REJECTED}
    assert result.parameters[0].estimated_value is not None
    if result.status is CalibrationStatus.ACCEPTED:
        assert dict(result.validation.parameter_recovery)["pipe_resistance"] <= 0.05
    else:
        assert result.rejection_reasons


def test_rank_deficient_efficiency_is_rejected_as_insufficient_evidence() -> None:
    parameter = pump_efficiency_parameter(("PU",), bounds=ParameterBounds(0.8, 1.15))
    problem = make_recovery_problem(
        (parameter,),
        {"pump_efficiency": 1.1},
        (("pressure", "junction", "J", 0.25),),
    )
    result = calibrate(problem)

    assert result.status is CalibrationStatus.INSUFFICIENT_EVIDENCE
    assert RejectionReason.RANK_DEFICIENT in result.rejection_reasons
    assert all(entry.estimated_value is None for entry in result.parameters)


def test_insufficient_measurements_make_efficiency_ineligible() -> None:
    windows_problem = make_recovery_problem(
        (pump_efficiency_parameter(("PU",), bounds=ParameterBounds(0.8, 1.15)),),
        {"pump_efficiency": 1.1},
        (("pressure", "junction", "J", 0.25),),
    )
    eligible, evidence = pump_efficiency_evidence(windows_problem.calibration_windows, ("PU",))
    assert eligible is False
    assert "power" in evidence

    ineligible = pump_efficiency_parameter(
        ("PU",),
        bounds=ParameterBounds(0.8, 1.15),
        eligible=False,
        evidence=evidence,
    )
    problem = make_recovery_problem(
        (ineligible,),
        {"pump_efficiency": 1.1},
        (("pressure", "junction", "J", 0.25),),
    )
    result = calibrate(problem)

    assert result.status is CalibrationStatus.INSUFFICIENT_EVIDENCE
    assert RejectionReason.NO_ELIGIBLE_PARAMETERS in result.rejection_reasons
    assert RejectionReason.PARAMETER_INELIGIBLE in result.rejection_reasons


def test_confounded_parameters_are_not_estimated() -> None:
    problem = make_recovery_problem(
        (
            pipe_resistance_parameter(("P",)),
            pump_efficiency_parameter(("PU",), bounds=ParameterBounds(0.8, 1.15)),
        ),
        {"pipe_resistance": 1.1, "pump_efficiency": 1.1},
        (("power", "pump", "PU", 80.0),),
    )
    result = calibrate(problem)

    assert result.status is CalibrationStatus.INSUFFICIENT_EVIDENCE
    reasons = set(result.rejection_reasons)
    assert (
        RejectionReason.CONFOUNDED_PARAMETERS in reasons
        or RejectionReason.RANK_DEFICIENT in reasons
    )
    assert all(entry.estimated_value is None for entry in result.parameters)


def test_bound_driven_solution_is_rejected() -> None:
    wide = pipe_resistance_parameter(("P",), bounds=ParameterBounds(0.5, 2.0))
    problem = make_recovery_problem(
        (wide,),
        {"pipe_resistance": 1.6},
        RESISTANCE_QUANTITIES,
    )
    tight = pipe_resistance_parameter(("P",), bounds=ParameterBounds(0.85, 1.15))
    problem = replace(problem, parameters=(tight,))
    result = calibrate(problem)

    assert result.status in {
        CalibrationStatus.REJECTED,
        CalibrationStatus.INSUFFICIENT_EVIDENCE,
    }
    assert RejectionReason.BOUND_ACTIVE in result.rejection_reasons
    assert result.parameters[0].at_bound
    assert result.bound_active == ("pipe_resistance",)


def test_forward_solver_failure_is_failed_not_fabricated() -> None:
    problem = _resistance_problem()
    result = calibrate(problem, adapter=_AlwaysFailingAdapter())

    assert result.status is CalibrationStatus.FAILED
    assert RejectionReason.SOLVER_FAILED in result.rejection_reasons
    assert all(entry.estimated_value is None for entry in result.parameters)


def test_validation_observations_do_not_influence_fitting(resistance_problem) -> None:
    base = calibrate(resistance_problem, CalibrationConfig())
    corrupted_windows = tuple(
        replace(
            window,
            observations=tuple(
                replace(observation, measured_value=observation.measured_value + 1000.0)
                for observation in window.observations
            ),
        )
        for window in resistance_problem.validation_windows
    )
    corrupted = calibrate(
        replace(resistance_problem, validation_windows=corrupted_windows),
        CalibrationConfig(),
    )

    assert base.status is CalibrationStatus.ACCEPTED
    assert base.parameters[0].estimated_value == pytest.approx(
        corrupted.parameters[0].estimated_value
    )
    assert base.validation is not None and corrupted.validation is not None
    assert base.validation.validation_scaled_rms != corrupted.validation.validation_scaled_rms


def test_calibration_is_deterministic(resistance_problem) -> None:
    first = calibrate(resistance_problem, CalibrationConfig())
    second = calibrate(resistance_problem, CalibrationConfig())
    assert first.to_dict() == second.to_dict()


def test_problem_from_dataset_uses_group_splits_and_excludes_test() -> None:
    config = GeneratorConfig(
        scenarios=ScenarioConfig(
            seed=7,
            families=(NetworkFamily.PARALLEL_IDENTICAL,),
            configurations_per_family=3,
            trajectories_per_configuration=1,
            timestamps_per_trajectory=2,
        ),
        observations=ObservationConfig(
            seed=11,
            dropout_probability=0.0,
            outage_probability=0.0,
            delay_probability=0.0,
        ),
        splits=SplitConfig(seed=13),
    )
    dataset = build_dataset(config)
    problem = problem_from_dataset(
        dataset,
        (pipe_resistance_parameter(("PD",)),),
        problem_id="WP03-SPLIT",
    )

    by_split = {
        split: {
            scenario_id for scenario_id, value in dataset.splits.scenarios.items() if value is split
        }
        for split in SplitName
    }
    calibration_scenarios = {window.scenario_id for window in problem.calibration_windows}
    validation_scenarios = {window.scenario_id for window in problem.validation_windows}

    assert calibration_scenarios
    assert validation_scenarios
    assert calibration_scenarios <= by_split[SplitName.TRAIN]
    assert validation_scenarios <= by_split[SplitName.VALIDATION]
    assert not (calibration_scenarios | validation_scenarios) & by_split[SplitName.TEST]
    assert dict(problem.metadata)["test_split_used"] == "false"


def test_no_validation_windows_is_not_accepted() -> None:
    problem = make_recovery_problem(
        (pipe_resistance_parameter(("P",), bounds=ParameterBounds(0.5, 2.0)),),
        {"pipe_resistance": 1.25},
        RESISTANCE_QUANTITIES,
        validation_windows=0,
    )
    result = calibrate(problem)

    assert result.status is CalibrationStatus.INSUFFICIENT_EVIDENCE
    assert RejectionReason.NO_VALIDATION_DATA in result.rejection_reasons
    assert any("validation" in warning for warning in result.warnings)


def test_validation_without_valid_observations_is_not_accepted(resistance_problem) -> None:
    broken = tuple(
        replace(
            window,
            observations=tuple(
                replace(observation, element_type="junction", element_id="NOPE")
                for observation in window.observations
            ),
        )
        for window in resistance_problem.validation_windows
    )
    result = calibrate(replace(resistance_problem, validation_windows=broken))

    assert result.status is CalibrationStatus.INSUFFICIENT_EVIDENCE
    assert RejectionReason.NO_VALIDATION_DATA in result.rejection_reasons


def test_invalid_validation_window_is_not_accepted(resistance_problem) -> None:
    window = resistance_problem.validation_windows[0]
    stopped = replace(window.network.pumps[0], state=PumpState.STOPPED)
    network = Network(
        id=window.network.id,
        nodes=window.network.nodes,
        pipes=window.network.pipes,
        pumps=(stopped,),
        stations=window.network.stations,
    )
    result = calibrate(
        replace(resistance_problem, validation_windows=(replace(window, network=network),))
    )

    assert result.status is CalibrationStatus.INSUFFICIENT_EVIDENCE
    assert RejectionReason.NO_VALIDATION_DATA in result.rejection_reasons


def test_post_fit_diagnostics_are_preserved(resistance_result) -> None:
    assert resistance_result.sensitivity is not None
    assert resistance_result.identifiability is not None
    assert resistance_result.post_fit_sensitivity is not None
    assert resistance_result.post_fit_identifiability is not None
    assert resistance_result.identifiability.is_identifiable
    assert resistance_result.post_fit_identifiability.is_identifiable


def test_calibrate_from_dataset_runs_and_excludes_test() -> None:
    config = GeneratorConfig(
        scenarios=ScenarioConfig(
            seed=7,
            families=(NetworkFamily.PARALLEL_IDENTICAL,),
            configurations_per_family=3,
            trajectories_per_configuration=1,
            timestamps_per_trajectory=3,
        ),
        observations=ObservationConfig(
            seed=11,
            dropout_probability=0.0,
            outage_probability=0.0,
            delay_probability=0.0,
        ),
        splits=SplitConfig(seed=13),
    )
    dataset = build_dataset(config)
    result = calibrate_from_dataset(
        dataset,
        (pipe_resistance_parameter(("PD",)),),
        problem_id="WP04-FROM-DATASET",
    )

    assert result.problem_id == "WP04-FROM-DATASET"
    test_observations = {
        observation.observation_id
        for observation in dataset.observations
        if dataset.splits.scenarios[observation.scenario_id] is SplitName.TEST
    }
    assert test_observations
    assert not set(result.observation_ids) & test_observations


def test_friction_model_mismatch_is_close_but_conservatively_rejected() -> None:
    problem = make_mismatch_problem(friction_mismatch=True)
    result = calibrate(
        problem,
        CalibrationConfig(),
        true_parameter_values={"pipe_resistance": 1.0},
    )

    # Measurements use Colebrook-White; calibration uses EPANET Swamee-Jain.
    assert result.status is CalibrationStatus.REJECTED
    assert RejectionReason.VALIDATION_FAILED in result.rejection_reasons
    assert result.validation is not None
    assert dict(result.validation.parameter_recovery)["pipe_resistance"] <= 0.05


def test_demand_model_error_is_not_accepted() -> None:
    problem = make_mismatch_problem(demand_error=0.1)
    result = calibrate(
        problem,
        CalibrationConfig(),
        true_parameter_values={"pipe_resistance": 1.0},
    )

    assert result.status is not CalibrationStatus.ACCEPTED
    reasons = set(result.rejection_reasons)
    assert reasons & {
        RejectionReason.RESIDUAL_TOO_LARGE,
        RejectionReason.VALIDATION_FAILED,
        RejectionReason.PARAMETER_NOT_RECOVERED,
    }
    if result.validation is not None and result.validation.parameter_recovery:
        assert dict(result.validation.parameter_recovery)["pipe_resistance"] > 0.05


def test_pressure_bias_shifts_estimate_and_is_rejected() -> None:
    unbiased = calibrate(make_mismatch_problem(include_flow=True))
    biased = calibrate(make_mismatch_problem(include_flow=True, pressure_bias_m=1.0))

    assert biased.status is CalibrationStatus.REJECTED
    assert biased.parameters[0].estimated_value is not None
    assert unbiased.parameters[0].estimated_value is not None
    assert abs(biased.parameters[0].estimated_value - unbiased.parameters[0].estimated_value) > 0.05
    assert biased.sensitivity is not None
    assert dict(biased.sensitivity.bias_confounding)


def test_pressure_only_bias_direction_is_diagnosed() -> None:
    result = calibrate(make_mismatch_problem(include_flow=False, pressure_bias_m=1.0))

    assert result.status is CalibrationStatus.INSUFFICIENT_EVIDENCE
    assert result.parameters[0].estimated_value is None
    assert result.sensitivity is not None
    assert dict(result.sensitivity.bias_confounding)["pipe_resistance"] > 0.95
    assert RejectionReason.CONFOUNDED_WITH_SENSOR_BIAS in result.rejection_reasons


def test_imperfect_coverage_with_mismatch_is_not_estimated() -> None:
    result = calibrate(make_mismatch_problem(friction_mismatch=True, include_flow=False))

    assert result.status is CalibrationStatus.INSUFFICIENT_EVIDENCE
    assert all(parameter.estimated_value is None for parameter in result.parameters)
    assert RejectionReason.CONFOUNDED_WITH_SENSOR_BIAS in result.rejection_reasons
