"""Shared scientific fixtures for WP04 calibration tests.

The extraction helper here is intentionally independent of
``ahi.calibration.forward.extract_prediction`` so a defect cannot hide behind a
matching oracle.  Real-solver recovery cases use the existing Stage 2 adapter.
"""

from __future__ import annotations

import math
import random
from dataclasses import replace

from ahi.calibration import (
    CalibrationObservation,
    CalibrationParameter,
    CalibrationProblem,
    CalibrationWindow,
    ForwardBatch,
    ForwardEvaluation,
    ForwardFailure,
    ParameterKind,
    pipe_resistance_parameter,
)
from ahi.domain import (
    EfficiencyCurve,
    EfficiencyCurvePoint,
    Junction,
    Network,
)
from ahi.simulation import EpanetAdapter, SimulationResult
from ahi.synthetic import NetworkFamily, ScenarioConfig, build_configurations, build_scenarios
from ahi.synthetic.scenarios import Scenario
from ahi.synthetic.truth import build_network_for_point
from support import EPANET_VISCOSITY_M2_S, reference_head_loss

_UNITS = {
    "pressure": "m",
    "head": "m",
    "flow": "m3/s",
    "power": "W",
    "head_loss": "m",
}


def ramp_scenarios(
    *,
    family: NetworkFamily = NetworkFamily.SINGLE_PUMP,
    timestamps: int = 4,
    seed: int = 71,
) -> tuple[Scenario, ...]:
    """Return ramp-trajectory scenarios (varied operating conditions)."""

    config = ScenarioConfig(
        seed=seed,
        families=(family,),
        configurations_per_family=1,
        trajectories_per_configuration=2,
        timestamps_per_trajectory=timestamps,
    )
    scenarios = build_scenarios(config, build_configurations(config))
    selected = tuple(scenario for scenario in scenarios if scenario.trajectory_kind.value == "ramp")
    assert selected
    return selected


def independent_extract(
    result: SimulationResult,
    quantity: str,
    element_type: str,
    element_id: str,
) -> float | None:
    """Extract a predicted quantity without using the production extractor."""

    if quantity == "pressure":
        node = result.junctions.get(element_id)
        return None if node is None else node.pressure_m
    if quantity == "power":
        pump = result.pumps.get(element_id)
        return None if pump is None else pump.electrical_power_w
    if quantity == "head_loss":
        pipe = result.pipes.get(element_id)
        return None if pipe is None else pipe.head_loss_m
    if quantity == "head":
        if element_type == "pump":
            pump = result.pumps.get(element_id)
            return None if pump is None else pump.discharge_head_m
        if element_type == "reservoir":
            reservoir = result.reservoirs.get(element_id)
            return None if reservoir is None else reservoir.head_m
        junction = result.junctions.get(element_id)
        return None if junction is None else junction.head_m
    if quantity == "flow":
        if element_type == "pump":
            pump = result.pumps.get(element_id)
            return None if pump is None else pump.flow_m3_s
        if element_type == "pipe":
            pipe = result.pipes.get(element_id)
            return None if pipe is None else pipe.flow_m3_s
        if element_type == "reservoir":
            reservoir = result.reservoirs.get(element_id)
            return None if reservoir is None else reservoir.net_outflow_m3_s
        junction = result.junctions.get(element_id)
        return None if junction is None else junction.demand_m3_s
    return None


def independent_proposal(
    network: Network,
    parameter: CalibrationParameter,
    value: float,
) -> Network:
    """Apply a parameter proposal without using the production transform."""

    if parameter.kind is ParameterKind.PIPE_RESISTANCE_MULTIPLIER:
        pipes = tuple(
            replace(
                pipe,
                length_m=pipe.length_m * value,
                minor_loss_coefficient=pipe.minor_loss_coefficient * value,
            )
            if pipe.id in parameter.element_ids
            else pipe
            for pipe in network.pipes
        )
        pumps = network.pumps
    else:
        pipes = network.pipes
        pumps = tuple(
            replace(
                pump,
                efficiency_curve=EfficiencyCurve(
                    tuple(
                        EfficiencyCurvePoint(point.flow_m3_s, point.efficiency * value)
                        for point in pump.efficiency_curve.points
                    )
                ),
            )
            if pump.id in parameter.element_ids and pump.efficiency_curve is not None
            else pump
            for pump in network.pumps
        )
    return Network(
        id=network.id,
        nodes=network.nodes,
        pipes=pipes,
        pumps=pumps,
        stations=network.stations,
    )


