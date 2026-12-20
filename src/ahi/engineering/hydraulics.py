"""Darcy-Weisbach pipe hydraulics.

The production friction factor is the implicit Colebrook-White equation for
turbulent flow and ``64/Re`` for laminar flow.  EPANET 2.2 uses an explicit
approximation (Swamee-Jain) for turbulent Darcy-Weisbach flow, so simulated
head loss differs from this reference by a small, documented amount.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from ahi.engineering.constants import STANDARD_GRAVITY_M_S2, WATER_KINEMATIC_VISCOSITY_20C_M2_S
from ahi.errors import ValidationError

_LAMINAR_LIMIT = 2000.0
_TRANSITION_LIMIT = 4000.0
_COLEBROOK_TOLERANCE = 1e-12
_COLEBROOK_MAX_ITERATIONS = 100


class FlowRegime(StrEnum):
    """Reynolds-number regime classification used for reporting."""

    LAMINAR = "laminar"
    TRANSITIONAL = "transitional"
    TURBULENT = "turbulent"


@dataclass(frozen=True, slots=True)
class DarcyWeisbachResult:
    """Independent Darcy-Weisbach head-loss result for one pipe.

    ``head_loss_m`` is a positive magnitude.  The flow sign is preserved only
    in ``flow_m3_s`` so callers can determine direction from network topology.
    """

    flow_m3_s: float
    velocity_m_s: float
    reynolds_number: float
    relative_roughness: float
    friction_factor: float
    regime: FlowRegime
    major_head_loss_m: float
    minor_head_loss_m: float
    head_loss_m: float


def _require_finite(value: float, name: str) -> float:
    if not math.isfinite(value):
        raise ValidationError(f"{name} must be finite; received {value!r}", code="non_finite")
    return value


def _require_positive(value: float, name: str) -> float:
    _require_finite(value, name)
    if value <= 0.0:
        raise ValidationError(f"{name} must be greater than zero; received {value!r}")
    return value


def _require_non_negative(value: float, name: str) -> float:
    _require_finite(value, name)
    if value < 0.0:
        raise ValidationError(f"{name} must be non-negative; received {value!r}")
    return value


def velocity_m_s(flow_m3_s: float, diameter_m: float) -> float:
    """Return mean velocity magnitude ``4Q/(pi*D^2)`` in m/s."""

    _require_finite(flow_m3_s, "flow_m3_s")
    _require_positive(diameter_m, "diameter_m")
    return 4.0 * abs(flow_m3_s) / (math.pi * diameter_m**2)


def reynolds_number(
    flow_m3_s: float,
    diameter_m: float,
    *,
    viscosity_m2_s: float = WATER_KINEMATIC_VISCOSITY_20C_M2_S,
) -> float:
    """Return Reynolds number ``4Q/(pi*D*nu)`` using flow magnitude.

    The hydraulic diameter of a circular pipe is its internal diameter.
    """

    _require_finite(flow_m3_s, "flow_m3_s")
    _require_positive(diameter_m, "diameter_m")
    _require_positive(viscosity_m2_s, "viscosity_m2_s")
    return 4.0 * abs(flow_m3_s) / (math.pi * diameter_m * viscosity_m2_s)


def _colebrook_white_friction_factor(reynolds: float, relative_roughness: float) -> float:
    """Solve the Colebrook-White equation with a stable fixed-point iteration.

    ``1/sqrt(f) = -2 log10(eps/(3.7 D) + 2.51/(Re sqrt(f)))``
    """

    # Swamee-Jain is only an initial guess; the converged value is Colebrook-White.
    friction = 0.25 / (math.log10(relative_roughness / 3.7 + 5.74 / reynolds**0.9)) ** 2
    for _ in range(_COLEBROOK_MAX_ITERATIONS):
        updated = (
            1.0
            / (
                -2.0
                * math.log10(relative_roughness / 3.7 + 2.51 / (reynolds * math.sqrt(friction)))
            )
            ** 2
        )
        if abs(updated - friction) <= _COLEBROOK_TOLERANCE:
            return updated
        friction = updated
    raise ValidationError(
        "Colebrook-White friction factor did not converge",
        code="friction_factor_convergence",
    )


def friction_factor(reynolds_number_value: float, relative_roughness: float) -> float:
    """Return the Darcy friction factor for a circular pipe.

    Laminar flow (``Re < 2000``) uses ``f = 64/Re``.  Turbulent flow uses the
    Colebrook-White equation.  The 2000-4000 range is reported as transitional;
    no special interpolation is applied, which is a documented limitation.
    """

    _require_positive(reynolds_number_value, "reynolds_number")
    _require_non_negative(relative_roughness, "relative_roughness")
    if relative_roughness >= 0.1:
        raise ValidationError(
            f"relative_roughness must be less than 0.1; received {relative_roughness!r}"
        )

    if reynolds_number_value < _LAMINAR_LIMIT:
        return 64.0 / reynolds_number_value
    return _colebrook_white_friction_factor(reynolds_number_value, relative_roughness)


def _flow_regime(reynolds: float) -> FlowRegime:
    if reynolds < _LAMINAR_LIMIT:
        return FlowRegime.LAMINAR
    if reynolds < _TRANSITION_LIMIT:
        return FlowRegime.TRANSITIONAL
    return FlowRegime.TURBULENT


def darcy_weisbach_head_loss(
    flow_m3_s: float,
    *,
    length_m: float,
    diameter_m: float,
    roughness_m: float,
    minor_loss_coefficient: float = 0.0,
    viscosity_m2_s: float = WATER_KINEMATIC_VISCOSITY_20C_M2_S,
    gravity_m_s2: float = STANDARD_GRAVITY_M_S2,
) -> DarcyWeisbachResult:
    """Calculate Darcy-Weisbach and minor head loss for a circular pipe.

    ``h_f = f * (L/D) * V^2 / (2g)`` and ``h_m = K * V^2 / (2g)``.
    ``roughness_m`` is the absolute wall roughness (metres), not a relative
    roughness or a Hazen-Williams C factor.  At exactly zero flow the result is
    zero head loss and the friction factor is reported as ``0.0`` because it is
    undefined at ``Re = 0``.
    """

    _require_finite(flow_m3_s, "flow_m3_s")
    _require_positive(length_m, "length_m")
    _require_positive(diameter_m, "diameter_m")
    _require_non_negative(roughness_m, "roughness_m")
    _require_non_negative(minor_loss_coefficient, "minor_loss_coefficient")
    _require_positive(viscosity_m2_s, "viscosity_m2_s")
    _require_positive(gravity_m_s2, "gravity_m_s2")

    relative_roughness = roughness_m / diameter_m
    if flow_m3_s == 0.0:
        # Zero flow has zero head loss. The friction factor is undefined at
        # Re = 0, so it is reported as the sentinel 0.0 rather than invented.
        return DarcyWeisbachResult(
            flow_m3_s=0.0,
            velocity_m_s=0.0,
            reynolds_number=0.0,
            relative_roughness=relative_roughness,
            friction_factor=0.0,
            regime=FlowRegime.LAMINAR,
            major_head_loss_m=0.0,
            minor_head_loss_m=0.0,
            head_loss_m=0.0,
        )

    velocity = velocity_m_s(flow_m3_s, diameter_m)
    reynolds = reynolds_number(flow_m3_s, diameter_m, viscosity_m2_s=viscosity_m2_s)
    factor = friction_factor(reynolds, relative_roughness)
    velocity_head = velocity**2 / (2.0 * gravity_m_s2)

    major_loss = factor * (length_m / diameter_m) * velocity_head
    minor_loss = minor_loss_coefficient * velocity_head
    return DarcyWeisbachResult(
        flow_m3_s=flow_m3_s,
        velocity_m_s=velocity,
        reynolds_number=reynolds,
        relative_roughness=relative_roughness,
        friction_factor=factor,
        regime=_flow_regime(reynolds),
        major_head_loss_m=major_loss,
        minor_head_loss_m=minor_loss,
        head_loss_m=major_loss + minor_loss,
    )
