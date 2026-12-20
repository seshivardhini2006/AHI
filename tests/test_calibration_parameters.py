"""WP04 contract validation: parameters, scaling, observations and results."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from ahi.calibration import (
    CalibrationConfig,
    CalibrationObservation,
    CalibrationParameter,
    CalibrationProblem,
    CalibrationResult,
    CalibrationStatus,
    CalibrationWindow,
    OptimizationDiagnostics,
    ParameterBounds,
    ParameterEstimate,
    ParameterKind,
    ParameterScale,
    ParameterTransform,
    RejectionReason,
    ValidationMetrics,
    denormalize_parameter,
    normalize_parameter,
)
from ahi.errors import ValidationError
from calibration_support import analytic_window


def _parameter(**overrides: object) -> CalibrationParameter:
    values: dict[str, object] = {
        "parameter_id": "resistance",
        "kind": ParameterKind.PIPE_RESISTANCE_MULTIPLIER,
        "physical_meaning": "grouped pipe resistance",
        "unit": "dimensionless",
        "reference_value": 1.0,
        "bounds": ParameterBounds(0.5, 2.0),
        "element_type": "pipe",
        "element_ids": ("P",),
    }
    values.update(overrides)
    return CalibrationParameter(**values)  # type: ignore[arg-type]


def _optimization(*, success: bool = True) -> OptimizationDiagnostics:
    return OptimizationDiagnostics(
        success=success,
        status_code=1,
        message="ok",
        nfev=3,
        cost=0.0,
        optimality=0.0,
        active_mask=(0,),
        converged=success,
    )


def _result(**overrides: object) -> CalibrationResult:
    values: dict[str, object] = {
        "problem_id": "P",
        "status": CalibrationStatus.ACCEPTED,
        "parameters": (
            ParameterEstimate(
                parameter_id="resistance",
                kind="pipe_resistance_multiplier",
                unit="dimensionless",
                reference_value=1.0,
                estimated_value=1.1,
                lower_bound=0.5,
                upper_bound=2.0,
                at_bound=False,
                normalized_value=0.2,
            ),
        ),
        "sensitivity": None,
        "identifiability": None,
        "singular_values": (1.0,),
        "numerical_rank": 1,
        "condition_number": 1.0,
        "residual_statistics": None,
        "optimization": _optimization(),
        "bound_active": (),
        "validation": ValidationMetrics(
            calibration_count=3,
            validation_count=3,
            calibration_scaled_rms=0.1,
            validation_scaled_rms=0.1,
            validation_max_abs=0.2,
            rms_ratio=1.0,
            passed=True,
        ),
        "observation_ids": ("O1",),
        "network_revisions": ("abc",),
        "solver": "WNTR EpanetSimulator (EPANET 2.2.0)",
        "dependency_versions": (("python", "3.12"),),
    }
    values.update(overrides)
    return CalibrationResult(**values)  # type: ignore[arg-type]


def test_parameter_bounds_reject_invalid_ranges() -> None:
    with pytest.raises(ValidationError):
        ParameterBounds(1.0, 1.0)
    with pytest.raises(ValidationError):
        ParameterBounds(2.0, 1.0)
    with pytest.raises(ValidationError):
        ParameterBounds(math.nan, 1.0)
    with pytest.raises(ValidationError):
        ParameterBounds(0.0, math.inf)


def test_parameter_scaling_round_trips_and_maps_bounds() -> None:
    cases = (
        (ParameterTransform.LINEAR, ParameterBounds(0.5, 2.0)),
        (ParameterTransform.LOG, ParameterBounds(0.5, 4.0)),
    )
    for transform, bounds in cases:
        scale = ParameterScale(transform)
        assert normalize_parameter(bounds.lower, bounds, scale) == pytest.approx(-1.0)
        assert normalize_parameter(bounds.upper, bounds, scale) == pytest.approx(1.0)
        for value in (bounds.lower, 1.0, bounds.upper):
            normalized = normalize_parameter(value, bounds, scale)
            assert -1.0 <= normalized <= 1.0
            assert denormalize_parameter(normalized, bounds, scale) == pytest.approx(value)


def test_log_scaling_rejects_non_positive_bounds() -> None:
    with pytest.raises(ValidationError, match="positive"):
        ParameterScale(ParameterTransform.LOG).validate(ParameterBounds(-1.0, 2.0))


def test_parameter_requires_valid_metadata_and_reference() -> None:
    assert _parameter().eligible
    with pytest.raises(ValidationError, match="outside bounds"):
        _parameter(reference_value=3.0)
    with pytest.raises(ValidationError, match="unit"):
        _parameter(unit="")
    with pytest.raises(ValidationError, match="element id"):
        _parameter(element_ids=())
    with pytest.raises(ValidationError, match="unique"):
        _parameter(element_ids=("P", "P"))
    with pytest.raises(ValidationError, match="element_type"):
        _parameter(element_type="valve")
    with pytest.raises(ValidationError, match="parameter_id"):
        _parameter(parameter_id="")


def test_observation_rejects_invalid_quantity_unit_or_scale() -> None:
    valid = CalibrationObservation(
        observation_id="O1",
        window_id="W1",
        quantity="pressure",
        element_type="junction",
        element_id="J",
        measured_value=10.0,
        unit="m",
        scale=0.1,
    )
    assert valid.scale == 0.1
    with pytest.raises(ValidationError, match="Unsupported"):
        CalibrationObservation(
            observation_id="O1",
            window_id="W1",
            quantity="temperature",
            element_type="junction",
            element_id="J",
            measured_value=10.0,
            unit="m",
            scale=0.1,
        )
    with pytest.raises(ValidationError, match="finite"):
        CalibrationObservation(
            observation_id="O1",
            window_id="W1",
            quantity="pressure",
            element_type="junction",
            element_id="J",
            measured_value=math.nan,
            unit="m",
            scale=0.1,
        )
    with pytest.raises(ValidationError, match="scale"):
        CalibrationObservation(
            observation_id="O1",
            window_id="W1",
            quantity="pressure",
            element_type="junction",
            element_id="J",
            measured_value=10.0,
            unit="m",
            scale=0.0,
        )
    with pytest.raises(ValidationError, match="unit"):
        CalibrationObservation(
            observation_id="O1",
            window_id="W1",
            quantity="pressure",
            element_type="junction",
            element_id="J",
            measured_value=10.0,
            unit="",
            scale=0.1,
        )


def test_window_rejects_mismatched_or_duplicate_observations() -> None:
    with pytest.raises(ValidationError, match="no observations"):
        CalibrationWindow("W1", analytic_window("W1", ("A",)).network, ())
    window = analytic_window("W1", ("A",))
    with pytest.raises(ValidationError, match="duplicate"):
        CalibrationWindow(
            window.window_id, window.network, (window.observations[0], window.observations[0])
        )
    foreign = analytic_window("W2", ("B",)).observations[0]
    with pytest.raises(ValidationError, match="belongs to"):
        CalibrationWindow("W1", window.network, (foreign,))


def test_problem_rejects_duplicate_ids_and_split_overlap() -> None:
    parameter = _parameter()
    window = analytic_window("W1", ("A",))
    with pytest.raises(ValidationError, match="unique"):
        CalibrationProblem("P", (parameter, parameter), (window,))
    with pytest.raises(ValidationError, match="calibration window"):
        CalibrationProblem("P", (parameter,), ())
    with pytest.raises(ValidationError, match="unique across"):
        CalibrationProblem(
            "P",
            (parameter,),
            (window,),
            validation_windows=(window,),
        )
    repeated = replace(window.observations[0], window_id="W2")
    validation_window = CalibrationWindow("W2", window.network, (repeated,))
    with pytest.raises(ValidationError, match="disjoint"):
        CalibrationProblem(
            "P",
            (parameter,),
            (window,),
            validation_windows=(validation_window,),
        )


def test_calibration_config_rejects_invalid_settings() -> None:
    for overrides in (
        {"sensitivity_step": 0.0},
        {"min_singular_value": -1.0},
        {"loss": "bogus"},
        {"max_nfev": 0},
        {"confounding_cosine_threshold": 0.0},
        {"optimizer_diff_step": 0.0},
        {"min_observations_per_parameter": 0},
    ):
        with pytest.raises(ValidationError):
            CalibrationConfig(**overrides)  # type: ignore[arg-type]


def test_result_contract_rejects_inconsistent_status() -> None:
    assert _result().to_dict()["uncertainty_interval"] is None
    with pytest.raises(ValidationError, match="rejection reasons"):
        _result(rejection_reasons=(RejectionReason.RANK_DEFICIENT,))
    with pytest.raises(ValidationError, match="successful optimization"):
        _result(optimization=_optimization(success=False))
    with pytest.raises(ValidationError, match="withheld validation"):
        _result(
            validation=ValidationMetrics(
                calibration_count=1,
                validation_count=1,
                calibration_scaled_rms=1.0,
                validation_scaled_rms=10.0,
                validation_max_abs=10.0,
                rms_ratio=10.0,
                passed=False,
            )
        )
    with pytest.raises(ValidationError, match="withheld validation"):
        _result(validation=None)
    with pytest.raises(ValidationError, match="withheld validation"):
        _result(
            validation=ValidationMetrics(
                calibration_count=1,
                validation_count=0,
                calibration_scaled_rms=0.0,
                validation_scaled_rms=None,
                validation_max_abs=None,
                rms_ratio=None,
                passed=True,
            )
        )
    with pytest.raises(ValidationError, match="rejection reason"):
        _result(status=CalibrationStatus.REJECTED)
    rejected = _result(
        status=CalibrationStatus.REJECTED,
        rejection_reasons=(RejectionReason.BOUND_ACTIVE,),
    )
    assert rejected.to_dict()["status"] == "rejected"
