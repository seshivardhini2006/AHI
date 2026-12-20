"""Synthetic sensor observations derived from simulated truth.

Observations are generated *after* truth and never feed back into it.  Each
observation row contains only a measured value and measurement metadata: no
hidden physical parameter and no future truth value is exposed.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from ahi.synthetic.config import ObservationConfig, derive_seed
from ahi.synthetic.scenarios import Scenario
from ahi.synthetic.truth import TruthRecord
from ahi.synthetic.types import NetworkFamily, ObservationQuality

OBSERVATION_PROVENANCE = "synthetic_observation"

_QUANTITY_FIELD: dict[str, str] = {
    "pressure": "pressure_m",
    "head": "head_m",
    "flow": "flow_m3_s",
    "power": "electrical_power_w",
    "head_loss": "head_loss_m",
}


@dataclass(frozen=True, slots=True)
class SensorSpec:
    """Static definition of one synthetic sensor."""

    sensor_id: str
    quantity: str
    element_type: str
    element_id: str
    unit: str
    noise_sigma: float
    bias: float = 0.0
    resolution: float | None = None


@dataclass(frozen=True, slots=True)
class ObservationRecord:
    """One imperfect synthetic observation."""

    observation_id: str
    sensor_id: str
    scenario_id: str
    configuration_id: str
    quantity: str
    element_type: str
    element_id: str
    value: float | None
    unit: str
    event_timestamp: datetime
    arrival_timestamp: datetime
    quality: str
    missing_reason: str | None
    outage_id: str | None
    noise_model: str | None
    noise_sigma: float
    bias: float
    delay_s: float
    source: str = OBSERVATION_PROVENANCE
    unit_system: str = "SI"

    def to_row(self) -> dict[str, object]:
        """Return a column-name to value mapping for Parquet export."""

        return {
            "observation_id": self.observation_id,
            "sensor_id": self.sensor_id,
            "scenario_id": self.scenario_id,
            "configuration_id": self.configuration_id,
            "quantity": self.quantity,
            "element_type": self.element_type,
            "element_id": self.element_id,
            "value": self.value,
            "unit": self.unit,
            "event_timestamp": self.event_timestamp,
            "arrival_timestamp": self.arrival_timestamp,
            "quality": self.quality,
            "missing_reason": self.missing_reason,
            "outage_id": self.outage_id,
            "noise_model": self.noise_model,
            "noise_sigma": self.noise_sigma,
            "bias": self.bias,
            "delay_s": self.delay_s,
            "source": self.source,
            "unit_system": self.unit_system,
        }


def _sensor_templates(
    scenario: Scenario,
) -> tuple[tuple[str, str, str, str, str, float, float | None], ...]:
    """Return (id, quantity, element type, element id, unit, sigma, resolution)."""

    family = scenario.family
    pipe_id = "P" if family is NetworkFamily.SINGLE_PUMP else "PD"
    templates: list[tuple[str, str, str, str, str, float, float | None]] = [
        ("S-PRESS-DELIVERY", "pressure", "junction", "J", "m", 0.25, 0.01),
        ("S-HEAD-SOURCE", "head", "reservoir", "R", "m", 0.15, 0.01),
        ("S-FLOW-PIPE", "flow", "pipe", pipe_id, "m3/s", 4.0e-4, 1.0e-5),
        ("S-LOSS-PIPE", "head_loss", "pipe", pipe_id, "m", 0.02, 0.001),
    ]
    if family is NetworkFamily.SINGLE_PUMP:
        templates.extend(
            [
                ("S-FLOW-PU", "flow", "pump", "PU", "m3/s", 4.0e-4, 1.0e-5),
                ("S-HEAD-PU", "head", "pump", "PU", "m", 0.15, 0.01),
                ("S-POWER-PU", "power", "pump", "PU", "W", 80.0, 1.0),
            ]
        )
    else:
        templates.extend(
            [
                ("S-FLOW-PA", "flow", "pump", "PA", "m3/s", 4.0e-4, 1.0e-5),
                ("S-FLOW-PB", "flow", "pump", "PB", "m3/s", 4.0e-4, 1.0e-5),
                ("S-HEAD-PA", "head", "pump", "PA", "m", 0.15, 0.01),
                ("S-POWER-PA", "power", "pump", "PA", "W", 80.0, 1.0),
            ]
        )
    return tuple(templates)


def sensor_specs_for(scenario: Scenario, config: ObservationConfig) -> tuple[SensorSpec, ...]:
    """Build the deterministic sensor set (including static bias) for a scenario."""

    specs: list[SensorSpec] = []
    for sensor_id, quantity, element_type, element_id, unit, sigma, resolution in sorted(
        _sensor_templates(scenario)
    ):
        rng = random.Random(derive_seed(config.seed, scenario.scenario_id, sensor_id, "bias"))
        bias = rng.uniform(-config.bias_scale * sigma, config.bias_scale * sigma)
        specs.append(
            SensorSpec(
                sensor_id=sensor_id,
                quantity=quantity,
                element_type=element_type,
                element_id=element_id,
                unit=unit,
                noise_sigma=sigma,
                bias=bias,
                resolution=resolution,
            )
        )
    return tuple(specs)


def apply_observation_error(
    truth_value: float,
    *,
    bias: float,
    sigma: float,
    rng: random.Random,
    resolution: float | None = None,
    noise_enabled: bool = True,
) -> float:
    """Apply bias and Gaussian noise to one truth value.

    This helper is deliberately one-directional: it never sees or returns
    anything except the measured value plus its configured error.
    """

    noise = rng.gauss(0.0, sigma) if noise_enabled and sigma > 0.0 else 0.0
    value = truth_value + bias + noise
    if resolution is not None and resolution > 0.0:
        value = round(value / resolution) * resolution
    return round(value, 9)


def _truth_lookup(
    records: tuple[TruthRecord, ...],
) -> dict[tuple[str, str, datetime, str, str], TruthRecord]:
    """Index truth by scenario, configuration, timestamp and element.

    ``scenario_id`` and ``configuration_id`` are part of the key: scenarios
    share a timestamp grid and element IDs, so omitting them would let one
    scenario's truth overwrite another's.
    """

    return {
        (
            row.scenario_id,
            row.configuration_id,
            row.timestamp,
            row.element_type,
            row.element_id,
        ): row
        for row in records
    }


def _truth_value(record: TruthRecord | None, quantity: str) -> float | None:
    if record is None:
        return None
    attribute = _QUANTITY_FIELD.get(quantity)
    if attribute is None:
        return None
    value = getattr(record, attribute)
    return None if value is None else float(value)


def generate_observations(
    truth: tuple[TruthRecord, ...],
    scenarios: tuple[Scenario, ...],
    config: ObservationConfig,
) -> tuple[ObservationRecord, ...]:
    """Generate deterministic imperfect observations for every scenario."""

    lookup = _truth_lookup(truth)
    observations: list[ObservationRecord] = []

    for scenario in scenarios:
        specs = sensor_specs_for(scenario, config)
        timestamps = [point.timestamp for point in scenario.operating_points]
        outage_sensor: str | None = None
        outage_start = 0
        outage_end = 0
        outage_id: str | None = None
        if specs and timestamps:
            outage_rng = random.Random(derive_seed(config.seed, scenario.scenario_id, "outage"))
            if outage_rng.random() < config.outage_probability:
                outage_sensor = specs[outage_rng.randrange(len(specs))].sensor_id
                outage_start = outage_rng.randrange(len(timestamps))
                outage_end = min(outage_start + config.outage_points, len(timestamps))
                outage_id = f"OUT-{scenario.scenario_id}-{outage_sensor}-{outage_start:03d}"

        counter = 0
        for index, timestamp in enumerate(timestamps):
            for sensor in specs:
                counter += 1
                rng = random.Random(
                    derive_seed(
                        config.seed,
                        scenario.scenario_id,
                        sensor.sensor_id,
                        timestamp.isoformat(),
                    )
                )
                # Draw in a fixed order regardless of the outcome so that a
                # mask or outage never shifts another observation's noise.
                dropped = rng.random() < config.dropout_probability
                delayed = rng.random() < config.delay_probability
                delay_s = rng.uniform(0.0, config.max_delay_s) if delayed else 0.0

                record = lookup.get(
                    (
                        scenario.scenario_id,
                        scenario.configuration_id,
                        timestamp,
                        sensor.element_type,
                        sensor.element_id,
                    )
                )
                truth_value = _truth_value(record, sensor.quantity)

                quality = ObservationQuality.GOOD
                missing_reason: str | None = None
                if sensor.sensor_id in config.masked_sensor_ids:
                    quality = ObservationQuality.MASKED
                    missing_reason = "static_sensor_mask"
                elif outage_sensor == sensor.sensor_id and outage_start <= index < outage_end:
                    quality = ObservationQuality.OUTAGE
                    missing_reason = "temporary_sensor_outage"
                elif truth_value is None:
                    quality = ObservationQuality.UNAVAILABLE
                    missing_reason = "truth_value_unavailable"
                elif dropped:
                    quality = ObservationQuality.MISSING
                    missing_reason = "random_dropout"

                if quality is ObservationQuality.GOOD:
                    assert truth_value is not None
                    value = apply_observation_error(
                        truth_value,
                        bias=sensor.bias,
                        sigma=sensor.noise_sigma,
                        rng=rng,
                        resolution=sensor.resolution,
                        noise_enabled=config.noise_enabled,
                    )
                    noise_model = "gaussian"
                else:
                    value = None
                    noise_model = None
                    delay_s = 0.0

                observations.append(
                    ObservationRecord(
                        observation_id=(f"{scenario.scenario_id}-OBS-{counter:05d}"),
                        sensor_id=sensor.sensor_id,
                        scenario_id=scenario.scenario_id,
                        configuration_id=scenario.configuration_id,
                        quantity=sensor.quantity,
                        element_type=sensor.element_type,
                        element_id=sensor.element_id,
                        value=value,
                        unit=sensor.unit,
                        event_timestamp=timestamp,
                        arrival_timestamp=timestamp + timedelta(seconds=delay_s),
                        quality=quality.value,
                        missing_reason=missing_reason,
                        outage_id=outage_id if quality is ObservationQuality.OUTAGE else None,
                        noise_model=noise_model,
                        noise_sigma=sensor.noise_sigma,
                        bias=sensor.bias,
                        delay_s=delay_s,
                    )
                )

    return tuple(observations)
