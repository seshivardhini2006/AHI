# Voxvertex AHI

This repository contains the Voxvertex AHI hydraulic engineering foundation:

- **Stage 2** (frozen): a solver-independent hydraulic domain model,
  independent SI engineering calculations, and a validated EPANET 2.2 adapter
  built on WNTR.
- **Stage 3 / WP03**: a reproducible synthetic pumping-network data factory
  that generates solver-derived truth and imperfect sensor observations on top
  of Stage 2.
- **Stage 4 / WP04**: a parameter-identifiability and bounded robust-calibration
  baseline over the frozen Stage 2 and WP03 layers. It is implemented but not
  accepted pending independent review.
- **Stage 5 / WP05**: sparse-observation reconciliation that preserves missing,
  stale, delayed and invalid measurements while reconciling only supported
  quantities and abstaining when observability fails.

Stage 2 is deliberately limited to steady / quasi-steady, single-phase,
pressurized water pumping networks. WP03 is a scientific data-generation
subsystem and WP04 is a numerical inverse-calibration baseline. The repository
does **not** contain pump optimization, pump selection, forecasting, ML
training, a frontend, a production API, a database, SCADA/PLC/VFD integration,
or customer savings claims.

## What is implemented

- Typed domain model for junctions, reservoirs, pipes, pumps and pump stations.
- Topology and engineering validation with explicit error codes.
- Darcy–Weisbach head loss with independent Colebrook–White friction.
- Pump head, hydraulic power, pump efficiency, shaft power, electrical input
  power and specific energy consumption (SEC), each with explicit boundaries.
- WNTR `EpanetSimulator` adapter using EPANET 2.2 and Darcy–Weisbach only.
- AHI-owned result types; no WNTR or EPANET object escapes the adapter.
- Analytical fixtures FX01–FX04 plus negative/boundary and architecture tests.
- Solver metadata, warnings, configuration and versions preserved with results.
- WP03 synthetic data factory: deterministic scenarios, causal trajectories,
  solver-derived truth, imperfect sensor observations, leakage-safe splits and
  Parquet/JSON export with provenance manifests.
- WP04 calibration: typed parameter/observation contracts, bounded normalized
  sensitivity, SVD-based identifiability and confounding checks, bounded robust
  least squares, withheld-window validation and an auditable result contract.
- WP05 reconciliation: explicit sparse-observation policies, observability-gated
  reconciliation, preserved unknowns, independent consistency checks and
  withheld-observation evaluation.

## Project layout

```text
src/ahi/
  domain/        solver-independent network model, curves, validation
  engineering/   SI conversions, Darcy-Weisbach, power/efficiency/SEC
  simulation/    EPANET/WNTR adapter, configuration, AHI result types
  synthetic/     WP03 scenario, truth, observation, split and export factory
  calibration/   WP04 parameter identifiability and robust calibration
  reconciliation/ WP05 sparse-observation reconciliation
  feasibility.py pressure/velocity/demand/pump-envelope assessment
  errors.py      typed exception hierarchy

tests/
  support.py                    independent analytical references
  synthetic_support.py          WP03 test configurations
  test_fx01_pipe_hydraulics.py  FX01 pipe head loss
  test_fx02_single_pump.py      FX02 single pump
  test_fx03_parallel_pumps.py   FX03 parallel pumps
  test_fx04_dissimilar_pumps.py FX04 dissimilar curves
  test_adapter_configuration.py solver configuration and failures
  test_domain.py                domain/topology/curve validation
  test_units_and_energy.py      independent energy calculations
  test_architecture.py          solver isolation checks
  test_drive_efficiency_policy.py direct-motor vs VFD boundaries
  test_synthetic_*.py           WP03 scenario/truth/observation/export/split tests
  calibration_support.py        WP04 independent recovery fixtures
  test_calibration_*.py         WP04 contract/sensitivity/fitting/recovery tests
  reconciliation_support.py     WP05 sparse-observation fixtures
  test_reconciliation_*.py      WP05 policy and end-to-end reconciliation tests

examples/
  generate_synthetic_dataset.py small end-to-end WP03 example

docs/
  engineering-model.md          equations, assumptions, limitations
  solver-and-validation.md      EPANET configuration and fixture evidence
  stage-3-synthetic-data.md     WP03 architecture, schemas, splits, limits
  stage-4-wp04-calibration.md   WP04 architecture, diagnostics, semantics
  stage-5-wp05-reconciliation.md WP05 sparse-observation reconciliation
```

