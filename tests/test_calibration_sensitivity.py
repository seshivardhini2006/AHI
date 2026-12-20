"""WP04 sensitivity: finite differences, SVD, rank, conditioning, confounding."""

from __future__ import annotations

import math

import pytest

from ahi.calibration import (
    CalibrationConfig,
    CalibrationParameter,
    CalibrationProblem,
    ForwardBatch,
    ForwardEvaluation,
    ForwardFailure,
    ParameterBounds,
    ParameterKind,
    ParameterScale,
    ParameterTransform,
    assess_identifiability,
    compute_sensitivity,
)
from calibration_support import FailingForward, LinearForward, analytic_window


def _parameter(parameter_id: str, bounds: tuple[float, float] = (0.5, 1.5)) -> CalibrationParameter:
    return CalibrationParameter(
        parameter_id=parameter_id,
        kind=ParameterKind.PIPE_RESISTANCE_MULTIPLIER,
        physical_meaning="test resistance",
        unit="dimensionless",
        reference_value=1.0,
        bounds=ParameterBounds(*bounds),
        element_ids=("P",),
    )


def _problem(
    parameters: tuple[CalibrationParameter, ...],
    observation_ids: tuple[str, ...] = ("A", "B"),
    demands: tuple[float, ...] | None = None,
) -> CalibrationProblem:
    return CalibrationProblem(
        "P",
        parameters,
        (analytic_window("W1", observation_ids, demands=demands),),
    )


def _forward(problem: CalibrationProblem, slopes: dict[str, dict[str, float]]) -> LinearForward:
    base = {
        observation.observation_id: 10.0
        for window in problem.calibration_windows
        for observation in window.observations
    }
    return LinearForward(problem.calibration_windows, base, slopes)


def test_jacobian_matches_hand_computed_matrix() -> None:
    problem = _problem((_parameter("p1"), _parameter("p2")))
    forward = _forward(
        problem,
        {
            "A": {"p1": 6.0},
            "B": {"p2": 8.0},
        },
    )
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)

    # Bounds [0.5, 1.5] map to u in [-1, 1], so dp/du = 0.5 and each
    # scaled-residual derivative is -0.5 * slope.
    assert result.jacobian[0][0] == pytest.approx(-3.0)
    assert result.jacobian[0][1] == pytest.approx(0.0, abs=1e-12)
    assert result.jacobian[1][0] == pytest.approx(0.0, abs=1e-12)
    assert result.jacobian[1][1] == pytest.approx(-4.0)
    assert result.singular_values[0] == pytest.approx(4.0)
    assert result.singular_values[1] == pytest.approx(3.0)
    assert result.numerical_rank == 2
    assert result.condition_number == pytest.approx(4.0 / 3.0)
    assert result.min_singular_value == pytest.approx(3.0)
    assert dict(result.parameter_sensitivities) == {
        "p1": pytest.approx(3.0),
        "p2": pytest.approx(4.0),
    }


def test_boundary_perturbation_is_one_sided_and_finite() -> None:
    problem = _problem((_parameter("p1", (0.5, 1.0)),), observation_ids=("A",))
    forward = _forward(problem, {"A": {"p1": 2.0}})
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)

    assert not result.failed_perturbations
    assert result.numerical_rank == 1
    assert result.jacobian
    assert all(abs(value) < float("inf") for row in result.jacobian for value in row)


def test_lower_bound_perturbation_is_one_sided_and_finite() -> None:
    problem = _problem((_parameter("p1", (1.0, 2.0)),), observation_ids=("A",))
    forward = _forward(problem, {"A": {"p1": 2.0}})
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)

    assert not result.failed_perturbations
    assert result.numerical_rank == 1
    # Bounds [1.0, 2.0] map to u in [-1, 1] with half-range 0.5.
    assert result.jacobian[0][0] == pytest.approx(-1.0, rel=1e-6)


def test_log_transform_sensitivity_matches_analytic_derivative() -> None:
    parameter = CalibrationParameter(
        parameter_id="p1",
        kind=ParameterKind.PIPE_RESISTANCE_MULTIPLIER,
        physical_meaning="test resistance",
        unit="dimensionless",
        reference_value=1.0,
        bounds=ParameterBounds(0.5, 4.0),
        scale=ParameterScale(ParameterTransform.LOG),
        element_ids=("P",),
    )
    problem = _problem((parameter,), observation_ids=("A",))
    forward = _forward(problem, {"A": {"p1": 2.0}})
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)

    expected = -2.0 * (math.log(4.0) - math.log(0.5)) / 2.0
    assert result.jacobian[0][0] == pytest.approx(expected, rel=1e-5)


def test_one_failed_perturbation_keeps_identity_and_column_mapping() -> None:
    problem = _problem((_parameter("p1"), _parameter("p2")), observation_ids=("A",))

    class OneFailing(LinearForward):
        def evaluate(self, values):
            if abs(values["p2"] - 1.0) > 1e-12:
                failure = ForwardFailure("W1", "injected", "injected")
                return ForwardBatch(
                    tuple(sorted(values.items())),
                    (ForwardEvaluation("W1", (), failure=failure),),
                )
            return super().evaluate(values)

    forward = OneFailing(
        problem.calibration_windows,
        {"A": 10.0},
        {"A": {"p1": 2.0, "p2": 3.0}},
    )
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)

    assert result.parameter_ids == ("p1", "p2")
    assert result.jacobian_parameter_ids == ("p1",)
    assert len(result.jacobian[0]) == 1
    assert dict(result.parameter_sensitivities)["p1"] is not None
    assert dict(result.parameter_sensitivities)["p2"] is None
    assert [failure.parameter_id for failure in result.failed_perturbations] == ["p2"]


