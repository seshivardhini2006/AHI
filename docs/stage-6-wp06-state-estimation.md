# AHI Stage 6 / WP06 — Continuous State Estimation

**Status: WP06 ESTIMATION METHOD REVIEWED — SPECIFICATION PENDING USER/ARCHITECTURAL APPROVAL — NO IMPLEMENTATION STARTED.**

This task is **documentation only**. No Python source, tests, dependencies,
configuration, generated artifacts or frozen-stage documentation were modified.
The existing `docs/stage-6-wp06-optimization.md` file is preserved exactly as a
provisional, incorrectly mapped optimization draft; it is outside this task and
must not be used as the WP06 implementation target.

This revision addresses the critical engineering gap in the previous no-fit
specification: applying approved calibration, assessing observations and running
a forward hydraulic simulation is **not** state estimation. WP06 must actually
infer unknown fast-changing operating conditions from observations. It must do
so without refitting approved slow parameters, without changing frozen WP04/WP05
contracts and without inventing unsupported values.

## 1. Status and scope

**WP06 is Continuous State Estimation.**

WP06 maintains a current, evidence-backed, versioned representation of the
hydraulic state of a supported network by:

- holding slow calibrated physical parameters fixed from an approved artifact;
- treating uncertain fast operating conditions as explicit hypotheses;
- using causally available observations as evidence to select or reject those
  hypotheses;
- running the frozen Stage 2 hydraulic model for each admissible hypothesis;
- publishing a versioned snapshot only when the selected hypothesis is
  identifiable and consistent under the approved acceptance policy.

WP06 is not a controller, optimizer of pump combinations, forecaster, training
system, database, API or SCADA integration.

This specification is grounded in the repository as inspected during this task:
`README.md`, Stage 2/WP03/WP04/WP05 docs, `src/ahi/domain/`,
`src/ahi/engineering/`, `src/ahi/simulation/`, `src/ahi/calibration/`,
`src/ahi/reconciliation/`, `src/ahi/synthetic/`, tests/support utilities and
`pyproject.toml`.

The founder AHI Model Architecture and Product 01 text were **not found in this
repository**. This document follows the architecture mapping supplied by the
user and the existing WP04/WP05 scope notes. No missing founder requirement is
invented.

### Evidence labels

- **[EXISTING]** — established by current repository code or accepted/frozen docs.
- **[PROPOSED]** — new WP06 design required by the architecture; not implemented.
- **[OPEN DECISION]** — ambiguous or missing contract requiring approval.

## 2. Architecture alignment

**[EXISTING/USER-MAPPED]**

| Work package | Architecture role |
|---|---|
| WP01–02 | Physical representation and hydraulic foundation. |
| WP03 | Synthetic data generation. |
| WP04 | Calibration and identifiability. |
| WP05 | Sparse-observation reconciliation. |
| **WP06** | **Continuous state estimation.** |
| WP07–WP09 | Learned intelligence and its validation. |
| WP10 | Scenario feasibility and decision ranking (page 15 association supplied by task). |
| WP11–WP15 | Platform integration, product, testing and field evidence. |

**[EXISTING]** `docs/stage-4-wp04-calibration.md` states WP06 is continuous state
estimation. `docs/stage-5-wp05-reconciliation.md` states WP05 is not WP06
continuous state estimation. This mapping is consistent with the task.

**[EXISTING CONFLICT]** `docs/stage-6-wp06-optimization.md` describes pump
optimization as WP06. That file is preserved unchanged but is **not** the WP06
target. Pump-combination and permitted variable-speed optimization belong to the
separate decision/optimization capability (page 13 / WP10 per task instruction),
not to WP06.

## 3. Purpose and non-goals

### Purpose

**[PROPOSED]** WP06 shall produce a current, evidence-backed, versioned
representation of the supported hydraulic state for a versioned network graph,
using:

- a versioned physical network graph;
- known boundary conditions and controls supplied as inputs;
- valid causally available observations;
- an approved local calibration/parameter artifact held fixed;
- a prior accepted state only as explicitly recorded continuity evidence;
- Stage 2 reference physics (`ahi.simulation.EpanetAdapter`,
  `SimulationResult`, `FeasibilityReport`) and selected public WP05/WP04
  contracts.

### Non-goals

WP06 must not:

- perform pump-combination optimization or decision ranking (WP10);
- perform calibration, identifiability fitting or slow-parameter retuning on
  the ordinary refresh path;
- retrain shared model weights or perform live learning;
- silently modify approved calibration parameters;
- silently mutate the live network graph or live accepted state;
- invent values for unsupported or non-identifiable operating conditions or
  quantities;
- equate sensor coverage with identifiability;
- claim transient hydraulics, field validation, SCADA integration, PLC/VFD
  writes, automatic equipment control, forecasting, UI/API/database/runtime
  deployment;
- reinterpret WP05 observation statuses or WP04 rejection semantics;
- treat WP05 `ReconciliationResult` or `RECONCILED` status as WP06 current-state
  acceptance;
- relabel a forward simulation at supplied inputs as an inferred state.

## 4. Dependencies and existing contracts

### Existing contracts reused

- **Stage 2 domain**: immutable `Network`, `Pump`, `PumpStation`, `Junction`,
  `Reservoir`, `Pipe`, `PumpState`, `PumpControlMode`, `DriveType`,
  `PumpCurve`, `EfficiencyCurve`, `PumpEnvelope`.
- **Stage 2 simulation**: `EpanetAdapter.simulate(network, constraints)`,
  `SimulationConfig` (Darcy–Weisbach + DDA only), `SimulationResult`,
  `SolverInfo`, `FeasibilityConstraints`, `FeasibilityReport`, `Violation`,
  `Provenance`.
- **Stage 2 assessment**: physical pressure/velocity/demand/pump-envelope checks.
- **WP03**: synthetic deterministic data and split conventions for test fixtures
  only; no hidden truth in estimation inputs.
- **WP04**: `CalibrationParameter`, `ParameterBounds`, `ParameterScale`,
  `RejectionReason`, `ParameterEstimate`, `CalibrationResult`,
  `CalibrationStatus`, identifiability/sensitivity contracts,
  `validate_parameter_targets`, `apply_proposal`, `extract_prediction` and
  `network_revision`.
- **WP05**: `SparseObservation`, `FreshnessPolicy`, `ConflictPolicy`,
  `ReconciliationConfig`, `ReconciliationWindow`, `ObservationAssessment`,
  `ReconciledQuantity`, `ConsistencyCheck`, `assess_observations`,
  `usable_observations`, `network_elements_from_windows` and
  `check_physical_consistency`.

### Existing gaps

- No `src/ahi/state_estimation/` package or state-estimation result type exists.
- No approved-calibration artifact format or registry exists.
- No immutable network-graph revision registry exists; WP04/WP05 use
  SHA-256 `network_revision(...)` but there is no named graph-version contract.
- No previous-state snapshot contract or snapshot store exists.
- No publisher, scheduler, job queue, runtime loop or API exists.
- No WP06 fast-operating-condition candidate space, estimator, evidence score,
  identifiability rule or abstention contract exists.
- WP05 `reconcile(...)` has no `as_of` argument and no previous-state input; it
  computes `as_of` from `FreshnessPolicy.as_of` or maximum event time.
- WP05 `reconcile(...)` performs slow-parameter fitting and requires withheld
  validation for `RECONCILED`; it is not a no-fit state refresh.
- `SimulationResult` carries steady-state solver metadata; there is no
  temporal/transient state model.
- `PumpResult` exposes declared `state` and solver `status`; WP06 must preserve
  both rather than collapsing them.
- The repository has no direct observation type for pump state, pump speed,
  demand or source-head request. Supported observation quantities are only
  pressure, head, flow, power and head loss.

### 4.1 Permitted public reuse — no fit

**[EXISTING]** The following public functions may be reused by WP06. Exact
source references are from the completed architectural review.

| Permitted function / component | Exact source reference | WP06 use |
|---|---|---|
| `assess_observations()` | `src/ahi/reconciliation/observations.py:82-218` | Apply quality, missing value, event time, arrival time, staleness, unit, source, applicability, conflict and duplicate policies. |
| `usable_observations()` | `src/ahi/reconciliation/observations.py:221-228` | Filter observations whose policy outcome is usable. |
| `check_physical_consistency()` | `src/ahi/reconciliation/consistency.py:40-166` | Independently check pump, pipe, pressure and continuity relationships against an AHI-owned `SimulationResult`. |
| `apply_proposal()` | `src/ahi/calibration/forward.py:112-188` | Apply approved parameter values to a copy of the base `Network`; no fitting. |
| `extract_prediction()` | `src/ahi/calibration/forward.py:191-235` | Extract supported predicted quantities from an AHI-owned `SimulationResult`. |
| `network_revision()` | `src/ahi/calibration/forward.py:238-242` | Compute deterministic content hashes for base, calibrated and candidate networks. |
| `EpanetAdapter` / `HydraulicAdapter` | `src/ahi/simulation/epanet.py:152-200`; `src/ahi/calibration/forward.py:32-36` | Run Stage 2 hydraulics through the existing simulation boundary. |
| `validate_parameter_targets()` | `src/ahi/calibration/forward.py:95-109` | Validate that approved parameter targets do not overlap. |
| `from_observation_record()` | `src/ahi/reconciliation/observations.py:31-51` | Convert frozen WP03 observation records for deterministic test fixtures. |
| `network_elements_from_windows()` | `src/ahi/reconciliation/observations.py:54-69` | Build element applicability maps when WP06 uses reconciliation windows. |
| Reconciliation contract types | `src/ahi/reconciliation/types.py:36-392` | Reuse observation assessment, quantity and consistency-check vocabulary without adopting WP05 top-level acceptance. |

