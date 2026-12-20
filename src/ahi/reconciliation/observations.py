"""Observation normalization and explicit sparse-data policies for WP05.

Event time describes the physical state; arrival time describes availability.
Neither is substituted for the other.  Missing, masked, outage, stale, late,
duplicate, conflicting and invalid observations remain explicitly labelled.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from ahi.reconciliation.types import (
    SUPPORTED_UNITS,
    ObservationAssessment,
    ReconciliationConfig,
    ReconciliationStatus,
    ReconciliationWindow,
    SparseObservation,
)
from ahi.synthetic.observations import ObservationRecord

_QUALITY_STATUS: dict[str, tuple[ReconciliationStatus, str]] = {
    "missing": (ReconciliationStatus.UNAVAILABLE, "quality_missing"),
    "masked": (ReconciliationStatus.UNAVAILABLE, "quality_masked"),
    "outage": (ReconciliationStatus.UNAVAILABLE, "quality_outage"),
    "unavailable": (ReconciliationStatus.UNAVAILABLE, "quality_unavailable"),
}


def from_observation_record(record: ObservationRecord) -> SparseObservation:
    """Convert a frozen WP03 observation record without changing it."""

    return SparseObservation(
        observation_id=record.observation_id,
        sensor_id=record.sensor_id,
        scenario_id=record.scenario_id,
        configuration_id=record.configuration_id,
        quantity=record.quantity,
        element_type=record.element_type,
        element_id=record.element_id,
        value=record.value,
        unit=record.unit,
        event_timestamp=record.event_timestamp,
        arrival_timestamp=record.arrival_timestamp,
        quality=record.quality,
        source=record.source,
        noise_sigma=record.noise_sigma,
        bias=record.bias,
        provenance=f"{record.source}:{record.sensor_id}",
    )


def network_elements_from_windows(
    windows: tuple[ReconciliationWindow, ...],
) -> dict[str, frozenset[str]]:
    """Collect element IDs by type across the supplied windows."""

    elements: dict[str, set[str]] = {}
    for window in windows:
        for node in window.network.nodes:
            elements.setdefault(node.kind.value, set()).add(node.id)
        for pipe in window.network.pipes:
            elements.setdefault("pipe", set()).add(pipe.id)
        for pump in window.network.pumps:
            elements.setdefault("pump", set()).add(pump.id)
        for station in window.network.stations:
            elements.setdefault("station", set()).add(station.id)
    return {key: frozenset(value) for key, value in elements.items()}


def _as_of(
    observations: tuple[SparseObservation, ...], config: ReconciliationConfig
) -> datetime | None:
    if config.freshness.as_of is not None:
        return config.freshness.as_of
    if not observations:
        return None
    return max(observation.event_timestamp for observation in observations)


def assess_observations(
    observations: tuple[SparseObservation, ...],
    config: ReconciliationConfig,
    elements: Mapping[str, frozenset[str]],
) -> tuple[ObservationAssessment, ...]:
    """Apply freshness, applicability, duplicate and conflict policies."""

    as_of = _as_of(observations, config)
    preliminary: dict[str, ObservationAssessment] = {}

    for observation in observations:
        status = ReconciliationStatus.VALID
        usable = True
        reason: str | None = None
        applicable = True
        age_s: float | None = None

        quality = _QUALITY_STATUS.get(observation.quality)
        if observation.quality != "good":
            if quality is None:
                status, reason = ReconciliationStatus.INVALID, f"quality_{observation.quality}"
            else:
                status, reason = quality
            usable = False
        elif observation.value is None:
            status, reason, usable = ReconciliationStatus.UNAVAILABLE, "missing_value", False
        elif as_of is not None and observation.event_timestamp > as_of:
            status, reason, usable = ReconciliationStatus.LATE, "event_after_as_of", False
        elif (
            as_of is not None
            and config.freshness.require_arrival_before_as_of
            and observation.arrival_timestamp > as_of
        ):
            status, reason, usable = ReconciliationStatus.LATE, "arrival_after_as_of", False
        else:
            if as_of is not None:
                age_s = (as_of - observation.event_timestamp).total_seconds()
                if age_s > config.freshness.max_age_s:
                    status, reason, usable = (
                        ReconciliationStatus.STALE,
                        "observation_too_old",
                        False,
                    )
            if usable and observation.unit not in SUPPORTED_UNITS[observation.quantity]:
                status, reason, usable = (
                    ReconciliationStatus.INVALID,
                    f"unsupported_unit:{observation.unit}",
                    False,
                )
            if usable and not observation.source:
                status, reason, usable = (
                    ReconciliationStatus.INVALID,
                    "missing_source",
                    False,
                )
            if usable:
                known = elements.get(observation.element_type, frozenset())
                if observation.element_id not in known:
                    applicable = False
                    status, reason, usable = (
                        ReconciliationStatus.INVALID,
                        "element_not_applicable",
                        False,
                    )

        preliminary[observation.observation_id] = ObservationAssessment(
            observation_id=observation.observation_id,
            sensor_id=observation.sensor_id,
            status=status,
            usable=usable,
            age_s=age_s,
            applicable=applicable,
            reason=reason,
        )

    def key(observation: SparseObservation) -> tuple[object, ...]:
        """Physical identity of a measurement, independent of sensor identity.

        Configuration distinguishes parallel/alternative operating
        configurations, and unit keeps otherwise identical numeric values from
        different measurement conventions in separate groups.
        """

        return (
            observation.scenario_id,
            observation.configuration_id,
            observation.event_timestamp,
            observation.element_type,
            observation.element_id,
            observation.quantity,
            observation.unit,
        )

    groups: dict[tuple[object, ...], list[SparseObservation]] = {}
    for observation in observations:
        if preliminary[observation.observation_id].usable:
            groups.setdefault(key(observation), []).append(observation)

    resolved = dict(preliminary)
    for group in groups.values():
        ordered = sorted(group, key=lambda item: item.observation_id)
        values = [item.value for item in ordered if item.value is not None]
        tolerance = config.conflicts.conflict_tolerance_sigma * max(
            item.noise_sigma for item in ordered
        )
        if len(values) >= 2 and max(values) - min(values) > max(tolerance, 1.0e-12):
            ids = tuple(item.observation_id for item in ordered)
            for item in ordered:
                resolved[item.observation_id] = ObservationAssessment(
                    observation_id=item.observation_id,
                    sensor_id=item.sensor_id,
                    status=ReconciliationStatus.CONFLICTING,
                    usable=False,
                    age_s=resolved[item.observation_id].age_s,
                    applicable=resolved[item.observation_id].applicable,
                    reason="conflicting_measurements",
                    conflicting_with=tuple(other for other in ids if other != item.observation_id),
                )
            continue
        by_sensor: dict[str, list[SparseObservation]] = {}
        for item in ordered:
            by_sensor.setdefault(item.sensor_id, []).append(item)
        for sensor_group in by_sensor.values():
            keeper = sensor_group[0]
            for duplicate in sensor_group[1:]:
                resolved[duplicate.observation_id] = ObservationAssessment(
                    observation_id=duplicate.observation_id,
                    sensor_id=duplicate.sensor_id,
                    status=ReconciliationStatus.DUPLICATE,
                    usable=False,
                    age_s=resolved[duplicate.observation_id].age_s,
                    applicable=resolved[duplicate.observation_id].applicable,
                    reason=f"duplicate_of:{keeper.observation_id}",
                    duplicate_of=keeper.observation_id,
                )

    return tuple(resolved[observation.observation_id] for observation in observations)


def usable_observations(
    observations: tuple[SparseObservation, ...],
    assessments: tuple[ObservationAssessment, ...],
) -> tuple[SparseObservation, ...]:
    """Return observations whose policy outcome is usable."""

    usable_ids = {item.observation_id for item in assessments if item.usable}
    return tuple(item for item in observations if item.observation_id in usable_ids)