def make_recovery_problem(
    parameters: tuple[CalibrationParameter, ...],
    true_values: dict[str, float],
    quantity_specs: tuple[tuple[str, str, str, float], ...],
    *,
    family: NetworkFamily = NetworkFamily.SINGLE_PUMP,
    calibration_windows: int = 1,
    validation_windows: int = 1,
    noise_fraction: float = 0.0,
    noise_seed: int = 5,
    timestamps: int = 4,
) -> CalibrationProblem:
    """Build a problem whose measurements come from a known true parameter set.

    Reference windows carry the unmodified network; the true parameter is used
    only to generate the synthetic measurements.  The true network is built by
    ``independent_proposal`` rather than the production ``apply_proposal``.
    """

    scenarios = ramp_scenarios(family=family, timestamps=timestamps)
    scenario = scenarios[0]
    rng = random.Random(noise_seed)
    windows: list[CalibrationWindow] = []
    for point in scenario.operating_points:
        reference_network = build_network_for_point(scenario, point)
        truth_network = reference_network
        for parameter in parameters:
            truth_network = independent_proposal(
                truth_network, parameter, true_values[parameter.parameter_id]
            )
        truth_result = EpanetAdapter().simulate(truth_network)
        window_id = f"{scenario.scenario_id}@{point.timestamp.isoformat()}"
        observations: list[CalibrationObservation] = []
        for quantity, element_type, element_id, scale in quantity_specs:
            value = independent_extract(truth_result, quantity, element_type, element_id)
            if value is None:
                continue
            measured = value + (
                rng.gauss(0.0, 1.0) * noise_fraction * scale if noise_fraction else 0.0
            )
            observations.append(
                CalibrationObservation(
                    observation_id=f"{window_id}-{quantity}-{element_id}-{len(observations)}",
                    window_id=window_id,
                    quantity=quantity,
                    element_type=element_type,
                    element_id=element_id,
                    measured_value=measured,
                    unit=_UNITS[quantity],
                    scale=scale,
                    scenario_id=scenario.scenario_id,
                    configuration_id=scenario.configuration_id,
                    timestamp=point.timestamp,
                    provenance="synthetic_truth_plus_noise",
                    operating_demand_m3_s=point.demand_m3_s,
                )
            )
        assert observations
        windows.append(
            CalibrationWindow(
                window_id=window_id,
                network=reference_network,
                observations=tuple(observations),
                scenario_id=scenario.scenario_id,
                configuration_id=scenario.configuration_id,
                timestamp=point.timestamp,
                group_id=scenario.configuration_id,
            )
        )
    assert calibration_windows >= 1
    assert len(windows) >= calibration_windows + validation_windows
    return CalibrationProblem(
        problem_id="WP04-RECOVERY",
        parameters=parameters,
        calibration_windows=tuple(windows[:calibration_windows]),
        validation_windows=tuple(
            windows[calibration_windows : calibration_windows + validation_windows]
        ),
    )


def _with_demand(network: Network, demand_m3_s: float) -> Network:
    return Network(
        id=network.id,
        nodes=tuple(
            replace(node, demand_m3_s=demand_m3_s)
            if isinstance(node, Junction) and node.demand_m3_s > 0.0
            else node
            for node in network.nodes
        ),
        pipes=network.pipes,
        pumps=network.pumps,
        stations=network.stations,
    )


