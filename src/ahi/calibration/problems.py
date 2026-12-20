"""Construction of WP04 calibration problems from WP03 synthetic datasets.

This module adapts existing Stage 2 networks and WP03 observations into the
calibration contracts.  It does not change WP03 behaviour, schemas or splits.
"""

from __future__ import annotations

from ahi.calibration.forward import network_revision
from ahi.calibration.types import (
    CalibrationError,
    CalibrationObservation,
    CalibrationParameter,
    CalibrationProblem,
    CalibrationWindow,
    ParameterBounds,
    ParameterKind,
    ParameterScale,
    ParameterTransform,
)
from ahi.domain import DriveType
from ahi.errors import ValidationError
from ahi.synthetic.dataset import SyntheticDataset
from ahi.synthetic.truth import build_network_for_point
from ahi.synthetic.types import SplitName

_DEFAULT_SCALE: dict[str, float] = {
    "pressure": 0.1,
    "head": 0.1,
    "flow": 1.0e-3,
    "power": 10.0,
    "head_loss": 1.0e-3,
}

_DEFAULT_PIPE_RESISTANCE_BOUNDS = ParameterBounds(0.5, 2.0)
_DEFAULT_PUMP_EFFICIENCY_BOUNDS = ParameterBounds(0.8, 1.1)


def pipe_resistance_parameter(
    pipe_ids: tuple[str, ...],
    *,
    parameter_id: str = "pipe_resistance",
    reference_value: float = 1.0,
    bounds: ParameterBounds = _DEFAULT_PIPE_RESISTANCE_BOUNDS,
    eligible: bool = True,
    evidence: str = "",
) -> CalibrationParameter:
    """Create a grouped pipe-resistance multiplier parameter."""

    return CalibrationParameter(
        parameter_id=parameter_id,
        kind=ParameterKind.PIPE_RESISTANCE_MULTIPLIER,
        physical_meaning=(
            "Multiplier on the major (length) and minor-loss resistance terms "
            "of the grouped pipes; a proxy for grouped hydraulic resistance, "
            "not a claim about as-built pipe length."
        ),
        unit="dimensionless",
        reference_value=reference_value,
        bounds=bounds,
        scale=ParameterScale(ParameterTransform.LINEAR),
        element_type="pipe",
        element_ids=pipe_ids,
        eligible=eligible,
        eligibility_evidence=evidence,
    )


def pump_efficiency_parameter(
    pump_ids: tuple[str, ...],
    *,
    parameter_id: str = "pump_efficiency",
    reference_value: float = 1.0,
    bounds: ParameterBounds = _DEFAULT_PUMP_EFFICIENCY_BOUNDS,
    eligible: bool = True,
    evidence: str = "",
) -> CalibrationParameter:
    """Create a grouped pump-efficiency multiplier parameter."""

    return CalibrationParameter(
        parameter_id=parameter_id,
        kind=ParameterKind.PUMP_EFFICIENCY_MULTIPLIER,
        physical_meaning=(
            "Multiplier on the supplied pump efficiency curve; only meaningful "
            "when flow, head and power observations support it."
        ),
        unit="dimensionless",
        reference_value=reference_value,
        bounds=bounds,
        scale=ParameterScale(ParameterTransform.LINEAR),
        element_type="pump",
        element_ids=pump_ids,
        eligible=eligible,
        eligibility_evidence=evidence,
    )


def pump_efficiency_evidence(
    windows: tuple[CalibrationWindow, ...],
    pump_ids: tuple[str, ...],
) -> tuple[bool, str]:
    """Return eligibility and evidence for a pump-efficiency multiplier.

    Only pump-specific electrical-power observations count.  Station or
    network totals are never treated as individual pump power.
    """

    if not pump_ids:
        return False, "The pump group is empty."
    existing: set[str] = set()
    for window in windows:
        for pump in window.network.pumps:
            if pump.id not in pump_ids:
                continue
            existing.add(pump.id)
            if pump.efficiency_curve is None:
                return False, f"Pump {pump.id!r} has no efficiency curve."
            if pump.motor_efficiency is None:
                return False, f"Pump {pump.id!r} has no explicit motor efficiency."
            if pump.drive_type is DriveType.VFD and pump.drive_efficiency is None:
                return False, (
                    f"Pump {pump.id!r} is VFD-driven but has no explicit drive efficiency."
                )
    missing = sorted(set(pump_ids) - existing)
    if missing:
        return False, (f"Targeted pumps do not exist in the calibration windows: {missing}.")

    power = [
        observation
        for window in windows
        for observation in window.observations
        if observation.quantity == "power"
        and observation.element_type == "pump"
        and observation.element_id in pump_ids
    ]
    if not power:
        return False, (
            "No pump-specific electrical-power observations target the grouped "
            "pumps; pump efficiency is not identifiable from pressure/flow alone, "
            "and station totals are not individual pump power."
        )
    covered = {observation.element_id for observation in power}
    uncovered = sorted(set(pump_ids) - covered)
    if uncovered:
        return False, (
            f"No pump-specific electrical-power observations exist for pumps {uncovered}."
        )
    return True, (
        f"{len(power)} pump-specific electrical-power observations target "
        f"{sorted(pump_ids)}, whose efficiency curves, motor efficiencies and "
        "drive boundaries are explicit."
    )


