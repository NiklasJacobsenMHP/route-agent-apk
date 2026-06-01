# Design Document

## Overview

The debug view extends the existing frontend into a developer surface for simulating
hard-to-reproduce inputs (location, weather, vehicle telemetry) and inspecting the full
routing contract, including the internal fields the customer frontend hides. Its two
pillars are controllability (inject overrides) and observability (see everything the agent
returned). Overrides are always visibly marked and are applied purely as request inputs —
they never change agent logic.

This surface is separate from the customer frontend and does not modify it. Presets and
overrides are in-memory only this version.

## Architecture

```
 ┌──────────────────────────────────────────────────────────────┐
 │  DebugShell  (global "SIMULATED INPUTS ACTIVE" banner)        │
 │ ┌───────────────────────────┐  ┌──────────────────────────┐  │
 │ │  MapView (reused/adapter) │  │  OverridePanel           │  │
 │ │   route + via markers     │  │   ├ LocationOverride 🔵  │  │
 │ │                           │  │   ├ WeatherOverride 🔵   │  │
 │ │                           │  │   ├ TelemetryOverride 🔵 │  │
 │ │                           │  │   └ ScenarioPresets       │  │
 │ └───────────────────────────┘  └──────────────────────────┘  │
 │ ┌──────────────────────────────────────────────────────────┐ │
 │ │  Inspector — full contract (scores, weights, advisories,  │ │
 │ │  flags, iterations, degraded, raw error)                  │ │
 │ └──────────────────────────────────────────────────────────┘ │
 └──────────────────────────────────────────────────────────────┘
```

An `OverrideStore` holds the active overrides and a `dirty`/active set; the
`DebugRouteController` merges overrides into each routing request and exposes the raw
contract to the `Inspector`. Each override carries an explicit `simulated` flag that drives
its badge (R6.1).

## Components and Interfaces

| Component | Responsibility | Requirements |
|---|---|---|
| DebugShell | layout + persistent global simulation banner | R6.2 |
| OverridePanel | hosts the three override editors + presets | R1, R2, R3, R5 |
| LocationOverride | set/clear simulated origin | R1 |
| WeatherOverride | inject simulated weather by category + segment | R2 |
| TelemetryOverride | set/clear engine/tire/ambient; represent "absent" | R3 |
| ScenarioPresets | assemble/apply/built-in presets | R5 |
| Inspector | render full contract + raw errors | R4 |
| OverrideStore | hold overrides, active set, badges | R6 |
| DebugRouteController | merge overrides into requests, expose raw contract | R4, R6 |

### Override editors

Each editor sets a value into `OverrideStore` and shows a badge while active (R1.2, R2.2,
R3.3). `TelemetryOverride` distinguishes three states: real (no override), simulated
values, and explicitly **absent** (to exercise `thermal_checked=false`, R3.2).
`WeatherOverride` injects a category + affected segment that the agent's weather check
observes for the next request (R2.1); disabling reverts to the real source or
`weather_checked=false` (R2.3).

### Inspector

Renders the complete contract verbatim — per-axis scores, weights, intent,
`assumed_default`, iterations, `degraded`, advisories, `weather_checked`,
`thermal_checked`, and any `warmup_waypoint` — plus the route on the map with via markers
(R4.1, R4.2). On failure, shows the structured error in full (R4.3). Visually separated
from anything customer-facing (R4.4).

### DebugRouteController

Merges active overrides into the outgoing request only (R6.3): simulated origin replaces
detected location; simulated telemetry is attached (or omitted when "absent"); simulated
weather is passed through the agent's weather-injection path. It never alters agent
internals — overrides are inputs. Exposes the raw, unredacted contract to the Inspector.

## Data Models

### OverrideStore

```ts
interface OverrideStore {
  location?: { place: Place; simulated: true };
  weather?: { category: WeatherRisk; segment: Segment; simulated: true };
  telemetry?:
    | { mode: "values"; engine_temp_c: number; tire_temp_c: number; ambient_temp_c?: number; simulated: true }
    | { mode: "absent"; simulated: true };
  // active(): list of which inputs are simulated → drives badges + global banner
}
```

### Scenario preset

```ts
interface ScenarioPreset {
  name: string;
  overrides: Partial<OverrideStore>;
  routingInputs?: { destination?: Place; intent?: string; vehicleType?: "sporty" | "non-sporty" };
}
```

Built-in presets (R5.3): "Cold tires on a fun route", "Rain on a fun route", "Missing
telemetry", "Non-fun route (overrides ignored by gating)".

## Correctness Properties

1. **Visible simulation (R6.1):** any input merged as simulated has a corresponding active
   badge; no override is applied without one.
2. **Global indicator (R6.2):** whenever `OverrideStore.active()` is non-empty, the global
   banner is shown.
3. **Inputs not behavior (R6.3):** overrides change only the request payload; the agent's
   scoring/selection logic is untouched (a simulated run and a real run with identical
   effective inputs produce identical contracts).
4. **Full disclosure (R4.1, R4.3):** the inspector renders every contract field and the
   full structured error, with nothing hidden.
5. **Telemetry-absent path (R3.2):** the "absent" mode causes the request to carry no
   telemetry, exercising `thermal_checked=false`.
6. **One-shot clear (R6.4):** clearing all overrides returns to a fully real configuration
   with the banner removed.

## Error Handling

| Condition | Behavior | Req |
|---|---|---|
| Agent returns structured error | Inspector shows it in full, no redaction | R4.3 |
| Override active but request issued | Badge + global banner present before issuing | R6.1, R6.2 |
| Weather simulation disabled | Revert to real source or `weather_checked=false` | R2.3 |
| Telemetry cleared | Send no telemetry (or real, if a real source exists) | R3.4 |
| Preset applied | All its overrides set at once with badges shown | R5.2 |

## Testing Strategy

- **Unit — OverrideStore:** active set reflects exactly the simulated inputs; clear-all
  empties it.
- **Unit — TelemetryOverride:** values / absent / real modes produce the correct request
  payload, including the no-telemetry case.
- **Unit — WeatherOverride:** injected category + segment reaches the request; disabling
  reverts.
- **Property — inputs-not-behavior:** a simulated run and a real run with identical
  effective inputs yield identical contracts.
- **Component — Inspector:** all internal fields rendered; structured error shown in full.
- **Component — badges/banner:** every active override shows a badge; global banner appears
  iff any override is active; clear-all removes it.
- **Preset:** built-in presets apply all overrides in one action and mark them simulated.
- **No storage:** presets/overrides are in-memory only; assert no browser storage usage.

## Future Extensions

- Durable preset storage / shareable scenario links (out of scope this version).
- Record-and-replay of real sessions as presets.
- Side-by-side diff of two contracts (e.g. sporty vs. non-sporty for the same inputs).
