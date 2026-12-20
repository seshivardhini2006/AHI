# AHI Stage 4 / WP04 — Parameter Identifiability and Robust Calibration

**Status: ACCEPTED WITH LIMITATIONS.** WP04 was independently reviewed and is
frozen with the limitations recorded in this document.

## 1. Purpose and boundaries

WP04 is a numerical inverse-calibration baseline. It answers:

1. Which physical parameters are identifiable from the available measurements?
2. How sensitive are the measured outputs to each candidate parameter?
3. Are parameters distinguishable or confounded?
4. Does a bounded numerical calibration produce a physically defensible result?
5. Does it predict withheld operating windows adequately?
6. When is there insufficient evidence to estimate a parameter?

WP04 is **not** a neural network, machine-learning model, pump-combination
optimizer or continuous state estimator. It contains no training, no learned
surrogate, no forecasting, no UI/API/database and no live plant integration.

## 2. Calibration architecture

| Module | Responsibility |
|---|---|
| `ahi.calibration.types` | Typed contracts: parameters, bounds, scaling, observations, windows, problem, configuration |
| `ahi.calibration.forward` | Applies an approved proposal to a Stage 2 `Network`, runs `EpanetAdapter`, extracts predictions, preserves failures |
| `ahi.calibration.residuals` | Dimensionless scaled residuals with explicit invalid reasons |
| `ahi.calibration.sensitivity` | Bounded normalized finite-difference Jacobian, SVD, rank, conditioning, confounding |
| `ahi.calibration.identifiability` | Evidence-gated diagnostics and rejection reasons |
| `ahi.calibration.fitting` | Bounded robust least squares via `scipy.optimize.least_squares` |
| `ahi.calibration.validation` | Withheld-window metrics and optional parameter recovery |
| `ahi.calibration.problems` | Adapts Stage 2 networks and WP03 datasets/group splits into calibration problems |
| `ahi.calibration.results` | Structured result contract with invariant checks |
| `ahi.calibration.calibrate` | Orchestration: baseline → sensitivity → identifiability → fit → boundary → validation |

No hydraulic equation is duplicated. WNTR/EPANET objects remain confined to
`ahi.simulation.epanet`.

## 3. Parameters and supported groups

`CalibrationParameter` carries a stable ID, kind, physical meaning, unit,
reference value, inclusive bounds, scaling transform, target element type/IDs,
eligibility and evidence.

Supported groups (deliberately minimal):

| Kind | Target | Meaning |
|---|---|---|
| `pipe_resistance_multiplier` | Grouped Stage 2 pipes | Multiplies the major (length) and minor-loss (`K`) resistance terms. It is a grouped-resistance proxy, not a claim about as-built length. |
| `pump_efficiency_multiplier` | Grouped pumps | Multiplies every point of the supplied pump efficiency curve, keeping it in `(0, 1]`. Eligible only when pump-specific electrical-power observations support it and the pump has an explicit efficiency curve, motor efficiency and (for VFD) drive efficiency. |

No other parameter group is introduced. Pump-efficiency eligibility is evaluated on **calibration-split windows only**: a power observation that exists only in the withheld validation split cannot make the parameter eligible. Station or network power totals are never treated as individual pump power. A pump-efficiency parameter whose upper bound would push any efficiency-curve point above 1.0 is rejected when the `CalibrationProblem` is constructed, before any EPANET run.

## 4. Residual formulation and scaling

```text
r_i = (measured_i - simulated_i) / scale_i
```

- Positive residual: measurement exceeds simulation.
- `scale_i` is the declared measurement uncertainty in the observation unit,
  so residuals are dimensionless.
- Non-finite measurements, non-positive scales and unsupported quantities are
  rejected at construction.
- A missing prediction is recorded as an invalid residual with a reason
  (`predicted_value_unavailable`, `forward_model_failed:<code>`, ...). It is
  never replaced by zero or an invented value.
- Observation provenance is preserved in every residual entry.

## 5. Sensitivity methodology

Parameters are perturbed in bounded normalized coordinates `u ∈ [-1, 1]`:

