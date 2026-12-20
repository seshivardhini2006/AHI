"""Bridge from WP03 observations and Stage 2 networks to WP04 calibration."""

from __future__ import annotations

from ahi.calibration import (
    CalibrationObservation,
    CalibrationParameter,
    CalibrationProblem,
    CalibrationWindow,
    ParameterBounds,
    pipe_resistance_parameter,
    pump_efficiency_evidence,
    pump_efficiency_parameter,
)
from ahi.domain import Junction
from ahi.errors import ValidationError
from ahi.reconciliation.observations import from_observation_record
from ahi.reconciliation.types import ReconciliationWindow, SparseObservation
from ahi.synthetic.dataset import SyntheticDataset
from ahi.synthetic.truth import build_network_for_point
from ahi.synthetic.types import SplitName

_FALLBACK_SCALE: dict[str, float] = {
    "pressure": 0.1,
    "head": 0.1,
    "flow": 1.0e-3,
    "power": 10.0,
    "head_loss": 1.0e-3,
}


class ParameterTargetError(ValidationError):
    """A declared parameter targets an element absent from calibration windows."""


def windows_from_dataset(
    dataset: SyntheticDataset,
    *,
    split: SplitName | None = None,
) -> tuple[ReconciliationWindow, ...]:
    """Build one window per scenario operating point, preserving all observations.

    ``split`` filters whole scenarios by WP03's group-level assignment; it never
    splits individual rows.
    """

    windows: list[ReconciliationWindow] = []
    for scenario in dataset.scenarios:
        if split is not None and dataset.splits.scenarios[scenario.scenario_id] is not split:
            continue
        for point in scenario.operating_points:
            window_id = f"{scenario.scenario_id}@{point.timestamp.isoformat()}"
            observations = tuple(
                from_observation_record(record)
                for record in dataset.observations
                if record.scenario_id == scenario.scenario_id
                and record.event_timestamp == point.timestamp
            )
            windows.append(
                ReconciliationWindow(
                    window_id=window_id,
                    network=build_network_for_point(scenario, point),
                    observations=observations,
                    scenario_id=scenario.scenario_id,
                    configuration_id=scenario.configuration_id,
                    timestamp=point.timestamp,
                    group_id=scenario.configuration_id,
                )
            )
    return tuple(windows)


def observation_scale(observation: SparseObservation) -> float:
    """Declared measurement scale, falling back to a documented quantity default."""

    if observation.noise_sigma > 0.0:
        return observation.noise_sigma
    return _FALLBACK_SCALE[observation.quantity]


def build_calibration_problem(
    windows: tuple[ReconciliationWindow, ...],
    usable: tuple[SparseObservation, ...],
    parameters: tuple[CalibrationParameter, ...],
    *,
    problem_id: str = "WP05-RECONCILIATION",
) -> CalibrationProblem:
    """Build the WP04 problem used for observability and bounded fitting."""

    window_by_observation = {
        observation.observation_id: window.window_id
        for window in windows
        for observation in window.observations
    }
    by_window: dict[str, list[SparseObservation]] = {}
    for observation in usable:
        window_id = window_by_observation.get(observation.observation_id)
        if window_id is None:
            raise ValidationError(
                f"Observation {observation.observation_id!r} does not belong to a window"
            )
        by_window.setdefault(window_id, []).append(observation)

    calibration_windows: list[CalibrationWindow] = []
    for window in windows:
        observations = by_window.get(window.window_id, [])
        if not observations:
            continue
        demand = sum(
            node.demand_m3_s for node in window.network.nodes if isinstance(node, Junction)
        )
        converted: list[CalibrationObservation] = []
        for item in observations:
            if item.value is None:
                continue
            converted.append(
                CalibrationObservation(
                    observation_id=item.observation_id,
                    window_id=window.window_id,
                    quantity=item.quantity,
                    element_type=item.element_type,
                    element_id=item.element_id,
                    measured_value=item.value,
                    unit=item.unit,
                    scale=observation_scale(item),
                    scenario_id=item.scenario_id,
                    configuration_id=item.configuration_id,
                    timestamp=item.event_timestamp,
                    provenance=item.provenance,
                    operating_demand_m3_s=demand,
                )
            )
        if not converted:
            continue
        calibration_windows.append(
            CalibrationWindow(
                window_id=window.window_id,
                network=window.network,
                observations=tuple(converted),
                scenario_id=window.scenario_id,
                configuration_id=window.configuration_id,
                timestamp=window.timestamp,
                group_id=window.group_id,
            )
        )
    if not calibration_windows:
        raise ValidationError("No usable observations remain for reconciliation")
    _validate_parameter_targets(tuple(calibration_windows), parameters)
    return CalibrationProblem(
        problem_id=problem_id,
        parameters=parameters,
        calibration_windows=tuple(calibration_windows),
    )


def _validate_parameter_targets(
    calibration_windows: tuple[CalibrationWindow, ...],
    parameters: tuple[CalibrationParameter, ...],
) -> None:
    """Reject declared targets that cannot exist in the fitted windows."""

    pipes = {pipe.id for window in calibration_windows for pipe in window.network.pipes}
    pumps = {pump.id for window in calibration_windows for pump in window.network.pumps}
    for parameter in parameters:
        if not parameter.eligible:
            continue
        available = pipes if parameter.element_type == "pipe" else pumps
        missing = sorted(
            element_id for element_id in parameter.element_ids if element_id not in available
        )
        if missing:
            raise ParameterTargetError(
                f"Parameter {parameter.parameter_id!r} targets "
                f"{parameter.element_type} elements {missing} that are absent from "
                "the calibration windows; validation-only targets cannot be fitted"
            )


def default_parameters(
    windows: tuple[ReconciliationWindow, ...],
    usable: tuple[SparseObservation, ...],
) -> tuple[CalibrationParameter, ...]:
    """Propose grouped resistance and, when supported, pump efficiency."""

    provisional = build_calibration_problem(windows, usable, (), problem_id="WP05-EVIDENCE")
    pipe_ids = tuple(sorted({pipe.id for window in windows for pipe in window.network.pipes}))
    pump_ids = tuple(sorted({pump.id for window in windows for pump in window.network.pumps}))

    parameters: list[CalibrationParameter] = []
    if pipe_ids:
        parameters.append(
            pipe_resistance_parameter(
                pipe_ids,
                evidence=(
                    f"Grouped resistance over {len(pipe_ids)} pipes with "
                    f"{provisional.observation_count} usable observations."
                ),
            )
        )
    if pump_ids:
        eligible, evidence = pump_efficiency_evidence(provisional.calibration_windows, pump_ids)
        maximum = max(
            (
                point.efficiency
                for window in windows
                for pump in window.network.pumps
                if pump.id in pump_ids and pump.efficiency_curve is not None
                for point in pump.efficiency_curve.points
            ),
            default=1.0,
        )
        upper = max(1.0, min(1.1, 0.999 / maximum)) if maximum > 0.0 else 1.1
        parameters.append(
            pump_efficiency_parameter(
                pump_ids,
                bounds=ParameterBounds(0.8, upper),
                eligible=eligible,
                evidence=evidence,
            )
        )
    return tuple(parameters)
