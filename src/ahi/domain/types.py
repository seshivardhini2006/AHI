"""Solver-independent pump curve, efficiency and operating-state types."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from ahi.errors import OutsideOperatingEnvelopeError, ValidationError


class PumpState(StrEnum):
    """Steady-state pump state for one simulated scenario."""

    RUNNING = "running"
    STOPPED = "stopped"
    STANDBY = "standby"


class PumpControlMode(StrEnum):
    """Pump speed control mode."""

    FIXED_SPEED = "fixed_speed"
    VARIABLE_SPEED = "variable_speed"


class DriveType(StrEnum):
    """Electrical drive arrangement between the motor and the pump.

    ``DIRECT_MOTOR`` has no separate drive loss.  ``VFD`` models a variable
    frequency drive and therefore requires an explicit drive efficiency.
    """

    DIRECT_MOTOR = "direct_motor"
    VFD = "vfd"


class NodeKind(StrEnum):
    """Hydraulic node kind supported by the Stage 2 domain."""

    JUNCTION = "junction"
    RESERVOIR = "reservoir"


def _require_finite(value: float, name: str) -> float:
    if not math.isfinite(value):
        raise ValidationError(f"{name} must be finite; received {value!r}", code="non_finite")
    return value


def _require_non_negative(value: float, name: str) -> float:
    _require_finite(value, name)
    if value < 0.0:
        raise ValidationError(f"{name} must be non-negative; received {value!r}")
    return value


def _require_positive(value: float, name: str) -> float:
    _require_finite(value, name)
    if value <= 0.0:
        raise ValidationError(f"{name} must be greater than zero; received {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class PumpCurvePoint:
    """One validated head-flow curve point (SI units)."""

    flow_m3_s: float
    head_m: float

    def __post_init__(self) -> None:
        _require_non_negative(self.flow_m3_s, "flow_m3_s")
        _require_non_negative(self.head_m, "head_m")


@dataclass(frozen=True, slots=True)
class PumpCurve:
    """Validated single-quadrant pump head-flow curve.

    Points must start at zero flow (shutoff) and have strictly increasing flow
    with strictly decreasing head.  The domain evaluates the curve by
    piecewise-linear interpolation.  EPANET 2.2 uses a power-law fit
    ``H = A - B*Q^C`` only for exactly three-point curves; curves with two or
    more than three points are linear.  A difference between the domain curve
    and the solver is therefore expected only between the supplied points of a
    three-point curve.
    """

    points: tuple[PumpCurvePoint, ...]

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValidationError("Pump curve must contain at least two points")
        if not math.isclose(self.points[0].flow_m3_s, 0.0, abs_tol=1e-12):
            raise ValidationError("Pump curve first point must be at zero flow (shutoff)")
        if self.points[0].head_m <= 0.0:
            raise ValidationError("Pump shutoff head must be greater than zero")
        previous_flow = -1.0
        previous_head = math.inf
        for index, point in enumerate(self.points):
            if point.flow_m3_s <= previous_flow:
                raise ValidationError(
                    f"Pump curve flow must be strictly increasing at point {index}"
                )
            if point.head_m >= previous_head:
                raise ValidationError(
                    f"Pump curve head must be strictly decreasing at point {index}"
                )
            previous_flow = point.flow_m3_s
            previous_head = point.head_m
        if self.points[-1].flow_m3_s <= 0.0:
            raise ValidationError("Pump curve must include a positive-flow point")

    @property
    def shutoff_head_m(self) -> float:
        """Head at zero flow in metres."""

        return self.points[0].head_m

    @property
    def max_flow_m3_s(self) -> float:
        """Largest supplied curve flow in m^3/s."""

        return self.points[-1].flow_m3_s

    def head_at_flow(self, flow_m3_s: float) -> float:
        """Return linearly interpolated base-curve head at ``flow_m3_s``."""

        _require_non_negative(flow_m3_s, "flow_m3_s")
        if flow_m3_s > self.max_flow_m3_s + 1e-12:
            raise OutsideOperatingEnvelopeError(
                f"Flow {flow_m3_s!r} m3/s exceeds pump curve maximum {self.max_flow_m3_s!r} m3/s"
            )
        for lower, upper in zip(self.points, self.points[1:], strict=False):
            if flow_m3_s <= upper.flow_m3_s:
                span = upper.flow_m3_s - lower.flow_m3_s
                fraction = (flow_m3_s - lower.flow_m3_s) / span
                return lower.head_m + fraction * (upper.head_m - lower.head_m)
        return self.points[-1].head_m

    def head_at_speed(self, flow_m3_s: float, speed: float) -> float:
        """Return head at a relative speed using pump affinity laws.

        ``H(Q, s) = s^2 * H_base(Q/s)``.  This is the same similarity model used
        by EPANET for variable-speed pumps; it does not model a VFD efficiency
        curve (drive efficiency is a separate scalar boundary) or a
        minimum-speed control scheme.
        """

        _require_non_negative(flow_m3_s, "flow_m3_s")
        _require_positive(speed, "speed")
        base_flow = flow_m3_s / speed
        if base_flow > self.max_flow_m3_s + 1e-12:
            raise OutsideOperatingEnvelopeError(
                f"Flow {flow_m3_s!r} m3/s at speed {speed!r} exceeds the pump curve envelope"
            )
        return speed**2 * self.head_at_flow(base_flow)


@dataclass(frozen=True, slots=True)
class PumpEnvelope:
    """Permitted steady operating envelope for one pump.

    ``None`` bounds are resolved from the pump curve by :class:`Pump`.
    """

    min_flow_m3_s: float = 0.0
    max_flow_m3_s: float | None = None
    min_head_m: float | None = None
    max_head_m: float | None = None

    def __post_init__(self) -> None:
        _require_non_negative(self.min_flow_m3_s, "min_flow_m3_s")
        if self.max_flow_m3_s is not None:
            _require_non_negative(self.max_flow_m3_s, "max_flow_m3_s")
            if self.max_flow_m3_s <= self.min_flow_m3_s:
                raise ValidationError("Pump envelope max_flow_m3_s must exceed min_flow_m3_s")
        if self.min_head_m is not None:
            _require_non_negative(self.min_head_m, "min_head_m")
        if self.max_head_m is not None:
            _require_non_negative(self.max_head_m, "max_head_m")
            if self.min_head_m is not None and self.max_head_m <= self.min_head_m:
                raise ValidationError("Pump envelope max_head_m must exceed min_head_m")

    def contains_flow(self, flow_m3_s: float) -> bool:
        """Return whether a flow magnitude is inside the envelope."""

        if flow_m3_s < self.min_flow_m3_s - 1e-12:
            return False
        return self.max_flow_m3_s is None or flow_m3_s <= self.max_flow_m3_s + 1e-12

    def contains_head(self, head_m: float) -> bool:
        """Return whether a head is inside the envelope."""

        if self.min_head_m is not None and head_m < self.min_head_m - 1e-9:
            return False
        return self.max_head_m is None or head_m <= self.max_head_m + 1e-9


@dataclass(frozen=True, slots=True)
class EfficiencyCurvePoint:
    """One pump efficiency point; efficiency is a fraction in (0, 1]."""

    flow_m3_s: float
    efficiency: float

    def __post_init__(self) -> None:
        _require_non_negative(self.flow_m3_s, "flow_m3_s")
        _require_finite(self.efficiency, "efficiency")
        if not 0.0 <= self.efficiency <= 1.0:
            raise ValidationError(f"efficiency must be in [0, 1]; received {self.efficiency!r}")
        if self.flow_m3_s > 0.0 and self.efficiency <= 0.0:
            raise ValidationError("efficiency must be greater than zero at positive flow")


@dataclass(frozen=True, slots=True)
class EfficiencyCurve:
    """Pump hydraulic efficiency curve as a separate engineering input.

    Efficiency is stored as a fraction, not a percentage.  It represents pump
    efficiency unless a caller explicitly adds motor and drive boundaries.
    """

    points: tuple[EfficiencyCurvePoint, ...]

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValidationError("Efficiency curve must contain at least two points")
        if not math.isclose(self.points[0].flow_m3_s, 0.0, abs_tol=1e-12):
            raise ValidationError("Efficiency curve first point must be at zero flow")
        previous_flow = -1.0
        for index, point in enumerate(self.points):
            if point.flow_m3_s <= previous_flow:
                raise ValidationError(
                    f"Efficiency curve flow must be strictly increasing at point {index}"
                )
            previous_flow = point.flow_m3_s
        if self.points[-1].flow_m3_s <= 0.0:
            raise ValidationError("Efficiency curve must include a positive-flow point")

    @property
    def max_flow_m3_s(self) -> float:
        """Largest supplied efficiency-curve flow in m^3/s."""

        return self.points[-1].flow_m3_s

    def efficiency_at_flow(self, flow_m3_s: float) -> float:
        """Return linearly interpolated efficiency fraction at a flow."""

        _require_non_negative(flow_m3_s, "flow_m3_s")
        if flow_m3_s > self.max_flow_m3_s + 1e-12:
            raise OutsideOperatingEnvelopeError(
                f"Flow {flow_m3_s!r} m3/s is outside the efficiency curve"
            )
        for lower, upper in zip(self.points, self.points[1:], strict=False):
            if flow_m3_s <= upper.flow_m3_s:
                span = upper.flow_m3_s - lower.flow_m3_s
                fraction = (flow_m3_s - lower.flow_m3_s) / span
                efficiency = lower.efficiency + fraction * (upper.efficiency - lower.efficiency)
                if efficiency <= 0.0:
                    raise OutsideOperatingEnvelopeError(
                        "Efficiency curve returns zero efficiency at the operating flow"
                    )
                return efficiency
        return self.points[-1].efficiency
