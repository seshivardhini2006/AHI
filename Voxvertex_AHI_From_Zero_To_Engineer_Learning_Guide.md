# Voxvertex AHI — From Zero to Engineer Learning Guide

## A standalone beginner-to-engineer textbook for the implemented Voxvertex AHI hydraulic engineering foundation

**Document purpose.** Teach the actual Voxvertex AHI repository from absolute zero. Read Chapters 1 through 22 in order to build the concepts, mathematics, code literacy, and verification discipline needed to explain this project accurately to a founder, an engineer, a reviewer, or a customer. This is a **textbook**, not a summary of another document: every chapter introduces ideas step by step, defines its symbols and units, works at least one explicit numerical example, and ends with exercises whose answers are provided.

**Audit basis.** Direct read-only inspection of `src/ahi/`, `tests/`, `docs/`, `examples/`, `pyproject.toml`, configuration, and generated manifests under `artifacts/synthetic-example/`. Every implementation claim names the exact file and symbol. Where a capability is absent, this guide says so explicitly.

**Fresh verification used in this guide.** `228 passed in 67.09s`; `ruff check src tests` → `All checks passed!`; `ruff format --check src tests` → `70 files already formatted`; `mypy src` → `Success: no issues found in 45 source files`. Environment: Python `3.12.13`, WNTR `1.5.0`, NumPy `2.5.5`, SciPy `1.18.1`, PyArrow `26.0.1`, pandas `3.1.2`, pytest `9.2.0`, Ruff `0.17.7`, mypy `2.4.1`, EPANET `2.2.0` (numeric version `20200`).

**A–F classification used consistently throughout.**

| Class | Meaning |
|---|---|
| **A** | Directly implemented in AHI source (domain, engineering calculations, adapter arithmetic). |
| **B** | Numerical method implemented in AHI around a library primitive (finite differences, SVD diagnostics, seeded data factory, robust policy arithmetic). |
| **C** | Solved or defined by EPANET 2.2 / WNTR, not re-implemented in AHI. |
| **D** | Numerical routine inside SciPy or NumPy (trust-region reflective optimizer, SVD primitive). |
| **E** | Validation, status, policy, or provenance rule enforced by AHI. |
| **F** | Not implemented / explicitly outside scope. |

**Example labelling convention.** An **Illustrative example** is a hand calculation written for teaching; its numbers are not a repository output. A **Verified repository output** is quoted from a named test, fixture document, or generated manifest and can be reproduced from this checkout. Never present a synthetic result as a field measurement.

> **Authoritative status warning.** The root `README.md` is generic legacy onboarding text and does **not** contain authoritative AHI status. Use `docs/ahi-engineering-readme.md`, the stage documents, the source code, and the tests. Known documentation conflicts are listed in Chapter 15.

**Companion document.** `Voxvertex_AHI_Complete_Beginner_Technical_Explanation.md` is the complete technical reference and equation inventory (Classes A–F). This guide is the teaching path that makes that reference readable and usable.

---

## Contents

