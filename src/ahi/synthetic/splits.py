"""Leakage-safe, reproducible dataset splits for WP03.

Splits are assigned to physical configuration groups before any trajectory is
considered, so no parent trajectory or configuration can appear in more than
one split.  Only split metadata is produced; no model is trained.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from ahi.synthetic.config import SplitConfig
from ahi.synthetic.networks import NetworkParameters
from ahi.synthetic.scenarios import Scenario
from ahi.synthetic.types import SplitName

SPLIT_STRATEGY = "group_by_configuration_before_windowing"


@dataclass(frozen=True, slots=True)
class SplitAssignment:
    """Group-level split metadata with explicit leakage checks."""

    split_seed: int
    strategy: str
    groups: Mapping[str, SplitName]
    scenarios: Mapping[str, SplitName]
    counts: Mapping[str, int]
    group_counts: Mapping[str, int]
    leakage_checks: Mapping[str, bool]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-able representation for the split manifest."""

        return {
            "split_seed": self.split_seed,
            "strategy": self.strategy,
            "groups": {key: value.value for key, value in sorted(self.groups.items())},
            "scenarios": {key: value.value for key, value in sorted(self.scenarios.items())},
            "counts": dict(sorted(self.counts.items())),
            "group_counts": dict(sorted(self.group_counts.items())),
            "leakage_checks": dict(sorted(self.leakage_checks.items())),
            "normalization_statistics": "not_computed",
            "test_data_used_for_preprocessing": False,
        }


def _split_sizes(count: int, config: SplitConfig) -> tuple[int, int, int]:
    """Return (train, validation, test) group counts for a group total."""

    if count <= 0:
        return 0, 0, 0
    if count == 1:
        return 1, 0, 0
    if count == 2:
        return 1, 1, 0
    test = max(1, round(count * (1.0 - config.train_fraction - config.validation_fraction)))
    validation = max(1, round(count * config.validation_fraction))
    train = count - validation - test
    while train < 1:
        if test > validation and test > 1:
            test -= 1
        elif validation > 1:
            validation -= 1
        else:
            test -= 1
        train = count - validation - test
    return train, validation, test


def assign_splits(
    configurations: tuple[NetworkParameters, ...],
    scenarios: tuple[Scenario, ...],
    config: SplitConfig,
) -> SplitAssignment:
    """Assign configurations and their trajectories to train/validation/test."""

    group_ids = sorted({parameters.configuration_id for parameters in configurations})
    shuffled = list(group_ids)
    random.Random(config.seed).shuffle(shuffled)

    train, validation, _test = _split_sizes(len(shuffled), config)
    groups: dict[str, SplitName] = {}
    for index, group_id in enumerate(shuffled):
        if index < train:
            groups[group_id] = SplitName.TRAIN
        elif index < train + validation:
            groups[group_id] = SplitName.VALIDATION
        else:
            groups[group_id] = SplitName.TEST

    scenario_splits: dict[str, SplitName] = {}
    for scenario in scenarios:
        if scenario.configuration_id not in groups:
            raise ValueError(
                f"Scenario {scenario.scenario_id!r} references unknown configuration "
                f"{scenario.configuration_id!r}"
            )
        scenario_splits[scenario.scenario_id] = groups[scenario.configuration_id]

    # Explicit overlap checks: a configuration or parent trajectory must not
    # appear under more than one split label.
    config_to_splits: dict[str, set[SplitName]] = {}
    for group_id, split in groups.items():
        config_to_splits.setdefault(group_id, set()).add(split)
    parent_to_splits: dict[str, set[SplitName]] = {}
    for scenario in scenarios:
        parent_to_splits.setdefault(scenario.parent_trajectory_id, set()).add(
            scenario_splits[scenario.scenario_id]
        )
    leakage_checks = {
        "no_configuration_in_multiple_splits": not any(
            len(splits) > 1 for splits in config_to_splits.values()
        ),
        "no_parent_trajectory_in_multiple_splits": not any(
            len(splits) > 1 for splits in parent_to_splits.values()
        ),
        "scenario_matches_configuration_split": all(
            scenario_splits[scenario.scenario_id] == groups[scenario.configuration_id]
            for scenario in scenarios
        ),
    }
    failed = [name for name, passed in leakage_checks.items() if not passed]
    if failed:
        raise ValueError(f"Split leakage check failed: {', '.join(failed)}")

    counts = {
        split.value: sum(1 for value in scenario_splits.values() if value is split)
        for split in SplitName
    }
    group_counts = {
        split.value: sum(1 for value in groups.values() if value is split) for split in SplitName
    }
    return SplitAssignment(
        split_seed=config.seed,
        strategy=SPLIT_STRATEGY,
        groups=groups,
        scenarios=scenario_splits,
        counts=counts,
        group_counts=group_counts,
        leakage_checks=leakage_checks,
    )
