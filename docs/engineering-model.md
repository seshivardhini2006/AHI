# AHI Stage 2 Engineering Model

## 1. Purpose and boundaries

Stage 2 provides the hydraulic foundation for the AHI pumping-network product.
It answers one question only: **for a defined steady-state network and scenario,
what are the flows, heads, pressures, pump operating points, and explicitly
bounded power/energy values?**

The model is not an optimizer, a pump selector, a forecaster, a controller or a
field-validation package. It does not write to equipment.

## 2. Layer architecture

| Layer | Package | Responsibility | Solver dependency |
|---|---|---|---|
| Domain | `ahi.domain` | Network elements, pump curves, states, topology, validation | None |
| Engineering | `ahi.engineering` | SI units, Darcy–Weisbach, hydraulic/shaft/electrical power, SEC | None |
| Simulation | `ahi.simulation` | Convert domain to WNTR/EPANET, execute, convert results, capture metadata | WNTR / EPANET |
| Assessment | `ahi.feasibility` | Pressure, velocity, demand and pump-envelope checks on AHI results | None |

WNTR/EPANET objects are confined to `ahi.simulation.epanet`. The domain and
engineering packages are guarded by an architecture test that imports them in a
subprocess and asserts that no `wntr` module is loaded.

## 3. Internal units

All AHI internal quantities are SI:

| Quantity | Unit |
|---|---|
| Length, elevation, head | m |
| Diameter, absolute roughness | m |
| Flow | m³/s |
| Pressure | Pa |
| Velocity | m/s |
| Density | kg/m³ |
| Kinematic viscosity | m²/s |
| Power | W |
| Energy | J |
| Specific energy consumption | J/m³ or kWh/m³ |
| Efficiency | fraction in (0, 1] |

Conversions at the boundary support m³/s, m³/h, L/s, L/min, US gpm, Pa, kPa,
bar, psi and metres of water. `mH2O` uses a conventional 1000 kg/m³ water
column and standard gravity; hydraulic head calculations use the caller's
density explicitly.

## 4. Domain elements and validation

### 4.1 Nodes

- **Junction**: fixed elevation, non-negative fixed demand, optional required
  pressure. `required_pressure_m` is an assessment requirement and is not
  imposed on the solver.
- **Reservoir**: fixed total hydraulic head boundary. `head_m` is total head,
  not pressure.

### 4.2 Pipes

A circular pipe has a stable ID, start/end node, length, diameter, absolute
Darcy–Weisbach roughness and a minor-loss coefficient. Length, diameter and
roughness must be positive; minor loss must be non-negative. A pipe cannot
connect a node to itself.

### 4.3 Pumps

A pump has a stable ID, suction and discharge node, head-flow curve, optional
separate efficiency curve, speed mode, speed limits, state, optional operating
envelope and optional motor/drive efficiency boundaries.

- **State**: `running`, `stopped` or `standby`. Stopped and standby pumps are
  closed in the simulated scenario. There is no automatic changeover.
- **Fixed speed**: relative speed must be `1.0`, with min = max = `1.0`.
- **Variable speed**: positive speed within `[min_speed, max_speed]`.
- **Head curve**: at least two points, first at zero flow, strictly increasing
  flow and strictly decreasing non-negative head, positive shutoff head.
- **Efficiency curve**: separate input, fraction in `[0, 1]` (and > 0 at
  positive flow), strictly increasing flow.
- **Envelope**: optional min/max flow and head. Missing bounds are resolved from
  the supplied curve; an envelope may not exceed the curve.

### 4.4 Pump stations

A station groups pumps that share suction and discharge header nodes. Every
station pump must exist, belong to only one station, and connect exactly to the
station's headers. Parallel dissimilar pumps are allowed; they are not assumed
to be identical and their rated flows are never simply summed.

### 4.5 Topology

Constructing a `Network` runs validation immediately:

- unique element IDs across nodes, pipes, pumps and stations;
- every pipe/pump/station reference resolves;
- every junction is reachable from at least one reservoir (pipes are
  traversable both ways; pumps only from suction to discharge);
- at least one reservoir and one junction exist.

A disconnected demand junction is rejected before any solver call. A closed
pump that disconnects a demand is not statically knowable because the pump may
be a standby backup, so the adapter treats EPANET's disconnection warning as a
clear simulation failure.

## 5. Hydraulic equations

### 5.1 Flow continuity

For each junction, the signed pipe/pump flows balance the fixed demand. The
solver enforces continuity and energy conservation on the network.

### 5.2 Darcy–Weisbach head loss

For mean velocity `V = 4|Q|/(πD²)`:

```text
h_f = f * (L/D) * V² / (2g)
h_m = K * V² / (2g)
h_loss = h_f + h_m
```

Reynolds number:

```text
Re = V D / ν = 4|Q| / (π D ν)
```

Friction factor:

```text
laminar (Re < 2000):  f = 64 / Re
turbulent:            1/√f = -2 log10( ε/(3.7D) + 2.51/(Re√f) )
```

The production reference solves Colebrook–White by fixed-point iteration after
a Swamee–Jain initial guess. The 2000–4000 transitional band is reported as
`transitional`; no special interpolation is applied. At exactly zero flow the
head loss is zero and the friction factor is reported as the sentinel `0.0`
because it is undefined at `Re = 0`.

### 5.3 Pump head and affinity

The AHI domain evaluates a supplied pump curve by **piecewise-linear
interpolation** between validated points. At relative speed `s` it applies the
affinity law:

```text
H(Q, s) = s² * H_base(Q/s)
```

EPANET 2.2 interprets the supplied points by count (verified in this
environment):

| Supplied points | EPANET 2.2 curve treatment | Agreement with AHI |
|---|---|---|
| 2 | piecewise linear | agrees at all flows |
| exactly 3 | power-law fit `H = A − B·Q^C` through the three points | agrees at supplied points; differs between them |
| more than 3 | piecewise linear | agrees at all flows |

The adapter writes the points unchanged. The only material discrepancy is
therefore a **three-point** curve away from its supplied points: AHI joins the
points with straight segments, while EPANET fits a smooth power law. For the
FX02 curve `(0, 45), (0.03, 38.25), (0.06, 18)`, at `Q = 0.045 m³/s` AHI
returns `28.125 m` and EPANET returns `29.8125 m`. The adapter records this as
an explicit model assumption. Hydraulic fixtures either operate at a supplied
point or compare against the analytic power law, so the difference is never
silently absorbed into a stored-energy result.

### 5.4 Hydraulic power

```text
P_hydraulic = ρ g Q H_gain
```

`H_gain` is the pump head gain: total discharge head minus total suction head.
It is **not** the discharge pressure head. For a stopped pump the differential
head across the closed pump is retained in `suction_head_m` and
`discharge_head_m`, but `head_gain_m` is zero because no energy is added.

### 5.5 Efficiency and electrical power

The pump efficiency curve supplies hydraulic (pump) efficiency at the operating
flow. It is not a wire-to-water efficiency, and a head-flow curve alone never
supplies efficiency.

The electrical power train is declared explicitly with `drive_type`:

- **Direct motor** (`direct_motor`, the default): only motor efficiency applies.
  A separate drive is not part of the power train. Supply `motor_efficiency`
  wherever electrical power is calculated. Supplying `drive_efficiency` for
  direct-motor operation is rejected so that a drive loss is never silently
  ignored.
- **VFD** (`vfd`): both `motor_efficiency` and `drive_efficiency` are required
  and must be valid fractions in `(0, 1]`. A missing VFD drive efficiency is a
  validation error; it is never defaulted to `1.0` or 100%.

