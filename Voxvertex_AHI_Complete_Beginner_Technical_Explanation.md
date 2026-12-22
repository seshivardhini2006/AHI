# Voxvertex AHI — Complete Beginner Technical Explanation

**Document purpose:** explain the existing Voxvertex AHI repository from zero: what exists, what does not exist, how the code works, every implemented or encountered equation, where each equation lives, how it is tested, what its output means, and how to explain the project truthfully to a founder, engineer, reviewer, or customer.

**Audit basis:** direct read-only inspection of source, tests, engineering documents, configuration, manifests, and a fresh clean verification run. No existing project file was modified. No dependencies were installed.

**Fresh verification used in this document:** `228 passed in 67.09s`; `ruff check src tests` → `All checks passed!`; `ruff format --check src tests` → `70 files already formatted`; `mypy src` → `Success: no issues found in 45 source files`. Environment: Python `3.12.13`, WNTR `1.5.0`, NumPy `2.5.5`, SciPy `1.18.1`, PyArrow `26.0.1`, pandas `3.1.2`, pytest `9.2.0`, Ruff `0.17.7`, mypy `2.4.1`, EPANET toolkit import OK, WNTR adapter EPANET `2.2.0`.

---

## 0. How to read this document

This document is deliberately conservative. It separates:

1. **What AHI itself calculates** in its own Python source.
2. **What EPANET calculates internally** through WNTR.
3. **What SciPy calculates internally** when AHI calls an optimizer.
4. **What is only a policy/gate/validation rule**, not a physical equation.
5. **What is proposed or not implemented at all.**

A statement is included as implemented only when a source file, function, test, document, or generated manifest in this repository supports it. If an exact basis is absent, this document says so rather than assuming an equation exists because it is standard engineering practice.

### Classification used throughout

| Code | Meaning |
|---|---|
| **A** | Directly implemented in AHI source: an arithmetic, unit-conversion, interpolation, or explicit engineering formula. |
| **B** | Numerical method implemented in AHI source around a library primitive: iteration, finite difference, normalization, SVD-based diagnostic, cosine projection, hash/seed derivation, and similar. |
| **C** | Solved or defined internally by EPANET/WNTR; AHI configures, calls, and interprets it but does not implement the core algorithm. |
| **D** | Numerical routine inside SciPy (or a supporting numerical library primitive) called by AHI; AHI supplies inputs/Jacobian and interprets outputs. |
| **E** | Logical validation, policy, provenance, acceptance, or reporting rule. These are often inequalities and decisions, not physical equations. |
| **F** | Not implemented / explicitly outside scope. |

> **Important:** Class **C** and **D** equations can be part of a run even though AHI did not implement them. Class **E** rules can cause abstention without calculating a new physical value. Class **F** items must never be described as available capabilities.

---

## 1. Executive summary — what this project actually is

Voxvertex AHI is a **deterministic, evidence-aware hydraulic engineering foundation** for small steady-state pumping networks. Its implemented core does four things:

1. **Stage 2 — hydraulic foundation:** defines typed network objects in SI units, validates topology, calls EPANET 2.2 through WNTR for steady-state DDA hydraulics using Darcy–Weisbach, then computes selected energy quantities itself only when explicit efficiency boundaries exist.
2. **WP03 — synthetic data factory:** samples physical network configurations, generates operating trajectories, obtains solver-derived simulated truth, derives imperfect synthetic observations afterwards, makes group-level train/validation/test splits, and exports reproducible artifacts.
3. **WP04 — calibration baseline:** tests whether grouped pipe-resistance or pump-efficiency multipliers are identifiable, runs bounded robust least squares through the same hydraulic forward model, and validates on withheld windows. It abstains when evidence is weak, confounded, invalid, or solver failure occurs.
4. **WP05 — sparse-observation reconciliation:** applies explicit observation policies, reuses WP04 identifiability and fitting machinery, reruns Stage 2 at reconciled parameters, performs independent physical consistency checks, and reports either a reconciled state or a structured abstention.

It is **not** a live plant system, SCADA integration, automatic controller, state estimator, optimizer, machine-learning trainer, or verified energy-saving product.

### One-sentence description for a founder

> “We built a deterministic hydraulic-and-evidence engine that can simulate small pumping networks, generate honest synthetic sensor data, test whether physical parameters can be identified, and reconcile sparse observations while abstaining when the evidence is insufficient.”

### One-sentence description for an engineer

> “AHI is a typed SI-domain layer plus an EPANET 2.2 DDA/D-W adapter, with AHI-owned Darcy–Weisbach/reference energy equations, WP03 synthetic data generation, WP04 bounded robust calibration with identifiability gates, and WP05 observation-policy-driven reconciliation; WNTR/EPANET owns network solving and SciPy owns the nonlinear least-squares core.”

---

## 2. Authoritative status table

Do not infer project status from the root `README.md`. It is generic legacy “Pumping optimization” onboarding text and does not contain the reconciled AHI status. Use `docs/ahi-engineering-readme.md`, the stage documents, source code, and tests.

| Layer | Status in this tree | Evidence | What to say |
|---|---|---|---|
| Stage 2 hydraulic foundation | **Implemented, accepted/frozen** | `docs/stage-2-acceptance.md`; `src/ahi/domain`, `src/ahi/engineering`, `src/ahi/simulation`, `src/ahi/feasibility.py`; FX01–FX04 | “Implemented and frozen.” |
| WP03 synthetic data factory | **Implemented and tested** | `src/ahi/synthetic`, `docs/stage-3-synthetic-data.md`, WP03 tests, generated manifests | “Implemented; synthetic only; solver-derived truth and separately degraded observations.” |
| WP04 calibration | **Implemented; conservative status: not accepted pending independent review** | `src/ahi/calibration`; `docs/stage-4-wp04-calibration.md` says “ACCEPTED WITH LIMITATIONS”; `docs/ahi-engineering-readme.md` says implemented but not accepted pending independent review | “Implemented and heavily tested, but treat acceptance conservatively because the status wording conflicts across docs.” |
| WP05 reconciliation | **Implemented, accepted with conditions, frozen** | `docs/stage-5-wp05-reconciliation.md`; `src/ahi/reconciliation`; 41 WP05 tests | “Implemented and frozen with documented conditions and limitations.” |
| WP06 state estimation | **Not implemented — specification only** | `docs/stage-6-wp06-state-estimation.md`: pending approval, no implementation started | “Proposed design only.” |
| WP06 optimization draft | **Not implemented — proposed draft** | `docs/stage-6-wp06-optimization.md`: pending approval, no implementation started | “Proposed draft; not even the final WP06 target per the state-estimation spec.” |
| WP07, WP08–WP09 learning, WP10 | **Not implemented** | absent from `src/ahi`; excluded in stage docs | “Future work.” |
| UI, API, database, telemetry, SCADA/PLC/VFD writes, automatic pump control | **Not implemented** | no such source/dependencies; explicit non-goals | “Out of scope.” |
| Real plant validation, verified/customer savings | **Not implemented / not claimed** | all data synthetic; no field path exists | “No field validation and no verified savings.” |

### Known documentation inconsistencies

These are surfaced so they are not repeated as facts:

- `docs/solver-and-validation.md` contains a stale `pytest: 80 passed` line. Fresh full-suite result is `228 passed in 67.09s`.
- `docs/stage-4-wp04-calibration.md` says `ACCEPTED WITH LIMITATIONS`; `docs/ahi-engineering-readme.md` still says WP04 is “implemented but not accepted pending independent review.” This document uses the conservative status.
- `docs/stage-5-wp05-reconciliation.md` says no Git repository exists; this tree **is** a Git repository with a clean working tree before this new document was added. Its “no dependency lockfile” limitation remains true.
- Root `README.md` is not an AHI status document.

---

## 3. Repository map

### Implemented source packages

| Path | Responsibility |
|---|---|
| `src/ahi/engineering/` | SI constants, unit conversions, independent pipe hydraulics, and energy equations. No WNTR dependency. |
| `src/ahi/domain/` | Typed `Network`, `Junction`, `Reservoir`, `Pipe`, `Pump`, `PumpStation`, pump/efficiency curves, envelopes, state, and topology validation. No WNTR dependency. |
| `src/ahi/simulation/` | EPANET configuration, WNTR adapter, result objects, and solver metadata. This is the only production package that imports WNTR. |
| `src/ahi/feasibility.py` | Post-simulation policy checks on AHI result objects. Does not call the solver again. |
| `src/ahi/synthetic/` | WP03 configuration, scenario generation, network sampling, truth generation, observation degradation, leakage-safe splits, export. |
| `src/ahi/calibration/` | WP04 problem contracts, forward model, residuals, sensitivity, identifiability, bounded fitting, validation, orchestration. |
| `src/ahi/reconciliation/` | WP05 observation policies, problem adaptation, observability, consistency checks, reconciliation orchestration. |
| `examples/generate_synthetic_dataset.py` | Small reproducible WP03 export example. |
| `tests/` | FX01–FX04, architecture, units/energy, domain, adapter, drive policy, WP03/WP04/WP05, and integration tests. |
| `docs/` | Engineering model, solver validation, stage acceptance/status documents, and two non-implemented WP06 drafts. |

### Important architectural invariant

`tests/test_architecture.py` enforces:

- `ahi.domain` and `ahi.engineering` do **not** import WNTR.
- WNTR import is confined to `src/ahi/simulation/epanet.py`.
- Importing domain/engineering does not load WNTR into `sys.modules`.

This separation is why independent engineering calculations can be checked without a hydraulic solver.

---

## 4. Beginner concepts from zero

### 4.1 Flow

**Flow** `Q` is volume per time. AHI stores it in cubic metres per second, `m³/s`. A flow of `0.03 m³/s` means 30 litres pass a point each second.

### 4.2 Head

**Head** is energy per unit weight of water, expressed as a height in metres. AHI distinguishes:

- **Elevation head** `z`: physical height.
- **Pressure head** `p/(ρg)`: height equivalent of pressure.
- **Total head** `H = z + p/(ρg)`.
- **Pump head gain** `H_gain = H_discharge − H_suction` for a running pump.
- **Pipe head loss** `h_loss = H_start − H_end`.

**Discharge pressure head is not pump head gain.** This distinction is enforced in tests and feasibility checks.

### 4.3 Friction

As water moves through a pipe, energy is lost. Darcy–Weisbach expresses major loss using pipe length, diameter, velocity, and a dimensionless friction factor. Minor losses from fittings are represented by `K`.

### 4.4 Pump curve

A pump curve maps flow to head. AHI uses piecewise-linear interpolation between supplied points. EPANET may fit a power-law curve when exactly three points are supplied, so AHI and EPANET can agree at supplied points but differ between them.

### 4.5 Energy

Hydraulic power is the power delivered to the water:

`P_hydraulic = ρ g Q H_gain`

AHI only reports shaft power, electrical power, and specific energy when the user supplies explicit pump efficiency and motor/drive boundary information. Missing boundary information produces `None`, never an assumed unity efficiency.

### 4.6 Synthetic truth versus observation

WP03 first asks EPANET for **simulated truth**, then separately creates noisy/degraded **observations**. Observations never feed back into truth. This prevents a fake learning loop where the “measurement” quietly changes the simulation.

### 4.7 Calibration

Calibration asks: given observations, can we adjust a limited set of physical multipliers to better match them? WP04 refuses to estimate when the evidence is insufficient, rank-deficient, confounded, boundary-active, or fails withheld validation.

### 4.8 Reconciliation

WP05 asks: given sparse, late, masked, stale, or conflicting observations, what current state can honestly be stated? It can answer “reconciled,” but it can also explicitly abstain.

---

## 5. End-to-end workflows

### 5.1 Stage 2 run

1. Build typed `Network` objects under `src/ahi/domain/`.
2. `validate_network()` checks IDs, references, topology, reservoirs, and demand reachability.
3. `EpanetAdapter` in `src/ahi/simulation/epanet.py` converts the network to a WNTR model:
   - `headloss = D-W`
   - `demand_model = DDA`
   - `inpfile_units = LPS`
   - viscosity supplied as relative viscosity
   - `duration = 0 s`
   - `trials = 200`, `accuracy = 1e-8`, `checkfreq = 2`, `maxcheck = 10`, `damplimit = 0`, `unbalanced = STOP`
4. `wntr.sim.epanet.EpanetSimulator` calls EPANET 2.2. AHI does not implement the network solver.
5. AHI converts raw solver output into typed results, computes `head_gain`, pipe loss, and selected AHI energy equations when boundaries exist.
6. `evaluate_feasibility()` produces structured violations; `is_feasible = not violations`.

### 5.2 WP03 synthetic dataset

1. `GeneratorConfig` fixes seeds, families, counts, trajectories, timestamps, and sampling ranges.
2. `sample_configuration()` samples physical parameters deterministically.
3. `build_scenarios()` creates trajectories such as constant, ramp, step, multi-step, source change, speed change, and status change.
4. `build_truth()` runs each operating point through the Stage 2 adapter. Failures/rejections are recorded, not emitted as truth.
5. `generate_observations()` derives synthetic sensor rows from truth using configured noise, bias, dropout, delay, outage, and masks.
6. `assign_splits()` groups by physical configuration before windowing and records leakage checks.
7. `export_dataset()` writes:
   - `graph.json`
   - `truth.parquet`
   - `observations.parquet`
   - `split_manifest.json`
   - `generator_manifest.json`

