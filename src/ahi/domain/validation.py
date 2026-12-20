"""Structural and hydraulic topology validation for the AHI domain."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable
from typing import NoReturn

from ahi.domain.models import Junction, Network, Reservoir
from ahi.errors import NetworkValidationError


def _fail(message: str, code: str) -> NoReturn:
    raise NetworkValidationError(message, code=code)


def _unique_ids(network: Network) -> None:
    seen: dict[str, str] = {}
    groups: Iterable[tuple[str, Iterable[str]]] = (
        ("node", (node.id for node in network.nodes)),
        ("pipe", (pipe.id for pipe in network.pipes)),
        ("pump", (pump.id for pump in network.pumps)),
        ("station", (station.id for station in network.stations)),
    )
    for kind, ids in groups:
        for element_id in ids:
            previous = seen.get(element_id)
            if previous is not None:
                _fail(
                    f"Element id {element_id!r} is duplicated ({previous} and {kind})",
                    "duplicate_id",
                )
            seen[element_id] = kind


def _validate_references(network: Network) -> None:
    node_ids = {node.id for node in network.nodes}
    pumps_by_id = {pump.id: pump for pump in network.pumps}

    for pipe in network.pipes:
        if pipe.start_node_id not in node_ids:
            _fail(
                f"Pipe {pipe.id!r} references missing start node {pipe.start_node_id!r}",
                "missing_pipe_node",
            )
        if pipe.end_node_id not in node_ids:
            _fail(
                f"Pipe {pipe.id!r} references missing end node {pipe.end_node_id!r}",
                "missing_pipe_node",
            )

    for pump in network.pumps:
        if pump.suction_node_id not in node_ids:
            _fail(
                f"Pump {pump.id!r} references missing suction node {pump.suction_node_id!r}",
                "missing_pump_node",
            )
        if pump.discharge_node_id not in node_ids:
            _fail(
                f"Pump {pump.id!r} references missing discharge node {pump.discharge_node_id!r}",
                "missing_pump_node",
            )

    assigned_pumps: set[str] = set()
    for station in network.stations:
        if station.suction_header_id not in node_ids:
            _fail(
                f"Pump station {station.id!r} references missing suction header "
                f"{station.suction_header_id!r}",
                "missing_station_header",
            )
        if station.discharge_header_id not in node_ids:
            _fail(
                f"Pump station {station.id!r} references missing discharge header "
                f"{station.discharge_header_id!r}",
                "missing_station_header",
            )
        for pump_id in station.pump_ids:
            station_pump = pumps_by_id.get(pump_id)
            if station_pump is None:
                _fail(
                    f"Pump station {station.id!r} references missing pump {pump_id!r}",
                    "missing_station_pump",
                )
            if pump_id in assigned_pumps:
                _fail(
                    f"Pump {pump_id!r} is assigned to more than one station",
                    "duplicate_station_pump",
                )
            assigned_pumps.add(pump_id)
            if station_pump.suction_node_id != station.suction_header_id:
                _fail(
                    f"Pump {pump_id!r} suction does not match station "
                    f"{station.id!r} suction header",
                    "station_header_mismatch",
                )
            if station_pump.discharge_node_id != station.discharge_header_id:
                _fail(
                    f"Pump {pump_id!r} discharge does not match station "
                    f"{station.id!r} discharge header",
                    "station_header_mismatch",
                )


def _reachable_from_reservoirs(network: Network) -> set[str]:
    """Return nodes reachable from any reservoir.

    Pipes are traversable in both directions.  Pumps are traversable only from
    suction to discharge because Stage 2 models normal pumping operation, not
    reverse-flow pump/turbine behaviour.
    """

    adjacency: dict[str, list[str]] = defaultdict(list)
    for pipe in network.pipes:
        adjacency[pipe.start_node_id].append(pipe.end_node_id)
        adjacency[pipe.end_node_id].append(pipe.start_node_id)
    for pump in network.pumps:
        adjacency[pump.suction_node_id].append(pump.discharge_node_id)

    queue: deque[str] = deque()
    reachable: set[str] = set()
    for node in network.nodes:
        if isinstance(node, Reservoir):
            queue.append(node.id)
            reachable.add(node.id)
    while queue:
        current = queue.popleft()
        for neighbour in adjacency[current]:
            if neighbour not in reachable:
                reachable.add(neighbour)
                queue.append(neighbour)
    return reachable


def _validate_topology(network: Network) -> None:
    reachable = _reachable_from_reservoirs(network)
    for node in network.nodes:
        if isinstance(node, Junction) and node.id not in reachable:
            code = "disconnected_demand" if node.demand_m3_s > 0.0 else "disconnected_node"
            _fail(
                f"Junction {node.id!r} is not reachable from any reservoir",
                code,
            )
    for pump in network.pumps:
        if pump.suction_node_id not in reachable:
            _fail(
                f"Pump {pump.id!r} suction node {pump.suction_node_id!r} is not supplied "
                "by a reservoir",
                "pump_suction_disconnected",
            )


def validate_network(network: Network) -> None:
    """Validate IDs, references, pump stations and hydraulic connectivity.

    Raises:
        NetworkValidationError: If the network cannot represent a connected,
            single-phase, steady pumping system with the Stage 2 model.
    """

    if not network.nodes:
        _fail("Network must contain at least one node", "empty_network")
    reservoirs = [node for node in network.nodes if isinstance(node, Reservoir)]
    junctions = [node for node in network.nodes if isinstance(node, Junction)]
    if not reservoirs:
        _fail("Network must contain at least one reservoir boundary", "missing_reservoir")
    if not junctions:
        _fail("Network must contain at least one junction", "missing_junction")

    _unique_ids(network)
    _validate_references(network)
    _validate_topology(network)
