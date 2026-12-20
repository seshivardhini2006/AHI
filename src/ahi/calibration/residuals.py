"""Scaled residual construction for WP04.

Residual convention::

    r_i = (measured_i - simulated_i) / scale_i

A positive residual means the measurement exceeds the simulation.  The scale is
the declared measurement uncertainty in the observation's own unit, so every
residual is dimensionless.  Missing or invalid values are recorded explicitly
and are never replaced by zero or an invented measurement.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ahi.calibration.forward import ForwardBatch, ForwardFailure
from ahi.calibration.types import CalibrationWindow


@dataclass(frozen=True, slots=True)
class ResidualStatistics:
    """Summary statistics of valid dimensionless residuals."""

    count: int
    rms: float | None
    max_abs: float | None
    mean: float | None

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "count": self.count,
            "rms": self.rms,
            "max_abs": self.max_abs,
            "mean": self.mean,
        }


@dataclass(frozen=True, slots=True)
class ResidualEntry:
    """One observation's scaled residual or its explicit invalid reason."""

    observation_id: str
    window_id: str
    measured_value: float
    simulated_value: float | None
    scale: float
    unit: str
    residual: float | None
    provenance: str
    reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "observation_id": self.observation_id,
            "window_id": self.window_id,
            "measured_value": self.measured_value,
            "simulated_value": self.simulated_value,
            "scale": self.scale,
            "unit": self.unit,
            "residual": self.residual,
            "provenance": self.provenance,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class ResidualVector:
    """Ordered residuals for one parameter proposal."""

    entries: tuple[ResidualEntry, ...]
    residuals: tuple[float, ...]
    observation_ids: tuple[str, ...]
    failures: tuple[ForwardFailure, ...]

    @property
    def invalid_entries(self) -> tuple[ResidualEntry, ...]:
        """Entries that could not produce a finite residual."""

        return tuple(entry for entry in self.entries if entry.residual is None)

    @property
    def count(self) -> int:
        """Number of valid residuals."""

        return len(self.residuals)

    def statistics(self) -> ResidualStatistics:
        """Return RMS, maximum absolute and mean residual."""

        if not self.residuals:
            return ResidualStatistics(count=0, rms=None, max_abs=None, mean=None)
        squares = sum(value * value for value in self.residuals)
        return ResidualStatistics(
            count=len(self.residuals),
            rms=math.sqrt(squares / len(self.residuals)),
            max_abs=max(abs(value) for value in self.residuals),
            mean=sum(self.residuals) / len(self.residuals),
        )

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation."""

        return {
            "statistics": self.statistics().to_dict(),
            "entries": [entry.to_dict() for entry in self.entries],
            "failures": [
                {
                    "window_id": failure.window_id,
                    "code": failure.code,
                    "message": failure.message,
                    "warnings": list(failure.warnings),
                }
                for failure in self.failures
            ],
        }


def build_residuals(
    windows: tuple[CalibrationWindow, ...],
    batch: ForwardBatch,
) -> ResidualVector:
    """Join one forward batch to its windows and compute scaled residuals."""

    failures = {failure.window_id: failure for failure in batch.failures}
    predictions = batch.predictions()
    entries: list[ResidualEntry] = []

    for window in windows:
        for observation in window.observations:
            failure = failures.get(window.window_id)
            if failure is not None:
                entries.append(
                    ResidualEntry(
                        observation_id=observation.observation_id,
                        window_id=window.window_id,
                        measured_value=observation.measured_value,
                        simulated_value=None,
                        scale=observation.scale,
                        unit=observation.unit,
                        residual=None,
                        provenance=observation.provenance,
                        reason=f"forward_model_failed:{failure.code}",
                    )
                )
                continue
            simulated = predictions.get(observation.observation_id)
            if simulated is None or not math.isfinite(simulated):
                entries.append(
                    ResidualEntry(
                        observation_id=observation.observation_id,
                        window_id=window.window_id,
                        measured_value=observation.measured_value,
                        simulated_value=simulated,
                        scale=observation.scale,
                        unit=observation.unit,
                        residual=None,
                        provenance=observation.provenance,
                        reason="predicted_value_unavailable",
                    )
                )
                continue
            residual = (observation.measured_value - simulated) / observation.scale
            if not math.isfinite(residual):
                entries.append(
                    ResidualEntry(
                        observation_id=observation.observation_id,
                        window_id=window.window_id,
                        measured_value=observation.measured_value,
                        simulated_value=simulated,
                        scale=observation.scale,
                        unit=observation.unit,
                        residual=None,
                        provenance=observation.provenance,
                        reason="non_finite_residual",
                    )
                )
                continue
            entries.append(
                ResidualEntry(
                    observation_id=observation.observation_id,
                    window_id=window.window_id,
                    measured_value=observation.measured_value,
                    simulated_value=simulated,
                    scale=observation.scale,
                    unit=observation.unit,
                    residual=residual,
                    provenance=observation.provenance,
                )
            )

    valid = tuple(entry for entry in entries if entry.residual is not None)
    return ResidualVector(
        entries=tuple(entries),
        residuals=tuple(entry.residual for entry in valid if entry.residual is not None),
        observation_ids=tuple(entry.observation_id for entry in valid),
        failures=tuple(failure for _, failure in sorted(failures.items())),
    )
