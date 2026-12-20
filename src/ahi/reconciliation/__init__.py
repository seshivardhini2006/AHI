"""WP05 sparse-observation reconciliation.

Reconciles incomplete, noisy, delayed and unreliable observations against the
frozen Stage 2 hydraulic model, reusing WP04 sensitivity, identifiability and
bounded fitting.  Unsupported quantities are left explicitly unknown; the
package never fills every gap with invented values.

No WP06 continuous state estimation, WP07 tokenizer, WP08-WP09 learning, WP10
optimization, UI, API, database, telemetry or equipment control is included.
"""

from __future__ import annotations

from ahi.reconciliation.consistency import check_physical_consistency
from ahi.reconciliation.observability import (
    ObservabilityAssessment,
    assess_observability,
    assess_post_fit_identifiability,
)
from ahi.reconciliation.observations import (
    assess_observations,
    from_observation_record,
    network_elements_from_windows,
    usable_observations,
)
from ahi.reconciliation.problem import (
    build_calibration_problem,
    default_parameters,
    observation_scale,
    windows_from_dataset,
)
from ahi.reconciliation.reconcile import reconcile, reconcile_from_dataset
from ahi.reconciliation.types import (
    SUPPORTED_UNITS,
    ConflictPolicy,
    ConsistencyCheck,
    FreshnessPolicy,
    ObservationAssessment,
    ReconciledQuantity,
    ReconciliationConfig,
    ReconciliationResult,
    ReconciliationStatus,
    ReconciliationWindow,
    SparseObservation,
    ValidationSummary,
)

__all__ = [
    "SUPPORTED_UNITS",
    "ConflictPolicy",
    "ConsistencyCheck",
    "FreshnessPolicy",
    "ObservabilityAssessment",
    "ObservationAssessment",
    "ReconciledQuantity",
    "ReconciliationConfig",
    "ReconciliationResult",
    "ReconciliationStatus",
    "ReconciliationWindow",
    "SparseObservation",
    "ValidationSummary",
    "assess_observability",
    "assess_observations",
    "assess_post_fit_identifiability",
    "build_calibration_problem",
    "check_physical_consistency",
    "default_parameters",
    "from_observation_record",
    "network_elements_from_windows",
    "observation_scale",
    "reconcile",
    "reconcile_from_dataset",
    "usable_observations",
    "windows_from_dataset",
]
