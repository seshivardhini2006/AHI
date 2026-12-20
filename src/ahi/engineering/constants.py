"""Physical constants used by the AHI engineering calculations.

Values are explicit because every energy result must carry auditable assumptions.
"""

from __future__ import annotations

STANDARD_GRAVITY_M_S2 = 9.80665
"""Standard gravitational acceleration in m/s^2 (ISO 80000-3)."""

WATER_DENSITY_20C_KG_M3 = 998.2
"""Density of water at 20 degrees C in kg/m^3, used as the default density."""

WATER_KINEMATIC_VISCOSITY_20C_M2_S = 1.004e-6
"""Kinematic viscosity of water at 20 degrees C in m^2/s (physical reference)."""

_EPANET_KINEMATIC_VISCOSITY_FT2_S = 1.1e-5
_FEET_TO_METRES = 0.3048

EPANET_DEFAULT_KINEMATIC_VISCOSITY_M2_S = _EPANET_KINEMATIC_VISCOSITY_FT2_S * _FEET_TO_METRES**2
"""EPANET's default kinematic viscosity at relative viscosity 1.0.

EPANET stores viscosity in ft^2/s and documents a default of 1.1e-5 ft^2/s.
The equivalent SI value is 1.02193344e-6 m^2/s.  This differs slightly from
the physical viscosity of water at 20 degrees C (1.004e-6 m^2/s), so the value
used by a simulation must always be recorded with the result.
"""

KWH_TO_J = 3.6e6
"""Joules in one kilowatt-hour."""
