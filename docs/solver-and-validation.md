# Solver Configuration and Validation Evidence

## 1. Solver identity

| Item | Value |
|---|---|
| Simulation adapter | `wntr.sim.epanet.EpanetSimulator` |
| WNTR | 1.5.0 |
| EPANET toolkit | 2.2 (numeric version 20200) |
| Head-loss model | Darcy–Weisbach (`D-W`) |
| Demand model | Demand-driven analysis (`DDA`) |
| EPANET input flow units | LPS |
| AHI internal units | SI (m, m³/s, Pa, W) |
| Simulation duration | 0 s (single steady snapshot) |

The adapter records the WNTR version, EPANET numeric and display version, input
file version, head-loss model, friction formulation, demand model, input flow
units, viscosity, density, gravity and the main convergence settings (trials,
accuracy, check frequency, maximum checks and damping limit) in `SolverInfo` on
every result. It never silently substitutes WNTR's
`WNTRSimulator` (which uses Hazen–Williams) and never substitutes a different
head-loss or demand model.

## 2. Configuration used

```text
headloss                D-W
demand model            DDA
accuracy                1e-8
trials                  200
check frequency         2
max checks              10
damping limit           0
unbalanced              STOP
viscosity               configured relative viscosity
density                 998.2 kg/m³ (default)
gravity                 9.80665 m/s²
```

The viscosity setting is a **relative** EPANET viscosity. The AHI default is
`1.02193344e-6 m²/s`, i.e. EPANET's documented default of `1.1e-5 ft²/s`
converted to SI, so the relative value is `1.0`. This differs from the physical
viscosity of water at 20 °C (`1.004e-6 m²/s`); the selected value is preserved
in `SolverInfo` and in the fixture comparisons.

## 3. Adapter conversion rules

### 3.1 Domain to solver

- Reservoir `head_m` becomes EPANET base head.
- Junction `elevation_m` and `demand_m3_s` become EPANET elevation and base
  demand. `required_pressure_m` is not sent to EPANET; it is used only by AHI
  feasibility assessment.
- Pipe absolute roughness is passed in metres; WNTR converts it correctly for
  the metric LPS input file. Minor loss is passed as the EPANET loss coefficient.
- Pump curves are written as head curves with SI flow and head. Efficiency
  curves are written separately in percent because EPANET expects percent, but
  EPANET's own energy report is not used: AHI evaluates its efficiency curve at
  the simulated operating flow and calculates shaft and electrical power with
  the equations in the engineering model.
- Running pumps are initially open. Stopped and standby pumps are initially
  closed.
- Parallel pumps use the same suction and discharge nodes; EPANET 2.2 supports
  multiple pumps between the same pair of nodes.

### 3.2 Solver to domain results

WNTR returns SI values after conversion: flow in m³/s, head and pressure in m,
velocity in m/s. Additionally:

- EPANET's pipe result named `headloss` is a **hydraulic gradient** (m/m), not a
  total head loss. AHI computes total pipe head loss from node total heads:
  `H_start − H_end`, and reports its magnitude and gradient.
- EPANET's pump result may report `headloss` as a negative head gain. AHI uses
  total heads at the pump suction and discharge nodes instead.
- EPANET's reported friction factor includes minor losses as an equivalent
  friction gradient. AHI therefore names the raw value
  `solver_friction_factor` and does not present it as a pure Darcy friction
  factor. For a pipe with `K`, `L` and `D`, the reported value is approximately
  `f_DW + K·D/L`; this was confirmed empirically.
- EPANET's reported node demand at a reservoir is negative; AHI reports
  `net_outflow_m3_s = −demand`.

### 3.3 Isolation and cleanup

Each simulation runs in a unique temporary directory with a unique file prefix.
This avoids a WNTR 1.5.0 race where concurrent runs in one working directory
reuse `temp.inp` and fail with spurious errors. Temporary EPANET input, report
and binary files are removed with the directory.

WNTR warnings and EPANET report warnings/errors are captured, deduplicated and
attached to `SimulationResult.warnings`. Fatal messages such as a disconnected
node or an unsolved network raise `SimulationError` with the captured warnings.
Non-convergence is also an explicit error. Negative pressures are returned as
a simulated result and flagged by feasibility assessment rather than hidden.

## 4. Darcy–Weisbach friction behaviour

The independent AHI engineering calculation solves Colebrook–White. EPANET 2.2
uses an explicit Swamee–Jain approximation for turbulent flow. This is a known
solver characteristic, not a configuration error.

FX01 check (ν = 1.02193344e-6 m²/s, Q = 0.04 m³/s, D = 0.25 m, L = 200 m,
ε = 1.0e-4 m, K = 0.5):

