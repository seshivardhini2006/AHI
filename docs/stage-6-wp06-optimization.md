# AHI Stage 6 / WP06 — Pumping Network Optimization

**Status: WP06 SPECIFICATION DRAFTED — PENDING USER APPROVAL — NO IMPLEMENTATION STARTED.**

WP06 is selected here as **Option B: Pump Combinations + Permitted Variable Speeds**.
This is a specification only. No production code, test, configuration, frozen-stage
document, generated artifact or dependency file was created or changed by this
document task.

## Evidence and requirement classes

The founder's Product 01 specification is **not present in this repository**. No
missing founder requirement has been invented. The following labels are used:

- **[EXISTING]** — established by `README.md`, frozen Stage 2 / WP03 / WP04 / WP05
  documentation, or existing public contracts and source code.
- **[SELECTED]** — established by the user's current task selection for WP06.
- **[PROPOSED]** — a new WP06 engineering decision awaiting approval.
- **[OPEN DECISION]** — unresolved; implementation must not proceed until approved.

Existing documents were inspected: `README.md`, `docs/stage-2-acceptance.md`,
`docs/stage-3-synthetic-data.md`, `docs/stage-4-wp04-calibration.md`,
`docs/stage-5-wp05-reconciliation.md`, and the Stage 2 / WP03 / WP04 / WP05 public
contracts. `pyproject.toml` and the test layout were also inspected.

### Contract conflicts and gaps discovered

1. **[EXISTING] Documentation conflict.** `docs/stage-4-wp04-calibration.md:246`
   describes WP06 as "continuous state estimation", while this task selects WP06
   as pumping-network optimization. The current task selection governs this
   specification; the frozen documentation is not edited here. See OPEN D-01.
2. **[EXISTING] No optimization layer exists.** `src/ahi/__init__.py` lists only
   domain, engineering, simulation, synthetic, calibration and reconciliation.
3. **[EXISTING] No optimizer-ready mutation interface exists.** A Stage 2
   `Network` is frozen after construction and validation. Changing pump state or
   speed requires constructing replacement `Pump` and `Network` objects in a new
   WP06 layer. The frozen WP03 private helper `_pump` must not be imported.
4. **[EXISTING] No availability/switching contract exists.** `PumpStation`
   validates grouping and shared headers but does not label pumps as selectable,
   mandatory or standby for an optimization study.
5. **[EXISTING] No energy-over-duration contract exists.** Stage 2 returns
   instantaneous watts and `SolverInfo.duration_s = 0` for a steady snapshot.
   WP06 must add its own operating-case duration/weight contract.
6. **[EXISTING] No optimization result/status/reason contract exists.**
7. **[OPEN DECISION] D-02.** The domain permits `VARIABLE_SPEED` with
   `DriveType.DIRECT_MOTOR`; there is no frozen rule coupling variable speed to a
   VFD. A conservative policy is proposed but requires approval.

---

## 1. Objective and product boundaries

**[EXISTING]** Stage 2 answers only: for a defined steady-state network and
scenario, what are the flows, heads, pressures, pump operating points and
explicitly bounded power/energy values? It is not an optimizer, pump selector,
forecaster, controller or field-validation package.

**[SELECTED]** WP06 shall compare permitted pump on/off combinations and allowed
variable-speed setpoints for a defined pumping network and set of steady operating
cases.

**[PROPOSED]** The WP06 objective is to identify the best **feasible, energy-complete**
candidate from a declared, bounded search space, using Stage 2 hydraulics and AHI's
existing calculated electrical-power policy. "Best" means lowest total calculated
electrical energy across the declared operating cases, subject to the ranking and
tie-breaking rules in section 12.

**[EXISTING]** Every hydraulic value remains **simulated**; every power, energy and
specific-energy value derived from simulated hydraulics remains **calculated**. No
result is a measurement, OEM rating, field validation or verified energy saving.

**[PROPOSED]** A successful WP06 run may report a **simulated calculated potential
difference** against a declared baseline. It must not report "measured savings" or
"verified savings".

---

## 2. Scope and exclusions

### In scope

**[PROPOSED]**

- One hydraulic `Network` built under the frozen Stage 2 domain.
- One explicitly identified `PumpStation` whose pumps may be switched between
  `RUNNING` and `STOPPED` according to a declared availability policy.
- Pumps declared `FIXED_SPEED` evaluated only at speed `1.0`.
- Pumps declared `VARIABLE_SPEED` evaluated only on a declared, bounded, discrete
  speed grid.
- One or more steady operating cases defined by demand, source head and duration.
- Reuse of Stage 2 `EpanetAdapter`, `SimulationConfig`, `FeasibilityConstraints`,
  `SimulationResult` and `evaluate_feasibility`.
- Candidate feasibility gating, energy calculation, deterministic ranking, baseline
  comparison and auditable result/status/reasons.

### Exclusions

**[EXISTING / PROPOSED]** WP06 does not implement:

