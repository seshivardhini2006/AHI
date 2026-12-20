"""EPANET/WNTR simulation adapter and AHI-owned result types."""

from __future__ import annotations

from ahi.simulation.config import DemandModel, HeadlossModel, SimulationConfig
from ahi.simulation.epanet import EpanetAdapter, epanet_version
from ahi.simulation.results import (
    FeasibilityConstraints,
    FeasibilityReport,
    JunctionResult,
    PipeResult,
    Provenance,
    PumpResult,
    ReservoirResult,
    SimulationResult,
    SimulationSummary,
    SolverInfo,
    Violation,
    ViolationKind,
)

__all__ = [
    "DemandModel",
    "EpanetAdapter",
    "FeasibilityConstraints",
    "FeasibilityReport",
    "HeadlossModel",
    "JunctionResult",
    "PipeResult",
    "Provenance",
    "PumpResult",
    "ReservoirResult",
    "SimulationConfig",
    "SimulationResult",
    "SimulationSummary",
    "SolverInfo",
    "Violation",
    "ViolationKind",
    "epanet_version",
]
