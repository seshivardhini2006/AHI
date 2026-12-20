"""Shared analytical helpers for the AHI Stage 2 test suite.

The reference calculations here are intentionally independent of
``ahi.engineering``: they solve the Darcy-Weisbach/Colebrook-White equations
directly so that a defect in the production implementation cannot hide behind
a matching test oracle.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ahi.domain import (
    DriveType,
    EfficiencyCurve,
    EfficiencyCurvePoint,
    Junction,
    Network,
    Pipe,
    Pump,
    PumpCurve,
    PumpCurvePoint,
    PumpEnvelope,
    PumpState,
    PumpStation,
    Reservoir,
)

# EPANET 2.2's default viscosity, used when comparing against its D-W results.
EPANET_VISCOSITY_M2_S = 1.1e-5 * 0.3048**2


def quadratic_curve(
    shutoff_head_m: float,
    coefficient: float,
    flows: tuple[float, ...] = (0.0, 0.03, 0.06),
) -> PumpCurve:
    """Return a three-point curve lying exactly on ``H = A - B*Q^2``."""

    return PumpCurve(
        tuple(PumpCurvePoint(flow, shutoff_head_m - coefficient * flow**2) for flow in flows)
    )


def linear_efficiency(
    *,
    zero_flow_efficiency: float = 0.70,
    max_flow_efficiency: float = 0.75,
    max_flow_m3_s: float = 0.08,
) -> EfficiencyCurve:
    """Return a two-point linear pump efficiency curve."""

    return EfficiencyCurve(
        (
            EfficiencyCurvePoint(0.0, zero_flow_efficiency),
            EfficiencyCurvePoint(max_flow_m3_s, max_flow_efficiency),
        )
    )


@dataclass(frozen=True, slots=True)
class ReferenceHeadLoss:
    """Independent Darcy-Weisbach reference result."""

    velocity_m_s: float
    reynolds_number: float
    friction_factor: float
    major_loss_m: float
    minor_loss_m: float
    total_loss_m: float


def _colebrook_friction_factor(reynolds: float, relative_roughness: float) -> float:
    """Solve Colebrook-White by bisection on ``1/sqrt(f)``."""

    def residual(friction: float) -> float:
        return 1.0 / math.sqrt(friction) + 2.0 * math.log10(
            relative_roughness / 3.7 + 2.51 / (reynolds * math.sqrt(friction))
        )

    lower = 1.0e-4
    upper = 0.5
    if residual(lower) <= 0.0:
        raise AssertionError("reference Colebrook bracket is invalid")
    for _ in range(200):
        midpoint = 0.5 * (lower + upper)
        if residual(midpoint) > 0.0:
            lower = midpoint
        else:
            upper = midpoint
    return 0.5 * (lower + upper)


def reference_head_loss(
    flow_m3_s: float,
    *,
    length_m: float,
    diameter_m: float,
    roughness_m: float,
    minor_loss_coefficient: float = 0.0,
    viscosity_m2_s: float = EPANET_VISCOSITY_M2_S,
    gravity_m_s2: float = 9.80665,
) -> ReferenceHeadLoss:
    """Compute velocity, Reynolds number, friction factor and head loss."""

    velocity = 4.0 * abs(flow_m3_s) / (math.pi * diameter_m**2)
    reynolds = velocity * diameter_m / viscosity_m2_s
    relative_roughness = roughness_m / diameter_m
    if reynolds < 2000.0:
        friction = 64.0 / reynolds
    else:
        friction = _colebrook_friction_factor(reynolds, relative_roughness)
    velocity_head = velocity**2 / (2.0 * gravity_m_s2)
    major_loss = friction * (length_m / diameter_m) * velocity_head
    minor_loss = minor_loss_coefficient * velocity_head
    return ReferenceHeadLoss(
        velocity_m_s=velocity,
        reynolds_number=reynolds,
        friction_factor=friction,
        major_loss_m=major_loss,
        minor_loss_m=minor_loss,
        total_loss_m=major_loss + minor_loss,
    )


def fx01_network(
    *,
    demand_m3_s: float = 0.04,
    reservoir_head_m: float = 60.0,
) -> Network:
    """FX01: reservoir -> one Darcy-Weisbach pipe -> demand junction."""

    return Network(
        id="FX01",
        nodes=(
            Reservoir("R", reservoir_head_m),
            Junction("J", 0.0, demand_m3_s),
        ),
        pipes=(Pipe("P", "R", "J", 200.0, 0.25, 1.0e-4, 0.5),),
        pumps=(),
    )


def fx02_network(
    *,
    demand_m3_s: float = 0.03,
    efficiency_curve: EfficiencyCurve | None = None,
    motor_efficiency: float | None = None,
    drive_efficiency: float | None = None,
    drive_type: DriveType = DriveType.DIRECT_MOTOR,
    required_pressure_m: float | None = None,
) -> Network:
    """FX02: reservoir -> pump -> discharge node -> pipe -> demand junction."""

    return Network(
        id="FX02",
        nodes=(
            Reservoir("R", 10.0),
            Junction("D", 0.0, 0.0),
            Junction("J", 0.0, demand_m3_s, required_pressure_m),
        ),
        pipes=(Pipe("P", "D", "J", 200.0, 0.25, 1.0e-4, 0.5),),
        pumps=(
            Pump(
                "PU",
                "R",
                "D",
                quadratic_curve(45.0, 7500.0),
                efficiency_curve=efficiency_curve,
                motor_efficiency=motor_efficiency,
                drive_efficiency=drive_efficiency,
                drive_type=drive_type,
            ),
        ),
    )


def station_network(
    *,
    curve_a: PumpCurve,
    curve_b: PumpCurve,
    demand_m3_s: float = 0.06,
    efficiency_curve: EfficiencyCurve | None = None,
    motor_efficiency: float | None = None,
    drive_efficiency: float | None = None,
    drive_type: DriveType = DriveType.DIRECT_MOTOR,
    state_b: PumpState = PumpState.RUNNING,
    envelope_a: PumpEnvelope | None = None,
) -> Network:
    """Parallel pumps sharing suction and discharge header nodes."""

    return Network(
        id="STATION",
        nodes=(
            Reservoir("R", 10.0),
            Junction("S", 0.0, 0.0),
            Junction("D", 0.0, 0.0),
            Junction("J", 0.0, demand_m3_s),
        ),
        pipes=(
            Pipe("PS", "R", "S", 10.0, 0.4, 1.0e-4),
            Pipe("PD", "D", "J", 100.0, 0.3, 1.0e-4),
        ),
        pumps=(
            Pump(
                "PA",
                "S",
                "D",
                curve_a,
                efficiency_curve=efficiency_curve,
                motor_efficiency=motor_efficiency,
                drive_efficiency=drive_efficiency,
                drive_type=drive_type,
                envelope=envelope_a,
            ),
            Pump(
                "PB",
                "S",
                "D",
                curve_b,
                efficiency_curve=efficiency_curve,
                motor_efficiency=motor_efficiency,
                drive_efficiency=drive_efficiency,
                drive_type=drive_type,
                state=state_b,
            ),
        ),
        stations=(PumpStation("ST", "S", "D", ("PA", "PB")),),
    )
