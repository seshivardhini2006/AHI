"""FX04: dissimilar parallel pump curves sharing a common head."""

from __future__ import annotations

import math

import pytest

from ahi.simulation import EpanetAdapter
from support import quadratic_curve, station_network

DEMAND_M3_S = 0.06


def _equal_head_split(
    demand_m3_s: float,
    *,
    shutoff_a: float,
    coefficient_a: float,
    shutoff_b: float,
    coefficient_b: float,
) -> tuple[float, float]:
    """Solve H_A(Q_A) = H_B(Q_B) with Q_A + Q_B = demand by bisection."""

    def residual(flow_a: float) -> float:
        flow_b = demand_m3_s - flow_a
        head_a = shutoff_a - coefficient_a * flow_a**2
        head_b = shutoff_b - coefficient_b * flow_b**2
        return head_a - head_b

    lower = 0.0
    upper = demand_m3_s
    for _ in range(200):
        midpoint = 0.5 * (lower + upper)
        if residual(midpoint) > 0.0:
            lower = midpoint
        else:
            upper = midpoint
    flow_a = 0.5 * (lower + upper)
    return flow_a, demand_m3_s - flow_a


def test_fx04_dissimilar_curves_with_equal_shutoff_split_by_flow_coefficient() -> None:
    curve_a = quadratic_curve(45.0, 6000.0)
    curve_b = quadratic_curve(45.0, 4000.0)
    result = EpanetAdapter().simulate(station_network(curve_a=curve_a, curve_b=curve_b))

    expected_flow_a = DEMAND_M3_S * math.sqrt(4000.0) / (math.sqrt(6000.0) + math.sqrt(4000.0))
    expected_flow_b = DEMAND_M3_S - expected_flow_a
    expected_head = 45.0 - 6000.0 * expected_flow_a**2

    pump_a = result.pumps["PA"]
    pump_b = result.pumps["PB"]
    assert pump_a.flow_m3_s == pytest.approx(expected_flow_a, abs=1e-7)
    assert pump_b.flow_m3_s == pytest.approx(expected_flow_b, abs=1e-7)
    assert pump_a.flow_m3_s + pump_b.flow_m3_s == pytest.approx(DEMAND_M3_S, abs=1e-7)
    assert pump_a.head_gain_m == pytest.approx(expected_head, abs=1e-6)
    assert pump_b.head_gain_m == pytest.approx(expected_head, abs=1e-6)
    assert pump_a.head_gain_m == pytest.approx(pump_b.head_gain_m, abs=1e-6)

    # The steeper curve carries less flow; total flow is not a sum of ratings.
    assert pump_a.flow_m3_s < pump_b.flow_m3_s
    assert result.feasibility.is_feasible


def test_fx04_dissimilar_shutoff_heads_satisfy_equal_head_and_total_flow() -> None:
    curve_a = quadratic_curve(45.0, 6000.0)
    curve_b = quadratic_curve(35.0, 4000.0)
    result = EpanetAdapter().simulate(station_network(curve_a=curve_a, curve_b=curve_b))

    expected_flow_a, expected_flow_b = _equal_head_split(
        DEMAND_M3_S,
        shutoff_a=45.0,
        coefficient_a=6000.0,
        shutoff_b=35.0,
        coefficient_b=4000.0,
    )
    expected_head = 45.0 - 6000.0 * expected_flow_a**2

    pump_a = result.pumps["PA"]
    pump_b = result.pumps["PB"]
    assert pump_a.flow_m3_s == pytest.approx(expected_flow_a, abs=1e-6)
    assert pump_b.flow_m3_s == pytest.approx(expected_flow_b, abs=1e-6)
    assert pump_a.flow_m3_s + pump_b.flow_m3_s == pytest.approx(DEMAND_M3_S, abs=1e-6)
    assert pump_a.head_gain_m == pytest.approx(expected_head, abs=1e-5)
    assert pump_b.head_gain_m == pytest.approx(expected_head, abs=1e-5)
    assert pump_a.flow_m3_s > pump_b.flow_m3_s
