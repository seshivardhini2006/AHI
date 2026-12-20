"""WP03 synthetic pumping-network data factory.

This package generates reproducible, physically consistent simulated
trajectories and imperfect sensor observations.  It is a scientific data
generation subsystem: it contains no machine learning, calibration,
optimization, forecasting, anomaly detection, UI, API or equipment control.

All generated artifacts are explicitly synthetic.  They are not customer
measurements, field validation, verified pump performance or proof of energy
savings.
"""

from __future__ import annotations

from ahi.synthetic.config import (
    GENERATOR_NAME,
    GENERATOR_VERSION,
    GeneratorConfig,
    ObservationConfig,
    ParameterRanges,
    ScenarioConfig,
    SplitConfig,
    config_hash,
    derive_seed,
)
from ahi.synthetic.dataset import SyntheticDataset
from ahi.synthetic.networks import (
    NetworkParameters,
    build_network,
    sample_configuration,
)
from ahi.synthetic.observations import (
    ObservationRecord,
    SensorSpec,
    generate_observations,
    sensor_specs_for,
)
from ahi.synthetic.pipeline import GenerationReport, build_dataset, generate_dataset
from ahi.synthetic.scenarios import (
    OperatingPoint,
    Scenario,
    build_configurations,
    build_scenarios,
)
from ahi.synthetic.splits import SplitAssignment, assign_splits
from ahi.synthetic.truth import (
    GenerationFailure,
    TruthDiagnostics,
    TruthGenerationResult,
    TruthRecord,
    generate_truth,
)
from ahi.synthetic.types import (
    ElementType,
    NetworkFamily,
    ObservationQuality,
    SplitName,
    TrajectoryKind,
)

__all__ = [
    "GENERATOR_NAME",
    "GENERATOR_VERSION",
    "ElementType",
    "GenerationFailure",
    "GenerationReport",
    "GeneratorConfig",
    "NetworkFamily",
    "NetworkParameters",
    "ObservationConfig",
    "ObservationQuality",
    "ObservationRecord",
    "OperatingPoint",
    "ParameterRanges",
    "Scenario",
    "ScenarioConfig",
    "SensorSpec",
    "SplitAssignment",
    "SplitConfig",
    "SplitName",
    "SyntheticDataset",
    "TrajectoryKind",
    "TruthDiagnostics",
    "TruthGenerationResult",
    "TruthRecord",
    "assign_splits",
    "build_configurations",
    "build_dataset",
    "build_network",
    "build_scenarios",
    "config_hash",
    "derive_seed",
    "generate_dataset",
    "generate_observations",
    "generate_truth",
    "sample_configuration",
    "sensor_specs_for",
]
