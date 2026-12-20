# AHI Stage 5 / WP05 — Sparse-Observation Reconciliation

**Status: ACCEPTED WITH CONDITIONS — INDEPENDENT AUDIT COMPLETED.** Final status: **WP05 ACCEPTED WITH CONDITIONS — FROZEN.**

Independent audit date: **15 December 2026**. Final verdict: **ACCEPT WP05 WITH CONDITIONS**.

The independent audit verified the mandatory F9 observation identity defect as fixed: **F9 PASS**. It also verified **F7 PASS**, **F10 PASS**, **F11 PASS** and **frozen-stage integrity PASS**. Stage 2, WP03 and WP04 source/tests and the WP04 implementation remain unmodified.

Audit gate results: full suite **228 passed**; WP05 **41 passed**; FX01–FX04 **29 passed**; WP03 **34 passed**; WP04 **60 passed**; Ruff check, Ruff formatting and mypy all passed.

One WP03 export test failed transiently during an audit-only four-way concurrent execution of solver-heavy subsets; the generated manifest recorded one operating-limit rejection. The WP03 command passed on isolated reruns, and the full suite result was not affected. No source or test change was made in response.

The conditions of acceptance are retention of the limitations in section 9 and the scope confirmation in section 10, including partial validation coverage, caller-managed validation disjointness, hardcoded direct-call metadata, and the absence of field validation or a pinned environment.

## 1. Purpose and boundaries

WP05 reconciles incomplete, noisy, delayed and unreliable observations against
the frozen Stage 2 hydraulic model. It answers:

- which quantities are measured, which are supported by the model, and which
  remain unknown;
- which observations are stale, late, invalid, missing or conflicting;
- whether the observations can distinguish the declared uncertainty
  parameters;
- whether the reconciled state is physically consistent;
- when the system must abstain instead of producing an unsupported estimate.

WP05 is a scientific reconciliation capability, not an operational control
system. It contains no WP06 continuous state estimation, WP07 tokenizer,
WP08–WP09 learning, WP10 optimization, UI, API, database, telemetry, SCADA/PLC
integration or equipment control.

## 2. Architecture

| Module | Responsibility |
|---|---|
| `ahi.reconciliation.types` | Contracts: observations, windows, assessments, reconciled quantities, consistency checks, validation summary, result |
| `ahi.reconciliation.observations` | Policy application: freshness, late arrival, stale, applicability, units, source, duplicates, conflicts |
| `ahi.reconciliation.problem` | Adapts WP03 observations and Stage 2 networks to a WP04 calibration problem |
| `ahi.reconciliation.observability` | Reuses WP04 sensitivity, SVD, rank and confounding diagnostics |
| `ahi.reconciliation.reconcile` | Orchestration: policies → observability → bounded fit → Stage 2 state → consistency → validation |
| `ahi.reconciliation.consistency` | Independent physical checks on the reconciled state |

WP05 reuses `ahi.calibration` (sensitivity, identifiability, bounded robust
fitting) and `ahi.simulation` (the only WNTR/EPANET boundary). It duplicates no
hydraulic equations and no solver.

## 3. Observation contracts and policies

Every observation preserves sensor identity, physical target, quantity, value,
unit, quality, source, noise scale, bias metadata, event timestamp and arrival
timestamp.

Explicit policies:

- **Event time is authoritative** for the physical state; arrival time is only
  availability.
- **Freshness**: `as_of` defaults to the latest event time. An observation is
  usable only if its event time and (by default) arrival time are not after
  `as_of`, and its age is within `max_age_s`.
- **Late arrivals** are labelled `late` with an explicit reason; they never
  enter an earlier state.
- **Stale** observations are labelled `stale` and excluded from use.
- **Physical identity**: `scenario_id`, `configuration_id`, `event_timestamp`,
  `element_type`, `element_id`, `quantity` and `unit`. Observations from
  different configurations or measurement units are never the same physical
  measurement.
- **Duplicates**: repeats from the *same sensor* with the same physical
  identity; the lexicographically first ID is kept and the rest are
  `duplicate`. Independent sensors are never deduplicated merely because their
  values agree.
- **Conflicts**: same physical identity across sensors with values differing by
  more than the configured sigma tolerance; every member is `conflicting` and
  excluded. A different configuration or unit is a different physical identity,
  so it is not folded into one conflict.
- **Units**: only the SI units produced by the existing contracts are accepted
  (`m`, `m3/s`, `W`); unknown units are `invalid` before grouping.
- **Missing source / inapplicable element** are `invalid`.
- Missing, masked and outage qualities remain `unavailable`; values are never
  replaced by zero.

## 4. Observability and confounding

Observability is assessed with WP04's normalized bounded Jacobian, singular
values, numerical rank, condition number, parameter sensitivities and
confounding cosines (parameter–parameter, constant sensor bias and demand).
Missing-observation percentage is never used as the metric. If parameters
cannot be separated, no estimate is produced and the exact WP04 rejection
reasons are reported.

After fitting, the Jacobian and identifiability criteria are **recomputed at
the fitted parameter values**. Both pre-fit and post-fit diagnostics are
retained. If identifiability degrades at the estimate, the result is not a
successful reconciled state and carries the post-fit rejection reasons.
Fitted values attached to a rejected result are diagnostic evidence only; they
are not accepted parameter estimates. A bound-active rejection is raised before
the post-fit assessment, so it can carry pre-fit diagnostics and the fitted
diagnostic values without any post-fit diagnostics.

