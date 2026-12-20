"""Generate, export and reopen a small WP03 synthetic dataset.

Usage:
    $env:PYTHONPATH = "src"
    .venv\\Scripts\\python.exe examples\\generate_synthetic_dataset.py `
        --output artifacts\\synthetic-example
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ahi.synthetic import (
    GeneratorConfig,
    NetworkFamily,
    ObservationConfig,
    ScenarioConfig,
    SplitConfig,
    generate_dataset,
)
from ahi.synthetic.export import read_observations, read_truth


def build_example_config() -> GeneratorConfig:
    """Return a small multi-family example configuration."""

    return GeneratorConfig(
        scenarios=ScenarioConfig(
            seed=7,
            families=(
                NetworkFamily.SINGLE_PUMP,
                NetworkFamily.PARALLEL_IDENTICAL,
                NetworkFamily.PARALLEL_DISSIMILAR,
            ),
            configurations_per_family=1,
            trajectories_per_configuration=2,
            timestamps_per_trajectory=3,
        ),
        observations=ObservationConfig(
            seed=11,
            masked_sensor_ids=("S-LOSS-PIPE",),
            outage_probability=0.5,
            delay_probability=0.5,
        ),
        splits=SplitConfig(seed=13),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts") / "synthetic-example",
        help="Directory for the five generated artifacts.",
    )
    args = parser.parse_args()

    report = generate_dataset(build_example_config(), args.output)
    truth = read_truth(args.output / "truth.parquet")
    observations = read_observations(args.output / "observations.parquet")
    manifest = json.loads(
        (args.output / "generator_manifest.json").read_text(encoding="utf-8")
    )

    print(json.dumps(report.to_dict(), indent=2))
    print(f"reopened truth rows: {truth.num_rows}")
    print(f"reopened observation rows: {observations.num_rows}")
    print(f"synthetic: {manifest['synthetic']}")
    print(f"EPANET version: {manifest['solver']['epanet_version']}")
    print(f"outputs: {args.output}")


if __name__ == "__main__":
    main()