| Quantity | Independent AHI reference | EPANET 2.2 simulation |
|---|---:|---:|
| Reynolds number | 199,346 | — |
| Colebrook friction factor | 0.018297196 | — |
| Pure EPANET friction factor (after removing `K·D/L`) | — | 0.018391899 |
| Total head loss | 0.512496657 m | 0.514644623 m |
| Relative head-loss difference | — | 0.419% |

The test asserts agreement within 0.5% and separately checks that the solver
configuration is D-W. The difference is documented; it is not treated as an
exact match.

## 5. Pump-curve behaviour

AHI evaluates every pump curve by piecewise-linear interpolation. EPANET 2.2
treats the same supplied points according to their count; this was verified
directly against the adapter:

| Supplied points | EPANET 2.2 treatment | Agreement with AHI |
|---|---|---|
| 2 | piecewise linear | agrees at all flows |
| exactly 3 | power-law fit `H = A − B·Q^C` through the three points | agrees at supplied points; differs between them |
| more than 3 | piecewise linear | agrees at all flows |

For the three-point FX02 curve `(0, 45), (0.03, 38.25), (0.06, 18)`:

| Flow | AHI linear head | EPANET fitted head |
|---:|---:|---:|
| 0.030 m³/s (supplied point) | 38.2500 m | 38.2500 m |
| 0.045 m³/s (between points) | 28.1250 m | 29.8125 m |
| 0.060 m³/s (supplied point) | 18.0000 m | 18.0000 m |

A four-point or larger curve passes through the same flows with identical
linear interpolation in both models. Consequently:

- FX02 and FX03 operate at the supplied `0.03 m³/s` point, where the models
  agree exactly;
- FX04 checks the solver's equal-head split against an independent
  analytic/power-law calculation rather than AHI's linear evaluation;
- an explicit assumption records that a three-point curve may differ between
  supplied points.

Variable-speed tests confirmed the affinity behaviour
`H(Q, s) = s²·[A − B·(Q/s)^C]` for the EPANET-fitted curve. FX02 uses a speed
of 0.8 and a demand chosen so the base-curve flow lands on a supplied point.

## 6. Analytical fixtures and measured results

### FX01 — pipe Darcy–Weisbach

Network: reservoir at 60 m → 200 m pipe (D = 0.25 m, ε = 1e-4 m, K = 0.5) →
junction with demand 0.04 m³/s.

- Independent head loss: 0.512497 m.
- Simulated head loss: 0.514645 m.
- Difference: 0.419%.
- Simulated flow: 0.040000 m³/s; simulated junction head: 59.485355 m.
- Invalid flow, length, diameter, roughness, minor loss, viscosity and gravity
  inputs are rejected. Zero flow returns zero loss without inventing a friction
  factor. Relative roughness ≥ 0.1 is rejected.

### FX02 — single pump

Network: reservoir at 10 m → pump → discharge node → 200 m pipe → delivery
junction at demand 0.03 m³/s. Pump curve points:
`(0, 45), (0.03, 38.25), (0.06, 18)` m³/s–m.

| Quantity | Result |
|---|---:|
| Simulated flow | 0.030000 m³/s |
| Pump head gain | 38.250000 m |
| Suction head | 10.000000 m |
| Discharge head | 48.250000 m |
| Delivery junction head | 47.951656 m |
| Independent Colebrook–White pipe loss | 0.297332 m |
| Simulated pipe head difference (discharge − delivery) | 0.298344 m |
| Hydraulic power | 11,232.876 W |
| Pump efficiency (linear curve at 0.03) | 0.718750 |
| Shaft power | 15,628.349 W |
| Electrical power (VFD: motor 0.93, drive 0.97) | 17,324.408 W |
| SEC | 0.160411 kWh/m³ |

Without a motor boundary, shaft power is reported but electrical power, wire-
to-water efficiency and SEC are `None`. Without an efficiency curve, shaft and
electrical power are `None`. If the operating flow is outside the efficiency
curve, electrical power is disabled with an explicit warning. Electrical power
requires an operating-point pump efficiency plus the efficiency boundaries of
the declared drive type: direct-motor operation uses motor efficiency only,
while VFD operation requires both motor and drive efficiency and rejects a
missing drive rather than assuming 100%. The pump head gain (38.25 m) is
asserted to be different from the discharge pressure head (48.25 m), and the
delivery pressure is compared with an independent Colebrook–White pipe loss.