- a second hydraulic solver or a second pump-curve affinity model;
- PLC, SCADA, RTU, VFD write, register-write, start/stop command or closed-loop
  control;
- ML, training, forecasting, anomaly detection, learned surrogates or generative
  models;
- frontend, UI, REST/API, database, messaging, ingestion service or telemetry
  stream;
- WP07 tokenizer, WP08–WP09 learning, WP10 scenario optimization, WP05 continuous
  state estimation or calibration of pump combinations;
- tanks, valves, pressure-driven demand, extended-period or transient hydraulics,
  surge, water quality, NPSH/cavitation, reverse pump/turbine operation, automatic
  pump changeover, or multi-station coupled switching;
- field validation or claims of verified savings;
- modification of any frozen source, test, artifact, dependency file or frozen
  documentation.

---

## 3. Supported physical network envelope

**[EXISTING]** Inherited from Stage 2:

- single-phase, steady/quasi-steady, pressurized water;
- `Reservoir` fixed-total-head boundaries and `Junction` fixed-demand nodes;
- circular `Pipe` elements with Darcy–Weisbach absolute roughness and minor loss;
- head-curve `Pump` elements with `PumpState.RUNNING`, `STOPPED` or `STANDBY`;
- `PumpControlMode.FIXED_SPEED` or `VARIABLE_SPEED`;
- parallel pumps sharing suction and discharge headers through `PumpStation`;
- explicit `PumpEnvelope`, speed bounds, motor efficiency, drive efficiency and
  `DriveType`;
- WNTR `EpanetSimulator` with EPANET 2.2, Darcy–Weisbach and DDA only.

**[EXISTING]** Every candidate network must pass `Network.__post_init__`, including
ID uniqueness, references, station header consistency, reservoir reachability and
pump-suction connectivity. WP06 must not weaken that validation.

**[PROPOSED]** The first WP06 envelope is one **switchable station** per problem:

- Pumps in `station.pump_ids` are candidates, filtered by availability.
- Pumps outside the switchable station remain exactly as declared.
- `PumpStation.pump_ids` is never changed; only candidate `Pump.state` and
  permitted `Pump.speed` values are replaced.
- More than one station may be present only if exactly one station is switchable
  and no coupled switching is requested. Coupled multi-station optimization is out
  of scope.

**[EXISTING]** Unsupported Stage 2 selections, including Hazen–Williams or
pressure-driven demand, must fail explicitly through `SimulationConfig`; WP06 must
not silently substitute another model.

---

## 4. Optimization input contract

No WP06 input contract currently exists. The following is **[PROPOSED]**; these
types must be created only after approval.

```python
OptimizationProblem(
    problem_id: str,
    base_network: Network,
    station_id: str,
    operating_cases: tuple[OperatingCase, ...],
    constraints: FeasibilityConstraints,
    candidate_policy: CandidatePolicy,
    search: SearchConfig,
    baseline: BaselineSpec | None,
    simulation_config: SimulationConfig | None,
    metadata: tuple[tuple[str, str], ...],
)

OperatingCase(
    case_id: str,
    demand_m3_s: float,
    source_head_m: float,
    duration_s: float,
    label: str = "",
)

PumpDecisionSpec(
    pump_id: str,
    selectable: bool = True,
    speed_policy: SpeedPolicy = SpeedPolicy.FIXED,
    min_speed: float = 1.0,
    max_speed: float = 1.0,
    coarse_step: float | None = None,
    refine_step: float | None = None,
)
```

**[PROPOSED]** Validation requirements:

- `problem_id`, `case_id` and `station_id` are non-empty and unique where relevant.
- `station_id` resolves to a `PumpStation` in `base_network`.
- Every `PumpDecisionSpec.pump_id` belongs to that station.
- Every operating case has finite, non-negative demand, finite source head and
  finite `duration_s > 0`.
- `duration_s` is an expected operating-hours weight, not EPANET's
  `SolverInfo.duration_s`, which remains `0`.
- `constraints` is the frozen `FeasibilityConstraints` type; no parallel tolerance
  system is invented.
- Required junction pressures come from the frozen `Junction.required_pressure_m`
  and `constraints.min_pressure_m`. Case-specific pressure overrides are not in
  the initial contract (OPEN D-07).
- No WP05 observation object is consumed directly. If reconciled demands are
  desired, the caller supplies them as operating-case values.

**[PROPOSED]** The canonical problem definition is hashed for reproducibility using
a deterministic JSON encoding. The hash covers the problem ID, base network
definition, station ID, operating cases, constraints, candidate policy, search
settings, baseline specification and solver configuration.

---

## 5. Pump combination generation

**[PROPOSED]**

1. Resolve the selected `PumpStation`.
2. Sort `station.pump_ids` lexicographically.
3. Retain only pumps whose `PumpDecisionSpec.selectable` is true.
4. Enumerate every subset of selectable pumps as `RUNNING`; non-selected pumps
   become `STOPPED`.
