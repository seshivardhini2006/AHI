"""Approved Stage 2 policy for direct-motor and VFD efficiency boundaries.

Direct-motor operation requires an explicit motor efficiency but has no separate
drive.  VFD operation requires both an explicit motor efficiency and an
explicit drive efficiency; a missing drive is rejected rather than defaulted to
unity.  Electrical expectations below are independent arithmetic, not calls to
the production energy functions.
"""

from __future__ import annotations

import pytest

from ahi.domain import DriveType, Pump, PumpCurve, PumpCurvePoint
from ahi.engineering import electrical_input_power_w, wire_to_water_efficiency
from ahi.errors import ValidationError
from ahi.simulation import EpanetAdapter
from support import fx02_network, linear_efficiency

DEMAND_M3_S = 0.03
HEAD_GAIN_M = 38.25
PUMP_EFFICIENCY = 0.71875
RHO = 998.2
G = 9.80665


def _curve() -> PumpCurve:
    return PumpCurve(
        (
            PumpCurvePoint(0.0, 45.0),
            PumpCurvePoint(0.03, 38.25),
            PumpCurvePoint(0.06, 18.0),
        )
    )


def _pump(**overrides: object) -> Pump:
    values: dict[str, object] = {
        "id": "PU",
        "suction_node_id": "R",
        "discharge_node_id": "D",
        "curve": _curve(),
    }
    values.update(overrides)
    return Pump(**values)  # type: ignore[arg-type]


def _independent_shaft_power() -> float:
    hydraulic = RHO * G * DEMAND_M3_S * HEAD_GAIN_M
    return hydraulic / PUMP_EFFICIENCY


def test_direct_motor_calculates_electrical_power_from_motor_only() -> None:
    result = EpanetAdapter().simulate(
        fx02_network(efficiency_curve=linear_efficiency(), motor_efficiency=0.94)
    )
    pump = result.pumps["PU"]
    expected_shaft = _independent_shaft_power()

    assert pump.motor_efficiency == 0.94
    assert pump.drive_efficiency is None
    assert pump.shaft_power_w == pytest.approx(expected_shaft, rel=1e-6)
    assert pump.electrical_power_w == pytest.approx(expected_shaft / 0.94, rel=1e-6)
    assert pump.wire_to_water_efficiency == pytest.approx(PUMP_EFFICIENCY * 0.94)


def test_direct_motor_does_not_require_drive_efficiency() -> None:
    pump = _pump(motor_efficiency=0.94)
    assert pump.drive_type is DriveType.DIRECT_MOTOR
    assert pump.electrical_boundary_available

    with pytest.raises(ValidationError, match="drive_type"):
        _pump(motor_efficiency=0.94, drive_efficiency=0.96)


def test_vfd_calculates_electrical_power_from_motor_and_drive() -> None:
    result = EpanetAdapter().simulate(
        fx02_network(
            efficiency_curve=linear_efficiency(),
            motor_efficiency=0.94,
            drive_efficiency=0.96,
            drive_type=DriveType.VFD,
        )
    )
    pump = result.pumps["PU"]
    expected_shaft = _independent_shaft_power()
    expected_electrical = expected_shaft / (0.94 * 0.96)

    assert pump.drive_type is DriveType.VFD
    assert pump.drive_efficiency == 0.96
    assert pump.electrical_power_w == pytest.approx(expected_electrical, rel=1e-6)
    assert pump.wire_to_water_efficiency == pytest.approx(PUMP_EFFICIENCY * 0.94 * 0.96)


def test_vfd_missing_drive_efficiency_is_rejected() -> None:
    with pytest.raises(ValidationError, match="drive_efficiency"):
        _pump(drive_type=DriveType.VFD, motor_efficiency=0.94)


def test_vfd_missing_motor_efficiency_is_rejected() -> None:
    with pytest.raises(ValidationError, match="motor_efficiency"):
        _pump(drive_type=DriveType.VFD, drive_efficiency=0.96)


@pytest.mark.parametrize("bad_motor", [0.0, -0.1, 1.01])
def test_invalid_motor_efficiency_is_rejected(bad_motor: float) -> None:
    with pytest.raises(ValidationError, match="0, 1"):
        _pump(motor_efficiency=bad_motor)
    with pytest.raises(ValidationError, match="0, 1"):
        _pump(
            drive_type=DriveType.VFD,
            motor_efficiency=bad_motor,
            drive_efficiency=0.96,
        )


@pytest.mark.parametrize("bad_drive", [0.0, -0.1, 1.01])
def test_invalid_drive_efficiency_is_rejected(bad_drive: float) -> None:
    with pytest.raises(ValidationError, match="0, 1"):
        _pump(
            drive_type=DriveType.VFD,
            motor_efficiency=0.94,
            drive_efficiency=bad_drive,
        )


def test_vfd_drive_loss_is_applied_and_never_defaulted_to_unity() -> None:
    shaft = 15_000.0
    direct = electrical_input_power_w(shaft, motor_efficiency=0.94)
    vfd = electrical_input_power_w(shaft, motor_efficiency=0.94, drive_efficiency=0.96)

    assert vfd == pytest.approx(shaft / (0.94 * 0.96))
    assert vfd > direct
    # A missing drive cannot reach the energy function through a VFD pump:
    # construction is rejected before simulation (see the missing-drive test).


def test_wire_to_water_without_drive_is_motor_only() -> None:
    assert wire_to_water_efficiency(0.72, motor_efficiency=0.94) == pytest.approx(0.72 * 0.94)