**Part I — Physical and Mathematical Foundations**
1. [What AHI Is and Is Not](#chapter-1--what-ahi-is-and-is-not)
2. [SI Units, Constants, and Measurement Discipline](#chapter-2--si-units-constants-and-measurement-discipline)
3. [Flow, Velocity, Head, and Pressure from Zero](#chapter-3--flow-velocity-head-and-pressure-from-zero)
4. [Pipe Friction: Reynolds Number, Colebrook–White, Darcy–Weisbach](#chapter-4--pipe-friction-reynolds-number-colebrookwhite-darcyweisbach)
5. [Pumps: Curves, Affinity Laws, and the Power Chain](#chapter-5--pumps-curves-affinity-laws-and-the-power-chain)

**Part II — Stage 2: The Frozen Hydraulic Foundation**
6. [The Typed Domain Model and Its Validation Rules](#chapter-6--the-typed-domain-model-and-its-validation-rules)
7. [The Solver Boundary: EPANET 2.2 through WNTR](#chapter-7--the-solver-boundary-epanet-22-through-wntr)
8. [Reading a SimulationResult: Provenance, Warnings, Feasibility](#chapter-8--reading-a-simulationresult-provenance-warnings-feasibility)
9. [Analytical Fixtures FX01–FX04 and the Meaning of "Verified"](#chapter-9--analytical-fixtures-fx01fx04-and-the-meaning-of-verified)

**Part III — WP03: The Synthetic Data Factory**
10. [Generating Synthetic Truth: Configurations, Seeds, Trajectories](#chapter-10--generating-synthetic-truth-configurations-seeds-trajectories)
11. [Observations, Leakage-Safe Splits, and Provenance Manifests](#chapter-11--observations-leakage-safe-splits-and-provenance-manifests)

**Part IV — WP04: Parameter Identifiability and Calibration**
12. [The Inverse Problem: Parameters, Bounds, Scaling, Eligibility](#chapter-12--the-inverse-problem-parameters-bounds-scaling-eligibility)
13. [Sensitivity, Jacobian, SVD, and Confounding Diagnostics](#chapter-13--sensitivity-jacobian-svd-and-confounding-diagnostics)
14. [Bounded Robust Fitting and Withheld-Window Validation](#chapter-14--bounded-robust-fitting-and-withheld-window-validation)
15. [WP04 Status, Rejection Reasons, and the Acceptance Conflict](#chapter-15--wp04-status-rejection-reasons-and-the-acceptance-conflict)

**Part V — WP05: Sparse-Observation Reconciliation**
16. [Sparse Observation Policies: Event Time, Freshness, Quality](#chapter-16--sparse-observation-policies-event-time-freshness-quality)
17. [Physical Identity, Duplicates, Conflicts, and Unit Discipline](#chapter-17--physical-identity-duplicates-conflicts-and-unit-discipline)
18. [Observability-Gated Reconciliation and Abstention](#chapter-18--observability-gated-reconciliation-and-abstention)
19. [Independent Consistency Checks and Withheld Evaluation](#chapter-19--independent-consistency-checks-and-withheld-evaluation)

**Part VI — Engineering Practice**
20. [Repository Navigation, Reproduction, and Evidence Hierarchy](#chapter-20--repository-navigation-reproduction-and-evidence-hierarchy)
21. [Scope Boundaries, Class F, and Truthful Communication](#chapter-21--scope-boundaries-class-f-and-truthful-communication)
22. [Founder and Engineer Preparation: Q&A Bank, Glossary, Roadmap](#chapter-22--founder-and-engineer-preparation-qa-bank-glossary-roadmap)

---

# Chapter 1 — What AHI Is and Is Not

**Learning objectives.** After this chapter you can state in one sentence what AHI does, list the four implemented stages and their frozen/accepted status, separate what is implemented from what is only planned, and explain why "passing tests" is not the same as "field validation".

## 1.1 The one-sentence version

**For a founder:** "AHI is a verified hydraulic engineering foundation that turns a typed water-pumping network model into reproducible simulated and reconciled operating states, with explicit uncertainty, status, and abstention rules."

**For an engineer:** "AHI is a solver-independent typed SI domain and engineering layer over an isolated EPANET 2.2 / WNTR adapter, plus a deterministic synthetic data factory (WP03), an identifiability-gated bounded calibration baseline (WP04), and a sparse-observation reconciliation layer (WP05)."

Notice what both sentences exclude: no live control, no optimization, no machine learning, no customer savings claim.

## 1.2 The four implemented layers

```mermaid
flowchart TD
    U["Typed SI domain and engineering layer<br/>src/ahi/domain, src/ahi/engineering"]
    S["Stage 2 frozen: EPANET 2.2 adapter via WNTR<br/>src/ahi/simulation"]
    W3["WP03: synthetic truth and imperfect observations<br/>src/ahi/synthetic"]
    W4["WP04: identifiability and bounded robust calibration<br/>src/ahi/calibration"]
    W5["WP05: sparse-observation reconciliation<br/>src/ahi/reconciliation"]
    F["Class F: NOT IMPLEMENTED<br/>optimization, ML, UI, API, database,<br/>SCADA/PLC/VFD writes, field control"]
    U --> S
    S --> W3
    W3 --> W4
    W4 --> W5
    W5 -.->|"explicit boundary, no code path"| F
```

| Layer | Documented status | What it actually does | Primary source |
|---|---|---|---|
| Stage 2 | **Frozen / accepted** | Typed network domain, independent SI engineering calculations, EPANET 2.2 D-W / DDA adapter, feasibility assessment | `src/ahi/domain/`, `src/ahi/engineering/`, `src/ahi/simulation/`, `src/ahi/feasibility.py` |
| WP03 | **Implemented and tested** | Deterministic synthetic configurations, causal trajectories, solver-derived truth, noisy/masked/delayed observations, group splits, Parquet/JSON export | `src/ahi/synthetic/` |
| WP04 | **Implemented, not accepted pending independent review** (conservative wording; see Chapter 15) | Identifiability diagnostics, bounded robust least-squares parameter calibration, withheld-window validation | `src/ahi/calibration/` |
| WP05 | **Accepted with conditions — frozen** | Observation policies, observability-gated reconciliation, independent consistency checks, abstention | `src/ahi/reconciliation/` |

The authoritative consolidated status statement is `docs/ahi-engineering-readme.md`, lines 5–23. Stage 2 is deliberately limited to **steady / quasi-steady, single-phase, pressurized water pumping networks**.

## 1.3 Why scope discipline is an engineering feature

Every excluded capability is a risk if implied rather than implemented. For example, AHI can *calculate* electrical input power when you supply explicit motor and drive efficiencies, and `DriveType.VFD` is a domain enum. That does **not** mean AHI writes a speed setpoint to a variable frequency drive. Similarly, WP03 generates synthetic "truth" from EPANET 2.2; that is **solver-derived synthetic data**, not a field measurement.

**Rule of thumb for status claims:** name the artifact (`file::function` or test name) that supports the claim. If you cannot name it, downgrade the claim.

## 1.4 Exercise 1 (with answer)

**Question.** A colleague says: "AHI can optimize pump schedules and has already been validated on a real pumping station." Identify the two false claims and rewrite the sentence truthfully using only implemented capabilities.

**Answer.** Both parts are false. Pump scheduling/optimization is Class F (`docs/ahi-engineering-readme.md` lines 20–23 explicitly exclude pump optimization), and there is no field or real-plant validation; `docs/solver-and-validation.md` provides analytical fixture evidence (FX01–FX04) on synthetic networks, and the final truth checklist in the technical reference distinguishes passing automated tests from field validation. A truthful rewrite: "AHI implements a frozen steady-state EPANET 2.2 adapter and synthetic-data, calibration, and reconciliation layers verified by analytical fixtures and automated tests; it does not implement pump optimization and has no field-plant validation."

---

# Chapter 2 — SI Units, Constants, and Measurement Discipline

**Learning objectives.** After this chapter you can convert between the unit systems used by AHI and EPANET inputs, state the default physical constants with units and sources, and explain why viscosity has two different default values in this codebase.

## 2.1 Why AHI insists on SI

Mixing units is one of the most common sources of hydraulic error. EPANET input files can declare flow units; WNTR returns SI values after conversion. AHI therefore keeps **all internal values in SI**: length in metres (`m`), diameter in metres (`m`), flow in cubic metres per second (`m^3/s`), head and pressure head in metres (`m`), pressure in pascals (`Pa`), power in watts (`W`), energy in joules (`J`), efficiency as a dimensionless fraction in `(0, 1]`. The adapter fixes EPANET input flow units to `LPS` (litres per second) so WNTR writes a metric input file while AHI inputs and outputs remain SI (`src/ahi/simulation/config.py`, lines 37–44).

## 2.2 Physical constants (Class A)

From `src/ahi/engineering/constants.py`:

| Constant | Symbol | Value | Unit | Note |
|---|---|---:|---|---|
| Standard gravity | $g$ | $9.80665$ | $\mathrm{m/s^2}$ | ISO 80000-3 |
| Water density at 20 °C | $\rho$ | $998.2$ | $\mathrm{kg/m^3}$ | Default density |
| Kinematic viscosity of water at 20 °C | $\nu_{\mathrm{phys}}$ | $1.004\times10^{-6}$ | $\mathrm{m^2/s}$ | Physical reference used by AHI engineering calculations |
| EPANET default kinematic viscosity | $\nu_{\mathrm{EPANET}}$ | $1.02193344\times10^{-6}$ | $\mathrm{m^2/s}$ | $1.1\times10^{-5}\ \mathrm{ft^2/s}\times(0.3048\ \mathrm{m/ft})^2$ |
| Joule per kilowatt-hour | $K_{\mathrm{kWh}}$ | $3.6\times10^{6}$ | $\mathrm{J/kWh}$ | Energy conversion |

The two viscosities differ by approximately 1.8 %. This is intentional and documented: the adapter defaults to EPANET's own viscosity (`SimulationConfig.kinematic_viscosity_m2_s`), while `src/ahi/engineering/hydraulics.py` defaults to the physical 20 °C value. Because Reynolds number and friction factor depend on $\nu$, a simulation must record the viscosity actually used. `SolverInfo.kinematic_viscosity_m2_s` and `SolverInfo.relative_viscosity` do exactly that (`src/ahi/simulation/results.py`, lines 89–110; `src/ahi/simulation/config.py`, lines 90–94).

## 2.3 Unit conversions (Class A)

The conversion functions in `src/ahi/engineering/units.py` validate finiteness and reject zero density or gravity. The two used most often are:

$$Q\,[\mathrm{m^3/s}] = Q\,[\mathrm{L/s}] \times 10^{-3} \qquad p\,[\mathrm{Pa}] = p\,[\mathrm{bar}] \times 10^{5}$$

$$H_p\,[\mathrm{m}] = \frac{p\,[\mathrm{Pa}]}{\rho\,[\mathrm{kg/m^3}]\,g\,[\mathrm{m/s^2}]}$$

where $Q$ is volume flow rate, $p$ is pressure, $H_p$ is pressure head, $\rho$ is density, and $g$ is gravitational acceleration. Total head combines elevation and pressure head (Chapter 3).

**Illustrative example 2.1 — converting pressure to metres of water.** With $p = 5\ \mathrm{bar} = 500{,}000\ \mathrm{Pa}$, $\rho = 998.2\ \mathrm{kg/m^3}$, $g = 9.80665\ \mathrm{m/s^2}$:

$$H_p = \frac{500{,}000}{998.2 \times 9.80665} = 51.0778\ \mathrm{m}$$

So a 5 bar gauge pressure corresponds to about 51.08 m of water column at 20 °C. Note that $\mathrm{Pa}/(\mathrm{kg/m^3}\cdot\mathrm{m/s^2}) = \mathrm{kg/(m\,s^2)}/(\mathrm{kg/(m^2\,s^2)}) = \mathrm{m}$, confirming dimensional consistency.

**Illustrative example 2.2 — flow conversion.** $30\ \mathrm{L/s} = 30\times10^{-3} = 0.030\ \mathrm{m^3/s}$. In one minute this delivers $0.030\times60 = 1.8\ \mathrm{m^3}$.

## 2.4 Measurement discipline: unit is part of identity

WP05 `SUPPORTED_UNITS` in `src/ahi/reconciliation/types.py` (lines 27–33) accepts only `m` for `pressure`, `head` and `head_loss`; `m3/s` for `flow`; and `W` for `power`. An observation with an unknown unit is marked `invalid` before any grouping happens. Chapter 17 explains why the unit string is part of an observation's *physical identity*: two numbers with different units are not the same physical measurement even if the numeric values match.

## 2.5 Exercises 2 (with answers)

1. **Convert** $0.06\ \mathrm{m^3/s}$ to $\mathrm{L/s}$ and to $\mathrm{m^3/h}$.
   **Answer.** $0.06\times10^{3} = 60\ \mathrm{L/s}$; $0.06\times3600 = 216\ \mathrm{m^3/h}$.
2. **Compute** the pressure head of $200{,}000\ \mathrm{Pa}$ using $\rho = 998.2\ \mathrm{kg/m^3}$ and $g = 9.80665\ \mathrm{m/s^2}$.
   **Answer.** $200{,}000/(998.2\times9.80665) = 20.4311\ \mathrm{m}$.
3. **Explain** why the same pipe can have a different Reynolds number in the AHI engineering function and in the EPANET simulation if neither caller overrides the default viscosity.
   **Answer.** $Re = 4|Q|/(\pi D\nu)$ depends inversely on $\nu$. AHI engineering defaults to $\nu_{\mathrm{phys}} = 1.004\times10^{-6}\ \mathrm{m^2/s}$ while the adapter defaults to $\nu_{\mathrm{EPANET}} = 1.02193344\times10^{-6}\ \mathrm{m^2/s}$; the ratio is about 1.8 %, so the Reynolds numbers differ by about 1.8 %. This is why `SolverInfo` records the chosen viscosity and why FX01 explicitly uses the EPANET viscosity when comparing against the solver.

---

# Chapter 3 — Flow, Velocity, Head, and Pressure from Zero

**Learning objectives.** After this chapter you can distinguish flow, velocity, elevation head, pressure head, and total head; compute velocity and total head with correct units; and explain what "head" means for a pump versus a junction.

## 3.1 Flow and velocity (Class A)

Volume flow rate $Q$ is the volume of water crossing a section per unit time, in $\mathrm{m^3/s}$. For a circular pipe of internal diameter $D$ and cross-sectional area $A_c = \pi D^2/4$, the mean velocity magnitude is:

$$V = \frac{|Q|}{A_c} = \frac{4|Q|}{\pi D^{2}}$$

where $V$ is in $\mathrm{m/s}$, $Q$ in $\mathrm{m^3/s}$, and $D$ in $\mathrm{m}$. This is `velocity_m_s` in `src/ahi/engineering/hydraulics.py` (lines 71–76). The function uses $|Q|$ because it returns a *magnitude*; the sign of flow is retained separately in `flow_m3_s` on the result so direction can be inferred from the network topology.

**Illustrative example 3.1.** For $Q = 0.030\ \mathrm{m^3/s}$ and $D = 0.25\ \mathrm{m}$:

$$A_c = \frac{\pi(0.25)^2}{4} = 0.0490874\ \mathrm{m^2}, \qquad V = \frac{0.030}{0.0490874} = 0.611155\ \mathrm{m/s}$$

## 3.2 Elevation head, pressure head, and total head

Water at rest or in steady pipe flow has mechanical energy per unit weight, called **total head** $H$ (metres):

$$H = z + \frac{p}{\rho g}$$

where $z$ is elevation above the datum ($\mathrm{m}$), $p/\rho g$ is pressure head ($\mathrm{m}$), $\rho$ is density ($\mathrm{kg/m^3}$), and $g$ is gravity ($\mathrm{m/s^2}$). In pipe flow the velocity head $V^2/(2g)$ is also present; EPANET junction and reservoir heads are **piezometric** heads $z + p/\rho g$, and the velocity head is accounted for in the head-loss relations.

```mermaid
flowchart LR
    R["Reservoir R<br/>fixed total head H_R = z_R + p_R/(rho g)"]
    P["Pump PU<br/>adds head gain H_gain = H_disch - H_suct"]
    D["Discharge node<br/>H_disch"]
    J["Delivery junction J<br/>H_J = z_J + p_J/(rho g)"]
    PIPE["Pipe P<br/>loses h_L = H_start - H_end"]
    R -->|"suction head H_suct"| P
    P -->|"flow Q"| D
    D -->|"flow Q"| PIPE
    PIPE -->|"flow Q"| J
```

In AHI:

- A `Reservoir` has a fixed `head_m` (`src/ahi/domain/models.py`).
- A `Junction` has `elevation_m`, `demand_m3_s`, and an optional `required_pressure_m`.
- AHI converts simulated total head back to pressure head via `pressure_m = head_m - elevation_m` and pressure in pascals via `pressure_pa = rho * g * pressure_m` (`src/ahi/simulation/epanet.py`; checked by `test_pressure_conversions_are_exact_si` and `test_total_head_combines_elevation_and_pressure_head`).
- AHI's `check_physical_consistency` re-derives `junction.pressure_m - (junction.head_m - node.elevation_m)` as an independent check (`src/ahi/reconciliation/consistency.py`, lines 116–125).

**Critical distinction (Class A/B):** *pump head gain* $H_{\mathrm{gain}} = H_{\mathrm{discharge}} - H_{\mathrm{suction}}$ is **not** the discharge pressure head. `test_fx02_single_pump.py::test_fx02_flow_head_hydraulic_power_and_electrical_power` explicitly asserts they differ (38.25 m gain vs 48.25 m discharge head in FX02).

## 3.3 Head loss and the sign convention

Friction and minor fittings remove mechanical energy along a pipe. If flow goes from node $a$ to node $b$:

$$h_L = H_a - H_b = h_f + h_m$$

where $h_L$ is total positive head loss ($\mathrm{m}$), $h_f$ is major (friction) loss ($\mathrm{m}$), and $h_m$ is minor loss ($\mathrm{m}$). AHI computes total simulated pipe head loss from **node total heads** $H_{\mathrm{start}} - H_{\mathrm{end}}$, not from EPANET's `headloss` output column, which is a hydraulic gradient in $\mathrm{m/m}$ (`docs/solver-and-validation.md`, section 3.2).

For a pump, head gain is positive in the flow direction:

$$H_{\mathrm{gain}} = H_{\mathrm{discharge}} - H_{\mathrm{suction}}$$

**Illustrative example 3.2 — reading a junction pressure.** A junction has elevation $z_J = 12.0\ \mathrm{m}$ and simulated total head $H_J = 47.951656\ \mathrm{m}$ (the FX02 delivery junction value quoted in `docs/solver-and-validation.md`). Then:

$$p_J/\rho g = 47.951656 - 12.0 = 35.951656\ \mathrm{m}$$
$$p_J = 998.2 \times 9.80665 \times 35.951656 \approx 351{,}931\ \mathrm{Pa}$$

(The elevation 12.0 m is chosen for this illustration; the head 47.951656 m is the verified FX02 simulated value.)

## 3.4 Exercises 3 (with answers)

1. **Compute** mean velocity for $Q = 0.04\ \mathrm{m^3/s}$ in a pipe of $D = 0.25\ \mathrm{m}$.
   **Answer.** $V = 4(0.04)/(\pi \times 0.25^2) = 0.814874\ \mathrm{m/s}$.
2. **A junction** has $z = 5\ \mathrm{m}$ and pressure head $10\ \mathrm{m}$. What is its total head, and what is the pressure in Pa using $\rho = 998.2\ \mathrm{kg/m^3}$, $g = 9.80665\ \mathrm{m/s^2}$?
   **Answer.** $H = 15\ \mathrm{m}$; $p = 998.2\times9.80665\times10 = 97{,}889.98\ \mathrm{Pa}$ (about 0.979 bar).
3. **Explain** why AHI reports pump head gain from suction and discharge total heads instead of using the EPANET `headloss` field on the pump.
   **Answer.** EPANET's pump `headloss` field may be reported as a negative head gain, so using it directly would invert the physical meaning. AHI converts both endpoint total heads and computes $H_{\mathrm{discharge}} - H_{\mathrm{suction}}$ (`docs/solver-and-validation.md`, section 3.2).

---

# Chapter 4 — Pipe Friction: Reynolds Number, Colebrook–White, Darcy–Weisbach

**Learning objectives.** After this chapter you can compute Reynolds number, classify the flow regime, solve the Colebrook–White equation by fixed-point iteration, compute major and minor head loss, and explain the exact difference between AHI's friction reference and EPANET 2.2's friction formula.

## 4.1 Reynolds number and regimes (Class A)

The Reynolds number compares inertial to viscous forces. For a circular pipe of diameter $D$, mean velocity $V$, and kinematic viscosity $\nu$ ($\mathrm{m^2/s}$):

$$Re = \frac{V D}{\nu} = \frac{4|Q|}{\pi D \nu}$$

`reynolds_number` in `src/ahi/engineering/hydraulics.py` (lines 79–93) implements the second form. `_flow_regime` (lines 142–147) classifies:

| Reynolds range | Reported regime | AHI friction treatment | EPANET 2.2 treatment |
|---|---|---|---|
| $Re < 2000$ | `laminar` | $f = 64/Re$ | Hagen–Poiseuille ($f = 64/Re$) |
| $2000 \le Re < 4000$ | `transitional` | Colebrook–White applied with **no interpolation** | E. Dunlop interpolating polynomials |
| $Re \ge 4000$ | `turbulent` | Colebrook–White (iterative implicit solve) | Swamee–Jain explicit approximation |

This is a **documented discrepancy**, not a bug to silently smooth away: AHI reports the regime label but does not interpolate in $2000 \le Re < 4000$, and the two paths use different turbulent friction formulas. EPANET 2.2's `hydcoeffs.c` implements the three regimes listed above; AHI's `hydraulics.py` uses $64/Re$ below 2000 and Colebrook–White from 2000 upward. The technical reference's Class C row C3 and Class F notes record this boundary.

## 4.2 Darcy friction factor: Colebrook–White (Class A/B)

For turbulent flow, AHI solves the implicit Colebrook–White relation by a stable fixed-point iteration (`_colebrook_white_friction_factor`, `src/ahi/engineering/hydraulics.py`, lines 96–119):

$$\frac{1}{\sqrt{f}} = -2\log_{10}\!\left(\frac{\varepsilon/D}{3.7} + \frac{2.51}{Re\sqrt{f}}\right)$$

where $f$ is the dimensionless **Darcy** friction factor and $\varepsilon/D$ is the dimensionless relative roughness, with $\varepsilon$ the absolute wall roughness in $\mathrm{m}$. The iteration starts from a Swamee–Jain *initial guess* only, then iterates until $|f^{(k+1)} - f^{(k)}| \le 10^{-12}$ (maximum 100 iterations); non-convergence raises `ValidationError` with code `friction_factor_convergence`. `relative_roughness >= 0.1` is rejected.

For laminar flow:

$$f = \frac{64}{Re}$$

At exactly zero flow, `darcy_weisbach_head_loss` returns zero head loss and the sentinel `friction_factor = 0.0`, because $f$ is undefined at $Re=0$; it does **not** invent a friction factor (`test_zero_flow_has_no_head_loss_and_no_invented_friction_factor`).

## 4.3 Major and minor head loss (Class A)

$$h_f = f\frac{L}{D}\frac{V^{2}}{2g}, \qquad h_m = K\frac{V^{2}}{2g}, \qquad h_L = h_f + h_m$$

where $L$ is pipe length ($\mathrm{m}$), $D$ diameter ($\mathrm{m}$), $V$ mean velocity ($\mathrm{m/s}$), $g$ gravity ($\mathrm{m/s^2}$), $K$ the dimensionless minor-loss coefficient, and $h_L$ the positive total head loss ($\mathrm{m}$). All return fields are collected in `DarcyWeisbachResult` (`src/ahi/engineering/hydraulics.py`, lines 32–48 and 150–210).

**Illustrative example 4.1 — hand calculation of pipe head loss.** Take $Q = 0.030\ \mathrm{m^3/s}$, $D = 0.25\ \mathrm{m}$, $L = 200\ \mathrm{m}$, $\varepsilon = 1.0\times10^{-4}\ \mathrm{m}$, $K = 0.5$, $\nu = 1.004\times10^{-6}\ \mathrm{m^2/s}$, $g = 9.80665\ \mathrm{m/s^2}$.

1. $V = 4(0.030)/(\pi \times 0.25^2) = 0.611155\ \mathrm{m/s}$ (Example 3.1).
2. $Re = 4(0.030)/(\pi \times 0.25 \times 1.004\times10^{-6}) = 152{,}180$ → turbulent.
3. $\varepsilon/D = 1.0\times10^{-4}/0.25 = 4.0\times10^{-4}$.
4. Solving Colebrook–White gives $f = 0.0188517$.
5. Velocity head $V^2/(2g) = 0.611155^2/(2\times9.80665) = 0.0190437\ \mathrm{m}$.
6. $h_f = 0.0188517\times(200/0.25)\times0.0190437 = 0.287206\ \mathrm{m}$.
7. $h_m = 0.5\times0.0190437 = 0.0095219\ \mathrm{m}$.
8. $h_L = 0.296728\ \mathrm{m}$.

**Verified repository output for comparison (not the same input viscosity).** `docs/solver-and-validation.md`, section 6 FX01 uses $\nu = 1.02193344\times10^{-6}\ \mathrm{m^2/s}$ and $Q = 0.04\ \mathrm{m^3/s}$: independent AHI Colebrook–White loss $0.512497\ \mathrm{m}$ versus EPANET 2.2 simulated loss $0.514645\ \mathrm{m}$, a relative difference of **0.419 %**. The FX01 test (`tests/test_fx01_pipe_hydraulics.py::test_fx01_head_loss_matches_independent_colebrook_reference`) asserts agreement within 0.5 % and checks that the solver configuration is D-W. **EPANET does not implement exact Colebrook–White**, so an exact match is neither expected nor claimed.

## 4.4 Why the EPANET friction factor is not the same field

EPANET's reported pipe friction factor folds minor losses into an equivalent friction gradient, approximately $f_{\mathrm{DW}} + K D/L$ when $K$, $L$ and $D$ are present (`docs/solver-and-validation.md`, section 3.2). AHI names the raw solver value `solver_friction_factor` and does not present it as a pure Darcy factor. This prevents a reviewer from mistakenly comparing EPANET's reported value against AHI's pure $f$ from Colebrook–White.

## 4.5 Exercises 4 (with answers)

1. **Compute** $Re$ and $f$ for $Q = 0.001\ \mathrm{m^3/s}$, $D = 0.10\ \mathrm{m}$, $\nu = 1.004\times10^{-6}\ \mathrm{m^2/s}$.
   **Answer.** $V = 4(0.001)/(\pi \times 0.01) = 0.127324\ \mathrm{m/s}$; $Re = 0.127324\times0.10/1.004\times10^{-6} = 12{,}682$ → turbulent (not laminar, since $Re \ge 2000$); $f$ requires solving Colebrook–White, which needs $\varepsilon/D$.
2. **Compute** $f$ for a laminar case with $Re = 1000$ and verify $h_f$ for $L/D = 800$, $V = 0.5\ \mathrm{m/s}$, $g = 9.80665\ \mathrm{m/s^2}$.
   **Answer.** $f = 64/1000 = 0.064$; $V^2/(2g) = 0.25/19.6133 = 0.012746\ \mathrm{m}$; $h_f = 0.064\times800\times0.012746 = 0.652618\ \mathrm{m}$.
3. **Explain** two distinct reasons why AHI's pipe head loss and EPANET's reported friction factor differ.
   **Answer.** (i) Turbulent friction: AHI solves exact Colebrook–White while EPANET 2.2 uses the Swamee–Jain explicit approximation (0.419 % loss difference in FX01). (ii) Interpretation: EPANET's reported friction factor includes minor losses as an equivalent gradient ($f_{\mathrm{DW}} + K D/L$), whereas AHI's `DarcyWeisbachResult.friction_factor` is the pure Darcy factor.

---

# Chapter 5 — Pumps: Curves, Affinity Laws, and the Power Chain

**Learning objectives.** After this chapter you can read and interpolate a pump curve, apply the affinity law for relative speed, walk the full hydraulic → shaft → electrical power chain, distinguish pump efficiency from wire-to-water efficiency, compute SEC, and explain why a head-flow curve alone never yields electrical power.

## 5.1 Pump head-flow curve (Class A)

A `PumpCurve` (`src/ahi/domain/types.py`, lines 77–158) stores validated $(\!Q, H)$ points in SI. Validation requires at least two points, first point at $Q=0$ (shutoff) with positive shutoff head, strictly increasing flow, and strictly decreasing head. AHI evaluates the curve by **piecewise-linear interpolation**:

$$H_{\mathrm{base}}(Q) = H_i + \frac{Q - Q_i}{Q_{i+1} - Q_i}\,(H_{i+1} - H_i), \quad Q_i \le Q \le Q_{i+1}$$

A request above the maximum curve flow raises `OutsideOperatingEnvelopeError`.

**EPANET nuance (Class C).** For exactly three supplied points, EPANET 2.2 fits a power law $H = A - B Q^C$ through those points; with two or more than three points it uses piecewise-linear interpolation. Therefore AHI's linear curve and EPANET's curve agree **at the supplied points** and can differ between them (`docs/solver-and-validation.md`, section 5). This is why FX02 operates at a supplied point.

## 5.2 Affinity law for variable speed (Class A/C)

For relative speed $s = n/n_{\mathrm{ref}}$ (dimensionless, positive), AHI implements:

$$H(Q, s) = s^{2}\,H_{\mathrm{base}}\!\left(\frac{Q}{s}\right)$$

which is `PumpCurve.head_at_speed` (`src/ahi/domain/types.py`, lines 142–158) and matches the similarity model EPANET uses for variable-speed pumps. Speed does **not** set a VFD efficiency: drive efficiency is a separate scalar boundary.

**Illustrative example 5.1.** For the FX02 three-point curve $(0,45)$, $(0.03,38.25)$, $(0.06,18)$ at $s = 0.8$ and $Q = 0.024\ \mathrm{m^3/s}$: base flow $Q/s = 0.030\ \mathrm{m^3/s}$, so $H_{\mathrm{base}} = 38.25\ \mathrm{m}$ and $H(Q,s) = 0.8^2 \times 38.25 = 24.48\ \mathrm{m}$. This matches the verified FX02 variable-speed result in `docs/solver-and-validation.md` (24.48 m).

## 5.3 The energy chain (Class A)

Pump head gain $H_{\mathrm{gain}}$ is the total-head increase across the pump ($\mathrm{m}$). The chain from water power to electrical input power is:

$$P_h = \rho\,g\,Q\,H_{\mathrm{gain}}$$

$$\eta_p = \frac{P_h}{P_{\mathrm{shaft}}} \quad\Longleftrightarrow\quad P_{\mathrm{shaft}} = \frac{P_h}{\eta_p}$$

$$P_{\mathrm{elec}} = \frac{P_{\mathrm{shaft}}}{\eta_m \cdot \eta_d}\ \text{(VFD)} \qquad P_{\mathrm{elec}} = \frac{P_{\mathrm{shaft}}}{\eta_m}\ \text{(direct motor)}$$

$$\eta_{\mathrm{w2w}} = \eta_p\,\eta_m\,\eta_d\ \text{(VFD)} \quad\text{or}\quad \eta_{\mathrm{w2w}} = \eta_p\,\eta_m\ \text{(direct motor)}$$

$$\mathrm{SEC} = \frac{E_{\mathrm{elec}}}{V} = \frac{P_{\mathrm{elec}}}{Q \cdot K_{\mathrm{kWh}}}$$

| Symbol | Meaning | Unit |
|---|---|---|
| $P_h$ | Hydraulic power delivered to the water | $\mathrm{W}$ |
| $P_{\mathrm{shaft}}$ | Mechanical input power at the pump shaft | $\mathrm{W}$ |
| $P_{\mathrm{elec}}$ | Electrical input power at the motor terminals | $\mathrm{W}$ |
| $\eta_p$ | Pump hydraulic efficiency from `EfficiencyCurve` | dimensionless $(0,1]$ |
| $\eta_m$ | Motor efficiency, explicitly supplied | dimensionless $(0,1]$ |
| $\eta_d$ | Drive efficiency, explicitly supplied for VFD | dimensionless $(0,1]$ |
| $\eta_{\mathrm{w2w}}$ | Combined wire-to-water efficiency | dimensionless $(0,1]$ |
| $\mathrm{SEC}$ | Specific energy consumption | $\mathrm{kWh/m^3}$ |
| $E_{\mathrm{elec}}$ | Electrical energy | $\mathrm{J}$ or $\mathrm{kWh}$ |
| $V$ | Pumped volume | $\mathrm{m^3}$ |
| $K_{\mathrm{kWh}}$ | $3.6\times10^6$ | $\mathrm{J/kWh}$ |

All are implemented in `src/ahi/engineering/energy.py`. Note $P_h$ uses **pump head gain**, not discharge pressure head (`hydraulic_power_w` docstring, lines 44–60). `pump_efficiency(hydraulic_power, input_power)` rejects results above 1 as non-physical, and the caller must state which power boundary the input represents (lines 63–79). `electrical_input_power_w` has **no implicit unity drive default**: if `drive_efficiency is None`, it computes direct-motor power; for `DriveType.VFD`, both motor and drive efficiencies must be supplied or the domain/adapter rejects the pump (`test_drive_efficiency_policy.py`, 9 tests).

```mermaid
flowchart LR
    Q["Flow Q and head gain H_gain<br/>simulated by EPANET 2.2"]
    PH["P_h = rho g Q H_gain<br/>hydraulic_power_w"]
    ETA_P["Operating-point pump efficiency eta_p<br/>EfficiencyCurve.efficiency_at_flow"]
    PS["P_shaft = P_h / eta_p<br/>shaft_power_w"]
    ETA_M["Explicit motor efficiency eta_m"]
    ETA_D["Explicit drive efficiency eta_d<br/>required for VFD only"]
    PE["P_elec = P_shaft / eta_m eta_d<br/>electrical_input_power_w"]
    SEC["SEC = P_elec / (Q 3.6e6)<br/>specific_energy_from_power_and_flow_kwh_per_m3"]
    Q --> PH --> PS --> PE --> SEC
    ETA_P --> PS
    ETA_M --> PE
    ETA_D --> PE
```

**Why electrical power is often `None`.** A pump head-flow curve by itself never implies electrical power. AHI reports `hydraulic_power_w` when the pump is running; it reports `shaft_power_w` only when an efficiency curve covers the operating flow; it reports `electrical_power_w`, `wire_to_water_efficiency` and `specific_energy_consumption_kwh_per_m3` only when the explicit motor (and, for VFD, drive) boundary exists. Missing boundaries produce explicit `None` values and feasibility notes, never a guessed default (`test_fx02_single_pump.py`, `test_drive_efficiency_policy.py`, `src/ahi/feasibility.py` lines 211–231).

**Illustrative example 5.2 — VFD power chain.** Using the FX02 operating point $Q = 0.030\ \mathrm{m^3/s}$, $H_{\mathrm{gain}} = 38.25\ \mathrm{m}$, $\rho = 998.2\ \mathrm{kg/m^3}$, $g = 9.80665\ \mathrm{m/s^2}$, and chosen illustrative efficiencies $\eta_p = 0.78$, $\eta_m = 0.92$, $\eta_d = 0.96$:

- $P_h = 998.2\times9.80665\times0.030\times38.25 = 11{,}232.875\ \mathrm{W}$
- $P_{\mathrm{shaft}} = 11{,}232.875/0.78 = 14{,}401.122\ \mathrm{W}$
- $P_{\mathrm{elec}} = 14{,}401.122/(0.92\times0.96) = 16{,}305.618\ \mathrm{W}$
- $\eta_{\mathrm{w2w}} = 0.78\times0.92\times0.96 = 0.688896$
- $\mathrm{SEC} = 16{,}305.618/(0.030\times3.6\times10^6) = 0.150978\ \mathrm{kWh/m^3}$

If the same pump were direct-motor driven (same $\eta_p$ and $\eta_m$, no drive loss), $P_{\mathrm{elec}} = 14{,}401.122/0.92 = 15{,}653.394\ \mathrm{W}$ and $\mathrm{SEC} = 0.144939\ \mathrm{kWh/m^3}$. The difference is entirely due to the declared drive boundary, not to any control algorithm.

**Verified repository output (FX02 uses different efficiencies).** With $\eta_p = 0.718750$, $\eta_m = 0.93$, $\eta_d = 0.97$, `docs/solver-and-validation.md` reports $P_h = 11{,}232.876\ \mathrm{W}$, $P_{\mathrm{shaft}} = 15{,}628.349\ \mathrm{W}$, $P_{\mathrm{elec}} = 17{,}324.408\ \mathrm{W}$, $\mathrm{SEC} = 0.160411\ \mathrm{kWh/m^3}$.

## 5.4 Parallel pumps (Class C with AHI-level checks)

Parallel pumps share the same suction and discharge headers, so they share a **common head gain** while their flows sum to the header flow:

$$H_{\mathrm{gain},A} = H_{\mathrm{gain},B} = H_{\mathrm{header}}, \qquad Q_{\mathrm{total}} = Q_A + Q_B$$

EPANET 2.2 solves this split; AHI does not assume equal flow for dissimilar curves. FX03 verifies identical parallel pumps split 0.06 m³/s into 0.03 + 0.03 m³/s at 38.25 m common head; FX04 verifies dissimilar curves split by their power-law coefficients (`docs/solver-and-validation.md`, section 6). Stopped and standby pumps are modelled as closed (zero flow, zero head gain), with standby reported as a warning and **no automatic changeover** (`src/ahi/feasibility.py`, lines 226–230).

## 5.5 Exercises 5 (with answers)

1. **Interpolate** the FX02 curve $(0,45)$, $(0.03,38.25)$, $(0.06,18)$ at $Q = 0.015\ \mathrm{m^3/s}$ using AHI's piecewise-linear rule.
   **Answer.** Between the first two points: $H = 45 + (0.015/0.03)(38.25 - 45) = 45 - 3.375 = 41.625\ \mathrm{m}$.
2. **Compute** shaft and electrical power for $P_h = 10{,}000\ \mathrm{W}$, $\eta_p = 0.75$, $\eta_m = 0.94$, $\eta_d = 0.95$ (VFD).
   **Answer.** $P_{\mathrm{shaft}} = 13{,}333.333\ \mathrm{W}$; $P_{\mathrm{elec}} = 13{,}333.333/(0.94\times0.95) = 14{,}930.944\ \mathrm{W}$; $\eta_{\mathrm{w2w}} = 0.75\times0.94\times0.95 = 0.66975$.
3. **A VFD pump** has motor efficiency 0.93 but no drive efficiency. What does AHI do?
   **Answer.** It rejects the configuration with a validation error rather than substituting unity drive efficiency (`test_drive_efficiency_policy.py::test_vfd_missing_drive_efficiency_is_rejected`, `test_calibration_problems.py::test_vfd_without_drive_efficiency_is_rejected_by_the_domain`).

---

# Chapter 6 — The Typed Domain Model and Its Validation Rules

**Learning objectives.** After this chapter you can name every domain type in `src/ahi/domain/`, explain why `Network` is solver-independent, and describe the structural checks that run at construction time.

## 6.1 The architectural invariant

`src/ahi/domain/` and `src/ahi/engineering/` **must not import WNTR or EPANET**. This is not a convention; it is enforced by `tests/test_architecture.py`:

- `test_domain_and_engineering_do_not_import_wntr`
- `test_wntr_import_is_confined_to_the_adapter`
- `test_importing_domain_and_engineering_does_not_load_wntr`

Only `src/ahi/simulation/epanet.py` imports `wntr`. This isolation means the physical specification of a network can be constructed, validated, and reasoned about without invoking a solver, and it makes a future second adapter possible without rewriting the domain.

```mermaid
classDiagram
    class Network {
        +str id
        +tuple nodes
        +tuple pipes
        +tuple pumps
        +tuple stations
        +validate_network()
    }
    class Junction {
        +str id
        +float elevation_m
        +float demand_m3_s
        +float required_pressure_m
    }
    class Reservoir {
        +str id
        +float head_m
    }
    class Pipe {
        +str id
        +str start_node_id
        +str end_node_id
        +float length_m
        +float diameter_m
        +float roughness_m
        +float minor_loss_coefficient
    }
    class Pump {
        +str id
        +PumpCurve curve
        +EfficiencyCurve efficiency_curve
        +PumpState state
        +PumpControlMode control_mode
        +float speed
        +DriveType drive_type
        +float motor_efficiency
        +float drive_efficiency
    }
    class PumpStation {
        +str id
        +str suction_header_id
        +str discharge_header_id
        +tuple pump_ids
    }
    class PumpCurve {
        +tuple points
        +head_at_flow()
        +head_at_speed()
    }
    class EfficiencyCurve {
        +tuple points
        +efficiency_at_flow()
    }
    Network "1" o-- "*" Junction
    Network "1" o-- "*" Reservoir
    Network "1" o-- "*" Pipe
    Network "1" o-- "*" Pump
    Network "1" o-- "*" PumpStation
    Pump --> PumpCurve
    Pump --> EfficiencyCurve
```

## 6.2 Core types and enumerations (Class A)

| Type / enum | File | Purpose |
|---|---|---|
| `Junction`, `Reservoir` | `domain/models.py` | Demand node with elevation and required pressure; fixed-head boundary |
| `Pipe` | `domain/models.py` | Circular D-W pipe with absolute roughness (metres) and minor-loss coefficient |
| `Pump`, `PumpStation` | `domain/models.py` | Head-curve pump with state/speed/efficiency boundaries; header-sharing pump group |
| `Network` | `domain/models.py` | Complete steady-state network; calls `validate_network` on construction |
| `PumpCurve`, `PumpCurvePoint`, `PumpEnvelope`, `EfficiencyCurve`, `EfficiencyCurvePoint` | `domain/types.py` | Validated curves and operating envelope |
| `PumpState` (`RUNNING`, `STOPPED`, `STANDBY`) | `domain/types.py` | Scenario pump state |
| `PumpControlMode` (`FIXED_SPEED`, `VARIABLE_SPEED`) | `domain/types.py` | Speed control category |
| `DriveType` (`DIRECT_MOTOR`, `VFD`) | `domain/types.py` | Electrical drive arrangement |

IDs must be 1–31 characters from letters, digits, `_`, `.`, `:`, `-` (`_validate_id`, `domain/models.py`, lines 25–35). All numeric fields must be finite; `_require_positive`, `_require_non_negative` and `_require_efficiency` enforce physical bounds.

## 6.3 Construction-time validation rules (Class E)

`Network.__post_init__` calls `ahi.domain.validation.validate_network(self)`. The tests in `tests/test_domain.py` (17 tests), `test_fx01_pipe_hydraulics.py` and `test_drive_efficiency_policy.py` characterize these rules:

| Rule | Test evidence |
|---|---|
| Duplicate IDs across nodes/pipes/pumps/stations are rejected | `test_duplicate_ids_are_rejected` |
| A pipe endpoint must reference a known node; disconnected demand is rejected | `test_missing_pipe_node_is_rejected`, `test_disconnected_demand_is_rejected`, `test_disconnected_zero_demand_node_is_rejected` |
| A network requires at least one reservoir and one junction | `test_network_requires_reservoir_and_junction` |
| Pump station headers must match its pumps and be distinct | `test_pump_station_header_mismatch_is_rejected`, `test_station_pump_must_exist_and_be_unique_to_a_station` |
| Pump curve starts at zero flow, has strictly increasing flow and strictly decreasing head | `test_pump_curve_requires_strictly_decreasing_head_and_increasing_flow` |
| Fixed-speed pumps require `speed = min_speed = max_speed = 1.0`; variable-speed pumps need `min_speed <= speed <= max_speed` | `test_pump_fixed_and_variable_speed_rules` |
| VFD requires explicit motor and drive efficiencies; direct-motor rejects a drive efficiency | `test_pump_electrical_boundary_and_envelope_rules`, `test_vfd_missing_drive_efficiency_is_rejected` |
| Pipe requires positive roughness and may not connect a node to itself | `test_pipe_requires_positive_roughness`, `test_pipe_cannot_connect_a_node_to_itself` |
| Relative roughness `>= 0.1` rejected | `test_relative_roughness_above_ten_percent_is_rejected` |

**Illustrative example 6.1 — a minimal valid network.** From `docs/ahi-engineering-readme.md` (lines 119–153): reservoir `R` at head 10 m, junction `D` at elevation 0 with zero demand, junction `J` at elevation 0 with demand 0.03 m³/s, pipe `P` from `D` to `J` with $L=200\ \mathrm{m}$, $D=0.25\ \mathrm{m}$, $\varepsilon=1\times10^{-4}\ \mathrm{m}$, $K=0.5$, and pump `PU` from `R` to `D` with curve $(0,45),(0.03,38.25),(0.06,18)$. This constructs cleanly; `EpanetAdapter().simulate(network)` returns finite hydraulic powers but `electrical_power_w = None` because no efficiency boundary was supplied.

## 6.4 Exercises 6 (with answers)

1. **Why** does `Network` call `validate_network` inside `__post_init__` rather than waiting until simulation?
   **Answer.** Fail-fast domain integrity: an invalid topology or non-physical efficiency cannot silently reach EPANET, and the same validation protects WP03, WP04 and WP05 which all construct networks.
2. **A `Pump`** has `drive_type=DriveType.VFD`, `motor_efficiency=0.93`, `drive_efficiency=None`. What happens?
   **Answer.** `ValidationError` at construction: VFD requires an explicit drive efficiency; no unity default is assumed (`domain/models.py`, lines 196–207).
3. **Name** the three tests that enforce solver isolation.
   **Answer.** `test_domain_and_engineering_do_not_import_wntr`, `test_wntr_import_is_confined_to_the_adapter`, `test_importing_domain_and_engineering_does_not_load_wntr` in `tests/test_architecture.py`.

---

# Chapter 7 — The Solver Boundary: EPANET 2.2 through WNTR

**Learning objectives.** After this chapter you can explain exactly which module may import WNTR, list the fixed solver configuration, describe how AHI converts a `Network` into an EPANET input and back, and identify the places where AHI deliberately overrides EPANET's raw output fields.

## 7.1 Ownership boundary (Class C + E)

AHI **owns** the network definition, unit semantics, feasibility constraints, and energy calculations. **EPANET 2.2 (invoked via WNTR's `EpanetSimulator`) owns the network hydraulic solve** — the iterative solution of node continuity and head-loss equations. AHI does not re-implement EPANET's nonlinear solver, does not fit EPANET's internal `H = A - B Q^C` curve, and does not use EPANET's energy report. NumPy/SciPy own the optimizer and SVD primitives used later by WP04/WP05.

```mermaid
sequenceDiagram
    participant Caller
    participant Adapter as ahi.simulation.epanet.EpanetAdapter
    participant WNTR as WNTR EpanetSimulator
    participant EPANET as EPANET 2.2 toolkit
    participant Result as AHI SimulationResult
    Caller->>Adapter: simulate(Network, SimulationConfig?)
    Note over Adapter: Validate config (D-W and DDA only)<br/>Build WaterNetworkModel in LPS
    Adapter->>WNTR: run with unique temp prefix
    WNTR->>EPANET: solve steady-state hydraulics
    EPANET-->>WNTR: node heads, link flows, warnings
    WNTR-->>Adapter: SI result frames
    Note over Adapter: Convert endpoints to AHI types<br/>Compute energy from AHI equations<br/>Evaluate feasibility
    Adapter-->>Result: typed result + SolverInfo + warnings
    Result-->>Caller: no WNTR/EPANET object escapes
```

## 7.2 Fixed configuration — no silent substitution

`SimulationConfig` (`src/ahi/simulation/config.py`, lines 37–94) fixes:

| Setting | Value | Rationale |
|---|---|---|
| `headloss_model` | `HeadlossModel.DARCY_WEISBACH` (`"D-W"`) | Only validated head-loss model; H-W and C-M raise `UnsupportedModelError` |
| `demand_model` | `DemandModel.DEMAND_DRIVEN` (`"DDA"`) | Only validated demand model; PDD raises `UnsupportedModelError` |
| `kinematic_viscosity_m2_s` | `1.02193344e-6 m^2/s` | EPANET default (relative viscosity = 1.0) |
| `density_kg_m3` | `998.2 kg/m^3` | Default 20 °C water density |
| `gravity_m_s2` | `9.80665 m/s^2` | Standard gravity |
| `trials`, `accuracy`, `checkfreq`, `maxcheck`, `damplimit` | `200`, `1e-8`, `2`, `10`, `0.0` | Solver convergence controls recorded in `SolverInfo` |
| EPANET input flow units | `LPS` | Metric input file; AHI in/out remain SI |

`tests/test_adapter_configuration.py` verifies that `H-W` and `PDD` are **not silently substituted** (`test_hazen_williams_is_not_silently_substituted`, `test_pressure_driven_demand_is_not_silently_substituted`) and that solver metadata records EPANET and D-W (`test_adapter_records_epanet_and_darcy_weisbach_configuration`).

## 7.3 Domain-to-solver conversion (Class A/C)

From `docs/solver-and-validation.md`, section 3.1, and `src/ahi/simulation/epanet.py`:

- Reservoir `head_m` → EPANET base head.
- Junction `elevation_m`, `demand_m3_s` → EPANET elevation and base demand. `required_pressure_m` is **not** sent to EPANET; AHI uses it only for feasibility assessment.
- Pipe absolute roughness is passed in metres; minor-loss coefficient passes as EPANET's loss coefficient.
- Pump head curves are written in SI; efficiency curves are written in **percent** because EPANET expects percent — but EPANET's energy report is ignored. AHI evaluates its own efficiency curve at the simulated operating flow.
- `PumpState.RUNNING` → initially `OPEN`; `STOPPED` and `STANDBY` → initially `CLOSED`.
- Parallel pumps share suction and discharge nodes; EPANET 2.2 supports multiple pumps between the same node pair.

Each run uses a unique temporary directory and file prefix to avoid a WNTR 1.5.0 concurrency race on `temp.inp`; temporary `.inp`, `.rpt`, and binary files are removed afterwards (`docs/solver-and-validation.md`, section 3.3).

## 7.4 Solver-to-domain conversion — where AHI corrects the raw output (Class A)

| Raw EPANET/WNTR field | AHI treatment | Why |
|---|---|---|
| Pipe `headloss` | Not used directly; AHI computes $H_{\mathrm{start}} - H_{\mathrm{end}}$ from node total heads | EPANET's field is a hydraulic gradient ($\mathrm{m/m}$), not total loss |
| Pump `headloss` | Not used; AHI computes $H_{\mathrm{discharge}} - H_{\mathrm{suction}}$ | EPANET may report negative head gain |
| EPANET reported friction factor | Renamed `solver_friction_factor` | Includes minor losses as equivalent gradient ($f_{\mathrm{DW}} + KD/L$) |
| Reservoir node demand | `net_outflow_m3_s = -demand` | EPANET reports reservoir outflow as negative demand |
| WNTR / EPANET warnings | Deduplicated into `SimulationResult.warnings` | Explicit diagnostics, never hidden |
| Fatal / non-convergence | Raises `SimulationError` with captured warnings | No fabricated result |

**Illustrative example 7.1 — why the raw gradient is dangerous.** If a pipe has total head loss $h_L = 0.297\ \mathrm{m}$ over $L = 200\ \mathrm{m}$, the hydraulic gradient is $0.297/200 = 0.001485\ \mathrm{m/m}$. Reporting that gradient as "head loss in metres" would understate the real loss by a factor of 200. AHI's pipe result stores both the magnitude and the gradient with distinct names.

## 7.5 Exercises 7 (with answers)

1. **Which module** may import `wntr`, and what test enforces it?
   **Answer.** `src/ahi/simulation/epanet.py`; `tests/test_architecture.py` enforces isolation with three tests.
2. **What happens** if a caller requests `HeadlossModel.HAZEN_WILLIAMS`?
   **Answer.** `SimulationConfig.__post_init__` raises `UnsupportedModelError` with code `unsupported_headloss_model`; `test_hazen_williams_is_not_silently_substituted` verifies no substitution.
3. **Why** does AHI ignore EPANET's energy report?
   **Answer.** AHI owns the efficiency boundary rules (pump curve efficiency vs motor vs drive) and computes hydraulic, shaft, and electrical power with explicit SI functions in `src/ahi/engineering/energy.py`, preserving `None` whenever a boundary is missing.

---

# Chapter 8 — Reading a SimulationResult: Provenance, Warnings, Feasibility

**Learning objectives.** After this chapter you can list the fields of AHI-owned result types, interpret `Provenance`, read a `FeasibilityReport`, and distinguish a simulated value from a calculated value and from an unavailable value.

## 8.1 Result types and provenance (Class A/E)

`SimulationResult` (`src/ahi/simulation/results.py`) contains AHI-owned `JunctionResult`, `ReservoirResult`, `PipeResult`, `PumpResult`, `SolverInfo`, `FeasibilityReport`, `warnings`, and `provenance`. No WNTR or EPANET object escapes the adapter.

`Provenance` (`src/ahi/simulation/results.py`, lines 16–21) has three values:

| Enum member | String value | Meaning |
|---|---|---|
| `SIMULATED` | `simulated` | Solver-simulated value |
| `CALCULATED` | `calculated` | Calculation-only result |
| `SIMULATED_WITH_CALCULATED_ENERGY` | `simulated_hydraulics_with_calculated_energy` | Simulated hydraulics plus AHI-calculated energy values |

Hydraulic values are **simulated** with EPANET 2.2; power values derived from simulated hydraulics are **calculated**; none is a measurement or a field-validated result (`docs/ahi-engineering-readme.md`, lines 192–199).

```mermaid
flowchart TD
    R["SimulationResult<br/>AHI-owned types"]
    R --> H["Hydraulics: junction head/pressure, pipe flow/loss,<br/>pump flow/head gain — SIMULATED"]
    R --> E["Hydraulic / shaft / electrical power, SEC<br/>CALCULATED only if boundary exists"]
    R --> M["SolverInfo + warnings<br/>solver identity, versions, viscosity, settings"]
    R --> F["FeasibilityReport from evaluate_feasibility<br/>violations + notes"]
    E -->|"missing efficiency boundary"| N["None plus explicit note<br/>never a guessed number"]
    F -->|"violations present"| V["is_feasible = False<br/>actual, limit, unit recorded"]
```

## 8.2 Feasibility assessment (Class E)

`evaluate_feasibility(network, result, constraints)` in `src/ahi/feasibility.py` operates on AHI-owned results only; it does not call the solver again. Default `FeasibilityConstraints` (`src/ahi/simulation/results.py`, lines 51–66):

| Field | Default | Role |
|---|---|---|
| `min_pressure_m` | $0.0\ \mathrm{m}$ | Global minimum junction pressure head; junction-specific `required_pressure_m` takes precedence when greater |
| `max_pressure_m` | `None` | Optional maximum pressure head |
| `max_velocity_m_s` | `None` | Optional maximum pipe velocity magnitude |
| `check_pump_envelope` | `True` | Check each pump against `effective_envelope` |
| `pressure_tolerance_m` | $10^{-6}\ \mathrm{m}$ | Pressure comparison tolerance |
| `flow_tolerance_m3_s` | $10^{-9}\ \mathrm{m^3/s}$ | Flow comparison tolerance |

The violation logic is explicit:

- Pressure: $p_J < \max(p_{\min}, p_{\mathrm{required}}) - \epsilon_p$ → `LOW_PRESSURE`; $p_J > p_{\max} + \epsilon_p$ → `HIGH_PRESSURE`.
- Velocity: $|V| > V_{\max} + 10^{-9}$ → `HIGH_VELOCITY`.
- Pump: `STOPPED_PUMP_FLOW`, `NEGATIVE_PUMP_FLOW`, `PUMP_NOT_ADDING_HEAD`, `PUMP_OUTSIDE_ENVELOPE`, `PUMP_SPEED_OUT_OF_RANGE`.
- Demand: $|Q_{\mathrm{delivered}} - Q_{\mathrm{defined}}| > \max(\epsilon_Q,\,10^{-6}\max(|Q_{\mathrm{defined}}|,1))$ → `DEMAND_NOT_MET`.
- `ViolationKind.NEGATIVE_PIPE_HEAD_LOSS` is **declared in the enum but no code emits it** (Class F); do not claim AHI actively detects negative pipe head loss.

`FeasibilityReport.is_feasible` is simply `not self.violations`. Notes explain why electrical power is unavailable and that standby pumps are modelled as closed with no automatic changeover (`src/ahi/feasibility.py`, lines 211–231).

**Illustrative example 8.1 — interpreting a violation.** Suppose a junction requires $p_{\mathrm{required}} = 10.0\ \mathrm{m}$ and the simulated pressure head is $8.5\ \mathrm{m}$ with `pressure_tolerance_m = 1e-6`. Since $8.5 < 10.0 - 10^{-6}$, `evaluate_feasibility` emits `Violation(kind=LOW_PRESSURE, element_id=..., actual=8.5, limit=10.0, unit="m")` and `is_feasible` becomes `False`. The simulation itself is still returned — AHI does not hide low or negative pressures (`test_low_pressure_and_negative_pressure_are_reported_without_hiding_the_simulation`).

## 8.3 Exercises 8 (with answers)

1. **Distinguish** `pressure_m`, `head_m`, and `elevation_m` on a `JunctionResult`.
   **Answer.** `head_m` is total (piezometric) head $z + p/\rho g$; `elevation_m` is the physical node elevation $z$; `pressure_m` is pressure head $p/\rho g = H - z$. `pressure_pa` is pressure in pascals, $\rho g \times \text{pressure\_m}$.
2. **What** is the difference between `hydraulic_power_w = None` and `electrical_power_w = None`?
   **Answer.** Hydraulic power is defined whenever flow and head gain exist; electrical power additionally requires an efficiency curve covering the operating point plus an explicit motor boundary and, for VFD, an explicit drive efficiency. A `None` means the boundary is absent, not zero.
3. **Does** `result.feasibility.is_feasible == True` prove the model matches a real pumping station?
   **Answer.** No. It proves only that no declared constraint was violated on the simulated network under the declared assumptions. There is no field validation in this repository.

---

# Chapter 9 — Analytical Fixtures FX01–FX04 and the Meaning of "Verified"

**Learning objectives.** After this chapter you can describe what each FX fixture checks, interpret the FX01 0.419 % friction difference and the FX02 three-point curve difference, and state precisely what "228 passed" proves and does not prove.

## 9.1 Why analytical fixtures matter

A unit test that only compares code against itself proves consistency, not correctness. FX01–FX04 are **independent analytical references** (`tests/support.py`) compared against EPANET 2.2 simulation through the Stage 2 adapter. They isolate one physical mechanism at a time: pipe loss, single pump, parallel identical pumps, parallel dissimilar pumps.

```mermaid
flowchart LR
    REF["Independent analytical reference<br/>tests/support.py"]
    DOM["AHI domain + engineering<br/>src/ahi/domain, src/ahi/engineering"]
    ADP["Stage 2 adapter<br/>EPANET 2.2 / WNTR"]
    FX["FX01-FX04 assertions<br/>21 tests (9 + 6 + 4 + 2)"]
    REF -->|"expected value"| FX
    DOM -->|"input network"| ADP
    ADP -->|"measured result"| FX
    FX -->|"within documented tolerance"| PASS["Verified implementation behaviour<br/>NOT field validation"]
```

## 9.2 FX01 — pipe Darcy–Weisbach

Network: reservoir at 60 m → 200 m pipe ($D = 0.25\ \mathrm{m}$, $\varepsilon = 10^{-4}\ \mathrm{m}$, $K = 0.5$) → junction with demand $0.04\ \mathrm{m^3/s}$; $\nu = 1.02193344\times10^{-6}\ \mathrm{m^2/s}$.

**Verified repository output** (`docs/solver-and-validation.md`, section 6; `tests/test_fx01_pipe_hydraulics.py`, 9 tests):

| Quantity | Independent AHI reference | EPANET 2.2 simulation |
|---|---:|---:|
| Reynolds number | 199,346 | — |
| Colebrook friction factor | 0.018297196 | 0.018391899 (pure, after removing $KD/L$) |
| Total head loss | 0.512496657 m | 0.514644623 m |
| Relative difference | — | 0.419 % |

The test asserts agreement within 0.5 % and checks D-W configuration. It also checks invalid inputs, zero flow returning zero loss with sentinel friction factor 0.0, and relative roughness $\ge 0.1$ rejection.

## 9.3 FX02 — single pump and power boundary

Network: reservoir at 10 m → pump → discharge node → 200 m pipe → delivery junction at $0.03\ \mathrm{m^3/s}$. Curve: $(0,45),(0.03,38.25),(0.06,18)$ ($\mathrm{m^3/s}$, $\mathrm{m}$).

**Verified repository output** (`docs/solver-and-validation.md`, section 6; `tests/test_fx02_single_pump.py`, 6 tests): flow $0.030000\ \mathrm{m^3/s}$; head gain $38.250000\ \mathrm{m}$; suction head $10.000000\ \mathrm{m}$; discharge head $48.250000\ \mathrm{m}$; delivery junction head $47.951656\ \mathrm{m}$; independent Colebrook pipe loss $0.297332\ \mathrm{m}$; simulated pipe head difference $0.298344\ \mathrm{m}$; $P_h = 11{,}232.876\ \mathrm{W}$; $\eta_p = 0.718750$; $P_{\mathrm{shaft}} = 15{,}628.349\ \mathrm{W}$; $P_{\mathrm{elec}} = 17{,}324.408\ \mathrm{W}$ (VFD $\eta_m=0.93$, $\eta_d=0.97$); $\mathrm{SEC} = 0.160411\ \mathrm{kWh/m^3}$. Variable-speed at $s=0.8$, demand $0.024\ \mathrm{m^3/s}$ gives head gain $24.48\ \mathrm{m}$.

**Three-point curve subtlety.** AHI interpolates linearly; EPANET 2.2 fits $H = A - B Q^C$ for exactly three points. At $Q = 0.045\ \mathrm{m^3/s}$ the AHI linear head is $28.1250\ \mathrm{m}$ while EPANET's fitted head is $29.8125\ \mathrm{m}$; at supplied points they agree exactly. FX02 deliberately operates at a supplied point. The earlier 0.04 m³/s FX02 fixture was superseded; its arithmetic survives only in `tests/test_units_and_energy.py` (`docs/solver-and-validation.md`, section 5 and fixture history note).

## 9.4 FX03 and FX04 — parallel pumps

**FX03 (`tests/test_fx03_parallel_pumps.py`, 4 tests).** Two identical pumps share headers, total demand $0.06\ \mathrm{m^3/s}$, same curve as FX02. **Verified output:** $Q_A = Q_B = 0.030000\ \mathrm{m^3/s}$, common head gain $38.250000\ \mathrm{m}$, total hydraulic power $22{,}465.751\ \mathrm{W}$, total electrical power $34{,}830.540\ \mathrm{W}$, total SEC $0.161252\ \mathrm{kWh/m^3}$. A stopped or standby pump has zero flow and zero head gain while the running pump supplies demand; partial energy boundaries produce `None` totals rather than an incomplete sum.

**FX04 (`tests/test_fx04_dissimilar_pumps.py`, 2 tests).** Parallel station, total demand $0.06\ \mathrm{m^3/s}$. With equal 45 m shutoff head and coefficients $B_A=6000$, $B_B=4000$, the analytic split satisfies $Q_A/Q_B=\sqrt{B_B/B_A}$ with $Q_A+Q_B=0.06$: **verified output** $Q_A=0.026969\ \mathrm{m^3/s}$, $Q_B=0.033031\ \mathrm{m^3/s}$, common head gain $40.635913\ \mathrm{m}$. With shutoff heads 45 m and 35 m, an independent bisection solution matches simulated flows $0.043095$ and $0.016905\ \mathrm{m^3/s}$ at $33.856894\ \mathrm{m}$ within $10^{-6}\ \mathrm{m^3/s}$. **Lesson:** parallel dissimilar pumps do not split flow equally; the solver resolves the equal-head condition.

## 9.5 What "228 passed" does and does not prove

**Verified fresh run:** `228 passed in 67.09s`; `ruff check src tests` clean; `ruff format --check src tests` → 70 files formatted; `mypy src` → no issues in 45 source files.

| It proves | It does **not** prove |
|---|---|
| Source, tests, and fixtures agree on synthetic and analytical cases | Real-plant or field validation |
| No regressions in implemented behaviour | Physical pipe roughness or pump curves of any real asset |
| Architecture isolation, solver configuration, and error handling | Verified energy savings or operational cost reductions |
| Reproducibility under the declared environment | WP06/WP10/SCADA/PLC/VFD integration exists |

**Exercise 9 (with answer).** *Question:* FX01 shows a 0.419 % difference between AHI's independent Colebrook reference and EPANET 2.2. Is that a failed test or a model mismatch? *Answer:* Neither is a failure: the test explicitly allows up to 0.5 % because EPANET 2.2 uses the Swamee–Jain approximation for turbulent D-W flow whereas AHI solves Colebrook–White iteratively. The difference is documented in `docs/solver-and-validation.md` and in the technical reference's Class C row; the honest statement is "agreement within documented tolerance", not "exact match".

---

# Chapter 10 — Generating Synthetic Truth: Configurations, Seeds, Trajectories

**Learning objectives.** After this chapter you can describe the WP03 generation pipeline, explain deterministic seed derivation and configuration hashing, distinguish simulated truth from observations, and read a real `generator_manifest.json`.

## 10.1 The WP03 pipeline (Class B/E)

```mermaid
flowchart TD
    CFG["GeneratorConfig<br/>scenario/observation/split seeds and ranges"]
    NET["Network family sampling<br/>single_pump, parallel_identical, parallel_dissimilar<br/>ahi.synthetic.networks"]
    SC["Operating trajectories<br/>7 causal kinds, 4 operating points per trajectory<br/>ahi.synthetic.scenarios"]
    TRUTH["For every operating point:<br/>Stage 2 EpanetAdapter.simulate -> long-format TruthRecord<br/>ahi.synthetic.truth"]
    OBS["Only after truth: sensors degrade truth<br/>noise, static bias, dropout, mask, outage, delay<br/>ahi.synthetic.observations"]
    SPL["Group-level split assignment<br/>train / validation / test<br/>ahi.synthetic.splits"]
    EXP["Five artifacts: graph.json, truth.parquet,<br/>observations.parquet, split_manifest.json,<br/>generator_manifest.json"]
    CFG --> NET --> SC --> TRUTH --> OBS --> SPL --> EXP
    TRUTH -->|"never modified by observations"| EXP
```

WP03 is a **scientific data-generation subsystem**, not an ML training pipeline (`docs/stage-3-synthetic-data.md`, section 1). It calls the public `EpanetAdapter.simulate()` interface and consumes AHI-owned result types; no WNTR object leaves the adapter.

## 10.2 Deterministic seeds and canonical hashing (Class B)

From `src/ahi/synthetic/config.py` and `docs/stage-3-synthetic-data.md` section 7:

$$\mathrm{derive\_seed}(\text{base\_seed}, p_1, \ldots, p_k) = \text{first 64 bits of }\text{SHA-256}(\text{"base\_seed:p\_1:\ldots:p\_k"})$$

The configuration hash is SHA-256 over canonical sorted JSON of the full `GeneratorConfig`. Per-observation random streams are keyed by scenario, sensor, and timestamp, so adding a mask or outage does not shift unrelated noise. The same configuration and seeds reproduce identical scenario definitions, truth, observations, splits, and manifest hashes (`test_synthetic_export.py::test_export_is_reproducible`, `test_synthetic_observations.py::test_observation_generation_is_reproducible`).

## 10.3 Network families and trajectory kinds (Class A/B)

`NetworkFamily` (`src/ahi/synthetic/types.py`): `single_pump`, `parallel_identical`, `parallel_dissimilar`. `TrajectoryKind`: `constant`, `step`, `ramp`, `multi_step`, `source_change`, `speed_change`, `status_change`.

| Trajectory kind | What changes across operating points |
|---|---|
| `constant` | Nothing; constant demand |
| `step`, `multi_step` | Discrete demand steps |
| `ramp` | Linear demand ramp |
| `source_change` | Bounded reservoir head at constant demand |
| `speed_change` | Variable-speed pump speed within $[0.75, 1.0]$ |
| `status_change` | Parallel pump running/standby combinations |

**Every operating point is a separate steady-state solve.** This is a quasi-steady trajectory of steady snapshots, **not** transient or extended-period hydraulic simulation.

`ParameterRanges` in `src/ahi/synthetic/config.py` (lines 40–68) supplies bounded experimental sampling ranges — head scale 0.7–1.3, flow scale 0.7–1.3, pipe length 100–500 m, pipe diameter 0.2–0.3 m, roughness 0.01–0.3 mm, motor efficiency 0.90–0.96, drive efficiency 0.94–0.98, required pressure 8–20 m. These are **experimental sampling proposals**, never verified customer or OEM limits.

## 10.4 Truth records and failure rejection (Class E)

`generate_truth` (`src/ahi/synthetic/truth.py`) executes the Stage 2 solver for each operating point and emits long-format `TruthRecord` rows for element types `network`, `pump`, `pipe`, `junction`, `reservoir` (`ElementType` in `synthetic/types.py`). Truth columns are listed in `docs/stage-3-synthetic-data.md`, section 8; provenance is `synthetic_simulated_truth`.

- Solver exceptions are recorded as `GenerationFailure` with reason, code, message, and warnings; they are never emitted as truth rows.
- Points with `operating_limit_violation` (envelope, negative flow, speed range, stopped-pump flow, non-positive head gain) are recorded as rejections and not emitted as truth.
- Low pressure is **not** hidden: it stays visible in pressure fields, `pressure_ok`, and feasibility violations.
- Electrical power respects the same boundary policy as Stage 2; it is never inferred from a pump head-flow curve.

## 10.5 Verified repository output: the checked-in synthetic example

`artifacts/synthetic-example/generator_manifest.json` is a real generated demonstration artifact (excluded from version control by `.gitignore`; currently present in the working tree). Its verified values:

| Field | Value |
|---|---|
| `dataset_id` | `AHI-SYN-WP03-f0466a95116f` |
| `synthetic` | `true` |
| `generator.name` / `version` | `ahi-synthetic-data-factory` / `0.3.0` |
| `seeds` | `scenario_seed: 7`, `observation_seed: 11`, `split_seed: 13` |
| Solver | WNTR `EpanetSimulator`, WNTR 1.5.0, EPANET 2.2.0 (20200), `D-W`, Swamee–Jain, `DDA`, input `LPS` |
| `configuration_hash` | `sha256:f0466a95116f4038fd2f33fcb42fe5a3f6fcb1840000a916608fe4c6dd55b0dd` |
| `counts` | 3 configurations, 6 scenarios, 144 truth rows, 138 observation rows, 30 pump truth rows, 0 failures, 0 rejected scenarios |

`graph.json` records `"synthetic": true`, `"unit_system": "SI"`, `"provenance": "synthetic_scenario_definition"`, the full physical configurations, scenario definitions, solver identity, and `excluded_capabilities`. **None of these numbers is a field measurement.**

## 10.6 Exercises 10 (with answers)

1. **Explain** why observations are generated only after truth and never modify it.
   **Answer.** Truth is the solver-derived reference for a scenario; the sensor error model must be one-directional so that a delayed, noisy, or masked reading can never leak into truth. `test_synthetic_observation_integrity.py` and `test_synthetic_observations.py::test_observations_do_not_alter_truth` verify this.
2. **How many** steady-state solver runs are implied by 6 scenarios × 4 operating points?
   **Answer.** $6\times4 = 24$ steady-state solves (before any rejection). The resulting 144 truth rows come from multiple element types per solve.
3. **Is** `single_pump-C000-5ea50c651f` in `graph.json` a real pump station?
   **Answer.** No. It is a sampled synthetic configuration with explicit `"synthetic": true` provenance. `graph.json` also lists `excluded_capabilities` so no reader mistakes it for a field asset.

---

# Chapter 11 — Observations, Leakage-Safe Splits, and Provenance Manifests

**Learning objectives.** After this chapter you can describe the synthetic observation error model, explain why splits are assigned at configuration-group level, and check a `split_manifest.json` for leakage assertions.

## 11.1 The synthetic sensor error model (Class B/E)

From `src/ahi/synthetic/observations.py` and `ObservationConfig` (`src/ahi/synthetic/config.py`, lines 105–137):

$$v_{\mathrm{obs}} = \mathrm{round}\!\left(\frac{v_{\mathrm{truth}} + b_s + \mathcal{N}(0,\sigma_s^2)}{\Delta_s}\right)\Delta_s$$

where $v_{\mathrm{truth}}$ is the truth value at the **event** timestamp, $b_s$ is a per-sensor static bias drawn in $[-0.5\sigma_s, +0.5\sigma_s]$ by default (`bias_scale = 0.5`), $\sigma_s$ is the sensor noise standard deviation, $\Delta_s$ is sensor resolution, and `round(..., 9)` finishes `apply_observation_error`. Defaults include `dropout_probability = 0.05`, `delay_probability = 0.2`, `max_delay_s = 120.0`, `outage_probability = 0.5`, `outage_points = 1`.

Sensor templates (`_sensor_templates`, `src/ahi/synthetic/observations.py`, lines 100–126) cover delivery pressure (`m`, $\sigma=0.25$), source head (`m`, $\sigma=0.15$), pipe flow (`m3/s`, $\sigma=4\times10^{-4}$), pipe head loss (`m`, $\sigma=0.02$), plus family-specific pump flow, pump head, and pump electrical power (`W`, $\sigma=80.0$). Sensor sets are family-specific (`test_synthetic_observations.py::test_sensor_sets_are_family_specific`).

**Key invariant:** a delayed observation uses the truth at its **event** timestamp, never a future truth row, and `event_timestamp` and `arrival_timestamp` are distinct and ordered (`test_synthetic_observations.py::test_delayed_observation_uses_event_truth_not_future_truth`, `test_event_and_arrival_timestamps_are_distinct_and_ordered`). Missing values are `None`, not hidden truth (`test_observation_schema_exposes_no_hidden_truth`).

## 11.2 Exported observation schema (Class E)

`observations.parquet` columns (`docs/stage-3-synthetic-data.md`, section 8): `observation_id`, `sensor_id`, `scenario_id`, `configuration_id`, `quantity`, `element_type`, `element_id`, `value`, `unit`, `event_timestamp`, `arrival_timestamp`, `quality`, `missing_reason`, `outage_id`, `noise_model`, `noise_sigma`, `bias`, `delay_s`, `source`, `unit_system`. Timestamps are `timestamp[us, UTC]`; `source` is `synthetic_observation`.

`ObservationQuality` enum (`src/ahi/synthetic/types.py`, lines 38–45): `GOOD`, `MISSING`, `MASKED`, `OUTAGE`, `UNAVAILABLE`. These labels survive into WP05, where `missing`, `masked`, `outage`, and `unavailable` all become `UNAVAILABLE` rather than zero (Chapter 16).

## 11.3 Group-level splits and leakage prevention (Class E)

```mermaid
flowchart TD
    G["Physical configuration groups<br/>sorted by configuration_id"]
    SH["Shuffle groups with split_seed"]
    AS["Assign whole groups to train / validation / test<br/>60% train, 20% validation by default"]
    INH["Every scenario inherits its configuration's split"]
    CHK["Leakage assertions:<br/>no configuration in multiple splits<br/>no parent trajectory in multiple splits<br/>scenario matches configuration split"]
    MAN["split_manifest.json<br/>normalization_statistics = not_computed"]
    G --> SH --> AS --> INH --> CHK --> MAN
```

`assign_splits` (`src/ahi/synthetic/splits.py`) operates on **configuration groups before any trajectory/window exists**. No normalization statistics are computed, so test data cannot influence preprocessing (`test_synthetic_splits.py::test_no_normalization_statistics_are_produced`).

**Verified repository output** (`artifacts/synthetic-example/split_manifest.json`, `split_seed = 13`, strategy `group_by_configuration_before_windowing`):

| Configuration group | Split |
|---|---|
| `parallel_dissimilar-C000-710a3d7eee` | `train` |
| `parallel_identical-C000-74dc3b74e7` | `test` |
| `single_pump-C000-5ea50c651f` | `validation` |

Counts: `train: 2`, `validation: 2`, `test: 2` scenarios; one configuration group per split. All three checks are `true`: `no_configuration_in_multiple_splits`, `no_parent_trajectory_in_multiple_splits`, `scenario_matches_configuration_split`; `normalization_statistics` is `"not_computed"`.

## 11.4 The five artifacts and what each certifies

| Artifact | Certifies |
|---|---|
| `graph.json` | Physical configurations, scenario definitions, SI units, solver identity, `"synthetic": true`, explicit `excluded_capabilities` |
| `truth.parquet` | Solver-derived long-format truth with provenance `synthetic_simulated_truth` |
| `observations.parquet` | Imperfect synthetic sensor readings with provenance `synthetic_observation`, event/arrival timestamps and quality labels |
| `split_manifest.json` | Group-level split assignments and three leakage checks |
| `generator_manifest.json` | Seeds, versions, full configuration, configuration hash, row counts, numerical diagnostics, failures/rejections |

`tests/test_synthetic_export.py` (6 tests) verifies that all required artifacts exist and reopen, that `graph.json` is physical and explicitly synthetic, that the manifest records versions/seeds/hashes/counts, that rows keep units/labels/stable IDs, that splits are group-level and complete, and that export is reproducible.

## 11.5 Exercises 11 (with answers)

1. **Why** are splits assigned to configuration groups rather than individual observation rows?
   **Answer.** Rows from the same physical configuration share hidden parameters and topology; splitting rows randomly would put near-duplicate evidence in both training and test sets (leakage). Group-level assignment plus leakage assertions prevents that (`test_synthetic_splits.py::test_no_configuration_or_parent_trajectory_leaks_between_splits`).
2. **An observation** has `event_timestamp = 10:05`, `arrival_timestamp = 10:07`, and noise. Which truth row does its value come from?
   **Answer.** The 10:05 truth row, never the 10:07 row; WP05 later uses event time as authoritative for the physical state and treats arrival time only as availability (Chapter 16).
3. **What** does `normalization_statistics: "not_computed"` protect against?
   **Answer.** Test-set leakage through preprocessing statistics such as means or standard deviations computed over the full dataset (`test_synthetic_splits.py::test_no_normalization_statistics_are_produced`).

---

# Chapter 12 — The Inverse Problem: Parameters, Bounds, Scaling, Eligibility

**Learning objectives.** After this chapter you can state what a "forward problem" and an "inverse problem" are in AHI, name the only two parameter kinds WP04 supports, compute normalized parameter coordinates with linear or log scaling, and explain the evidence conditions required before a parameter is eligible.

## 12.1 Forward versus inverse

In Chapters 6–9 the **forward problem** was: given a network $N$ and operating point, compute heads, flows, and powers via EPANET 2.2 and AHI energy equations. The **inverse problem** of WP04 is: given a network family and a set of observations $\{(y_i, s_i, u_i)\}$, find parameter values $\theta$ that reduce the mismatch between measured $y_i$ and simulated predictions $\hat{y}_i(\theta)$, *only if the observations can actually distinguish those parameters*.

WP04 is a **numerical inverse-calibration baseline** over the frozen Stage 2 and WP03 layers. It is not a neural network, ML model, state estimator, pump optimizer, or forecasting system (`docs/stage-4-wp04-calibration.md`, section 1).

```mermaid
flowchart TD
    O["Observations from calibration windows<br/>measured value y_i, scale s_i, unit"]
    P["Candidate parameters theta<br/>bounds, scaling, eligibility evidence"]
    FW["ForwardModel: apply proposal to Stage 2 Network<br/>run EpanetAdapter.simulate"]
    PR["Extract prediction y_hat_i(theta)"]
    RES["Scaled residual r_i = (y_i - y_hat_i) / s_i"]
    ID["Identifiability gate<br/>rank, conditioning, confounding"]
    FIT["Bounded robust least squares<br/>scipy.optimize.least_squares(trf, soft_l1)"]
    VAL["Withheld-window validation<br/>disjoint calibration vs validation"]
    ST["CalibrationResult status<br/>ACCEPTED / REJECTED / INSUFFICIENT_EVIDENCE / FAILED"]
    P --> FW --> PR --> RES --> ID
    O --> RES
    ID -->|"passes"| FIT --> VAL --> ST
    ID -->|"blocked"| ST
```

## 12.2 The only two parameter kinds (Class A/E)

From `ParameterKind` (`src/ahi/calibration/types.py`, lines 22–26) and `docs/stage-4-wp04-calibration.md`, section 3:

| Kind | Target | Meaning | Eligibility evidence |
|---|---|---|---|
| `pipe_resistance_multiplier` | Declared group of Stage 2 pipes | Multiplies the major (length) and minor-loss ($K$) resistance terms | Declared pipe group; it is a **grouped-resistance mathematical proxy**, not evidence of a physical pipe modification |
| `pump_efficiency_multiplier` | Declared group of pumps | Multiplies every point of the supplied efficiency curve, keeping it in $(0,1]$ | Pump-specific electrical-power observations on **calibration-split windows only**, plus an efficiency curve, explicit motor efficiency, and (for VFD) explicit drive efficiency |

Two rules protect against overclaiming:

1. Station-level or network-level power totals are **never** treated as individual pump power (`test_calibration_problems.py::test_pump_efficiency_evidence_requires_pump_specific_power`).
2. A pump-efficiency parameter whose upper bound would push any efficiency-curve point above 1.0 is rejected when the `CalibrationProblem` is constructed, before EPANET runs (`test_calibration_problems.py::test_problem_rejects_efficiency_bound_above_curve_maximum`).
3. Only these two kinds exist (`test_calibration_problems.py::test_only_two_parameter_kinds_exist`).

## 12.3 Bounds and normalized scaling (Class A/B)

`ParameterBounds` stores inclusive `[lower, upper]`. `ParameterScale` supports `LINEAR` and `LOG`; log scaling requires strictly positive bounds (`src/ahi/calibration/types.py`, lines 95–154). Let $T(\cdot)$ be $\ln(\cdot)$ for `LOG` and the identity for `LINEAR`, and let $T_l = T(\text{lower})$, $T_u = T(\text{upper})$:

$$u = \mathrm{clip}\!\left(\frac{2\,T(p) - T_l - T_u}{T_u - T_l},\; -1,\; 1\right)$$

$$p = T^{-1}\!\left(T_l + \frac{u+1}{2}(T_u - T_l)\right)$$

where $p$ is the physical parameter value, $u \in [-1,1]$ is the bounded normalized coordinate, and `clip` guards floating-point overshoot at the exact bounds.

**Illustrative example 12.1 — linear normalization.** A pipe resistance multiplier has bounds $[0.7, 1.3]$ and reference $p = 1.0$ with `LINEAR` scaling:

$$u = \frac{2(1.0) - 0.7 - 1.3}{1.3 - 0.7} = 0.0$$

At $p = 1.3$, $u = (2.6 - 2.0)/0.6 = +1$; at $p = 0.7$, $u = -1$. Round-tripping $u = +0.5$ gives $p = 0.7 + (1.5/2)(0.6) = 1.15$. `test_calibration_parameters.py::test_parameter_scaling_round_trips_and_maps_bounds` verifies this contract.

**Illustrative example 12.2 — log normalization.** With bounds $[0.5, 2.0]$ and $p = 1.0$, $\ln(0.5)=-0.693147$, $\ln(2.0)=+0.693147$, $\ln(1.0)=0$:

$$u = \frac{2(0) - (-0.693147) - 0.693147}{1.386294} = 0.0$$

so the geometric midpoint $\sqrt{0.5\times2.0}=1.0$ maps to $u=0$, while the arithmetic midpoint 1.25 would map to $u \approx 0.334$.

## 12.4 Observations, windows, and scales (Class E)

`CalibrationObservation` (`src/ahi/calibration/types.py`, lines 207–240) carries an ID, quantity, unit, measured value, declared `scale` (measurement uncertainty in the observation's own unit), optional `operating_demand_m3_s`, provenance, and additional metadata. `SUPPORTED_QUANTITIES` = `("pressure", "head", "flow", "power", "head_loss")`. `CalibrationWindow` groups observations for one scenario/time window and enforces no mismatched or duplicate observation IDs (`test_calibration_parameters.py::test_window_rejects_mismatched_or_duplicate_observations`).

`CalibrationProblem` separates `calibration_windows` from `validation_windows` and rejects duplicate IDs and split overlap (`test_calibration_parameters.py::test_problem_rejects_duplicate_ids_and_split_overlap`). `windows_from_dataset` / `problem_from_dataset` in `src/ahi/calibration/problems.py` use WP03 group splits and **exclude the `test` split** (`test_calibration_recovery.py::test_problem_from_dataset_uses_group_splits_and_excludes_test`).

## 12.5 Exercises 12 (with answers)

1. **Compute** $u$ for a `LINEAR` parameter with bounds $[0.8, 1.2]$ at $p = 0.9$.
   **Answer.** $u = (2\times0.9 - 0.8 - 1.2)/(1.2-0.8) = -0.2/0.4 = -0.5$.
2. **Why** does pump-efficiency eligibility ignore a power observation that exists only in the validation split?
   **Answer.** Eligibility is evaluated on calibration-split windows only, so a withheld observation cannot justify adding a parameter that will later be "validated" on the same evidence (`test_calibration_problems.py::test_validation_only_target_cannot_be_fitted`).
3. **What** does a `pipe_resistance_multiplier` physically mean in AHI?
   **Answer.** It is a grouped mathematical resistance proxy that simultaneously scales major and minor resistance terms for declared pipes; it is **not** evidence that any physical pipe length, diameter, or roughness changed.

---

# Chapter 13 — Sensitivity, Jacobian, SVD, and Confounding Diagnostics

**Learning objectives.** After this chapter you can compute a scaled residual and a bounded finite-difference Jacobian entry, interpret singular values, rank, condition number, and cosine confounding, and explain why identifiability is checked before *and* after fitting.

## 13.1 Scaled residuals (Class B/E)

From `src/ahi/calibration/residuals.py` (lines 3–11 and 168):

$$r_i(\theta) = \frac{y_i - \hat{y}_i(\theta)}{s_i}$$

where $y_i$ is the measured value, $\hat{y}_i(\theta)$ the simulated prediction, and $s_i > 0$ the declared measurement uncertainty in the observation's own unit. $r_i$ is **dimensionless**; a positive value means measurement exceeds simulation. Missing or invalid predictions are recorded as `None` with an explicit reason (`predicted_value_unavailable`, `forward_model_failed:<code>`, `non_finite_residual`) and are **never** replaced by zero.

Residual statistics over the $n$ valid residuals:

$$\mathrm{RMS} = \sqrt{\frac{1}{n}\sum_{i=1}^{n} r_i^{2}}, \qquad \mathrm{max\_abs} = \max_i |r_i|, \qquad \mathrm{mean} = \frac{1}{n}\sum_{i=1}^{n} r_i$$

**Illustrative example 13.1.** A pressure observation is $y = 35.00\ \mathrm{m}$ with scale $s = 0.25\ \mathrm{m}$ and prediction $\hat{y} = 34.50\ \mathrm{m}$:

$$r = \frac{35.00 - 34.50}{0.25} = +2.0$$

The measurement is 2 declared uncertainties above the simulation. If prediction is unavailable, $r$ stays `None` with a reason — it is not zero.

## 13.2 Bounded finite-difference Jacobian (Class B/D)

Parameters are perturbed in normalized coordinates $u \in [-1,1]$ with step $\Delta u = \text{sensitivity\_step}$ (default $10^{-3}$). Let $\mathbf{r}(u)$ be the vector of valid scaled residuals. `compute_sensitivity` (`src/ahi/calibration/sensitivity.py`, lines 170–441) builds the Jacobian $J \in \mathbb{R}^{n\times p}$ with rows indexed by observations and columns by parameters:

$$J_{ij} = \frac{\partial r_i}{\partial u_j} \approx
\begin{cases}
\dfrac{r_i(u_j^+) - r_i(u_j^-)}{u_j^+ - u_j^-}, & \text{central (both sides in bounds)} \\[6pt]
\dfrac{r_i(u_j^+) - r_i(\mathbf{u})}{u_j^+ - u_j}, & \text{forward (lower bound)} \\[6pt]
\dfrac{r_i(\mathbf{u}) - r_i(u_j^-)}{u_j - u_j^-}, & \text{backward (upper bound)}
\end{cases}$$

where $u_j^+ = \min(u_j+\Delta u, 1)$ and $u_j^- = \max(u_j-\Delta u, -1)$, and all other coordinates are held fixed. **Upper-bound perturbation is one-sided backward, not forward**; lower bound uses forward. A failed perturbation is recorded as `FailedPerturbation` and the column is excluded from the SVD — **never** treated as zero sensitivity (`test_calibration_sensitivity.py::test_failed_perturbation_is_not_zero_sensitivity`). Explicit Jacobian formulas appear in the technical reference's B5.2/B5.3.

`fit_parameters` supplies its own bounded finite-difference Jacobian to SciPy (`src/ahi/calibration/fitting.py`, lines 99–128) because SciPy's relative `diff_step` degenerates at normalized $u=0$, where the step falls below EPANET's output precision.

## 13.3 SVD, rank, conditioning, and confounding (Class B/D)

Let $J = V\Sigma W^{\mathsf{T}}$ be the thin singular-value decomposition computed by `np.linalg.svd(J, full_matrices=False)` (NumPy primitive, Class D; AHI diagnostics around it, Class B). With singular values $\sigma_1 \ge \cdots \ge \sigma_p \ge 0$:

$$\text{rank\_tolerance} = \max(n, p)\,\varepsilon_{\text{machine}}\,\sigma_1$$

$$\mathrm{numerical\_rank} = \#\{\sigma_k > \text{rank\_tolerance}\}, \qquad \kappa(J) = \frac{\sigma_1}{\sigma_p}$$

where $\varepsilon_{\text{machine}}$ is NumPy float64 machine epsilon and $\kappa$ is the condition number (infinite if $\sigma_p=0$). For each parameter column $\mathbf{c}_j$, the sensitivity norm is $\|\mathbf{c}_j\|_2$, and the unit column is $\hat{\mathbf{c}}_j = \mathbf{c}_j/\|\mathbf{c}_j\|_2$.

Three confounding cosines are computed (`src/ahi/calibration/sensitivity.py`, lines 374–407):

| Diagnostic | Equation | Threshold in `CalibrationConfig` |
|---|---|---|
| Parameter–parameter | $\max_{a<b} \left| \hat{\mathbf{c}}_a \cdot \hat{\mathbf{c}}_b \right|$ | `confounding_cosine_threshold = 0.95` |
| Constant sensor bias | $\left| \hat{\mathbf{c}}_j \cdot \mathbf{b} \right|$, $\mathbf{b} = (1/\sqrt{n})\mathbf{1}$ | `bias_confounding_threshold = 0.95` |
| Centered demand direction | $\left| (\hat{\mathbf{c}}_j - \overline{\hat{\mathbf{c}}_j}) \cdot \hat{\mathbf{d}} \right|$ with $\mathbf{d}$ centered operating demands, computed when demand exists for every active row | `demand_confounding_threshold = 0.95` |

**Illustrative example 13.2 — a well-posed Jacobian.** Suppose 3 observations and 2 parameters give

$$J = \begin{bmatrix} -1 & 0 \\ -1 & 0 \\ 0 & -2 \end{bmatrix}$$

Then $\sigma = [2,\ \sqrt{2} \approx 1.4142]$, numerical rank 2, $\kappa = 2/\sqrt{2} = \sqrt{2} \approx 1.4142 \le 10^6$, $\sigma_{\min} \approx 1.4142 \ge 10^{-3}$, column norms $\sqrt{2}$ and $2$, unit columns $\hat{\mathbf{c}}_1 = (-1/\sqrt{2}, -1/\sqrt{2}, 0)$ and $\hat{\mathbf{c}}_2 = (0,0,-1)$. Their cosine is $0$; with $\mathbf{b} = (1,1,1)/\sqrt{3}$, bias cosines are $2/\sqrt{6} \approx 0.8165$ and $1/\sqrt{3} \approx 0.5774$, both below 0.95. This problem passes the identifiability gates. (The hand matrix `[[-3,0],[0,-4]]` with singular values `[4,3]` is the verified SVD fixture in `test_calibration_sensitivity.py::test_jacobian_matches_hand_computed_matrix`; the $3\times2$ matrix above is a separate illustrative example.)

**Illustrative example 13.3 — a confounded Jacobian.** If $J = [-\mathbf{1}, -\mathbf{1}]$ (two identical columns of $-1$ across 3 rows), $\sigma = [2.4495,\ 0]$, numerical rank 1 < 2, $\sigma_{\min}=0 < 10^{-3}$, parameter–parameter cosine $=1 \ge 0.95$, and bias cosine $=1 \ge 0.95$. `assess_identifiability` blocks fitting with `RANK_DEFICIENT`, `INSUFFICIENT_SENSITIVITY`, `CONFOUNDED_PARAMETERS`, and `CONFOUNDED_WITH_SENSOR_BIAS` — **no parameter is estimated**.

## 13.4 Identifiability gates (Class E)

`assess_identifiability` (`src/ahi/calibration/identifiability.py`, lines 62–127) collects rejection reasons from `CalibrationConfig` defaults:

| Gate | Default threshold | Rejection reason |
|---|---|---|
| Eligible parameters | $\ge 1$ | `NO_ELIGIBLE_PARAMETERS` |
| Baseline forward run | succeeds | `SOLVER_FAILED` |
| Observation count | $\ge \max(p,\ 2p)$ (`min_observations_per_parameter = 2`) | `INSUFFICIENT_OBSERVATIONS` |
| Perturbations | none failed | `FAILED_PERTURBATION` |
| Numerical rank | $= p$ | `RANK_DEFICIENT` |
| Minimum singular value | $\ge 10^{-3}$ | `INSUFFICIENT_SENSITIVITY` |
| Condition number | $\le 10^{6}$ | `POOR_CONDITIONING` |
| Parameter sensitivity norm | $\ge 10^{-6}$ each | `INSUFFICIENT_SENSITIVITY` |
| Parameter pair cosine | $< 0.95$ | `CONFOUNDED_PARAMETERS` |
| Bias cosine | $< 0.95$ | `CONFOUNDED_WITH_SENSOR_BIAS` |
| Demand cosine | $< 0.95$ | `CONFOUNDED_WITH_DEMAND` |

Identifiability is assessed **twice**: at reference values before fitting, and again at the fitted estimate (`compute_sensitivity(..., center_values=values)`). A post-fit degradation blocks acceptance (`test_calibration_recovery.py::test_identifiability_degrades_at_the_fitted_point`, `test_calibration_sensitivity.py::test_identifiability_degrades_at_the_fitted_point`).

## 13.5 Exercises 13 (with answers)

1. **Compute** $r_i$ for a flow observation $y=0.0304\ \mathrm{m^3/s}$, $\hat{y}=0.0300\ \mathrm{m^3/s}$, $s=4\times10^{-4}\ \mathrm{m^3/s}$.
   **Answer.** $r = (0.0304-0.0300)/4\times10^{-4} = +1.0$ (dimensionless).
2. **A parameter** is at the upper bound $u_j = +1$ with $\Delta u = 10^{-3}$. Write the one-sided finite-difference formula.
   **Answer.** $u_j^+ = 1$, so forward perturbation is impossible; use the backward difference $J_{ij} = [r_i(\mathbf{u}) - r_i(u_j^-)]/(u_j - u_j^-)$ with $u_j^- = 0.999$, denominator $0.001$.
3. **Why** is a failed solver perturbation not set to zero sensitivity?
   **Answer.** Zero would falsely suggest the parameter has no effect while silently hiding a solver failure. AHI records `FailedPerturbation`, excludes the column from the SVD, and raises `FAILED_PERTURBATION` (`test_calibration_sensitivity.py::test_failed_perturbation_is_not_zero_sensitivity`).

---

# Chapter 14 — Bounded Robust Fitting and Withheld-Window Validation

**Learning objective.** After this chapter you can describe the bounded robust optimizer AHI calls, the conditions that abort a fit, the validation metrics and thresholds, and the difference between an optimizer's success flag and an accepted calibration.

## 14.1 Bounded robust least squares (Class B/D)

`fit_parameters` (`src/ahi/calibration/fitting.py`, lines 51–195) calls:

$$\min_{\mathbf{u}\in[-1,1]^{p}} \sum_{i=1}^{n} \rho\!\left(\frac{r_i(\mathbf{u})}{f_{\text{scale}}}\right)$$

where $\rho$ is a robust loss (default `soft_l1`), $f_{\text{scale}}$ is `f_scale = 1.0`, and $\mathbf{u}$ is bounded normalized coordinates. `scipy.optimize.least_squares(..., method="trf", jac=explicit_bounded_jacobian, bounds=(-1, +1))` supplies the trust-region reflective step machinery (Class D); AHI supplies residuals and the explicit bounded Jacobian (Class B). Defaults in `CalibrationConfig` (`src/ahi/calibration/types.py`, lines 371–397): `loss="soft_l1"`, `f_scale=1.0`, `optimizer_diff_step=1e-3`, `max_nfev=200`, `ftol=xtol=gtol=1e-8`, `bound_tolerance=1e-6`.

**Abort semantics (Class E).** If any forward-model evaluation or residual construction fails during fitting, `fit_parameters` raises `ForwardModelError`, catches it, and returns `success=False` with no fabricated estimate (`test_calibration_fitting.py::test_failed_forward_aborts_fit_without_fabricated_estimate`, `test_unavailable_prediction_aborts_fit`). `max_nfev` exhaustion is reported explicitly (`test_max_nfev_exhaustion_is_reported`), and optimization is deterministic (`test_fit_is_deterministic`).

## 14.2 Withheld-window validation (Class B/E)

`evaluate_validation` (`src/ahi/calibration/validation.py`) evaluates the fitted parameters on **both** calibration and disjoint validation windows, using `build_residuals` on each. No validation observation ever influences fitting (`test_calibration_recovery.py::test_validation_observations_do_not_influence_fitting`). Acceptance requires:

| Gate | Default | Failure reason |
|---|---|---|
| Validation windows exist and produce valid residuals | $\ge 1$ valid residual | `NO_VALIDATION_DATA` / `VALIDATION_FAILED` |
| Validation scaled RMS | $\le 3.0$ (`max_scaled_rms_residual`) | `RESIDUAL_TOO_LARGE` or `VALIDATION_FAILED` |
| Validation / calibration RMS ratio | $\le 2.0$ (`validation_rms_ratio`) when validation RMS $> 0$ (`validation_ratio_floor = 0.0`) | `VALIDATION_FAILED` |
| No bound-active parameter | `bound_tolerance = 1e-6` | `BOUND_ACTIVE` |
| Post-fit identifiability passes | same gates as Chapter 13, at fitted values | `INSUFFICIENT_EVIDENCE` statuses |
| Optional true parameter recovery | relative error $\le 0.05$ (`parameter_recovery_rtol`) | `PARAMETER_NOT_RECOVERED` |

**Illustrative example 14.1 — reading the RMS ratio.** If calibration scaled RMS is $0.80$ and withheld validation scaled RMS is $1.32$, the ratio is $1.32/0.80 = 1.65 \le 2.0$ and validation RMS $1.32 \le 3.0$; those two gates pass. If validation RMS were $2.80$ with the same calibration RMS, ratio $3.50 > 2.0$ would fail with `VALIDATION_FAILED` even though absolute RMS $2.80 \le 3.0$. Both an absolute and a relative generalization check are therefore enforced.

## 14.3 From optimizer flag to result status (Class E)

`calibrate` (`src/ahi/calibration/calibrate.py`, lines 145–333) runs: reference baseline → sensitivity → pre-fit identifiability → bounded fit → post-fit sensitivity/identifiability → bound-active check → validation → status. Its `CalibrationStatus` enum has `ACCEPTED`, `REJECTED`, `INSUFFICIENT_EVIDENCE`, `FAILED`:

- `INSUFFICIENT_EVIDENCE` wins when no eligible parameters, pre-fit identifiability blocked, post-fit identifiability degraded, or no valid withheld validation data.
- `REJECTED` when fit is optimizer-successful but bound-active, residual too large, or validation fails.
- `ACCEPTED` only when identifiability, residual, and withheld-validation criteria all pass.
- `FAILED` when the baseline forward evaluation or the optimizer fails.

**An optimizer returning `success=True` alone never implies acceptance** (`test_calibration_fitting.py::test_bound_active_solution_is_detected`, `test_calibration_recovery.py::test_bound_driven_solution_is_rejected`, `test_pressure_bias_shifts_estimate_and_is_rejected`).

## 14.4 Exercises 14 (with answers)

1. **Explain** why AHI supplies an explicit bounded Jacobian to SciPy instead of using SciPy's default numerical difference.
   **Answer.** SciPy's `diff_step` is relative to $x$ and degenerates at normalized $u=0$, where the perturbation falls below EPANET's output precision; AHI uses its own bounded central/one-sided difference with `optimizer_diff_step = 1e-3` (`fitting.py`, lines 99–104).
2. **A fit** has validation scaled RMS $2.5$ ($\le 3.0$) and calibration scaled RMS $0.5$, so the ratio is $5.0 > 2.0$. What status and reason?
   **Answer.** The validation gate fails, producing `VALIDATION_FAILED` and a `REJECTED` status (assuming identifiability and bound gates passed).
3. **Why** must validation windows be disjoint from calibration windows?
   **Answer.** Otherwise the "withheld" metric would re-use fitting evidence and could not detect overfitting or unmodelled bias; `CalibrationProblem` rejects split overlap and `evaluate_validation` never feeds validation residuals to the optimizer.

---

# Chapter 15 — WP04 Status, Rejection Reasons, and the Acceptance Conflict

**Learning objectives.** After this chapter you can list every `RejectionReason`, defend the conservative WP04 status wording, identify the known documentation inconsistencies in this repository, and explain why a reviewer must reconcile source/tests against prose.

## 15.1 The two conflicting status statements

This is a real repository discrepancy that every engineer working on AHI must know about:

| Source | Statement |
|---|---|
| `docs/ahi-engineering-readme.md` (lines 11–13) | "Stage 4 / WP04: ... It is implemented but not accepted pending independent review." |
| `docs/stage-4-wp04-calibration.md` (lines 3–4) | "**Status: ACCEPTED WITH LIMITATIONS.** WP04 was independently reviewed and is frozen with the limitations recorded in this document." |

**Conservative resolution used in this guide and in the technical reference:** report WP04 as **implemented and tested, but not accepted pending independent review**, while explicitly noting that `docs/stage-4-wp04-calibration.md` calls it "ACCEPTED WITH LIMITATIONS". Do not silently pick one and hide the other; report the conflict to whoever owns the review record. This is an unresolved documentation discrepancy, not something this documentation task can decide.

## 15.2 Complete rejection-reason vocabulary (`RejectionReason`)

From `src/ahi/calibration/types.py` (lines 45–65), all 18 reasons:

| Reason | Category | Meaning |
|---|---|---|
| `NO_ELIGIBLE_PARAMETERS` | Evidence | No parameter has supporting observations |
| `PARAMETER_INELIGIBLE` | Evidence | A declared parameter failed eligibility checks |
| `INSUFFICIENT_OBSERVATIONS` | Evidence | Fewer observations than `min_observations_per_parameter × p` |
| `INVALID_OBSERVATION` | Fit | Missing/invalid residual or invalid observation |
| `INSUFFICIENT_SENSITIVITY` | Evidence | Small singular value or parameter sensitivity norm |
| `RANK_DEFICIENT` | Evidence | Numerical rank below parameter count |
| `POOR_CONDITIONING` | Evidence | Condition number above `max_condition_number` |
| `CONFOUNDED_PARAMETERS` | Evidence | Parameter columns too aligned |
| `CONFOUNDED_WITH_SENSOR_BIAS` | Evidence | Parameter aligned with constant bias direction |
| `CONFOUNDED_WITH_DEMAND` | Evidence | Parameter aligned with centered demand direction |
| `FAILED_PERTURBATION` | Evidence | A sensitivity forward evaluation failed |
| `SOLVER_FAILED` | Execution | Baseline forward EPANET run failed |
| `OPTIMIZER_FAILED` | Execution | Bounded robust least squares did not succeed |
| `RESIDUAL_TOO_LARGE` | Fit | Scaled RMS above `max_scaled_rms_residual` |
| `BOUND_ACTIVE` | Fit | Estimate landed on a bound |
| `VALIDATION_FAILED` | Validation | Withheld validation metrics failed |
| `PARAMETER_NOT_RECOVERED` | Validation | Recovery error above `parameter_recovery_rtol` (when true values supplied) |
| `NO_VALIDATION_DATA` | Evidence | No valid withheld validation windows |

`CalibrationResult` enforces invariant checks on status vs reasons (`test_calibration_parameters.py::test_result_contract_rejects_inconsistent_status`).

## 15.3 Known documentation inconsistencies to report, not hide

| File | Issue | Authority / conservative statement |
|---|---|---|
| `docs/solver-and-validation.md` | Stale line `pytest: 80 passed` | Fresh verified full suite is `228 passed in 67.09s`; the 80-count is historical |
| `docs/stage-4-wp04-calibration.md` vs `docs/ahi-engineering-readme.md` | WP04 "ACCEPTED WITH LIMITATIONS" vs "not accepted pending independent review" | Report both; use conservative "not accepted pending independent review" unless a review record is produced |
| `docs/stage-5-wp05-reconciliation.md` (lines 210–211) | Claims "No Git repository/history or dependency lockfile exists" | This checkout **is** a Git repository; treat that limitation statement as stale and verify toolchain versions from the actual environment |
| Root `README.md` | Generic legacy onboarding text | Non-authoritative for AHI status; use `docs/ahi-engineering-readme.md`, stage docs, source and tests |

None of these inconsistencies was silently patched by this documentation-only task; they are surfaced here and in the companion technical reference.

## 15.4 Exercises 15 (with answers)

1. **What** is the safest one-sentence status statement for WP04 in a customer memo?
   **Answer.** "WP04 is implemented and tested with identifiability-gated bounded calibration, and is conservatively reported as not accepted pending independent review; `docs/stage-4-wp04-calibration.md` records an 'ACCEPTED WITH LIMITATIONS' wording that conflicts with the consolidated README, so the discrepancy is flagged for the review owner."
2. **Which** rejection reason applies when a parameter estimate sits at $u = +1$?
   **Answer.** `BOUND_ACTIVE` (detected via `bound_active_ids` with `bound_tolerance = 1e-6` and SciPy's `active_mask`).
3. **Why** should a stale test count (`80 passed`) not be quoted as current evidence?
   **Answer.** It does not describe the current suite; repeating it would understate verification and misrepresent the current state. The fresh verified result is `228 passed in 67.09s`, and commands to reproduce it are in Chapter 20.

---

# Chapter 16 — Sparse Observation Policies: Event Time, Freshness, Quality

**Learning objectives.** After this chapter you can apply WP05's observation policy order, distinguish event time from arrival time, compute freshness age, and map each quality label to its explicit `ReconciliationStatus`.

## 16.1 What WP05 solves

WP05 reconciles incomplete, noisy, delayed, and unreliable observations against the frozen Stage 2 model. It answers: which quantities are measured, which are model-supported, which remain unknown, which observations are stale/late/invalid/missing/conflicting, whether parameters are observable, whether the reconciled state is physically consistent, and **when to abstain** (`docs/stage-5-wp05-reconciliation.md`, sections 1–2). It is a scientific reconciliation capability, not an operational control system.

```mermaid
flowchart TD
    S["SparseObservation records<br/>event_timestamp, arrival_timestamp, quality, unit, source"]
    Q{"quality == good?"}
    NA["UNAVAILABLE<br/>quality_missing / masked / outage / unavailable"]
    EV{"event and arrival within as_of?"}
    LA["LATE<br/>event_after_as_of / arrival_after_as_of"]
    AG{"age <= max_age_s?"}
    ST["STALE<br/>observation_too_old"]
    UN{"supported unit, source, applicable element?"}
    IN["INVALID<br/>unsupported_unit / missing_source / element_not_applicable"]
    ID["Physical identity grouping<br/>then conflict and duplicate resolution"]
    USE["Usable observations -> WP04 problem"]
    S --> Q
    Q -->|"no"| NA
    Q -->|"yes"| EV
    EV -->|"no"| LA
    EV -->|"yes"| AG
    AG -->|"no"| ST
    AG -->|"yes"| UN
    UN -->|"no"| IN
    UN -->|"yes"| ID --> USE
```

The policy implementation is `assess_observations` in `src/ahi/reconciliation/observations.py` (lines 82–218); `from_observation_record` (lines 31–51) converts a frozen WP03 `ObservationRecord` into a `SparseObservation` without changing it (`test_reconciliation_contracts.py::test_conversion_preserves_the_source_record`).

## 16.2 Event time versus arrival time (Class E)

- **Event time** describes the physical state the sensor was observing.
- **Arrival time** describes when the data became available.
- Neither replaces the other (`src/ahi/reconciliation/observations.py`, lines 1–6).

`_as_of` (lines 72–79) defaults to the latest event time across the supplied observations unless `FreshnessPolicy.as_of` is set. An observation is `LATE` if its `event_timestamp > as_of` (`event_after_as_of`) or, when `require_arrival_before_as_of` is enabled, if `arrival_timestamp > as_of` (`arrival_after_as_of`). A late arrival never enters an earlier state (`test_reconciliation_contracts.py::test_arrival_time_does_not_replace_event_time`, `test_event_after_decision_time_is_late`; `test_reconciliation_end_to_end.py::test_delayed_arrivals_cannot_enter_an_earlier_state`).

## 16.3 Freshness and quality mapping (Class E)

Freshness age:

$$\text{age\_s} = \bigl(t_{\mathrm{as\_of}} - t_{\mathrm{event}}\bigr)_{\text{seconds}}$$

An observation with $\text{age\_s} > \text{max\_age\_s}$ (default $3600.0\ \mathrm{s}$) is `STALE` with reason `observation_too_old` and excluded from use (`FreshnessPolicy`, `src/ahi/reconciliation/types.py`, lines 56–75).

| Source `quality` | `ReconciliationStatus` | Reason |
|---|---|---|
| `missing`, `masked`, `outage`, `unavailable` | `UNAVAILABLE` | `quality_missing`, `quality_masked`, `quality_outage`, `quality_unavailable` |
| `good` but `value is None` | `UNAVAILABLE` | `missing_value` |
| Unknown quality string | `INVALID` | `quality_<value>` |

Values are **never** replaced by zero (`test_reconciliation_contracts.py::test_missing_masked_and_outage_quality_is_preserved`).

## 16.4 Additional validity gates (Class E)

After the time and quality checks:

1. **Unit:** `observation.unit in SUPPORTED_UNITS[observation.quantity]`, else `INVALID` with `unsupported_unit:<unit>`.
2. **Source:** `observation.source` must be non-empty, else `INVALID` with `missing_source`.
3. **Applicability:** `element_id` must exist among the window network's elements of matching `element_type`, else `INVALID` with `element_not_applicable`.

`assess_observations` is deterministic (`test_reconciliation_contracts.py::test_policy_assessment_is_deterministic`).

**Illustrative example 16.1 — applying the policy order.** Suppose `as_of = 12:00:00`, `max_age_s = 3600`, and `require_arrival_before_as_of = True`:

| Observation | Event | Arrival | Quality | Outcome |
|---|---|---|---|---|
| A | 11:50 | 11:51 | `good` | `VALID`, age 600 s ≤ 3600 s |
| B | 11:50 | 12:05 | `good` | `LATE` (`arrival_after_as_of`); late arrival cannot enter the 12:00 state |
| C | 10:00 | 10:01 | `good` | `STALE` (`observation_too_old`), age 7200 s > 3600 s |
| D | 11:55 | 11:56 | `masked` | `UNAVAILABLE` (`quality_masked`) |

## 16.5 Exercises 16 (with answers)

1. **Why** is an observation with `event_timestamp <= as_of` but `arrival_timestamp > as_of` not usable when `require_arrival_before_as_of` is enabled?
   **Answer.** The physical event is not in the future, but the data was not available at the decision time; admitting it would retroactively change a state using information that did not yet exist. AHI labels it `LATE` with `arrival_after_as_of`.
2. **What** happens to a `masked` observation that has a numeric `value` field?
   **Answer.** Quality is checked first: it becomes `UNAVAILABLE` with `quality_masked` and is excluded; the value is never used or defaulted to zero.
3. **Compute** the age for `as_of = 12:00:00` and `event = 11:30:00`, and state the outcome for `max_age_s = 1800`.
   **Answer.** Age $= 1800\ \mathrm{s}$; since $1800 \le 1800$, it is not stale (it passes the age gate, subject to other checks).

---

# Chapter 17 — Physical Identity, Duplicates, Conflicts, and Unit Discipline

**Learning objectives.** After this chapter you can write the WP05 physical identity key, distinguish duplicates from independent agreeing sensors, compute the conflict tolerance, and explain deterministic resolution under input reordering.

## 17.1 Physical identity key (Class E)

From `key(observation)` in `src/ahi/reconciliation/observations.py` (lines 157–173), two observations refer to the same physical measurement **iff** these seven fields match:

$$\mathrm{ID}_{\mathrm{phys}} = (\text{scenario\_id},\ \text{configuration\_id},\ \text{event\_timestamp},\ \text{element\_type},\ \text{element\_id},\ \text{quantity},\ \text{unit})$$

`sensor_id` is deliberately **not** in this key. `configuration_id` separates parallel/alternative configurations even if timestamps and element IDs coincide; `unit` separates different measurement conventions even if numeric values coincide (`test_reconciliation_contracts.py::test_same_sensor_different_configurations_are_not_duplicates`, `test_unit_is_part_of_physical_identity`).

## 17.2 Duplicate and conflict resolution (Class E)

Only *usable* observations are grouped by $\mathrm{ID}_{\mathrm{phys}}$. Within a group, sort by `observation_id` (lexicographically first is deterministic), then:

$$\tau = \text{conflict\_tolerance\_sigma}\times\max_{k\in G}\sigma_k$$

with default `conflict_tolerance_sigma = 3.0` (`ConflictPolicy`, `src/ahi/reconciliation/types.py`, lines 77–94). If at least two numeric values exist and $\max(G) - \min(G) > \max(\tau, 10^{-12})$, **every member** of the group is `CONFLICTING` with reason `conflicting_measurements` and `conflicting_with` listing the other IDs. Otherwise, observations are grouped by `sensor_id`, the lexicographically first ID in each sensor group is the keeper, and further repeats from the **same sensor** are `DUPLICATE` with `duplicate_of = keeper`.

**Crucial distinction:** independent sensors that agree (or differ within $\tau$) are **never deduplicated** merely because their values agree (`test_reconciliation_contracts.py::test_different_sensors_with_identical_values_are_both_valid`, `test_different_sensors_within_tolerance_are_both_valid`). Reversed input order preserves the same keeper and conflict set (`test_reversed_input_order_keeps_deterministic_resolution`).

```mermaid
flowchart TD
    G["Group usable observations by 7-field physical identity"]
    RNG{"max(value) - min(value) > 3 sigma_max?"}
    CF["All members CONFLICTING<br/>conflicting_with lists all others"]
    BS["Sub-group by sensor_id<br/>sort by observation_id"]
    KP["Keep first ID per sensor<br/>remaining same-sensor repeats DUPLICATE"]
    KEEP["All keepers + independent agreeing sensors remain VALID"]
    G --> RNG
    RNG -->|"yes"| CF
    RNG -->|"no"| BS --> KP --> KEEP
```

**Illustrative example 17.1 — duplicates vs independent agreement vs conflict.** Assume $\sigma = 0.25\ \mathrm{m}$ for all sensors, so $\tau = 3.0\times0.25 = 0.75\ \mathrm{m}$, and all observations share the same 7-field physical identity:

| Case | Values (IDs) | Outcome |
|---|---|---|
| Same sensor repeats | `O1=35.10`, `O2=35.10` (both `S1`) | `O1` VALID; `O2` `DUPLICATE` (`duplicate_of=O1`) |
| Two independent sensors agree | `O1=35.10` (`S1`), `O3=35.10` (`S2`) | Both VALID; agreement is not duplication |
| Two independent sensors within tolerance | `O1=35.10`, `O3=35.60` | Difference $0.50 \le 0.75$ → both VALID |
| Two independent sensors conflict | `O1=35.10`, `O3=36.20` | Difference $1.10 > 0.75$ → both `CONFLICTING` |

**Illustrative example 17.2 — why configuration and unit are in the key.** `O1` at `pressure` / `m` / value `35.0` and `O2` at `pressure` / `kPa` / value `35.0` differ in `unit`, so they are different physical identities, not duplicates or conflicts. At present the policy accepts only `m`, `m3/s`, `W`, so the unit branch of the key is latent but protected by regression tests (`docs/stage-5-wp05-reconciliation.md`, section 9).

## 17.3 Exercises 17 (with answers)

1. **List** the seven fields of WP05's physical identity key.
   **Answer.** `scenario_id`, `configuration_id`, `event_timestamp`, `element_type`, `element_id`, `quantity`, `unit`.
2. **Two sensors** `S1` and `S2` report values differing by $0.4\ \mathrm{m}$ with $\sigma_1=0.25\ \mathrm{m}$ and $\sigma_2=0.20\ \mathrm{m}$. What is $\tau$ and what is the outcome?
   **Answer.** $\tau = 3.0\times\max(0.25,0.20)=0.75\ \mathrm{m}$; $0.4 \le 0.75$, so both remain VALID (independent sensors are not deduplicated).
3. **Why** does a conflict exclude *every* member of the group rather than keeping the majority?
   **Answer.** There is no policy basis for declaring one of two disagreeing sensors correct; excluding all members preserves honesty and prevents an arbitrary pick from biasing reconciliation (`docs/stage-5-wp05-reconciliation.md`, section 3).

---

# Chapter 18 — Observability-Gated Reconciliation and Abstention

**Learning objectives.** After this chapter you can trace the ten-step WP05 reconciliation pipeline, explain why missing-observation percentage is never an observability metric, interpret every `ReconciliationStatus`, and describe when WP05 abstains rather than estimating.

## 18.1 Ten-step pipeline (Class B/E)

```mermaid
flowchart TD
    P1["1. Apply observation policies<br/>chapter 16-17"]
    P2["2. Build WP04 calibration problem<br/>usable observations only"]
    P3["3. Pre-fit observability / confounding<br/>reuse WP04 sensitivity + SVD"]
    P4["4. Bounded robust fit soft_l1<br/>if identifiable"]
    P5["5. Reject bound-active or excessive scaled RMS"]
    P6["6. Recompute identifiability at fitted values"]
    P7["7. Run Stage 2 solver at reconciled parameters"]
    P8["8. Classify observed as MEASURED / PHYSICALLY_INCONSISTENT,<br/>unobserved supported as ESTIMATED; preserve UNAVAILABLE etc."]
    P9["9. Independent physical consistency checks"]
    P10["10. Evaluate withheld observations independently"]
    OUT["RECONCILED or explicit abstention with structured reasons"]
    P1 --> P2 --> P3
    P3 -->|"blocked"| OUT
    P3 -->|"valid"| P4 --> P5 --> P6
    P5 -->|"rejected"| OUT
    P6 -->|"degraded"| OUT
    P6 -->|"valid"| P7
    P7 -->|"solver failed"| OUT
    P7 --> P8 --> P9 --> P10 --> OUT
```

`reconcile` (`src/ahi/reconciliation/reconcile.py`) and `reconcile_from_dataset` (lines 854–878) orchestrate this pipeline. `reconcile_from_dataset` is the authoritative dataset path: it builds train windows from `SplitName.TRAIN` and validation windows from `SplitName.VALIDATION`, so the test split is never used. `assess_observability` and `assess_post_fit_identifiability` (`src/ahi/reconciliation/observability.py`) **reuse WP04's** `compute_sensitivity` and `assess_identifiability`; there is no second sensitivity implementation and no second hydraulic solver.

**Critical rule:** missing-observation percentage is **never** used as an observability metric. Observability is judged from the Jacobian's rank, conditioning, sensitivity norms, and confounding cosines (`src/ahi/reconciliation/observability.py`, lines 1–6; `docs/stage-5-wp05-reconciliation.md`, section 4). Sparse pressure-only or sparse flow-only observations can be perfectly valid yet insufficient to force a parameter (`test_reconciliation_end_to_end.py::test_sparse_pressure_observations_do_not_force_parameters`, `test_sparse_flow_observations_do_not_force_parameters`).

## 18.2 Observability status mapping (Class E)

`_assessment` in `src/ahi/reconciliation/observability.py` (lines 60–93) maps WP04 `RejectionReason`s to WP05 statuses:

| Condition | `ReconciliationStatus` |
|---|---|
| `identifiability.is_identifiable` | `VALID` (observability stage) |
| Any `SOLVER_FAILED` reason | `FAILED` |
| Any of `NO_ELIGIBLE_PARAMETERS`, `PARAMETER_INELIGIBLE`, `INSUFFICIENT_OBSERVATIONS`, `FAILED_PERTURBATION` | `INSUFFICIENT_EVIDENCE` |
| Other identifiability failures (rank, conditioning, confounding) | `NON_IDENTIFIABLE` |

## 18.3 The full status vocabulary and quantity classification

`ReconciliationStatus` (`src/ahi/reconciliation/types.py`, lines 36–54) has 14 values: `RECONCILED`, `VALID`, `MEASURED`, `ESTIMATED`, `STALE`, `LATE`, `UNAVAILABLE`, `INVALID`, `DUPLICATE`, `CONFLICTING`, `INSUFFICIENT_EVIDENCE`, `NON_IDENTIFIABLE`, `PHYSICALLY_INCONSISTENT`, `FAILED`.

Each `ReconciledQuantity` (`src/ahi/reconciliation/types.py`, lines 207–254) carries its value, unit, status, source observation IDs, method, quality, freshness, applicability, and abstention reason. Classification rules (`reconcile.py`, lines 754–794):

- **Observed supported quantity:** `MEASURED` if its residual against the reconciled state is within `max_observation_residual` (default 5.0), otherwise `PHYSICALLY_INCONSISTENT`; if it came through a non-usable policy status, that status is preserved (`UNAVAILABLE`, `STALE`, `LATE`, `INVALID`, `DUPLICATE`, `CONFLICTING`).
- **Unobserved model-supported quantity:** `ESTIMATED`, with the IDs of the usable source observations recorded as provenance.
- **Rejected result:** fitted parameter values may be retained as **diagnostic evidence only**, never as accepted parameter estimates (`docs/stage-5-wp05-reconciliation.md`, section 7).

`RECONCILED` requires at least one valid withheld validation observation that passed: missing/invalid withheld data yields `INSUFFICIENT_EVIDENCE`, and failed withheld validation yields `PHYSICALLY_INCONSISTENT` (`reconcile.py`, lines 807–831; `test_reconciliation_end_to_end.py::test_missing_withheld_validation_is_not_reconciled`, `test_failed_withheld_validation_is_not_reconciled`).

## 18.4 Explicit abstention paths (Class E)

| Trigger | Status | Abstention reason |
|---|---|---|
| No eligible parameter or insufficient observations | `INSUFFICIENT_EVIDENCE` | e.g. `NO_ELIGIBLE_PARAMETERS`, `INSUFFICIENT_OBSERVATIONS` |
| Rank/conditioning/confounding failure | `NON_IDENTIFIABLE` | exact WP04 reasons |
| Solver failure | `FAILED` | `SOLVER_FAILED` |
| Optimizer failure | `FAILED` | `OPTIMIZER_FAILED` |
| Estimate at a bound | `INSUFFICIENT_EVIDENCE` | `BOUND_ACTIVE` |
| Post-fit identifiability degradation | `INSUFFICIENT_EVIDENCE` or `NON_IDENTIFIABLE` | post-fit WP04 reasons |
| Scaled RMS above limit or failed consistency check | `PHYSICALLY_INCONSISTENT` | `RESIDUAL_TOO_LARGE` or `VALIDATION_FAILED` |
| No valid withheld validation | `INSUFFICIENT_EVIDENCE` | `NO_VALIDATION_DATA` |

`ReconciliationResult` enforces that every non-reconciled result carries at least one structured reason (`test_reconciliation_contracts.py::test_result_contract_requires_reasons_and_validation`).

**Known limitations to state honestly** (`docs/stage-5-wp05-reconciliation.md`, section 9):

- Only two parameter groups; **sensor bias is not estimated**. A 1 m pressure bias can be absorbed without a bias parameter (`test_reconciliation_end_to_end.py::test_constant_pressure_bias_is_not_estimated`); `RECONCILED` does **not** prove sensor-bias absence.
- No uncertainty intervals are reported because none are calibrated or validated.
- Direct `reconcile` calls rely on the caller to provide truly withheld validation windows; `test_split_used=false` in metadata is hardcoded and is **not** proof of split isolation (`test_reconciliation_end_to_end.py::test_dataset_reconciliation_excludes_the_test_split` covers the authoritative dataset path).
- Steady-state DDA only; no temporal state estimation; no field validation.

## 18.5 Exercises 18 (with answers)

1. **Why** is a high missing-data percentage not an observability metric?
   **Answer.** Observability depends on whether the Jacobian columns of available observations can be distinguished (rank, singular values, confounding), not on a raw count of missing rows. Sparse observations can still be identifiable for a simple parameterization, or dense observations can be rank-deficient if all sensors move together (`test_reconciliation_end_to_end.py::test_two_parameters_on_one_observation_are_confounded`).
2. **What** is the difference between `ESTIMATED` and `MEASURED` in `ReconciledQuantity`?
   **Answer.** `MEASURED` refers to a quantity with a usable observation whose residual against the reconciled state is within tolerance; `ESTIMATED` is a model-supported quantity with no matching usable observation, derived from the reconciled state and attributed to the usable source observation IDs.
3. **Can** `RECONCILED` be reported with no valid withheld validation observations?
   **Answer.** No. `NO_VALIDATION_DATA` forces `INSUFFICIENT_EVIDENCE` (`test_reconciliation_end_to_end.py::test_missing_withheld_validation_is_not_reconciled`).

---

# Chapter 19 — Independent Consistency Checks and Withheld Evaluation

**Learning objectives.** After this chapter you can list all WP05 physical consistency checks with their equations and tolerances, explain why they are independent of solver convergence, and interpret `ValidationSummary.excluded_count`.

## 19.1 Why independent checks are needed

Solver convergence is not proof of physical consistency. `check_physical_consistency` (`src/ahi/reconciliation/consistency.py`, lines 40–166) recomputes relationships from AHI-owned `SimulationResult` fields and the `Network`, producing `ConsistencyCheck` records with `passed`, `residual`, `tolerance`, `unit`, and `message`. Defaults: `head_tolerance_m = 1e-6`, `flow_tolerance_m3_s = 1e-6` (`ReconciliationConfig`, `src/ahi/reconciliation/types.py`, lines 97–113).

```mermaid
flowchart TD
    RES["Reconciled Stage 2 SimulationResult + Network"]
    C1["pump_head_gain_vs_terminal_heads<br/>H_gain - (H_disch - H_suct) = 0, tol 1e-6 m"]
    C2["pump_hydraulic_power_vs_rho_g_q_h<br/>P_h - rho g Q H_gain = 0, tol max(1e-6, 1e-9 abs(P_h)) W"]
    C3["pump_electrical_boundary<br/>motor and VFD drive present"]
    C4["pipe_head_loss_vs_node_heads<br/>h_L - (H_start - H_end) = 0, tol 1e-6 m"]
    C5["junction_pressure_vs_head_minus_elevation<br/>p_m - (H - z) = 0, tol 1e-6 m"]
    C6["continuity_pump_flow_vs_demand<br/>sum Q_pump - sum Q_demand = 0, tol 1e-6 m3/s"]
    C7["continuity_reservoir_outflow_vs_pump_flow<br/>sum Q_res_out - sum Q_pump = 0, tol 1e-6 m3/s"]
    C8["pump_operating_envelope<br/>no pump_outside_envelope violation"]
    RES --> C1
    RES --> C2
    RES --> C3
    RES --> C4
    RES --> C5
    RES --> C6
    RES --> C7
    RES --> C8
    C1 --> FAIL["Any failed check blocks RECONCILED"]
    C2 --> FAIL
    C3 --> FAIL
    C4 --> FAIL
    C5 --> FAIL
    C6 --> FAIL
    C7 --> FAIL
    C8 --> FAIL
```

## 19.2 The equations (Class A/B/E)

For each pump $k$, pipe $e$, and junction $j$:

$$c_{k,\mathrm{head}} = H_{\mathrm{gain},k} - \left(H_{\mathrm{disch},k} - H_{\mathrm{suct},k}\right), \quad |c| \le 10^{-6}\ \mathrm{m}$$

$$c_{k,\mathrm{power}} = P_{h,k} - \rho\,g\,Q_k H_{\mathrm{gain},k}, \quad |c| \le \max\!\left(10^{-6},\,10^{-9}|P_{h,k}|\right)\ \mathrm{W}$$

$$c_{e,\mathrm{pipe}} = h_{L,e} - (H_{\mathrm{start},e} - H_{\mathrm{end},e}), \quad |c| \le 10^{-6}\ \mathrm{m}$$

$$c_{j,\mathrm{press}} = \frac{p_j}{\rho g} - (H_j - z_j), \quad |c| \le 10^{-6}\ \mathrm{m}$$

$$c_{\mathrm{cont},1} = \sum_k Q_k - \sum_j Q_{\mathrm{demand},j}, \qquad c_{\mathrm{cont},2} = \sum_r Q_{\mathrm{out},r} - \sum_k Q_k, \quad |c| \le 10^{-6}\ \mathrm{m^3/s}$$

where $H$ is total head ($\mathrm{m}$), $Q$ flow ($\mathrm{m^3/s}$), $P_h$ hydraulic power ($\mathrm{W}$), $h_L$ positive pipe head loss ($\mathrm{m}$), $z$ elevation ($\mathrm{m}$), and $\rho$, $g$ are the constants in Chapter 2. Additionally, `pump_electrical_boundary` checks that any reported electrical power has the required motor and (for VFD) drive boundary, and `pump_operating_envelope` fails if the Stage 2 feasibility report contains `pump_outside_envelope`.

**Illustrative example 19.1 — a passing check set.** Suppose a pump reports $H_{\mathrm{gain}} = 38.25\ \mathrm{m}$, $H_{\mathrm{disch}} = 48.25\ \mathrm{m}$, $H_{\mathrm{suct}} = 10.00\ \mathrm{m}$, $Q = 0.030\ \mathrm{m^3/s}$, $P_h = 11{,}232.876\ \mathrm{W}$:

- $c_{\mathrm{head}} = 38.25 - (48.25 - 10.00) = 0.0\ \mathrm{m} \le 10^{-6}\ \mathrm{m}$ ✓
- $\rho g Q H_{\mathrm{gain}} = 998.2\times9.80665\times0.030\times38.25 = 11{,}232.875\ \mathrm{W}$; $|c_{\mathrm{power}}| \approx 0.001\ \mathrm{W} \le \max(10^{-6}, 1.123\times10^{-5}) = 1.123\times10^{-5}\ \mathrm{W}$? **No** — a 0.001 W discrepancy would exceed the strict tolerance. This illustrates that reported power values must come from the *same* density, gravity, flow, and head gain used in the check; when AHI computes both from the same `SimulationResult`, the residual is at floating-point round-off level. (The 11,232.876 W figure in `docs/solver-and-validation.md` is a rounded display value; internally the check uses full-precision floats.)

## 19.3 Withheld evaluation and `excluded_count`

`_validation_summary` (`src/ahi/reconciliation/reconcile.py`, lines 357–380) applies the same observation policies to `validation_windows` and computes:

$$\text{excluded\_count} = N_{\text{validation observations}} - N_{\text{usable validation observations}}$$

Partial-invalid validation can still reconcile using the remaining valid observations, but `excluded_count` and a warning make the reduction explicit (`test_reconciliation_end_to_end.py::test_partial_invalid_withheld_validation_reports_excluded_count`). If no usable validation observations remain, the result is `INSUFFICIENT_EVIDENCE` with `NO_VALIDATION_DATA`. When withheld residuals fail, the result is `PHYSICALLY_INCONSISTENT` with `VALIDATION_FAILED`; withheld observations never influence parameter estimation (`test_reconciliation_end_to_end.py::test_validation_does_not_influence_parameter_estimates`).

## 19.4 Exercises 19 (with answers)

1. **List** the two sum-based continuity checks and the check derived from feasibility violations.
   **Answer.** `continuity_pump_flow_vs_demand` ($\sum Q_{\mathrm{pump}} - \sum Q_{\mathrm{demand}}$) and `continuity_reservoir_outflow_vs_pump_flow` ($\sum Q_{\mathrm{res,out}} - \sum Q_{\mathrm{pump}}$), both using `flow_tolerance_m3_s = 1e-6`; plus `pump_operating_envelope`, which does not recompute a residual but converts any `pump_outside_envelope` feasibility violation into a failed consistency check.
2. **Why** does `pump_hydraulic_power_vs_rho_g_q_h` use a relative tolerance $10^{-9}|P_h|$ in addition to $10^{-6}\ \mathrm{W}$?
   **Answer.** At high power, floating-point round-off scales with magnitude; a pure $10^{-6}\ \mathrm{W}$ absolute tolerance would be too tight for large $P_h$ while a pure relative tolerance would be too loose near zero. The combined tolerance handles both regimes (`consistency.py`, lines 65–76).
3. **What** does `excluded_count = 3` in a `ValidationSummary` tell you?
   **Answer.** Three withheld observations were removed by freshness, quality, applicability, or unit policies before residuals were computed; if usable observations remain, reconciliation may still pass with an explicit warning about the reduced validation set.

---

# Chapter 20 — Repository Navigation, Reproduction, and Evidence Hierarchy

**Learning objectives.** After this chapter you can locate any implementation or test by purpose, run the full verification commands in PowerShell, and rank evidence sources from strongest to weakest.

## 20.1 Source and test map

| Path | What lives there |
|---|---|
| `src/ahi/domain/` | `models.py`, `types.py`, `validation.py` — solver-independent typed network and curves |
| `src/ahi/engineering/` | `constants.py`, `units.py`, `hydraulics.py`, `energy.py` — independent SI calculations |
| `src/ahi/simulation/` | `epanet.py` (only WNTR import), `config.py`, `results.py` — adapter and AHI-owned results |
| `src/ahi/feasibility.py` | Pressure, velocity, demand, and pump-envelope assessment |
| `src/ahi/errors.py` | Typed exception hierarchy |
| `src/ahi/synthetic/` | WP03 config, networks, scenarios, truth, observations, splits, export, pipeline |
| `src/ahi/calibration/` | WP04 types, forward, residuals, sensitivity, identifiability, fitting, validation, problems, results, calibrate |
| `src/ahi/reconciliation/` | WP05 types, observations, problem, observability, consistency, reconcile |
| `tests/` | FX01–FX04, architecture, adapter, domain, units, drive policy, WP03/WP04/WP05 suites; `support.py` analytical references |
| `docs/` | `ahi-engineering-readme.md` (consolidated status), `engineering-model.md`, `solver-and-validation.md`, `stage-3-synthetic-data.md`, `stage-4-wp04-calibration.md`, `stage-5-wp05-reconciliation.md` |
| `examples/generate_synthetic_dataset.py` | Small end-to-end WP03 example |
| `artifacts/synthetic-example/` | Generated demonstration dataset (synthetic; `.gitignore`d) |

## 20.2 Reproduction commands (PowerShell, from repository root)

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
.venv\Scripts\python.exe -m mypy src
```

Fresh verified results: `228 passed in 67.09s`; `All checks passed!`; `70 files already formatted`; `Success: no issues found in 45 source files`. To regenerate the synthetic demonstration dataset (this writes generated artifacts only — do it only if you intend to regenerate):

```powershell
Set-Item -Path Env:PYTHONPATH -Value "src"
.venv\Scripts\python.exe examples\generate_synthetic_dataset.py --output artifacts\synthetic-example
```

## 20.3 Evidence hierarchy (Class E)

```mermaid
flowchart TD
    L1["1. Source code + executed tests + generated manifests<br/>strongest authority for what is implemented"]
    L2["2. docs/ahi-engineering-readme.md and stage docs<br/>authoritative intent, but check for stale lines"]
    L3["3. Root README.md and older prose<br/>non-authoritative; legacy"]
    L4["4. Marketing or verbal claims<br/>not evidence"]
    L1 --> L2 --> L3 --> L4
```

When two sources disagree (Chapter 15), report the conflict and prefer source + executed tests for implementation claims, while preserving the conservative status wording for acceptance claims.

## 20.4 Exercises 20 (with answers)

1. **Which file** contains the only `wntr` import, and which test suite enforces it?
   **Answer.** `src/ahi/simulation/epanet.py`; `tests/test_architecture.py`.
2. **Where** would you look to verify the exact EPANET version, viscosity, and configuration recorded on a simulation?
   **Answer.** `result.solver` (`SolverInfo` in `src/ahi/simulation/results.py`), plus `docs/solver-and-validation.md` for the documented configuration and `artifacts/synthetic-example/generator_manifest.json` for generated datasets.
3. **A doc** says `pytest: 80 passed` while a fresh run says `228 passed`. Which do you cite?
   **Answer.** Cite the fresh run (`228 passed in 67.09s`) and flag the stale doc line as a known inconsistency rather than silently editing unrelated files.

---

# Chapter 21 — Scope Boundaries, Class F, and Truthful Communication

**Learning objectives.** After this chapter you can list the implemented scope and the Class F exclusions, defend conservative status language, and rewrite unsafe claims into safe ones.

## 21.1 Included scope (Stages 2, WP03, WP04, WP05)

| Area | Included |
|---|---|
| Network types | Steady/quasi-steady single-phase pressurized water; reservoirs, junctions, D-W pipes with minor losses, fixed- and variable-speed head-curve pumps, running/stopped/standby states, parallel dissimilar pumps through shared headers, DDA |
| Engineering | SI conversions, velocity, Reynolds, laminar/Colebrook friction, Darcy–Weisbach loss, hydraulic/shaft/electrical power, wire-to-water efficiency, SEC, feasibility assessment |
| Data | Deterministic synthetic configurations, 7 causal trajectory kinds, solver-derived truth, noisy/biased/masked/outage/delayed observations, group-level leakage-safe splits, Parquet/JSON export with provenance |
| Inverse methods | Two grouped parameter kinds, bounded normalized sensitivity, SVD/rank/conditioning/confounding diagnostics, bounded robust least squares, withheld-window validation |
| Reconciliation | Event/arrival time policies, freshness, physical identity, duplicate/conflict resolution, observability gating, independent consistency checks, abstention with structured reasons |

## 21.2 Class F — explicitly NOT implemented

From `docs/ahi-engineering-readme.md` (lines 18–23, 207–210), `docs/stage-3-synthetic-data.md` (section 1), `docs/stage-4-wp04-calibration.md` (section 1), and `docs/stage-5-wp05-reconciliation.md` (sections 1 and 10):

| Excluded capability | Status |
|---|---|
| Tank dynamics, valves, complex branches, multi-station coupling | Not implemented (Stage 2 excludes) |
| Extended-period / transient / surge simulation | Not implemented |
| Pressure-driven demand (PDD), Hazen–Williams, Chezy–Manning | Rejected by `SimulationConfig`; no silent substitution |
| Automatic pump controls / changeover; standby means closed | Not implemented |
| Water quality, reverse pump/turbine operation | Not implemented |
| WP06 continuous state estimation; WP07 tokenizer; WP08–WP09 learning/ML training | Not implemented |
| WP10 pump-combination optimization, pump selection, forecasting | Not implemented |
| Frontend, production API, database, telemetry | Not implemented |
| SCADA / PLC / VFD writes; live equipment control | Not implemented; `DriveType.VFD` is only a calculation boundary |
| Field validation, verified energy savings, uncertainty/confidence intervals | Not present; passing tests is not field validation |
| Exact Colebrook–White inside EPANET 2.2; transitional Reynolds interpolation; EPANET 2.2 `H=A−BQ^C` fitting in AHI; negative pipe head loss emitter | Not implemented; see the technical reference's Class C/F inventory |

## 21.3 Safe versus unsafe wording

| Unsafe claim | Why it is wrong | Safe replacement |
|---|---|---|
| "AHI validates real pump stations" | No field data or plant validation | "AHI verifies synthetic and analytical fixtures FX01–FX04 against independent references." |
| "AHI controls VFDs and optimizes pump schedules" | SCADA/PLC/VFD writes and WP10 optimization are Class F | "AHI calculates electrical input power from explicitly supplied motor and drive efficiencies; it does not write setpoints or optimize schedules." |
| "EPANET matches our exact Colebrook reference" | EPANET 2.2 uses Swamee–Jain; FX01 difference is 0.419 % | "EPANET 2.2 D-W agrees with AHI's independent Colebrook–White reference within the documented 0.5 % tolerance (0.419 % in FX01)." |
| "WP04 is accepted and frozen" | Conflicts with consolidated README's conservative wording | "WP04 is implemented and tested; conservative status is not accepted pending independent review, with a conflicting doc noted." |
| "The synthetic dataset proves 20 % energy savings" | Synthetic truth is solver-derived, not a field measurement | "The WP03 artifacts are explicitly synthetic demonstrations with provenance manifests; no field savings are claimed." |
| "Missing data percentage determines observability" | WP05 uses Jacobian rank/SVD/confounding | "Observability is determined by WP04 sensitivity diagnostics; sparse observations can abstain or be identifiable depending on parameter separation." |

## 21.4 Exercises 21 (with answers)

1. **A prospect asks:** "Can we connect AHI to our SCADA and let it adjust pump speeds?" What is the truthful answer?
   **Answer.** "Not in this repository. AHI has no SCADA/PLC/VFD integration or control writes; it models VFD electrical input power only when motor and drive efficiencies are supplied explicitly. Connecting it to live controls would be new engineering work outside the current scope."
2. **An engineer asks:** "Does `DriveType.VFD` mean the adapter sends a speed command to a drive?"
   **Answer.** No. `DriveType.VFD` selects the power-train efficiency boundary (`P_elec = P_shaft / (eta_m * eta_d)`) and requires an explicit drive efficiency; relative `speed` is a steady-state hydraulic modelling input, not a live command.
3. **State** the exact boundary between AHI and EPANET/WNTR.
   **Answer.** AHI owns typed SI domain objects, validation, energy calculations, feasibility, policies, and provenance; EPANET 2.2 via WNTR owns the network hydraulic solve; SciPy/NumPy own the optimizer and SVD primitives AHI calls.

---

# Chapter 22 — Founder and Engineer Preparation: Q&A Bank, Glossary, Roadmap

**Learning objectives.** After this chapter you can answer founder, engineering, and reviewer questions without overclaiming, define every term used across the codebase, and follow a concrete path from reading source code to independent verification.

## 22.1 Founder and commercial Q&As (Q1–Q12)

**Q1. What is AHI in one sentence?**
A verified hydraulic engineering foundation: typed SI water-network models, an isolated EPANET 2.2 adapter, and synthetic-data, calibration, and reconciliation layers with explicit status and abstention rules.

**Q2. What business problem does this foundation solve?**
It provides a scientifically auditable base for turning imperfect operating data into qualified hydraulic state estimates, instead of presenting unverified numbers as truth. It is a foundation, not a finished operational product.

**Q3. Is this a live control or optimization product?**
No. WP10 pump optimization, pump selection, forecasting, and all SCADA/PLC/VFD writes are outside scope (`docs/ahi-engineering-readme.md`, lines 18–23).

**Q4. Have you validated this on real pump stations?**
No. Verification uses analytical fixtures FX01–FX04 and synthetic WP03 datasets. Passing automated tests verifies implementation behaviour, not field validation or savings.

**Q5. Can you claim energy savings?**
No. AHI computes hydraulic, shaft, and electrical power and SEC from supplied efficiencies on simulated states; no measured before/after savings exist in this repository.

**Q6. Why is the synthetic data explicitly labelled?**
So that solver-derived synthetic truth and synthetic sensor readings can never be mistaken for customer measurements. Every exported artifact carries `"synthetic": true` and provenance fields (`artifacts/synthetic-example/generator_manifest.json`, `graph.json`).

**Q7. How do you avoid overclaiming with an LLM or AI narrative?**
By requiring every status claim to cite an exact file, function, or test; by separating implementation from acceptance; and by listing Class F exclusions explicitly.

**Q8. What is the difference between Stage 2, WP03, WP04, and WP05?**
Stage 2 is the frozen hydraulic model and adapter; WP03 generates reproducible synthetic truth and imperfect observations; WP04 tests whether parameters are identifiable and calibrates them; WP05 reconciles sparse observations and abstains when evidence is insufficient.

**Q9. Is WP04 accepted?**
The conservative, consolidated status is "implemented but not accepted pending independent review" (`docs/ahi-engineering-readme.md`), while `docs/stage-4-wp04-calibration.md` says "ACCEPTED WITH LIMITATIONS". Both statements are reported; the discrepancy is flagged for the review owner.

**Q10. Is WP05 accepted?**
Yes, with conditions and frozen: `docs/stage-5-wp05-reconciliation.md` records "ACCEPTED WITH CONDITIONS — FROZEN" following an audit, with documented limitations retained in section 9.

**Q11. What does "abstain" mean commercially?**
When sensors cannot distinguish uncertain parameters, or observations conflict or fail physical checks, AHI returns an explicit status and structured rejection reason instead of an unsupported number. That protects downstream decisions from false confidence.

**Q12. What would it take to reach a field-validated product?**
Field instrumentation and calibration data, separate validation against measured plant states, explicit uncertainty quantification, and new engineering for any live integration — none of which exists in this repository today.

## 22.2 Architecture and solver Q&As (Q13–Q24)

**Q13. Which solver does AHI use?**
WNTR's `EpanetSimulator` invoking EPANET 2.2 (numeric version 20200), with Darcy–Weisbach head loss and demand-driven analysis, fixed in `SimulationConfig`.

**Q14. Does AHI implement EPANET's hydraulic solver?**
No. AHI owns the typed domain, validation, energy equations, feasibility, and policies; EPANET/WNTR owns the network hydraulic solve (`src/ahi/simulation/epanet.py` is the only WNTR import).

**Q15. Can a caller switch to Hazen–Williams or pressure-driven demand?**
No. `SimulationConfig` raises `UnsupportedModelError`; `test_hazen_williams_is_not_silently_substituted` and `test_pressure_driven_demand_is_not_silently_substituted` verify no silent fallback.

**Q16. Why is solver isolation enforced by tests?**
So domain and engineering logic cannot accidentally depend on EPANET internals, and so the physical specification can be validated before any solve. `tests/test_architecture.py` enforces this with three tests.

**Q17. Why does AHI not use EPANET's reported pipe `headloss` as total head loss?**
EPANET's field is a hydraulic gradient in m/m; AHI computes total head loss from node total heads $H_{\mathrm{start}} - H_{\mathrm{end}}$ in metres.

**Q18. Why is EPANET's reported friction factor renamed `solver_friction_factor`?**
Because it folds minor losses into an equivalent gradient (approximately $f_{\mathrm{DW}} + KD/L$); it is not a pure Darcy friction factor comparable to AHI's Colebrook–White value.

**Q19. Why is AHI's viscosity different from EPANET's default?**
AHI engineering defaults to physical water at 20 °C ($\nu = 1.004\times10^{-6}\ \mathrm{m^2/s}$); the adapter defaults to EPANET's documented default ($1.02193344\times10^{-6}\ \mathrm{m^2/s}$). The chosen value is recorded in `SolverInfo` and manifests.

**Q20. Does AHI fit EPANET's `H = A - B Q^C` pump curve?**
No. AHI stores points and uses piecewise-linear interpolation; EPANET 2.2 performs the three-point power-law fit internally when exactly three points are supplied.

**Q21. What happens on solver failure?**
Warnings and errors are captured; fatal errors and non-convergence raise `SimulationError`, or become `GenerationFailure` / `ForwardFailure` / `FailedPerturbation` in higher layers — never a fabricated result.

**Q22. Why does each simulation use a unique temporary directory?**
To avoid a WNTR 1.5.0 concurrency race on `temp.inp` when multiple runs share one working directory (`docs/solver-and-validation.md`, section 3.3).

**Q23. How are parallel pumps represented?**
Pumps share suction and discharge nodes (and a `PumpStation` record). EPANET solves the common-head flow split; AHI does not assume equal flow for dissimilar curves (FX04).

**Q24. What does `PumpState.STANDBY` mean?**
It is modelled as closed for that steady-state scenario, with a warning. No automatic changeover or temporal switching is modelled.

## 22.3 Hydraulics and energy math Q&As (Q25–Q34)

**Q25. What is the difference between head and pressure?**
Pressure head is $p/\rho g$ (m); total (piezometric) head adds elevation $z + p/\rho g$ (m). Pressure itself is in pascals, $p = \rho g (H - z)$.

**Q26. How is velocity computed from flow?**
$V = 4|Q|/(\pi D^2)$, returning a magnitude; flow sign is preserved separately in result fields.

**Q27. How does AHI compute turbulent friction?**
It solves the implicit Colebrook–White equation by fixed-point iteration from a Swamee–Jain initial guess, converging to $10^{-12}$ within 100 iterations.

**Q28. How does AHI treat the transitional Reynolds band $2000 \le Re < 4000$?**
It reports `FlowRegime.TRANSITIONAL` but applies Colebrook–White with no interpolation. EPANET 2.2 instead uses E. Dunlop interpolating polynomials, so the two paths do not share identical transitional behaviour.

**Q29. Why does FX01 accept a 0.419 % head-loss difference?**
Because EPANET 2.2 uses Swamee–Jain while AHI solves exact Colebrook–White; the test's documented tolerance is 0.5 %, so the difference is expected and disclosed.

**Q30. What is pump head gain?**
$H_{\mathrm{gain}} = H_{\mathrm{discharge}} - H_{\mathrm{suction}}$ (m). It is not the discharge pressure head.

**Q31. How does variable speed affect the pump curve?**
Via the affinity law $H(Q,s) = s^2 H_{\mathrm{base}}(Q/s)$; relative speed does not imply a VFD efficiency curve.

**Q32. Why can `electrical_power_w` be `None`?**
Because electrical power requires an operating-point pump efficiency, an explicit motor efficiency, and (for VFD) an explicit drive efficiency. A head-flow curve alone never implies electrical power.

**Q33. What is wire-to-water efficiency?**
$\eta_{\mathrm{w2w}} = \eta_p\eta_m\eta_d$ for VFD, or $\eta_p\eta_m$ for direct motor; it is distinct from pump hydraulic efficiency $\eta_p$.

**Q34. What is SEC and what power does it use?**
Specific energy consumption $\mathrm{SEC} = P_{\mathrm{elec}}/(Q\cdot 3.6\times10^6)$ in $\mathrm{kWh/m^3}$. It must use electrical input power, never hydraulic power, and is undefined at zero flow.

## 22.4 Data, calibration, and reconciliation Q&As (Q35–Q48)

**Q35. What is "truth" in WP03?**
Long-format hydraulic states produced by executing the Stage 2 EPANET adapter for each operating point, with provenance `synthetic_simulated_truth`. It is simulated synthetic truth, not field measurement.

**Q36. What is the difference between truth and observations?**
Truth is the solver output; observations are generated afterwards by a one-directional sensor error model (noise, static bias, dropout, masks, outages, delays) that never modifies truth.

**Q37. How are WP03 seeds made deterministic?**
`derive_seed` takes the first 64 bits of SHA-256 over `"base_seed:part:..."`; per-observation streams are keyed by scenario, sensor, and timestamp; the configuration hash is SHA-256 over canonical sorted JSON.

**Q38. Why are trajectories not transient simulations?**
Each operating point is an independent steady-state EPANET solve; Stage 2 supports steady/quasi-steady DDA only.

**Q39. How does WP03 prevent train/test leakage?**
Splits are assigned to whole physical configuration groups before trajectories/windows exist, with three leakage assertions and `normalization_statistics = not_computed`.

**Q40. What can WP04 calibrate?**
Only `pipe_resistance_multiplier` (a grouped resistance proxy) and `pump_efficiency_multiplier` (with pump-specific power and full efficiency-boundary evidence).

**Q41. What is a scaled residual?**
$r_i = (y_i - \hat{y}_i)/s_i$, dimensionless, with $s_i$ the declared measurement uncertainty in the observation's unit; positive means measurement exceeds simulation.

**Q42. What makes a parameter identifiable?**
Enough observations, full numerical Jacobian rank, minimum singular value and sensitivity norms above thresholds, condition number below threshold, no parameter–parameter, bias, or demand confounding, and no failed perturbations.

**Q43. Why is identifiability checked twice?**
Pre-fit at reference values to decide whether estimation is justified; post-fit at the estimated values to ensure identifiability did not degrade at the solution.

**Q44. What optimizer does WP04 use?**
`scipy.optimize.least_squares(method="trf", loss="soft_l1")` in bounded normalized coordinates $u \in [-1,1]$, with an AHI-supplied explicit bounded finite-difference Jacobian.

**Q45. Does `success=True` from SciPy mean calibration is accepted?**
No. Bound-active estimates, excessive residual, failed withheld validation, or post-fit identifiability degradation all still reject the result.

**Q46. Why is event time authoritative in WP05?**
Event time identifies the physical state observed; arrival time only describes data availability. A late arrival must not enter an earlier state.

**Q47. How does WP05 distinguish duplicates from conflicts?**
Observations are grouped by a 7-field physical identity key; values differing by more than $3\sigma_{\max}$ make all group members `CONFLICTING`, while repeats from the same sensor within tolerance keep one deterministic keeper and mark the rest `DUPLICATE`. Independent agreeing sensors are both kept.

**Q48. Why does WP05 abstain instead of always producing a number?**
Because sparse or confounded observations cannot justify parameter estimates, and inconsistent or unvalidated states must not be presented as reconciled. Every non-reconciled result carries structured reasons.

## 22.5 Verification and review Q&As (Q49–Q56)

**Q49. What does `228 passed` prove?**
That all implemented tests pass in the verified environment; it proves implementation behaviour, reproducibility, and isolation — not field validation.

**Q50. Which documents are authoritative?**
`docs/ahi-engineering-readme.md` for consolidated status, the stage documents for design detail, and source/tests/manifests for exact implementation facts. Root `README.md` is legacy and non-authoritative.

**Q51. What known documentation conflicts exist?**
Stale `pytest: 80 passed` in `docs/solver-and-validation.md`; WP04 acceptance wording conflict between `docs/stage-4-wp04-calibration.md` and `docs/ahi-engineering-readme.md`; stale "no Git repository/history or dependency lockfile" statement in `docs/stage-5-wp05-reconciliation.md` (this checkout is a Git repository).

**Q52. Why do you report the WP04 status conflict instead of resolving it silently?**
Because an acceptance decision requires the independent review record; documentation alone cannot create or overturn that verdict.

**Q53. What are the most important limitations of WP05?**
Sensor bias is not estimated (`RECONCILED` does not prove bias absence); no uncertainty intervals; direct `reconcile` callers must supply truly withheld validation windows; steady-state DDA only; no field validation.

**Q54. Does `test_split_used=false` in result metadata prove split isolation?**
No. Direct `reconcile` calls hardcode it; `reconcile_from_dataset` is the authoritative dataset path that uses train/validation splits and excludes the test split.

**Q55. What was changed by this documentation work?**
Only the two root Markdown documents: this learning guide and `Voxvertex_AHI_Complete_Beginner_Technical_Explanation.md` (minimal source-supported corrections). No Python source, tests, dependencies, config, generated datasets, or Git history were modified, and no commit or push was made.

**Q56. How should a new engineer start?**
Run the four verification commands from Chapter 20, read Chapters 1–9 of this guide, inspect `tests/test_fx01_pipe_hydraulics.py` through `test_fx04_dissimilar_pumps.py`, then read the companion technical reference's Class A–F equation inventory alongside `src/ahi/`.

## 22.6 Glossary

| Term | Definition |
|---|---|
| **A–F classification** | Legend used in both documents: A implemented in AHI, B AHI numerical method around a library primitive, C EPANET/WNTR, D SciPy/NumPy, E policy/validation/provenance, F not implemented. |
| **Affinity law** | Similarity relation $H(Q,s)=s^2 H_{\mathrm{base}}(Q/s)$ for variable-speed pumps. |
| **As-of time** | Decision timestamp for WP05 freshness; defaults to the latest event time. |
| **Bias (sensor)** | Constant additive offset in the synthetic observation model; not estimated as a WP05 parameter. |
| **Calibration window** | Group of observations used for parameter fitting; disjoint from validation windows. |
| **Class F** | Capabilities explicitly not implemented / outside scope. |
| **Colebrook–White** | Implicit turbulent Darcy friction relation solved iteratively by AHI engineering. |
| **Condition number** | $\kappa(J)=\sigma_{\max}/\sigma_{\min}$; high values indicate poor identifiability. |
| **Confounding** | Parameter columns (or a parameter and a nuisance direction) too aligned, with cosine $\ge 0.95$ by default. |
| **Conflict policy** | WP05 rule excluding all members of an identity group whose values differ by more than $3\sigma_{\max}$. |
| **Continuity check** | WP05 check comparing sum of pump flows to demand and reservoir outflow. |
| **D-W** | Darcy–Weisbach head-loss model, the only supported EPANET head-loss model. |
| **DDA** | Demand-driven analysis, the only supported EPANET demand model. |
| **Derived seed** | Deterministic 64-bit seed from SHA-256 of base seed plus stable string parts. |
| **Duplicate policy** | WP05 rule keeping one deterministic keeper per sensor within a physical identity group. |
| **EPANET 2.2** | External hydraulic solver invoked through WNTR; owns the network hydraulic solve. |
| **Event time** | Timestamp of the physical state a sensor observed; authoritative in WP05. |
| **Feasibility report** | AHI assessment of pressure, velocity, demand, and pump-envelope violations on a simulation result. |
| **Finite-difference Jacobian** | Matrix $J_{ij}=\partial r_i/\partial u_j$ approximated by bounded perturbations in normalized coordinates. |
| **Flow regime** | `laminar` ($Re<2000$), `transitional` ($2000\le Re<4000$), `turbulent` ($Re\ge4000$) as reported by AHI. |
| **Forward model / problem** | Mapping from parameter proposal to Stage 2 network simulation and predictions. |
| **Freshness policy** | WP05 rule marking observations `STALE` when age exceeds `max_age_s` (default 3600 s). |
| **FX01–FX04** | Analytical fixtures for pipe hydraulics, single pump, identical parallel pumps, and dissimilar parallel pumps. |
| **Grouped resistance proxy** | `pipe_resistance_multiplier` scaling major and minor resistance terms mathematically, not a claim of physical pipe change. |
| **Head gain** | Pump discharge total head minus suction total head, $H_{\mathrm{gain}}=H_{\mathrm{disch}}-H_{\mathrm{suct}}$ (m). |
| **Head loss** | Positive energy loss along a pipe, $h_L=h_f+h_m=H_{\mathrm{start}}-H_{\mathrm{end}}$ (m). |
| **Hydraulic power** | $P_h=\rho g Q H_{\mathrm{gain}}$ (W), power delivered to the water. |
| **Identifiability** | Whether available observations can distinguish the declared parameters; gated by rank/SVD/sensitivity/confounding diagnostics. |
| **Illustrative example** | Hand calculation written for teaching, explicitly not a repository output. |
| **Kinematic viscosity** | $\nu$ ($\mathrm{m^2/s}$); AHI engineering default $1.004\times10^{-6}$, EPANET default $1.02193344\times10^{-6}$. |
| **Log scaling** | Normalization transform $T(p)=\ln p$, requiring strictly positive parameter bounds. |
| **Major / minor loss** | Pipe friction $h_f=f(L/D)V^2/(2g)$ and fitting loss $h_m=KV^2/(2g)$ (m). |
| **Normalized coordinate** | Bounded parameter coordinate $u\in[-1,1]$ used by sensitivity and optimization. |
| **Observation quality** | `good`, `missing`, `masked`, `outage`, etc.; non-good qualities become `UNAVAILABLE` in WP05. |
| **Physical identity** | WP05 7-field key: scenario, configuration, event time, element type, element ID, quantity, unit. |
| **Pressure head** | $p/\rho g$ (m); total head minus elevation. |
| **Provenance** | Explicit source label: `synthetic_simulated_truth`, `synthetic_observation`, or `SimulationResult.provenance` value. |
| **Pump curve** | Validated single-quadrant $(Q,H)$ curve; AHI uses piecewise-linear interpolation. |
| **Rejection reason** | Structured `RejectionReason` (WP04) explaining why a calibration was not accepted. |
| **Reynolds number** | $Re=4|Q|/(\pi D\nu)$, dimensionless flow-regime indicator. |
| **Robust loss** | Loss function (`soft_l1` default) reducing the influence of outliers in bounded least squares. |
| **SEC** | Specific energy consumption, $P_{\mathrm{elec}}/(Q\cdot 3.6\times10^6)$ in $\mathrm{kWh/m^3}$. |
| **Sensitivity** | Norm of a Jacobian column; magnitude of scaled residual response to a parameter perturbation. |
| **Singular-value decomposition** | Factorization of the Jacobian whose singular values determine numerical rank, conditioning, and confounding. |
| **Stale observation** | Observation whose age exceeds `max_age_s`; labelled `STALE` and excluded. |
| **Swamee–Jain** | Explicit turbulent friction approximation used by EPANET 2.2 (not AHI's converged reference). |
| **SVD** | Singular-value decomposition (NumPy primitive; AHI builds rank/conditioning/confounding diagnostics around it). |
| **Truth (WP03)** | Solver-derived synthetic long-format hydraulic state table; never modified by observations. |
| **Verified repository output** | Value quoted from a named test, fixture document, or generated manifest in this checkout. |
| **Violation** | Structured feasibility finding with `kind`, `element_id`, `actual`, `limit`, and `unit`. |
| **Wire-to-water efficiency** | $\eta_{\mathrm{w2w}}=\eta_p\eta_m\eta_d$ (VFD) or $\eta_p\eta_m$ (direct motor). |
| **WNTR** | Python wrapper providing `EpanetSimulator`; imported only by `src/ahi/simulation/epanet.py`. |

## 22.7 Learning roadmap

```mermaid
flowchart TD
    S1["Step 1: Run 4 verification commands<br/>Chapter 20"]
    S2["Step 2: Read Chapters 1-5<br/>units, hydraulics, pumps"]
    S3["Step 3: Build minimal Network and run EpanetAdapter<br/>Chapters 6-8, docs/ahi-engineering-readme.md"]
    S4["Step 4: Read FX01-FX04 tests and support.py<br/>Chapter 9"]
    S5["Step 5: Inspect artifacts/synthetic-example manifests<br/>Chapters 10-11"]
    S6["Step 6: Trace calibrate.py and sensitivity.py<br/>Chapters 12-15"]
    S7["Step 7: Trace reconcile.py and consistency.py<br/>Chapters 16-19"]
    S8["Step 8: Read companion technical reference<br/>Class A-F equation inventory"]
    S9["Step 9: Practise safe/unsafe wording and Q&A bank<br/>Chapters 21-22"]
    S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7 --> S8 --> S9
```

## 22.8 Final self-check before presenting AHI

- [ ] Can I state the four implemented layers and their conservative statuses without contradicting `docs/ahi-engineering-readme.md`?
- [ ] Can I explain that EPANET 2.2 owns the hydraulic solve and AHI owns typed SI domain/engineering/policy logic?
- [ ] Can I derive $V$, $Re$, $h_f$, $h_m$, $P_h$, $P_{\mathrm{shaft}}$, $P_{\mathrm{elec}}$, and $\mathrm{SEC}$ with units?
- [ ] Can I explain why electrical power is `None` without explicit motor and (for VFD) drive efficiencies?
- [ ] Can I distinguish FX01's 0.419 % documented friction difference from an exact match?
- [ ] Can I explain why WP03 data is synthetic and not field measurement?
- [ ] Can I explain why identifiability is checked pre-fit and post-fit, and why sparse-data percentage is not observability?
- [ ] Can I list at least five Class F exclusions, including no optimization, no ML, and no SCADA/PLC/VFD writes?
- [ ] Can I name the three known documentation inconsistencies rather than hiding them?
- [ ] Can I state that `228 passed` verifies implementation behaviour, not real-world field validation?

---

**End of textbook.** For the complete equation-by-equation audit with file locations, test mappings, and Class A–F inventory, consult `Voxvertex_AHI_Complete_Beginner_Technical_Explanation.md`.

