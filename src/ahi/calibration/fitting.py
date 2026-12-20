"""Bounded robust least-squares fitting for WP04.

The optimizer works in normalized bounded coordinates ``u in [-1, 1]`` with
``scipy.optimize.least_squares`` (``method="trf"``, ``loss="soft_l1"``).  It is
never unconstrained.  Any forward-model failure during fitting aborts the fit
with an explicit failure; it is never replaced by a zero or a fabricated
residual.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import least_squares

from ahi.calibration.forward import ForwardModel, HydraulicAdapter
from ahi.calibration.residuals import ResidualVector, build_residuals
from ahi.calibration.types import (
    CalibrationConfig,
    CalibrationParameter,
    CalibrationProblem,
)


class ForwardModelError(RuntimeError):
    """Raised when the forward model cannot produce residuals during fitting."""


@dataclass(frozen=True, slots=True)
class FitOutcome:
    """Raw output of one bounded robust fit."""

    success: bool
    values: tuple[tuple[str, float], ...]
    normalized: tuple[float, ...]
    residual: ResidualVector | None
    nfev: int | None
    cost: float | None
    optimality: float | None
    active_mask: tuple[int, ...]
    status_code: int | None
    message: str


def _clip_start(value: float) -> float:
    return min(max(value, -1.0 + 1.0e-12), 1.0 - 1.0e-12)


def fit_parameters(
    problem: CalibrationProblem,
    parameters: tuple[CalibrationParameter, ...],
    config: CalibrationConfig,
    *,
    adapter: HydraulicAdapter | None = None,
    forward: ForwardModel | None = None,
) -> FitOutcome:
    """Fit eligible parameters to calibration observations."""

    if not parameters:
        return FitOutcome(
            success=False,
            values=(),
            normalized=(),
            residual=None,
            nfev=None,
            cost=None,
            optimality=None,
            active_mask=(),
            status_code=None,
            message="No eligible parameters to fit",
        )

    model = forward or ForwardModel(problem.calibration_windows, parameters, adapter)
    start = np.array(
        [_clip_start(parameter.normalized(parameter.reference_value)) for parameter in parameters],
        dtype=np.float64,
    )

    def residuals(u: NDArray[np.float64]) -> NDArray[np.float64]:
        values = {
            parameter.parameter_id: parameter.physical(float(component))
            for parameter, component in zip(parameters, u, strict=True)
        }
        batch = model.evaluate(values)
        if batch.failed:
            failure = batch.failures[0]
            raise ForwardModelError(f"{failure.code}: {failure.message}")
        vector = build_residuals(problem.calibration_windows, batch)
        if vector.invalid_entries:
            entry = vector.invalid_entries[0]
            raise ForwardModelError(
                f"Invalid residual for observation {entry.observation_id!r}: "
                f"{entry.reason or 'unknown reason'}"
            )
        return np.array(vector.residuals, dtype=np.float64)

    def jacobian(u: NDArray[np.float64]) -> NDArray[np.float64]:
        # scipy's diff_step is relative to x and degenerates at the normalized
        # reference (x = 0), where its step falls below EPANET's output
        # precision.  Use an explicit bounded finite difference instead.
        base = residuals(u)
        step = config.optimizer_diff_step
        columns: list[NDArray[np.float64]] = []
        for index in range(len(parameters)):
            lower = max(float(u[index]) - step, -1.0)
            upper = min(float(u[index]) + step, 1.0)
            if upper > u[index] and lower < u[index]:
                plus = u.copy()
                plus[index] = upper
                minus = u.copy()
                minus[index] = lower
                column = (residuals(plus) - residuals(minus)) / (upper - lower)
            elif upper > u[index]:
                plus = u.copy()
                plus[index] = upper
                column = (residuals(plus) - base) / (upper - u[index])
            elif lower < u[index]:
                minus = u.copy()
                minus[index] = lower
                column = (base - residuals(minus)) / (u[index] - lower)
            else:
                raise ForwardModelError(
                    f"No valid finite-difference perturbation for parameter index {index}"
                )
            columns.append(column)
        return np.column_stack(columns)

    try:
        result = least_squares(
            residuals,
            start,
            jac=jacobian,
            bounds=(-np.ones(len(parameters)), np.ones(len(parameters))),
            loss=config.loss,
            f_scale=config.f_scale,
            x_scale=1.0,
            max_nfev=config.max_nfev,
            ftol=config.ftol,
            xtol=config.xtol,
            gtol=config.gtol,
            method="trf",
        )
    except ForwardModelError as exc:
        return FitOutcome(
            success=False,
            values=(),
            normalized=(),
            residual=None,
            nfev=None,
            cost=None,
            optimality=None,
            active_mask=(),
            status_code=None,
            message=str(exc),
        )
    except (ValueError, RuntimeError) as exc:
        return FitOutcome(
            success=False,
            values=(),
            normalized=(),
            residual=None,
            nfev=None,
            cost=None,
            optimality=None,
            active_mask=(),
            status_code=None,
            message=f"Optimizer failure: {exc}",
        )

    normalized = tuple(float(value) for value in result.x)
    values = tuple(
        (
            parameter.parameter_id,
            parameter.physical(component),
        )
        for parameter, component in zip(parameters, normalized, strict=True)
    )
    final_batch = model.evaluate(dict(values))
    final_residual = (
        None if final_batch.failed else build_residuals(problem.calibration_windows, final_batch)
    )
    return FitOutcome(
        success=bool(result.success),
        values=values,
        normalized=normalized,
        residual=final_residual,
        nfev=int(result.nfev),
        cost=float(result.cost),
        optimality=float(result.optimality),
        active_mask=tuple(int(value) for value in result.active_mask),
        status_code=int(result.status),
        message=str(result.message),
    )


def bound_active_ids(
    parameters: tuple[CalibrationParameter, ...],
    normalized: tuple[float, ...],
    active_mask: tuple[int, ...],
    tolerance: float,
) -> tuple[str, ...]:
    """Return parameters at a bound by mask or normalized proximity."""

    active: list[str] = []
    for index, parameter in enumerate(parameters):
        at_bound = abs(abs(normalized[index]) - 1.0) <= tolerance
        if at_bound or (index < len(active_mask) and active_mask[index] != 0):
            active.append(parameter.parameter_id)
    return tuple(active)