**Fixture history.** An earlier development version of FX02 used demand
0.04 m³/s. At that flow EPANET's three-point power-law fit gives 33.0 m head,
and the resulting electrical power with efficiency 0.725, motor 0.93 and drive
0.97 is 19,756.932 W. Those values are **not** the final FX02 fixture; they
survive only as independent arithmetic vectors in
`tests/test_units_and_energy.py`. The final FX02 fixture was moved to
0.03 m³/s so that the operating point is a supplied curve point where AHI's
linear interpolation and EPANET's fit agree. Its verified values are 0.03 m³/s,
38.25 m head, 11,232.876 W hydraulic, 15,628.349 W shaft, 17,324.408 W
electrical and 0.160411 kWh/m³ SEC. At 0.04 m³/s the AHI linear domain curve
would return 31.5 m while EPANET returns 33.0 m, which is why the earlier
fixture is superseded rather than retained as a hydraulic reference.

Variable-speed FX02 at `s = 0.8`, demand 0.024 m³/s: simulated head gain
24.48 m, equal to `0.8² × 38.25 m`.

### FX03 — parallel pumps

Network: reservoir → suction header → two identical pumps sharing the same
suction and discharge headers → discharge header → delivery pipe → junction
with demand 0.06 m³/s. Curve per pump: `(0, 45), (0.03, 38.25), (0.06, 18)`.

| Quantity | Result |
|---|---:|
| Pump PA flow | 0.030000 m³/s |
| Pump PB flow | 0.030000 m³/s |
| Total pump flow | 0.060000 m³/s |
| Common head gain | 38.250000 m |
| Total hydraulic power | 22,465.751 W |
| Total electrical power (both with boundaries) | 34,830.540 W |
| Total SEC | 0.161252 kWh/m³ |

The fixture asserts individual flows and the common head, not merely a sum of
rated flows. One stopped or standby pump is closed with zero flow, zero added
head and zero hydraulic power while the running pump supplies the demand.
Partial energy boundaries produce `None` network totals rather than an
incomplete sum.

### FX04 — dissimilar pump curves

Parallel station, total demand 0.06 m³/s.

Equal shutoff head 45 m, coefficients `B_A = 6000`, `B_B = 4000`:

| Pump | Simulated flow | Simulated head gain |
|---|---:|---:|
| PA (steeper) | 0.026969 m³/s | 40.635913 m |
| PB (flatter) | 0.033031 m³/s | 40.635913 m |

The analytic equal-head split is `Q_A/Q_B = √(B_B/B_A)` with
`Q_A + Q_B = 0.06`; the test matches within 1e-7 m³/s.

Different shutoff heads 45 m and 35 m with coefficients 6000 and 4000:

| Pump | Simulated flow | Simulated head gain |
|---|---:|---:|
| PA | 0.043095 m³/s | 33.856894 m |
| PB | 0.016905 m³/s | 33.856894 m |

An independent bisection solution of the equal-head/total-flow equations
matches within 1e-6 m³/s. This demonstrates that dissimilar pump curves are
handled by the solver rather than by assuming equal flow split.

## 7. Negative and boundary coverage

The test suite includes:

- disconnected demand and disconnected zero-demand nodes rejected by domain
  topology validation;
- invalid IDs, duplicate IDs, missing references, bad station headers and
  duplicate station assignment;
- invalid pump curves (non-monotonic, missing shutoff, non-positive shutoff,
  too few points) and invalid efficiency curves;
- invalid diameter, length, roughness, minor loss, flow, viscosity and gravity;
- fixed-speed, variable-speed, min/max speed and out-of-range speed rules;
- stopped and standby pump behaviour;
- insufficient delivery pressure, negative pressure, high pressure, high
  velocity and pump outside its envelope;
- Hazen–Williams and pressure-driven demand requested explicitly and rejected
  with `UnsupportedModelError`;
- a closed pump that disconnects demand producing a clear `SimulationError`
  with captured EPANET warnings;
- architecture tests proving the domain and engineering layers do not import
  WNTR.

## 8. Test and static-check status

- `pytest`: **80 passed**.
- `ruff check src tests`: clean.
- `ruff format --check src tests`: clean.
- `mypy src`: clean under strict mode, with an explicit override for the
  untyped WNTR package.

## 9. Open questions and next-stage boundaries

1. Whether AHI should adopt EPANET's three-parameter power-law evaluation for
   exactly three-point curves, or continue with piecewise-linear interpolation.
   Both are defensible; the current choice is explicit and tested, and the
   discrepancy is confined to between-point evaluations of three-point curves.
2. Whether Stage 3 requires pressure-driven demand, extended-period simulation,
   tank modelling, pump controls or multi-station coupling. None is implemented
   here.
3. How efficiency curves and motor/drive boundaries will be sourced and
   validated for customer projects. Stage 2 accepts only explicit inputs.
4. Whether future work needs NPSH, cavitation, minimum-flow protection, surge or
   transient analysis. These are outside the Stage 2 validated scope.

Successful solver execution is **not** a claim of field accuracy. The evidence
in this document is analytical and software-level only.
