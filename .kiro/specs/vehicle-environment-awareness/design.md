# Design Document

## Overview

This feature adds two advisory checks — weather and thermal readiness — to the existing
Route Shaping Agent, plus an optional warm-up waypoint capability. The checks run only
for fun-oriented routes, are strictly informational (they never change scoring, selection,
or reshaping), and fail safe so they can never block a route. Output is additive: a new
`advisories` block and two boolean flags are appended to the existing contract without
altering any existing field.

The design isolates the warm-up capability behind a config flag so it can ship later or
not at all without touching the core warning paths.

## Architecture

The checks attach to the agent **after** candidate selection and **before**
ResponseBuilder finalizes the contract. They observe the selected route but do not feed
back into the Orchestrator loop.

```
Orchestrator selects best candidate
            │
            ▼
   ┌─────────────────────────┐
   │ AdvisoryStage (new)     │  runs only if route is fun-oriented
   │  ├─ WeatherCheck        │──► here/weather data (via Gateway), timeout-bounded
   │  ├─ ThermalCheck        │──► reads vehicle telemetry from request
   │  └─ WarmUpEstimator     │──► optional, config-gated
   └───────────┬─────────────┘
               │ advisories[], flags, optional warm-up annotation
               ▼
        ResponseBuilder  ──►  contract + advisories block
```

`AdvisoryStage` is pure orchestration over two providers; both providers fail safe to a
`checked=false` outcome rather than raising into the routing path.

### Fun-oriented determination

A single predicate `is_fun_oriented(intent)` is shared by all checks: true when
`intent.kind == "fun"`, or when `intent.kind == "blend"` and
`weights.curvature + weights.elevation > 0.5`. This is computed once and passed to each
check (Requirement 1.3, 2.4).

## Components and Interfaces

| Component | Type | Responsibility | Requirements |
|---|---|---|---|
| AdvisoryStage | code | run checks post-selection, assemble advisories | R3 |
| WeatherProvider | code | sample weather along polyline via Gateway tool | R1, R5 |
| ThermalCheck | pure code | compare telemetry to thresholds | R2 |
| WarmUpEstimator | pure code | warm-up duration + waypoint (config-gated) | R4 |

### WeatherProvider

Wraps a weather data source as an AgentCore Gateway MCP tool (`weather_along`), keyed
from AgentCore Identity (R5.3). Samples the selected polyline at `WEATHER_SAMPLE_SPACING_M`
and classifies each sample against the configured risk categories. Timeout-bounded by
`WEATHER_TIMEOUT_S`; on timeout/error returns `checked=false` with no advisory (R1.4).

### ThermalCheck

Pure function over the request's `vehicle.telemetry` block. No external calls. Compares
engine and tire temperatures to `ENGINE_OPERATING_THRESHOLD_C` and
`TIRE_OPERATING_THRESHOLD_C`. Absent telemetry → `checked=false` (R2.3).

### WarmUpEstimator (stretch, config-gated)

Enabled only when `WARMUP_ENABLED` is true. Estimates seconds for the coldest metric to
reach threshold via a simple configured model (e.g. linear `°C per second` warm-up rate
per metric, optionally adjusted by ambient temperature), then walks the route's per-section
durations to find the point reached after that many seconds → the warm-up waypoint
(R4.1, R4.2). Advisory metadata only; never triggers reshaping (R4.4).

### Interface sketch

```python
@dataclass
class Advisory:
    type: Literal["weather", "cold"]
    severity: Literal["info", "caution", "warning"]
    message: str
    affected_segment: Optional[Segment] = None

@dataclass
class AdvisoryResult:
    advisories: list[Advisory]
    weather_checked: bool
    thermal_checked: bool
    warmup_waypoint: Optional[Waypoint] = None

class AdvisoryStage:
    def run(self, route: Candidate, intent: Intent,
            telemetry: Optional[VehicleTelemetry]) -> AdvisoryResult: ...
```

## Data Models