Candidate parameters are grouped pipe resistance over declared pipes and pump
efficiency only when pump-specific power observations, an efficiency curve,
motor efficiency and (for VFD) drive efficiency are all present. Station or
network power totals are never treated as individual pump power.

## 5. Reconciliation method

1. Apply policies to all source observations.
2. Build a WP04 calibration problem from usable observations only.
3. Assess observability/confounding.
4. Fit bounded robust least squares (`soft_l1`) when identifiable.
5. Reject parameters at a bound or with excessive scaled RMS residual.
6. Recompute identifiability at the fitted values; abstain if it degrades.
7. Run the Stage 2 solver at the reconciled parameters.
8. Classify each observed quantity as `measured` or `physically_inconsistent`;
   classify unobserved supported quantities as `estimated`; preserve
   `unavailable`, `stale`, `late`, `invalid`, `duplicate` and `conflicting`.
9. Check physical consistency independently.
10. Evaluate withheld observations independently (never used for fitting).

`RECONCILED` requires at least one valid withheld validation observation that
passed; missing or invalid withheld data yields `INSUFFICIENT_EVIDENCE`, and a
failed withheld validation yields `PHYSICALLY_INCONSISTENT`. Every
non-reconciled result carries at least one structured abstention/rejection
reason, enforced by the result contract.

`ValidationSummary.excluded_count` reports withheld observations removed by
the freshness, quality, applicability or unit policies before residuals were
computed. Partial-invalid validation can therefore still reconcile using the
remaining valid observations; the excluded count and a warning make that
reduction explicit. The public `reconcile` contract also relies on the caller
to supply truly withheld validation windows: it does not inspect whether those
windows overlap the fitting windows. `reconcile_from_dataset` supplies disjoint
train and validation splits, but direct callers remain responsible for
disjointness.

Residual convention: `(measured − simulated) / declared_scale`, dimensionless,
positive when the measurement exceeds the simulation.

## 6. Physical consistency checks

For every reconciled window the layer checks:

- pump head gain equals discharge head minus suction head;
- hydraulic power equals `ρ g Q H`;
- electrical power only exists with the required motor/drive boundary;
- pipe head loss equals the node-head difference;
- junction pressure equals head minus elevation;
- continuity between pump flow, demand and reservoir outflow;
- pump operating envelope violations from the Stage 2 feasibility report.

A solver failure never yields a reconciled state: the result is `failed` with
the preserved solver code.

## 7. Result statuses and abstention

`reconciled`, `valid`, `measured`, `estimated`, `stale`, `late`, `unavailable`,
`invalid`, `duplicate`, `conflicting`, `insufficient_evidence`,
`non_identifiable`, `physically_inconsistent`, `failed`.

Abstention is explicit: no parameter estimate is returned when observability or
identifiability fails before fitting; unsupported model quantities are
`unavailable` with the reason recorded. After a fit, a rejected result may
retain the fitted values as diagnostic evidence, but they are not accepted
estimates and no reconciled state is claimed. A bound-active rejection occurs
before the post-fit assessment, so that path may carry no post-fit diagnostics.
An invalid declared parameter target is reported as `parameter_ineligible`
rather than being folded into `insufficient_observations`. No uncertainty
interval is reported because none is calibrated or validated.

## 8. Tests

- Contracts and policies: missing/masked/outage, event vs arrival, stale,
  invalid units, missing source, inapplicability, duplicates, conflicts,
  cross-configuration and cross-unit identity, source preservation,
  determinism.
- End-to-end on WP03 data: complete coverage, sparse pressure, sparse flow,
  noise, constant bias limitation, physical inconsistency, delayed arrivals,
  stale data, masked data, solver failure, two-parameter confounding,
  validation independence, partial-invalid validation reporting, invalid
  declared parameter targets, determinism, test-split exclusion.

No general missing-data tolerance is claimed. The tests are small synthetic
demonstrations, not field validation or proof of generalization.

## 9. Known limitations

- Only two parameter groups; sensor bias is not estimated.
- A 1 m pressure bias can currently be absorbed without a bias parameter
  (documented by a test). **`RECONCILED` does not prove sensor-bias absence**;
  bias diagnosis is a separate, incomplete capability.
- Finite-difference sensitivities depend on step size and EPANET precision.
- No uncertainty intervals are reported; fitted values retained on rejected
  results are diagnostic evidence only, not accepted parameter estimates.
- Validation is limited to the withheld windows supplied by the caller.
  Partial-invalid validation can reconcile using the remaining valid
  observations; `excluded_count` and a warning expose the reduction. The public
  `reconcile` function does not enforce train/validation disjointness, so direct
  callers must provide genuinely withheld windows.
- Direct `reconcile` calls still report `test_split_used=false` in result
  metadata; that field is not proof of split isolation. `reconcile_from_dataset`
  remains the authoritative dataset path.
- `unit` is part of the physical identity key, but it is currently latent
  because the policy accepts only one unit per quantity (`m`, `m3/s`, `W`). The
  alternate-unit regression protects the key if that policy changes.
- Steady-state DDA only; no temporal state estimation.
- The zero-flow closed-pump head-gain semantics remain an open Stage 2
  decision and were not changed.
- There is no field validation; the tests are small synthetic demonstrations,
  not evidence of field generalization.
- No Git repository/history or dependency lockfile exists, so environment
  reproducibility is not fully pinned.

## 10. Scope confirmation

WP06, WP07, WP08–WP09, WP10, ML training, pump-combination optimization,
forecasting, UI, API, database, live telemetry and SCADA/PLC/VFD writes were
**not** started. Stage 2 and WP03 source/tests and the WP04 implementation
remain unmodified.