**[EXISTING]** Observation assessment and physical consistency are independently
exposed:

- public exports at `src/ahi/reconciliation/__init__.py:14-46` and `62-73`;
- `assess_observations()` imports no calibration module at
  `src/ahi/reconciliation/observations.py:13-21`;
- `check_physical_consistency()` imports no calibration module at
  `src/ahi/reconciliation/consistency.py:9-12`.

They are coupled to calibration only through the top-level `reconcile()`
orchestration, not at the function level.

### 4.2 Forbidden calls on the ordinary WP06 refresh path

**[PROPOSED — HARD ARCHITECTURAL RULE]**

Normal WP06 refresh must **NOT** call:

- `ahi.reconciliation.reconcile()` — `src/ahi/reconciliation/reconcile.py:441-851`;
- `ahi.reconciliation.reconcile_from_dataset()` —
  `src/ahi/reconciliation/reconcile.py:854-878`;
- `ahi.calibration.calibrate()` — `src/ahi/calibration/calibrate.py:148-333`;
- `ahi.calibration.fit_parameters()` — `src/ahi/calibration/fitting.py:51-...`;
- `ahi.reconciliation.default_parameters()` —
  `src/ahi/reconciliation/problem.py:179-221`.

WP06 must also avoid private WP05 helpers such as `_state_value`,
`_observed_quantity`, `_model_rows`, `_make_result`, `_validation_summary`,
`_as_of` and `_revisions` in `src/ahi/reconciliation/reconcile.py`.

Rationale:

- `reconcile()` calls `default_parameters` at line 497, builds a WP04 problem at
  line 499, assesses parameter observability at line 521, calls
  `fit_parameters` at line 563, performs post-fit identifiability at line 648,
  applies residual gates at lines 686-718, simulates at 720-752 and evaluates
  withheld validation at 800-831.
- `ReconciliationResult.__post_init__` requires passing withheld validation for
  `RECONCILED` at `src/ahi/reconciliation/types.py:349-355`.

Those semantics belong to WP05 reconciliation and WP04 calibration, not to
ordinary WP06 state refresh.

### 4.3 What the existing implementation can and cannot infer

**[EXISTING — critical finding]**

Stage 2 is a **forward** model. For a supplied `Network`, `EpanetAdapter.simulate`
solves hydraulic heads, flows, pressures, head losses, pump outputs and
feasibility at `src/ahi/simulation/epanet.py:158-200`. It has no inverse mode
that solves for unknown demands, source heads, pump states or speeds.

WP03 represents one fast operating condition with `OperatingPoint` fields
`timestamp`, `demand_m3_s`, `source_head_m`, `speed`, `state_a` and `state_b` at
`src/ahi/synthetic/scenarios.py:51-61`. `build_network_for_point` converts that
operating point into a Stage 2 `Network` at
`src/ahi/synthetic/truth.py:483-494`. `NetworkParameters`/`build_network` place
those values into `Reservoir.head_m`, `Junction.demand_m3_s`, `Pump.speed` and
`Pump.state` at `src/ahi/synthetic/networks.py:316-399`.

WP05 **receives those fast conditions in the network** and fits only slow
parameters. `reconcile()` calls `default_parameters` at
`src/ahi/reconciliation/reconcile.py:497`, `fit_parameters` at line 563 and
post-fit identifiability at line 648. Its `ESTIMATED` rows at lines 775-785 are
Stage 2-derived quantities conditional on the supplied operating point and
fitted slow parameters. They are **not** evidence that WP05 inferred the
operating point.

WP04 identifiability checks slow parameter directions and treats demand as a
possible nuisance/confounding direction; `CONFOUNDED_WITH_DEMAND` exists at
`src/ahi/calibration/types.py:57`, and the frozen doc records the check at
`docs/stage-4-wp04-calibration.md:110-112` and `:204-206`. WP04 does not estimate
demand as a state variable.

The supported observation quantities are `pressure`, `head`, `flow`, `power`
and `head_loss` at `src/ahi/reconciliation/types.py:27-33`; the WP03 sensor
templates contain no pump-state, speed, demand or source-head sensor at
`src/ahi/synthetic/observations.py:21-27` and `:103-125`. Therefore such
conditions can only be inferred indirectly through their hydraulic effect on
supported observations, or supplied as inputs.

`PumpResult.state`, `speed` and `solver_status` at
`src/ahi/simulation/results.py:159-179` are reported alongside the simulated
result, but state and speed are declared inputs echoed by Stage 2. In
`_convert_pump_result`, head gain uses the declared `pump.state` at
`src/ahi/simulation/epanet.py:497-514`; the WNTR pump is built from
`pump.speed` and an initial status of `OPEN` only for `RUNNING`, otherwise
`CLOSED`, at `src/ahi/simulation/epanet.py:268-278`. Consequently:

- WP06 may infer **running versus non-running** pump operation if the
  observations are sensitive enough;
- Stage 2 hydraulics cannot distinguish `STOPPED` from `STANDBY` because both
  are closed at `src/ahi/domain/types.py:12-17` and
  `src/ahi/simulation/epanet.py:268-278`;
- `PumpResult.solver_status` is solver evidence, not a direct measurement of
  pump state;
- reported speed is the candidate input, not an independently solved speed.

## 5. NO-FIT refresh architecture

**[PROPOSED — CORE DESIGN]**

WP06 uses a strict separation between approved slow parameters, uncertain fast
operating conditions and current-state quantities:

```text
Versioned base network + approved calibration artifact
                     |
                     | apply_proposal (copy only, no fit)
                     v
Immutable calibrated-base network
                     |
                     | approved fast-condition candidate generator
                     v
Candidate operating conditions -> candidate Network copies
                     |
    causally filtered observations -> WP05 observation policy
                     |
                     v
Stage 2 EpanetAdapter per candidate -> AHI-owned SimulationResult
                     |
    extract_prediction + residuals + consistency + feasibility
                     |
                     v
Evidence-based candidate selection / identifiability / abstention
                     |
                     v
Selected candidate + classified quantities -> WP06 StateSnapshot
                     |
                     v
Guarded publication
```

Architectural invariants:

1. **No slow-parameter fitting.** Approved calibration values are inputs, not
   optimization variables.
2. **Fast state is inferred, not merely echoed.** A supplied simulation input
   is not an estimate. Observations must influence candidate selection.
3. **One hydraulic boundary.** Hydraulics run only through Stage 2; WP06 must
   not import `wntr` or duplicate solver equations.
4. **No WP05 acceptance substitution.** WP05 `ReconciliationResult` and
   `RECONCILED` are not WP06 acceptance states.
5. **No hidden future evidence.** Observation eligibility is evaluated against
   `as_of`, event time and arrival time.
6. **No silent mutation.** Base networks, approved artifacts, candidate
   networks and prior snapshots are immutable.
7. **No implicit learning.** No calibration or learned-weight update occurs in
   the refresh path.
8. **No fabricated completion.** Unidentifiable conditions and quantities are
   explicit abstentions.
9. **No optimistic publishing.** A late computation cannot replace a newer
   accepted snapshot.

## 6. Proposed approved-calibration artifact

**[PROPOSED]**

No approved-calibration registry exists in the repository. WP06 must define one
after approval. The artifact is immutable and versioned.

```python
ApprovedCalibrationArtifact(
    artifact_id: str,
    calibration_version: str,
    approval_identity: ApprovalIdentity,
    parameters: tuple[CalibrationParameter, ...],
    estimates: tuple[ParameterEstimate, ...],
    base_network_revision: str,
    source_problem_id: str,
    source_calibration_status: CalibrationStatus,
    provenance: tuple[tuple[str, str], ...],
    dependency_versions: tuple[tuple[str, str], ...],
    artifact_hash: str,
)

ApprovalIdentity(
    approval_id: str,
    approved_by: str,
    approved_at: datetime,
    approval_record_hash: str,
)
```

### Required contents

The artifact must contain:

- **CalibrationParameter definitions** — `parameter_id`, `kind`,
  `physical_meaning`, `unit`, `reference_value`, `bounds`, `scale`,
  `element_type`, `element_ids`, `eligible` and eligibility evidence; see
  `src/ahi/calibration/types.py:157-203`.
- **Accepted parameter estimates** — at least one `ParameterEstimate` with a
  non-`None` `estimated_value`; see `src/ahi/calibration/results.py:14-41`.
- **Approval identity** — explicit approver, approval record and timestamp.
- **Immutable version** — stable `calibration_version` and `artifact_hash`.
- **Base network revision** — the source graph revision to which the artifact
  applies, computed with `network_revision`.
- **Provenance and dependency metadata** — source problem ID, accepted
  `CalibrationResult` identity, observation provenance, solver identity and
  dependency versions.

### Why `CalibrationResult` alone is insufficient

**[EXISTING]** `CalibrationResult` enforces accepted-calibration invariants at
`src/ahi/calibration/results.py:132-160` and records network revisions at
`src/ahi/calibration/calibrate.py:91-93` and `138-139`.

However, `ParameterEstimate` at `src/ahi/calibration/results.py:14-41` does not
carry `ParameterScale`, `element_type`, `element_ids`, `eligible` or
`eligibility_evidence`. Those fields exist only on `CalibrationParameter` at
`src/ahi/calibration/types.py:157-203`.

Therefore WP06 must not reconstruct application metadata from estimates alone.
The artifact must carry both definitions and accepted values.

### Compatibility checks before use

WP06 must reject the artifact unless:

- `source_calibration_status is CalibrationStatus.ACCEPTED`;
- there are no rejection reasons;
- every eligible parameter has an approved estimated value;
- every value lies within its declared bounds;
- approved targets exist in the effective base network;
- targets do not overlap, using `validate_parameter_targets`;
- `base_network_revision` matches the WP06 base network revision;
- approval identity and artifact hash are present;
- artifact version is explicitly compatible with the WP06 execution request.

Any mismatch is a compatibility rejection. WP06 must not fit, adjust or
reinterpret parameters to recover from the mismatch.

## 7. Engineering formulation of fast-state estimation

**[PROPOSED]**

### 7.1 Distinction between input, measurement, unknown and derived value

| Category | Definition | Examples | WP06 treatment |
|---|---|---|---|
| Known operating inputs | Values supplied with the execution request and not declared unknown. | Network ID, topology, curves, constraints, `as_of`, supplied demand/source/speed/state, approved calibration version. | Label `RECEIVED_INPUT`; never label as estimated. |
| Directly measured state quantities | Supported quantities with usable observations after WP05 policy. | Junction pressure, reservoir head, pump/pipe flow, pump power, pipe head loss. | Label `MEASURED`; retain observation ID, sensor, quality and freshness. Do not infer sensor bias. |
| Unknown fast-changing operating conditions | Boundary/control values that define a steady-state candidate but are not supplied or directly observed. | Pump running/non-running, VFD speed ratio, scalar demand/pattern level, source/reservoir head. | Estimate only by deterministic evidence-based selection from an approved candidate space, or abstain. |
| Slow calibrated physical parameters | Approved pipe-resistance and pump-efficiency multiplier values. | WP04 grouped parameters from the approved artifact. | Hold fixed. Never vary in WP06 candidate search. |
| Model-derived quantities | Stage 2 outputs conditional on the selected candidate and fixed parameters. | Unobserved junction heads/pressures, pipe flows/head losses, pump flow/head/power, reservoir outflow, feasibility. | Label `ESTIMATED` only after candidate selection and acceptance; otherwise `UNAVAILABLE`/`FAILED`. |

### 7.2 Unknown operating conditions WP06 is expected to estimate

The following are **[PROPOSED]** fast-condition families that the existing
architecture can represent in a candidate `Network`:

1. **Pump running versus non-running**
   - Domain values: `RUNNING`, `STOPPED`, `STANDBY`
     (`src/ahi/domain/types.py:12-17`).
   - Stage 2 maps only `RUNNING` to open; `STOPPED` and `STANDBY` are closed
     (`src/ahi/simulation/epanet.py:268-278`).
   - Therefore WP06 may estimate running versus non-running. It must not claim
     to distinguish standby from stopped without non-hydraulic evidence.

2. **Variable-speed ratio**
   - `Pump.speed`, `control_mode`, `min_speed` and `max_speed` at
     `src/ahi/domain/models.py:151-189`.
   - Affinity-law basis at `src/ahi/domain/types.py:142-158`.
   - Stage 2 applies speed to WNTR pumps at
     `src/ahi/simulation/epanet.py:268-278`.
   - WP06 may estimate speed from a bounded approved candidate grid when
     head/flow/power evidence is sensitive enough.

3. **Demand level under a known pattern**
   - `Junction.demand_m3_s` at `src/ahi/domain/models.py:65-72`.
   - Stage 2 uses fixed junction demands at
     `src/ahi/simulation/epanet.py:229-233`.
   - WP03 `OperatingPoint.demand_m3_s` represents scalar demand at
     `src/ahi/synthetic/scenarios.py:51-61`.
   - WP06 may estimate an approved scalar demand scale applied to a known
     pattern. It must not independently invent arbitrary per-junction demand
     values without sufficient spatially distributed evidence.

4. **Source/reservoir head**
   - `Reservoir.head_m` at `src/ahi/domain/models.py:88-99`.
   - Stage 2 sets reservoir base head at
     `src/ahi/simulation/epanet.py:227`.
   - A usable reservoir-head observation is a direct measurement because
     `extract_prediction` supports reservoir head at
     `src/ahi/calibration/forward.py:210-220`.
   - If not directly measured, WP06 may infer source head from a bounded
     candidate set when pressure/head/flow evidence is sensitive enough.

5. **Other supported Stage 2 outputs**
   - Junction pressure/head, pipe flow/head loss, pump flow/head/power and
     reservoir outflow are derived quantities once a candidate is selected.
   - They are not separately unknown operating conditions.

### 7.3 Candidate-space contract

**[PROPOSED]**

An admissible fast-condition space must be explicitly declared and approved.
Each variable must have:

- a stable identifier and physical meaning;
- element scope;
- unit;
- allowed values or bounded grid;
- source of the range;
- relation to a Stage 2 `Network` field;
- whether the value is supplied, directly observed or an estimation candidate;
- deterministic ordering key.

The space must never include approved slow calibration parameters. It must not
include values outside Stage 2 domain bounds. Candidate networks are immutable
copies of the calibrated-base network with only declared fast fields changed.

Candidate enumeration is deterministic:

1. generate candidates from the approved declared space;
2. canonicalize each candidate to a stable string;
3. sort by canonical candidate ID;
4. compute a `candidate_network_revision` using `network_revision`;
5. drop structurally invalid candidates before simulation and record why.

No candidate is randomly sampled. No candidate range, step or default is
invented by this specification.

## 8. Proposed no-fit estimation approach

### 8.1 Recommended provisional method — deterministic bounded candidate evidence matching

**[PROPOSED — REQUIRES APPROVAL]**

For each refresh, WP06 evaluates the approved finite candidate space against
causally available observations:

1. Start from the immutable calibrated-base network.
2. Generate fast-condition candidate networks.
3. For each candidate:
   - run Stage 2 once through `EpanetAdapter`;
   - extract predictions using `extract_prediction`;
   - compare predictions only with usable observations;
   - compute residual evidence under the approved scoring policy;
   - run `check_physical_consistency`;
   - retain feasibility, solver status and warnings;
   - reject failed or inconsistent candidates.
4. Rank admissible candidates under the approved evidence comparator.
5. Accept the best candidate only if the approved identifiability rule passes:
   - evidence is sensitive to the variable;
   - the best candidate is distinguishable from the next admissible candidate;
   - required quantities have usable observations;
   - no unresolved conflict, stale-only evidence or sensor-bias confounder
     makes the choice arbitrary;
   - physical consistency and feasibility policy pass.
6. If the rule fails, abstain for the affected operating condition or the
   whole snapshot. Do not average candidates, choose a convenient candidate or
   fall back to a previous value as current truth.

This is state estimation because observations are the evidence used to select
unknown operating conditions. A plain simulation at supplied inputs performs
none of this selection and is not an estimate.

### 8.2 Engineering basis

- The Stage 2 network encodes fast conditions as explicit inputs
  (`Junction.demand_m3_s`, `Reservoir.head_m`, `Pump.state`, `Pump.speed`).
- Stage 2 maps each complete candidate deterministically to hydraulic outputs.
- `extract_prediction` maps supported outputs to the same quantity vocabulary
  as observations (`src/ahi/calibration/forward.py:191-235`).
- WP05 observation policy supplies usable evidence with explicit quality,
  freshness, duplicate and conflict semantics.
- `check_physical_consistency` supplies independent physical checks on the
  simulated candidate (`src/ahi/reconciliation/consistency.py:40-166`).
- Holding approved calibration fixed removes slow parameters from the search,
  preserving the no-fit boundary.

