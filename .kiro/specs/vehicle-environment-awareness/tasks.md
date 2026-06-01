# Implementation Plan: Vehicle & Environment Awareness

## Overview

Ordered plan adding advisory weather and thermal checks (and an optional warm-up
waypoint) to the existing route-shaping agent. All work is additive and fail-safe.
Depends on the `route-shaping-agent` spec being implemented through its ResponseBuilder.

## Task Dependency Graph

```json
{
  "waves": [
    {"wave": 1, "tasks": ["1.1"], "description": "Config and request/response model extensions"},
    {"wave": 2, "tasks": ["2.1", "3.1"], "description": "Thermal check and weather provider (parallel)", "dependsOn": ["1.1"]},
    {"wave": 3, "tasks": ["4.1"], "description": "AdvisoryStage orchestration", "dependsOn": ["2.1", "3.1"]},
    {"wave": 4, "tasks": ["4.2"], "description": "Wire AdvisoryStage into ResponseBuilder", "dependsOn": ["4.1"]},
    {"wave": 5, "tasks": ["5.1"], "description": "Warm-up estimator (stretch, config-gated)", "dependsOn": ["4.2"]},
    {"wave": 6, "tasks": ["6.1", "6.2"], "description": "Neutrality/fail-safe tests and contract tests", "dependsOn": ["4.2"]}
  ]
}
```

## Tasks

### Phase 1 — Models and Config

- [x] 1.1 Extend the config module with weather and thermal tunables (`WEATHER_SAMPLE_SPACING_M`, `WEATHER_TIMEOUT_S`, `WEATHER_RISK_CATEGORIES`, `ENGINE_OPERATING_THRESHOLD_C`, `TIRE_OPERATING_THRESHOLD_C`, `WARMUP_ENABLED` defaulting false, `WARMUP_RATE_C_PER_S`). Add the optional `vehicle.telemetry` request block and the additive response fields (`advisories`, `weather_checked`, `thermal_checked`, optional `warmup_waypoint`). Implement the shared `is_fun_oriented(intent)` predicate.
  - _Requirements: R3.2, R3.3, R3.4, R5.1 — Design: Architecture / Fun-oriented determination, Data Models_

### Phase 2 — Checks

- [x] 2.1 Implement `ThermalCheck` as a pure function over `vehicle.telemetry`: compare engine and tire temps to thresholds, emit a `cold` advisory naming each below-threshold metric and its value; absent telemetry → `thermal_checked=false`. Unit-test below-threshold, at-threshold, and absent-telemetry cases.
  - _Requirements: R2.1, R2.2, R2.3 — Design: Components and Interfaces / ThermalCheck_

- [x] 3.1 Implement `WeatherProvider` as a Gateway MCP tool (`weather_along`) keyed from AgentCore Identity. Sample the polyline at `WEATHER_SAMPLE_SPACING_M`, classify against risk categories, emit a `weather` advisory with `affected_segment`. Apply `WEATHER_TIMEOUT_S`; on timeout/error return `weather_checked=false` without raising. Unit-test with a mocked source for hit, miss, and timeout.
  - _Requirements: R1.1, R1.2, R1.4, R5.3 — Design: Components and Interfaces / WeatherProvider_

### Phase 3 — Orchestration

- [x] 4.1 Implement `AdvisoryStage.run()`: gate on `is_fun_oriented`; when false, return empty advisories with both flags reflecting skipped checks. When true, run thermal and weather checks, collect advisories, set flags. Assemble `AdvisoryResult`.
  - _Requirements: R1.3, R2.4, R3.1, R3.3 — Design: Components and Interfaces / AdvisoryStage_

- [x] 4.2 Wire `AdvisoryStage` between candidate selection and ResponseBuilder. Merge `AdvisoryResult` into the response additively; confirm no existing contract field is removed or renamed. Ensure an advisory failure cannot alter the selected candidate or its scores.
  - _Requirements: R1.5, R2.5, R3.4, R5.2 — Design: Correctness Properties / Properties 1, 2, 4_

### Phase 4 — Warm-Up (stretch)

- [x] 5.1 Implement `WarmUpEstimator`, gated by `WARMUP_ENABLED` (default false): estimate warm-up seconds for the coldest metric, walk per-section durations to locate the warm-up waypoint, attach it as advisory metadata. Confirm it never triggers reshaping or changes selection. Unit-test waypoint offset against a fixed model; test that disabling the flag removes the field entirely.
  - _Requirements: R4.1, R4.2, R4.3, R4.4 — Design: Components and Interfaces / WarmUpEstimator, Correctness Properties / Property 5_

### Phase 5 — Verification

- [x] 6.1 Neutrality and fail-safe tests: assert selected candidate and scores are identical with checks on vs. off; assert every check-failure path yields a valid route with the relevant `*_checked` flag false.
  - _Requirements: R1.4, R1.5, R2.3, R2.5, R5.2 — Design: Correctness Properties / Properties 1, 2_

- [x] 6.2 Contract tests: response always includes `advisories` (list), `weather_checked`, `thermal_checked`; base route-shaping contract fields present and unchanged; advisory objects carry valid `type`/`severity`. Security test: weather credential absent from source/config/logs/traces.
  - _Requirements: R3.1, R3.2, R3.4, R5.3_

## Notes

- **Advisory neutrality is the central invariant:** these checks observe the selected
  route and never feed back into scoring, selection, or reshaping. Tasks 4.2 and 6.1
  must enforce this.
- **Fail-safe over completeness:** a missing weather source or absent telemetry must
  degrade to a `checked=false` flag, never a routing error.
- **Warm-up is genuinely optional:** Phase 4 can be skipped entirely; `WARMUP_ENABLED`
  defaults false and the rest of the feature behaves identically.
