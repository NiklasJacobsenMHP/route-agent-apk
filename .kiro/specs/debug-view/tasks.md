# Implementation Plan: Debug View

## Overview

Ordered plan for extending the existing frontend into a developer debug surface:
simulation overrides (location, weather, telemetry), a full-contract inspector, and
scenario presets. Separate from the customer frontend; does not modify it. Overrides and
presets are in-memory only.

## Task Dependency Graph

```json
{
  "waves": [
    {"wave": 1, "tasks": ["1.1"], "description": "OverrideStore + DebugShell with global banner"},
    {"wave": 2, "tasks": ["2.1", "2.2", "2.3"], "description": "Three override editors (parallel)", "dependsOn": ["1.1"]},
    {"wave": 3, "tasks": ["3.1"], "description": "DebugRouteController merge logic", "dependsOn": ["2.1", "2.2", "2.3"]},
    {"wave": 4, "tasks": ["4.1"], "description": "Inspector (full contract + errors)", "dependsOn": ["3.1"]},
    {"wave": 5, "tasks": ["5.1"], "description": "Scenario presets", "dependsOn": ["3.1"]},
    {"wave": 6, "tasks": ["6.1"], "description": "Integrity and component tests", "dependsOn": ["4.1", "5.1"]}
  ]
}
```

## Tasks

### Phase 1 — Store & Shell

- [x] 1.1 Implement `OverrideStore` (location, weather, telemetry; each with a `simulated` flag and an `active()` set) and `DebugShell` layout with a persistent global "simulated inputs active" banner shown whenever any override is active. In-memory only; provide a clear-all action.
  - _Requirements: R6.2, R6.4 — Design: Data Models / OverrideStore, Correctness Properties / Properties 2, 6_

### Phase 2 — Override Editors

- [x] 2.1 Implement `LocationOverride`: set a simulated origin (coordinates or place lookup) that overrides detected location; show a badge while active; clearing reverts to real location.
  - _Requirements: R1.1, R1.2, R1.3 — Design: Components and Interfaces / Override editors_

- [x] 2.2 Implement `WeatherOverride`: inject simulated weather by risk category + affected segment for the next request; badge while active; disabling reverts to real source or `weather_checked=false`.
  - _Requirements: R2.1, R2.2, R2.3 — Design: Components and Interfaces / Override editors_

- [x] 2.3 Implement `TelemetryOverride` with three modes — real, simulated values (engine/tire/ambient), and explicitly absent (to exercise `thermal_checked=false`); badge while simulated; clearing sends no telemetry (or real if available).
  - _Requirements: R3.1, R3.2, R3.3, R3.4 — Design: Components and Interfaces / Override editors, Correctness Properties / Property 5_

### Phase 3 — Request Merge

- [x] 3.1 Implement `DebugRouteController`: merge active overrides into the outgoing routing request only (simulated origin replaces location; telemetry attached or omitted per mode; simulated weather routed through the agent's injection path). Never alter agent internals. Expose the raw, unredacted contract to the inspector.
  - _Requirements: R6.1, R6.3 — Design: Components and Interfaces / DebugRouteController, Correctness Properties / Properties 1, 3_

### Phase 4 — Inspector

- [x] 4.1 Implement `Inspector`: render the full contract (per-axis scores, weights, intent, `assumed_default`, iterations, `degraded`, advisories, `weather_checked`, `thermal_checked`, `warmup_waypoint`) and the route on a map with via markers; on failure render the structured error in full; visually separate developer content from any customer-facing presentation.
  - _Requirements: R4.1, R4.2, R4.3, R4.4 — Design: Components and Interfaces / Inspector, Correctness Properties / Property 4_

### Phase 5 — Presets

- [x] 5.1 Implement `ScenarioPresets`: assemble a preset from current overrides + routing inputs; apply a preset in one action with badges shown; ship built-in presets (cold tires on fun route, rain on fun route, missing telemetry, non-fun route with overrides gated out). In-memory for the session.
  - _Requirements: R5.1, R5.2, R5.3, R5.4 — Design: Data Models / Scenario preset_

### Phase 6 — Verification

- [x] 6.1 Integrity and component tests: every active override shows a badge and the global banner appears iff any override is active; clear-all returns to real config; telemetry "absent" mode yields a no-telemetry request; a simulated run and a real run with identical effective inputs produce identical contracts; inspector renders all internal fields and full structured errors; presets apply all overrides at once; assert no browser storage usage.
  - _Requirements: R3.2, R4.1, R4.3, R5.2, R6.1, R6.2, R6.3, R6.4 — Design: Correctness Properties_

## Notes

- **Overrides are inputs, never behavior:** `DebugRouteController` (Task 3.1) merges
  overrides into the request only; agent logic is untouched. This is the property that
  makes debug runs trustworthy (Task 6.1).
- **Simulation must be unmistakable:** badges per override + a global banner (Tasks 1.1,
  2.x) ensure a simulated run is never mistaken for real.
- **Full disclosure:** the inspector hides nothing — the opposite of the customer
  frontend (Task 4.1).
- **In-memory only:** no browser storage for overrides or presets this version.