### 8.3 Computational implications

- Cost is one Stage 2 simulation per admissible candidate per refresh.
- Growth is approximately multiplicative in independent candidate dimensions.
- The approved candidate space must therefore be bounded and recorded.
- Repeated candidate evaluations may be cached by deterministic candidate hash
  within one execution; cache keys must include network revision, calibration
  artifact hash and constraints.
- No scheduler, worker or queue exists. A 60-second cadence remains a proposal
  only; overrun behavior is part of the decision register.
- If candidate evaluation cannot finish before the approved freshness boundary,
  the run must not publish stale current truth.

### 8.4 Identifiability and abstention

**[PROPOSED]**

Candidate selection is admissible only under an approved identifiability rule.
The rule must consider:

- observation-to-candidate sensitivity: changing the variable changes supported
  predictions used by the evidence comparator;
- evidence separation: the selected candidate is distinguishable from the next
  admissible candidate under the approved comparator;
- evidence coverage: enough independent usable observations support each
  declared unknown condition;
- confounding: source-head, demand, speed, pump-status and sensor-bias effects
  are not treated as independent when their predicted signatures are not
  distinguishable;
- consistency: failed physical checks, failed feasibility policy or solver
  failure prevents candidate acceptance;
- deterministic tie behavior: unresolved ties abstain or use an explicitly
  approved deterministic tie-break; no silent default wins.

WP06 must invent no numerical sensitivity, residual, separation, observation
count or accuracy threshold. Those values require scientific approval or field
validation.

### 8.5 Use of previous accepted snapshots

**[PROPOSED]**

A previous accepted snapshot is historical evidence, not a fresh measurement.
It may be used only as follows:

1. **Continuity candidate seed** — the previous operating condition may be
   included in the candidate set if its network revision, calibration version,
   policy and candidate schema are compatible.
2. **Deterministic tie-break** — if the approved policy allows, it may break an
   otherwise exact evidence tie, but only after all current-window acceptance
   checks pass. The tie-break and snapshot ID must be recorded.
3. **Diagnostic continuity check** — a large or unexplained jump may be warned
   about or rejected under an approved continuity policy, but the old value is
   never copied forward as current truth.
4. **Stale/historical quantity** — if only the prior snapshot supports a
   value, the quantity must be `STALE_FROM_PRIOR`/historical-only or
   `UNAVAILABLE`; it must not be `MEASURED` or `ESTIMATED` for the current
   `as_of`.

A previous snapshot must not:

- count as an observation;
- fill a missing or invalid observation;
- rescue a non-identifiable candidate;
- override causality or freshness policy;
- become current after a failed or rejected run;
- be used if superseded, incompatible or outside an approved continuity window.

### 8.6 Comparison of possible approaches

| Approach | Technical basis | Limitations / implications | WP06 position |
|---|---|---|---|
| Forward simulation at supplied inputs | Stage 2 is a validated forward solver. | Does not infer unknown inputs; a simulated output at a known input is not state estimation. | Permitted for known inputs, but label `RECEIVED_INPUT`/`SIMULATED`, not an estimated operating condition. |
| Direct observation only | WP05-supported observations measure pressure/head/flow/power/head loss. | Sparse coverage; no direct state/speed/demand/source-head observation in current contracts; no unobserved inference. | Retain as `MEASURED` evidence; insufficient by itself for full state. |
| Deterministic bounded candidate evidence matching | Stage 2 maps each candidate input set to observable hydraulic outputs; observations select among candidates. | Simulations scale with candidate count; identifiable only within declared space; confounding can force abstention. | **Provisional recommendation**, pending approval of candidate spaces, comparator, separation and continuity rules. |
| WP04-style least-squares/Jacobian over fast variables | Finite-difference sensitivities exist in WP04 for slow grouped parameters. | Current sensitivity and `fit_parameters` paths are built for `CalibrationParameter`; they would refit slow parameters or require new fast-variable derivatives and identifiability contracts. Step-size and EPANET precision limits documented in WP04. | Not authorized in ordinary WP06 refresh. Could be separately proposed as a new fast-state estimator, not by calling frozen WP04 fitting. |
| Recursive Bayesian/Kalman or learned observer | Requires state-transition, process-noise, measurement-noise and uncertainty models. | No temporal hydraulic state model, no uncertainty contract, no learned model release; belongs with WP07–WP09 research/validation. | Out of current scope; would require new evidence, capabilities and approval. |
| Full continuous nonlinear optimization over fast conditions | Could minimize a residual over bounded fast variables. | Requires approved objective, bounds, optimizer, local-minimum handling and identifiability rules; risks a false point estimate when underdetermined. | Deferred; must not reuse `fit_parameters` on slow parameters. Any future proposal needs its own engineering justification. |

## 9. Proposed no-fit refresh workflow

**[PROPOSED]**

1. **Receive versioned inputs**
   - base network and base network revision;
   - operating window, known boundary conditions and controls;
   - explicitly declared unknown fast-condition families;
   - approved calibration artifact version;
   - observation batch with event and arrival timestamps;
   - execution policy including `as_of`;
   - optional prior accepted snapshot.

2. **Verify calibration compatibility**
   - apply all artifact checks in section 6;
   - reject on mismatch;
   - never fit or retune slow parameters.

3. **Apply approved calibration without fitting**
   - build the approved values mapping from accepted estimates;
   - call `apply_proposal(base_network, parameters, values)`;
   - obtain an immutable calibrated-base `Network`;
   - record base and calibrated-base `network_revision` values.

4. **Construct the causal observation window**
   - event time is authoritative for physical state;
   - arrival time is availability only;
   - exclude `event_timestamp > as_of`;
   - exclude `arrival_timestamp > as_of` when required;
   - exclude observations outside the configured window;
   - sort deterministically before assessment;
   - use no hidden truth.

5. **Apply WP05 observation policy without reconciliation**
   - call `assess_observations()`;
   - call `usable_observations()`;
   - preserve statuses/reasons for missing, masked, outage, invalid, stale,
     late, future-arrival, duplicate, conflicting and inapplicable observations;
   - do not average, majority-select or otherwise repair conflicts.

6. **Generate admissible fast-condition candidates**
   - include only approved candidate families and bounds;
   - include prior snapshot only under section 8.5;
   - construct immutable candidate networks with only declared fast fields
     changed;
   - never vary approved slow parameters;
   - record candidate IDs and revisions.

7. **Run Stage 2 hydraulic simulation per candidate**
   - call `EpanetAdapter.simulate(candidate_network, constraints)` through the
     existing simulation boundary;
   - preserve solver, provenance, warnings and feasibility diagnostics;
   - catch `ValidationError`/`SimulationError` and mark candidate failed;
   - do not relax constraints to rescue a candidate.

8. **Use observations as estimation evidence**
   - extract candidate predictions with `extract_prediction()`;
   - compare predictions with usable observations;
   - compute approved residual evidence;
   - apply `check_physical_consistency()` and feasibility policy;
   - rank admissible candidates deterministically.

9. **Apply identifiability and abstention**
   - select a candidate only if the approved identifiability rule passes;
   - abstain for ambiguous, insensitive, confounded or unsupported conditions;
   - never fabricate demand, speed, state or source head to complete the state.

10. **Classify current-state quantities**
    - directly measured: usable observation retained with its evidence;
    - estimated: Stage 2-derived value conditional on the selected candidate;
    - received input: supplied value explicitly labelled as input;
    - stale, unavailable, invalid, conflicting, duplicate, non-identifiable,
      physically inconsistent or failed: explicit non-current statuses;
    - unsupported quantities remain unavailable;
    - no value is fabricated to complete the network.

11. **Validate the state**
    - apply the approved current-state acceptance policy;
    - do not require WP05 withheld calibration validation for ordinary refresh;
    - do not infer approval from WP05 `RECONCILED`;
    - do not update slow parameters or learned weights.

12. **Create an immutable WP06 snapshot**
    - use WP06-owned contracts only;
    - include `as_of`, state timestamp, window, revisions, calibration version,
      candidate evaluations, selected candidate, observation IDs, assessments,
      quantities, checks, warnings, reasons and provenance;
    - make serialization deterministic and JSON-able.

13. **Publish only when eligible**
    - require accepted WP06 status, non-stale result, compatible versions,
      passing acceptance checks and an optimistic version check;
    - if ineligible, retain diagnostics and leave the accepted-state pointer
      unchanged.

## 10. Fast state versus slow parameters

### Physical network parameters (slow)

**[EXISTING]** WP04 calibrates only grouped `pipe_resistance_multiplier` and
`pump_efficiency_multiplier` parameters with explicit bounds, eligibility and
evidence. WP05 can fit these parameters during reconciliation when given a
parameter set.

**[PROPOSED]** Slow parameters are approved local calibration artifacts. They
change only through an explicit calibration review workflow that has informative
evidence, identifiability support, withheld validation where required, and an
approval record. WP06 ordinary state refresh must consume an approved parameter
version; it must not silently retune or overwrite it.

