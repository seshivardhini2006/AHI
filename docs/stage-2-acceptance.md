# Stage 2 acceptance map

| Requirement | Evidence |
|---|---|
| Solver-independent domain | `src/ahi/domain`, architecture test `test_domain_and_engineering_do_not_import_wntr`, subprocess import test |
| Topology validation | `src/ahi/domain/validation.py`, `tests/test_domain.py` |
| Consistent SI units | `src/ahi/engineering/units.py`, `tests/test_units_and_energy.py`, solver metadata |
| Correct pump curves and states | `src/ahi/domain/types.py`, `tests/test_domain.py`, FX02/FX03 |
| Parallel simulation demonstrated | FX03, `tests/test_fx03_parallel_pumps.py` |
| Dissimilar curves tested | FX04, `tests/test_fx04_dissimilar_pumps.py` |
| Darcy–Weisbach configuration verified | `SolverInfo`, FX01, `docs/solver-and-validation.md` |
| Explicit energy assumptions | `src/ahi/engineering/energy.py`, FX02, solver assumptions |
| Direct-motor vs VFD efficiency policy | `src/ahi/domain/models.py`, `tests/test_drive_efficiency_policy.py` |
| All tests pass | 93 passed |
| Ruff / mypy | clean |
| Documentation | `README.md`, `docs/engineering-model.md`, `docs/solver-and-validation.md` |
| Honest limitations | explicitly listed in both docs |
| No Stage 3 work | no optimizer, frontend, API, database, ingestion, control writes, ML or forecasting |

## Energy labelling

- Hydraulic results: simulated with EPANET 2.2.
- Hydraulic power, shaft power, electrical power and SEC: calculated by AHI from
  simulated hydraulics and only under explicit efficiency boundaries.
- `drive_type` selects the power train. Direct-motor operation requires an
  explicit motor efficiency and has no separate drive. VFD operation requires
  both an explicit motor efficiency and an explicit drive efficiency; a missing
  VFD drive efficiency is rejected rather than defaulted to 100%.
- Efficiency values must come from engineering or customer evidence. AHI does
  not invent them.
- Network energy totals are `None` when any active running pump lacks a required
  boundary; no partial total is presented as complete.
- No result is a measurement or a field-validated claim.

## Stage 2 final change

Approved policy change: `Pump.drive_type` (`direct_motor` | `vfd`) makes the
electrical power train explicit.

- Direct motor: `motor_efficiency` alone is used; no drive efficiency is
  required and supplying one is rejected.
- VFD: both `motor_efficiency` and `drive_efficiency` are required and
  validated in `(0, 1]`; a missing value raises `ValidationError`. No unity or
  100% drive default exists anywhere in the code path.

`electrical_input_power_w` and `wire_to_water_efficiency` take
`drive_efficiency: float | None`; omitting it means the motor-only (direct)
power train, not a hidden unity drive. `PumpResult` records the declared
`drive_type` for auditability. Hydraulics, pump curves, EPANET configuration
and solver behaviour are unchanged.

## Stage 2 final verification

Run from `E:\Voxvertex AHI` on the final tree:

```text
.venv\Scripts\python.exe -m pytest -q
93 passed in 3.64s

.venv\Scripts\python.exe -m ruff check src tests
All checks passed!

.venv\Scripts\python.exe -m ruff format --check src tests
26 files already formatted

.venv\Scripts\python.exe -m mypy src
Success: no issues found in 16 source files
```

FX01–FX04 were also run alone: `29 passed in 3.52s`.

## Remaining limitations

- EPANET 2.2 uses Swamee–Jain turbulent friction; FX01 differs from independent
  Colebrook–White by about 0.419%.
- EPANET applies a power-law fit only to exactly three-point pump curves; AHI
  interpolates linearly between points, so between-point head can differ.
- DDA can report negative pressure without reducing demand; it is flagged, not
  converted to pressure-driven demand.
- Motor and drive efficiencies are user-supplied steady-state scalars. They are
  not measured, load-dependent or validated against field data.
- Tanks, valves, complex branches, multi-station coupling, extended-period
  simulation, pressure-driven demand, automatic controls, surge/transient,
  NPSH/cavitation, water quality, optimization, pump selection, forecasting and
  SCADA/PLC/VFD writes remain outside Stage 2.

## Status

**Stage 2: ACCEPTED / FROZEN.**

Stage 2 is complete. No Stage 3 work has started. Successful solver execution
and analytical agreement are not claims of field accuracy.
