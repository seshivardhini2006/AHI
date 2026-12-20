"""WP03 leakage-safe group splits."""

from __future__ import annotations

import pytest

from ahi.synthetic import SplitName, assign_splits, build_configurations, build_scenarios
from synthetic_support import LEAKAGE_CONFIG


@pytest.fixture(scope="module")
def split_inputs():
    configurations = build_configurations(LEAKAGE_CONFIG.scenarios)
    scenarios = build_scenarios(LEAKAGE_CONFIG.scenarios, configurations)
    return configurations, scenarios


def test_split_assignment_is_reproducible(split_inputs) -> None:
    configurations, scenarios = split_inputs
    first = assign_splits(configurations, scenarios, LEAKAGE_CONFIG.splits)
    second = assign_splits(configurations, scenarios, LEAKAGE_CONFIG.splits)

    assert first.to_dict() == second.to_dict()
    assert first.split_seed == LEAKAGE_CONFIG.splits.seed
    assert first.strategy == "group_by_configuration_before_windowing"


def test_every_configuration_and_scenario_has_exactly_one_split(split_inputs) -> None:
    configurations, scenarios = split_inputs
    assignment = assign_splits(configurations, scenarios, LEAKAGE_CONFIG.splits)

    assert set(assignment.groups) == {item.configuration_id for item in configurations}
    assert set(assignment.scenarios) == {item.scenario_id for item in scenarios}
    assert sum(assignment.counts.values()) == len(scenarios)
    assert sum(assignment.group_counts.values()) == len(configurations)
    assert set(assignment.groups.values()) == set(SplitName)


def test_no_configuration_or_parent_trajectory_leaks_between_splits(split_inputs) -> None:
    configurations, scenarios = split_inputs
    assignment = assign_splits(configurations, scenarios, LEAKAGE_CONFIG.splits)

    seen_configurations: dict[str, SplitName] = {}
    for configuration_id, split in assignment.groups.items():
        assert configuration_id not in seen_configurations
        seen_configurations[configuration_id] = split

    seen_parents: dict[str, SplitName] = {}
    for scenario in scenarios:
        split = assignment.scenarios[scenario.scenario_id]
        assert split == assignment.groups[scenario.configuration_id]
        previous = seen_parents.setdefault(scenario.parent_trajectory_id, split)
        assert previous == split

    by_configuration: dict[str, set[SplitName]] = {}
    for scenario in scenarios:
        by_configuration.setdefault(scenario.configuration_id, set()).add(
            assignment.scenarios[scenario.scenario_id]
        )
    assert all(len(values) == 1 for values in by_configuration.values())
    assert all(assignment.leakage_checks.values())


def test_no_normalization_statistics_are_produced(split_inputs) -> None:
    configurations, scenarios = split_inputs
    manifest = assign_splits(configurations, scenarios, LEAKAGE_CONFIG.splits).to_dict()

    assert manifest["normalization_statistics"] == "not_computed"
    assert manifest["test_data_used_for_preprocessing"] is False
    assert "test" not in manifest["counts"] or manifest["counts"]["test"] >= 1