### 5.3 WP04 calibration

1. Build a problem from train windows and withheld validation windows.
2. Evaluate baseline residuals.
3. Compute bounded normalized finite-difference sensitivities.
4. Run identifiability gates: observation count, rank, conditioning, singular values, parameter sensitivity, parameter/bias/demand confounding.
5. Fit eligible parameters with `scipy.optimize.least_squares(method="trf", loss="soft_l1")`, bounded to `[-1, 1]` normalized coordinates.
6. Recheck identifiability at the fitted point.
7. Check bound activity and scaled RMS.
8. Evaluate withheld windows only after fitting.
9. Emit `ACCEPTED`, `REJECTED`, `INSUFFICIENT_EVIDENCE`, or `FAILED` with structured reasons.

### 5.4 WP05 reconciliation

1. Normalize observations and preserve event time separately from arrival time.
2. Apply quality, lateness, staleness, unit, source, and applicability policies.
3. Resolve duplicates deterministically; exclude all conflicting members.
4. Build a calibration problem from usable observations.
5. Reuse WP04 observability and fitting; no second hydraulic solver exists.
6. Simulate the reconciled network state.
7. Compare observations to the reconciled state and run independent consistency checks.
8. Evaluate withheld validation windows.
9. Return `RECONCILED` only when validation passes with usable data; otherwise abstain with structured reasons.

---

## 6. Equation inventory — complete classification index

The following sections give the full detail required for each equation: name, formula, plain-English meaning, variables, units, purpose, project usage, exact file/function, test, worked example, output meaning, and class.

### 6.1 Class A — directly implemented in AHI

#### A0. Constants and unit constants

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| A0.1 | Standard gravity `g = 9.80665 m/s²` | Fixed gravity used in head/pressure/energy calculations. | `src/ahi/engineering/constants.py`; imported by energy, units, WP05 consistency. | `ρg = 998.2 × 9.80665 = 9790.02433 Pa/m`. | Pressure gained per metre of water head at reference density. | `tests/test_units_and_energy.py::test_pressure_conversions_are_exact_si`, energy tests. | A |
| A0.2 | Water density `ρ = 998.2 kg/m³` | Reference water density at 20 °C. | `src/ahi/engineering/constants.py`; energy and WP05 checks. | `p = hρg`; for `h=17 m`, `p=166430.41461 Pa`. | Converts head to pressure with AHI reference density. | `tests/test_units_and_energy.py::test_total_head_combines_elevation_and_pressure_head`. | A |
| A0.3 | Physical water viscosity `ν = 1.004e-6 m²/s` | Independent 20 °C reference viscosity used by AHI hydraulics. | `src/ahi/engineering/constants.py`; `hydraulics.reynolds_number`. | `Re = 4Q/(πDν)` with this value gives the physical reference, not EPANET default. | Reynolds number basis for AHI reference friction. | FX01 helper consistency tests. | A |
| A0.4 | EPANET default viscosity conversion: `ν_EPANET_SI = 1.1e-5 ft²/s × 0.3048² = 1.02193344e-6 m²/s` | Converts EPANET documented default from ft²/s to m²/s. | `src/ahi/engineering/constants.py`; adapter reports both viscosity values. | `1.1e-5 × 0.09290304 = 1.02193344e-6`. | Matches EPANET default so relative viscosity can be `1.0`. | `tests/test_adapter_configuration.py::test_adapter_records_epanet_and_darcy_weisbach_configuration`. | A |
| A0.5 | `KWH_TO_J = 3.6e6 J/kWh` | Exact energy-unit conversion. | `src/ahi/engineering/energy.py`; SEC conversion. | `0.5 kWh = 1.8e6 J`. | Converts kWh to joules. | `tests/test_units_and_energy.py::test_specific_energy_consumption`. | A |
| A0.6 | US gallon `= 3.785411784e-3 m³`; minute `= 60 s`; hour `= 3600 s` | Exact unit definitions used by flow conversion. | `src/ahi/engineering/units.py`. | `1 US gpm = 3.785411784e-3 / 60 = 6.30901964e-5 m³/s`. | Converts gpm to SI flow. | `tests/test_units_and_energy.py::test_flow_conversions_are_exact_si`. | A |
| A0.7 | psi `= 6894.757293168 Pa`; conventional `mH₂O` uses `ρ=1000 kg/m³`, `g=9.80665 m/s²` | Pressure conversion constants. | `src/ahi/engineering/units.py`. | `1 psi = 6894.757293168 Pa`; `1 mH₂O = 9806.65 Pa`. | Converts user pressure units to Pa. | `tests/test_units_and_energy.py::test_pressure_conversions_are_exact_si`. | A |

#### A1. Unit conversions

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| A1.1 | `Q_SI = Q_input × factor` | Flow conversion to `m³/s`. Factors: `m³/s=1`, `m³/h=1/3600`, `L/s=1e-3`, `L/min=1e-3/60`, `US gpm=3.785411784e-3/60`. | `src/ahi/engineering/units.py::flow_to_si`. | `180 m³/h × 1/3600 = 0.05 m³/s`. | Same physical flow in SI. | `test_flow_conversions_are_exact_si`. | A |
| A1.2 | `Q_input = Q_SI / factor` | Reverse flow conversion. | `src/ahi/engineering/units.py::flow_from_si`. | `0.05 / (1/3600) = 180 m³/h`. | Round-trip display conversion. | `test_flow_conversions_are_exact_si`. | A |
| A1.3 | `p_Pa = p_input × factor` | Pressure conversion to Pa. Factors: `Pa=1`, `kPa=1e3`, `bar=1e5`, `psi=6894.757293168`, `mH₂O=1000×9.80665`. | `src/ahi/engineering/units.py::pressure_to_si_pa`. | `0.5 bar = 50000 Pa`. | Same physical pressure in Pa. | `test_pressure_conversions_are_exact_si`. | A |
| A1.4 | `h_p = p / (ρ g)` | Pressure head in metres. | `src/ahi/engineering/units.py::pressure_to_head_m`. | `49033.25 / (1000 × 9.80665) = 5 m`. | Height of water equivalent to pressure. | `test_total_head_combines_elevation_and_pressure_head`. | A |
| A1.5 | `p = h ρ g` | Pressure from pressure head. | `src/ahi/engineering/units.py::head_to_pressure_pa`; adapter junction pressure. | `5 × 998.2 × 9.80665 = 48951.17 Pa`. | Pa for AHI reference density. | `test_pressure_conversions_are_exact_si`; FX02. | A |
| A1.6 | `H = z + p/(ρg)` | Total head. | `src/ahi/engineering/units.py::total_head_m`. | `12 + 49033.25/(1000×9.80665) = 17 m`. | Elevation plus pressure head. | `test_total_head_combines_elevation_and_pressure_head`. | A |

#### A2. Pipe hydraulics

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| A2.1 | Velocity `V = 4 abs(Q)/(πD²)` | Mean pipe velocity in `m/s`; magnitude only. | `src/ahi/engineering/hydraulics.py::velocity_m_s`. | `Q=0.04`, `D=0.25` → `V=0.8148733086 m/s`. | Average speed in the pipe. | `test_fx01_velocity_reynolds_and_friction_helpers_are_consistent`. | A |
| A2.2 | Reynolds number `Re = 4 abs(Q)/(πDν)` | Dimensionless turbulence indicator. | `src/ahi/engineering/hydraulics.py::reynolds_number`; default `ν=1.004e-6`. | FX01 with EPANET-default `ν=1.02193344e-6` gives `Re=199345.984`. | Flow regime indicator. | FX01 tests. | A |
| A2.3 | Laminar friction `f = 64/Re` for `Re < 2000` | Darcy friction factor for laminar flow; dimensionless. | `src/ahi/engineering/hydraulics.py::friction_factor`. | `Re=1000` → `f=0.064`. | Friction factor without iteration. | `test_laminar_friction_uses_64_over_reynolds_number`. | A |
| A2.4 | Swamee–Jain initializer `f₀ = 0.25 / [log10(εᵣ/3.7 + 5.74/Re^0.9)]²` | Explicit approximation used only as the initial guess for AHI Colebrook iteration. | `src/ahi/engineering/hydraulics.py::_colebrook_white_friction_factor`. | FX01 `εᵣ=0.0004`, `Re=199345.984` → `f₀=0.0183921425`. | Starting value, not final AHI turbulent `f`. | FX01 independent Colebrook reference. | A |
| A2.5 | Velocity head `V²/(2g)` | Kinetic energy per unit weight, in metres. | `src/ahi/engineering/hydraulics.py::darcy_weisbach_head_loss`. | `V=0.8148733086` → `0.0338555220 m`. | Head available to be lost through major/minor resistance. | FX01 loss test. | A |
| A2.6 | Major loss `h_f = f(L/D)V²/(2g)` | Darcy–Weisbach pipe friction loss, m. | `src/ahi/engineering/hydraulics.py::darcy_weisbach_head_loss`. | FX01 `f=0.018297196`, `L=200`, `D=0.25` → `0.4955688961 m`. | Distributed pipe friction loss. | `test_fx01_head_loss_matches_independent_colebrook_reference`. | A |
| A2.7 | Minor loss `h_m = K V²/(2g)` | Fitting/minor loss, m; `K` dimensionless. | `src/ahi/engineering/hydraulics.py::darcy_weisbach_head_loss`. | FX01 `K=0.5` → `0.0169277610 m`. | Local loss from fittings/entrances. | FX01 loss test. | A |
| A2.8 | Total loss `h_loss = h_f + h_m` | Total AHI reference pipe head loss, m. | `src/ahi/engineering/hydraulics.py::darcy_weisbach_head_loss`; tests use an independent bisection oracle. | FX01 `0.4955688961 + 0.0169277610 = 0.5124966571 m`. | AHI-computed loss, not EPANET’s reported hydraulic gradient. | `test_fx01_head_loss_matches_independent_colebrook_reference`. | A |

#### A3. Pump curves and network arithmetic

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| A3.1 | Piecewise-linear pump head `H_base(Q)=H_low+[(Q−Q_low)/(Q_high−Q_low)](H_high−H_low)` | AHI interpolation between adjacent curve points; `Q` in `m³/s`, `H` in m. | `src/ahi/domain/types.py::PumpCurve.head_at_flow`. | Points `(0,45)`, `(0.03,38.25)`, `(0.06,18)`: `H(0.045)=38.25+(0.045−0.03)/0.03×(18−38.25)=28.125 m`. | AHI pump curve head at flow. | `test_pump_curve_interpolation_and_affinity_laws`. | A |
| A3.2 | Affinity law `H(Q,s)=s²H_base(Q/s)` | Speed-scaled pump head; `s` dimensionless. | `src/ahi/domain/types.py::PumpCurve.head_at_speed`. | `Q=0.024`, `s=0.8`, base `Q/s=0.03`, `H=0.8²×38.25=24.48 m`. | Head at variable speed. | `test_pump_curve_interpolation_and_affinity_laws`; FX02 variable-speed test. | A |
| A3.3 | Efficiency interpolation `η(Q)=η_low+[(Q−Q_low)/(Q_high−Q_low)](η_high−η_low)` | Linear interpolation of user-supplied efficiency curve; fraction. | `src/ahi/domain/types.py::EfficiencyCurve.efficiency_at_flow`. | Between `(0.01,0.70)` and `(0.03,0.75)`, `η(0.02)=0.725`. | Pump efficiency at simulated flow. | `test_efficiency_curve_validation_and_lookup`. | A |
| A3.4 | Total demand `Q_demand,total = Σ demand_junction` | Sum of declared positive junction demands, `m³/s`. | `src/ahi/domain/models.py::Network.total_demand_m3_s`; adapter summary. | `0.02 + 0.03 = 0.05 m³/s`. | Expected delivered demand for feasibility check. | `test_valid_network_and_indexes`; FX03. | A |
| A3.5 | Reservoir net outflow `Q_reservoir,net = −demand` | Sign conversion of EPANET reservoir demand, `m³/s`. | `src/ahi/simulation/epanet.py::EpanetAdapter._convert_results`. | EPANET demand `−0.06` → net outflow `+0.06 m³/s`. | Positive outflow from reservoir. | FX03/FX04 continuity tests. | A |
| A3.6 | Pipe head loss from solved heads `h_loss = H_start − H_end` | Total loss derived from EPANET total heads, m. | `src/ahi/simulation/epanet.py::EpanetAdapter._convert_results`. | `48.25 − 47.951656 = 0.298344 m`. | AHI-derived loss from solver heads. | FX02 test. | A |
| A3.7 | Pipe loss magnitude and gradient `abs(h_loss)`, `abs(h_loss)/L` | Positive magnitude, m; gradient, m/m. | `src/ahi/simulation/epanet.py::EpanetAdapter._convert_results`. | `0.298344/200 = 0.00149172 m/m`. | Reporting and feasibility-friendly values. | adapter tests. | A |
| A3.8 | Pump head gain `H_gain = H_discharge − H_suction` for running pump, else `0.0` | Total-head difference across a running pump, m; closed/standby pumps report zero gain. | `src/ahi/simulation/epanet.py::EpanetAdapter._convert_pump_result`. | `48.25 − 10.00 = 38.25 m`. | Actual head added to water. | `test_fx02_flow_head_hydraulic_power_and_electrical_power`; FX03 stopped pump. | A |

