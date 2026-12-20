"""Shared configurations for WP03 synthetic data factory tests."""

from __future__ import annotations

from ahi.synthetic import (
    GeneratorConfig,
    NetworkFamily,
    ObservationConfig,
    ScenarioConfig,
    SplitConfig,
)

# Small but multi-family configuration: two families, one network each, one
# trajectory each, three timestamps.  Keeps solver runs in the test suite small
# while still exercising both pump topologies.
FAST_CONFIG = GeneratorConfig(
    scenarios=ScenarioConfig(
        seed=7,
        families=(NetworkFamily.SINGLE_PUMP, NetworkFamily.PARALLEL_IDENTICAL),
        configurations_per_family=1,
        trajectories_per_configuration=1,
        timestamps_per_trajectory=3,
    ),
    observations=ObservationConfig(
        seed=11,
        dropout_probability=0.1,
        delay_probability=0.5,
        outage_probability=0.5,
    ),
    splits=SplitConfig(seed=13),
)

# Six physical groups across all three families, two trajectories per group.
# Used for split/leakage checks; no solver runs are needed.
LEAKAGE_CONFIG = GeneratorConfig(
    scenarios=ScenarioConfig(
        seed=17,
        configurations_per_family=2,
        trajectories_per_configuration=2,
        timestamps_per_trajectory=2,
    ),
    observations=ObservationConfig(seed=23),
    splits=SplitConfig(seed=19),
)