### Dynamic hydraulic state (fast)

**[PROPOSED]** Fast state includes time-varying operating conditions and
quantities: pump operating status, VFD speed, demand level, source head,
junction pressure/head, pipe flow/head loss, pump flow/head/power and
feasibility/consistency summaries as supported by Stage 2/WP05.

The architecture's initial 60-second cadence is a **proposal/default candidate**,
not a universal requirement and not a claim that a runtime exists.

### Healthy reference

**[PROPOSED]** A healthy reference parameter set/network baseline is a separate,
versioned artifact. Adaptive/current local parameters may diverge from it, but
adaptation must never overwrite the healthy reference. State snapshots must record
which parameter version was used so degradation is auditable.

### Shared learned weights

**[PROPOSED]** No shared learned weights exist in WP06. Any future learned model
is offline-researched and independently validated before release. No uncontrolled
live retraining.

### Ownership and version boundaries

| Artifact | Owner | Update rule |
|---|---|---|
| Network graph revision | Asset/topology authority (outside WP06) | Immutable once referenced; new revision ID for any topology/asset change. |
| Healthy reference parameters | Engineering baseline authority | Manual/versioned; never overwritten by adaptation. |
| Approved local calibration version | Calibration review process (WP04/WP06 boundary) | Changes only after explicit review/approval. WP06 does not write it. |
| Fast-condition candidate space | Engineering approval + WP06 configuration | Versioned; changes require approval because they define what can be inferred. |
| Fast state snapshot | WP06 estimator | New immutable snapshot per accepted/rejected run; never mutate prior snapshots. |
| Shared learned weights | Offline ML release process | No WP06 writes. |

## 11. Causal observation rules

WP06 reuses WP05 semantics and must not silently reinterpret them.

### Existing WP05 semantics to preserve

- **Event time** (`event_timestamp`) is when the physical observation occurred.
- **Arrival time** (`arrival_timestamp`) is when it became available.
- **`FreshnessPolicy.as_of`** is the decision-time cutoff.
- Future event observations are excluded (`event_time_in_future` / source policy
  `event_after_as_of`).
- Future arrival observations are excluded when required (`arrival_after_as_of`).
- Stale observations are excluded by age (`observation_too_old`).
- Missing/masked/outage/unavailable/invalid observations are excluded with
  existing reasons.
- Conflicts are assessed before same-sensor duplicates; physical identity key is
  `(scenario_id, configuration_id, event_timestamp, element_type, element_id,
  quantity, unit)`.
- Duplicate same-sensor repeats keep lexicographically first observation ID.
- Unsupported units/quantities/elements are inapplicable, not fabricated.
- No hidden truth is used.

### WP06 causal/window rules

**[PROPOSED]**

- Default window is `[as_of - window_duration_s, as_of]` by event time.
- An observation is eligible only if `event_timestamp <= as_of` and
  (`arrival_timestamp <= as_of` or arrival not required by policy).
- Late-arriving observations (`arrival > event_timestamp`) may be used only for a
  run whose `as_of` permits that arrival; they must never overwrite a newer
  physical state.
- Out-of-order arrivals are sorted deterministically before assessment by
  `(event_timestamp, arrival_timestamp, sensor_id, observation_id)`.
- Replay uses the same `as_of`, window, policy, calibration version, candidate
  space and input set to produce identical output.
- Observation-window boundaries are inclusive of start/end only by explicit
  policy; the default is start-inclusive, end-inclusive at `as_of` because
  `FreshnessPolicy` compares age to `max_age_s`.
- The state timestamp is the snapshot's `as_of` decision time, not the latest
  arrival and not wall-clock "now".

## 12. Observability and abstention

**[PROPOSED]** WP06 must not invent values for quantities or operating
conditions that cannot be supported by available evidence.

Use WP04/WP05 safeguards only in roles consistent with no-fit refresh:

- `assess_observations` / `usable_observations` for causal evidence quality;
- `check_physical_consistency`, `SimulationResult.feasibility` and solver
  diagnostics for physical plausibility;
- structured status/reason vocabulary for explicit abstention;
- `assess_observability` / `assess_post_fit_identifiability` only as advisory
  diagnostics if approved; they are parameter-identifiability tools for slow
  parameters, not WP06 fast-state acceptance gates.

### Quantity and operating-condition classes

| Class | Meaning |
|---|---|
| Directly measured | Usable observation value retained as evidence. |
| Estimated | Model-derived value conditional on the selected fast-condition candidate and fixed approved parameters. |
| Estimated condition | Fast operating condition selected from an approved candidate space by observation evidence. |
| Received input | Value supplied by the caller and not inferred. |
| Stale | Known value exists but is outside freshness policy for `as_of`; not current. |
| Stale from prior | Value exists only in a previous accepted snapshot; historical evidence only. |
| Unavailable | No supported evidence/model path; explicitly unknown. |
| Invalid | Present but unusable due to quality/unit/value/source rule. |
| Duplicate | Same-sensor repeat excluded by deterministic keeper policy. |
| Conflicting | Same physical identity has irreconcilable readings; all members excluded. |
| Ambiguous / non-identifiable | Multiple candidates remain indistinguishable under approved policy. |
| Confounded | Candidate effects cannot be separated from sensor bias, demand or fixed-parameter mismatch. |
| Physically inconsistent | Computed/observed state violates physical or configured checks. |
| Failed estimation | Solver/runtime/evaluation failure prevented a trustworthy value. |

A quantity or condition may be unavailable even when another quantity in the
same network is estimable.

### No WP05 acceptance substitution

**[PROPOSED — HARD RULE]**

- WP05 `ReconciliationResult` is diagnostic input only.
- WP05 `RECONCILED` must not be used as a WP06 current-state acceptance status.
- WP06 must define and own its snapshot status and acceptance contract.
- WP05 withheld-validation semantics at
  `src/ahi/reconciliation/types.py:349-355` do not apply to ordinary no-fit
  refresh unless separately adopted by an approved WP06 policy.

### Existing limitations inherited

- WP05 does not estimate sensor bias; a constant pressure bias can be absorbed.
- `RECONCILED` does not prove sensor-bias absence.
- No calibrated uncertainty intervals exist.
- Hydraulic foundation is steady-state DDA only.
- No field validation has been completed.
- WP05 direct `reconcile` metadata hardcodes `test_split_used=false`; WP06 must
  not interpret it as proof of isolation.
- Direct WP05 callers are responsible for withheld-set disjointness; WP06 does
  not inherit proof of disjointness.

## 13. Proposed WP06 state snapshot and acceptance contracts

No WP06 snapshot contract exists. The following is **[PROPOSED]**.

```python
StateSnapshotStatus = {
    "ACCEPTED", "REJECTED", "FAILED", "STALE_INPUT", "INSUFFICIENT_EVIDENCE",
    "NON_IDENTIFIABLE", "AMBIGUOUS"
}

StateQuantityStatus = {
    "MEASURED", "ESTIMATED", "RECEIVED_INPUT", "STALE", "STALE_FROM_PRIOR",
    "UNAVAILABLE", "INVALID", "DUPLICATE", "CONFLICTING", "NON_IDENTIFIABLE",
    "AMBIGUOUS", "CONFOUNDED", "PHYSICALLY_INCONSISTENT", "FAILED"
}

OperatingConditionCandidate(
    candidate_id: str,
    pump_states: tuple[tuple[str, str], ...],
    speeds: tuple[tuple[str, float], ...],
    demands: tuple[tuple[str, float], ...],
    source_heads: tuple[tuple[str, float], ...],
    candidate_network_revision: str,
    canonical_representation: str,
)

OperatingConditionEstimate(
    condition_id: str,
    condition_kind: str,
    element_type: str,
    element_id: str,
    status: StateQuantityStatus,
    value: float | str | None,
    unit: str,
    selected_candidate_id: str | None,
    source_observation_ids: tuple[str, ...],
    method: str,
    warnings: tuple[str, ...],
    reason: str | None,
)

CandidateEvaluation(
    candidate_id: str,
    status: StateSnapshotStatus,
    simulation: SimulationResult | None,
    predictions: tuple[tuple[str, float | None], ...],
    residuals: tuple[tuple[str, float | None], ...],
    evidence_summary: tuple[tuple[str, str], ...],
    consistency_checks: tuple[ConsistencyCheck, ...],
    feasibility: FeasibilityReport | None,
    warnings: tuple[str, ...],
    failure: tuple[str, str] | None,
)

StateQuantity(
    quantity: str,
    element_type: str,
    element_id: str,
    status: StateQuantityStatus,
    value: float | None,
    unit: str,
    event_timestamp: datetime | None,
    source_observation_ids: tuple[str, ...],
    method: str,
    quality: str,
    freshness_s: float | None,
    applicable: bool,
    warnings: tuple[str, ...],
    reason: str | None,
)

StateSnapshot(
    snapshot_id: str,
    network_id: str,
    base_network_revision: str,
    calibrated_base_network_revision: str,
    selected_candidate_network_revision: str | None,
    calibration_artifact_id: str,
    calibration_version: str,
    as_of: datetime,
    state_timestamp: datetime,
    window_start: datetime,
    window_end: datetime,
    received_operating_inputs: tuple[tuple[str, str, str], ...],
    observation_ids: tuple[str, ...],
    observation_assessments: tuple[ObservationAssessment, ...],
    candidate_space_version: str,
    candidate_evaluations: tuple[CandidateEvaluation, ...],
    selected_candidate_id: str | None,
    next_candidate_id: str | None,
    operating_condition_estimates: tuple[OperatingConditionEstimate, ...],
    quantities: tuple[StateQuantity, ...],
    consistency_checks: tuple[ConsistencyCheck, ...],
    feasibility: FeasibilityReport | None,
    solver: SolverInfo | None,
    approval_identity: ApprovalIdentity | None,
    previous_snapshot_id: str | None,
    continuity_prior_used: bool,
    supersedes_snapshot_id: str | None,
    status: StateSnapshotStatus,
    publishable: bool,
    stale: bool,
    warnings: tuple[str, ...],
    rejection_reasons: tuple[str, ...],
    provenance: tuple[tuple[str, str], ...],
    dependency_versions: tuple[tuple[str, str], ...],
)
```

