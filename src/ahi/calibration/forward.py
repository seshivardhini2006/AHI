"""Forward-model evaluation for WP04.

The forward model applies an explicitly permitted parameter proposal to an
existing validated Stage 2 network, runs the existing EPANET adapter and
extracts the predicted quantities.  It never duplicates hydraulic equations
and never lets a WNTR object escape the simulation boundary.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Protocol

from ahi.calibration.types import (
    CalibrationObservation,
    CalibrationParameter,
    CalibrationWindow,
    ParameterKind,
)
from ahi.domain import (
    EfficiencyCurve,
    EfficiencyCurvePoint,
    Network,
    Pump,
)
from ahi.errors import SimulationError, ValidationError
from ahi.simulation import EpanetAdapter, SimulationResult


class HydraulicAdapter(Protocol):
    """Structural interface implemented by :class:`EpanetAdapter`."""

    def simulate(self, network: Network) -> SimulationResult:
        """Simulate one steady-state network."""


@dataclass(frozen=True, slots=True)
class ForwardFailure:
    """A preserved solver or validation failure for one window."""

    window_id: str
    code: str
    message: str
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ForwardEvaluation:
    """Predictions for one window under one parameter proposal."""

    window_id: str
    predictions: tuple[tuple[str, float | None], ...]
    failure: ForwardFailure | None = None
    solver_status: str = ""
    solver: str = ""

    def prediction_map(self) -> dict[str, float | None]:
        """Return observation id to predicted value."""

        return dict(self.predictions)


@dataclass(frozen=True, slots=True)
class ForwardBatch:
    """All window evaluations for one parameter proposal."""

    values: tuple[tuple[str, float], ...]
    evaluations: tuple[ForwardEvaluation, ...]

    @property
    def failures(self) -> tuple[ForwardFailure, ...]:
        """Failures recorded in this batch."""

        return tuple(
            evaluation.failure for evaluation in self.evaluations if evaluation.failure is not None
        )

    @property
    def failed(self) -> bool:
        """Whether any window failed."""

        return bool(self.failures)

    def predictions(self) -> dict[str, float | None]:
        """Flatten predictions across windows."""

        merged: dict[str, float | None] = {}
        for evaluation in self.evaluations:
            merged.update(evaluation.predictions)
        return merged


def validate_parameter_targets(parameters: tuple[CalibrationParameter, ...]) -> None:
    """Reject parameter groups that target the same physical element twice."""

    seen: dict[str, str] = {}
    for parameter in parameters:
        if not parameter.eligible:
            continue
        for element_id in parameter.element_ids:
            key = f"{parameter.element_type}:{element_id}"
            if key in seen:
                raise ValidationError(
                    f"Element {key!r} is targeted by both {seen[key]!r} and "
                    f"{parameter.parameter_id!r}; parameters must not overlap"
                )
            seen[key] = parameter.parameter_id


def apply_proposal(
    network: Network,
    parameters: tuple[CalibrationParameter, ...],
    values: Mapping[str, float],
) -> Network:
    """Return a copy of ``network`` with the parameter proposal applied.

    A pipe-resistance multiplier scales the major (length) and minor-loss
    resistance terms of the targeted pipes.  A pump-efficiency multiplier
    scales every efficiency point of the targeted pumps and must keep the curve
    within ``(0, 1]``.
    """

    pipe_multipliers: dict[str, float] = {}
    pump_multipliers: dict[str, float] = {}
    for parameter in parameters:
        if not parameter.eligible:
            continue
        if parameter.parameter_id not in values:
            raise ValidationError(
                f"Missing value for eligible parameter {parameter.parameter_id!r}"
            )
        value = values[parameter.parameter_id]
        if not parameter.bounds.contains(value):
            raise ValidationError(
                f"Parameter {parameter.parameter_id!r} value {value!r} is outside "
                f"[{parameter.bounds.lower}, {parameter.bounds.upper}]"
            )
        for element_id in parameter.element_ids:
            if parameter.kind is ParameterKind.PIPE_RESISTANCE_MULTIPLIER:
                if element_id in pipe_multipliers:
                    raise ValidationError(f"Duplicate pipe target {element_id!r}")
                pipe_multipliers[element_id] = value
            else:
                if element_id in pump_multipliers:
                    raise ValidationError(f"Duplicate pump target {element_id!r}")
                pump_multipliers[element_id] = value

    pipes = tuple(
        replace(
            pipe,
            length_m=pipe.length_m * pipe_multipliers[pipe.id],
            minor_loss_coefficient=(pipe.minor_loss_coefficient * pipe_multipliers[pipe.id]),
        )
        if pipe.id in pipe_multipliers
        else pipe
        for pipe in network.pipes
    )
    pumps: list[Pump] = []
    for pump in network.pumps:
        multiplier = pump_multipliers.get(pump.id)
        if multiplier is None:
            pumps.append(pump)
            continue
        if pump.efficiency_curve is None:
            raise ValidationError(
                f"Pump {pump.id!r} has no efficiency curve; an efficiency "
                "multiplier cannot be applied"
            )
        points = tuple(
            EfficiencyCurvePoint(point.flow_m3_s, point.efficiency * multiplier)
            for point in pump.efficiency_curve.points
        )
        if any(point.efficiency > 1.0 for point in points):
            raise ValidationError(
                f"Scaled efficiency for pump {pump.id!r} exceeds 1.0; "
                "the parameter bounds are incompatible with the curve"
            )
        pumps.append(replace(pump, efficiency_curve=EfficiencyCurve(points)))

    return Network(
        id=network.id,
        nodes=network.nodes,
        pipes=pipes,
        pumps=tuple(pumps),
        stations=network.stations,
    )


def extract_prediction(
    result: SimulationResult,
    observation: CalibrationObservation,
) -> float | None:
    """Extract one predicted quantity from an AHI-owned simulation result."""

    quantity = observation.quantity
    element_id = observation.element_id
    element_type = observation.element_type

    if quantity == "pressure":
        junction = result.junctions.get(element_id)
        return None if junction is None else junction.pressure_m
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
        if element_type == "junction":
            junction = result.junctions.get(element_id)
            return None if junction is None else junction.head_m
        return None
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
        if element_type == "junction":
            junction = result.junctions.get(element_id)
            return None if junction is None else junction.demand_m3_s
        return None
    return None


def network_revision(network: Network) -> str:
    """Return a deterministic content hash for audit references."""

    payload = repr((network.nodes, network.pipes, network.pumps, network.stations))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class ForwardModel:
    """Cached forward evaluator over a fixed set of calibration windows."""

    def __init__(
        self,
        windows: tuple[CalibrationWindow, ...],
        parameters: tuple[CalibrationParameter, ...],
        adapter: HydraulicAdapter | None = None,
    ) -> None:
        validate_parameter_targets(parameters)
        self._windows = windows
        self._parameters = parameters
        self._adapter = adapter or EpanetAdapter()
        self._cache: dict[tuple[tuple[str, float], ...], ForwardBatch] = {}

    @property
    def adapter(self) -> HydraulicAdapter:
        """The hydraulic adapter used for evaluations."""

        return self._adapter

    def evaluate(self, values: Mapping[str, float]) -> ForwardBatch:
        """Evaluate one proposal, reusing identical cached evaluations."""

        key = tuple(sorted(values.items()))
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        evaluations: list[ForwardEvaluation] = []
        for window in self._windows:
            try:
                network = apply_proposal(window.network, self._parameters, values)
                result = self._adapter.simulate(network)
            except ValidationError as exc:
                evaluations.append(
                    ForwardEvaluation(
                        window_id=window.window_id,
                        predictions=(),
                        failure=ForwardFailure(
                            window_id=window.window_id,
                            code=exc.code,
                            message=str(exc),
                        ),
                    )
                )
                continue
            except SimulationError as exc:
                evaluations.append(
                    ForwardEvaluation(
                        window_id=window.window_id,
                        predictions=(),
                        failure=ForwardFailure(
                            window_id=window.window_id,
                            code=exc.code,
                            message=str(exc),
                            warnings=exc.warnings,
                        ),
                    )
                )
                continue
            predictions = tuple(
                (observation.observation_id, extract_prediction(result, observation))
                for observation in window.observations
            )
            evaluations.append(
                ForwardEvaluation(
                    window_id=window.window_id,
                    predictions=predictions,
                    solver_status=result.provenance.value,
                    solver=f"{result.solver.solver_name} (EPANET {result.solver.epanet_version})",
                )
            )
        batch = ForwardBatch(key, tuple(evaluations))
        self._cache[key] = batch
        return batch