5. Keep every non-selectable pump at its declared state.
6. Construct a replacement `Network` using `dataclasses.replace` on the affected
   `Pump` objects and on the `Network`; do not mutate frozen instances.
7. Assign a canonical `candidate_id` derived from sorted pump IDs, their states,
   sorted speed setpoints and fixed formatting of numeric values.

**[EXISTING]** A `STANDBY` pump is modelled as closed and carries an explicit
warning. WP06 does not add automatic changeover. Whether standby pumps should be
excluded from selection or treated as available reserves is OPEN D-03.

**[PROPOSED]** The all-off combination is generated and evaluated like any other
combination. It may fail through solver or feasibility checks; it is not silently
removed. Identical pump curves are not deduplicated by curve identity because
distinct pump IDs and efficiency boundaries remain physically distinct candidates.

**[EXISTING]** Candidate generation must not alter `PumpStation.pump_ids`, element
IDs, pipe parameters, curve points or efficiency boundaries.

---

## 6. Fixed-speed pump handling

**[EXISTING]** The frozen `Pump` contract enforces:

- `control_mode = FIXED_SPEED` implies `speed = 1.0`;
- `min_speed = max_speed = 1.0`;
- positive speed and valid speed bounds;
- `control_mode = VARIABLE_SPEED` requires `min_speed <= speed <= max_speed`.

**[PROPOSED]**

- Fixed-speed pumps are always evaluated at `1.0`.
- A caller request to vary a `FIXED_SPEED` pump is rejected with
  `FIXED_SPEED_OVERRIDE_REQUESTED`; WP06 does not silently convert its control mode.
- Fixed-speed direct-motor pumps use the motor-efficiency-only policy.
- A direct-motor pump supplying `drive_efficiency` is already rejected by the
  frozen domain contract and remains rejected.
- Fixed-speed pumps may be switched off if explicitly selectable; switching is
  distinct from speed variation.

---

## 7. Variable-speed search strategy

**[EXISTING]** Stage 2 uses the affinity model
`H(Q, s) = s² · H_base(Q/s)` and a scalar drive-efficiency boundary. It does not
model a speed-dependent pump-efficiency curve or a minimum-speed control scheme.

**[PROPOSED]**

- Only pumps declared `VARIABLE_SPEED` with finite bounds inside their frozen
  `min_speed`/`max_speed` may be searched.
- Speed grids are inclusive of both endpoints.
- The coarse grid uses `coarse_step`; points are generated deterministically as
  `min_speed + k * step`, with `max_speed` appended when not already present.
- For one variable-speed pump, the coarse grid is evaluated exhaustively within
  the declared bounds.
- For multiple variable-speed pumps, the full Cartesian product is evaluated only
  when it fits the declared combination cap. Otherwise a deterministic staged
  coordinate-refinement strategy is used and the result is explicitly marked
  non-exhaustive (OPEN D-04).
- Refinement evaluates a finer grid around the best feasible coarse setpoint(s)
  and stops on improvement tolerance, refinement limit or search budget.
- Every candidate setpoint is a concrete Stage 2 `Network`; WP06 never asks EPANET
  to perform its own optimisation.
- The best result is always the best **evaluated feasible** candidate. No claim of
  continuous, global or certificate-based optimality is permitted.

---

## 8. Search bounds, resolution, refinement and runtime limits

These defaults are **[PROPOSED]**, provisional engineering settings, not customer
or OEM requirements:

| Setting | Proposed default | Purpose |
|---|---:|---|
| `coarse_step` | 0.05 relative speed | Initial bounded grid resolution |
| `refine_step` | 0.01 relative speed | Local refinement resolution |
| `min_relative_speed` | pump `min_speed` | Lower search bound |
| `max_relative_speed` | pump `max_speed` | Upper search bound |
| `max_speed_combinations` | 500 | Cap on Cartesian speed-grid size per combination |
| `max_evaluations_per_case` | 2000 | Solver evaluations per operating case |
| `max_total_evaluations` | 10000 | Whole-problem solver evaluation cap |
| `max_runtime_s` | 300 | Wall-clock guard, not a deterministic decision input |
| `min_energy_improvement_wh` | 1.0 | Refinement stopping tolerance |

**[PROPOSED]** Reporting requirements:

- Record active bounds, coarse and refine steps, candidate count, evaluated count,
  rejected count, complete/incomplete coverage and termination reason.
- Record any budget or timeout hit and map it to `SEARCH_LIMITED` or
  `SEARCH_BUDGET_EXCEEDED`.
- `max_runtime_s` is a safety guard. If it affects the evaluated set, the result
  must say so. A hard deadline can make repeat runs load-dependent; see OPEN D-05.
- Runtime limits must not silently shrink declared bounds or coarsen resolution.

---

## 9. Hydraulic evaluation and Stage 2 integration

