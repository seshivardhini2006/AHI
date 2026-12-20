# AHI Stage 3 / WP03 — Synthetic Pumping-Network Data Factory

## 1. Purpose and boundaries

WP03 generates reproducible synthetic pumping-network trajectories and
imperfect sensor observations on top of the frozen Stage 2 hydraulic
foundation. Its purpose is scientific data generation with an explicit
separation between:

- **simulated truth** produced by the EPANET 2.2 solver through the Stage 2
  adapter, and
- **synthetic observations** produced afterwards by a configurable sensor
  error model.

WP03 is **not** a machine-learning stage. It contains no model training,
neural network, graph learning, calibration, inverse modelling, pump
optimization, ranking, forecasting, anomaly detection, UI, API, database,
SCADA/PLC/VFD integration or equipment control.

All data is synthetic. It is **not** real customer measurement, field
validation, verified pump performance or proof of energy savings.

## 2. Architecture

| Module | Responsibility |
|---|---|
| `ahi.synthetic.types` | Shared enums: network family, trajectory kind, element type, observation quality, split name |
| `ahi.synthetic.config` | Generator configuration, bounded parameter ranges, deterministic seed derivation, canonical hashing |
| `ahi.synthetic.networks` | Parametric network families, parameter sampling, Stage 2 `Network` construction |
| `ahi.synthetic.scenarios` | Causal operating trajectories and scenario definitions |
| `ahi.synthetic.truth` | Repeated solver execution, long-format truth records, failure/rejection recording |
| `ahi.synthetic.observations` | Sensor definitions and imperfect observation generation |
| `ahi.synthetic.splits` | Group-level train/validation/test assignment with leakage checks |
| `ahi.synthetic.export` | Explicit Parquet schemas and JSON manifests |
| `ahi.synthetic.pipeline` | End-to-end `build_dataset` / `generate_dataset` orchestration |

The Stage 2 layers are reused unchanged:

```text
ahi.domain       -> physical network and pump curve validation
ahi.engineering  -> SI units and power/efficiency equations
ahi.simulation   -> WNTR/EPANET adapter (the only WNTR import)
```

WP03 lives outside the solver boundary. It calls the public
`EpanetAdapter.simulate()` interface and consumes AHI-owned result types.

## 3. Network families and parameter ranges

Supported families are the Stage 2 validated combinations:

- `single_pump` (FX02 shape),
- `parallel_identical` (FX03 shape),
- `parallel_dissimilar` (FX04 shape).

Every sampled configuration is constructed as a Stage 2 `Network`, which runs
domain validation immediately. The generator does not add tanks, valves,
complex branches, multi-station coupling or transient hydraulics.

Bounded experimental ranges (defaults, all configurable in
`ParameterRanges`):

| Parameter | Default range | Use |
|---|---|---|
| Head scale | 0.7–1.3 × nominal | Pump curve scaling |
| Flow scale | 0.7–1.3 × nominal | Pump curve scaling |
| Speed ratio | 0.75–1.00 | Variable-speed trajectories |
| Pipe length | 100–500 m | Seed fixtures |
| Pipe diameter | 0.2–0.3 m | Seed fixtures |
| Absolute roughness | 0.01–0.3 mm | Converted to metres for the solver |
| Grouped resistance | 0.7–1.3 × | Minor-loss coefficient multiplier |
| Demand | 0.6–1.4 × nominal | Operating trajectories |
| Source total head | 15–25 m | Reservoir boundary |
| Motor efficiency | 0.90–0.96 | Explicit boundary |
| Drive efficiency (VFD only) | 0.94–0.98 | Explicit boundary |

These are **experimental sampling proposals**, never verified customer or OEM
operating limits. Pump curves are scaled point-wise, so the validated
strictly-decreasing head-flow shape is preserved.

## 4. Scenario structure

Each `Scenario` records:

- stable `scenario_id`, `configuration_id` and `parent_trajectory_id`;
- network family and generator version;
- the derived random seed and demand scale;
- trajectory kind;
- the full `NetworkParameters` (curves, pipe, efficiencies, drive type,
  pressure requirement, envelope);
- an ordered tuple of `OperatingPoint` values.

Each operating point records:

- UTC timestamp and elapsed seconds;
- junction demand;
- source total head;
- relative pump speed;
- pump A and (for parallel families) pump B state.

Unit system (`SI`) and provenance (`synthetic_scenario_definition`) are stored
on the scenario.

### Trajectory kinds

