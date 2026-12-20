"""WP04 parameter identifiability and robust calibration.

This package implements a numerical inverse-calibration baseline on top of the
frozen Stage 2 hydraulic foundation and WP03 synthetic datasets.  It contains
no machine-learning model, no neural network, no pump-combination optimizer and
no continuous state estimator.

All calibration results are bounded, evidence-gated and explicitly synthetic in
their test fixtures.  A successful optimizer run alone is never acceptance.
"""

from __future__ import annotations

from ahi.calibration.calibrate import calibrate, calibrate_from_dataset
from ahi.calibration.fitting import FitOutcome, bound_active_ids, fit_parameters
from ahi.calibration.forward import (
    ForwardBatch,
    ForwardEvaluation,
    ForwardFailure,
    ForwardModel,
    HydraulicAdapter,
    apply_proposal,
    network_revision,
    validate_parameter_targets,
)
from ahi.calibration.identifiability import (
    IdentifiabilityDiagnostics,
    assess_identifiability,
)
from ahi.calibration.problems import (
    pipe_resistance_evidence,
    pipe_resistance_parameter,
    problem_from_dataset,
    pump_efficiency_evidence,
    pump_efficiency_parameter,
    windows_from_dataset,
)
from ahi.calibration.residuals import (
    ResidualEntry,
    ResidualStatistics,
    ResidualVector,
    build_residuals,
)
from ahi.calibration.results import (
    CalibrationResult,
    OptimizationDiagnostics,
    ParameterEstimate,
    ValidationMetrics,
)
from ahi.calibration.sensitivity import (
    ConfoundingPair,
    FailedPerturbation,
    SensitivityResult,
    compute_sensitivity,
)
from ahi.calibration.types import (
    SUPPORTED_QUANTITIES,
    CalibrationConfig,
    CalibrationError,
    CalibrationObservation,
    CalibrationParameter,
    CalibrationProblem,
    CalibrationStatus,
    CalibrationWindow,
    ParameterBounds,
    ParameterKind,
    ParameterScale,
    ParameterTransform,
    RejectionReason,
    denormalize_parameter,
    normalize_parameter,
)
from ahi.calibration.validation import ValidationOutcome, evaluate_validation

__all__ = [
    "SUPPORTED_QUANTITIES",
    "CalibrationConfig",
    "CalibrationError",
    "CalibrationObservation",
    "CalibrationParameter",
    "CalibrationProblem",
    "CalibrationResult",
    "CalibrationStatus",
    "CalibrationWindow",
    "ConfoundingPair",
    "FailedPerturbation",
    "FitOutcome",
    "ForwardBatch",
    "ForwardEvaluation",
    "ForwardFailure",
    "ForwardModel",
    "HydraulicAdapter",
    "IdentifiabilityDiagnostics",
    "OptimizationDiagnostics",
    "ParameterBounds",
    "ParameterEstimate",
    "ParameterKind",
    "ParameterScale",
    "ParameterTransform",
    "RejectionReason",
    "ResidualEntry",
    "ResidualStatistics",
    "ResidualVector",
    "SensitivityResult",
    "ValidationMetrics",
    "ValidationOutcome",
    "apply_proposal",
    "assess_identifiability",
    "bound_active_ids",
    "build_residuals",
    "calibrate",
    "calibrate_from_dataset",
    "compute_sensitivity",
    "denormalize_parameter",
    "evaluate_validation",
    "fit_parameters",
    "network_revision",
    "normalize_parameter",
    "pipe_resistance_evidence",
    "pipe_resistance_parameter",
    "problem_from_dataset",
    "pump_efficiency_evidence",
    "pump_efficiency_parameter",
    "validate_parameter_targets",
    "windows_from_dataset",
]