**[EXISTING]** The only solver entry point is
`ahi.simulation.epanet.EpanetAdapter.simulate(network, constraints)`. It builds the
WNTR model, runs EPANET 2.2, converts results to AHI-owned types and attaches
`evaluate_feasibility(...)` output.

**[PROPOSED]** For every candidate and operating case:

1. Create the candidate `Network` with selected states and speed setpoints.
2. Build it with the declared `SimulationConfig`; unsupported models fail.
3. Call `EpanetAdapter` exactly once with the declared `FeasibilityConstraints`.
4. Preserve the complete `SimulationResult`, including `SolverInfo`, `warnings`,
   `assumptions`, `provenance` and feasibility report.
5. Do not import WNTR or EPANET outside `ahi.simulation.epanet`.
6. Do not create a second pump curve evaluator, head-loss model or feasibility
   implementation.
7. Do not persist solver input/report files outside the adapter's temporary
   directory.

**[EXISTING]** Solver errors are explicit `SimulationError` values with codes and
warnings. Candidate-level solver failure is preserved; no hydraulic value is
fabricated.

---

## 10. Constraint evaluation

**[EXISTING]** `evaluate_feasibility` checks the frozen `FeasibilityReport`
contract on AHI-owned results. WP06 must use it directly.

**[PROPOSED]** A candidate is feasible for a case only when:

- the simulation succeeds and all outputs are finite;
- every junction meets the greater of `min_pressure_m` and its own
  `required_pressure_m`, within `pressure_tolerance_m`;
- any declared `max_pressure_m` and `max_velocity_m_s` are respected;
- every running pump has positive flow, positive head gain and an operating point
  inside `Pump.effective_envelope`;
- declared pump speeds are inside frozen `min_speed`/`max_speed`;
- stopped or standby pumps have no material flow;
- delivered demand matches the defined demand within the frozen flow tolerance;
- no violation appears in the Stage 2 `FeasibilityReport`.

**[PROPOSED]** Infeasible candidates are rejected **before** objective evaluation and
ranking. Their violations, actual values, limits and units are retained. No
tolerance is relaxed to rescue a candidate.

**[EXISTING]** `required_pressure_m` is an AHI feasibility boundary and is not sent
to EPANET. Negative pressure remains a simulated result and is flagged rather than
converted to pressure-driven demand.

---

## 11. Electrical power and energy calculation policy

**[EXISTING]** Power is calculated only when efficiency boundaries are explicit:

- hydraulic power: `ρ g Q H`, where `H` is pump head gain;
- shaft power: hydraulic power / pump efficiency;
- direct motor: electrical power = shaft power / motor efficiency, with no drive
  term;
- VFD: electrical power = shaft power / (motor efficiency × drive efficiency);
- a missing VFD drive efficiency is rejected, never defaulted to unity;
- a pump head-flow curve never implies pump or electrical efficiency;
- network totals are `None` when any active running pump lacks a required boundary.

**[PROPOSED]** WP06 uses `SimulationResult.summary.total_electrical_power_w` and
per-pump `PumpResult` values. It does not recalculate efficiency chains or invent
missing boundaries.

**[PROPOSED]** Case energy is:

```text
energy_kwh = electrical_power_w * duration_s / 3_600_000
```

`electrical_power_w / 1000` is **kW**, an instantaneous rate. Multiplying kW by
hours gives **kWh**, an energy quantity. WP06 must keep the field names and units
distinct.

**[PROPOSED]** Under the initial objective, a candidate is not energy-rankable if
any active running pump lacks a complete electrical boundary in any case. The
candidate is rejected with `MISSING_EFFICIENCY_BOUNDARY`; no fallback to hydraulic
power is allowed.

**[EXISTING]** Stage 2 `SolverInfo.duration_s = 0` describes the steady snapshot and
must not be used as an operating-hours weight.

**[PROPOSED]** SEC may be reported from `total_specific_energy_kwh_per_m3` when
available. It is calculated, not measured.

---

## 12. Objective function and ranking

**[PROPOSED]** Primary objective:

```text
total_energy_kwh = Σ over cases (case_electrical_power_w * case.duration_s / 3_600_000)
```

Lower is better. Case order must not change the result; summation is performed over
cases sorted by `case_id` with IEEE-754 floating-point sums, and ties are resolved
by the deterministic ordering below.

**[PROPOSED]** Ranking order for feasible, energy-complete candidates:

1. lower `total_energy_kwh`;
2. lower total running pump-hours
   `Σ (number of RUNNING pumps × duration_s)`;
3. lower maximum `total_electrical_power_w` across cases;
4. lower lexicographic tuple of `(state, speed)` pairs in sorted pump-ID order;
5. lower `candidate_id`.

**[PROPOSED]** These tie-breaks are engineering conventions, not physical
optimality criteria. They must be documented in every result.

**[PROPOSED]** No infeasible, solver-failed or energy-incomplete candidate enters the
ranking. A result may expose a bounded top-K ranking; the default is 10. The total
evaluated, feasible, rejected and ranked counts are always reported.