| Kind | Behaviour |
|---|---|
| `constant` | Constant demand |
| `step` | One demand step |
| `ramp` | Linear demand ramp |
| `multi_step` | Repeating multi-level demand pattern |
| `source_change` | Bounded reservoir-head changes at constant demand |
| `speed_change` | Variable-speed pump points within `[0.75, 1.0]` |
| `status_change` | Parallel pump running/standby combinations |

Every point is a separate steady-state solve. This is **not** transient or
extended-period simulation: Stage 2 is steady-state DDA, and WP03 does not
claim otherwise. Trajectory kinds rotate deterministically across
configurations so the supported set is reproducible.

## 5. Simulated truth

Truth is generated only by executing the Stage 2 solver for each operating
point. There is no fabricated hydraulic value. Each truth row is long-format
and identifies `element_type` and `element_id`:

| Element | Recorded values |
|---|---|
| `network` | Total pump flow, total hydraulic/shaft/electrical power, feasibility, violations, warnings |
| `pump` | State, speed, flow, discharge head, head gain, hydraulic power, pump efficiency, shaft power, motor/drive efficiency, drive type, electrical power, solver status |
| `pipe` | Flow, signed head loss, velocity |
| `junction` | Demand, head, pressure, `pressure_ok` |
| `reservoir` | Head, net outflow |

Electrical power is only present when the Stage 2 policy is satisfied:
an operating-point pump efficiency plus a motor efficiency, and an explicit
drive efficiency for VFD operation. No efficiency is inferred from the
head-flow curve and no unity drive is substituted.

### Failure and rejection recording

- Solver exceptions become `GenerationFailure` entries with a reason, code,
  message and solver warnings.
- Points violating pump envelope, negative flow, speed range, stopped-pump
  flow or non-positive head gain are recorded as
  `operating_limit_violation` and are **not** emitted as truth rows.
- Low pressure is not hidden: it is preserved in the pressure fields and
  `pressure_ok`, and remains visible in feasibility violations.

## 6. Synthetic observations

Observations are generated **after** truth and never modify it. Sensors cover
delivery pressure, source head, pump flow/head/power, and pipe flow/loss
(family-dependent). The observation model supports:

- Gaussian sensor noise;
- per-sensor static bias;
- random missing observations;
- static sensor masks;
- temporary sensor outages with an outage ID;
- measurement delays;
- distinct event and arrival timestamps.

Every row preserves sensor ID, quantity, value, unit, event timestamp,
arrival timestamp, quality, missing reason, outage ID, noise model, noise
sigma, bias, delay, scenario ID, unit system and the explicit
`synthetic_observation` source.

Values are derived only from the truth row at the **event** timestamp. A
delayed observation never reads future truth, and missing observations carry
`value = None` rather than a hidden ground-truth value.

## 7. Reproducibility

Every random draw uses `random.Random` seeded from:

```text
derive_seed(base_seed, stable_string_parts...)
  = first 64 bits of SHA-256("base_seed:part:part:...")
```

Per-observation streams are keyed by scenario, sensor and timestamp, so adding
a mask or outage does not shift unrelated noise. The same configuration and
seed reproduce identical scenario definitions, truth, observations, splits and
manifest hashes.

The configuration hash is SHA-256 over canonical sorted JSON of the full
generator configuration.

## 8. Export format

`generate_dataset(config, output_dir)` writes exactly five artifacts:

### `graph.json`

Physical configurations (curves, pipe parameters, efficiencies, drive type,
envelope, topology), scenario definitions with operating points, solver
identity, SI units and `"synthetic": true`. Excluded capabilities are listed
explicitly.

### `truth.parquet`

Explicit schema, one row per element per timestamp. Columns:

```text
timestamp, scenario_id, configuration_id, family, trajectory_kind,
element_type, element_id, pump_state, speed, flow_m3_s, head_m, pressure_m,
pressure_ok, head_gain_m, head_loss_m, velocity_m_s, hydraulic_power_w,
pump_efficiency, shaft_power_w, motor_efficiency, drive_efficiency,
drive_type, electrical_power_w, solver_status, feasible, violations,
warnings, unit_system, provenance
```

`timestamp` is `timestamp[us, UTC]`; provenance is
`synthetic_simulated_truth`.

### `observations.parquet`

```text
observation_id, sensor_id, scenario_id, configuration_id, quantity,
element_type, element_id, value, unit, event_timestamp, arrival_timestamp,
quality, missing_reason, outage_id, noise_model, noise_sigma, bias, delay_s,
source, unit_system
```

Timestamps are `timestamp[us, UTC]`; source is `synthetic_observation`.

### `split_manifest.json`

Split seed, strategy, group-to-split and scenario-to-split maps, counts and
leakage checks. Normalization statistics are explicitly `not_computed`.

