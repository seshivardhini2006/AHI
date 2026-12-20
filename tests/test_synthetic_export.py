"""WP03 dataset export: required artifacts, schemas, provenance and reopening."""

from __future__ import annotations

import json
import re

import pytest

from ahi.synthetic import GENERATOR_VERSION, generate_dataset
from ahi.synthetic.export import (
    OBSERVATION_COLUMNS,
    REQUIRED_FILES,
    TRUTH_COLUMNS,
    read_observations,
    read_truth,
)
from synthetic_support import FAST_CONFIG


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    output = tmp_path_factory.mktemp("wp03-export")
    report = generate_dataset(FAST_CONFIG, output)
    return report, output


def _manifest(output):
    return json.loads((output / "generator_manifest.json").read_text(encoding="utf-8"))


def test_required_artifacts_exist_and_reopen(exported) -> None:
    report, output = exported
    for name in REQUIRED_FILES:
        assert (output / name).is_file(), name

    truth = read_truth(output / "truth.parquet")
    observations = read_observations(output / "observations.parquet")

    assert truth.schema.names == list(TRUTH_COLUMNS)
    assert observations.schema.names == list(OBSERVATION_COLUMNS)
    assert truth.num_rows == len(report.dataset.truth)
    assert observations.num_rows == len(report.dataset.observations)
    assert truth.num_rows > 0
    assert observations.num_rows > 0
    assert str(truth.schema.field("timestamp").type) == "timestamp[us, tz=UTC]"
    assert str(observations.schema.field("event_timestamp").type) == "timestamp[us, tz=UTC]"
    assert str(observations.schema.field("arrival_timestamp").type) == "timestamp[us, tz=UTC]"


def test_graph_json_is_physical_and_explicitly_synthetic(exported) -> None:
    report, output = exported
    graph = json.loads((output / "graph.json").read_text(encoding="utf-8"))

    assert graph["synthetic"] is True
    assert graph["unit_system"] == "SI"
    assert graph["generator"]["version"] == GENERATOR_VERSION
    assert {item["configuration_id"] for item in graph["configurations"]} == {
        item.configuration_id for item in report.dataset.configurations
    }
    assert {item["scenario_id"] for item in graph["scenarios"]} == {
        item.scenario_id for item in report.dataset.scenarios
    }
    assert all(item["topology"]["nodes"] for item in graph["configurations"])
    assert all(item["topology"]["pipes"] for item in graph["configurations"])
    assert "tanks" in graph["excluded_capabilities"]
    assert "transient hydraulics" in graph["excluded_capabilities"]


def test_manifest_records_versions_seeds_hashes_and_counts(exported) -> None:
    report, output = exported
    manifest = _manifest(output)

    assert manifest["synthetic"] is True
    assert manifest["generator"]["version"] == GENERATOR_VERSION
    assert manifest["seeds"] == {
        "scenario_seed": FAST_CONFIG.scenarios.seed,
        "observation_seed": FAST_CONFIG.observations.seed,
        "split_seed": FAST_CONFIG.splits.seed,
    }
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", manifest["configuration_hash"])
    assert set(manifest["configuration_hashes"]) == {
        item.configuration_id for item in report.dataset.configurations
    }
    assert manifest["solver"]["epanet_version"] == "2.2.0"
    assert manifest["solver"]["headloss_model"] == "D-W"
    assert manifest["dependencies"]["pyarrow"]
    assert manifest["counts"]["truth_rows"] == len(report.dataset.truth)
    assert manifest["counts"]["observation_rows"] == len(report.dataset.observations)
    assert manifest["counts"]["failures"] == 0
    assert manifest["provenance"]["truth"] == "synthetic_simulated_truth"
    assert manifest["provenance"]["observations"] == "synthetic_observation"
    assert manifest["units"] == "SI"
    assert manifest["numerical_diagnostics"]["points_accepted"] > 0


def test_exported_rows_keep_units_labels_and_stable_ids(exported) -> None:
    report, output = exported
    truth_rows = read_truth(output / "truth.parquet").to_pylist()
    observation_rows = read_observations(output / "observations.parquet").to_pylist()
    known_scenarios = {item.scenario_id for item in report.dataset.scenarios}

    assert all(row["unit_system"] == "SI" for row in truth_rows)
    assert all(row["provenance"] == "synthetic_simulated_truth" for row in truth_rows)
    assert {row["scenario_id"] for row in truth_rows} <= known_scenarios
    assert all(row["timestamp"] is not None for row in truth_rows)

    assert all(row["source"] == "synthetic_observation" for row in observation_rows)
    assert all(row["unit_system"] == "SI" for row in observation_rows)
    assert {row["scenario_id"] for row in observation_rows} <= known_scenarios
    assert all(row["unit"] in {"m", "m3/s", "W"} for row in observation_rows)
    assert all(row["arrival_timestamp"] >= row["event_timestamp"] for row in observation_rows)
    assert all(
        row["quality"] in {"good", "missing", "masked", "outage", "unavailable"}
        for row in observation_rows
    )


def test_split_manifest_is_group_level_and_complete(exported) -> None:
    report, output = exported
    manifest = json.loads((output / "split_manifest.json").read_text(encoding="utf-8"))

    assert manifest["split_seed"] == FAST_CONFIG.splits.seed
    assert manifest["strategy"] == "group_by_configuration_before_windowing"
    assert all(manifest["leakage_checks"].values())
    assert sum(manifest["counts"].values()) == len(report.dataset.scenarios)
    assert set(manifest["scenarios"]) == {item.scenario_id for item in report.dataset.scenarios}
    assert manifest["normalization_statistics"] == "not_computed"
    assert manifest["test_data_used_for_preprocessing"] is False
    for scenario in report.dataset.scenarios:
        assert (
            manifest["scenarios"][scenario.scenario_id]
            == manifest["groups"][scenario.configuration_id]
        )


def test_export_is_reproducible(tmp_path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    generate_dataset(FAST_CONFIG, first)
    generate_dataset(FAST_CONFIG, second)

    assert read_truth(first / "truth.parquet").equals(read_truth(second / "truth.parquet"))
    assert read_observations(first / "observations.parquet").equals(
        read_observations(second / "observations.parquet")
    )
    assert _manifest(first) == _manifest(second)
    for name in ("graph.json", "split_manifest.json"):
        assert json.loads((first / name).read_text(encoding="utf-8")) == json.loads(
            (second / name).read_text(encoding="utf-8")
        )