**[PROPOSED]** No Pareto frontier, uncertainty interval, confidence claim or
global-optimality certificate is produced.

---

## 13. Baseline comparison requirements

**[PROPOSED]** The default baseline is the `base_network` with its declared pump
states and speeds, evaluated on the same operating cases, constraints and solver
configuration as candidates. A caller-supplied baseline plan is an OPEN D-09.

**[PROPOSED]** A comparison is valid only when:

- the baseline network passes construction and Stage 2 validation;
- every baseline case solves successfully;
- the baseline is feasible under the same constraints;
- every active baseline pump has a complete electrical boundary;
- the same durations and case IDs are used.

**[PROPOSED]** Reported comparison fields:

```text
baseline_total_energy_kwh
best_total_energy_kwh
absolute_difference_kwh = baseline_total_energy_kwh - best_total_energy_kwh
relative_difference = absolute_difference_kwh / baseline_total_energy_kwh
```

A positive value means the best evaluated candidate used less calculated electrical
energy than the baseline over the declared cases. Labels must say
**simulated calculated potential difference**. Labels such as "verified savings",
"measured savings" or "customer savings" are prohibited.

**[PROPOSED]** If the baseline is infeasible or energy-incomplete, candidate ranking
may be retained as diagnostic evidence but the overall status is
`BASELINE_UNAVAILABLE` and no difference values are reported. An accepted
optimization result requires a valid baseline comparison.

---

## 14. Result contract and structured statuses

No optimization result contract currently exists. The following is **[PROPOSED]**.

```python
CandidateEvaluation(
    candidate_id: str,
    pump_states: tuple[tuple[str, PumpState], ...],
    speeds: tuple[tuple[str, float], ...],
    status: CandidateStatus,
    cases: tuple[CandidateCaseResult, ...],
    total_energy_kwh: float | None,
    total_running_pump_hours: float | None,
    max_electrical_power_w: float | None,
    warnings: tuple[str, ...],
    rejection_reasons: tuple[OptimizationRejectionReason, ...],
)

OptimizationResult(
    problem_id: str,
    status: OptimizationStatus,
    ranking: tuple[CandidateEvaluation, ...],
    best_candidate_id: str | None,
    search_summary: SearchSummary,
    baseline: BaselineComparison | None,
    objective_summary: ObjectiveSummary,
    solver: SolverInfo | None,
    dependency_versions: tuple[tuple[str, str], ...],
    warnings: tuple[str, ...],
    rejection_reasons: tuple[OptimizationRejectionReason, ...],
    message: str,
    metadata: tuple[tuple[str, str], ...],
)
```

**[PROPOSED]** Overall statuses:

| Status | Meaning |
|---|---|
| `OPTIMIZED` | Declared exhaustive search completed; best feasible energy-complete candidate found and baseline comparison valid. |
| `SEARCH_LIMITED` | Best evaluated candidate is reported, but the declared search was stopped by a refinement, combination or runtime limit. No exhaustive claim. |
| `NO_FEASIBLE_CANDIDATE` | Every evaluated candidate failed feasibility, simulation or energy-completeness gates. |
| `BASELINE_UNAVAILABLE` | Candidates were evaluated, but no valid baseline comparison exists. |
| `INVALID_INPUT` | Problem, station, cases, bounds or policy failed validation before search. |
| `FAILED` | An internal or solver-level failure prevented a trustworthy result. |

**[PROPOSED]** Invariants:

- `OPTIMIZED` and `SEARCH_LIMITED` require at least one ranked candidate, a best
  candidate ID and no overall rejection reasons.
- Any non-ranked status must carry at least one structured rejection reason.
- Baseline difference fields are present only when the baseline is valid.
- `search_summary` is always present and reports resolution, bounds and coverage.
- Every ranked candidate retains solver identity and provenance.
- `to_dict()` is JSON-able and deterministic.
- No status implies measured, field-verified or globally optimal results.

---

## 15. Rejection reasons and failure handling

**[PROPOSED]** Initial structured reasons:

```text
INVALID_PROBLEM_ID
UNKNOWN_STATION
UNKNOWN_PUMP
EMPTY_OPERATING_CASES
NON_POSITIVE_DURATION
INVALID_SOURCE_HEAD
INVALID_SPEED_BOUNDS
FIXED_SPEED_OVERRIDE_REQUESTED
UNSUPPORTED_NETWORK_MODEL
NETWORK_VALIDATION_FAILED
MISSING_EFFICIENCY_BOUNDARY
SOLVER_FAILED
SIMULATION_NON_PHYSICAL
FEASIBILITY_VIOLATION
CANDIDATE_INFEASIBLE
ALL_CANDIDATES_REJECTED
NO_FEASIBLE_CANDIDATE
SEARCH_BUDGET_EXCEEDED
SEARCH_COMBINATION_LIMIT
BASELINE_INFEASIBLE
BASELINE_ENERGY_INCOMPLETE
BASELINE_COMPARISON_UNAVAILABLE
DETERMINISM_CHECK_FAILED
INTERNAL_INVARIANT
```