#### A4. Energy equations

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| A4.1 | Hydraulic power `P_h = ρ g Q H_gain` | Power delivered to water, W. `H_gain` must be pump gain, not discharge pressure head. | `src/ahi/engineering/energy.py::hydraulic_power_w`; adapter pump results. | `998.2×9.80665×0.03×38.25 = 11232.875239 W` (documented rounded `11232.876 W`). | Water-side power. | `test_hydraulic_power_matches_rho_g_q_h`; FX02. | A |
| A4.2 | Pump efficiency `η_p = P_h/P_shaft` (hydraulic power divided by shaft/input power at the declared boundary) | Fraction; AHI rejects `η > 1+1e-9` and clamps tiny overshoot to 1. The caller must state the boundary: pump-shaft input and wire-to-water electrical input are different quantities. | `src/ahi/engineering/energy.py::pump_efficiency`. | `P_h=72.5 W`, `P_shaft=100 W` → `η=0.725`. | Pump hydraulic efficiency diagnostic/boundary; electrical input power is calculated separately by `electrical_input_power_w`. | `test_pump_and_wire_to_water_efficiency_are_distinct`. | A |
| A4.3 | Shaft power `P_shaft = P_h/η_p` | Shaft input to pump, W. | `src/ahi/engineering/energy.py::shaft_power_w`; adapter. | `11232.875239/0.71875 = 15628.348159 W`. | Power required at pump shaft. | FX02 test; drive policy tests. | A |
| A4.4 | Direct-motor electrical power `P_elec = P_shaft/η_motor` | Electrical input, W; motor efficiency explicit in `(0,1]`. | `src/ahi/engineering/energy.py::electrical_input_power_w`; `src/ahi/domain/models.py::Pump.electrical_boundary_available`. | `15628.348159/0.93 = 16804.67544 W`. | Electrical power for direct motor. | `test_direct_motor_calculates_electrical_power_from_motor_only`. | A |
| A4.5 | VFD electrical power `P_elec = P_shaft/(η_motor η_drive)` | Electrical input with explicit drive loss, W. | `src/ahi/engineering/energy.py::electrical_input_power_w`; VFD boundary requires both efficiencies. | `15628.348159/(0.93×0.97)=17324.407670 W`. | Electrical power including drive loss. | `test_vfd_calculates_electrical_power_from_motor_and_drive`. | A |
| A4.6 | Wire-to-water efficiency direct `η_w2w = η_p η_motor`; VFD `η_w2w = η_p η_motor η_drive` | Overall fraction from electrical input to hydraulic output. | `src/ahi/engineering/energy.py::wire_to_water_efficiency`. | `0.71875×0.93×0.97 = 0.64849375`. | End-to-end steady-state efficiency. | `test_pump_and_wire_to_water_efficiency_are_distinct`; drive policy tests. | A |
| A4.7 | Specific energy `SEC_J = E_J/V_m³` | J/m³. | `src/ahi/engineering/energy.py::specific_energy_consumption_j_per_m3`. | `1.8e6 J / 180 m³ = 10000 J/m³`. | Energy per volume. | `test_specific_energy_consumption`. | A |
| A4.8 | Specific energy `SEC_kWh = E_kWh/V_m³` | kWh/m³; implemented via J conversion then divided by `3.6e6`. | `src/ahi/engineering/energy.py::specific_energy_consumption_kwh_per_m3`. | `20 kWh / 180 m³ = 0.111111 kWh/m³`. | Energy intensity per volume. | `docs/energy.md`; notebook assertion; `test_specific_energy_consumption`. | A |
| A4.9 | Power-based SEC `SEC = P_elec/(Q×3.6e6)` | kWh/m³ from W and `m³/s`. | `src/ahi/engineering/energy.py::specific_energy_from_power_and_flow_kwh_per_m3`; adapter totals. | `17324.407670/(0.03×3.6e6)=0.160411182 kWh/m³`. | Steady-state energy per pumped volume. | FX02 test. | A |
| A4.10 | Legacy notebook SEC `SEC = P_kW/Q_m3h` | kWh/m³; not part of packaged `ahi` library. | `src/energy.py`; `notebooks/energy.ipynb`; `docs/energy.md`. | `20 kW / 180 m³/h = 0.111111 kWh/m³`. | Legacy illustration only. | notebook assertion. | A |

#### A5. Adapter arithmetic and totals

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| A5.1 | Junction pressure `p_Pa = pressure_m × ρ × g` | Converts EPANET pressure head in metres to Pa using AHI density. | `src/ahi/simulation/epanet.py::EpanetAdapter._convert_results`. | `5 m × 998.2 × 9.80665 = 48951.17173 Pa`. | Pressure reported in AHI result object. | adapter/FX tests. | A |
| A5.2 | Required pressure `p_req = max(global_min_pressure_m, junction.required_pressure_m or 0)` | m; assessment-only, never sent to EPANET. | `src/ahi/simulation/epanet.py::EpanetAdapter._convert_results`; `src/ahi/feasibility.py::evaluate_feasibility`. | Global `8 m`, junction `12 m` → required `12 m`. | Pressure threshold for low-pressure violation. | `test_fx02_insufficient_delivery_pressure_is_reported_not_silently_accepted`. | A/E |
| A5.3 | Running-pump flow total `Q_total = Σ Q_running_pumps` | m³/s. | `src/ahi/simulation/epanet.py::EpanetAdapter._summarise`; stored as `SimulationResult.summary`. | `0.03 + 0.03 = 0.06 m³/s`. | Total pumped flow. | FX03 test. | A |
| A5.4 | All-or-nothing totals: if any active pump lacks required energy boundary, total is `None`; if all present, total is sum | Policy around summation. | `src/ahi/simulation/epanet.py::EpanetAdapter._summarise`; stored as `SimulationResult.summary`. | One complete pump + one incomplete → electrical total `None`. | Prevents partial fabricated totals. | `test_fx03_incomplete_energy_boundary_does_not_partially_report_totals`. | A/E |
| A5.5 | Network total SEC from totals `SEC_total = P_elec,total/(Q_total×3.6e6)` | kWh/m³. | `src/ahi/simulation/epanet.py::EpanetAdapter._summarise`. | `34830.540/(0.06×3.6e6)=0.161252 kWh/m³`. | Whole-network reported energy intensity. | FX03 test. | A |

#### B1. AHI Colebrook–White iteration

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B1.1 | Implicit Colebrook–White solved by fixed point: `f_{k+1} = [-2 log10(εᵣ/3.7 + 2.51/(Re√f_k))]⁻²` | Dimensionless friction factor; `εᵣ = ε/D`. | `src/ahi/engineering/hydraulics.py::_colebrook_white_friction_factor`; Swamee–Jain start; tolerance `1e-12`; max `100` iterations. | FX01 converges from `f₀=0.0183921425` to `f=0.0182971960`. | AHI independent turbulent friction factor. | `test_fx01_head_loss_matches_independent_colebrook_reference`; bisection oracle in `tests/support.py`. | B |
| B1.2 | Convergence failure: if `abs(f_{k+1}−f_k) > 1e-12` after 100 iterations, raise `ValidationError(code="friction_factor_convergence")` | Numerical guard. | `src/ahi/engineering/hydraulics.py::_colebrook_white_friction_factor`. | No numeric example; failure path is a guard, not a value. | Prevents silent use of unconverged `f`. | invalid-input FX01 tests. | B/E |

### 6.2 Class C — solved or defined by EPANET/WNTR, not implemented in AHI

These entries are part of a run, but their formulas/algorithms are **not** in AHI source. AHI configures the solver, passes a network, and interprets typed results. Do not claim AHI “solved” these equations.

| ID | Name / documented relationship | Plain meaning and units | Project usage | Worked evidence | Output meaning | Exact AHI boundary | Relevant test | Class |
|---|---|---|---|---|---|---|---|---|
| C1 | Steady-state junction continuity: inflow equals outflow plus demand | At each junction, water is conserved; `m³/s`. | EPANET solves the network hydraulic state. AHI only validates network connectivity and sums demands. | FX03 two identical pumps each `0.03 m³/s` give total `0.06 m³/s` equal to demand. | Solved flows satisfying continuity. | `src/ahi/simulation/epanet.py::EpanetAdapter.simulate`; `wntr.sim.epanet.EpanetSimulator`. | `test_fx03_identical_parallel_pumps_split_flow_and_share_head`. | C |
| C2 | Loop/energy head-loss balance around network paths | Head losses around closed loops balance; m. | EPANET internal hydraulic solver. | FX04 dissimilar pumps share a common head while splitting flow. | Solved heads satisfying energy relationships. | `src/ahi/simulation/epanet.py::EpanetAdapter.simulate`. | `test_fx04_dissimilar_curves_with_equal_shutoff_split_by_flow_coefficient`. | C |
| C3 | EPANET 2.2 Darcy–Weisbach friction: Hagen–Poiseuille for `Re ≤ 2000`, E. Dunlop interpolating polynomials for `2000 < Re < 4000`, and explicit Swamee–Jain approximation of Colebrook–White for `Re ≥ 4000` | Solver-internal friction factor; not identical to AHI’s independent Colebrook reference, especially in the transitional band. | AHI sets `headloss="D-W"` but does not override the solver formula; AHI applies `64/Re` for `Re < 2000` and its own Colebrook–White iteration from `Re ≥ 2000` while reporting `2000 ≤ Re < 4000` as transitional without interpolation. | FX01 AHI exact Colebrook loss `0.5124966571 m`; EPANET `0.514644623 m`; documented difference `0.419%`. | Solver’s friction loss, which differs slightly from AHI reference. | `src/ahi/simulation/config.py`; `src/ahi/simulation/epanet.py` metadata `friction_formula`; EPANET 2.2 `hydcoeffs.c`. | `test_fx01_head_loss_matches_independent_colebrook_reference`; adapter configuration test. | C |
| C4 | Three-point pump-curve power fit `H = A − B Q^C` | EPANET internal curve fitting for exactly 3 points. | AHI writes supplied points unchanged; EPANET may fit a power curve. | Points `(0,45),(0.03,38.25),(0.06,18)`: AHI and EPANET agree at supplied points; at `Q=0.045`, AHI `28.125 m` vs EPANET `29.8125 m`. | Solver curve head between supplied points. | `src/ahi/simulation/epanet.py::_build_wntr_model`; `docs/solver-and-validation.md`. | `test_pump_curve_interpolation_and_affinity_laws`; solver validation doc. | C |
| C5 | Demand-driven analysis (DDA) | Fixed junction demands; EPANET may report negative pressure rather than reducing demand. | AHI rejects PDD and only permits `demand_model="DDA"`. | Adapter test confirms low/negative pressure is reported with warnings/violations. | Solver pressure result under fixed demand. | `src/ahi/simulation/config.py`; adapter. | `test_low_pressure_and_negative_pressure_are_reported_without_hiding_the_simulation`. | C |
| C6 | EPANET convergence controls: `trials=200`, `accuracy=1e-8`, `checkfreq=2`, `maxcheck=10`, `damplimit=0`, `unbalanced=STOP` | Numerical solver settings, not AHI equations. | AHI validates and writes these settings. | Adapter configuration test records them. | Convergence behavior and failure policy. | `src/ahi/simulation/config.py`; `epanet.py::_build_wntr_model`. | `test_adapter_records_epanet_and_darcy_weisbach_configuration`. | C/E |
| C7 | EPANET internal energy report | EPANET can report energy, but AHI does not use it for AHI electrical power. | AHI computes its own energy chain from simulated flow/head gain and explicit boundaries. | FX02 electrical power is AHI-calculated; provenance is `SIMULATED_WITH_CALCULATED_ENERGY`. | Not used as authoritative electrical result. | `docs/solver-and-validation.md`; `epanet.py` pump energy conversion. | FX02/FX03 energy tests. | C |
| C8 | EPANET reported pipe `headloss` is a hydraulic gradient (m/m) and friction factor can include minor-loss equivalence | Solver reporting semantics. | AHI recomputes total pipe loss from start/end total heads and stores solver factor only as `solver_friction_factor`. | FX02 simulated pipe difference `0.298344 m`; independent pipe reference `0.297332 m`. | Raw solver diagnostics, not AHI total head-loss output. | `src/ahi/simulation/epanet.py::EpanetAdapter._convert_results`; `docs/solver-and-validation.md`. | FX02 test; adapter tests. | C |

### 6.3 Class D — numerical routines inside SciPy/numerical libraries

AHI calls these routines; it does not implement the internal algorithm. It is correct to say “AHI used `least_squares`,” not “AHI invented the TRF solver.”

