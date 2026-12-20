"""EPANET 2.2 simulation adapter built on WNTR.

The adapter is the only module allowed to import WNTR or EPANET.  It converts
AHI domain objects into a WNTR model, runs WNTR's ``EpanetSimulator`` with
Darcy-Weisbach head loss, and converts every output back into AHI-owned result
types.  It never returns a WNTR object to the caller.
"""

from __future__ import annotations

import ctypes
import logging
import math
import os
import tempfile
import warnings
from dataclasses import replace
from functools import lru_cache
from typing import Any

import wntr
from wntr.epanet.exceptions import EpanetException
from wntr.epanet.toolkit import ENepanet
from wntr.network import WaterNetworkModel
from wntr.sim.epanet import EpanetSimulator

from ahi.domain.models import Junction, Network, Pump, Reservoir
from ahi.domain.types import PumpState
from ahi.engineering.energy import (
    electrical_input_power_w,
    hydraulic_power_w,
    shaft_power_w,
    specific_energy_from_power_and_flow_kwh_per_m3,
    wire_to_water_efficiency,
)
from ahi.errors import OutsideOperatingEnvelopeError, SimulationError
from ahi.feasibility import evaluate_feasibility
from ahi.simulation.config import SimulationConfig
from ahi.simulation.results import (
    FeasibilityConstraints,
    FeasibilityReport,
    JunctionResult,
    PipeResult,
    Provenance,
    PumpResult,
    ReservoirResult,
    SimulationResult,
    SimulationSummary,
    SolverInfo,
)

_FATAL_WARNING_FRAGMENTS = ("disconnected", "cannot solve", "no convergence")
_MAX_ABS_HEAD_M = 1.0e6
_FLOW_TOLERANCE_M3_S = 1.0e-12
_ASSUMPTIONS = (
    "Steady-state, single-phase, pressurized water network simulated with WNTR's "
    "EpanetSimulator using EPANET 2.2 and Darcy-Weisbach head loss.",
    "Demand-driven analysis (DDA) is used; junction demands are fixed withdrawals and no "
    "pressure-driven demand or extended-period behaviour is modelled.",
    "EPANET 2.2 implements Darcy-Weisbach with the Swamee-Jain turbulent friction "
    "approximation; the independent AHI reference uses Colebrook-White.",
    "AHI domain pump curves are piecewise-linearly interpolated. EPANET 2.2 uses a power-law "
    "fit H = A - B*Q^C only for exactly three-point curves; two-point and multi-point curves "
    "are linear. Head agrees at supplied points and can differ between points only for a "
    "three-point curve; pump fixtures operate at supplied points or compare against the "
    "analytic power-law curve.",
    "Hydraulic power is calculated as density * gravity * flow * pump head gain. Pump head "
    "gain is total discharge head minus total suction head, not discharge pressure.",
    "Electrical power and specific energy consumption are calculated only when an operating-"
    "point pump efficiency and an explicit motor efficiency boundary are available. VFD "
    "operation additionally requires an explicit drive efficiency; direct-motor operation "
    "has no separate drive and never assumes one.",
    "Standby pumps are treated as closed in the steady-state scenario; no automatic "
    "changeover or start/stop control is modelled.",
)


@lru_cache(maxsize=1)
def epanet_version() -> tuple[int, str]:
    """Return the loaded EPANET toolkit numeric version and display string."""

    toolkit = ENepanet()
    numeric = ctypes.c_int()
    return_code = toolkit.ENlib.ENgetversion(ctypes.byref(numeric))
    if return_code != 0:
        raise SimulationError(
            f"Could not read EPANET version; toolkit returned {return_code}",
            code="epanet_version_error",
        )
    value = int(numeric.value)
    display = f"{value // 10000}.{(value // 100) % 100}.{value % 100}"
    return value, display