def test_residual_failure_is_recorded_once() -> None:
    problem = _problem((_parameter("p1"),), observation_ids=("A",))
    forward = LinearForward(problem.calibration_windows, {"A": 10.0}, {"A": {"p1": 2.0}})
    original = forward.evaluate

    def evaluate(values):
        batch = original(values)
        if abs(values["p1"] - 1.0) > 1e-12:
            window = batch.evaluations[0]
            return ForwardBatch(
                batch.values,
                (
                    ForwardEvaluation(
                        window.window_id,
                        (("A", None),),
                        solver_status=window.solver_status,
                    ),
                ),
            )
        return batch

    forward.evaluate = evaluate  # type: ignore[method-assign]
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)

    assert len(result.failed_perturbations) == 1
    assert result.failed_perturbations[0].reason == "residual_invalid"
    assert dict(result.parameter_sensitivities)["p1"] is None


def test_failed_perturbation_is_not_zero_sensitivity() -> None:
    problem = _problem((_parameter("p1"),), observation_ids=("A",))
    base = {"A": 10.0}
    forward = FailingForward(problem.calibration_windows, base, {"A": {"p1": 2.0}})
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)

    assert result.failed_perturbations
    assert all(failure.parameter_id == "p1" for failure in result.failed_perturbations)
    assert result.numerical_rank == 0
    assert not result.jacobian
    # A failed evaluation keeps its identity with an explicit None; it is not
    # reported as a zero column.
    assert result.parameter_sensitivities == (("p1", None),)
    assert result.jacobian_parameter_ids == ()


def test_rank_deficiency_and_confounding_are_detected() -> None:
    problem = _problem((_parameter("p1"), _parameter("p2")))
    forward = _forward(
        problem,
        {
            "A": {"p1": 6.0, "p2": 3.0},
            "B": {"p1": 12.0, "p2": 6.0},
        },
    )
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)
    diagnostics = assess_identifiability(problem, result, CalibrationConfig())

    assert result.numerical_rank == 1
    assert result.confounding_pairs
    assert result.confounding_pairs[0].cosine == pytest.approx(1.0)
    assert "rank_deficient" in {reason.value for reason in diagnostics.reasons}
    assert "confounded_parameters" in {reason.value for reason in diagnostics.reasons}
    assert not diagnostics.is_identifiable


def test_poor_conditioning_and_low_singular_value_are_reported() -> None:
    problem = _problem((_parameter("p1"), _parameter("p2")))
    forward = _forward(problem, {"A": {"p1": 1.0}, "B": {"p2": 1.0e-8}})
    config = CalibrationConfig()
    result = compute_sensitivity(problem, config, forward=forward)
    diagnostics = assess_identifiability(problem, result, config)

    assert result.condition_number > config.max_condition_number
    assert result.min_singular_value < config.min_singular_value
    reasons = {reason.value for reason in diagnostics.reasons}
    assert "poor_conditioning" in reasons
    assert "insufficient_sensitivity" in reasons


def test_bias_confounding_is_detected() -> None:
    problem = _problem(
        (_parameter("p1"),),
        observation_ids=("A", "B", "C"),
    )
    forward = _forward(problem, {"A": {"p1": 5.0}, "B": {"p1": 5.0}, "C": {"p1": 5.0}})
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)
    diagnostics = assess_identifiability(problem, result, CalibrationConfig())

    assert dict(result.bias_confounding)["p1"] == pytest.approx(1.0)
    assert "confounded_with_sensor_bias" in {reason.value for reason in diagnostics.reasons}


def test_demand_confounding_is_detected() -> None:
    problem = _problem(
        (_parameter("p1"),),
        observation_ids=("A", "B", "C"),
        demands=(0.01, 0.02, 0.03),
    )
    forward = _forward(problem, {"A": {"p1": 0.01}, "B": {"p1": 0.02}, "C": {"p1": 0.03}})
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)
    diagnostics = assess_identifiability(problem, result, CalibrationConfig())

    assert dict(result.demand_confounding)["p1"] == pytest.approx(1.0)
    assert "confounded_with_demand" in {reason.value for reason in diagnostics.reasons}


def test_identifiability_degrades_at_the_fitted_point() -> None:
    problem = _problem((_parameter("p1", (0.5, 2.5)),), observation_ids=("A", "B", "C"))

    class Quadratic:
        def __init__(self, windows):
            self.windows = windows
            self.coefficients = {"A": 1.0, "B": 0.3, "C": 0.1}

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
    reference = compute_sensitivity(problem, config, forward=forward, center_values={"p1": 1.0})
    fitted = compute_sensitivity(problem, config, forward=forward, center_values={"p1": 1.5})
    pre = assess_identifiability(problem, reference, config)
    post = assess_identifiability(problem, fitted, config)

    assert pre.is_identifiable
    assert not post.is_identifiable
    assert post.numerical_rank == 0


def test_ineligible_parameter_yields_no_identifiable_problem() -> None:
    parameter = _parameter("p1")
    ineligible = CalibrationParameter(
        parameter_id=parameter.parameter_id,
        kind=parameter.kind,
        physical_meaning=parameter.physical_meaning,
        unit=parameter.unit,
        reference_value=parameter.reference_value,
        bounds=parameter.bounds,
        element_ids=parameter.element_ids,
        eligible=False,
        eligibility_evidence="no supporting observation",
    )
    problem = _problem((ineligible,), observation_ids=("A",))
    forward = _forward(problem, {"A": {"p1": 1.0}})
    result = compute_sensitivity(problem, CalibrationConfig(), forward=forward)
    diagnostics = assess_identifiability(problem, result, CalibrationConfig())

    assert result.parameter_ids == ()
    assert "no_eligible_parameters" in {reason.value for reason in diagnostics.reasons}