| ID | Name / formula | Plain meaning and units | Project usage | Worked example | Output meaning | Exact source/boundary | Relevant test | Class |
|---|---|---|---|---|---|---|---|---|
| D1 | Bounded robust least squares: minimize `Σ ρ((r_i/f_scale)²)` over `u ∈ [-1,1]^p`, `method="trf"` | Finds normalized parameter values that best match scaled residuals while respecting bounds. | WP04 `fit_parameters`; WP05 reuses it. | Linear analytic case recovers `p≈1.4`; hydraulic case recovers resistance multiplier `≈1.25`. | Optimizer values plus `success`, `cost`, `nfev`, `optimality`, `active_mask`, `status`. | AHI call in `src/ahi/calibration/fitting.py::fit_parameters`; algorithm in `scipy.optimize.least_squares`. | `test_fit_recovers_linear_parameter`; `test_resistance_multiplier_is_recovered_with_withheld_validation`. | D |
| D2 | SciPy `soft_l1` loss: with `z=(r/f_scale)²`, `ρ(z)=2(√(1+z)−1)`; SciPy cost `0.5 f_scale² Σρ(z)` | Robust loss that grows more slowly than squared error, reducing outlier pull. | Configured by `CalibrationConfig.loss` default `soft_l1`, `f_scale=1.0`. | For one residual `r=3`, `z=9`, `ρ=2(√10−1)=4.324555`; squared-error half-cost would be `4.5`. | Less extreme penalty for large residuals. | Formula verified in installed SciPy `1.18.1` `scipy/optimize/_lsq/least_squares.py::soft_l1`; AHI only passes `loss` and `f_scale`. | `test_robust_loss_resists_a_single_outlier`. | D |
| D3 | SciPy trust-region reflective step machinery | Internal update algorithm for bounded nonlinear least squares. | Not implemented in AHI; AHI supplies residual and explicit Jacobian. | No AHI source formula; do not claim one. | Solver iterates within bounds. | `scipy.optimize.least_squares(method="trf")`; AHI call only. | optimizer termination/max_nfev tests verify outputs, not internal derivation. | D |
| D4 | NumPy `np.linalg.svd(matrix, full_matrices=False)` | Singular-value decomposition of the AHI-computed Jacobian. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`. | Hand Jacobian `[[-3,0],[0,-4]]` gives singular values `[4,3]`. | Basis for AHI rank/conditioning diagnostics. | AHI calls NumPy; rank rules are AHI class B. | `test_jacobian_matches_hand_computed_matrix`. | D |
| D5 | NumPy vector norms/dot/mean used inside AHI diagnostics | Norm, cosine projection, centering. | Sensitivity and confounding calculations. | Bias direction for `n=3` is `[1/√3,1/√3,1/√3]`. | Direction comparison metrics. | `src/ahi/calibration/sensitivity.py::_unit` and related code. | bias/demand confounding tests. | D |

### 6.4 Class B — numerical methods implemented in AHI (WP04)

#### B2. Parameter normalization and denormalization

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B2.1 | Linear normalization `u = (2T(p) − T(L) − T(U))/(T(U)−T(L))`, clipped to `[-1,1]`; `T(x)=x` or `ln(x)` | Maps physical parameter to bounded optimizer coordinate; `p` in parameter units, `u` dimensionless. | `src/ahi/calibration/types.py::normalize_parameter`. | Bounds `[0.5,2.0]`, `p=1.25` → `u=0`; bounds `[1,10]`, `p=2` with log → `u=-0.3979400087`. | Shared scale for sensitivity/fitting. | `test_parameter_scaling_round_trips_and_maps_bounds`; `test_log_scaling_rejects_non_positive_bounds`. | B |
| B2.2 | Denormalization `T(p)=T(L)+(u+1)×0.5×(T(U)−T(L))`; `p=exp(T(p))` for log, otherwise `p=T(p)` | Maps optimizer coordinate back to physical value; clipped to bounds. | `src/ahi/calibration/types.py::denormalize_parameter`. | `u=0`, bounds `[0.5,2.0]` → `p=1.25`; log `u=-0.3979400087`, bounds `[1,10]` → `p=2`. | Physical multiplier passed to forward model. | `test_parameter_scaling_round_trips_and_maps_bounds`. | B |
| B2.3 | Start clipping `u₀ = clip(u_ref, -1+1e-12, 1−1e-12)` | Avoids exact bound start. | `src/ahi/calibration/fitting.py::_clip_start`. | `u_ref=1` → `0.999999999999`. | Stable optimizer start. | bound detection/determinism tests. | B |

#### B3. Parameter proposal application

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B3.1 | Pipe resistance proposal: for each targeted pipe, `L' = L×m`, `K' = K×m` | Scales major and minor resistance together; `L` in m, `K` dimensionless, `m` dimensionless. This is a **mathematical grouped-resistance proxy** in the model, not evidence of a physical pipe modification. | `src/ahi/calibration/forward.py::apply_proposal`; WP04/WP05. | `L=200 m`, `K=0.5`, `m=1.25` → `L'=250 m`, `K'=0.625`. | New hydraulic network for next solver run. | `test_resistance_multiplier_is_recovered_with_withheld_validation`; helper `tests/calibration_support.py::independent_proposal`. | B |
| B3.2 | Pump efficiency proposal: for each curve point, `(Q',η')=(Q, η×m)` | Scales all efficiency points; reject if any `η'>1`. | `src/ahi/calibration/forward.py::apply_proposal`. | `η=0.80`, `m=1.1` → `η'=0.88`. | New efficiency curve for energy calculation. | `test_efficiency_multiplier_is_recovered`; `test_problem_rejects_efficiency_bound_above_curve_maximum`. | B |

#### B4. Residuals and residual statistics

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B4.1 | Scaled residual `r_i = (measured_i − simulated_i)/scale_i` | Dimensionless misfit; positive means measurement exceeds simulation. | `src/ahi/calibration/residuals.py::build_residuals`. | Measured `30.08 m`, simulated `30.00 m`, scale `0.1 m` → `r=0.8`. | One observation’s normalized error. | `tests/calibration_support.py`; recovery/mismatch tests. | B |
| B4.2 | RMS `= √(Σr_i²/n)`, mean `= Σr_i/n`, max absolute `= max abs(r_i)` | Residual summary statistics; dimensionless. | `src/ahi/calibration/residuals.py::ResidualVector.statistics`. | For `[0.5,−0.25,1.0]`: RMS `0.6614378278`, mean `0.4166666667`, max abs `1.0`. | Fit/bias/worst-case diagnostics. | `test_fit_recovers_linear_parameter`; validation tests. | B |
| B4.3 | Invalid residual policy: forward failure, unavailable prediction, or non-finite residual gets `residual=None` and a reason | No fabricated zero. | `src/ahi/calibration/residuals.py::build_residuals`. | Missing prediction → `predicted_value_unavailable`. | Observation excluded with explanation. | `test_unavailable_prediction_aborts_fit`; `test_failed_forward_aborts_fit_without_fabricated_estimate`. | E |

#### B5. Bounded finite-difference sensitivity and optimizer Jacobian

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B5.1 | Perturbation stencil: `u−=max(u−Δ,−1)`, `u+=min(u+Δ,1)` | Bounded step in normalized coordinates. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`; `src/ahi/calibration/fitting.py::jacobian`. | `u=0`, `Δ=1e-3` → `[−0.001,+0.001]`; at `u=1` (upper bound), one-sided backward perturbation to `0.999`. | Valid perturbation points. | boundary perturbation tests. | B |
| B5.2 | Central derivative `J_ij = (r_i(u_j+) − r_i(u_j−)) / (u_j+ − u_j−)` | Sensitivity of residual/observation `i` to parameter `j`; dimensionless per normalized unit. Rows are residuals/observations, columns are parameters. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`; local `jacobian` inside `src/ahi/calibration/fitting.py::fit_parameters`. | Hand linear case slopes `6`, `8` with `dp/du=0.5` gives Jacobian columns `[-3,0]` and `[0,-4]` (so row/observation sensitivities by parameter column). | Local derivative matrix. | `test_jacobian_matches_hand_computed_matrix`. | B |
| B5.3 | One-sided derivative at bounds: forward `(r_i(u_j+) − r_i(u_j)) / (u_j+ − u_j)`; backward `(r_i(u_j) − r_i(u_j−)) / (u_j − u_j−)` | Boundary-safe derivative. At the upper normalized bound the valid perturbation is backward; at the lower bound it is forward. | Same two functions as B5.2. | Lower-bound case expects derivative `-1.0`. | Avoids stepping outside bounds. | `test_boundary_perturbation_is_one_sided_and_finite`; `test_lower_bound_perturbation_is_one_sided_and_finite`. | B |
| B5.4 | Failed perturbation is recorded with parameter identity and `sensitivity=None`, never zero | Prevent fake evidence. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`. | Solver failure during perturbation → failed perturbation, no Jacobian column. | Parameter remains unexplained, not “insensitive.” | `test_failed_perturbation_is_not_zero_sensitivity`. | E |

