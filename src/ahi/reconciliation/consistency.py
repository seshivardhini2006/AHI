"""Independent physical consistency checks for a reconciled Stage 2 state.

These checks recompute relationships from the AHI-owned simulation result; they
do not trust solver convergence as proof of physical consistency.
"""

from __future__ import annotations

from ahi.domain import Junction, Network
from ahi.engineering.constants import STANDARD_GRAVITY_M_S2, WATER_DENSITY_20C_KG_M3
from ahi.reconciliation.types import ConsistencyCheck
from ahi.simulation import SimulationResult

RHO = WATER_DENSITY_20C_KG_M3
G = STANDARD_GRAVITY_M_S2


def _check(
    check_id: str,
    element_type: str,
    element_id: str,
    residual: float | None,
    tolerance: float,
    unit: str,
    message: str = "",
) -> ConsistencyCheck:
    passed = residual is not None and abs(residual) <= tolerance
    return ConsistencyCheck(
        check_id=check_id,
        element_type=element_type,
        element_id=element_id,
        passed=passed,
        residual=residual,
        tolerance=tolerance,
        unit=unit,
        message=message,
    )


def check_physical_consistency(
    network: Network,
    result: SimulationResult,
    *,
    head_tolerance_m: float = 1.0e-6,
    flow_tolerance_m3_s: float = 1.0e-6,
) -> tuple[ConsistencyCheck, ...]:
    """Check pump, pipe, pressure and continuity relationships."""

    checks: list[ConsistencyCheck] = []
    heads = {key: value.head_m for key, value in result.junctions.items()} | {
        key: value.head_m for key, value in result.reservoirs.items()
    }

    for pump in result.pumps.values():
        checks.append(
            _check(
                "pump_head_gain_vs_terminal_heads",
                "pump",
                pump.id,
                pump.head_gain_m - (pump.discharge_head_m - pump.suction_head_m),
                head_tolerance_m,
                "m",
            )
        )
        if pump.hydraulic_power_w is not None:
            expected = RHO * G * pump.flow_m3_s * pump.head_gain_m
            checks.append(
                _check(
                    "pump_hydraulic_power_vs_rho_g_q_h",
                    "pump",
                    pump.id,
                    pump.hydraulic_power_w - expected,
                    max(1.0e-6, 1.0e-9 * abs(expected)),
                    "W",
                )
            )
        if pump.electrical_power_w is not None:
            boundary_ok = pump.motor_efficiency is not None and (
                pump.drive_type.value != "vfd" or pump.drive_efficiency is not None
            )
            checks.append(
                ConsistencyCheck(
                    check_id="pump_electrical_boundary",
                    element_type="pump",
                    element_id=pump.id,
                    passed=boundary_ok,
                    residual=None,
                    tolerance=0.0,
                    unit="dimensionless",
                    message=(
                        ""
                        if boundary_ok
                        else "Electrical power exists without the required motor/drive boundary"
                    ),
                )
            )

    for pipe in result.pipes.values():
        expected = heads[pipe.start_node_id] - heads[pipe.end_node_id]
        checks.append(
            _check(
                "pipe_head_loss_vs_node_heads",
                "pipe",
                pipe.id,
                pipe.head_loss_m - expected,
                head_tolerance_m,
                "m",
            )
        )

    node_by_id = network.node_by_id
    for junction in result.junctions.values():
        node = node_by_id.get(junction.id)
        if not isinstance(node, Junction):
            continue
        checks.append(
            _check(
                "junction_pressure_vs_head_minus_elevation",
                "junction",
                junction.id,
                junction.pressure_m - (junction.head_m - node.elevation_m),
                head_tolerance_m,
                "m",
            )
        )

    total_pump_flow = sum(pump.flow_m3_s for pump in result.pumps.values())
    total_demand = sum(junction.demand_m3_s for junction in result.junctions.values())
    checks.append(
        _check(
            "continuity_pump_flow_vs_demand",
            "network",
            result.network_id,
            total_pump_flow - total_demand,
            flow_tolerance_m3_s,
            "m3/s",
        )
    )
    reservoir_outflow = sum(item.net_outflow_m3_s for item in result.reservoirs.values())
    checks.append(
        _check(
            "continuity_reservoir_outflow_vs_pump_flow",
            "network",
            result.network_id,
            reservoir_outflow - total_pump_flow,
            flow_tolerance_m3_s,
            "m3/s",
        )
    )

    for violation in result.feasibility.violations:
        if violation.kind.value == "pump_outside_envelope":
            checks.append(
                ConsistencyCheck(
                    check_id="pump_operating_envelope",
                    element_type="pump",
                    element_id=violation.element_id,
                    passed=False,
                    residual=violation.actual,
                    tolerance=violation.limit,
                    unit=violation.unit,
                    message=violation.message,
                )
            )

    return tuple(checks)
