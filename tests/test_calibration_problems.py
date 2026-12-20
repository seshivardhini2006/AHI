"""WP04 problem construction: parameter applicability and eligibility evidence."""

from __future__ import annotations

import pytest

from ahi.calibration import (
    CalibrationObservation,
    CalibrationProblem,
    CalibrationWindow,
    ParameterBounds,
    ParameterKind,
    pipe_resistance_evidence,
    pipe_resistance_parameter,
    pump_efficiency_evidence,
    pump_efficiency_parameter,
)
from ahi.domain import DriveType, Network
from ahi.errors import ValidationError
from support import fx02_network, linear_efficiency, quadratic_curve, station_network


def _observation(
    window_id: str = "W1",
    quantity: str = "power",
    element_type: str = "pump",
    element_id: str = "PU",
    unit: str = "W",
) -> CalibrationObservation:
    return CalibrationObservation(
        observation_id=f"{window_id}-O-{quantity}-{element_type}-{element_id}",
        window_id=window_id,
        quantity=quantity,
        element_type=element_type,
        element_id=element_id,
        measured_value=1.0,
        unit=unit,
        scale=1.0,
    )


def _window(network: Network, **overrides: object) -> CalibrationWindow:
    return CalibrationWindow("W1", network, (_observation(**overrides),))


def _direct_network() -> Network:
    return fx02_network(efficiency_curve=linear_efficiency(), motor_efficiency=0.93)


def _station() -> Network:
    return station_network(
        curve_a=quadratic_curve(45.0, 7500.0),
        curve_b=quadratic_curve(45.0, 7500.0),
        efficiency_curve=linear_efficiency(max_flow_m3_s=0.1),
        motor_efficiency=0.93,
    )


def test_pump_efficiency_evidence_requires_explicit_boundaries() -> None:
    assert pump_efficiency_evidence((_window(_direct_network()),), ("PU",))[0]

    ok, evidence = pump_efficiency_evidence(
        (_window(fx02_network(motor_efficiency=0.93)),), ("PU",)
    )
    assert not ok and "efficiency curve" in evidence

    ok, evidence = pump_efficiency_evidence(
        (_window(fx02_network(efficiency_curve=linear_efficiency())),), ("PU",)
    )
    assert not ok and "motor efficiency" in evidence

    ok, evidence = pump_efficiency_evidence((_window(_direct_network()),), ("PX",))
    assert not ok and "do not exist" in evidence


def test_vfd_without_drive_efficiency_is_rejected_by_the_domain() -> None:
    with pytest.raises(ValidationError, match="drive_efficiency"):
        fx02_network(
            efficiency_curve=linear_efficiency(),
            motor_efficiency=0.93,
            drive_type=DriveType.VFD,
        )


def test_pump_efficiency_evidence_requires_pump_specific_power() -> None:
    pressure_only = _window(
        _direct_network(),
        quantity="pressure",
        element_type="junction",
        element_id="J",
        unit="m",
    )
    assert not pump_efficiency_evidence((pressure_only,), ("PU",))[0]

    network_power = _window(
        _direct_network(),
        quantity="power",
        element_type="network",
        element_id="FX02",
    )
    assert not pump_efficiency_evidence((network_power,), ("PU",))[0]

    other_pump = _window(
        _station(),
        quantity="power",
        element_type="pump",
        element_id="PB",
    )
    assert not pump_efficiency_evidence((other_pump,), ("PA",))[0]


def test_pipe_resistance_evidence_uses_declared_group() -> None:
    network = fx02_network()
    targeted = _window(
        network,
        quantity="flow",
        element_type="pipe",
        element_id="P",
        unit="m3/s",
    )
    ok, evidence = pipe_resistance_evidence((targeted,), ("P",))
    assert ok and "targeted pipes themselves" in evidence

    unrelated = _window(
        network,
        quantity="flow",
        element_type="pipe",
        element_id="OTHER",
        unit="m3/s",
    )
    ok, evidence = pipe_resistance_evidence((unrelated,), ("P",))
    assert not ok and "unrelated" in evidence

    ok, evidence = pipe_resistance_evidence((_window(network),), ("MISSING",))
    assert not ok and "do not exist" in evidence

    ok, evidence = pipe_resistance_evidence((_window(network),), ())
    assert not ok and "empty" in evidence


def test_problem_requires_targets_in_calibration_windows() -> None:
    parameter = pipe_resistance_parameter(("P",))
    with pytest.raises(ValidationError, match="absent from the calibration windows"):
        CalibrationProblem("P", (parameter,), (_window(_station()),))


def test_validation_only_target_cannot_be_fitted() -> None:
    calibration = CalibrationWindow(
        "CAL",
        _station(),
        (
            _observation(
                "CAL", quantity="pressure", element_type="junction", element_id="J", unit="m"
            ),
        ),
    )
    validation = CalibrationWindow(
        "VAL",
        fx02_network(),
        (_observation("VAL", quantity="head", element_type="pump", element_id="PU", unit="m"),),
    )
    parameter = pump_efficiency_parameter(("PU",), bounds=ParameterBounds(0.8, 1.05))

    with pytest.raises(ValidationError, match="absent from the calibration windows"):
        CalibrationProblem(
            "P",
            (parameter,),
            (calibration,),
            validation_windows=(validation,),
        )


def test_problem_rejects_efficiency_bound_above_curve_maximum() -> None:
    window = _window(fx02_network(efficiency_curve=linear_efficiency()))
    too_high = pump_efficiency_parameter(("PU",), bounds=ParameterBounds(0.8, 1.5))
    with pytest.raises(ValidationError, match=r"above 1\.0"):
        CalibrationProblem("P", (too_high,), (window,))

    valid = pump_efficiency_parameter(("PU",), bounds=ParameterBounds(0.8, 1.2))
    problem = CalibrationProblem("P", (valid,), (window,))
    assert problem.parameters[0].bounds.upper == 1.2


def test_only_two_parameter_kinds_exist() -> None:
    assert {kind.value for kind in ParameterKind} == {
        "pipe_resistance_multiplier",
        "pump_efficiency_multiplier",
    }