#### B6. SVD-based identifiability diagnostics

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B6.1 | Rank tolerance `τ = max(shape)×eps×s_max`; rank `= count(s_i>τ)` | Numerical rank from singular values. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`; NumPy SVD primitive class D4. | Singular values `[4,3]`, shape `2×2`, `τ≈1.77e-15`, rank `2`. | Number of distinguishable parameter directions. | `test_jacobian_matches_hand_computed_matrix`; rank deficiency test. | B |
| B6.2 | Condition number `κ = s_max/s_min`, or `∞` if `s_min≤0` | Ill-conditioning measure; dimensionless. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`. | Singular values `[4,3]` → `κ=4/3`. | Larger values mean parameters are harder to separate. | `test_poor_conditioning_and_low_singular_value_are_reported`. | B |
| B6.3 | Parameter sensitivity norm `‖J_col‖₂` | Magnitude of a parameter’s effect on residuals. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`. | Jacobian columns `[-3,0]`, `[0,-4]` → norms `3`, `4`. | Weak-parameter detection. | `test_jacobian_matches_hand_computed_matrix`. | B |
| B6.4 | Parameter–parameter confounding `cos = abs(dot(v_i/‖v_i‖, v_j/‖v_j‖))` | Absolute cosine between normalized Jacobian columns; dimensionless. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`. | Identical directions → `cos≈1.0`; orthogonal → `0`. | Detects indistinguishable parameters. | `test_rank_deficiency_and_confounding_are_detected`. | B |
| B6.5 | Bias-direction confounding `b=[1/√n,…]`; `cos_i=abs(dot(v_i/‖v_i‖, b))` | Compares parameter effect to constant sensor bias direction. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`. | `n=3` → each bias component `0.5773502692`. | Detects parameter/bias confounding; does **not** estimate bias. | `test_bias_confounding_is_detected`; `test_pressure_only_bias_direction_is_diagnosed`. | B |
| B6.6 | Demand confounding: center demand vector and each column, normalize, then `cos=abs(dot(centered column, centered demand))` | Detects parameter effect aligned with demand variation. | `src/ahi/calibration/sensitivity.py::compute_sensitivity`; only when every active row has demand. | Perfect alignment → `cos≈1.0`. | Demand confounding diagnostic. | `test_demand_confounding_is_detected`. | B |

#### B7. Validation metrics

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B7.1 | RMS ratio: if validation RMS `None` → `None`; if calibration RMS `≤0`, ratio is `1` when validation `≤0`, else `∞`; otherwise `validation/calibration` | Withheld degradation measure; dimensionless. | `src/ahi/calibration/validation.py::_ratio`. | Validation RMS `0.42`, calibration RMS `0.30` → `1.4`. | Checks whether withheld error grew relative to fitted error. | validation/recovery tests. | B |
| B7.2 | Relative parameter recovery `= abs(estimate−true)/abs(true)` | Synthetic recovery diagnostic; dimensionless. | `src/ahi/calibration/validation.py::evaluate_validation`, only when true values supplied. | Estimate `1.25`, true `1.25` → `0`; estimate `1.32` → `0.056`. | Optional check against known synthetic truth. | `test_resistance_multiplier_is_recovered_with_withheld_validation`. | B |

### 6.5 Class E — validation, policy, status, and provenance rules (WP04)

| ID | Rule | Exact condition / meaning | Project usage | Concrete example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| E1.1 | Supported quantities | `pressure`, `head`, `flow`, `power`, `head_loss` only; unit must be non-empty. | `src/ahi/calibration/types.py::CalibrationObservation.__post_init__`. | Observation `quantity="temperature"` rejected. | Prevents unsupported measurement types. | `test_observation_rejects_invalid_quantity_unit_or_scale`. | E |
| E1.2 | Default residual scales | Pressure `0.1 m`, head `0.1 m`, flow `1e-3 m³/s`, power `10 W`, head_loss `1e-3 m`. | `src/ahi/calibration/problems.py::_DEFAULT_SCALE`. | Flow noise sigma `0` → scale `0.001 m³/s`. | Denominator for scaled residuals. | WP03→WP04 problem tests. | E |
| E1.3 | Parameter bounds | Pipe resistance `[0.5,2.0]`; pump efficiency `[0.8,1.1]`; linear scaling; reference `1.0`; unit dimensionless. | `src/ahi/calibration/problems.py::pipe_resistance_parameter`, `pump_efficiency_parameter`. | Proposal `m=2.5` rejected by bounds. | Defines physically allowed multipliers. | `test_parameter_bounds_reject_invalid_ranges`. | E |
| E1.4 | Calibration/validation disjointness | Observation IDs and window IDs must not overlap across calibration and validation. | `src/ahi/calibration/types.py::CalibrationProblem.__post_init__`. | Same observation in both sets → `ValidationError`. | Prevents validation leakage. | `test_problem_rejects_duplicate_ids_and_split_overlap`. | E |
| E1.5 | Test split exclusion | `problem_from_dataset` uses train for calibration, validation for validation, and records `test_split_used=false`; result excludes test observations. | `src/ahi/calibration/problems.py::problem_from_dataset`. | Test observation ID absent from result. | Prevents test-set reuse. | `test_problem_from_dataset_uses_group_splits_and_excludes_test`. | E |
| E1.6 | Pump-efficiency evidence eligibility | Requires efficiency curve, explicit motor efficiency, explicit VFD drive when applicable, and pump-specific electrical-power observations for every targeted pump; station/network totals do not count. | `src/ahi/calibration/problems.py::pump_efficiency_evidence`. | Pressure-only data → ineligible. | Prevents efficiency estimation without energy evidence. | `test_pump_efficiency_evidence_requires_pump_specific_power`. | E |
| E1.7 | Pipe-resistance evidence eligibility | Target pipes must exist in calibration windows; observations on unrelated pipes do not count as support. | `src/ahi/calibration/problems.py::pipe_resistance_evidence`. | Declared group absent from windows → parameter ineligible. | Prevents fitting absent elements. | `test_pipe_resistance_evidence_uses_declared_group`. | E |
| E1.8 | Identifiability gates | Reject with `NO_ELIGIBLE_PARAMETERS`, `SOLVER_FAILED`, `INSUFFICIENT_OBSERVATIONS` when `n < max(p, 2p)`, `FAILED_PERTURBATION`, `RANK_DEFICIENT`, weak `s_min<1e-3`, `κ>1e6`, weak parameter norm `<1e-6`, pairwise/bias/demand confounding cosine `≥0.95`. | `src/ahi/calibration/identifiability.py::assess_identifiability`. | Pressure-only bias case gives bias cosine `>0.95` and no estimate. | “Evidence insufficient” rather than fabricated values. | sensitivity/recovery tests. | E |
| E1.9 | Bound-active rejection | `abs(abs(u)−1) ≤ 1e-6` or optimizer active mask nonzero → `BOUND_ACTIVE`. | `src/ahi/calibration/fitting.py::bound_active_ids`; `src/ahi/calibration/calibrate.py::calibrate`. | Fit wants `2.5` with upper bound `2.0` → rejected. | Bound-hit solution is not accepted. | `test_bound_driven_solution_is_rejected`. | E |
| E1.10 | Residual quality gate | Missing stats or RMS `>3.0` → invalid/too large. | `src/ahi/calibration/calibrate.py::calibrate`. | RMS `4.1` → `RESIDUAL_TOO_LARGE`. | Prevents poor fits from being accepted. | recovery/mismatch tests. | E |
| E1.11 | Withheld validation gate | No validation windows/count → `NO_VALIDATION_DATA`; validation RMS `>3`; ratio `>2` when above floor; recovery error `>0.05` → failure. | `src/ahi/calibration/validation.py::evaluate_validation`; `src/ahi/calibration/calibrate.py::calibrate`. | Validation RMS `4.0` → `VALIDATION_FAILED`. | Fit must generalize to withheld windows. | `test_no_validation_windows_is_not_accepted`; `test_failed_withheld_validation_is_not_reconciled` for WP05. | E |
| E1.12 | Final status priority | Evidence reasons → `INSUFFICIENT_EVIDENCE`; else fit reasons → `REJECTED`; else `ACCEPTED`. | `src/ahi/calibration/calibrate.py::calibrate`. | Confounded evidence dominates a good optimizer result. | Conservative status logic. | recovery/rejection tests. | E |
| E1.13 | Accepted-result invariants | Accepted requires no rejection reasons, successful optimization, passing validation with nonzero count, post-fit identifiability if present, and at least one estimate. | `src/ahi/calibration/results.py::CalibrationResult.__post_init__`. | Constructing an accepted result with reasons raises. | Prevents inconsistent artifacts. | `test_result_contract_rejects_inconsistent_status`. | E |
| E1.14 | Optimizer failure policy | Forward-model failure, invalid residual, `ValueError`/`RuntimeError`, max function evaluations, or unsuccessful SciPy result → no values. | `src/ahi/calibration/fitting.py::fit_parameters`. | `max_nfev=1` → unsuccessful, no fabricated estimate. | Failure is explicit. | `test_max_nfev_exhaustion_is_reported`. | E |
| E1.15 | Provenance | All result data is synthetic/simulated; calibration is not field validation. | `docs/stage-3-synthetic-data.md`; `docs/stage-4-wp04-calibration.md`; generated manifests. | Manifest `synthetic: true`, `truth: synthetic_simulated_truth`. | Prevents measurement overclaim. | WP03 export tests; stage docs. | E |

### 6.6 Class B/E — WP03 synthetic-data methods and rules

#### B10. Deterministic seeds, canonical JSON, and hashes

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B10.1 | Seed derivation `seed = int.from_bytes(SHA256(":".join([base_seed,*parts]).encode("utf-8")).digest()[:8], "big")` | First 64 bits of SHA-256 as a nonnegative integer. | `src/ahi/synthetic/config.py::derive_seed`; used for configurations, scenarios, biases, outages, observations, splits. | `derive_seed(7,"single_pump","configuration-0") = 12192400957133779736`. | Deterministic RNG seed from stable string keys. | `test_configurations_and_scenarios_are_reproducible`; `test_split_assignment_is_reproducible`. | B |
| B10.2 | Canonical JSON `json.dumps(to_jsonable(value), sort_keys=True, separators=(",",":"), allow_nan=False)` | Stable serialization; dataclasses→dicts, enums→values, datetimes→UTC ISO strings, tuples→lists. | `src/ahi/synthetic/config.py::canonical_json`, `to_jsonable`. | Same config always produces same string, regardless of dict insertion order. | Hash input. | `test_manifest_records_versions_seeds_hashes_and_counts`; `test_export_is_reproducible`. | B |
| B10.3 | Content/config hash `SHA256(canonical_json(value)).hexdigest()` | 64-hex-character SHA-256 digest. | `src/ahi/synthetic/config.py::sha256_text`, `content_hash`, `config_hash`. | Demo `configuration_hash = sha256:f0466a95116f4038fd2f33fcb42fe5a3f6fcb1840000a916608fe4c6dd55b0dd`. | Identifies exact canonical configuration/content. | `test_export_is_reproducible`. | B |
| B10.4 | Dataset ID `AHI-SYN-WP03-{config_hash[:12]}` | Short stable ID. | `src/ahi/synthetic/dataset.py::SyntheticDataset.dataset_id`. | `AHI-SYN-WP03-f0466a95116f`. | Human-readable dataset identity. | export/manifest tests. | B |
| B10.5 | Configuration ID `{family}-C{index:03d}-{content_hash(physical_fields)[:10]}` | Family/index plus content fingerprint. | `src/ahi/synthetic/networks.py::sample_configuration`. | `single_pump-C000-5ea50c651f`. | Stable physical-configuration identity for splits and truth lookup. | `test_manifest_records_versions_seeds_hashes_and_counts`. | B |

#### B11. Sampled configuration and network construction

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B11.1 | Uniform sampling `x = uniform(low, high)` over configured ranges | Converts configured ranges into one sampled physical configuration. | `src/ahi/synthetic/networks.py::sample_configuration`; `random.Random(seed)`. | Pipe length range `[100,500] m` may sample `237.4 m`; roughness in mm is multiplied by `1e-3` to metres. | Synthetic but domain-valid network parameters. | `test_trajectory_points_respect_configured_ranges_and_timestamps`. | B |
| B11.2 | Pump curve scaling `(q,h) → (q×flow_scale, h×head_scale)` | Scales every base head/flow point. | `src/ahi/synthetic/networks.py::sample_configuration`. | Base `(0.03,38.25)` with flow scale `1.1`, head scale `0.9` → `(0.033,34.425)`. | New pump curve preserving monotonic shape. | `test_generated_configurations_and_trajectories_pass_domain_validation`. | B |
| B11.3 | Dissimilar pump B scaling: head `×head_scale×uniform(0.85,1.0)`, flow `×flow_scale×uniform(0.9,1.1)` | Additional spread between parallel pump curves. | `src/ahi/synthetic/networks.py`. | Two sample pumps are no longer identical. | Parallel dissimilar family. | sensor-set and scenario tests. | B |
| B11.4 | Efficiency curve points `(0,efficiency_zero)`, `(Q_peak,efficiency_peak)` where `efficiency_peak=max(uniform(max_range), efficiency_zero+0.01)`, `Q_peak=uniform(0.09,0.12)` | Synthetic efficiency curve in fraction units; `Q_peak` in `m³/s`. | `src/ahi/synthetic/networks.py`. | `efficiency_zero=0.67`, sampled peak `0.73`, `Q_peak=0.10` → points `(0,0.67),(0.10,0.73)`. | Explicit efficiency evidence only; never inferred from head curve. | `test_electrical_power_respects_efficiency_boundaries`; `test_no_pump_row_infers_electrical_power_from_the_head_curve`. | B |
| B11.5 | Drive selection `VFD if random()<0.5 else DIRECT_MOTOR`; VFD only gets `drive_efficiency` | Fraction/categorical choice. | `src/ahi/synthetic/networks.py`. | VFD case requires both motor and drive efficiency. | Ensures boundary rules are exercised. | `test_electrical_power_respects_efficiency_boundaries`. | B/E |
| B11.6 | Minor-loss coefficient `K = 0.5 × resistance_scale` | Dimensionless. | `src/ahi/synthetic/networks.py`. | `resistance_scale=1.2` → `K=0.6`. | Helps sample hydraulic resistance. | domain validation tests. | B |
| B11.7 | Control mode `VARIABLE_SPEED if speed != 1 or variable_speed else FIXED_SPEED`; `min_speed=0.75` when variable, else `1.0`; `max_speed=1.0` | Speed policy for generated networks. | `src/ahi/synthetic/networks.py::build_network`. | Speed `0.9` → variable with `[0.75,1.0]`. | Domain-valid pump speed envelope. | `test_pump_fixed_and_variable_speed_rules`; speed-change run test. | E |

#### B12. Trajectory generation

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B12.1 | Time grid `t_i = start_time + i×interval_s` | UTC timestamp for each independent steady-state point. | `src/ahi/synthetic/scenarios.py`. | `start=2026-01-01T00:00Z`, interval `300 s`, `i=2` → `00:10Z`. | Synthetic event times. | `test_trajectory_points_respect_configured_ranges_and_timestamps`. | B |
| B12.2 | Demand `Q_i = clamp(Q_nominal × demand_scale × factor_i, Q_nominal×demand_min, Q_nominal×demand_max)` | `m³/s`; trajectory patterns modify demand. | `src/ahi/synthetic/scenarios.py::_factors`, `build_scenarios`. | Ramp with `n=3`: factors `[0.8,1.05,1.3]`. | Operating-point demand. | `test_trajectory_points_respect_configured_ranges_and_timestamps`. | B |
| B12.3 | Step/multi-step factors: step first `max(1,n//2)` points `1.0`, rest `1.2`; multi-step repeats `(1.0,1.2,0.9,1.1)` | Dimensionless multipliers. | `src/ahi/synthetic/scenarios.py::_factors`. | `n=4` multi-step `[1.0,1.2,0.9,1.1]`. | Deterministic operating pattern. | `test_all_supported_trajectory_kinds_are_generatable`. | B/E |
| B12.4 | Ramp factor `0.8 + 0.5i/(n−1)`; speed-change demand factor `1.0 − 0.2i/(n−1)` | Dimensionless; `n>1`. | `src/ahi/synthetic/scenarios.py::_factors`. | Speed-change `n=3`: `[1.0,0.9,0.8]`. | Smooth synthetic trends. | all trajectory kinds test. | B |
| B12.5 | Speed `s_i = clamp(1.0 − 0.25i/(n−1), speed_ratio)` for speed-change, otherwise `1.0` | Dimensionless relative speed. | `src/ahi/synthetic/scenarios.py::_speeds`. | `n=3`: `[1.0,0.875,0.75]`. | Variable-speed trajectory. | `test_speed_and_status_change_trajectories_run_in_the_solver`. | B |
| B12.6 | Source offset `−4 + 8i/(n−1)` for source-change, else `0`; source `clamp(source_head + offset, source_head_range)` | Metres. | `src/ahi/synthetic/scenarios.py`. | `n=3`: offsets `[−4,0,+4] m`. | Source-head variation. | range/timestamp test. | B |
| B12.7 | Status-change pattern `(RUNNING,STANDBY,STANDBY,RUNNING)` for second parallel pump; pump A remains `RUNNING` | State policy. | `src/ahi/synthetic/scenarios.py::_states`. | Four timestamps alternate running/standby. | Exercises closed-pump semantics. | `test_speed_and_status_change_trajectories_run_in_the_solver`. | E |

#### B13. Observation degradation

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B13.1 | Static sensor bias `bias = uniform(−bias_scale×σ, +bias_scale×σ)` | Observation units; σ is sensor noise sigma. | `src/ahi/synthetic/observations.py::sensor_specs_for`; per-sensor seeded RNG. | `bias_scale=0.5`, `σ=0.25 m` → bias in `[−0.125,0.125] m`. | Persistent synthetic sensor bias metadata. | `test_error_statistics_match_configured_noise_and_bias`. | B |
| B13.2 | Additive error `v = truth + bias + noise`, `noise∼Gaussian(0,σ)` when enabled | Observation value in native unit. | `src/ahi/synthetic/observations.py::apply_observation_error`. | Truth `10.0`, bias `−0.4`, no noise → `9.6`. | Imperfect synthetic measurement. | 20,000-sample statistics test: mean residual ≈`−0.4`, std ≈`0.25`. | B |
| B13.3 | Quantization `v = round(v/resolution)×resolution`, then `round(v,9)` | Resolution step in observation unit. | `src/ahi/synthetic/observations.py::apply_observation_error`. | `v=30.084`, resolution `0.01 m` → `30.08 m`. | Simulates finite sensor resolution. | integrity tests compare to quantized own-scenario truth. | B |
| B13.4 | Dropout, delay, outage draws in fixed order; `arrival = event + delay_s` only for good observations | Probabilities and seconds. | `src/ahi/synthetic/observations.py::generate_observations`. | Delay probability `1`, max delay `60 s` → arrival later than event for good rows. | Separates availability from physical event. | `test_event_and_arrival_timestamps_are_distinct_and_ordered`. | B/E |
| B13.5 | Truth lookup key `(scenario_id, configuration_id, timestamp, element_type, element_id)` | Prevents cross-scenario truth substitution. | `src/ahi/synthetic/observations.py::_truth_lookup`, `_truth_value`. | Two scenarios with same timestamp and sensor use different truth values. | Observation identity integrity. | `test_every_good_observation_matches_its_own_scenario_truth`; `test_no_observation_uses_another_scenarios_truth`. | E |
| B13.6 | Quality precedence `MASKED > OUTAGE > UNAVAILABLE > MISSING > GOOD` | First matching condition wins. | `src/ahi/synthetic/observations.py::generate_observations`. | A masked sensor that also experiences outage is labelled masked. | Deterministic provenance. | `test_static_masks_and_outages_are_recorded`. | E |
| B13.7 | Schema exclusion: observation rows expose value/metadata but no hidden parameters/future truth | Data contract. | `src/ahi/synthetic/observations.py::ObservationRecord.to_row`; `src/ahi/synthetic/export.py::_observation_schema`. | Fields such as `motor_efficiency`, `speed`, `demand_m3_s`, `head_gain_m` absent. | Prevents target leakage. | `test_observation_schema_exposes_no_hidden_truth`. | E |

#### B14. Split assignment

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B14.1 | Group-first strategy: shuffle sorted configuration IDs with `Random(split_seed)`, assign first `train`, next `validation`, rest `test` | Group-level split policy. | `src/ahi/synthetic/splits.py::assign_splits`; `SPLIT_STRATEGY="group_by_configuration_before_windowing"`. | Demo with 3 groups and defaults gives 1 train/1 validation/1 test. | Physical configurations cannot leak across splits. | `test_no_configuration_or_parent_trajectory_leaks_between_splits`. | B/E |
| B14.2 | Split sizes for `n>2`: `test=max(1,round(n×(1−train_fraction−validation_fraction)))`, `validation=max(1,round(n×validation_fraction))`, `train=n−validation−test`, adjusted while `train<1` | Count heuristic; all dimensionless. | `src/ahi/synthetic/splits.py::_split_sizes`. | `n=6`, fractions `0.6/0.2` → test `1`, validation `1`, train `4`. | Reproducible group counts. | `test_split_manifest_is_group_level_and_complete`. | B |
| B14.3 | Leakage checks: `no_configuration_in_multiple_splits`, `no_parent_trajectory_in_multiple_splits`, `scenario_matches_configuration_split` | Boolean gates. | `assign_splits`; raises if false. | Demo manifest all three `true`. | Prevents configuration/trajectory leakage. | `test_no_configuration_or_parent_trajectory_leaks_between_splits`. | E |
| B14.4 | No preprocessing statistics: `normalization_statistics="not_computed"`, `test_data_used_for_preprocessing=false` | Manifest metadata. | `src/ahi/synthetic/splits.py`; `src/ahi/synthetic/export.py`. | Demo split manifest shows both. | Test data cannot influence preprocessing. | `test_no_normalization_statistics_are_produced`. | E |

#### E3. WP03 policy and provenance rules

| ID | Rule | Exact condition / meaning | Project usage | Concrete example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| E3.1 | Default sampling ranges | head/flow `[0.7,1.3]`; speed ratio `[0.75,1.0]`; pipe length `[100,500] m`; diameter `[0.2,0.3] m`; roughness `[0.01,0.3] mm`; resistance/demand/source/efficiency/motor/drive/pressure ranges as in manifest | `src/ahi/synthetic/config.py::ParameterRanges`; experimental, not OEM/customer values. | Demo manifest records exact ranges. | Controlled synthetic sampling. | range/timestamp test. | E |
| E3.2 | Truth rejection set | Reject operating point if violations include pump outside envelope, negative pump flow, speed out of range, stopped pump flow, or pump not adding head; low pressure is retained/flagged. | `src/ahi/synthetic/truth.py::_REJECTING_VIOLATIONS`. | Tight envelope `1e-4 m³/s` → `operating_limit_violation`, no truth rows. | Failed points are not emitted as truth. | `test_solver_failure_is_recorded_and_not_emitted_as_truth`; `test_envelope_violation_is_recorded_as_rejection`. | E |
| E3.3 | Truth provenance | `synthetic_simulated_truth`; hydraulics `simulated_with_epanet_2_2`; energy `calculated_by_ahi_from_simulated_hydraulics`. | `src/ahi/synthetic/truth.py`; `src/ahi/synthetic/export.py`. | Manifest fields show these strings. | Prevents measurement overclaim. | `test_truth_records_are_finite_and_physically_consistent`; export tests. | E |
| E3.4 | Observation provenance | `synthetic_observation`, source string `record.source:sensor_id`. | `src/ahi/synthetic/observations.py::generate_observations`, `ObservationRecord.to_row`. | `S-PRESS-DELIVERY` row marked synthetic. | Separates truth from measurement-like data. | `test_observation_output_is_deterministic`; export tests. | E |
| E3.5 | Artifact contract | `graph.json`, `truth.parquet`, `observations.parquet`, `split_manifest.json`, `generator_manifest.json`; exact schemas; UTC timestamps; SI labels. | `src/ahi/synthetic/export.py`; `src/ahi/synthetic/pipeline.py`. | Demo output contains exactly five files. | Reproducible dataset handoff. | `test_required_artifacts_exist_and_reopen`; `test_exported_rows_keep_units_labels_and_stable_ids`. | E |
| E3.6 | Excluded capabilities in graph | tanks, valves, complex branches, multi-station coupling, transient hydraulics, equipment control explicitly excluded. | `src/ahi/synthetic/export.py`. | Graph JSON lists exclusions. | Prevents scope overclaim. | `test_graph_json_is_physical_and_explicitly_synthetic`. | E |

### 6.7 Class B/E — WP05 reconciliation methods and rules

#### B8. Observation policy arithmetic and reconciliation residuals

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B8.1 | Observation age `age_s = (as_of − event_timestamp).total_seconds()` | Seconds between decision time and physical event time. | `src/ahi/reconciliation/observations.py::assess_observations`; `_as_of` default is latest event timestamp in supplied observations. | `as_of=10:05:00`, event `10:00:00` → `300 s`; with `max_age_s=3600` it is not stale. | Freshness measurement. | `test_stale_observations_are_explicit`. | B |
| B8.2 | Conflict tolerance `T = conflict_tolerance_sigma × max(noise_sigma in group)`, floored at `1e-12`; conflict if `max(values)−min(values)>T` | Measurement disagreement test in observation units. | `src/ahi/reconciliation/observations.py::assess_observations`. | `sigma=3`, max noise `0.1 m` → tolerance `0.3 m`; readings `30.0` and `30.5 m` conflict. | All conflicting observations excluded, none arbitrarily selected. | `test_conflicting_observations_are_all_excluded`. | B/E |
| B8.3 | Physical identity key `(scenario_id, configuration_id, event_timestamp, element_type, element_id, quantity, unit)` | Defines which observations are duplicates/conflicts. | Local `key` inside `src/ahi/reconciliation/observations.py::assess_observations`. | Same sensor and event but unit `m` vs `kPa` are different keys. | Prevents cross-scenario or cross-unit false conflicts. | `test_unit_is_part_of_physical_identity`; config identity tests. | E |
| B8.4 | Observation scale fallback: use `noise_sigma` if `>0`; otherwise pressure/head `0.1 m`, flow `1e-3 m³/s`, power `10 W`, head_loss `1e-3 m` | Scale for WP05 residual comparison. | `src/ahi/reconciliation/problem.py::observation_scale`; same defaults as WP04. | Flow with `noise_sigma=0` → scale `0.001 m³/s`. | Denominator for scaled residual. | WP04/WP05 contract tests. | E |
| B8.5 | Reconciled-state residual `r = observed_value − model_value` in native unit; scaled `r_s = r/observation_scale` | Compares usable observation to the Stage 2 state at reconciled parameters. | `src/ahi/reconciliation/reconcile.py::_observed_quantity`. | Observed `30.08 m`, model `30.00 m`, scale `0.1 m` → `r=0.08 m`, `r_s=0.8`. | Decision input for measured/physically inconsistent status. | `test_physically_inconsistent_observations_are_reported`. | B |
| B8.6 | Observation acceptance gate: `abs(r_s) ≤ max_observation_residual` (default `5.0`) → `MEASURED`; otherwise `PHYSICALLY_INCONSISTENT` | Dimensionless tolerance. | `src/ahi/reconciliation/reconcile.py::_observed_quantity`. | `r_s=4.9` → measured; `r_s=5.1` → inconsistent. | States whether a direct observation agrees with reconciled model. | `test_physically_inconsistent_observations_are_reported`. | E |
| B8.7 | Withheld validation RMS `= √(Σ r_i²/N)`, `max_abs=max abs(r_i)`; passed when no solver failures and scaled RMS `≤ max_scaled_rms_residual` (default `3.0`) | Validation on withheld windows only. | `src/ahi/reconciliation/reconcile.py::_validation_summary`. | Three scaled residuals `[0.5,−0.25,1.0]` → RMS `0.6614378278`, pass. | Honest generalization check. | `test_failed_withheld_validation_is_not_reconciled`; `test_partial_invalid_withheld_validation_reports_excluded_count`. | B/E |
| B8.8 | Excluded validation count `= len(all validation observations) − len(usable validation observations)` | Quantifies partial coverage. | `src/ahi/reconciliation/reconcile.py::_validation_summary`. | 10 validation rows, 7 usable → `excluded_count=3` and warning. | Prevents hidden loss of evidence. | `test_partial_invalid_withheld_validation_reports_excluded_count`. | B/E |

#### B9. Independent physical consistency checks

These checks recompute relationships from the AHI-owned simulated state. Solver convergence alone is not accepted as proof of consistency.

| ID | Name / formula | Meaning and units | Project usage | Worked example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| B9.1 | Pump head gain check `r = H_gain − (H_discharge − H_suction)` | m; tolerance `head_tolerance_m=1e-6`. | `src/ahi/reconciliation/consistency.py::check_physical_consistency`. | `38.25 − (48.25 − 10.00)=0`, passes. | Pump gain matches terminal heads. | `test_complete_coverage_is_reconciled`. | B/E |
| B9.2 | Hydraulic-power check `r = P_hyd − ρ g Q H_gain` | W; tolerance `max(1e-6, 1e-9×abs(expected))`. | `src/ahi/reconciliation/consistency.py`. | Expected `11232.875239 W`; stored equal → pass. | Energy equation checked independently after fit. | `test_noisy_reconciliation_is_honest`. | B |
| B9.3 | Pipe loss check `r = h_loss − (H_start − H_end)` | m; tolerance `1e-6`. | `src/ahi/reconciliation/consistency.py`. | `0.298344 − (48.25 − 47.951656)=0`, passes. | Total pipe loss matches solved heads. | `test_complete_coverage_is_reconciled`. | B |
| B9.4 | Junction pressure check `r = p_m − (H_junction − z_junction)` | m; tolerance `1e-6`. | `src/ahi/reconciliation/consistency.py`. | `5 − (17 − 12)=0`, passes. | Pressure head equals total minus elevation head. | `test_complete_coverage_is_reconciled`. | B |
| B9.5 | Demand continuity check `r = Σ Q_pump − Σ Q_junction,demand` | `m³/s`; tolerance `flow_tolerance_m3_s=1e-6`. | `src/ahi/reconciliation/consistency.py`. | `0.06 − 0.06=0`, passes. | Pumped flow meets demand. | `test_complete_coverage_is_reconciled`. | B |
| B9.6 | Reservoir continuity check `r = Σ Q_reservoir,net − Σ Q_pump` | `m³/s`; tolerance `1e-6`. | `src/ahi/reconciliation/consistency.py`. | `0.06 − 0.06=0`, passes. | Reservoir outflow matches pump flow. | `test_complete_coverage_is_reconciled`. | B |
| B9.7 | Electrical-boundary check: pass iff motor efficiency exists and, for VFD, drive efficiency exists | Dimensionless policy; residual `None`. | `src/ahi/reconciliation/consistency.py`; domain boundary rule. | VFD without drive → failed check. | No implied unity drive efficiency. | drive policy tests; WP05 result tests. | E |
| B9.8 | Pump operating-envelope check: each `pump_outside_envelope` feasibility violation becomes a failed consistency check with `residual=actual`, `tolerance=limit` | Violation unit preserved. | `src/ahi/reconciliation/consistency.py`. | Actual flow beyond max → failed check. | Reconciled state cannot ignore envelope violations. | adapter/FX envelope tests. | E |

#### E2. WP05 policy and status rules

| ID | Rule | Exact condition / meaning | Project usage | Concrete example | Output meaning | Test | Class |
|---|---|---|---|---|---|---|---|
| E2.1 | Supported units | pressure/head/head_loss `m`; flow `m³/s`; power `W`. | `src/ahi/reconciliation/types.py::SUPPORTED_UNITS`. | Pressure in `kPa` → `INVALID`. | Prevents unit-mismatched reconciliation. | `test_invalid_unit_and_missing_source_are_explicit`. | E |
| E2.2 | Observation validation | IDs/timezone checks; `arrival_timestamp ≥ event_timestamp`; finite value when present; `noise_sigma ≥ 0`. | `src/ahi/reconciliation/types.py::SparseObservation.__post_init__`. | Arrival before event → rejected contract. | Prevents impossible provenance. | contract tests. | E |
| E2.3 | Policy check order | Quality → missing value → event after as-of → arrival after as-of → stale → unit → source → applicability; first match wins. | `src/ahi/reconciliation/observations.py::assess_observations`. | Masked observation is `UNAVAILABLE`, not stale. | Deterministic explanation for every exclusion. | `test_missing_masked_and_outage_quality_is_preserved`; `test_event_after_decision_time_is_late`. | E |
| E2.4 | Event time authoritative | A delayed observation uses truth at its event time, not future truth. | `src/ahi/reconciliation/observations.py::assess_observations`; WP03 observation integrity tests. | Delayed row at `t=2` arriving `t=5` compares with `t=2` state. | Prevents look-ahead leakage. | `test_delayed_observation_uses_event_truth_not_future_truth`; `test_delayed_arrivals_cannot_enter_an_earlier_state`. | E |
| E2.5 | Default freshness | `max_age_s=3600`; `require_arrival_before_as_of=True`; `as_of` default latest event timestamp of supplied observations. | `src/ahi/reconciliation/types.py::FreshnessPolicy`. | Arrival after as-of → `LATE`. | Prevents unavailable data entering current state. | `test_arrival_time_does_not_replace_event_time`. | E |
| E2.6 | Duplicate resolution | Group by physical identity; conflict checked first; if no conflict, same-sensor duplicates keep lowest sorted `observation_id`, others `DUPLICATE`. | `src/ahi/reconciliation/observations.py::assess_observations`. | Different sensors with identical values are both valid. | Deterministic, not arbitrary. | `test_duplicate_observations_keep_one_deterministic_keeper`; `test_different_sensors_with_identical_values_are_both_valid`. | E |
| E2.7 | Conflict resolution | All conflicting members get `CONFLICTING` and `usable=False`; no averaging/median. | `src/ahi/reconciliation/observations.py::assess_observations`. | Two sensors differ by `0.5 m` beyond tolerance → both excluded. | Avoids inventing a value. | `test_conflicting_observations_are_all_excluded`. | E |
| E2.8 | Observability reuse | WP05 calls WP04 `src/ahi/calibration/sensitivity.py::compute_sensitivity` and `src/ahi/calibration/identifiability.py::assess_identifiability`; no second hydraulic solver; missing-observation percentage is never an observability metric. | `src/ahi/reconciliation/observability.py::assess_observability`. | Sparse pressure-only case → `NON_IDENTIFIABLE`/`INSUFFICIENT_EVIDENCE`, not “reconciled.” | Evidence-based abstention. | `test_sparse_pressure_observations_do_not_force_parameters`. | E |
| E2.9 | Observability status mapping | `SOLVER_FAILED` → `FAILED`; no eligible/ineligible/insufficient observations/failed perturbation → `INSUFFICIENT_EVIDENCE`; otherwise non-identifiable reasons → `NON_IDENTIFIABLE`; no reasons → `VALID`. | `src/ahi/reconciliation/observability.py::_assessment`. | Rank deficiency → `NON_IDENTIFIABLE`. | Separates solver failure from weak evidence. | `test_two_parameters_on_one_observation_are_confounded`. | E |
| E2.10 | Bound-active abstention | Bound-active fit → `INSUFFICIENT_EVIDENCE` + `BOUND_ACTIVE`; fitted values retained only diagnostically. | `src/ahi/reconciliation/reconcile.py::reconcile`. | Estimate wants lower bound → no reconciled state. | Prevents boundary-driven “solution.” | `test_two_parameters_on_one_observation_are_confounded`; WP04 bound tests. | E |
| E2.11 | Residual and consistency gate | Scaled RMS `>3`, inconsistent observed rows, or failed consistency checks → `PHYSICALLY_INCONSISTENT`/`RESIDUAL_TOO_LARGE`. | `src/ahi/reconciliation/reconcile.py::reconcile`. | Observed pressure residual `6σ` → inconsistent. | Reconciliation cannot hide mismatch. | `test_physically_inconsistent_observations_are_reported`. | E |
| E2.12 | Reconciled quantity sources | `MEASURED` for usable observations matching model; `ESTIMATED` for unobserved model-derived quantities; excluded observations retain their status with `value=None`. | `src/ahi/reconciliation/reconcile.py::_observed_quantity`, `_model_rows`. | Pressure sensor present → measured; all pump powers derived → estimated. | Keeps measured and derived separate. | `test_complete_coverage_is_reconciled`. | E |
| E2.13 | Final status logic | Observed inconsistency/failed checks → `RESIDUAL_TOO_LARGE`; no validation → `NO_VALIDATION_DATA`; failed validation → `VALIDATION_FAILED`; other reasons → `PHYSICALLY_INCONSISTENT` or `INSUFFICIENT_EVIDENCE`; no reasons → `RECONCILED`. | `src/ahi/reconciliation/reconcile.py::reconcile`. | Late-only observations → no usable withheld data → not reconciled. | Explicit abstention vocabulary. | end-to-end status tests. | E |
| E2.14 | Result invariants | Non-reconciled result must have ≥1 reason; reconciled result must have validation with `count>0` and `passed=True`. | `src/ahi/reconciliation/types.py::ReconciliationResult.__post_init__`. | Constructing reconciled without validation raises. | Prevents invalid success artifacts. | `test_result_contract_requires_reasons_and_validation`. | E |
| E2.15 | Dataset path | `reconcile_from_dataset` uses train for fitting, validation for withheld, excludes test. Direct `reconcile()` does not enforce caller split disjointness. | `src/ahi/reconciliation/reconcile.py::reconcile_from_dataset`; docs §9. | Direct caller could pass overlapping windows; metadata still says `test_split_used=false`. | Metadata is not proof of isolation. | `test_dataset_reconciliation_excludes_the_test_split`. | E |
| E2.16 | Bias limitation | `bias` is copied into `SparseObservation` but never enters fitting or correction; only confounding is diagnosed. | `src/ahi/reconciliation/types.py::SparseObservation`; `src/ahi/reconciliation/observations.py::assess_observations`; docs §9. | Constant `1 m` pressure bias may be absorbed into resistance; result can still be `RECONCILED`. | No sensor-bias estimation is claimed. | `test_constant_pressure_bias_is_not_estimated`. | E |
| E2.17 | Validation does not influence fit | Withheld validation observations are assessed after fitting and cannot change parameter estimates. | `src/ahi/reconciliation/reconcile.py::_validation_summary`. | Corrupting validation changes validation RMS, not fitted value. | Protects honest holdout. | `test_validation_does_not_influence_parameter_estimates`. | E |

### 6.8 Summary of A–F coverage

| Class | Main subject | Where detailed |
|---|---|---|
| A | Direct AHI equations and conversions | §6.1 |
| B | AHI numerical methods: Colebrook, WP04 normalization/sensitivity/SVD diagnostics, WP03 sampling/hashing/degradation/splits, WP05 freshness/conflict/consistency | §6.1 B1, §6.4–§6.7 |
| C | EPANET/WNTR internal network solve, friction/curve/DDA behavior | §6.2 |
| D | SciPy robust least squares and trust-region; NumPy SVD/norm primitives | §6.3 |
| E | Validation, policy, provenance, statuses, abstention | §6.5, §6.6 E3, §6.7 E2 |
| F | Not implemented / out of scope | §9 |

---

## 7. Worked end-to-end examples from fresh runs

### 7.1 Stage 2 minimal network

A minimal network with reservoir head `10 m`, junction demand `0.03 m³/s`, pipe `L=200 m`, `D=0.25 m`, roughness `1e-4`, `K=0.5`, and a three-point pump curve produced:

| Quantity | Value | Interpretation |
|---|---:|---|
| Solver | WNTR `EpanetSimulator`, EPANET `2.2.0` | EPANET solved hydraulics. |
| Headloss model | `D-W` | Darcy–Weisbach requested. |
| Demand model | `DDA` | Demand-driven analysis; no PDD substitution. |
| Input units | `LPS` | WNTR input written in litres/second. |
| Pump flow | `0.03 m³/s` | Solver-derived flow. |
| Pump head gain | `38.25 m` | Discharge total head minus suction total head. |
| Hydraulic power | `11232.876 W` | AHI `ρgQH_gain`. |
| Electrical power | `None` | No explicit efficiency/motor boundary was supplied. |
| Feasible | `true` | No post-simulation policy violations. |

The important teaching point: the hydraulic result is simulated; the hydraulic power is AHI-calculated from simulated flow/head; electrical power is deliberately absent, not assumed.

### 7.2 WP03 generated example

Generated to a temporary directory so the existing `artifacts/synthetic-example/` was not overwritten.

| Manifest field | Value |
|---|---|
| `dataset_id` | `AHI-SYN-WP03-f0466a95116f` |
| Configuration hash | `sha256:f0466a95116f4038fd2f33fcb42fe5a3f6fcb1840000a916608fe4c6dd55b0dd` |
| Seeds | scenario `7`, observation `11`, split `13` |
| Families | single pump, parallel identical, parallel dissimilar |
| Configurations / scenarios | `3 / 6` |
| Truth rows | `144` |
| Observation rows | `138` |
| Points attempted / accepted / failed | `18 / 18 / 0` |
| Split scenario counts | train `2`, validation `2`, test `2` |
| Split group counts | train `1`, validation `1`, test `1` |
| Leakage checks | all `true` |
| Normalization statistics | `not_computed` |
| Test data used for preprocessing | `false` |
| Min / max pressure | `20.941904 m / 63.633163 m` |
| Max velocity | `1.880777 m/s` |
| Max pump flow / head gain | `0.0489157 m³/s / 42.684675 m` |
| Max electrical power | `20024.744 W` |
| Provenance | truth `synthetic_simulated_truth`; observations `synthetic_observation` |

### 7.3 WP04 recovery and abstention examples

| Case | Result | Meaning |
|---|---|---|
| Recovered pipe resistance | accepted; estimate near `1.25` | With sufficient pump-specific evidence, grouped pipe resistance multiplier was recovered with withheld validation. |
| Confounded/bias case | `INSUFFICIENT_EVIDENCE`, `bias_confounding≈0.9842` | Pressure-only evidence could not separate the parameter from constant sensor bias; no estimate was claimed. |
| Solver failure | `FAILED`, `SOLVER_FAILED` | No fabricated estimate. |
| Bound-active fit | rejected/insufficient with `BOUND_ACTIVE` | Boundary-hit optimizer result not accepted. |
| Validation corruption | estimate unchanged, validation RMS changes | Withheld data influences acceptance, not fitting. |

### 7.4 WP05 reconciliation examples

| Case | Result | Meaning |
|---|---|---|
| Complete coverage | `RECONCILED` | Usable observations, observable parameters, passing fit/validation, consistent state. |
| Sparse pressure-only | `NON_IDENTIFIABLE` / `INSUFFICIENT_EVIDENCE` | Missing percentage alone is not observability; no parameter forcing. |
| Delayed arrivals | `INSUFFICIENT_EVIDENCE`, all observations `LATE` | Late data cannot enter an earlier decision state. |
| Masked observation | excluded `UNAVAILABLE` | No invented replacement. |
| Physically inconsistent observation | `PHYSICALLY_INCONSISTENT` | Direct measurement disagrees beyond tolerance with reconciled model. |
| Two parameters, one observation | `CONFOUNDED_PARAMETERS` / rank deficiency | Parameters cannot be separated; no estimate. |

---

## 8. How to reproduce and verify without changing existing artifacts

Set the Python path and use the existing environment. Do not install anything.

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
.venv\Scripts\python.exe -m mypy src
```

Fresh results for this document:

```text
228 passed in 67.09s
All checks passed!
70 files already formatted
Success: no issues found in 45 source files
```

To generate a WP03 example without touching the committed example artifacts, choose a new temporary output directory:

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe examples\generate_synthetic_dataset.py --output "C:\Users\seshi\AppData\Local\Temp\ahi-demo-synthetic-new"
```

Useful focused test commands:

```powershell
.venv\Scripts\python.exe -m pytest -q tests\test_fx01_pipe_hydraulics.py tests\test_fx02_single_pump.py tests\test_fx03_parallel_pumps.py tests\test_fx04_dissimilar_pumps.py
.venv\Scripts\python.exe -m pytest -q tests\test_calibration_recovery.py
.venv\Scripts\python.exe -m pytest -q tests\test_reconciliation_end_to_end.py
```

---

## 9. Class F — not implemented / explicitly outside scope

| Item | Status | Evidence / boundary | What not to say |
|---|---|---|---|
| General AHI hydraulic network solver | Not implemented; EPANET/WNTR solves hydraulics. | `ahi.engineering` has no network solver; architecture tests confine WNTR to adapter. | “Our Python code solves the network.” |
| Exact Colebrook–White inside EPANET 2.2 | Not implemented by EPANET path; EPANET uses Swamee–Jain for turbulent D-W. | `docs/solver-and-validation.md`; FX01 difference `0.419%`. | “EPANET matches our exact Colebrook reference.” |
| AHI implementation of EPANET `H=A−BQ^C` three-point fitting | Not implemented. | AHI writes points unchanged; solver handles curve fitting. | “AHI fits EPANET’s power curve.” |
| Transitional Reynolds interpolation (`2000≤Re<4000`) | Not implemented in AHI; status reported, no interpolation, and Colebrook–White applied from `Re=2000`. EPANET 2.2 instead uses Dunlop interpolating polynomials in that band, so the two paths do not share identical transitional behaviour. | `hydraulics.py::_flow_regime`, `hydraulics.py::friction_factor`; EPANET 2.2 `hydcoeffs.c`. | “AHI smoothly interpolates transition” or “AHI and EPANET agree in transition.” |
| `ViolationKind.NEGATIVE_PIPE_HEAD_LOSS` emitter | Declared but no code emits it. | Enum in `simulation/results.py`; no producer. | “Negative pipe head loss is actively detected.” |
| Uncertainty intervals / confidence intervals | Not implemented; serialized as `None`. | `calibration/results.py`; WP04/WP05 docs. | “We report calibrated uncertainty.” |
| Joint sensor-bias estimation | Not implemented; only confounding cosine. | WP04 sensitivity, WP05 docs/tests. | “We estimate and remove sensor bias.” |
| Parameter families beyond pipe resistance and pump efficiency | Not implemented. | `ParameterKind` has two members. | “We can calibrate roughness/demand/bias automatically.” |
| Pressure-driven demand (PDD) | Rejected/unsupported. | `simulation/config.py` gate. | “We model PDD.” |
| Tanks, valves, water quality, surge/transients, NPSH/cavitation, emitter flows, controls, multi-station coupling | Not implemented. | `docs/engineering-model.md` limitations. | “Full plant hydraulics are modelled.” |
| Automatic pump changeover/control loops, VFD control loop, minimum-speed control | Not implemented. | Pump states are inputs; standby is closed with no automatic changeover. | “AHI controls the pumps.” |
| Load-dependent/measured motor or drive efficiency | Not implemented; explicit steady-state scalars only. | domain/energy boundary policy. | “Motor efficiency is learned/measured automatically.” |
| WP06 continuous state estimation | Not implemented; specification pending approval. | `docs/stage-6-wp06-state-estimation.md`. | “WP06 state estimation is live.” |
| WP06 optimization draft | Not implemented; provisional draft. | `docs/stage-6-wp06-optimization.md`. | “Pump optimization is implemented.” |
| WP07 tokenizer, WP08–WP09 training, WP10 scenario optimization | Not implemented. | absent from `src/ahi`; stage docs. | “ML/forecasting/WP10 exist.” |
| UI, frontend, production API, database | Not implemented. | no source/dependencies. | “There is a deployable product app.” |
| Live telemetry/SCADA/PLC/VFD writes | Not implemented. | no integration source. | “It connects to the plant.” |
| Real customer/plant validation | Not implemented. | all data synthetic. | “Field-validated.” |
| Verified/customer/measured electricity savings | Not implemented or claimable. | no optimizer, no field data; WP06 draft prohibits the phrase. | “Verified savings.” |

---

## 10. Explanation guide for founders and engineers

### 10.1 Thirty-second founder version

“Voxvertex AHI is the trustworthy calculation layer. It builds validated pump networks, runs EPANET in a controlled configuration, computes energy only when the user supplies real efficiency boundaries, generates synthetic sensor data without leaking truth, tests whether physical parameters can be identified, and reconciles sparse observations with explicit abstention. It deliberately does not pretend to control pumps or prove savings.”

### 10.2 Two-minute engineer version

“The domain and engineering packages are solver-independent. EPANET is confined to one adapter. AHI owns unit conversions, reference Darcy–Weisbach/Colebrook calculations, pump-curve interpolation, affinity scaling, and the energy chain. WP03 uses the adapter to generate simulated truth and then creates observations separately with deterministic seeds and group-level leakage checks. WP04 computes bounded normalized sensitivities, uses SVD-based identifiability gates, fits with SciPy TRF and soft-L1, and validates on withheld windows. WP05 does not add a second solver; it applies observation policies, reuses WP04, reruns Stage 2, checks physical consistency independently, and abstains when evidence is insufficient. Stage 2 and WP05 are frozen; WP04 implementation exists but we use the conservative status wording; WP06 and WP10 are documents only.”

### 10.3 How to defend the status wording

- **Q: Is WP04 accepted?**  
  The stage document says “ACCEPTED WITH LIMITATIONS,” but the consolidated engineering README still says “implemented but not accepted pending independent review.” For external explanations, say “implemented and thoroughly tested; conservative acceptance status unresolved in documentation.”

- **Q: Why does `README.md` not mention this?**  
  It is a legacy generic pumping-optimization README. The authoritative status surfaces are `docs/ahi-engineering-readme.md` and the stage documents.

- **Q: Why does one doc say 80 tests?**  
  It is stale. The fresh full-suite result is `228 passed in 67.09s`.

- **Q: Why does AHI compute Colebrook if EPANET uses Swamee–Jain?**  
  AHI’s implementation is an independent reference and validation oracle, not a replacement for the solver. FX01 documents the small numerical difference.

- **Q: Is the synthetic data real measurement?**  
  No. Truth is solver-derived; observations are deliberately degraded afterwards; manifests mark them synthetic.

- **Q: Does reconciliation estimate current pump status or control pumps?**  
  No. Pump state is an input; WP05 represents evidence-backed quantities and abstains. WP06 state estimation is not implemented.

- **Q: Does the project prove energy savings?**  
  No. It can calculate simulated steady-state energy under explicit boundaries. There is no baseline comparison product, no field data, and no verified savings claim.

- **Q: Can we claim a “digital twin”?**  
  Only with strict qualification: a small synthetic/offline hydraulic evidence model, not a live plant twin. Avoid the phrase unless immediately qualified.

### 10.4 Safe wording versus unsafe wording

| Safe wording | Unsafe wording |
|---|---|
| “AHI calls EPANET 2.2 through WNTR for steady-state DDA/D-W hydraulics.” | “AHI’s own solver solves hydraulics.” |
| “AHI computes an independent Colebrook reference; EPANET uses Swamee–Jain.” | “AHI and EPANET use the exact same friction equation.” |
| “Electrical power is calculated only with explicit efficiency boundaries.” | “We infer motor efficiency from pump curves.” |
| “WP03 observations are synthetic and degrade simulated truth.” | “We collected field sensor data.” |
| “WP04 abstains when evidence is insufficient or confounded.” | “Calibration always finds the true parameters.” |
| “WP05 can return a reconciled state or an explicit abstention.” | “WP05 estimates the current plant state.” |
| “WP06 documents are proposals with no implementation.” | “Optimization/state estimation is done.” |
| “Simulated calculated potential difference is a proposed future concept.” | “Verified savings.” |

### 10.5 Suggested demonstration order

1. Show architecture test and the WNTR import boundary.
2. Run FX01–FX04 to establish solver/configuration trust.
3. Run the minimal Stage 2 network and show `electrical_power_w = None`.
4. Generate WP03 into a fresh temp directory and show manifest provenance/splits/leakage checks.
5. Run the WP04 resistance recovery test and the bias-confounding rejection test.
6. Run WP05 complete-coverage, sparse-pressure, and delayed-arrival tests.
7. Show the WP06 document status lines and state clearly that no implementation exists.

---

## 11. Final truth checklist

Before repeating a claim externally, check all of the following:

- [ ] The claim identifies whether the value is simulated, AHI-calculated, synthetic-observed, estimated, or policy-derived.
- [ ] The claim does not convert synthetic data into field validation; passing automated tests verifies implementation behaviour, not real-world field validation.
- [ ] The claim does not imply SCADA/PLC/VFD writes or pump control.
- [ ] The claim does not say WP06 or WP10 is implemented.
- [ ] The claim does not say savings are verified.
- [ ] The claim preserves the conservative WP04 status.
- [ ] The claim acknowledges EPANET owns network solving and SciPy owns robust least squares.
- [ ] The claim retains event-time/arrival-time and duplicate/conflict distinctions for observations.
- [ ] The claim states that insufficient evidence produces abstention, not a fabricated value.

---

## 12. Source index used for this explanation

### Implementation

- `src/ahi/engineering/constants.py`, `src/ahi/engineering/units.py`, `src/ahi/engineering/hydraulics.py`, `src/ahi/engineering/energy.py`
- `src/ahi/domain/types.py`, `src/ahi/domain/models.py`, `src/ahi/domain/validation.py`
- `src/ahi/simulation/config.py`, `src/ahi/simulation/epanet.py`, `src/ahi/simulation/results.py`
- `src/ahi/feasibility.py`
- `src/ahi/synthetic/config.py`, `src/ahi/synthetic/networks.py`, `src/ahi/synthetic/scenarios.py`, `src/ahi/synthetic/truth.py`, `src/ahi/synthetic/observations.py`, `src/ahi/synthetic/splits.py`, `src/ahi/synthetic/export.py`, `src/ahi/synthetic/pipeline.py`, `src/ahi/synthetic/dataset.py`
- `src/ahi/calibration/types.py`, `src/ahi/calibration/problems.py`, `src/ahi/calibration/forward.py`, `src/ahi/calibration/residuals.py`, `src/ahi/calibration/sensitivity.py`, `src/ahi/calibration/identifiability.py`, `src/ahi/calibration/fitting.py`, `src/ahi/calibration/validation.py`, `src/ahi/calibration/results.py`, `src/ahi/calibration/calibrate.py`
- `src/ahi/reconciliation/types.py`, `src/ahi/reconciliation/observations.py`, `src/ahi/reconciliation/problem.py`, `src/ahi/reconciliation/observability.py`, `src/ahi/reconciliation/consistency.py`, `src/ahi/reconciliation/reconcile.py`
- `examples/generate_synthetic_dataset.py`

### Tests

- `tests/test_units_and_energy.py`, `test_domain.py`, `test_architecture.py`, `test_drive_efficiency_policy.py`
- `tests/test_adapter_configuration.py`, `test_fx01_pipe_hydraulics.py`, `test_fx02_single_pump.py`, `test_fx03_parallel_pumps.py`, `test_fx04_dissimilar_pumps.py`
- `tests/test_synthetic_*.py`
- `tests/test_calibration_*.py`
- `tests/test_reconciliation_*.py`
- `tests/support.py`, `tests/calibration_support.py`

### Documents and configuration

- `docs/ahi-engineering-readme.md`
- `docs/engineering-model.md`
- `docs/solver-and-validation.md`
- `docs/stage-2-acceptance.md`
- `docs/stage-3-synthetic-data.md`
- `docs/stage-4-wp04-calibration.md`
- `docs/stage-5-wp05-reconciliation.md`
- `docs/stage-6-wp06-state-estimation.md`
- `docs/stage-6-wp06-optimization.md`
- `docs/energy.md`
- `pyproject.toml`
- generated `generator_manifest.json` and `split_manifest.json`

### External numeric source inspected for class D verification

- Installed SciPy `1.18.1`: `scipy/optimize/_lsq/least_squares.py::soft_l1` and `construct_loss_function`; used only to verify the exact robust-loss formula. AHI does not implement that internal function.

---

**End of document.**