```text
P_shaft       = P_hydraulic / η_pump
P_electrical  = P_shaft / (η_motor * η_drive)   # VFD
P_electrical  = P_shaft / η_motor               # direct motor
η_wire-water  = η_pump * η_motor * η_drive      # VFD
η_wire-water  = η_pump * η_motor                # direct motor
```

Electrical input power therefore requires an operating-point pump efficiency
plus the efficiency boundaries for the declared drive type. If a required
boundary is absent, no electrical power, wire-to-water efficiency or SEC is
produced; no efficiency is inferred from the head-flow curve. Efficiency values
must come from engineering or customer evidence, not from AHI assumptions.

### 5.6 Specific energy consumption

For steady state:

```text
SEC = P_electrical / Q        [J/m³]
SEC = P_electrical / (Q·3.6e6) [kWh/m³]
```

SEC is defined only for positive flow and only when electrical input power is
available. Network totals are reported only if **every active pump** has the
required boundary; a partial total is returned as `None`, never as a silently
incomplete sum.

## 6. Result provenance

Every result is one of:

- `simulated`: EPANET hydraulic output;
- `simulated_hydraulics_with_calculated_energy`: simulated hydraulics plus
  energy values derived by AHI equations.

No Stage 2 result is a measurement, a field-validated value, or a guarantee of
real-world accuracy.

## 7. Assumptions

- Water is single-phase and incompressible with the configured density
  (default 998.2 kg/m³ at 20 °C).
- Standard gravity is 9.80665 m/s².
- Steady state: one hydraulic snapshot, no tank levels or time-varying demands.
- Demand-driven analysis: defined junction demands are withdrawals; the solver
  does not reduce demand when pressure is insufficient.
- No valves, tanks, emitters, leaks, water quality or thermal effects.
- Pumps operate on their forward head-flow curve; reverse pump/turbine
  operation is outside scope.
- Parallel pumps share the same suction and discharge header heads.
- Motor and drive efficiencies are explicit steady-state scalar boundaries
  supplied by the user; they are not measured, inferred or load-dependent.
- The configured EPANET viscosity is recorded with every result because EPANET's
  default (1.02193344e-6 m²/s at relative viscosity 1.0) differs slightly from
  the physical viscosity of water at 20 °C (1.004e-6 m²/s).

## 8. Limitations

1. EPANET 2.2 uses Swamee–Jain for turbulent D-W friction, not an exact
   Colebrook–White solve. FX01 measures about 0.42% head-loss difference for its
   fixture.
2. AHI piecewise-linear pump-curve interpolation and EPANET's power-law fit for
   exactly three-point curves can differ between supplied points. Two-point and
   multi-point (>3) curves are linear in both models. Do not mix an AHI curve
   evaluation and a simulated head at a non-supplied flow for a three-point
   curve without accounting for this.
3. DDA can report negative pressures without reducing demand. Feasibility
   assessment flags this; it does not convert the model to pressure-driven
   demand.
4. No automatic pump controls, VFD control loops, minimum-flow recirculation,
   cavitation/NPSH, surge, vibration, wear or motor thermal model.
5. Only one pump station coupling at a time; multi-station coupling is excluded.
6. Results depend on the supplied curves, roughness, minor losses and
   boundaries. Successful solver convergence is not evidence of field accuracy.
7. The model is not a substitute for commissioning, measurement or a
   professional hydraulic design review.

## 9. Stage 3 synthetic data cross-reference

WP03 (`ahi.synthetic`) reuses this engineering model unchanged. It runs the
Stage 2 solver repeatedly over bounded operating trajectories and then adds a
separate, imperfect sensor-observation layer. Hydraulic and energy equations,
units and efficiency boundaries are exactly those documented above; WP03 adds
no hydraulic capability. Simulated truth and synthetic observations are kept
distinct, and all generated data is explicitly synthetic rather than measured.
See `docs/stage-3-synthetic-data.md` for the generator architecture, schemas,
splits and limitations.
