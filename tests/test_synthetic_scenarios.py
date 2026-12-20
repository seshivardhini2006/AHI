"""WP03 scenario generation: determinism, physical validity and failure recording."""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import timedelta

import pytest

from ahi.domain import PumpState
from ahi.domain.validation import validate_network
from ahi.synthetic import (
    GENERATOR_VERSION,
    NetworkFamily,
    ScenarioConfig,
    TrajectoryKind,
    build_configurations,
    build_dataset,
    build_scenarios,
    generate_truth,
)
from ahi.synthetic.networks import with_envelope
from ahi.synthetic.truth import build_network_for_point
from synthetic_support import FAST_CONFIG


@pytest.fixture(scope="module")
def dataset():
    return build_dataset(FAST_CONFIG)


def _scenarios():
    configurations = build_configurations(FAST_CONFIG.scenarios)
    return configurations, build_scenarios(FAST_CONFIG.scenarios, configurations)


def test_configurations_and_scenarios_are_reproducible() -> None:
    configurations_a, scenarios_a = _scenarios()
    configurations_b = build_configurations(FAST_CONFIG.scenarios)
    scenarios_b = build_scenarios(FAST_CONFIG.scenarios, configurations_b)

    assert [item.to_dict() for item in configurations_a] == [
        item.to_dict() for item in configurations_b
    ]
    assert [item.to_dict() for item in scenarios_a] == [item.to_dict() for item in scenarios_b]
    assert all(item.generator_version == GENERATOR_VERSION for item in scenarios_a)
    assert all(item.seed >= 0 for item in scenarios_a)


def test_generated_configurations_and_trajectories_pass_domain_validation() -> None:
    _, scenarios = _scenarios()
    assert scenarios
    for scenario in scenarios:
        for point in scenario.operating_points:
            network = build_network_for_point(scenario, point)
            validate_network(network)
            assert network.pumps
            assert network.nodes


def test_trajectory_points_respect_configured_ranges_and_timestamps() -> None:
    _, scenarios = _scenarios()
    ranges = FAST_CONFIG.scenarios.ranges
    for scenario in scenarios:
        nominal = scenario.parameters.nominal_demand_m3_s
        previous = None
        for point in scenario.operating_points:
            assert ranges.source_head_m[0] <= point.source_head_m <= ranges.source_head_m[1]
            assert ranges.speed_ratio[0] <= point.speed <= ranges.speed_ratio[1]
            assert nominal * ranges.demand_scale[0] - 1e-12 <= point.demand_m3_s
            assert point.demand_m3_s <= nominal * ranges.demand_scale[1] + 1e-12
            if previous is not None:
                assert point.timestamp - previous == timedelta(
                    seconds=FAST_CONFIG.scenarios.interval_s
                )
            previous = point.timestamp


def test_all_supported_trajectory_kinds_are_generatable() -> None:
    config = ScenarioConfig(
        seed=31,
        configurations_per_family=1,
        trajectories_per_configuration=7,
        timestamps_per_trajectory=3,
    )
    scenarios = build_scenarios(config, build_configurations(config))
    kinds = {scenario.trajectory_kind for scenario in scenarios}

    assert set(TrajectoryKind) <= kinds
    for scenario in scenarios:
        for point in scenario.operating_points:
            validate_network(build_network_for_point(scenario, point))


def test_speed_and_status_change_trajectories_run_in_the_solver() -> None:
    config = ScenarioConfig(
        seed=31,
        configurations_per_family=1,
        trajectories_per_configuration=7,
        timestamps_per_trajectory=2,
    )
    scenarios = build_scenarios(config, build_configurations(config))
    selected = (
        next(item for item in scenarios if item.trajectory_kind is TrajectoryKind.SPEED_CHANGE),
        next(item for item in scenarios if item.trajectory_kind is TrajectoryKind.STATUS_CHANGE),
    )

    result = generate_truth(selected)

    assert not result.failures
    assert result.records
    pump_rows = [row for row in result.records if row.element_type == "pump"]
    assert any(row.speed is not None and row.speed < 1.0 for row in pump_rows)
    assert any(row.pump_state == "standby" for row in pump_rows)


