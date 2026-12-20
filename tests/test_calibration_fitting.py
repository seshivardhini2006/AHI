"""WP04 robust fitting: bounded least squares, bound detection and failures."""

from __future__ import annotations

import pytest

from ahi.calibration import (
    CalibrationConfig,
    CalibrationParameter,
    CalibrationProblem,
    ParameterBounds,
    ParameterKind,
    bound_active_ids,
    fit_parameters,
)
from calibration_support import FailingForward, LinearForward, analytic_window


def _parameter(
    bounds: tuple[float, float] = (0.5, 2.0),
) -> CalibrationParameter:
    return CalibrationParameter(
        parameter_id="p1",
        kind=ParameterKind.PIPE_RESISTANCE_MULTIPLIER,
        physical_meaning="test resistance",
        unit="dimensionless",
        reference_value=1.0,
        bounds=ParameterBounds(*bounds),
        element_ids=("P",),
    )


def _problem(
    measured: tuple[float, ...],
    *,
    parameter: CalibrationParameter | None = None,
) -> CalibrationProblem:
    window = analytic_window(
        "W1",
        tuple(f"O{index}" for index in range(len(measured))),
        measured_values=measured,
    )
    return CalibrationProblem("P", (parameter or _parameter(),), (window,))


def _forward(problem: CalibrationProblem, slope: float = 5.0) -> LinearForward:
    observation_ids = [
        observation.observation_id
        for window in problem.calibration_windows
        for observation in window.observations
    ]
    return LinearForward(
        problem.calibration_windows,
        {observation_id: 10.0 for observation_id in observation_ids},
        {observation_id: {"p1": slope} for observation_id in observation_ids},
    )


def test_fit_recovers_linear_parameter() -> None:
    problem = _problem((12.0,))
    outcome = fit_parameters(
        problem, (problem.parameters[0],), CalibrationConfig(), forward=_forward(problem)
    )

    assert outcome.success
    assert dict(outcome.values)["p1"] == pytest.approx(1.4, rel=1e-6)
    assert outcome.residual is not None
    assert outcome.residual.statistics().rms == pytest.approx(0.0, abs=1e-6)


def test_robust_loss_resists_a_single_outlier() -> None:
    problem = _problem((12.0, 12.0, 12.0, 12.0, 100.0))
    outcome = fit_parameters(
        problem, (problem.parameters[0],), CalibrationConfig(), forward=_forward(problem)
    )

    assert outcome.success
    estimate = dict(outcome.values)["p1"]
    # A plain least-squares estimate would be driven to the upper bound.
    assert 1.2 < estimate < 1.9


def test_bound_active_solution_is_detected() -> None:
    problem = _problem((100.0,))
    outcome = fit_parameters(
        problem, (problem.parameters[0],), CalibrationConfig(), forward=_forward(problem)
    )

    assert outcome.success
    assert dict(outcome.values)["p1"] == pytest.approx(2.0)
    active = bound_active_ids(
        (problem.parameters[0],),
        outcome.normalized,
        outcome.active_mask,
        CalibrationConfig().bound_tolerance,
    )
    assert active == ("p1",)
    assert any(mask != 0 for mask in outcome.active_mask)


def test_failed_forward_aborts_fit_without_fabricated_estimate() -> None:
    problem = _problem((12.0,))
    observation_id = problem.calibration_windows[0].observations[0].observation_id
    forward = FailingForward(
        problem.calibration_windows,
        {observation_id: 10.0},
        {observation_id: {"p1": 5.0}},
    )
    outcome = fit_parameters(
        problem, (problem.parameters[0],), CalibrationConfig(), forward=forward
    )

    assert not outcome.success
    assert outcome.values == ()
    assert "injected_solver_failure" in outcome.message


def test_unavailable_prediction_aborts_fit() -> None:
    problem = _problem((12.0,))
    observation_id = problem.calibration_windows[0].observations[0].observation_id
    forward = LinearForward(problem.calibration_windows, {observation_id: 10.0}, {})
    original = forward.evaluate

    def evaluate(values: dict[str, float]):
        batch = original(values)
        window = batch.evaluations[0]
        return type(batch)(
            batch.values,
            (
                type(window)(
                    window_id=window.window_id,
                    predictions=((observation_id, None),),
                    solver_status=window.solver_status,
                ),
            ),
        )

    forward.evaluate = evaluate  # type: ignore[method-assign]
    outcome = fit_parameters(
        problem, (problem.parameters[0],), CalibrationConfig(), forward=forward
    )

    assert not outcome.success
    assert "Invalid residual" in outcome.message


def test_fit_is_deterministic() -> None:
    problem = _problem((12.0, 12.5))
    first = fit_parameters(
        problem, (problem.parameters[0],), CalibrationConfig(), forward=_forward(problem)
    )
    second = fit_parameters(
        problem, (problem.parameters[0],), CalibrationConfig(), forward=_forward(problem)
    )
    assert first.values == second.values
    assert first.normalized == second.normalized
    assert first.status_code == second.status_code


def test_no_parameters_is_a_failed_fit() -> None:
    problem = _problem((12.0,))
    outcome = fit_parameters(problem, (), CalibrationConfig(), forward=_forward(problem))
    assert not outcome.success
    assert outcome.values == ()


def test_optimizer_termination_is_recorded() -> None:
    problem = _problem((12.0, 12.5))
    outcome = fit_parameters(
        problem, (problem.parameters[0],), CalibrationConfig(), forward=_forward(problem)
    )

    assert outcome.success
    assert outcome.status_code in {1, 2, 3, 4}
    assert outcome.message
    assert outcome.optimality is not None


def test_max_nfev_exhaustion_is_reported() -> None:
    problem = _problem((12.0, 12.5, 11.0))
    outcome = fit_parameters(
        problem,
        (problem.parameters[0],),
        CalibrationConfig(max_nfev=1),
        forward=_forward(problem),
    )

    assert not outcome.success
    assert outcome.status_code == 0
    assert outcome.message
