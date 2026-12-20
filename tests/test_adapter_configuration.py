"""Solver metadata, configuration rejection, warnings and failure handling."""

from __future__ import annotations

import pytest

from ahi.domain import (
    Junction,
    Network,
    Pipe,
    Pump,
    PumpEnvelope,
    PumpState,
    Reservoir,
)
from ahi.errors import SimulationError, UnsupportedModelError, ValidationError
from ahi.simulation import (
    DemandModel,
    EpanetAdapter,
    FeasibilityConstraints,
    HeadlossModel,
    SimulationConfig,
    epanet_version,
)
from support import fx01_network, quadratic_curve, station_network


def test_adapter_records_epanet_and_darcy_weisbach_configuration() -> None:
    result = EpanetAdapter().simulate(fx01_network())
    solver = result.solver
    numeric_version, display_version = epanet_version()

    assert solver.solver_name == "WNTR EpanetSimulator"
    assert solver.wntr_version == "1.5.0"
    assert solver.epanet_version == display_version == "2.2.0"
    assert solver.epanet_numeric_version == numeric_version == 20200
    assert solver.headloss_model == "D-W"
    assert "Swamee-Jain" in solver.friction_formula
    assert solver.demand_model == "DDA"
    assert solver.input_flow_units == "LPS"
    assert solver.duration_s == 0
    assert solver.kinematic_viscosity_m2_s == pytest.approx(1.02193344e-6)
    assert solver.relative_viscosity == pytest.approx(1.0)
    assert result.provenance.value == "simulated"
    assert result.assumptions


def test_hazen_williams_is_not_silently_substituted() -> None:
    with pytest.raises(UnsupportedModelError) as caught:
        SimulationConfig(headloss_model=HeadlossModel.HAZEN_WILLIAMS)
    assert caught.value.code == "unsupported_headloss_model"


def test_pressure_driven_demand_is_not_silently_substituted() -> None:
    with pytest.raises(UnsupportedModelError) as caught:
        SimulationConfig(demand_model=DemandModel.PRESSURE_DRIVEN)
    assert caught.value.code == "unsupported_demand_model"


@pytest.mark.parametrize(
    "overrides",
    [
        {"kinematic_viscosity_m2_s": 0.0},
        {"density_kg_m3": -1.0},
        {"gravity_m_s2": 0.0},
        {"trials": 0},
        {"accuracy": 1.0},
        {"checkfreq": 0},
        {"maxcheck": 0},
        {"damplimit": 1.0},
        {"headerror_m": -1.0},
        {"flowchange_m3_s": -1.0},
    ],
)
def test_invalid_simulation_configuration_is_rejected(overrides: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        SimulationConfig(**overrides)  # type: ignore[arg-type]


def test_low_pressure_and_negative_pressure_are_reported_without_hiding_the_simulation() -> None:
    network = Network(
        id="LOW-P",
        nodes=(
            Reservoir("R", 10.0),
            Junction("J", 80.0, 0.02, required_pressure_m=30.0),
        ),
        pipes=(Pipe("P", "R", "J", 100.0, 0.3, 1.5e-4),),
        pumps=(),
    )
    result = EpanetAdapter().simulate(network)
    delivery = result.junctions["J"]

    assert delivery.pressure_m < 0.0
    assert not delivery.pressure_ok
    assert any("negative pressure" in warning.lower() for warning in result.warnings)
    violations = result.feasibility.violations
    assert any(violation.kind.value == "low_pressure" for violation in violations)
    assert all(violation.element_id == "J" for violation in violations)


def test_high_pressure_velocity_and_pump_envelope_constraints_are_assessed() -> None:
    result = EpanetAdapter().simulate(fx01_network())
    constraints = FeasibilityConstraints(
        max_pressure_m=10.0,
        max_velocity_m_s=0.1,
    )
    from ahi.feasibility import evaluate_feasibility

    report = evaluate_feasibility(fx01_network(), result, constraints)
    kinds = {violation.kind.value for violation in report.violations}
    assert "high_pressure" in kinds
    assert "high_velocity" in kinds

    curve = quadratic_curve(45.0, 7500.0)
    station_result = EpanetAdapter().simulate(
        station_network(
            curve_a=curve,
            curve_b=curve,
            envelope_a=PumpEnvelope(max_flow_m3_s=0.02),
        )
    )
    envelope_kinds = {violation.kind.value for violation in station_result.feasibility.violations}
    assert "pump_outside_envelope" in envelope_kinds


def test_a_stopped_pump_in_series_causes_a_clear_simulation_error() -> None:
    network = Network(
        id="CLOSED",
        nodes=(
            Reservoir("R", 10.0),
            Junction("D", 0.0, 0.0),
            Junction("J", 0.0, 0.03),
        ),
        pipes=(Pipe("P", "D", "J", 100.0, 0.25, 1.0e-4),),
        pumps=(
            Pump(
                "PU",
                "R",
                "D",
                quadratic_curve(45.0, 7500.0),
                state=PumpState.STOPPED,
            ),
        ),
    )
    with pytest.raises(SimulationError) as caught:
        EpanetAdapter().simulate(network)
    assert caught.value.code == "epanet_disconnected_or_unsolved"
    assert caught.value.warnings
    assert any("disconnected" in warning.lower() for warning in caught.value.warnings)


def test_non_network_input_is_rejected() -> None:
    with pytest.raises(TypeError):
        EpanetAdapter().simulate(object())  # type: ignore[arg-type]