```text
linear: p = (lower + upper)/2 + u * (upper - lower)/2
log:    p = exp( ln(lower) + (u + 1)/2 * (ln(upper) - ln(lower)) )
```

The Jacobian is `∂(scaled residual)/∂u`, computed by central differences when
both sides are inside the bounds and one-sided differences at a bound. The step
is `CalibrationConfig.sensitivity_step` (default `1e-3` in normalized units).

- Failed solver evaluations are reported as `FailedPerturbation` and exclude
  the parameter from the SVD; they are never treated as zero sensitivity.
  `parameter_sensitivities` preserves every parameter ID, using `None` for a
  failed perturbation, and `jacobian_parameter_ids` gives the explicit column
  ordering of the Jacobian.
- The step must be large enough to exceed EPANET's convergence/output
  precision. This is a documented numerical limitation, not a claim of exact
  derivatives.
- Diagnostics: singular values, numerical rank (relative machine tolerance),
  minimum singular value, condition number, parameter column norms, pairwise
  column cosines and nuisance-direction cosines.
- Identifiability is assessed **twice**: at the reference values before fitting
  and again at the fitted estimate. Both diagnostic sets are retained in the
  result. If the post-fit assessment fails, the attempt cannot be accepted.

## 6. Identifiability and confounding

Before fitting, the following are checked:

- at least one eligible parameter;
- observation count ≥ `min_observations_per_parameter × parameter count`;
- no failed perturbations;
- full numerical rank;
- minimum singular value ≥ provisional threshold;
- condition number ≤ provisional threshold;
- per-parameter sensitivity ≥ minimum;
- no parameter pair above the confounding cosine threshold;
- no parameter direction confounded with a constant sensor-bias direction;
- no parameter direction confounded with the centered demand direction
  (Pearson-type cosine, only when demand is available for every active row).

If any blocking diagnostic is present, the result is
`INSUFFICIENT_EVIDENCE` and **no parameter is estimated**.

## 7. Numerical solver configuration

`scipy.optimize.least_squares` with:

- normalized coordinates and hard bounds `[-1, 1]` (`method="trf"`);
- `loss="soft_l1"`, `f_scale=1.0`;
- explicit finite-difference Jacobian using `optimizer_diff_step` (default
  `1e-3` normalized units);
- `max_nfev`, `ftol`, `xtol`, `gtol` configurable;
- deterministic execution (no random draws);
- termination, cost, optimality, evaluation count and active mask recorded;
- bound-active parameters detected from the optimizer mask and normalized
  proximity.

SciPy's own `diff_step` is relative to `x`; at the normalized reference
(`x = 0`) it degenerates to ~`1e-8`, below EPANET's output precision and
producing a zero Jacobian. WP04 therefore supplies an explicit bounded
finite-difference Jacobian. This is a solver-precision consideration, not a
change to Stage 2.

No uncertainty interval is reported. WP04 does not implement a justified
uncertainty estimator, and it does not invent confidence intervals.

## 8. Validation methodology

- Calibration and validation windows must be disjoint; this is enforced at
  problem construction.
- `problem_from_dataset` uses WP03's group-level split: calibration windows
  come from the configured calibration split (default `train`) and validation
  from `validation`. The `test` split is excluded from both fitting and
  validation.
- Validation metrics are computed only from validation windows:
  scaled RMS, maximum absolute residual, validation/calibration RMS ratio and
  optional parameter recovery error against known synthetic values.
- `ACCEPTED` requires at least one valid withheld validation observation.
  Missing validation data, or validation windows that produce no valid
  residual, yield `INSUFFICIENT_EVIDENCE`; a failed validation yields
  `REJECTED`. A warning alone can never make an unvalidated result accepted.
- The RMS-ratio criterion is applied at its full strength
  (`validation_ratio_floor = 0.0`). The floor previously existed to avoid
  unstable ratios between near-zero RMS values, but it also allowed large
  relative degradation below 1.0 RMS. The stricter rule is deliberate: it can
  reject a well-estimated calibration when both RMS values are tiny, which is
  documented as conservative rather than treated as evidence of overfitting.
- No normalization or preprocessing statistic is computed, so test data cannot
  influence it.

## 9. Acceptance and rejection semantics

