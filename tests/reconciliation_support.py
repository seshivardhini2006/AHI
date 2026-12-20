"""Shared fixtures and mutators for WP05 reconciliation tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from ahi.reconciliation import ReconciliationWindow, SparseObservation
from ahi.synthetic import (
    GeneratorConfig,
    NetworkFamily,
    ObservationConfig,
    ScenarioConfig,
    SplitConfig,
    SplitName,
    build_dataset,
)

SMALL_CONFIG = GeneratorConfig(
    scenarios=ScenarioConfig(
        seed=8,
        families=(NetworkFamily.SINGLE_PUMP,),
        configurations_per_family=3,
        trajectories_per_configuration=1,
        timestamps_per_trajectory=2,
    ),
    observations=ObservationConfig(
        seed=9,
        dropout_probability=0.0,
        outage_probability=0.0,
        delay_probability=0.0,
    ),
    splits=SplitConfig(seed=10),
)


def small_dataset():
    """A three-configuration single-family dataset with train/validation/test."""

    return build_dataset(SMALL_CONFIG)


def split_windows(dataset, split: SplitName) -> tuple[ReconciliationWindow, ...]:
    """Return reconciliation windows for one group-level split."""

    from ahi.reconciliation import windows_from_dataset

    return windows_from_dataset(dataset, split=split)


def filter_quantities(
    windows: tuple[ReconciliationWindow, ...],
    quantities: frozenset[str],
) -> tuple[ReconciliationWindow, ...]:
    """Keep only observations of the requested physical quantities."""

    return tuple(
        replace(
            window,
            observations=tuple(
                observation
                for observation in window.observations
                if observation.quantity in quantities
            ),
        )
        for window in windows
        if any(observation.quantity in quantities for observation in window.observations)
    )


def map_values(
    windows: tuple[ReconciliationWindow, ...],
    function,
) -> tuple[ReconciliationWindow, ...]:
    """Apply a value transform to every observation (source rows are immutable)."""

    return tuple(
        replace(
            window,
            observations=tuple(
                replace(observation, value=function(observation))
                if observation.value is not None
                else observation
                for observation in window.observations
            ),
        )
        for window in windows
    )


def set_quality(
    windows: tuple[ReconciliationWindow, ...],
    quality: str,
) -> tuple[ReconciliationWindow, ...]:
    """Replace every observation's quality (for mask/outage tests)."""

    return tuple(
        replace(
            window,
            observations=tuple(
                replace(observation, quality=quality) for observation in window.observations
            ),
        )
        for window in windows
    )


def delay_arrivals(
    windows: tuple[ReconciliationWindow, ...],
    delta: timedelta,
) -> tuple[ReconciliationWindow, ...]:
    """Push every arrival timestamp later without changing event time."""

    return tuple(
        replace(
            window,
            observations=tuple(
                replace(
                    observation,
                    arrival_timestamp=observation.arrival_timestamp + delta,
                )
                for observation in window.observations
            ),
        )
        for window in windows
    )


def add_observation(
    windows: tuple[ReconciliationWindow, ...],
    window_index: int,
    observation: SparseObservation,
) -> tuple[ReconciliationWindow, ...]:
    """Append a raw observation to one window (for duplicate/conflict tests)."""

    updated = list(windows)
    window = updated[window_index]
    updated[window_index] = replace(window, observations=(*window.observations, observation))
    return tuple(updated)
