"""End-to-end WP03 synthetic dataset generation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ahi.synthetic.config import GeneratorConfig
from ahi.synthetic.dataset import SyntheticDataset
from ahi.synthetic.export import ExportResult, export_dataset
from ahi.synthetic.observations import generate_observations
from ahi.synthetic.scenarios import build_configurations, build_scenarios
from ahi.synthetic.splits import SplitAssignment, assign_splits
from ahi.synthetic.truth import TruthGenerationResult, generate_truth


@dataclass(frozen=True, slots=True)
class GenerationReport:
    """Result of one end-to-end generation and export."""

    dataset: SyntheticDataset
    export: ExportResult

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able summary."""

        diagnostics = self.dataset.diagnostics
        return {
            "dataset_id": self.dataset.dataset_id,
            "outputs": self.export.to_dict(),
            "split_counts": dict(self.dataset.splits.counts),
            "scenarios": diagnostics.scenarios_total,
            "points_accepted": diagnostics.points_accepted,
            "points_failed": diagnostics.points_failed,
        }


def build_dataset(config: GeneratorConfig | None = None) -> SyntheticDataset:
    """Build truth, observations and splits without writing files."""

    effective = config or GeneratorConfig()
    configurations = build_configurations(effective.scenarios)
    scenarios = build_scenarios(effective.scenarios, configurations)
    truth: TruthGenerationResult = generate_truth(scenarios)
    observations = generate_observations(truth.records, scenarios, effective.observations)
    splits: SplitAssignment = assign_splits(configurations, scenarios, effective.splits)
    return SyntheticDataset(
        config=effective,
        configurations=configurations,
        scenarios=scenarios,
        truth=truth.records,
        observations=observations,
        failures=truth.failures,
        diagnostics=truth.diagnostics,
        solver=truth.solver,
        splits=splits,
    )


def generate_dataset(
    config: GeneratorConfig | None = None,
    output_dir: Path | str = Path("artifacts/synthetic"),
) -> GenerationReport:
    """Generate a dataset end to end and export the five required artifacts."""

    dataset = build_dataset(config)
    export = export_dataset(dataset, Path(output_dir))
    return GenerationReport(dataset=dataset, export=export)


__all__ = [
    "GenerationReport",
    "build_dataset",
    "generate_dataset",
]