**[EXISTING]** Solver codes and warnings from `SimulationError` are preserved verbatim
in addition to structured WP06 reasons.

**[PROPOSED]** Failure handling:

- A single candidate/solver failure is recorded and the search continues.
- A failure affecting all candidates becomes `NO_FEASIBLE_CANDIDATE` or `FAILED`,
  never an accepted ranking.
- Invalid input fails before any solver call.
- Missing efficiency never triggers a lower-fidelity fallback.
- Exceptions are converted into structured results where the failure is an
  expected engineering outcome; programming errors remain explicit failures.
- No partial energy sum, partial feasibility report or diagnostic candidate is
  presented as accepted.

---

## 16. Deterministic tie-breaking and reproducibility

**[PROPOSED]**

- Candidate enumeration, pump IDs, operating cases and speed points are sorted.
- No random draws are used in WP06.
- No dictionary iteration order may influence candidate IDs, ranking or hashes.
- Numeric setpoints are formatted with fixed precision for IDs and hashes; raw
  floats remain available in the result.
- The canonical problem hash uses sorted keys and deterministic JSON with
  `allow_nan=False`.
- Runtime versions (`wntr`, `epanet_version`, `numpy`, `scipy`, Python) are recorded
  in `dependency_versions` and `SolverInfo`.
- Repeated execution on the same inputs must produce byte-identical `to_dict()`
  output when no wall-clock limit is triggered.
- Wall-clock timeout is excluded from the normal deterministic path; if triggered,
  `SEARCH_LIMITED`/`SEARCH_BUDGET_EXCEEDED` records that the evaluated set was
  load-dependent.

**[EXISTING]** WP03 already demonstrates deterministic canonical hashing and
`random.Random` seeding. WP06 may follow that pattern but must not modify WP03.

---

## 17. Required tests and independent numerical fixtures

No implementation or new test exists yet. The following test plan is **[PROPOSED]**.

### Test files

```text
tests/optimization_support.py
tests/test_optimization_contracts.py
tests/test_optimization_combinations.py
tests/test_optimization_search.py
tests/test_optimization_end_to_end.py
```

### Independent fixtures

1. **OPT-FX-01 — parallel combination.** Two identical pumps sharing headers;
   independently derive the analytic equal-head split as in FX03/FX04 and verify
   that one-pump and two-pump candidates are both generated and that infeasible
   candidates are excluded from ranking.
2. **OPT-FX-02 — fixed speed.** A `FIXED_SPEED` pump remains at `1.0`; a speed
   override is rejected with `FIXED_SPEED_OVERRIDE_REQUESTED`.
3. **OPT-FX-03 — speed affinity.** A variable-speed case at `s = 0.8` checks
   `H(Q, s) = s² H_base(Q/s)` against the documented FX02 value and independent
   energy arithmetic.
4. **OPT-FX-04 — kW versus kWh.** Independently check
   `17,324.408 W × 3600 s / 3,600,000 = 17.324408 kWh`; assert kW and kWh fields
   are not conflated.
5. **OPT-FX-05 — efficiency boundaries.** Missing motor efficiency, missing VFD
   drive efficiency, direct-motor drive efficiency and missing pump efficiency
   curve produce explicit rejection reasons with no electrical result.
6. **OPT-FX-06 — constraint gating.** Low pressure, high velocity and pump envelope
   violations are rejected before ranking.
7. **OPT-FX-07 — baseline.** Same-network baseline has identical energy; a declared
   reduced-energy candidate produces an independently calculated difference.
8. **OPT-FX-08 — determinism.** Reversed input case order and repeated runs produce
   identical candidate IDs, ranking and `to_dict()` bytes.
9. **OPT-FX-09 — search limits.** Combination cap and evaluation cap produce
   `SEARCH_LIMITED`/`SEARCH_BUDGET_EXCEEDED` with resolved bounds and resolution.
10. **OPT-FX-10 — architecture.** WNTR imports remain confined to
    `simulation/epanet.py`; the optimized layer imports only public AHI contracts.

**[PROPOSED]** Expected numeric values must be computed by test-side independent
arithmetic or documented FX01–FX04 evidence, not by calling the production
optimizer to generate its own oracle. Solver-specific differences from the
three-point pump-curve fit and Swamee–Jain friction must be respected.

---

## 18. Acceptance criteria OPT-01 through OPT-15

These are **[PROPOSED]** acceptance criteria for a future implementation and
independent audit. They are not claims that WP06 is implemented or accepted.

