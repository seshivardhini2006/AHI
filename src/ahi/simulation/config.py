"""Configuration for the EPANET/WNTR simulation adapter.

Only Darcy-Weisbach head loss and demand-driven analysis (DDA) are supported
in Stage 2.  Unsupported selections fail explicitly; they are never silently
substituted with a different solver or head-loss model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from ahi.engineering.constants import (
    EPANET_DEFAULT_KINEMATIC_VISCOSITY_M2_S,
    STANDARD_GRAVITY_M_S2,
    WATER_DENSITY_20C_KG_M3,
)
from ahi.errors import UnsupportedModelError, ValidationError


class HeadlossModel(StrEnum):
    """EPANET head-loss formula selection."""

    DARCY_WEISBACH = "D-W"
    HAZEN_WILLIAMS = "H-W"
    CHEZY_MANNING = "C-M"


class DemandModel(StrEnum):
    """EPANET nodal demand model."""

    DEMAND_DRIVEN = "DDA"
    PRESSURE_DRIVEN = "PDD"


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    """Validated configuration for one steady-state EPANET simulation.

    The adapter always uses WNTR's ``EpanetSimulator`` (EPANET 2.2).  The
    ``inpfile_units`` setting is fixed to LPS so WNTR writes metric EPANET
    input; all values entering and leaving AHI remain SI.
    """

    headloss_model: HeadlossModel = HeadlossModel.DARCY_WEISBACH
    demand_model: DemandModel = DemandModel.DEMAND_DRIVEN
    kinematic_viscosity_m2_s: float = EPANET_DEFAULT_KINEMATIC_VISCOSITY_M2_S
    density_kg_m3: float = WATER_DENSITY_20C_KG_M3
    gravity_m_s2: float = STANDARD_GRAVITY_M_S2
    trials: int = 200
    accuracy: float = 1e-8
    checkfreq: int = 2
    maxcheck: int = 10
    damplimit: float = 0.0
    headerror_m: float = 0.0
    flowchange_m3_s: float = 0.0

    def __post_init__(self) -> None:
        if self.headloss_model is not HeadlossModel.DARCY_WEISBACH:
            raise UnsupportedModelError(
                "Stage 2 supports Darcy-Weisbach head loss only; "
                f"requested {self.headloss_model.value!r}",
                code="unsupported_headloss_model",
            )
        if self.demand_model is not DemandModel.DEMAND_DRIVEN:
            raise UnsupportedModelError(
                "Stage 2 supports demand-driven analysis only; pressure-driven "
                "demand is outside the validated scope",
                code="unsupported_demand_model",
            )
        self._require_positive(self.kinematic_viscosity_m2_s, "kinematic_viscosity_m2_s")
        self._require_positive(self.density_kg_m3, "density_kg_m3")
        self._require_positive(self.gravity_m_s2, "gravity_m_s2")
        if self.trials <= 0:
            raise ValidationError("trials must be greater than zero")
        if not 0.0 < self.accuracy < 1.0:
            raise ValidationError("accuracy must be in (0, 1)")
        if self.checkfreq <= 0:
            raise ValidationError("checkfreq must be greater than zero")
        if self.maxcheck <= 0:
            raise ValidationError("maxcheck must be greater than zero")
        if not 0.0 <= self.damplimit < 1.0:
            raise ValidationError("damplimit must be in [0, 1)")
        if self.headerror_m < 0.0:
            raise ValidationError("headerror_m must be non-negative")
        if self.flowchange_m3_s < 0.0:
            raise ValidationError("flowchange_m3_s must be non-negative")

    @property
    def relative_viscosity(self) -> float:
        """EPANET relative kinematic viscosity for the selected SI viscosity."""

        return self.kinematic_viscosity_m2_s / EPANET_DEFAULT_KINEMATIC_VISCOSITY_M2_S

    @staticmethod
    def _require_positive(value: float, name: str) -> None:
        if not math.isfinite(value):
            raise ValidationError(f"{name} must be finite; received {value!r}", code="non_finite")
        if value <= 0.0:
            raise ValidationError(f"{name} must be greater than zero; received {value!r}")