## Environment

Validated with:

- Python 3.12.13 (the project supports Python 3.11+)
- WNTR 1.5.0
- EPANET toolkit 2.2 (numeric version 20200)
- pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1
- PyArrow 26.0.1 (Parquet export for WP03; `pyarrow>=15` is declared)

WNTR 1.5.0 imports `six` without declaring it, so `six` is an explicit
dependency of this project.

## Setup and verification

From the repository root in PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
.venv\Scripts\python.exe -m mypy src
```

The test suite is designed to pass using the repository-local environment; it
does not contact external services or modify the old Voxvertex repository.

## Minimal usage

```python
from ahi.domain import (
    Junction,
    Network,
    Pipe,
    Pump,
    PumpCurve,
    PumpCurvePoint,
    Reservoir,
)
from ahi.simulation import EpanetAdapter

curve = PumpCurve(
    (
        PumpCurvePoint(0.0, 45.0),
        PumpCurvePoint(0.03, 38.25),
        PumpCurvePoint(0.06, 18.0),
    )
)

network = Network(
    id="DEMO",
    nodes=(
        Reservoir("R", 10.0),
        Junction("D", 0.0, 0.0),
        Junction("J", 0.0, 0.03),
    ),
    pipes=(Pipe("P", "D", "J", 200.0, 0.25, 1.0e-4, 0.5),),
    pumps=(Pump("PU", "R", "D", curve),),
)

result = EpanetAdapter().simulate(network)
print(result.pumps["PU"].flow_m3_s, result.pumps["PU"].head_gain_m)
print(result.feasibility.is_feasible)
```

Electrical power is intentionally `None` in this example because no explicit
pump efficiency curve and motor boundary were supplied. The head-flow curve
alone never implies electrical power. When electrical power is requested,
`drive_type` selects the power train: direct-motor operation uses an explicit
motor efficiency only, while VFD operation requires explicit motor and drive
efficiencies.

## Synthetic data factory (WP03)

Generate and reopen a small synthetic dataset:

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe examples\generate_synthetic_dataset.py --output artifacts\synthetic-example
```

Programmatically:

```python
from pathlib import Path

from ahi.synthetic import GeneratorConfig, generate_dataset

report = generate_dataset(GeneratorConfig(), Path("artifacts/synthetic"))
```

The export contains `graph.json`, `truth.parquet`, `observations.parquet`,
`split_manifest.json` and `generator_manifest.json`. Truth is solver-derived;
observations are imperfect synthetic sensor readings generated afterwards.
All artifacts are explicitly synthetic.

The working tree may contain generated demonstration artifacts under
`artifacts/` (for example `artifacts/synthetic-example/`). These are produced by
the synthetic data factory, contain synthetic data rather than customer
measurements, and are excluded from version control by `.gitignore`. See
[docs/stage-3-synthetic-data.md](docs/stage-3-synthetic-data.md).

## Result labels

- Hydraulic values are **simulated** with EPANET 2.2.
- Power values derived from simulated hydraulics are **calculated**.
- No Stage 2 value is a measurement or a field-validated result.
- `SimulationResult.provenance` distinguishes simulation-only results from
  simulated hydraulics with calculated energy.

## Scope and limitations

Included: steady/quasi-steady single-phase pressurized water, reservoirs,
junctions, D-W pipes with minor losses, fixed- and variable-speed head-curve
pumps, running/stopped/standby states, parallel dissimilar pumps through shared
headers, DDA, feasibility assessment.

Excluded from Stage 2: tanks, valves, complex branches, multi-station coupling,
extended-period simulation, pressure-driven demand, automatic pump controls,
surge/transient analysis, water quality, reverse pump/turbine operation,
SCADA/PLC/VFD writes, optimization, pump selection and forecasting.

See [docs/engineering-model.md](docs/engineering-model.md) and
[docs/solver-and-validation.md](docs/solver-and-validation.md) for equations,
assumptions, solver configuration, measured validation evidence and open
questions.
