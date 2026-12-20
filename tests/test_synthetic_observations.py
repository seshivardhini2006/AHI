"""WP03 observation generation: imperfections never touch simulated truth."""

from __future__ import annotations

import random
import statistics
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from ahi.synthetic import (
    NetworkFamily,
    ObservationConfig,
    ObservationRecord,
    TruthRecord,
    build_dataset,
    generate_observations,
    sensor_specs_for,
)
from ahi.synthetic.observations import apply_observation_error
from synthetic_support import FAST_CONFIG


@pytest.fixture(scope="module")
def dataset():
    return build_dataset(FAST_CONFIG)


def test_observation_generation_is_reproducible(dataset) -> None:
    first = generate_observations(dataset.truth, dataset.scenarios, FAST_CONFIG.observations)
    second = generate_observations(dataset.truth, dataset.scenarios, FAST_CONFIG.observations)
    assert [row.to_row() for row in first] == [row.to_row() for row in second]
    assert first


def test_observations_do_not_alter_truth(dataset) -> None:
    before = [row.to_row() for row in dataset.truth]
    generate_observations(dataset.truth, dataset.scenarios, FAST_CONFIG.observations)
    after = [row.to_row() for row in dataset.truth]
    assert after == before


def test_error_statistics_match_configured_noise_and_bias() -> None:
    rng = random.Random(2026)
    bias = -0.4
    sigma = 0.25
    residuals = [
        apply_observation_error(10.0, bias=bias, sigma=sigma, rng=rng) - 10.0 for _ in range(20_000)
    ]
    assert statistics.fmean(residuals) == pytest.approx(bias, abs=0.01)
    assert statistics.stdev(residuals) == pytest.approx(sigma, rel=0.03)


def test_static_masks_and_outages_are_recorded(dataset) -> None:
    config = ObservationConfig(
        seed=5,
        masked_sensor_ids=("S-LOSS-PIPE",),
        outage_probability=1.0,
        outage_points=2,
        dropout_probability=0.0,
        delay_probability=0.0,
    )
    observations = generate_observations(dataset.truth, dataset.scenarios, config)

    masked = [row for row in observations if row.sensor_id == "S-LOSS-PIPE"]
    assert masked
    assert all(row.quality == "masked" for row in masked)
    assert all(row.value is None for row in masked)
    assert all(row.missing_reason == "static_sensor_mask" for row in masked)

    outage = [row for row in observations if row.quality == "outage"]
    assert outage
    assert all(row.value is None for row in outage)
    assert all(row.missing_reason == "temporary_sensor_outage" for row in outage)
    assert all(row.outage_id is not None for row in outage)
    assert len({row.outage_id for row in outage}) == len(dataset.scenarios)


def test_event_and_arrival_timestamps_are_distinct_and_ordered(dataset) -> None:
    config = ObservationConfig(
        seed=9,
        delay_probability=1.0,
        max_delay_s=60.0,
        dropout_probability=0.0,
        outage_probability=0.0,
    )
    observations = generate_observations(dataset.truth, dataset.scenarios, config)

    assert all(row.arrival_timestamp >= row.event_timestamp for row in observations)
    good = [row for row in observations if row.quality == "good"]
    assert good
    assert any(row.delay_s > 0.0 for row in good)
    for row in good:
        assert row.delay_s >= 0.0
        assert row.arrival_timestamp == row.event_timestamp + timedelta(seconds=row.delay_s)
    delayed = [row for row in good if row.delay_s > 0.0]
    assert all(row.arrival_timestamp > row.event_timestamp for row in delayed)


def test_delayed_observation_uses_event_truth_not_future_truth() -> None:
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=5)
    scenario = SimpleNamespace(
        family=NetworkFamily.SINGLE_PUMP,
        scenario_id="SCN-ONE",
        configuration_id="CFG-ONE",
        operating_points=(SimpleNamespace(timestamp=t0), SimpleNamespace(timestamp=t1)),
    )

    def truth_row(timestamp: datetime, head_m: float) -> TruthRecord:
        return TruthRecord(
            timestamp=timestamp,
            scenario_id="SCN-ONE",
            configuration_id="CFG-ONE",
            family="single_pump",
            trajectory_kind="step",
            element_type="reservoir",
            element_id="R",
            head_m=head_m,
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
        (truth_row(t0, 10.0), truth_row(t1, 100.0)),
        (scenario,),  # type: ignore[arg-type]
        config,
    )

    source = [row for row in observations if row.sensor_id == "S-HEAD-SOURCE"]
    assert [row.value for row in source] == [10.0, 100.0]
    assert source[0].arrival_timestamp > t0
    # A 120 s maximum delay cannot reach the next 300 s event.
    assert source[0].arrival_timestamp < t1


def test_observation_schema_exposes_no_hidden_truth() -> None:
    fields = set(ObservationRecord.__dataclass_fields__)
    forbidden = {
        "demand_m3_s",
        "source_head_m",
        "speed",
        "pump_curve",
        "head_gain_m",
        "motor_efficiency",
        "drive_efficiency",
        "shaft_power_w",
        "hydraulic_power_w",
    }
    assert not fields & forbidden
    for required in (
        "sensor_id",
        "quantity",
        "value",
        "unit",
        "event_timestamp",
        "arrival_timestamp",
        "quality",
        "bias",
        "noise_sigma",
        "scenario_id",
        "source",
    ):
        assert required in fields


def test_sensor_sets_are_family_specific(dataset) -> None:
    single = next(
        scenario for scenario in dataset.scenarios if scenario.family is NetworkFamily.SINGLE_PUMP
    )
    parallel = next(
        scenario
        for scenario in dataset.scenarios
        if scenario.family is NetworkFamily.PARALLEL_IDENTICAL
    )
    single_ids = {spec.sensor_id for spec in sensor_specs_for(single, FAST_CONFIG.observations)}
    parallel_ids = {spec.sensor_id for spec in sensor_specs_for(parallel, FAST_CONFIG.observations)}
    assert "S-FLOW-PU" in single_ids
    assert "S-FLOW-PB" not in single_ids
    assert {"S-FLOW-PA", "S-FLOW-PB"} <= parallel_ids