### `generator_manifest.json`

Generator name/version, all seeds, solver identity and versions, dependency
versions, the full generator configuration, configuration hash and
per-configuration hashes, row counts, numerical diagnostics, every
failure/rejected scenario, units and provenance.

### Parquet dependency

Parquet export uses **PyArrow** (`pyarrow>=15`), declared in
`pyproject.toml`. It is the standard columnar Parquet implementation and
requires no additional runtime service. PyArrow ships no `py.typed` marker, so
`mypy` uses the same explicit `ignore_missing_imports` boundary pattern as for
WNTR; PyArrow use is confined to `ahi.synthetic.export`.

## 9. Splits and leakage prevention

Splits are assigned to **physical configuration groups** before any
trajectory/window exists:

- group IDs are sorted and shuffled with the explicit split seed;
- group counts follow the configured train/validation fractions;
- every scenario inherits its configuration's split;
- the manifest stores group IDs, scenario IDs, split seed and counts;
- overlap checks assert that no configuration or parent trajectory appears in
  more than one split.

No normalization or preprocessing statistics are computed, so test data
cannot influence them. Hidden physical parameters and future observations are
not present in observation inputs.

## 10. Example

Generate a small dataset and reopen it:

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe examples\generate_synthetic_dataset.py --output artifacts\synthetic-example
```

The script prints the generation summary, reopens both Parquet files and reads
the manifest back. Programmatically:

```python
from pathlib import Path

from ahi.synthetic import GeneratorConfig, generate_dataset
from ahi.synthetic.export import read_observations, read_truth

report = generate_dataset(GeneratorConfig(), Path("artifacts/synthetic"))
truth = read_truth(Path("artifacts/synthetic/truth.parquet"))
observations = read_observations(Path("artifacts/synthetic/observations.parquet"))
```

## 11. Limitations

- Hydraulics inherit every Stage 2 solver limitation: steady-state DDA,
  EPANET's Swamee–Jain friction approximation, no tanks/valves/transients,
  and a documented three-point pump-curve difference between AHI linear
  interpolation and EPANET's power-law fit.
- Negative pressures are possible and are flagged, not silently corrected.
- Motor and drive efficiencies are user-supplied scalar assumptions, not
  measured or load-dependent values.
- Sensor noise is Gaussian and bias is constant; real sensor drift,
  correlation, quantization effects and gross errors are not modelled.
- Delays are simple non-negative offsets; no network latency model or
  out-of-order stream semantics are implemented.
- Each trajectory point is an independent steady-state solve; there is no
  temporal coupling, tank dynamics or transient state.
- The parameter ranges are experimental proposals, not equipment limits.
- Synthetic agreement with the solver is not evidence of field accuracy.

## 12. Open Stage 2 boundary question: zero-flow closed pump

WP03 inherits the following Stage 2 adapter behaviour; it is recorded here for
a separate decision and **has not been changed**.

Exact behaviour observed in the audit:

- A pump whose domain state is `running` can be closed by EPANET's check valve
  when the discharge head exceeds its shutoff head. The solver reports status
  `closed` and flow `0.0`.
- `PumpResult.head_gain_m` in that case is the **static differential**
  `discharge_head - suction_head` (for example `40.872 m`), because
  `src/ahi/simulation/epanet.py` zeroes the head gain only for non-running
  domain states, not for a zero-flow or solver-closed pump.
- `hydraulic_power_w` is `0.0` (flow is below tolerance) and
  `electrical_power_w`, `wire_to_water_efficiency` and SEC are `None` (no
  operating-point efficiency at zero flow). No energy is invented.
- `pump_state` in the result is the declared domain state (`running`) while
  `solver_status` is `closed`; both are preserved.
- Stage 2 feasibility flags the pump as outside its envelope when the static
  head exceeds the curve shutoff. WP03 records that operating point as an
  `operating_limit_violation` and does not emit it as truth.

Is it physically meaningful? The differential is a real static pressure
difference across a closed element, but it is **not** head added to the fluid:
at zero flow no hydraulic energy is transferred. Reporting it in the
`head_gain_m` field is therefore semantically misleading even though the power
fields remain correct.

Proposed separate Stage 2 decision (requires explicit approval, not applied):

1. Zero `head_gain_m` when solver status is `closed` or flow is below
   tolerance, while retaining `suction_head_m` and `discharge_head_m` for
   auditability; or
2. Keep the differential but expose it under an explicitly named static
   differential field and exclude closed pumps from the head-envelope check.

Either option changes Stage 2 result semantics and its tests, so it is outside
this WP03 remediation.
