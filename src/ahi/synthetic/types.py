"""Shared enumerations for the WP03 synthetic data factory."""

from __future__ import annotations

from enum import StrEnum


class NetworkFamily(StrEnum):
    """Supported Stage 2 pumping-network families."""

    SINGLE_PUMP = "single_pump"
    PARALLEL_IDENTICAL = "parallel_identical"
    PARALLEL_DISSIMILAR = "parallel_dissimilar"


class TrajectoryKind(StrEnum):
    """Causal operating-trajectory shapes."""

    CONSTANT = "constant"
    STEP = "step"
    RAMP = "ramp"
    MULTI_STEP = "multi_step"
    SOURCE_CHANGE = "source_change"
    SPEED_CHANGE = "speed_change"
    STATUS_CHANGE = "status_change"


class ElementType(StrEnum):
    """Element categories represented in the long-format truth table."""

    NETWORK = "network"
    PUMP = "pump"
    PIPE = "pipe"
    JUNCTION = "junction"
    RESERVOIR = "reservoir"


class ObservationQuality(StrEnum):
    """Quality label of one synthetic sensor observation."""

    GOOD = "good"
    MISSING = "missing"
    MASKED = "masked"
    OUTAGE = "outage"
    UNAVAILABLE = "unavailable"


class SplitName(StrEnum):
    """Dataset split names."""

    TRAIN = "train"
    VALIDATION = "validation"
    TEST = "test"
