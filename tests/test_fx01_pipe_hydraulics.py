"""FX01: independent Darcy-Weisbach pipe head-loss validation."""

from __future__ import annotations

import math

import pytest

from ahi.domain import Network, Pipe
from ahi.engineering import (
    FlowRegime,
    darcy_weisbach_head_loss,
    friction_factor,
    reynolds_number,
    velocity_m_s,
)
from ahi.errors import ValidationError
from support import EPANET_VISCOSITY_M2_S, reference_head_loss

FLOW_M3_S = 0.04
LENGTH_M = 200.0
DIAMETER_M = 0.25
ROUGHNESS_M = 1.0e-4
MINOR_LOSS = 0.5


def test_fx01_head_loss_matches_independent_colebrook_reference() -> None:
    reference = reference_head_loss(
        FLOW_M3_S,
        length_m=LENGTH_M,
        diameter_m=DIAMETER_M,
        roughness_m=ROUGHNESS_M,
        minor_loss_coefficient=MINOR_LOSS,
        viscosity_m2_s=EPANET_VISCOSITY_M2_S,
    )
    result = darcy_weisbach_head_loss(
        FLOW_M3_S,
        length_m=LENGTH_M,
        diameter_m=DIAMETER_M,
        roughness_m=ROUGHNESS_M,
        minor_loss_coefficient=MINOR_LOSS,
        viscosity_m2_s=EPANET_VISCOSITY_M2_S,
    )

    assert result.velocity_m_s == pytest.approx(reference.velocity_m_s)
    assert result.reynolds_number == pytest.approx(reference.reynolds_number)
    assert result.friction_factor == pytest.approx(reference.friction_factor, rel=1e-7)
    assert result.major_head_loss_m == pytest.approx(reference.major_loss_m, rel=1e-7)
    assert result.minor_head_loss_m == pytest.approx(reference.minor_loss_m, rel=1e-7)
    assert result.head_loss_m == pytest.approx(reference.total_loss_m, rel=1e-7)
    assert result.head_loss_m == pytest.approx(0.5124966570711033, rel=1e-7)
    assert result.regime is FlowRegime.TURBULENT


def test_fx01_velocity_reynolds_and_friction_helpers_are_consistent() -> None:
    velocity = velocity_m_s(FLOW_M3_S, DIAMETER_M)
    reynolds = reynolds_number(
        FLOW_M3_S,
        DIAMETER_M,
        viscosity_m2_s=EPANET_VISCOSITY_M2_S,
    )
    assert velocity == pytest.approx(4.0 * FLOW_M3_S / (math.pi * DIAMETER_M**2))
    assert reynolds == pytest.approx(velocity * DIAMETER_M / EPANET_VISCOSITY_M2_S)
    assert friction_factor(reynolds, ROUGHNESS_M / DIAMETER_M) == pytest.approx(
        reference_head_loss(
            FLOW_M3_S,
            length_m=LENGTH_M,
            diameter_m=DIAMETER_M,
            roughness_m=ROUGHNESS_M,
            viscosity_m2_s=EPANET_VISCOSITY_M2_S,
        ).friction_factor,
        rel=1e-7,
    )


def test_laminar_friction_uses_64_over_reynolds_number() -> None:
    result = darcy_weisbach_head_loss(
        1.0e-5,
        length_m=10.0,
        diameter_m=0.05,
        roughness_m=1.0e-5,
        viscosity_m2_s=1.004e-6,
    )
    assert result.regime is FlowRegime.LAMINAR
    assert result.friction_factor == pytest.approx(64.0 / result.reynolds_number)


def test_zero_flow_has_no_head_loss_and_no_invented_friction_factor() -> None:
    result = darcy_weisbach_head_loss(
        0.0,
        length_m=LENGTH_M,
        diameter_m=DIAMETER_M,
        roughness_m=ROUGHNESS_M,
    )
    assert result.head_loss_m == 0.0
    assert result.velocity_m_s == 0.0
    assert result.reynolds_number == 0.0
    assert result.friction_factor == 0.0
    assert result.regime is FlowRegime.LAMINAR


@pytest.mark.parametrize(
    "overrides",
    [
        {"flow_m3_s": math.nan},
        {"length_m": 0.0},
        {"length_m": -10.0},
        {"diameter_m": 0.0},
        {"diameter_m": -0.25},
        {"roughness_m": -1.0e-6},
        {"minor_loss_coefficient": -0.1},
        {"viscosity_m2_s": 0.0},
        {"gravity_m_s2": -9.80665},
    ],
)
def test_fx01_invalid_inputs_are_rejected(overrides: dict[str, float]) -> None:
    arguments: dict[str, float] = {
        "flow_m3_s": FLOW_M3_S,
        "length_m": LENGTH_M,
        "diameter_m": DIAMETER_M,
        "roughness_m": ROUGHNESS_M,
        "minor_loss_coefficient": MINOR_LOSS,
        "viscosity_m2_s": EPANET_VISCOSITY_M2_S,
        "gravity_m_s2": 9.80665,
    }
    arguments.update(overrides)
    with pytest.raises(ValidationError):
        darcy_weisbach_head_loss(**arguments)


def test_relative_roughness_above_ten_percent_is_rejected() -> None:
    with pytest.raises(ValidationError, match="relative_roughness"):
        friction_factor(100000.0, 0.2)


def test_pipe_requires_positive_roughness() -> None:
    with pytest.raises(ValidationError, match="roughness_m"):
        Pipe("P", "A", "B", 1.0, 0.1, 0.0)


def test_pipe_cannot_connect_a_node_to_itself() -> None:
    with pytest.raises(ValidationError, match="itself"):
        Pipe("P", "A", "A", 1.0, 0.1, 1.0e-4)


def test_invalid_network_pipe_diameter_is_rejected() -> None:
    from ahi.domain import Junction, Reservoir

    with pytest.raises(ValidationError, match="diameter"):
        Network(
            id="BAD",
            nodes=(Reservoir("R", 10.0), Junction("J", 0.0, 0.01)),
            pipes=(Pipe("P", "R", "J", 10.0, -0.1, 1.0e-4),),
            pumps=(),
        )