class _LogCapture(logging.Handler):
    """Capture WNTR warning/error log records during a simulation."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def _read_report(report_path: str) -> str:
    try:
        with open(report_path, encoding="utf-8", errors="replace") as report_file:
            return report_file.read()
    except FileNotFoundError:
        return ""


def _report_messages(report_text: str) -> list[str]:
    messages: list[str] = []
    for line in report_text.splitlines():
        stripped = line.strip()
        upper = stripped.upper()
        if upper.startswith("WARNING:") or upper.startswith("ERROR:"):
            messages.append(stripped)
    return messages


def _deduplicate(messages: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    unique: list[str] = []
    for message in messages:
        if message not in seen:
            seen.add(message)
            unique.append(message)
    return tuple(unique)


def _series_value(frame: Any, element_id: str) -> float:
    return float(frame.iloc[0][element_id])


def _status_label(value: float) -> str:
    mapping = {0.0: "closed", 1.0: "open", 2.0: "active"}
    return mapping.get(float(value), f"status_{value:g}")


def _finite(value: float, description: str) -> float:
    if not math.isfinite(value):
        raise SimulationError(
            f"EPANET returned a non-finite {description} ({value!r})",
            code="non_finite_simulation_output",
        )
    return value


class EpanetAdapter:
    """Run an AHI network with WNTR's EPANET 2.2 simulator."""

    def __init__(self, config: SimulationConfig | None = None) -> None:
        self.config = config or SimulationConfig()

    def simulate(
        self,
        network: Network,
        constraints: FeasibilityConstraints | None = None,
    ) -> SimulationResult:
        """Simulate one steady state and return AHI-owned results.

        Args:
            network: Validated AHI network definition.
            constraints: Optional operating constraints used for pressure
                pass/fail flags and the attached feasibility report.

        Raises:
            SimulationError: If EPANET fails, reports a disconnected system,
                or returns non-physical output.
        """

        if not isinstance(network, Network):
            raise TypeError("network must be an ahi.domain.models.Network")
        effective_constraints = constraints or FeasibilityConstraints()
        model = self._build_wntr_model(network)
        numeric_version, display_version = epanet_version()

        with tempfile.TemporaryDirectory(prefix="ahi-epanet-") as temp_dir:
            file_prefix = os.path.join(temp_dir, "sim")
            solver_warnings, raw_results = self._run_epanet(model, file_prefix)
            report_text = _read_report(f"{file_prefix}.rpt")
            report_warnings = _report_messages(report_text)
            all_warnings = _deduplicate([*solver_warnings, *report_warnings])
            self._raise_for_fatal_warnings(all_warnings)

            result = self._convert_results(
                network=network,
                raw_results=raw_results,
                solver_warnings=all_warnings,
                constraints=effective_constraints,
                numeric_epanet_version=numeric_version,
                display_epanet_version=display_version,
            )
            return replace(
                result,
                feasibility=evaluate_feasibility(network, result, effective_constraints),
            )

    def _build_wntr_model(self, network: Network) -> Any:
        """Convert the AHI domain model into a WNTR water network model."""

        model = WaterNetworkModel()
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message="Changing the headloss formula from H-W to D-W.*",
            )
            model.options.hydraulic.headloss = self.config.headloss_model.value
        model.options.hydraulic.viscosity = self.config.relative_viscosity
        model.options.hydraulic.specific_gravity = 1.0
        model.options.hydraulic.demand_model = self.config.demand_model.value
        model.options.hydraulic.trials = self.config.trials
        model.options.hydraulic.accuracy = self.config.accuracy
        model.options.hydraulic.checkfreq = self.config.checkfreq
        model.options.hydraulic.maxcheck = self.config.maxcheck
        model.options.hydraulic.damplimit = self.config.damplimit
        model.options.hydraulic.headerror = self.config.headerror_m
        model.options.hydraulic.flowchange = self.config.flowchange_m3_s
        model.options.hydraulic.unbalanced = "STOP"
        model.options.hydraulic.inpfile_units = "LPS"

        for node in network.nodes:
            if isinstance(node, Reservoir):
                model.add_reservoir(node.id, base_head=node.head_m)
            else:
                model.add_junction(
                    node.id,
                    base_demand=node.demand_m3_s,
                    elevation=node.elevation_m,
                )

        for pipe in network.pipes:
            model.add_pipe(
                pipe.id,
                pipe.start_node_id,
                pipe.end_node_id,
                length=pipe.length_m,
                diameter=pipe.diameter_m,
                roughness=pipe.roughness_m,
                minor_loss=pipe.minor_loss_coefficient,
            )

        head_curve_names: dict[str, str] = {}
        efficiency_curve_names: dict[str, str] = {}
        for index, pump in enumerate(network.pumps):
            head_curve_name = f"C{index:03d}_H"
            head_curve_names[pump.id] = head_curve_name
            model.add_curve(
                head_curve_name,
                "HEAD",
                [(point.flow_m3_s, point.head_m) for point in pump.curve.points],
            )
            if pump.efficiency_curve is not None:
                efficiency_curve_name = f"C{index:03d}_E"
                efficiency_curve_names[pump.id] = efficiency_curve_name
                model.add_curve(
                    efficiency_curve_name,
                    "EFFICIENCY",
                    [
                        (point.flow_m3_s, point.efficiency * 100.0)
                        for point in pump.efficiency_curve.points
                    ],
                )

        for pump in network.pumps:
            initial_status = "OPEN" if pump.state is PumpState.RUNNING else "CLOSED"
            model.add_pump(
                pump.id,
                pump.suction_node_id,
                pump.discharge_node_id,
                pump_type="HEAD",
                pump_parameter=head_curve_names[pump.id],
                speed=pump.speed,
                initial_status=initial_status,
            )
            if pump.id in efficiency_curve_names:
                model.links[pump.id].efficiency_curve_name = efficiency_curve_names[pump.id]

        return model

    def _run_epanet(self, model: Any, file_prefix: str) -> tuple[tuple[str, ...], Any]:
        logger = logging.getLogger("wntr")
        previous_level = logger.level
        capture = _LogCapture()
        logger.addHandler(capture)
        logger.setLevel(logging.WARNING)
        caught_warnings: list[str] = []
        try:
            with warnings.catch_warnings(record=True) as captured:
                warnings.simplefilter("always")
                try:
                    results = EpanetSimulator(model).run_sim(
                        file_prefix=file_prefix,
                        convergence_error=True,
                        version=2.2,
                    )
                except EpanetException as exc:
                    report_text = _read_report(f"{file_prefix}.rpt")
                    messages = _deduplicate(
                        [
                            *capture.messages,
                            *[str(item.message) for item in captured],
                            *_report_messages(report_text),
                        ]
                    )
                    raise SimulationError(
                        f"EPANET simulation failed: {exc}",
                        code="epanet_simulation_failed",
                        warnings=messages,
                    ) from exc
                except Exception as exc:
                    report_text = _read_report(f"{file_prefix}.rpt")
                    messages = _deduplicate(
                        [
                            *capture.messages,
                            *[str(item.message) for item in captured],
                            *_report_messages(report_text),
                        ]
                    )
                    raise SimulationError(
                        f"EPANET simulation could not be completed: {exc}",
                        code="epanet_simulation_error",
                        warnings=messages,
                    ) from exc
                caught_warnings = [str(item.message) for item in captured]
        finally:
            logger.removeHandler(capture)
            logger.setLevel(previous_level)

        messages = _deduplicate([*capture.messages, *caught_warnings])
        if getattr(results, "error_code", None) is not None:
            raise SimulationError(
                "EPANET did not converge or returned an error result",
                code="epanet_non_convergence",
                warnings=messages,
            )
        return messages, results

    @staticmethod
    def _raise_for_fatal_warnings(messages: tuple[str, ...]) -> None:
        for message in messages:
            lowered = message.lower()
            if any(fragment in lowered for fragment in _FATAL_WARNING_FRAGMENTS):
                raise SimulationError(
                    f"EPANET reported a non-simulatable network: {message}",
                    code="epanet_disconnected_or_unsolved",
                    warnings=messages,
                )

    def _convert_results(
        self,
        *,
        network: Network,
        raw_results: Any,
        solver_warnings: tuple[str, ...],
        constraints: FeasibilityConstraints,
        numeric_epanet_version: int,
        display_epanet_version: str,
    ) -> SimulationResult:
        head_frame = raw_results.node["head"]
        pressure_frame = raw_results.node["pressure"]
        demand_frame = raw_results.node["demand"]
        flow_frame = raw_results.link["flowrate"]
        velocity_frame = raw_results.link["velocity"]
        friction_frame = raw_results.link["friction_factor"]
        status_frame = raw_results.link["status"]

        node_heads: dict[str, float] = {}
        for node in network.nodes:
            node_heads[node.id] = _finite(
                _series_value(head_frame, node.id),
                f"head at {node.id!r}",
            )
            if abs(node_heads[node.id]) > _MAX_ABS_HEAD_M:
                raise SimulationError(
                    f"EPANET returned an implausible head {node_heads[node.id]:.3f} m "
                    f"at node {node.id!r}",
                    code="implausible_simulation_head",
                    warnings=solver_warnings,
                )

        junction_results: dict[str, JunctionResult] = {}
        reservoir_results: dict[str, ReservoirResult] = {}
        for node in network.nodes:
            head = node_heads[node.id]
            demand = _finite(_series_value(demand_frame, node.id), f"demand at {node.id!r}")
            if isinstance(node, Junction):
                pressure_m = _finite(
                    _series_value(pressure_frame, node.id),
                    f"pressure at {node.id!r}",
                )
                required_pressure = max(
                    constraints.min_pressure_m,
                    node.required_pressure_m or 0.0,
                )
                junction_results[node.id] = JunctionResult(
                    id=node.id,
                    elevation_m=node.elevation_m,
                    head_m=head,
                    pressure_m=pressure_m,
                    pressure_pa=pressure_m * self.config.density_kg_m3 * self.config.gravity_m_s2,
                    demand_m3_s=demand,
                    required_pressure_m=required_pressure,
                    pressure_ok=pressure_m >= required_pressure - constraints.pressure_tolerance_m,
                )
            else:
                reservoir_results[node.id] = ReservoirResult(
                    id=node.id,
                    head_m=head,
                    net_outflow_m3_s=-demand,
                )

        pipe_results: dict[str, PipeResult] = {}
        for pipe in network.pipes:
            flow = _finite(_series_value(flow_frame, pipe.id), f"flow in pipe {pipe.id!r}")
            velocity = _finite(
                _series_value(velocity_frame, pipe.id),
                f"velocity in pipe {pipe.id!r}",
            )
            head_loss = node_heads[pipe.start_node_id] - node_heads[pipe.end_node_id]
            pipe_results[pipe.id] = PipeResult(
                id=pipe.id,
                start_node_id=pipe.start_node_id,
                end_node_id=pipe.end_node_id,
                flow_m3_s=flow,
                velocity_m_s=velocity,
                head_loss_m=head_loss,
                head_loss_magnitude_m=abs(head_loss),
                head_loss_gradient=abs(head_loss) / pipe.length_m,
                solver_friction_factor=_finite(
                    _series_value(friction_frame, pipe.id),
                    f"friction factor in pipe {pipe.id!r}",
                ),
                status=_status_label(_series_value(status_frame, pipe.id)),
            )

        pump_results: dict[str, PumpResult] = {}
        analysis_warnings: list[str] = list(solver_warnings)
        for pump in network.pumps:
            pump_results[pump.id] = self._convert_pump_result(
                pump,
                flow_frame=flow_frame,
                status_frame=status_frame,
                suction_head_m=node_heads[pump.suction_node_id],
                discharge_head_m=node_heads[pump.discharge_node_id],
                warnings=analysis_warnings,
            )

        summary = self._summarise(network, pump_results)
        has_calculated_energy = any(
            pump_result.hydraulic_power_w is not None
            and abs(pump_result.flow_m3_s) > _FLOW_TOLERANCE_M3_S
            for pump_result in pump_results.values()
        )
        solver_info = SolverInfo(
            solver_name="WNTR EpanetSimulator",
            wntr_version=str(wntr.__version__),
            epanet_version=display_epanet_version,
            epanet_numeric_version=numeric_epanet_version,
            input_file_version="2.2",
            headloss_model=self.config.headloss_model.value,
            friction_formula="Swamee-Jain explicit approximation (EPANET 2.2)",
            demand_model=self.config.demand_model.value,
            input_flow_units="LPS",
            duration_s=0,
            kinematic_viscosity_m2_s=self.config.kinematic_viscosity_m2_s,
            relative_viscosity=self.config.relative_viscosity,
            density_kg_m3=self.config.density_kg_m3,
            gravity_m_s2=self.config.gravity_m_s2,
            trials=self.config.trials,
            accuracy=self.config.accuracy,
            checkfreq=self.config.checkfreq,
            maxcheck=self.config.maxcheck,
            damplimit=self.config.damplimit,
        )
        return SimulationResult(
            network_id=network.id,
            solver=solver_info,
            junctions=junction_results,
            reservoirs=reservoir_results,
            pipes=pipe_results,
            pumps=pump_results,
            summary=summary,
            warnings=_deduplicate(analysis_warnings),
            feasibility=FeasibilityReport.empty(),
            assumptions=_ASSUMPTIONS,
            provenance=(
                Provenance.SIMULATED_WITH_CALCULATED_ENERGY
                if has_calculated_energy
                else Provenance.SIMULATED
            ),
        )

    def _convert_pump_result(
        self,
        pump: Pump,
        *,
        flow_frame: Any,
        status_frame: Any,
        suction_head_m: float,
        discharge_head_m: float,
        warnings: list[str],
    ) -> PumpResult:
        flow = _finite(_series_value(flow_frame, pump.id), f"flow in pump {pump.id!r}")
        # A closed/standby pump can still have unequal suction and discharge
        # heads. That differential is not head added to the fluid, so a
        # non-running pump reports zero head gain while retaining both
        # boundary heads for auditability.
        differential_head = discharge_head_m - suction_head_m
        head_gain = differential_head if pump.state is PumpState.RUNNING else 0.0
        solver_status = _status_label(_series_value(status_frame, pump.id))

        hydraulic_power: float | None
        if pump.state is not PumpState.RUNNING or abs(flow) <= _FLOW_TOLERANCE_M3_S:
            hydraulic_power = 0.0
        elif flow > 0.0 and head_gain > 0.0:
            hydraulic_power = hydraulic_power_w(
                self.config.density_kg_m3,
                self.config.gravity_m_s2,
                flow,
                head_gain,
            )
        else:
            hydraulic_power = None

        pump_efficiency: float | None = None
        if (
            pump.state is PumpState.RUNNING
            and pump.efficiency_curve is not None
            and hydraulic_power is not None
            and flow > _FLOW_TOLERANCE_M3_S
        ):
            try:
                pump_efficiency = pump.efficiency_curve.efficiency_at_flow(flow)
            except OutsideOperatingEnvelopeError:
                warnings.append(
                    f"Pump {pump.id!r} operating flow {flow:.6f} m3/s is outside the "
                    "supplied efficiency curve; electrical power is not calculated."
                )

        shaft: float | None = None
        electrical: float | None = None
        wire_to_water: float | None = None
        specific_energy: float | None = None
        if hydraulic_power is not None and pump_efficiency is not None:
            shaft = shaft_power_w(hydraulic_power, pump_efficiency)
            if pump.motor_efficiency is not None:
                electrical = electrical_input_power_w(
                    shaft,
                    motor_efficiency=pump.motor_efficiency,
                    drive_efficiency=pump.drive_efficiency,
                )
                wire_to_water = wire_to_water_efficiency(
                    pump_efficiency,
                    motor_efficiency=pump.motor_efficiency,
                    drive_efficiency=pump.drive_efficiency,
                )
                if flow > _FLOW_TOLERANCE_M3_S:
                    specific_energy = specific_energy_from_power_and_flow_kwh_per_m3(
                        electrical,
                        flow,
                    )

        if pump.state is PumpState.STANDBY:
            warnings.append(
                f"Pump {pump.id!r} is on standby and was modelled as closed for this scenario."
            )

        return PumpResult(
            id=pump.id,
            state=pump.state,
            flow_m3_s=flow,
            suction_head_m=suction_head_m,
            discharge_head_m=discharge_head_m,
            head_gain_m=head_gain,
            speed=pump.speed,
            solver_status=solver_status,
            hydraulic_power_w=hydraulic_power,
            pump_efficiency=pump_efficiency,
            shaft_power_w=shaft,
            motor_efficiency=pump.motor_efficiency,
            drive_efficiency=pump.drive_efficiency,
            drive_type=pump.drive_type,
            wire_to_water_efficiency=wire_to_water,
            electrical_power_w=electrical,
            specific_energy_kwh_per_m3=specific_energy,
        )

    def _summarise(
        self,
        network: Network,
        pump_results: dict[str, PumpResult],
    ) -> SimulationSummary:
        total_demand = sum(node.demand_m3_s for node in network.nodes if isinstance(node, Junction))
        running = [
            pump_results[pump.id] for pump in network.pumps if pump.state is PumpState.RUNNING
        ]
        total_pump_flow = sum(result.flow_m3_s for result in running)
        active = [result for result in running if abs(result.flow_m3_s) > _FLOW_TOLERANCE_M3_S]

        def total_if_complete(attribute: str) -> float | None:
            if not active:
                return 0.0
            values = [getattr(result, attribute) for result in active]
            if any(value is None for value in values):
                return None
            return float(sum(value for value in values if value is not None))

        total_hydraulic = total_if_complete("hydraulic_power_w")
        total_shaft = total_if_complete("shaft_power_w")
        total_electrical = total_if_complete("electrical_power_w")
        total_sec = None
        if total_electrical is not None and abs(total_pump_flow) > _FLOW_TOLERANCE_M3_S:
            total_sec = specific_energy_from_power_and_flow_kwh_per_m3(
                total_electrical,
                total_pump_flow,
            )
        return SimulationSummary(
            total_demand_m3_s=total_demand,
            total_pump_flow_m3_s=total_pump_flow,
            total_hydraulic_power_w=total_hydraulic,
            total_shaft_power_w=total_shaft,
            total_electrical_power_w=total_electrical,
            total_specific_energy_kwh_per_m3=total_sec,
        )
