"""Regression tests for scenario-scoped truth lookup in WP03 observations.

These tests use several scenarios that share timestamps and element IDs.  With
an unscoped ``(timestamp, element_type, element_id)`` lookup, later scenarios
overwrite earlier ones and observations silently carry another scenario's
truth.  With noise and bias disabled the observed value must equal the
quantized truth of its own scenario exactly.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from ahi.synthetic import (
    GeneratorConfig,
    NetworkFamily,
    ObservationConfig,
    ScenarioConfig,
    SplitConfig,
    TruthRecord,
    build_dataset,
    generate_observations,
    sensor_specs_for,
)

INTEGRITY_CONFIG = GeneratorConfig(
    scenarios=ScenarioConfig(
        seed=55,
        families=(
            NetworkFamily.SINGLE_PUMP,
            NetworkFamily.PARALLEL_IDENTICAL,
            NetworkFamily.PARALLEL_DISSIMILAR,
        ),
        configurations_per_family=1,
        trajectories_per_configuration=1,
        timestamps_per_trajectory=3,
    ),
    observations=ObservationConfig(
        seed=77,
        noise_enabled=False,
        bias_scale=0.0,
        dropout_probability=0.0,
        delay_probability=0.0,
        outage_probability=0.0,
    ),
    splits=SplitConfig(seed=13),
)

_QUANTITY_FIELD = {
    "pressure": "pressure_m",
    "head": "head_m",
    "flow": "flow_m3_s",
    "power": "electrical_power_w",
    "head_loss": "head_loss_m",
}


@pytest.fixture(scope="module")
def dataset():
    return build_dataset(INTEGRITY_CONFIG)


def _truth_value(
    dataset,
    *,
    scenario_id: str,
    timestamp: datetime,
    element_type: str,
    element_id: str,
    quantity: str,
) -> float | None:
    matches = [
        row
        for row in dataset.truth
        if row.scenario_id == scenario_id
        and row.timestamp == timestamp
        and row.element_type == element_type
        and row.element_id == element_id
    ]
    if not matches:
        return None
    assert len(matches) == 1, (scenario_id, timestamp, element_type, element_id)
    value = getattr(matches[0], _QUANTITY_FIELD[quantity])
    return None if value is None else float(value)


def _quantized(value: float, resolution: float | None) -> float:
    if resolution is None:
        return round(value, 9)
    return round(round(value / resolution) * resolution, 9)


def _assert_observations_match_own_truth(dataset, config: ObservationConfig) -> int:
    observations = generate_observations(dataset.truth, dataset.scenarios, config)
    specs = {
        scenario.scenario_id: {spec.sensor_id: spec for spec in sensor_specs_for(scenario, config)}
        for scenario in dataset.scenarios
    }
    collisions = 0
    checked = 0
    for observation in observations:
        if observation.quality != "good":
            continue
        own = _truth_value(
            dataset,
            scenario_id=observation.scenario_id,
            timestamp=observation.event_timestamp,
            element_type=observation.element_type,
            element_id=observation.element_id,
            quantity=observation.quantity,
        )
        if own is None:
            continue
        spec = specs[observation.scenario_id][observation.sensor_id]
        assert observation.value == pytest.approx(_quantized(own, spec.resolution), abs=1e-9), (
            observation,
            own,
        )
        checked += 1
        for other in dataset.scenarios:
            if other.scenario_id == observation.scenario_id:
                continue
            other_value = _truth_value(
                dataset,
                scenario_id=other.scenario_id,
                timestamp=observation.event_timestamp,
                element_type=observation.element_type,
                element_id=observation.element_id,
                quantity=observation.quantity,
            )
            if other_value is None:
                continue
            if abs(other_value - own) <= 2.0 * (spec.resolution or 0.0):
                continue
            collisions += 1
            assert abs(observation.value - own) < abs(observation.value - other_value), (
                observation,
                own,
                other_value,
                other.scenario_id,
            )
    assert checked > 0
    return collisions


def test_every_good_observation_matches_its_own_scenario_truth(dataset) -> None:
    collisions = _assert_observations_match_own_truth(dataset, INTEGRITY_CONFIG.observations)
    # The dataset must actually contain overlapping keys with different truth,
    # otherwise the regression would pass trivially.
    assert collisions > 0


def test_no_observation_uses_another_scenarios_truth(dataset) -> None:
    observations = generate_observations(
        dataset.truth, dataset.scenarios, INTEGRITY_CONFIG.observations
    )
    for observation in observations:
        if observation.quality != "good":
            continue
        for other in dataset.scenarios:
            if other.scenario_id == observation.scenario_id:
                continue
            other_value = _truth_value(
                dataset,
                scenario_id=other.scenario_id,
                timestamp=observation.event_timestamp,
                element_type=observation.element_type,
                element_id=observation.element_id,
                quantity=observation.quantity,
            )
            if other_value is None:
                continue
            own = _truth_value(
                dataset,
                scenario_id=observation.scenario_id,
                timestamp=observation.event_timestamp,
                element_type=observation.element_type,
                element_id=observation.element_id,
                quantity=observation.quantity,
            )
            if own is None or abs(other_value - own) < 1.0e-6:
                continue
            assert observation.value != pytest.approx(other_value, abs=1.0e-6), (
                observation,
                other.scenario_id,
            )


def test_missing_masked_and_outage_behaviour_is_retained(dataset) -> None:
    config = ObservationConfig(
        seed=5,
        noise_enabled=False,
        bias_scale=0.0,
        masked_sensor_ids=("S-LOSS-PIPE",),
        outage_probability=1.0,
        outage_points=2,
        dropout_probability=0.0,
        delay_probability=0.0,
    )
    observations = generate_observations(dataset.truth, dataset.scenarios, config)

    masked = [row for row in observations if row.sensor_id == "S-LOSS-PIPE"]
    assert masked and all(row.quality == "masked" for row in masked)
    assert all(row.value is None and row.missing_reason == "static_sensor_mask" for row in masked)

    outage = [row for row in observations if row.quality == "outage"]
    assert outage and all(row.value is None for row in outage)
    assert all(row.outage_id is not None for row in outage)

    _assert_observations_match_own_truth(dataset, config)


def test_delayed_observation_uses_event_time_truth_across_scenarios() -> None:
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=5)

    def scenario(name: str) -> SimpleNamespace:
        return SimpleNamespace(
            family=NetworkFamily.SINGLE_PUMP,
            scenario_id=name,
            configuration_id=f"CFG-{name}",
            operating_points=(SimpleNamespace(timestamp=t0), SimpleNamespace(timestamp=t1)),
        )

    def truth_row(name: str, timestamp: datetime, head_m: float) -> TruthRecord:
        return TruthRecord(
            timestamp=timestamp,
            scenario_id=name,
            configuration_id=f"CFG-{name}",
            family="single_pump",
            trajectory_kind="step",
            element_type="reservoir",
            element_id="R",
            head_m=head_m,
        )

    truth = (
        truth_row("A", t0, 10.0),
        truth_row("A", t1, 100.0),
        truth_row("B", t0, 20.0),
        truth_row("B", t1, 200.0),
    )
    config = ObservationConfig(
        seed=3,
        noise_enabled=False,
        bias_scale=0.0,
        delay_probability=1.0,
        max_delay_s=120.0,
        dropout_probability=0.0,
        outage_probability=0.0,
    )
    observations = generate_observations(
        truth,
        (scenario("A"), scenario("B")),  # type: ignore[arg-type]
        config,
    )
    by_scenario = {
        name: [
            row
            for row in observations
            if row.scenario_id == name and row.sensor_id == "S-HEAD-SOURCE"
        ]
        for name in ("A", "B")
    }
    assert [row.value for row in by_scenario["A"]] == [10.0, 100.0]
    assert [row.value for row in by_scenario["B"]] == [20.0, 200.0]
    for rows in by_scenario.values():
        assert rows[0].arrival_timestamp > t0
        assert rows[0].arrival_timestamp < t1


def test_observation_generation_does_not_modify_truth(dataset) -> None:
    before = [row.to_row() for row in dataset.truth]
    generate_observations(dataset.truth, dataset.scenarios, INTEGRITY_CONFIG.observations)
    after = [row.to_row() for row in dataset.truth]
    assert after == before


def test_observation_output_is_deterministic(dataset) -> None:
    first = generate_observations(dataset.truth, dataset.scenarios, INTEGRITY_CONFIG.observations)
    second = generate_observations(dataset.truth, dataset.scenarios, INTEGRITY_CONFIG.observations)
    assert [row.to_row() for row in first] == [row.to_row() for row in second]