def pipe_resistance_evidence(
    windows: tuple[CalibrationWindow, ...],
    pipe_ids: tuple[str, ...],
) -> tuple[bool, str]:
    """Return eligibility and evidence for a grouped pipe-resistance multiplier."""

    if not pipe_ids:
        return False, "The pipe group is empty."
    existing = {pipe.id for window in windows for pipe in window.network.pipes}
    missing = sorted(set(pipe_ids) - existing)
    if missing:
        return False, (f"Targeted pipes do not exist in the calibration windows: {missing}.")

    supporting: list[CalibrationObservation] = []
    targeted: list[CalibrationObservation] = []
    for window in windows:
        for observation in window.observations:
            if observation.element_type == "pipe" and observation.element_id not in pipe_ids:
                continue
            supporting.append(observation)
            if observation.element_type == "pipe" and observation.element_id in pipe_ids:
                targeted.append(observation)
    if not supporting:
        return False, (
            f"No calibration observations support the declared pipe group "
            f"{sorted(pipe_ids)}; unrelated pipe observations are ignored."
        )
    return True, (
        f"{len(supporting)} calibration observations support {sorted(pipe_ids)} "
        f"({len(targeted)} on the targeted pipes themselves)."
    )


def _observation_scale(record_scale: float, quantity: str) -> float:
    if record_scale > 0.0:
        return record_scale
    return _DEFAULT_SCALE[quantity]


def windows_from_dataset(
    dataset: SyntheticDataset,
    *,
    scale_overrides: dict[str, float] | None = None,
) -> tuple[CalibrationWindow, ...]:
    """Build one calibration window per simulated timestamp with good observations."""

    overrides = scale_overrides or {}
    points = {
        (scenario.scenario_id, point.timestamp): point
        for scenario in dataset.scenarios
        for point in scenario.operating_points
    }
    by_scenario_time: dict[tuple[str, object], list[CalibrationObservation]] = {}
    for record in dataset.observations:
        if record.quality != "good" or record.value is None:
            continue
        point = points.get((record.scenario_id, record.event_timestamp))
        if point is None:
            continue
        window_id = f"{record.scenario_id}@{record.event_timestamp.isoformat()}"
        observation = CalibrationObservation(
            observation_id=record.observation_id,
            window_id=window_id,
            quantity=record.quantity,
            element_type=record.element_type,
            element_id=record.element_id,
            measured_value=record.value,
            unit=record.unit,
            scale=overrides.get(
                record.sensor_id, _observation_scale(record.noise_sigma, record.quantity)
            ),
            scenario_id=record.scenario_id,
            configuration_id=record.configuration_id,
            timestamp=record.event_timestamp,
            provenance=f"{record.source}:{record.sensor_id}",
            operating_demand_m3_s=point.demand_m3_s,
        )
        by_scenario_time.setdefault((record.scenario_id, record.event_timestamp), []).append(
            observation
        )

    windows: list[CalibrationWindow] = []
    for scenario in dataset.scenarios:
        for point in scenario.operating_points:
            observations = by_scenario_time.get((scenario.scenario_id, point.timestamp))
            if not observations:
                continue
            windows.append(
                CalibrationWindow(
                    window_id=f"{scenario.scenario_id}@{point.timestamp.isoformat()}",
                    network=build_network_for_point(scenario, point),
                    observations=tuple(observations),
                    scenario_id=scenario.scenario_id,
                    configuration_id=scenario.configuration_id,
                    timestamp=point.timestamp,
                    group_id=scenario.configuration_id,
                )
            )
    return tuple(windows)


def problem_from_dataset(
    dataset: SyntheticDataset,
    parameters: tuple[CalibrationParameter, ...],
    *,
    problem_id: str = "WP04-PROBLEM",
    calibration_split: SplitName = SplitName.TRAIN,
    validation_split: SplitName = SplitName.VALIDATION,
    scale_overrides: dict[str, float] | None = None,
) -> CalibrationProblem:
    """Build a calibration problem using WP03 group-level splits.

    Test-split windows are excluded entirely: they are never used for fitting
    or validation.
    """

    windows = windows_from_dataset(dataset, scale_overrides=scale_overrides)
    calibration: list[CalibrationWindow] = []
    validation: list[CalibrationWindow] = []
    for window in windows:
        if window.scenario_id is None:
            raise CalibrationError(f"Window {window.window_id!r} has no scenario id")
        split = dataset.splits.scenarios[window.scenario_id]
        if split is calibration_split:
            calibration.append(window)
        elif split is validation_split:
            validation.append(window)
    if not calibration:
        raise ValidationError(
            f"No windows in the {calibration_split.value!r} split; cannot calibrate"
        )
    _validate_targets_exist(parameters, tuple(calibration))
    return CalibrationProblem(
        problem_id=problem_id,
        parameters=parameters,
        calibration_windows=tuple(calibration),
        validation_windows=tuple(validation),
        metadata=(
            ("source", "WP03 synthetic dataset"),
            ("calibration_split", calibration_split.value),
            ("validation_split", validation_split.value),
            ("test_split_used", "false"),
        ),
    )


def _validate_targets_exist(
    parameters: tuple[CalibrationParameter, ...],
    windows: tuple[CalibrationWindow, ...],
) -> None:
    pipes: set[str] = set()
    pumps: set[str] = set()
    for window in windows:
        pipes.update(pipe.id for pipe in window.network.pipes)
        pumps.update(pump.id for pump in window.network.pumps)
    for parameter in parameters:
        available: set[str] = pipes if parameter.element_type == "pipe" else pumps
        missing = [
            element_id for element_id in parameter.element_ids if element_id not in available
        ]
        if missing:
            raise ValidationError(
                f"Parameter {parameter.parameter_id!r} targets unknown "
                f"{parameter.element_type} elements {missing}"
            )


def network_revision_map(
    windows: tuple[CalibrationWindow, ...],
) -> tuple[tuple[str, str], ...]:
    """Return window ID to network revision references."""

    return tuple((window.window_id, network_revision(window.network)) for window in windows)