def make_mismatch_problem(
    *,
    friction_mismatch: bool = False,
    demand_error: float = 0.0,
    pressure_bias_m: float = 0.0,
    include_flow: bool = True,
    pipe_id: str = "P",
) -> CalibrationProblem:
    """Generate measurements with a controlled model mismatch.

    - ``friction_mismatch``: measurements use an independent Colebrook-White
      pipe loss while calibration uses EPANET's Swamee-Jain formulation.
    - ``demand_error``: measurements come from a different demand than the
      reference windows.
    - ``pressure_bias_m``: constant sensor bias added only to observations.
    """

    scenario = ramp_scenarios(timestamps=4)[0]
    parameter = pipe_resistance_parameter((pipe_id,))
    windows: list[CalibrationWindow] = []
    for point in scenario.operating_points:
        reference = build_network_for_point(scenario, point)
        true_demand = point.demand_m3_s * (1.0 + demand_error)
        true_network = _with_demand(reference, true_demand) if demand_error else reference
        truth = EpanetAdapter().simulate(true_network)
        pressure = truth.junctions["J"].pressure_m
        if friction_mismatch:
            pipe = next(item for item in reference.pipes if item.id == pipe_id)
            loss = reference_head_loss(
                truth.pipes[pipe_id].flow_m3_s,
                length_m=pipe.length_m,
                diameter_m=pipe.diameter_m,
                roughness_m=pipe.roughness_m,
                minor_loss_coefficient=pipe.minor_loss_coefficient,
                viscosity_m2_s=EPANET_VISCOSITY_M2_S,
            ).total_loss_m
            pressure = truth.junctions["D"].head_m - loss
        pressure += pressure_bias_m

        window_id = f"{scenario.scenario_id}@{point.timestamp.isoformat()}"
        observations = [
            CalibrationObservation(
                observation_id=f"{window_id}-pressure",
                window_id=window_id,
                quantity="pressure",
                element_type="junction",
                element_id="J",
                measured_value=pressure,
                unit="m",
                scale=0.25,
                scenario_id=scenario.scenario_id,
                configuration_id=scenario.configuration_id,
                timestamp=point.timestamp,
                provenance="synthetic_mismatch_experiment",
                operating_demand_m3_s=point.demand_m3_s,
            )
        ]
        if include_flow:
            observations.append(
                CalibrationObservation(
                    observation_id=f"{window_id}-flow",
                    window_id=window_id,
                    quantity="flow",
                    element_type="pump",
                    element_id="PU",
                    measured_value=truth.pumps["PU"].flow_m3_s,
                    unit="m3/s",
                    scale=4.0e-4,
                    scenario_id=scenario.scenario_id,
                    configuration_id=scenario.configuration_id,
                    timestamp=point.timestamp,
                    provenance="synthetic_mismatch_experiment",
                    operating_demand_m3_s=point.demand_m3_s,
                )
            )
        windows.append(
            CalibrationWindow(
                window_id=window_id,
                network=reference,
                observations=tuple(observations),
                scenario_id=scenario.scenario_id,
                configuration_id=scenario.configuration_id,
                timestamp=point.timestamp,
                group_id=scenario.configuration_id,
            )
        )
    return CalibrationProblem(
        problem_id="WP04-MISMATCH",
        parameters=(parameter,),
        calibration_windows=tuple(windows[:2]),
        validation_windows=tuple(windows[2:]),
    )


def dummy_network() -> Network:
    """A valid Stage 2 network for windows that use an analytic forward model."""

    scenario = ramp_scenarios(timestamps=2)[0]
    return build_network_for_point(scenario, scenario.operating_points[0])


def analytic_window(
    window_id: str,
    observation_ids: tuple[str, ...],
    *,
    demands: tuple[float, ...] | None = None,
    measured_values: tuple[float, ...] | None = None,
    scale: float = 1.0,
) -> CalibrationWindow:
    """A window with unit-scale observations and no solver dependency."""

    network = dummy_network()
    observations = tuple(
        CalibrationObservation(
            observation_id=observation_id,
            window_id=window_id,
            quantity="pressure",
            element_type="junction",
            element_id="J",
            measured_value=(10.0 if measured_values is None else measured_values[index]),
            unit="m",
            scale=scale,
            operating_demand_m3_s=(None if demands is None else demands[index % len(demands)]),
        )
        for index, observation_id in enumerate(observation_ids)
    )
    return CalibrationWindow(
        window_id=window_id,
        network=network,
        observations=observations,
    )


class LinearForward:
    """Analytic duck-typed forward model: ``sim = base + slope * (value - 1)``."""

    def __init__(
        self,
        windows: tuple[CalibrationWindow, ...],
        base: dict[str, float],
        slopes: dict[str, dict[str, float]],
    ) -> None:
        self.windows = windows
        self.base = base
        self.slopes = slopes

    def evaluate(self, values: dict[str, float]) -> ForwardBatch:
        evaluations: list[ForwardEvaluation] = []
        for window in self.windows:
            predictions = []
            for observation in window.observations:
                simulated = self.base[observation.observation_id] + sum(
                    self.slopes.get(observation.observation_id, {}).get(parameter_id, 0.0)
                    * (value - 1.0)
                    for parameter_id, value in values.items()
                )
                predictions.append((observation.observation_id, simulated))
            evaluations.append(
                ForwardEvaluation(
                    window_id=window.window_id,
                    predictions=tuple(predictions),
                    solver_status="analytic",
                )
            )
        return ForwardBatch(tuple(sorted(values.items())), tuple(evaluations))


class FailingForward(LinearForward):
    """Analytic forward model that fails for any non-reference proposal."""

    def evaluate(self, values: dict[str, float]) -> ForwardBatch:
        if any(abs(value - 1.0) > 1.0e-12 for value in values.values()):
            failure = ForwardFailure("analytic", "injected_solver_failure", "injected")
            return ForwardBatch(
                tuple(sorted(values.items())),
                (
                    ForwardEvaluation(
                        window_id="analytic",
                        predictions=(),
                        failure=failure,
                    ),
                ),
            )
        return super().evaluate(values)


def finite_or_none(value: float | None) -> bool:
    """Return whether a value is None or finite."""

    return value is None or math.isfinite(value)
