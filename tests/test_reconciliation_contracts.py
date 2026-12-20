"""WP05 observation contracts and sparse-data policies."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from ahi.calibration import RejectionReason
from ahi.errors import ValidationError
from ahi.reconciliation import (
    SUPPORTED_UNITS,
    FreshnessPolicy,
    ReconciliationConfig,
    ReconciliationResult,
    ReconciliationStatus,
    ValidationSummary,
    assess_observations,
    from_observation_record,
    network_elements_from_windows,
)
from ahi.synthetic import SplitName
from reconciliation_support import (
    add_observation,
    delay_arrivals,
    set_quality,
    small_dataset,
    split_windows,
)


@pytest.fixture(scope="module")
def dataset():
    return small_dataset()


@pytest.fixture(scope="module")
def windows(dataset):
    return split_windows(dataset, SplitName.TRAIN)


def _assess(windows, config: ReconciliationConfig | None = None):
    elements = network_elements_from_windows(windows)
    observations = tuple(item for window in windows for item in window.observations)
    return assess_observations(observations, config or ReconciliationConfig(), elements)


def test_missing_masked_and_outage_quality_is_preserved(windows) -> None:
    for quality in ("missing", "masked", "outage"):
        assessments = _assess(set_quality(windows, quality))
        assert assessments
        assert all(item.status is ReconciliationStatus.UNAVAILABLE for item in assessments)
        assert all(item.reason == f"quality_{quality}" for item in assessments)
        assert not any(item.usable for item in assessments)


def test_arrival_time_does_not_replace_event_time(windows) -> None:
    original_events = [item.event_timestamp for window in windows for item in window.observations]
    delayed = delay_arrivals(windows, timedelta(hours=2))
    delayed_events = [item.event_timestamp for window in delayed for item in window.observations]
    assessments = _assess(delayed)

    assert delayed_events == original_events
    assert assessments
    assert all(item.status is ReconciliationStatus.LATE for item in assessments)
    assert all(item.reason == "arrival_after_as_of" for item in assessments)


def test_event_after_decision_time_is_late(windows) -> None:
    earliest = min(item.event_timestamp for window in windows for item in window.observations)
    config = ReconciliationConfig(freshness=FreshnessPolicy(as_of=earliest - timedelta(seconds=1)))
    assessments = _assess(windows, config)
    assert all(item.status is ReconciliationStatus.LATE for item in assessments)
    assert all(item.reason == "event_after_as_of" for item in assessments)


def test_stale_observations_are_explicit(windows) -> None:
    config = ReconciliationConfig(freshness=FreshnessPolicy(max_age_s=1.0))
    assessments = _assess(windows, config)
    stale = [item for item in assessments if item.status is ReconciliationStatus.STALE]
    assert stale
    assert all(item.reason == "observation_too_old" for item in stale)
    assert all(item.age_s is not None and item.age_s > 1.0 for item in stale)


def test_invalid_unit_and_missing_source_are_explicit(windows) -> None:
    bad_unit = tuple(
        replace(
            window,
            observations=tuple(replace(item, unit="furlong") for item in window.observations),
        )
        for window in windows
    )
    assessments = _assess(bad_unit)
    assert all(item.status is ReconciliationStatus.INVALID for item in assessments)
    assert all("unsupported_unit" in (item.reason or "") for item in assessments)

    no_source = tuple(
        replace(
            window,
            observations=tuple(replace(item, source="") for item in window.observations),
        )
        for window in windows
    )
    assessments = _assess(no_source)
    assert all(item.status is ReconciliationStatus.INVALID for item in assessments)
    assert all(item.reason == "missing_source" for item in assessments)


def test_inapplicable_element_is_explicit(windows) -> None:
    mutated = tuple(
        replace(
            window,
            observations=tuple(
                replace(item, element_id="DOES-NOT-EXIST") for item in window.observations
            ),
        )
        for window in windows
    )
    assessments = _assess(mutated)
    assert all(item.status is ReconciliationStatus.INVALID for item in assessments)
    assert all(item.reason == "element_not_applicable" for item in assessments)
    assert all(not item.applicable for item in assessments)


def test_duplicate_observations_keep_one_deterministic_keeper(windows) -> None:
    source = windows[0].observations[0]
    duplicate = replace(source, observation_id=source.observation_id + "-DUP")
    mutated = add_observation(windows, 0, duplicate)
    assessments = {item.observation_id: item for item in _assess(mutated)}

    assert assessments[source.observation_id].status is ReconciliationStatus.VALID
    assert assessments[duplicate.observation_id].status is ReconciliationStatus.DUPLICATE
    assert assessments[duplicate.observation_id].duplicate_of == source.observation_id


def test_conflicting_observations_are_all_excluded(windows) -> None:
    source = windows[0].observations[0]
    conflicting = replace(
        source,
        observation_id=source.observation_id + "-CONFLICT",
        value=source.value + 100.0 * max(source.noise_sigma, 1.0e-9),
    )
    mutated = add_observation(windows, 0, conflicting)
    assessments = {item.observation_id: item for item in _assess(mutated)}

    for observation_id in (source.observation_id, conflicting.observation_id):
        item = assessments[observation_id]
        assert item.status is ReconciliationStatus.CONFLICTING
        assert not item.usable
        assert item.conflicting_with


def test_different_sensors_with_identical_values_are_both_valid(windows) -> None:
    source = windows[0].observations[0]
    second = replace(
        source,
        sensor_id=source.sensor_id + "-B",
        observation_id=source.observation_id + "-B",
    )
    assessments = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(source, second)),))
    }

    assert assessments[source.observation_id].status is ReconciliationStatus.VALID
    assert assessments[second.observation_id].status is ReconciliationStatus.VALID
    assert assessments[source.observation_id].usable
    assert assessments[second.observation_id].usable
    assert (
        assessments[source.observation_id].sensor_id != assessments[second.observation_id].sensor_id
    )


def test_different_sensors_within_tolerance_are_both_valid(windows) -> None:
    source = windows[0].observations[0]
    second = replace(
        source,
        sensor_id=source.sensor_id + "-B",
        observation_id=source.observation_id + "-B",
        value=source.value + source.noise_sigma,
    )
    assessments = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(source, second)),))
    }

    assert assessments[source.observation_id].status is ReconciliationStatus.VALID
    assert assessments[second.observation_id].status is ReconciliationStatus.VALID


def test_different_sensors_with_conflicting_values_are_excluded(windows) -> None:
    source = windows[0].observations[0]
    second = replace(
        source,
        sensor_id=source.sensor_id + "-B",
        observation_id=source.observation_id + "-B",
        value=source.value + 100.0 * max(source.noise_sigma, 1.0e-9),
    )
    assessments = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(source, second)),))
    }

    assert assessments[source.observation_id].status is ReconciliationStatus.CONFLICTING
    assert assessments[second.observation_id].status is ReconciliationStatus.CONFLICTING
    assert not assessments[source.observation_id].usable
    assert not assessments[second.observation_id].usable


def test_same_sensor_different_configurations_are_not_duplicates(windows) -> None:
    source = windows[0].observations[0]
    first = replace(
        source,
        observation_id=source.observation_id + "-CFG-A",
        configuration_id=source.configuration_id + "-A",
    )
    second = replace(
        source,
        observation_id=source.observation_id + "-CFG-B",
        configuration_id=source.configuration_id + "-B",
    )
    assessments = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(first, second)),))
    }

    assert assessments[first.observation_id].status is ReconciliationStatus.VALID
    assert assessments[second.observation_id].status is ReconciliationStatus.VALID
    assert assessments[first.observation_id].usable
    assert assessments[second.observation_id].usable
    assert assessments[first.observation_id].duplicate_of is None
    assert assessments[second.observation_id].duplicate_of is None


def test_same_sensor_different_configurations_are_not_a_single_conflict(windows) -> None:
    source = windows[0].observations[0]
    first = replace(
        source,
        observation_id=source.observation_id + "-CFG-A",
        configuration_id=source.configuration_id + "-A",
    )
    second = replace(
        source,
        observation_id=source.observation_id + "-CFG-B",
        configuration_id=source.configuration_id + "-B",
        value=source.value + 100.0 * max(source.noise_sigma, 1.0e-9),
    )
    assessments = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(first, second)),))
    }

    assert assessments[first.observation_id].status is ReconciliationStatus.VALID
    assert assessments[second.observation_id].status is ReconciliationStatus.VALID
    assert not assessments[first.observation_id].conflicting_with
    assert not assessments[second.observation_id].conflicting_with


def test_same_configuration_and_physical_identity_keeps_duplicate_policy(windows) -> None:
    source = windows[0].observations[0]
    duplicate = replace(source, observation_id=source.observation_id + "-DUP")
    assessments = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(source, duplicate)),))
    }

    assert assessments[source.observation_id].status is ReconciliationStatus.VALID
    assert assessments[duplicate.observation_id].status is ReconciliationStatus.DUPLICATE
    assert assessments[duplicate.observation_id].duplicate_of == source.observation_id


def test_same_configuration_and_physical_identity_keeps_conflict_policy(windows) -> None:
    source = windows[0].observations[0]
    conflicting = replace(
        source,
        observation_id=source.observation_id + "-CONFLICT",
        value=source.value + 100.0 * max(source.noise_sigma, 1.0e-9),
    )
    assessments = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(source, conflicting)),))
    }

    for observation_id in (source.observation_id, conflicting.observation_id):
        item = assessments[observation_id]
        assert item.status is ReconciliationStatus.CONFLICTING
        assert not item.usable
        assert item.conflicting_with


def test_unit_is_part_of_physical_identity(windows, monkeypatch) -> None:
    # The current unit contract permits only one unit per quantity.  Extending
    # it for this test proves that the identity key itself is unit-sensitive
    # rather than relying on an unsupported unit being discarded first.
    monkeypatch.setitem(SUPPORTED_UNITS, "pressure", frozenset({"m", "kPa"}))
    source = next(item for item in windows[0].observations if item.quantity == "pressure")
    first = replace(source, observation_id=source.observation_id + "-M", unit="m")
    second = replace(source, observation_id=source.observation_id + "-KPA", unit="kPa")
    assessments = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(first, second)),))
    }

    assert assessments[first.observation_id].status is ReconciliationStatus.VALID
    assert assessments[second.observation_id].status is ReconciliationStatus.VALID
    assert assessments[first.observation_id].duplicate_of is None
    assert assessments[second.observation_id].duplicate_of is None
    assert not assessments[first.observation_id].conflicting_with
    assert not assessments[second.observation_id].conflicting_with


def test_reversed_input_order_keeps_deterministic_resolution(windows) -> None:
    source = windows[0].observations[0]
    duplicate = replace(source, observation_id=source.observation_id + "-DUP")
    forward = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(source, duplicate)),))
    }
    reversed_input = {
        item.observation_id: item
        for item in _assess((replace(windows[0], observations=(duplicate, source)),))
    }

    assert forward[source.observation_id].status is ReconciliationStatus.VALID
    assert forward[duplicate.observation_id].status is ReconciliationStatus.DUPLICATE
    assert forward == reversed_input


def test_result_contract_requires_reasons_and_validation() -> None:
    with pytest.raises(ValidationError, match="abstention"):
        ReconciliationResult(
            "P",
            ReconciliationStatus.PHYSICALLY_INCONSISTENT,
            None,
            (),
            (),
            (),
        )
    reasons = ReconciliationResult(
        "P",
        ReconciliationStatus.PHYSICALLY_INCONSISTENT,
        None,
        (),
        (),
        (),
        abstention_reasons=(RejectionReason.RESIDUAL_TOO_LARGE,),
    )
    assert reasons.abstention_reasons
    with pytest.raises(ValidationError, match="withheld validation"):
        ReconciliationResult("P", ReconciliationStatus.RECONCILED, None, (), (), ())
    accepted = ReconciliationResult(
        "P",
        ReconciliationStatus.RECONCILED,
        None,
        (),
        (),
        (),
        validation=ValidationSummary(3, 0.1, 0.2, (), True),
    )
    assert accepted.status is ReconciliationStatus.RECONCILED


def test_conversion_preserves_the_source_record(dataset) -> None:
    record = dataset.observations[0]
    converted = from_observation_record(record)

    assert converted.observation_id == record.observation_id
    assert converted.value == record.value
    assert converted.unit == record.unit
    assert converted.event_timestamp == record.event_timestamp
    assert converted.arrival_timestamp == record.arrival_timestamp
    assert converted.quality == record.quality
    assert converted.noise_sigma == record.noise_sigma
    assert converted.bias == record.bias
    assert converted.source == record.source


def test_policy_assessment_is_deterministic(windows) -> None:
    first = _assess(windows)
    second = _assess(windows)
    assert [item.to_dict() for item in first] == [item.to_dict() for item in second]
