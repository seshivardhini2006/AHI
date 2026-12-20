"""SI unit conversions used at the boundary of the engineering domain.

All AHI internal values are SI: m, m^2, m^3/s, Pa, W, J, K, kg/m^3, m^2/s.
Conversions deliberately accept signed values where a sign is physically
meaningful (for example a gauge pressure); range validation belongs to the
specific engineering calculation.
"""

from __future__ import annotations

import math
from enum import StrEnum

from ahi.errors import ValidationError

_US_GALLON_M3 = 3.785411784e-3
_MINUTE_S = 60.0
_HOUR_S = 3600.0
_STANDARD_WATER_DENSITY_KG_M3 = 1000.0
_STANDARD_GRAVITY_M_S2 = 9.80665


class FlowUnit(StrEnum):
    """Supported volumetric flow units."""

    CUBIC_METRE_PER_SECOND = "m3/s"
    CUBIC_METRE_PER_HOUR = "m3/h"
    LITRE_PER_SECOND = "L/s"
    LITRE_PER_MINUTE = "L/min"
    US_GALLON_PER_MINUTE = "US gpm"


class PressureUnit(StrEnum):
    """Supported pressure units.

    ``M_H2O`` uses the conventional 1000 kg/m^3 water column and standard
    gravity for the unit conversion.  Hydraulic head conversions in AHI use
    the caller-supplied density instead.
    """

    PASCAL = "Pa"
    KILOPASCAL = "kPa"
    BAR = "bar"
    PSI = "psi"
    METRE_WATER = "mH2O"


_FLOW_TO_M3_S: dict[FlowUnit, float] = {
    FlowUnit.CUBIC_METRE_PER_SECOND: 1.0,
    FlowUnit.CUBIC_METRE_PER_HOUR: 1.0 / _HOUR_S,
    FlowUnit.LITRE_PER_SECOND: 1e-3,
    FlowUnit.LITRE_PER_MINUTE: 1e-3 / _MINUTE_S,
    FlowUnit.US_GALLON_PER_MINUTE: _US_GALLON_M3 / _MINUTE_S,
}

_PRESSURE_TO_PA: dict[PressureUnit, float] = {
    PressureUnit.PASCAL: 1.0,
    PressureUnit.KILOPASCAL: 1e3,
    PressureUnit.BAR: 1e5,
    PressureUnit.PSI: 6894.757293168,
    PressureUnit.METRE_WATER: _STANDARD_WATER_DENSITY_KG_M3 * _STANDARD_GRAVITY_M_S2,
}


def _require_finite(value: float, name: str) -> float:
    if not math.isfinite(value):
        raise ValidationError(f"{name} must be finite; received {value!r}", code="non_finite")
    return value


def _require_positive(value: float, name: str) -> float:
    _require_finite(value, name)
    if value <= 0.0:
        raise ValidationError(f"{name} must be greater than zero; received {value!r}")
    return value


def flow_to_si(value: float, unit: FlowUnit) -> float:
    """Convert a volumetric flow to m^3/s.

    Args:
        value: Flow in ``unit``.  The value may be negative to represent a
            signed direction; physical range checks are performed by callers.
        unit: Source flow unit.

    Returns:
        Flow in m^3/s.
    """

    _require_finite(value, "flow")
    try:
        factor = _FLOW_TO_M3_S[FlowUnit(unit)]
    except ValueError as exc:
        raise ValidationError(f"Unsupported flow unit: {unit!r}") from exc
    return value * factor


def flow_from_si(value_m3_s: float, unit: FlowUnit) -> float:
    """Convert a flow from m^3/s to ``unit``."""

    _require_finite(value_m3_s, "flow_m3_s")
    try:
        factor = _FLOW_TO_M3_S[FlowUnit(unit)]
    except ValueError as exc:
        raise ValidationError(f"Unsupported flow unit: {unit!r}") from exc
    return value_m3_s / factor


def pressure_to_si_pa(value: float, unit: PressureUnit) -> float:
    """Convert a pressure to pascals."""

    _require_finite(value, "pressure")
    try:
        factor = _PRESSURE_TO_PA[PressureUnit(unit)]
    except ValueError as exc:
        raise ValidationError(f"Unsupported pressure unit: {unit!r}") from exc
    return value * factor


def pressure_to_head_m(
    pressure_pa: float,
    *,
    density_kg_m3: float,
    gravity_m_s2: float,
) -> float:
    """Convert a pressure difference to an equivalent water head in metres.

    ``head = pressure / (density * gravity)``.  This is a pressure head, not a
    pump head gain.  Pump head gain requires total heads at both connections.
    """

    _require_finite(pressure_pa, "pressure_pa")
    _require_positive(density_kg_m3, "density_kg_m3")
    _require_positive(gravity_m_s2, "gravity_m_s2")
    return pressure_pa / (density_kg_m3 * gravity_m_s2)


def head_to_pressure_pa(
    head_m: float,
    *,
    density_kg_m3: float,
    gravity_m_s2: float,
) -> float:
    """Convert an equivalent water head in metres to pascals."""

    _require_finite(head_m, "head_m")
    _require_positive(density_kg_m3, "density_kg_m3")
    _require_positive(gravity_m_s2, "gravity_m_s2")
    return head_m * density_kg_m3 * gravity_m_s2


def total_head_m(
    elevation_m: float,
    pressure_pa: float,
    *,
    density_kg_m3: float,
    gravity_m_s2: float,
) -> float:
    """Return total hydraulic head ``elevation + pressure/(rho*g)`` in metres."""

    _require_finite(elevation_m, "elevation_m")
    return elevation_m + pressure_to_head_m(
        pressure_pa,
        density_kg_m3=density_kg_m3,
        gravity_m_s2=gravity_m_s2,
    )