### Contract rules

- `snapshot_id` is deterministic from canonical inputs (base revision,
  calibrated-base revision, selected candidate revision, calibration
  version/artifact hash, `as_of`, window, policy hash, candidate-space version,
  input observation IDs and prior snapshot ID when used).
- `network_id` and revisions are immutable references.
- `state_timestamp == as_of` for decision-time snapshots.
- `received_operating_inputs` preserves caller-supplied values; they are never
  silently promoted to estimates.
- Every `selected_candidate_id` must refer to a recorded candidate evaluation.
- A failed candidate cannot be selected.
- `next_candidate_id` records the runner-up used by the approved identifiability
  rule; if none exists, the reason is explicit.
- `operating_condition_estimates` record inferred fast conditions separately
  from derived `quantities`.
- `observation_ids` and per-quantity `source_observation_ids` preserve evidence.
- `publishable` is true only for `ACCEPTED`, non-stale, physically valid,
  version-compatible snapshots.
- Rejected/failed/non-identifiable snapshots retain diagnostics but are never
  published as current truth.
- No uncertainty interval or confidence score field is added.
- No WP05 `ReconciliationResult` or `RECONCILED` field is required for acceptance.
- Serialization must be JSON-able and deterministic (`to_dict()`).

### Proposed acceptance contract

**[PROPOSED]**

A snapshot may be accepted only when:

- calibration compatibility passed;
- observation policy produced usable causal evidence;
- the candidate space was approved, complete and deterministic;
- a candidate was selected from observation evidence, not merely supplied;
- Stage 2 simulation succeeded for the selected candidate;
- observed-vs-predicted comparisons satisfy the approved policy;
- physical consistency checks pass;
- feasibility/solver diagnostics satisfy the approved policy;
- approved identifiability/separation requirements pass;
- no forbidden fitting call occurred;
- no future-arrival or hidden-truth observation was used;
- previous-state continuity did not substitute for current evidence;
- standby was not claimed as distinguishable from stopped without evidence;
- the record is deterministic and complete.

No numerical threshold, sensor accuracy, minimum observation count or field
performance claim is defined by this specification. Any such value requires
scientific approval or field validation.

## 14. Explicit capability boundary

### 14.1 What WP06 can estimate

**[PROPOSED — conditional on approved candidate spaces and evidence]**

- Pump **running versus non-running** status when observations are sensitive
  enough.
- VFD **speed ratio** within an approved bounded grid when supported by
  head/flow/power evidence.
- **Scalar demand level / pattern scale** when the demand distribution pattern
  is known and observations are sensitive enough.
- **Source/reservoir head** when a bounded candidate set and supporting
  pressure/head/flow evidence exist.
- Model-derived hydraulic quantities at the selected candidate: junction
  pressure/head, pipe flow/head loss, pump flow/head/power and reservoir
  outflow, labelled `ESTIMATED`.

### 14.2 What WP06 can only measure or receive as an input

- Directly measured supported quantities: pressure, head, flow, power and head
  loss from usable observations.
- Supplied fast inputs: any demand, source head, speed or pump state explicitly
  supplied by the caller and declared as known; label `RECEIVED_INPUT`.
- Approved slow calibration parameters and their artifact version.
- Network topology, curves, efficiency envelopes and motor/drive boundaries.
- Boundary constraints, `as_of`, window and policy configuration.
- Solver status and warnings from Stage 2.
- Prior accepted snapshots as historical/continuity evidence only.

### 14.3 What WP06 cannot currently estimate

- Slow calibrated physical parameters in the ordinary refresh path.
- Sensor bias. WP04/WP05 diagnose confounding but do not estimate bias.
- `STANDBY` versus `STOPPED` from hydraulics alone; Stage 2 closes both.
- Arbitrary independent per-junction demands without a declared pattern and
  sufficient distributed evidence.
- Pump speed or status with no sensitive supported observations.
- Source head when it is confounded with unobserved demand, bias or parameter
  mismatch and no separating evidence exists.
- Electrical motor/drive efficiencies; Stage 2 requires them as explicit
  boundaries (`src/ahi/domain/models.py:196-213`).
- Tanks, valves, pressure-driven demand, transients, surge or water quality.
- Future or hidden-truth operating conditions.
- Uncertainty intervals or confidence scores.
- Field accuracy, sensor accuracy or generalization claims.

### 14.4 Additional evidence or capabilities required

To expand the estimable set, the following would be required and separately
approved:

- direct telemetry/controller evidence for pump status, speed, demand and
  source-head setpoints;
- observation types for quantities currently outside
  `src/ahi/reconciliation/types.py:27-33`;
- broader sensor coverage with demonstrated sensitivity to the target variable;
- an explicit bias/noise model if sensor bias is to be estimated;
- a fast-variable sensitivity or Jacobian capability with its own identifiability
  contract if continuous optimization is proposed;
- an approved uncertainty estimator before any interval or confidence claim;
- a dynamic state-space model before recursive filtering claims;
- field validation before any field-performance claim;
- a revised Stage 2 capability before tanks, valves, PDD or transient claims.

## 15. Continuous execution policy

**[PROPOSED]** WP06 execution policy (design only):

- **Cadence**: configurable `cadence_s`; default candidate 60 s (architecture
  proposal), minimum/maximum set by deployment policy.
- **Window**: configured `window_duration_s` ending at `as_of`. Overlapping
  windows are allowed by default for continuity; non-overlapping windows are an
  alternative for strict batching. Decision required.
- **Ordering**: runs ordered by `as_of`; observations and candidates sorted
  deterministically.
- **Overrun**: if computation exceeds cadence, do not publish a late/stale result
  as current. Mark run `STALE_INPUT`/`FAILED` by policy, record overrun, and start
  next run from next scheduled `as_of` (no backfill mutation of accepted current
  state).
- **Retry**: retry only idempotent runs with identical inputs; never retry by
  relaxing validation/freshness/identifiability/acceptance constraints.
- **Candidate budget**: evaluation count must be bounded by approved policy.
- **No runtime claim**: no scheduler, queue, worker, API or database exists now.

## 16. Stale-result protection

**[PROPOSED]**

- A result is stale when its `as_of` is older than the latest accepted
  `as_of`, or when input freshness checks fail for the target window.
- Publication requires optimistic version check:
  `previous_snapshot_id == current_accepted_snapshot_id` at publish time.
- An older computation completing late must not replace a newer accepted state.
- Failed/rejected/non-identifiable/unavailable runs preserve the previous
  accepted snapshot as historical reference only; the current-state pointer is
  unchanged.
- Scenario jobs may read immutable snapshots but cannot obtain a mutable live
  pointer.

## 17. Scenario isolation

**[PROPOSED]**

- Scenario jobs accept only immutable snapshot IDs/revisions and cloned network
  inputs.
- Scenario execution context is `mode="scenario"` and cannot call publish/live
  mutation paths.
- All scenario outputs carry `scenario_id`, source `snapshot_id`, graph/calibration
  revisions and selected candidate ID, and are stored separately from live
  accepted state.
- WP06 provides state snapshots as inputs to scenario evaluation; WP10 owns
  scenario feasibility and decision ranking.
- Re-running a scenario with identical snapshot/input/config yields identical
  outputs.

## 18. Proposed package structure

No package is created now. Proposed structure after approval:

```text
src/ahi/state_estimation/
  __init__.py              # Public WP06 contracts only.
  types.py                 # Snapshot/candidate/quantity/status contracts.
  approved_calibration.py  # Approved artifact contract, loader and compatibility.
  window.py                # Causal window selection and deterministic ordering.
  eligibility.py           # Public WP05 assessment adapter; no reinterpretation.
  compatibility.py         # Graph/calibration/previous-state compatibility.
  candidates.py            # Approved fast-condition candidate space and ordering.
  estimator.py             # No-fit candidate evaluation and evidence selection.
  acceptance.py            # Identifiability/separation/abstention policy.
  publisher.py             # Publish eligibility and stale-result protection.
  replay.py                # Deterministic replay helpers for tests/audit.
```

| Module | Responsibility | Inputs | Outputs | Reused existing | New required |
|---|---|---|---|---|---|
| `types.py` | Snapshot/candidate/quantity contracts | primitive fields, WP05/WP04/Stage 2 results | typed immutable contracts | WP05/WP04/Stage 2 result types | WP06 snapshot IDs, statuses, candidate records |
| `approved_calibration.py` | Define and load approved artifact | `CalibrationParameter`, `ParameterEstimate`, `CalibrationResult`, approval metadata | immutable approved artifact + compatibility result | `CalibrationParameter`, `ParameterEstimate`, `CalibrationStatus`, `network_revision`, `validate_parameter_targets` | artifact schema, approval identity, registry interface |
| `window.py` | Build causal window by event/arrival/as_of | observations, as_of, window config | ordered observations/window metadata | `FreshnessPolicy` semantics | window boundary policy |
| `eligibility.py` | Apply WP05 observation policy | window observations, config, elements | `ObservationAssessment`s, usable set | `assess_observations`, `usable_observations`, `network_elements_from_windows` | none |
| `compatibility.py` | Check graph/calibration/snapshot compatibility | network revision, artifact, previous snapshot | compatibility result/reasons | `network_revision`, `validate_parameter_targets` | revision/version registries |
| `candidates.py` | Enumerate fast-condition hypotheses | approved candidate space, calibrated network, prior | immutable candidate networks | domain `Network`/`Pump`/`Junction`/`Reservoir` contracts | candidate schema, canonical ordering |
| `estimator.py` | Evaluate candidates and select condition | candidates, observations, adapter | candidate evaluations, selected candidate | `apply_proposal`, `extract_prediction`, `check_physical_consistency`, `EpanetAdapter` | no-fit evidence matching and classification |
| `acceptance.py` | Apply identifiability/abstention rules | evaluations, policy | accept/abstain decision + reasons | structured status vocabulary | comparator, separation, coverage policy |
| `publisher.py` | Guard publication | candidate snapshot, latest accepted pointer | publish decision | none | atomic version-check interface |
| `replay.py` | Deterministic replay | recorded inputs/config | replayed snapshot/comparison | deterministic WP03/WP05 patterns | replay fixture format |

**[PROPOSED]** WP06 must not import `wntr`. The existing architectural test at
`tests/test_architecture.py:24-30` requires WNTR imports to be confined to
`src/ahi/simulation/epanet.py`.

## 19. Testing strategy

No tests are added now. Proposed tests after approval:

- `tests/test_state_estimation_contracts.py` — snapshot/candidate/quantity
  contract, serialization, status invariants.
- `tests/test_state_estimation_no_fit.py` — assert that the refresh path does not
  call `reconcile`, `reconcile_from_dataset`, `calibrate`, `fit_parameters` or
  `default_parameters`.
- `tests/test_state_estimation_not_forward_only.py` — assert that a simulation
  at supplied inputs is labelled `RECEIVED_INPUT`/`SIMULATED`, not an estimated
  operating condition.
- `tests/test_state_estimation_candidates.py` — deterministic candidate
  generation, canonical ordering, candidate revisions, invalid candidate rejection.
- `tests/test_state_estimation_operating_conditions.py` — running/non-running,
  VFD speed, scalar demand and source-head estimation on controlled synthetic
  fixtures.
- `tests/test_state_estimation_abstention.py` — indistinguishable candidates,
  insensitive variables, conflicts, stale-only evidence and confounding produce
  explicit abstention.
- `tests/test_state_estimation_standby.py` — assert standby versus stopped is not
  claimed from hydraulics alone.
- `tests/test_state_estimation_approved_calibration.py` — artifact completeness,
  approval identity, version, base revision, bounds, targets and rejection cases.
- `tests/test_state_estimation_window.py` — event/arrival/as_of windows,
  deterministic ordering, replay.
- `tests/test_state_estimation_previous_state.py` — prior snapshot may seed or
  tie-break only under policy and never becomes a fresh measurement.
- `tests/test_state_estimation_end_to_end.py` — valid no-fit estimation, partial
  observability, physical inconsistency, solver failure handling.
- `tests/test_state_estimation_publish.py` — stale-result protection, version
  compatibility, no live overwrite.
- `tests/test_state_estimation_scenarios.py` — immutable scenario snapshots.
- `tests/state_estimation_support.py` — deterministic fixtures using existing
  WP03/WP05 support patterns.

Deterministic fixtures should reuse `SMALL_CONFIG`-style synthetic datasets with
fixed seeds and no hidden-truth leakage. Negative cases include future events,
future arrivals, late arrivals after cutoff, stale data, masked/outage/missing,
invalid units/values, duplicates, conflicts, solver failure injection via test
adapter, incompatible graph/calibration/snapshot versions, overrun/stale
publish attempts, candidate ambiguity and fixed slow parameters.

No test may assert a new numerical accuracy threshold, sensor accuracy, minimum
observation count or field performance claim.

## 20. Acceptance criteria

Future implementation may be accepted only when:

1. **No-fit architecture**: ordinary refresh never calls `reconcile()`,
   `reconcile_from_dataset()`, `calibrate()`, `fit_parameters()` or
   `default_parameters()`.
2. **Actual estimation**: observations participate in selecting unknown fast
   operating conditions; a forward simulation at supplied inputs is not labelled
   as an inferred state.
3. **Permitted reuse only**: WP06 uses only the public allowlist from section 4.1
   for WP05/WP04/Stage 2 composition.
4. **Approved calibration**: refresh consumes an immutable approved artifact with
   definitions, estimates, approval identity, version, base network revision and
   provenance.
5. **Slow parameters fixed**: candidate evaluation never varies approved
   calibration parameters.
6. **Candidate determinism**: approved candidate spaces produce deterministic,
   canonical, immutable candidate networks and revisions.
7. **Compatibility rejection**: any calibration, graph or version mismatch is
   rejected without fitting.
8. **Replay determinism**: identical inputs/config/as_of produce byte-identical
   snapshot `to_dict()`.
9. **Causal event time**: event time is authoritative; state timestamp is `as_of`.
10. **Arrival cutoff**: observations arriving after `as_of` are excluded from that
    run.
11. **Out-of-order** arrivals are handled deterministically.
12. **Late observations** never overwrite newer physical states.
13. **Missing/stale/invalid/duplicate/conflicting** observations preserve WP05
    status/reason semantics.
14. **Fast-condition abstention**: ambiguous, insensitive, confounded or
    unsupported conditions are not assigned current values.
15. **Standby/stopped honesty**: WP06 does not claim to distinguish standby from
    stopped from Stage 2 hydraulics alone.
16. **Previous-state boundary**: prior snapshots are never fresh measurements or
    sole evidence for acceptance.
17. **Partial observability** yields per-quantity availability, not global
    fabrication.
18. **WP06 acceptance is independent**: WP05 `ReconciliationResult` and
    `RECONCILED` are not used as WP06 current-state acceptance.
19. **Physical consistency** failures prevent acceptance.
20. **Stage 2 boundary** is preserved; no WNTR import or second solver exists
    outside the existing adapter.
21. **Calibration version change** prevents incompatible reuse and is recorded.
22. **Graph revision change** invalidates previous-state compatibility.
23. **Stale computation** cannot replace a newer accepted state.
24. **Failed estimation** preserves previous accepted snapshot without presenting
    it as current truth.
25. **Provenance** includes observation IDs, revisions, calibration version,
    candidate evaluations, selected candidate, solver, dependency and policy
    metadata.
26. **Scenario isolation** uses cloned/versioned snapshots and never mutates live
    state.
27. **No leakage**: no hidden truth or future observations used.
28. **No automatic calibration/weight updates** occur in refresh path.
29. **No invented thresholds**: no new residual threshold, sensor accuracy,
    minimum observation count or field performance claim is introduced.
30. **Successive steady-state estimates**: documentation and tests do not claim
    transient hydraulic simulation.
31. **Frozen-stage integrity**: Stage 2/WP03/WP04/WP05 unchanged and their
    regression suites still pass.

## 21. Limitations

- WP06 represents **successive steady-state estimates**, not transient hydraulic
  simulation, temporal hydraulics or real-time dynamic state propagation.
- Inherits WP05 limitations: no sensor-bias estimation, no calibrated uncertainty
  intervals, no proof of bias absence from `RECONCILED`, steady-state DDA only.