| Status | Meaning |
|---|---|
| `ACCEPTED` | Identifiability passed at the reference **and** at the estimate, the bounded robust fit succeeded, no bound is active, scaled RMS is within limit and withheld validation passed with at least one valid observation. |
| `REJECTED` | The problem was estimable but an engineering criterion failed: active bound, residual too large, failed validation or parameter recovery. |
| `INSUFFICIENT_EVIDENCE` | The data cannot distinguish the parameters, no valid withheld validation data exists, or identifiability degrades at the estimate. No estimate is justified. |
| `FAILED` | The forward solver or optimizer could not execute. The failure is preserved; no estimate is fabricated. |

`CalibrationResult.__post_init__` enforces that an accepted result has no
rejection reasons, a successful optimization, passing withheld validation with
a nonzero validation count, post-fit identifiability and at least one estimate;
every non-accepted result must state a reason.

## 10. Provisional thresholds and limitations

Defaults are **provisional engineering settings**, not validated universal
limits:

| Setting | Default | Meaning |
|---|---:|---|
| `min_singular_value` | 0.001 | Weakest identifiable direction |
| `max_condition_number` | 1e6 | Numerical stability of the inverse |
| `max_scaled_rms_residual` | 3.0 | Fit quality in measurement-scale units |
| `confounding_cosine_threshold` | 0.95 | Parameter-direction collinearity |
| `validation_rms_ratio` | 2.0 | Withheld/calibration degradation |
| `validation_ratio_floor` | 0.0 | Ratio enforced at all RMS magnitudes |

They must be reviewed for each application. They are not customer or OEM
thresholds.

## 11. Known scientific limitations

- Steady-state DDA only; no transients, tanks or temporal coupling.
- The forward model inherits every Stage 2 solver limitation, including
  Swamee–Jain friction and the three-point pump-curve difference.
- Finite-difference sensitivities are step-size dependent and limited by
  EPANET's numerical precision.
- Only two grouped parameter families are supported.
- Motor/drive efficiencies are user-supplied scalars.
- Sensor error is not jointly estimated; bias is only a confounding diagnostic.
  Bias *diagnosis* (a cosine warning) and bias *estimation* (fitting a bias
  parameter) are different capabilities, and only the former exists.
- No uncertainty intervals.
- A successful optimizer run is not evidence of a valid physical estimate.
- Calibration on synthetic data is not field validation.

### Model-mismatch evidence

Most recovery cases still use the same EPANET model to generate and fit the
measurements (an inverse crime), so they are optimistic. Controlled mismatch
experiments now additionally cover: a Colebrook–White generation model fitted
with EPANET's Swamee–Jain formulation, a 10 % demand error, a constant pressure
bias, and pressure-only coverage combined with friction mismatch. Expected
outcomes are deliberately not forced: mismatch may yield a close estimate with
a conservative rejection, an explicit `REJECTED`, or
`INSUFFICIENT_EVIDENCE`. The true network in recovery fixtures is constructed
by an independent test-side transform, not by `apply_proposal`.

These experiments document which assumptions differ; they are not field
validation.

### Reproducibility

The project has no Git repository and no dependency lockfile. Initializing Git
and generating a lockfile both require explicit approval and were **not**
performed. Current resolved versions are recorded in the final report;
`CalibrationResult.dependency_versions` records them at runtime.

## 12. Reproducible test commands

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest -q tests\test_calibration_parameters.py tests\test_calibration_sensitivity.py tests\test_calibration_fitting.py tests\test_calibration_recovery.py
.venv\Scripts\python.exe -m pytest -q tests\test_fx01_pipe_hydraulics.py tests\test_fx02_single_pump.py tests\test_fx03_parallel_pumps.py tests\test_fx04_dissimilar_pumps.py
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
.venv\Scripts\python.exe -m mypy src
```

## 13. Scope confirmation

WP05 (sparse-observation reconciliation), WP06 (continuous state estimation),
WP07 (tokenizer/graph proposal), WP08–WP09 (training), WP10 (scenario
optimization), ML training, calibration of pump combinations, UI, API,
database, live telemetry and SCADA/PLC/VFD integration were **not** started.