| ID | Criterion | Verification |
|---|---|---|
| OPT-01 | Only new WP06 code/tests/docs are added; frozen Stage 2, WP03, WP04 and WP05 source, tests, artifacts, docs and dependency files are unchanged. | Hash/timestamp baseline and independent scope audit. |
| OPT-02 | All hydraulic evaluation uses Stage 2 `EpanetAdapter`; no second solver or WNTR import outside the adapter. | Code inspection plus architecture test. |
| OPT-03 | Inputs, station, cases, bounds and network envelope are validated before search; unsupported Stage 2 models fail explicitly. | Contract tests and invalid-input probes. |
| OPT-04 | Pump combinations are complete over the declared selectable set, deterministic and preserve frozen station/header contracts. | Exhaustive combination tests on 1–3 pump stations. |
| OPT-05 | Fixed-speed pumps remain at `1.0`; overrides are rejected; direct-motor/VFD efficiency policy is never bypassed. | Contract and energy-boundary tests. |
| OPT-06 | Variable speed is bounded, discrete, reported and refined within explicit resolution and budget limits; no global optimality is claimed. | Search fixture and result-inspection tests. |
| OPT-07 | Flow and pressure are checked at required boundaries; infeasible candidates are rejected before ranking. | Constraint-gating tests using Stage 2 feasibility reports. |
| OPT-08 | Electrical power and energy use explicit efficiency boundaries; kW and kWh are distinct; no missing efficiency is assumed. | Independent arithmetic fixtures. |
| OPT-09 | Objective and deterministic tie-breaks are implemented exactly as documented. | Reversed-order and equal-energy tie tests. |
| OPT-10 | Baseline uses identical cases/constraints; valid comparison is required for `OPTIMIZED`; invalid baseline blocks savings claims. | Baseline fixtures and status tests. |
| OPT-11 | Result statuses, invariants and structured rejection reasons are enforced. | `OptimizationResult` contract tests. |
| OPT-12 | Solver failures, non-physical results, missing boundaries and all-candidate rejection are handled without fabricated values. | Failure-injection tests. |
| OPT-13 | Repeated runs produce identical hashes and `to_dict()` output unless a declared timeout makes the result non-exhaustive. | Determinism tests. |
| OPT-14 | Independent numerical fixtures exercise combinations, affinity, efficiency, feasibility, baseline and search limits. | Dedicated OPT-FX tests with test-side oracles. |
| OPT-15 | Documentation records limitations, open decisions and honest provenance; full quality gates pass with no frozen regression. | Independent audit and exact gate commands. |

---

## 19. Proposed package/file structure

**[PROPOSED]** Package name is OPEN D-08 because frozen documents associate
"optimization" with WP10. A bounded name avoids implying a general optimizer:

```text
src/ahi/pump_optimization/
    __init__.py
    types.py          # enums, result/status/reason contracts, JSON serialization
    problem.py        # OptimizationProblem validation and canonical hashing
    candidates.py     # station combination and replacement-network generation
    search.py         # bounded speed grids, refinement and budget accounting
    evaluation.py     # Stage 2 adapter invocation and candidate case results
    objective.py      # energy calculation, ranking and deterministic tie-breaks
    baseline.py       # baseline construction and comparison
    optimize.py       # top-level orchestration and result invariants

tests/
    optimization_support.py
    test_optimization_contracts.py
    test_optimization_combinations.py
    test_optimization_search.py
    test_optimization_end_to_end.py

docs/stage-6-wp06-optimization.md
```

**[EXISTING]** No change is proposed for `src/ahi/domain`, `src/ahi/engineering`,
`src/ahi/simulation`, `src/ahi/synthetic`, `src/ahi/calibration` or
`src/ahi/reconciliation`.

**[PROPOSED]** Only public imports from frozen modules are permitted. Private
helpers such as `ahi.synthetic.networks._pump` must not be imported.

---

## 20. Dependencies and frozen-stage protections

**[EXISTING]**

- Runtime dependencies already include WNTR 1.5.0, six, PyArrow, NumPy and SciPy.
- `pyproject.toml` uses strict mypy, Ruff 100-character lines and pytest.
- No Git repository, lockfile or dependency history exists.
- Stage 2, WP03, WP04 and WP05 are accepted/frozen for this task.

**[PROPOSED]**

- No new runtime dependency is required; the initial bounded search is pure Python.
- Do not install dependencies, initialize Git, create a lockfile, commit or push.
- Do not modify `pyproject.toml`, existing tests, existing generated artifacts or
  frozen documentation.
- Do not delete or regenerate `artifacts/synthetic-example/`.
- Capture SHA-256 hashes of all existing files before implementation and compare
  after implementation.
- Keep WNTR confined to `ahi/simulation/epanet.py`.
- Record dependency versions at runtime; absence of a lockfile remains a stated
  reproducibility limitation.

**[EXISTING]** The old Voxvertex repository is out of scope and must not be accessed.

---

## 21. Scientific limitations and open decisions

### Scientific limitations

**[EXISTING / PROPOSED]**

- Steady-state DDA only; no tanks, valves, transients, PDD, surge, temporal state or
  water quality.
- EPANET 2.2 uses Swamee–Jain friction; AHI's independent reference uses
  Colebrook–White.