def test_solver_failure_is_recorded_and_not_emitted_as_truth() -> None:
    _, scenarios = _scenarios()
    single = next(item for item in scenarios if item.family is NetworkFamily.SINGLE_PUMP)
    stopped_point = replace(single.operating_points[0], state_a=PumpState.STOPPED)
    stopped = replace(single, operating_points=(stopped_point,))

    result = generate_truth((stopped,))

    assert result.failures
    assert all(failure.reason == "simulation_error" for failure in result.failures)
    assert result.records == ()
    assert result.diagnostics.points_attempted == 1
    assert result.diagnostics.points_failed == 1
    assert result.diagnostics.points_accepted == 0


def test_envelope_violation_is_recorded_as_rejection() -> None:
    _, scenarios = _scenarios()
    scenario = next(item for item in scenarios if item.family is NetworkFamily.PARALLEL_IDENTICAL)
    tightened = replace(
        scenario,
        parameters=with_envelope(scenario.parameters, max_flow_a_m3_s=1.0e-4),
    )

    result = generate_truth((tightened,))

    assert result.failures
    assert all(failure.reason == "operating_limit_violation" for failure in result.failures)
    assert all("pump_outside_envelope" in failure.message for failure in result.failures)
    assert result.records == ()


_TRUTH_NUMBERS = (
    "speed",
    "flow_m3_s",
    "head_m",
    "pressure_m",
    "head_gain_m",
    "head_loss_m",
    "velocity_m_s",
    "hydraulic_power_w",
    "pump_efficiency",
    "shaft_power_w",
    "motor_efficiency",
    "drive_efficiency",
    "electrical_power_w",
)


def test_truth_records_are_finite_and_physically_consistent(dataset) -> None:
    assert dataset.truth
    assert not dataset.failures
    element_types = {record.element_type for record in dataset.truth}
    assert {"network", "pump", "pipe", "junction", "reservoir"} <= element_types

    for record in dataset.truth:
        for name in _TRUTH_NUMBERS:
            value = getattr(record, name)
            if value is not None:
                assert math.isfinite(value), f"{name} is not finite in {record}"
        if record.element_type == "pump":
            assert record.flow_m3_s is not None and 0.0 <= record.flow_m3_s < 1.0
            assert record.head_gain_m is not None and 0.0 <= record.head_gain_m < 1000.0
            assert record.pump_state in {"running", "stopped", "standby"}
            assert record.speed is not None and 0.75 <= record.speed <= 1.0
            if record.hydraulic_power_w is not None:
                assert 0.0 <= record.hydraulic_power_w < 1.0e7
        if record.element_type == "junction":
            assert record.pressure_m is not None
            assert -1000.0 < record.pressure_m < 1000.0
            assert record.pressure_ok is not None
        assert record.unit_system == "SI"
        assert record.provenance == "synthetic_simulated_truth"


def test_electrical_power_respects_efficiency_boundaries(dataset) -> None:
    pump_rows = [record for record in dataset.truth if record.element_type == "pump"]
    assert pump_rows
    assert any(row.electrical_power_w is not None for row in pump_rows)

    for row in pump_rows:
        assert row.drive_type in {"direct_motor", "vfd"}
        if row.drive_type == "vfd":
            assert row.motor_efficiency is not None
            assert row.drive_efficiency is not None
        else:
            assert row.drive_efficiency is None
        if row.electrical_power_w is not None:
            assert row.motor_efficiency is not None
            assert row.pump_efficiency is not None
            assert row.shaft_power_w is not None
            assert row.electrical_power_w >= row.shaft_power_w


def test_no_pump_row_infers_electrical_power_from_the_head_curve(dataset) -> None:
    for row in dataset.truth:
        if row.element_type != "pump":
            continue
        if row.pump_efficiency is None:
            assert row.electrical_power_w is None
        if row.motor_efficiency is None:
            assert row.electrical_power_w is None
