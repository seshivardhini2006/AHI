"""Normalized bounded finite-difference sensitivity analysis for WP04.

Parameters are perturbed in bounded normalized coordinates ``u in [-1, 1]``
(linear or log transform).  Outputs are dimensionless scaled residuals, so the
Jacobian is a scaled sensitivity matrix.  Central differences are used when
both sides are inside the bounds, otherwise a one-sided difference is used.
Failed solver evaluations are reported explicitly and are never treated as
zero sensitivity.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ahi.calibration.forward import ForwardFailure, ForwardModel, HydraulicAdapter
from ahi.calibration.residuals import build_residuals
from ahi.calibration.types import CalibrationConfig, CalibrationError, CalibrationProblem
from ahi.errors import ValidationError

_METHOD = (
    "central finite difference in bounded normalized coordinates "
    "(one-sided at bounds); scaled residual outputs"
)


@dataclass(frozen=True, slots=True)
class ConfoundingPair:
    """Two parameter directions with a high absolute cosine similarity."""

    parameter_a: str
    parameter_b: str
    cosine: float

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "parameter_a": self.parameter_a,
            "parameter_b": self.parameter_b,
            "cosine": self.cosine,
        }


@dataclass(frozen=True, slots=True)
class FailedPerturbation:
    """A finite-difference evaluation that could not produce a sensitivity."""

    parameter_id: str
    direction: str
    step: float
    reason: str
    message: str

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "parameter_id": self.parameter_id,
            "direction": self.direction,
            "step": self.step,
            "reason": self.reason,
            "message": self.message,
        }


@dataclass(frozen=True, slots=True)
class SensitivityResult:
    """Scaled Jacobian plus its numerical identifiability diagnostics."""

    parameter_ids: tuple[str, ...]
    observation_ids: tuple[str, ...]
    jacobian: tuple[tuple[float, ...], ...]
    jacobian_parameter_ids: tuple[str, ...]
    singular_values: tuple[float, ...]
    numerical_rank: int
    rank_tolerance: float
    condition_number: float
    min_singular_value: float
    max_singular_value: float
    parameter_sensitivities: tuple[tuple[str, float | None], ...]
    confounding_pairs: tuple[ConfoundingPair, ...]
    max_parameter_cosine: float
    bias_confounding: tuple[tuple[str, float], ...]
    demand_confounding: tuple[tuple[str, float], ...]
    failed_perturbations: tuple[FailedPerturbation, ...]
    excluded_observations: tuple[tuple[str, str], ...]
    baseline_failure: ForwardFailure | None
    method: str = _METHOD
    step: float = 0.0

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "parameter_ids": list(self.parameter_ids),
            "observation_ids": list(self.observation_ids),
            "jacobian": [list(row) for row in self.jacobian],
            "jacobian_parameter_ids": list(self.jacobian_parameter_ids),
            "singular_values": list(self.singular_values),
            "numerical_rank": self.numerical_rank,
            "rank_tolerance": self.rank_tolerance,
            "condition_number": self.condition_number,
            "min_singular_value": self.min_singular_value,
            "max_singular_value": self.max_singular_value,
            "parameter_sensitivities": dict(self.parameter_sensitivities),
            "confounding_pairs": [pair.to_dict() for pair in self.confounding_pairs],
            "max_parameter_cosine": self.max_parameter_cosine,
            "bias_confounding": dict(self.bias_confounding),
            "demand_confounding": dict(self.demand_confounding),
            "failed_perturbations": [failure.to_dict() for failure in self.failed_perturbations],
            "excluded_observations": dict(self.excluded_observations),
            "baseline_failure": (
                None
                if self.baseline_failure is None
                else {
                    "window_id": self.baseline_failure.window_id,
                    "code": self.baseline_failure.code,
                    "message": self.baseline_failure.message,
                }
            ),
            "method": self.method,
            "step": self.step,
        }


def _empty(
    *,
    parameter_ids: tuple[str, ...],
    observation_ids: tuple[str, ...],
    failed: tuple[FailedPerturbation, ...],
    excluded: tuple[tuple[str, str], ...],
    baseline_failure: ForwardFailure | None,
    step: float,
) -> SensitivityResult:
    return SensitivityResult(
        parameter_ids=parameter_ids,
        observation_ids=observation_ids,
        jacobian=(),
        jacobian_parameter_ids=(),
        singular_values=(),
        numerical_rank=0,
        rank_tolerance=0.0,
        condition_number=math.inf,
        min_singular_value=0.0,
        max_singular_value=0.0,
        parameter_sensitivities=tuple((parameter_id, None) for parameter_id in parameter_ids),
        confounding_pairs=(),
        max_parameter_cosine=0.0,
        bias_confounding=(),
        demand_confounding=(),
        failed_perturbations=failed,
        excluded_observations=excluded,
        baseline_failure=baseline_failure,
        step=step,
    )


def _unit(vector: NDArray[np.float64]) -> NDArray[np.float64] | None:
    norm = float(np.linalg.norm(vector))
    if norm <= 0.0:
        return None
    return vector / norm


def compute_sensitivity(
    problem: CalibrationProblem,
    config: CalibrationConfig,
    *,
    adapter: HydraulicAdapter | None = None,
    forward: ForwardModel | None = None,
    center_values: Mapping[str, float] | None = None,
) -> SensitivityResult:
    """Compute the normalized finite-difference Jacobian and diagnostics.

    ``center_values`` defaults to each parameter's reference value; the
    post-fit audit passes the estimated values instead.
    """

    parameters = problem.eligible_parameters
    parameter_ids = tuple(parameter.parameter_id for parameter in parameters)
    step = config.sensitivity_step
    model = forward or ForwardModel(problem.calibration_windows, parameters, adapter)
    centers = dict(center_values or {})

    base_values = {
        parameter.parameter_id: centers.get(parameter.parameter_id, parameter.reference_value)
        for parameter in parameters
    }
    for parameter in parameters:
        value = base_values[parameter.parameter_id]
        if not parameter.bounds.contains(value):
            raise ValidationError(
                f"Center value {value!r} for parameter {parameter.parameter_id!r} "
                f"is outside [{parameter.bounds.lower}, {parameter.bounds.upper}]"
            )
    base_batch = model.evaluate(base_values)
    if base_batch.failed:
        return _empty(
            parameter_ids=parameter_ids,
            observation_ids=(),
            failed=tuple(
                FailedPerturbation(
                    parameter_id=parameter_id,
                    direction="baseline",
                    step=0.0,
                    reason="solver_failed",
                    message=base_batch.failures[0].message,
                )
                for parameter_id in parameter_ids
            ),
            excluded=(),
            baseline_failure=base_batch.failures[0],
            step=step,
        )

    base_residuals = build_residuals(problem.calibration_windows, base_batch)
    active_ids = base_residuals.observation_ids
    base_by_id = {entry.observation_id: entry.residual for entry in base_residuals.entries}
    excluded = tuple(
        (entry.observation_id, entry.reason or "invalid")
        for entry in base_residuals.invalid_entries
    )
    if not active_ids or not parameters:
        return _empty(
            parameter_ids=parameter_ids,
            observation_ids=active_ids,
            failed=(),
            excluded=excluded,
            baseline_failure=None,
            step=step,
        )

    columns: dict[str, tuple[float, ...] | None] = {}
    failed: list[FailedPerturbation] = []

    for parameter in parameters:
        parameter_id = parameter.parameter_id
        center = parameter.normalized(base_values[parameter_id])
        lower = max(center - step, -1.0)
        upper = min(center + step, 1.0)
        directions: tuple[tuple[str, float], ...]
        if (
            upper - center > 0.0
            and center - lower > 0.0
            and math.isclose(upper - center, center - lower, rel_tol=1e-12, abs_tol=1e-15)
        ):
            directions = (("plus", upper), ("minus", lower))
            denominator = upper - lower
            mode = "central"
        elif upper > center:
            directions = (("plus", upper),)
            denominator = upper - center
            mode = "forward"
        elif center > lower:
            directions = (("minus", lower),)
            denominator = center - lower
            mode = "backward"
        else:
            failed.append(
                FailedPerturbation(
                    parameter_id=parameter_id,
                    direction="none",
                    step=step,
                    reason="perturbation_outside_bounds",
                    message="No valid perturbation exists inside the parameter bounds",
                )
            )
            columns[parameter_id] = None
            continue

        perturbed: dict[str, dict[str, float]] = {}
        perturbation_failed = False
        for direction, value_u in directions:
            values = dict(base_values)
            values[parameter_id] = parameter.physical(value_u)
            batch = model.evaluate(values)
            if batch.failed:
                failure = batch.failures[0]
                failed.append(
                    FailedPerturbation(
                        parameter_id=parameter_id,
                        direction=direction,
                        step=abs(value_u - center),
                        reason="solver_failed",
                        message=f"{failure.code}: {failure.message}",
                    )
                )
                perturbation_failed = True
                break
            residuals = build_residuals(problem.calibration_windows, batch)
            by_id = {entry.observation_id: entry.residual for entry in residuals.entries}
            perturbed[direction] = {
                observation_id: value
                for observation_id, value in by_id.items()
                if value is not None
            }
        if perturbation_failed:
            columns[parameter_id] = None
            continue

        if any(len(values) != len(active_ids) for values in perturbed.values()):
            failed.append(
                FailedPerturbation(
                    parameter_id=parameter_id,
                    direction="multiple",
                    step=step,
                    reason="residual_invalid",
                    message=(
                        "A perturbed evaluation did not produce residuals for all "
                        "active observations"
                    ),
                )
            )
            columns[parameter_id] = None
            continue

        column: list[float] = []
        for observation_id in active_ids:
            base_value = base_by_id[observation_id]
            if base_value is None:
                raise CalibrationError(
                    f"Active observation {observation_id!r} has no baseline residual"
                )
            if mode == "central":
                numerator = perturbed["plus"][observation_id] - perturbed["minus"][observation_id]
            elif mode == "forward":
                numerator = perturbed["plus"][observation_id] - base_value
            else:
                numerator = base_value - perturbed["minus"][observation_id]
            column.append(numerator / denominator)
        columns[parameter_id] = tuple(column)

    numeric_ids = tuple(
        parameter_id for parameter_id in parameter_ids if columns.get(parameter_id) is not None
    )
    matrix: NDArray[np.float64]
    if numeric_ids and active_ids:
        rows: list[list[float]] = []
        for row in range(len(active_ids)):
            values_row: list[float] = []
            for parameter_id in numeric_ids:
                column_values = columns.get(parameter_id)
                if column_values is None:
                    raise CalibrationError(
                        f"Missing sensitivity column for parameter {parameter_id!r}"
                    )
                values_row.append(column_values[row])
            rows.append(values_row)
        matrix = np.array(rows, dtype=np.float64)
    else:
        matrix = np.zeros((len(active_ids), 0), dtype=np.float64)

    if matrix.size:
        singular = np.linalg.svd(matrix, full_matrices=False)[1]
        singular_values = tuple(float(value) for value in singular)
        max_singular = singular_values[0]
        min_singular = singular_values[-1]
        rank_tolerance = float(max(matrix.shape) * np.finfo(np.float64).eps * max_singular)
        numerical_rank = int(sum(1 for value in singular_values if value > rank_tolerance))
        condition = max_singular / min_singular if min_singular > 0.0 else math.inf
    else:
        singular_values = ()
        max_singular = 0.0
        min_singular = 0.0
        rank_tolerance = 0.0
        numerical_rank = 0
        condition = math.inf

    unit_columns: dict[str, NDArray[np.float64]] = {}
    for index, parameter_id in enumerate(numeric_ids):
        unit = _unit(matrix[:, index])
        if unit is not None:
            unit_columns[parameter_id] = unit

    pairs: list[ConfoundingPair] = []
    max_cosine = 0.0
    ordered_ids = list(unit_columns)
    for first in range(len(ordered_ids)):
        for second in range(first + 1, len(ordered_ids)):
            a, b = ordered_ids[first], ordered_ids[second]
            cosine = abs(float(np.dot(unit_columns[a], unit_columns[b])))
            max_cosine = max(max_cosine, cosine)
            if cosine >= config.confounding_cosine_threshold:
                pairs.append(ConfoundingPair(a, b, cosine))

    bias_direction = np.full(len(active_ids), 1.0 / math.sqrt(len(active_ids)))
    bias_confounding = tuple(
        (parameter_id, abs(float(np.dot(column, bias_direction))))
        for parameter_id, column in unit_columns.items()
    )

    demand_vector = _demand_vector(problem, active_ids)
    demand_confounding: tuple[tuple[str, float], ...] = ()
    if demand_vector:
        demand = np.array(demand_vector, dtype=np.float64)
        demand_unit = _unit(demand - float(demand.mean()))
        if demand_unit is not None:
            demand_confounding = tuple(
                (parameter_id, abs(float(np.dot(centered, demand_unit))))
                for parameter_id, column in unit_columns.items()
                if (centered := _unit(column - float(column.mean()))) is not None
            )

    norms = {
        parameter_id: float(np.linalg.norm(matrix[:, index]))
        for index, parameter_id in enumerate(numeric_ids)
    }
    parameter_sensitivities = tuple(
        (parameter_id, norms.get(parameter_id)) for parameter_id in parameter_ids
    )

    return SensitivityResult(
        parameter_ids=parameter_ids,
        observation_ids=active_ids,
        jacobian=(
            tuple(tuple(float(value) for value in matrix[row]) for row in range(matrix.shape[0]))
            if matrix.shape[1] > 0
            else ()
        ),
        jacobian_parameter_ids=numeric_ids,
        singular_values=singular_values,
        numerical_rank=numerical_rank,
        rank_tolerance=rank_tolerance,
        condition_number=condition,
        min_singular_value=min_singular,
        max_singular_value=max_singular,
        parameter_sensitivities=parameter_sensitivities,
        confounding_pairs=tuple(pairs),
        max_parameter_cosine=max_cosine,
        bias_confounding=bias_confounding,
        demand_confounding=demand_confounding,
        failed_perturbations=tuple(failed),
        excluded_observations=excluded,
        baseline_failure=None,
        step=step,
    )


def _demand_vector(
    problem: CalibrationProblem,
    active_ids: tuple[str, ...],
) -> tuple[float, ...]:
    by_id = {
        observation.observation_id: observation.operating_demand_m3_s
        for window in problem.calibration_windows
        for observation in window.observations
    }
    values: list[float] = []
    for observation_id in active_ids:
        value = by_id.get(observation_id)
        if value is None:
            return ()
        values.append(value)
    return tuple(values)