- Inherits Stage 2 limitations: Swamee–Jain friction, three-point pump-curve
  power-law behavior, no PDD/tanks/valves/transients/surge/water quality.
- Sensor bias is not estimated; a constant pressure bias can still be absorbed.
- Stage 2 cannot distinguish `STOPPED` from `STANDBY` hydraulically.
- Fast-condition estimation is limited to the approved candidate space; values
  outside it cannot be inferred.
- No field validation and no live SCADA/telemetry integration.
- No PLC/VFD writes or automatic equipment control.
- No production runtime, queue, database, API or frontend.
- Current repo has no state snapshot/version registry implementation.
- Current repo has no approved-calibration registry or immutable graph registry.
- No uncertainty interval is reported.
- Direct WP05 metadata cannot prove split isolation; withheld-disjointness is
  caller-managed.
- Numerical acceptance thresholds, sensor accuracy, minimum observation counts
  and field performance targets require separate scientific approval or field
  validation.

## 22. Decision register

### 22.1 Decisions that must be approved before implementation

| ID | Decision | WP06 position pending approval |
|---|---|---|
| D-01 | **Approved-calibration artifact schema and source of truth.** | Must be approved. Artifact must include `CalibrationParameter` definitions, accepted `ParameterEstimate`s, approval identity, immutable version, base network revision and provenance/dependency metadata. |
| D-02 | **Minimum evidence for current-state estimation.** | Must be approved. WP06 must not publish current estimates without an approved evidence rule. No minimum count is invented. |
| D-03 | **Publication policy for partial states.** | Must be approved. Recommended: snapshots may record unavailable quantities, but publication with unavailable quantities requires explicit approval. |
| D-04 | **Current-state validation policy.** | Must be approved. Proposed: observation-policy results, candidate evidence, observed-vs-predicted comparisons, physical consistency, feasibility and solver diagnostics; no WP05 withheld-calibration requirement by default. |
| D-05 | **Residual and consistency threshold ownership.** | Must be approved before implementation. This specification defines no numerical residual threshold, sensor accuracy, minimum observation count or field performance claim. |
| D-06 | **Feasibility policy.** | Must be approved. Determine whether all feasibility violations block publication or only specified classes; pump-envelope violations are already represented as failed checks by WP05. |
| D-07 | **Graph revision semantics.** | Must be approved. Recommended: record base, calibrated-base and selected candidate network revisions. |
| D-08 | **Parameter observability diagnostics role.** | Must be approved. Recommended: advisory only; `assess_post_fit_identifiability` must not be a no-fit acceptance gate. |
| D-09 | **Previous-state carry-forward representation.** | Must be approved. Recommended: historical/stale-only metadata; never silently promote an old value to current truth. |
| D-10 | **Publication/version-check contract.** | Must be approved. Recommended: optimistic check against current accepted snapshot ID before publish. |
| D-11 | **Scenario isolation boundary.** | Must be approved. Scenario jobs must not access live publish paths or mutable current-state pointers. |
| D-12 | **No-fit boundary enforcement.** | Established by this refinement; acceptance must verify forbidden calls are absent from the refresh path. |
| D-13 | **Effective-network simulation constraints.** | Must be approved if constraints can affect acceptance. Default `FeasibilityConstraints` is the conservative starting point; any change must be recorded. |
| D-14 | **Fast-condition candidate space.** | Must be approved. Define which pump state, speed, demand and source-head variables are candidate unknowns, their element scope, bounds/grid and provenance. |
| D-15 | **Evidence comparator and identifiability rule.** | Must be approved. Define how candidates are ranked and how the best candidate must be separated from alternatives; no numerical rule is invented here. |
| D-16 | **Standby/stopped policy.** | Must be approved. Recommended: estimate running versus non-running only; distinguish standby from stopped only with non-hydraulic evidence. |
| D-17 | **Demand parameterization.** | Must be approved. Recommended: scalar scale over a known pattern; arbitrary per-junction demand inference is not authorized. |
| D-18 | **Previous-state tie-break policy.** | Must be approved. Continuity may seed candidates; using the prior to break an evidence tie must be explicitly authorized and recorded. |
| D-19 | **Candidate computational budget.** | Must be approved before implementation. No candidate count or cadence is asserted by this specification. |
| D-20 | **Continuous fast-state refinement.** | Must be approved separately. No gradient/least-squares fast-state optimizer is authorized by this specification. |

### 22.2 Decisions that can remain configurable or be deferred

| ID | Decision | Deferred/configurable position |
|---|---|---|
| D-21 | **Cadence and window duration.** | 60 s is a proposal only. Exact cadence, window duration and overlap policy are configurable after approval. |
| D-22 | **Arrival/window boundary details.** | Causal rule is fixed; inclusive boundary details remain configurable within the approved policy. |
| D-23 | **Overrun behavior.** | Skip, mark stale, failed or defer; must not publish stale current truth. Exact policy can be configured. |
| D-24 | **Publisher/store backend.** | In-memory test interface is acceptable initially; persistence is deferred and must not introduce a database claim. |
| D-25 | **Scenario result storage backend.** | Can be deferred; source snapshot, candidate, graph and calibration revisions must still be recorded. |
| D-26 | **Replay fixture format.** | Can be deferred to implementation/testing after core contracts are approved. |
| D-27 | **Dependency metadata collection details.** | Format can be configured; provenance fields are required. |
| D-28 | **Runtime scheduler/API/UI.** | Out of WP06 scope; deferred to platform work packages. |
| D-29 | **Fast-variable sensitivity implementation.** | Deferred unless continuous refinement is approved; would require its own identifiability contract. |
| D-30 | **Additional sensor/telemetry contracts.** | Deferred; required before any currently unsupported quantity can be estimated directly. |

### 22.3 Previously recorded open decisions resolved by this refinement

- **WP05/WP06 mode split**: resolved architecturally as **no-fit WP06 refresh**.
  WP05 `reconcile` remains frozen and is not the ordinary WP06 path.
- **Approved calibration application**: resolved through the proposed artifact and
  `apply_proposal`, subject to artifact approval.
- **Public reuse boundary**: resolved through the allowlist in section 4.1 and
  the forbidden-call list in section 4.2.
- **WP05 acceptance substitution**: resolved as forbidden; WP06 owns acceptance.
- **Forward simulation versus estimation**: resolved as a hard distinction; WP06
  must estimate unknown fast conditions from observation evidence or abstain.
- **Slow versus fast unknowns**: resolved; slow parameters are fixed artifact
  inputs, fast conditions are bounded candidates.

## 23. Implementation sequence

After approval only:

1. Confirm all section 22.1 decisions, especially candidate spaces, evidence
   comparator, identifiability rule and continuity policy.
2. Add WP06 types/contracts and deterministic serialization tests.
3. Add approved-calibration artifact contract and loader.
4. Add causal window/eligibility/compatibility components.
5. Add deterministic fast-condition candidate generation.
6. Add candidate evaluation using only the public allowlist and Stage 2.
7. Add acceptance/abstention rules and operating-condition classification.
8. Add publish/stale-result protection and scenario isolation tests.
9. Run full required regression gates and independent audit.

## 24. Independent audit requirements

A future independent audit must:

- verify no frozen Stage 2/WP03/WP04/WP05 source/test/doc/artifact was modified;
- confirm the ordinary refresh path contains no calls to `reconcile`,
  `reconcile_from_dataset`, `calibrate`, `fit_parameters` or
  `default_parameters`;
- confirm only the public allowlist is used for WP05/WP04 composition;
- confirm approved calibration artifacts are complete, accepted, versioned,
  approved and revision-compatible;
- confirm approved slow parameters are never varied by the candidate generator;
- confirm observations influence candidate selection and that supplied-input
  simulations are not relabelled as estimates;
- confirm candidate generation and ranking are deterministic;
- confirm abstention occurs for ambiguous, insensitive or confounded conditions;
- confirm standby is not claimed as distinguishable from stopped without
  non-hydraulic evidence;
- confirm previous snapshots are not fresh measurements or sole evidence;
- confirm no WNTR import outside `src/ahi/simulation/epanet.py`;
- confirm no automatic calibration or learned-weight updates;
- confirm no hidden truth, future-event or future-arrival leakage in replay tests;
- verify deterministic `to_dict()` outputs for identical inputs;
- verify WP06 acceptance does not depend on WP05 `RECONCILED`;
- verify stale-result protection and scenario isolation;
- confirm no invented numerical residual thresholds, sensor accuracy, minimum
  observation counts or field performance claims;
- confirm documentation states successive steady-state estimates only;
- run full pytest/Ruff/mypy gates and report exact results;
- issue an explicit verdict; no implied acceptance.

**Final status: WP06 ESTIMATION METHOD REVIEWED — SPECIFICATION PENDING USER/ARCHITECTURAL APPROVAL — NO IMPLEMENTATION STARTED.**