- Exactly three-point pump curves use EPANET's power-law fit between supplied
  points, while AHI interpolates linearly.
- The search is bounded and discrete; a best evaluated candidate is not a global
  optimum.
- Pump efficiency is evaluated from the supplied flow curve; no speed-dependent
  efficiency surface is inferred.
- Motor and drive efficiencies are user-supplied steady-state scalars, not
  measured or load-dependent values.
- Case durations are weights, not a detailed demand profile or field schedule.
- No NPSH/cavitation, mechanical constraint, start/stop wear model or minimum
  runtime is included.
- No standby changeover or automatic control is modelled.
- The zero-flow closed-pump `head_gain_m` semantics remain an unresolved Stage 2
  question inherited from WP03.
- No uncertainty intervals or confidence estimates are reported.
- Synthetic or simulated energy differences are not field validation or verified
  savings.
- No dependency lockfile or Git history exists.

### Open decisions requiring approval

| ID | Decision | Impact |
|---|---|---|
| D-01 | Frozen documentation calls WP06 "continuous state estimation" while this task selects pump optimization. | A later authorized documentation update is needed; this spec follows the current selection. |
| D-02 | Should variable-speed operation require `DriveType.VFD`? | The conservative proposal restricts variable speed to VFD pumps; the frozen domain itself does not. Affects candidate coverage and direct-motor energy policy. |
| D-03 | Are standby pumps available for selection, mandatory reserves, or always excluded? | Changes combination enumeration and redundancy semantics. |
| D-04 | Full Cartesian speed grid versus staged coordinate refinement for multiple variable pumps. | Determines exhaustiveness, runtime and whether `OPTIMIZED` is ever reported. |
| D-05 | Is a wall-clock deadline acceptable given determinism risk? | A timeout can make repeated runs load-dependent; `SEARCH_LIMITED` must disclose this. |
| D-06 | Are running pump-hours and peak power acceptable secondary tie-breaks? | Changes selected candidate when energies are equal. |
| D-07 | Are case-specific pressure overrides and demand-source inputs needed? | Requires a new replacement-network contract or dataset adapter; not in initial scope. |
| D-08 | Package name `ahi.pump_optimization` versus `ahi.optimization`. | Avoids ambiguity with WP10 terminology; affects public API naming. |
| D-09 | Is the baseline always the declared network, or may callers supply one? | Changes comparison semantics and input validation. |
| D-10 | Are speed endpoints and rounded setpoints exact candidates? | Affects feasibility at bounds and reproducibility of IDs/hashes. |

---

## 22. Implementation and independent-audit gates

**[PROPOSED]** Implementation must not begin until this specification and the open
decisions are approved. When approved, implementation gates are:

```powershell
.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_optimization_contracts.py tests\test_optimization_combinations.py tests\test_optimization_search.py tests\test_optimization_end_to_end.py
.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_fx01_pipe_hydraulics.py tests\test_fx02_single_pump.py tests\test_fx03_parallel_pumps.py tests\test_fx04_dissimilar_pumps.py
.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_synthetic_export.py tests\test_synthetic_observations.py tests\test_synthetic_observation_integrity.py tests\test_synthetic_scenarios.py tests\test_synthetic_splits.py
.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_calibration_fitting.py tests\test_calibration_parameters.py tests\test_calibration_problems.py tests\test_calibration_recovery.py tests\test_calibration_sensitivity.py
.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_reconciliation_contracts.py tests\test_reconciliation_end_to_end.py
.venv\Scripts\python.exe -m ruff check --no-cache src tests
.venv\Scripts\python.exe -m ruff format --check src tests
.venv\Scripts\python.exe -m mypy --cache-dir "<approved temporary cache outside the repository>" src
```

**[PROPOSED]** Frozen regression baselines to preserve: FX01–FX04 **29 passed**,
WP03 **34 passed**, WP04 **60 passed**, WP05 **41 passed**, and all previous tests
passing in the full suite. New WP06 tests increase the full-suite count; no frozen
count may decrease.

**[PROPOSED]** Independent audit gates:

1. Verify SHA-256 hashes/timestamps of every pre-existing file are unchanged.
2. Re-run all required quality gates sequentially and record exact output.
3. Independently reproduce OPT-01 through OPT-15 without relying on production
   test assertions as the sole oracle.
4. Confirm no second hydraulic solver, WNTR import, hidden efficiency assumption,
   infeasible ranking, unverified savings claim, PLC/SCADA/VFD write, ML component,
   frontend, API or database exists.
5. Confirm statuses, reasons, search limits, resolution, baseline validity and
   provenance are present in serialized results.
6. Issue one verdict only after audit: `ACCEPT WP06`, `ACCEPT WP06 WITH CONDITIONS`
   or `REJECT WP06`.

No audit verdict is issued in this document.

---

**Final status: WP06 SPECIFICATION DRAFTED — PENDING USER APPROVAL — NO IMPLEMENTATION STARTED**
