"""In-memory bundle of one generated WP03 synthetic dataset."""

from __future__ import annotations

from dataclasses import dataclass

from ahi.simulation import SolverInfo
from ahi.synthetic.config import GeneratorConfig, config_hash
from ahi.synthetic.networks import NetworkParameters
from ahi.synthetic.observations import ObservationRecord
from ahi.synthetic.scenarios import Scenario
from ahi.synthetic.splits import SplitAssignment
from ahi.synthetic.truth import GenerationFailure, TruthDiagnostics, TruthRecord


@dataclass(frozen=True, slots=True)
class SyntheticDataset:
    """Truth, observations, splits and provenance for one generator run."""

    config: GeneratorConfig
    configurations: tuple[NetworkParameters, ...]
    scenarios: tuple[Scenario, ...]
    truth: tuple[TruthRecord, ...]
    observations: tuple[ObservationRecord, ...]
    failures: tuple[GenerationFailure, ...]
    diagnostics: TruthDiagnostics
    solver: SolverInfo | None
    splits: SplitAssignment

    @property
    def dataset_id(self) -> str:
        """Stable identifier derived from the generator configuration."""

        return f"AHI-SYN-WP03-{config_hash(self.config)[:12]}"