### Added to the request

```json
{
  "vehicle": {
    "type": "sporty",
    "telemetry": {
      "engine_temp_c": 42,
      "tire_temp_c": 18,
      "ambient_temp_c": 9
    }
  }
}
```
`telemetry` is optional; its absence drives `thermal_checked=false`.

### Added to the response (additive — R3.4)

```json
{
  "advisories": [
    {
      "type": "cold",
      "severity": "caution",
      "message": "Tires are at 18 °C, below the 30 °C operating threshold.",
      "affected_segment": null
    },
    {
      "type": "weather",
      "severity": "warning",
      "message": "Rain reported on the middle third of the route; grip may be reduced.",
      "affected_segment": {"start_offset_m": 8200, "end_offset_m": 15600}
    }
  ],
  "weather_checked": true,
  "thermal_checked": true,
  "warmup_waypoint": {"lat": 0, "lng": 0, "offset_m": 4200, "eta_s": 360}
}
```
`warmup_waypoint` is present only when the stretch capability is enabled and produced one.

### Configuration / tunables

`WEATHER_SAMPLE_SPACING_M`, `WEATHER_TIMEOUT_S`, `WEATHER_RISK_CATEGORIES`,
`ENGINE_OPERATING_THRESHOLD_C`, `TIRE_OPERATING_THRESHOLD_C`, `WARMUP_ENABLED`,
`WARMUP_RATE_C_PER_S` (per metric), and any ambient adjustment factor.

## Correctness Properties

1. **Advisory neutrality (R1.5, R2.5):** the selected candidate and its scores are
   identical whether or not advisory checks run; advisories are read-only observers.
2. **Fail-safe (R1.4, R2.3, R5.2):** any check failure yields `checked=false` and a valid
   route response; no advisory failure propagates as a routing error.
3. **Gating (R1.3, R2.4):** advisory checks execute only when `is_fun_oriented` is true.
4. **Additivity (R3.4):** every field of the base contract is present and unchanged; only
   new fields are added.
5. **Warm-up isolation (R4.3, R4.4):** with `WARMUP_ENABLED=false`, behavior is identical
   to having no warm-up code path; when enabled, it never changes selection or triggers
   reshaping.

## Error Handling

| Condition | Behavior | Req |
|---|---|---|
| Weather source error/timeout | Omit advisory, `weather_checked=false`, route still returned | R1.4 |
| Telemetry absent | Omit cold warning, `thermal_checked=false` | R2.3 |
| Route not fun-oriented | Skip both checks entirely; empty advisories list | R1.3, R2.4, R3.3 |
| Warm-up disabled | No estimate/waypoint computed | R4.3 |
| Weather credential missing | Treated as source unavailable → `weather_checked=false`; never logged | R5.3 |

## Testing Strategy

- **Unit — gating:** non-fun route produces empty advisories and both flags false-by-skip;
  fun route triggers checks.
- **Unit — thermal:** below-threshold telemetry yields a cold advisory naming each metric;
  absent telemetry yields `thermal_checked=false`.
- **Unit — weather (mocked):** a sampled risk category yields an advisory with the correct
  `affected_segment`; timeout yields `weather_checked=false`.
- **Property — neutrality:** selected candidate and scores are byte-identical with checks
  on vs. off (mock advisory provider).
- **Unit — warm-up:** with `WARMUP_ENABLED=true` and a fixed warm-up model, the waypoint
  offset matches the expected route position; with the flag false, no waypoint field.
- **Contract:** response always contains `advisories` (list), `weather_checked`,
  `thermal_checked`; base contract fields unchanged.
- **Security:** weather credential never appears in source/config/logs/traces.

## Future Extensions

- Promote the warm-up waypoint from advisory metadata to an actual two-phase route
  (gentle until the waypoint, fun after) — this would integrate with the reshaping loop
  and is intentionally out of scope here.
- Severity tuning driven by intensity (light rain vs. heavy) rather than category presence.
