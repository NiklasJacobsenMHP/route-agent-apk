# Implementation Plan: Weather Scoring Axis & "Avoid Bad Weather" Intent

## Overview

Ordered plan adding a fifth scoring axis (`weather`) and a fifth intent (`weather`,
"Avoid Bad Weather") to the Route Shaping Agent. Work proceeds bottom-up through the
implementation level (config/models → parser → scorer + Open-Meteo provider → vehicle →
reshaping → discovery → orchestrator → main → Android → docs), with unit/integration
tests defined alongside (right leg of the V-model). All weather behavior is keyless,
deterministic, and fail-safe; the existing four-axis behavior and the keyed advisory path
stay unchanged.

Run the backend suite via `routeagent/.venv/bin/pytest`. Verify the APK with
`cd android && ./gradlew assembleDebug`.

## Task Dependency Graph

```json
{
  "waves": [
    {"wave": 1, "tasks": ["1.1", "1.2"], "description": "Config (5-axis weights, presets, sporty, Open-Meteo tunables) and models (intent kind, WeatherSnapshot)"},
    {"wave": 2, "tasks": ["2.1", "3.1", "4.1"], "description": "Intent parser, compute_weather + scorer 5th term, shared ETA helper", "dependsOn": ["1.1", "1.2"]},
    {"wave": 3, "tasks": ["3.2", "5.1"], "description": "Open-Meteo provider; vehicle 5-field assertions", "dependsOn": ["2.1", "3.1", "4.1"]},
    {"wave": 4, "tasks": ["6.1", "6.2"], "description": "Reshaping 5th term; fair-weather discovery", "dependsOn": ["3.2"]},
    {"wave": 5, "tasks": ["7.1"], "description": "Orchestrator weather branch + threading", "dependsOn": ["6.1", "6.2"]},
    {"wave": 6, "tasks": ["8.1", "8.2"], "description": "main.py payload + wiring; response_builder rationale", "dependsOn": ["7.1"]},
    {"wave": 7, "tasks": ["9.1"], "description": "Android IntentType fifth chip", "dependsOn": ["8.1"]},
    {"wave": 8, "tasks": ["10.1", "10.2", "10.3"], "description": "Unit/integration tests and contract tests", "dependsOn": ["8.1", "8.2"]},
    {"wave": 9, "tasks": ["11.1"], "description": "Docs updates", "dependsOn": ["7.1", "8.1", "9.1"]},
    {"wave": 10, "tasks": ["12.1"], "description": "Full backend suite + APK assembleDebug verification", "dependsOn": ["10.1", "10.2", "10.3", "11.1"]}
  ]
}
```

## Tasks

### Phase 1 — Config and Models

- [ ] 1.1 Extend `config.py` for five axes and Open-Meteo scoring. Add a fifth field
  `weather` to the `Weights` dataclass and to its `__post_init__` non-negativity loop and
  sum check (five components summing to 1.0 within 1e-9). Re-tune all four
  `WEIGHT_PRESETS` to five-axis sums of 1.0 (`fun` = 0.35/0.25/0.15/0.15/0.10, `scenic` =
  0.10/0.10/0.45/0.25/0.10, `blend` = 0.20×5, `comfort` = 0.05/0.05/0.10/0.70/0.10) and
  add the `weather` preset (0.05/0.05/0.05/0.05/0.80, `weather` dominant). Re-derive
  `SPORTY_FUN_WEIGHTS` to five fields `(0.50, 0.40, 0.00, 0.00, 0.10)` per the worked sum
  in the design. Add distinctly-named Open-Meteo tunables (`WEATHER_SCORE_TIMEOUT_S`,
  `WEATHER_SCORE_SAMPLE_SPACING_M`, `WEATHER_SCORE_MAX_SAMPLES`, `WEATHER_PRECIP_REF_MM`,
  `WEATHER_WIND_REF_KMH`, `WEATHER_VIS_REF_M`, `WEATHER_W_PRECIP`, `WEATHER_W_CLOUD`,
  `WEATHER_W_WIND`, `WEATHER_W_VIS`) — do NOT reuse the advisory `WEATHER_SAMPLE_SPACING_M`
  / `WEATHER_TIMEOUT_S` / `WEATHER_RISK_CATEGORIES` names.
  - _Requirements: R-W5, R-W2, R-W3, R-W8 — Design: Weight model & invariant, Re-derived SPORTY_FUN_WEIGHTS, Configuration / tunables_

- [ ] 1.2 Extend `models.py`. Add `"weather"` to the `Intent.kind` `Literal`; update the
  `Intent` and `ScoredCandidate.scores` docstrings to note keys now include `weather`. Add
  a `WeatherSnapshot` dataclass (precip_prob, precip_mm, cloud_cover, wind_kmh,
  visibility_m, is_available) with an `unavailable()` classmethod mirroring
  `LandUseResult.unavailable()`.
  - _Requirements: R-W1, R-W4 — Design: Data Models / WeatherSnapshot_

### Phase 2 — Intent Parser, Scorer, Shared ETA

- [ ] 2.1 Update `intent_parser.py` for the new kind. Add `weather` to
  `INTENT_PROMPT_TEMPLATE`'s schema, rules, and the fifth weight field; add `"weather"` to
  the allowed-kind validation set (`("scenic", "fun", "blend", "comfort")` →
  `+ "weather"`); extend the weight schema and sum validation to five fields; update the
  `assumed_default` blend path so blend weights are 0.20×5. Describe in the prompt when the
  weather intent applies (avoid rain/storms/bad weather, prefer clear/dry conditions).
  - _Requirements: R-W1, R-W5 — Design: Components and Interfaces / IntentParser_

- [ ] 3.1 Add `compute_weather(...)` to `scorer.py` and extend `RouteScorer.score(...)`.
  Implement `compute_weather` as a pure function returning `(score, degraded)` like
  `compute_elevation`: map a `WeatherSnapshot` (or list of snapshots → mean) to [0, 1]
  (higher = less bad weather) using the precipitation/cloud/wind/visibility normalization
  and config reference constants from the design; unavailable snapshot → `(0.5,
  ["weather"])`. Extend `RouteScorer.score(...)` with a new keyword arg (e.g.
  `weather_snapshots` defaulting to `None`/unavailable → 0.5 + `degraded=["weather"]`), add
  the fifth dot-product term `w.weather * weather_score`, and add `"weather"` to the
  returned `scores` dict.
  - _Requirements: R-W2, R-W4, R-W7 — Design: Scoring axis, Weather scoring component, Graceful degradation_

- [ ] 4.1 Factor the route ETA-walking logic out of `warmup_estimator.py` into a shared
  helper module `route_eta.py`. Move/extract `_build_sections`, `_walk_sections`,
  `_uniform_speed_waypoint` (and the position-interpolation helper) so both
  `warmup_estimator.py` and the new weather provider import them rather than duplicating.
  Keep `warmup_estimator.py` behavior identical (re-import from the shared helper). Provide
  a function that, given a route and a target elapsed time, returns the position/ETA — and
  a function that maps a waypoint's cumulative travel time to a forecast hour index.
  - _Requirements: R-W3 — Design: Weather provider & time-offset_

### Phase 3 — Open-Meteo Provider, Vehicle

- [ ] 3.2 Implement `weather_score_provider.py` (new, keyless Open-Meteo). Sample polyline
  points via `scorer.sample_points_along_route` (more points for longer routes, capped by
  `WEATHER_SCORE_MAX_SAMPLES`); compute each waypoint's ETA via the shared `route_eta`
  helper (`departure_time + cumulative travel time`) to select the forecast hour; query
  Open-Meteo current + hourly (`precipitation_probability`, `precipitation`, `cloud_cover`,
  `wind_speed_10m`, `visibility`) at the correct offset hour; build `WeatherSnapshot`
  objects. Timeout-bounded by `WEATHER_SCORE_TIMEOUT_S`; on any failure return the
  unavailable sentinel(s). Inject the HTTP callable for testability (no real network in
  tests). No module-level/cross-request state; no API key.
  - _Requirements: R-W3, R-W4, R-W7, R-W8 — Design: Weather data source, Weather provider & time-offset, Graceful degradation_

- [ ] 5.1 Update `vehicle.py` `apply_sporty_adjustment` for five fields. Extend its
  sum/non-negativity assertions to cover all five components (the adjusted vector still
  comes from the `SPORTY_FUN_WEIGHTS` constant). Verify the returned `Intent` carries the
  five-field weather value unchanged.
  - _Requirements: R-W5 — Design: Re-derived SPORTY_FUN_WEIGHTS_

### Phase 4 — Reshaping and Fair-Weather Discovery

- [ ] 6.1 Include the fifth weight term in `reshaping.py` `_score_segment(...)`, using a
  neutral `0.5` for `weather` at segment granularity (consistent with how elevation and
  nature are treated there).
  - _Requirements: R-W2 — Design: Scoring axis_

- [ ] 6.2 Add `discover_fair_weather_waypoints(...)` to `waypoint_discovery.py` following
  `discover_scenic_waypoints` / `discover_fun_waypoints`. Reuse `_sample_corridor_points`,
  `_compute_search_params`, and `_validate_waypoints_within_budget`. Query Open-Meteo per
  candidate corridor point at the time offset and score each via `compute_weather`; rank by
  forecast quality and return `"lat,lng"` via-points within the detour budget. On timeout/
  failure, fall back to geometric points (mirroring the existing discovery fallbacks).
  - _Requirements: R-W2, R-W3 — Design: Active route shaping_

### Phase 5 — Orchestrator

- [ ] 7.1 Wire the weather intent into `orchestrator.py`. Add `"weather"` to the
  active-shaping branch in `run(...)` (`intent_kind in ("scenic", "fun")` → add
  `"weather"`) and to the dispatch in `_active_route_shaping(...)`, routing to
  `discover_fair_weather_waypoints`. Fetch weather snapshots for the chosen route's
  waypoints (mirror `_fetch_nature_samples` → `sample_results`) and pass them into
  `RouteScorer.score(...)`. Add and thread a `departure_time` parameter through `run(...)`,
  `_active_route_shaping(...)`, generation, and the discovery/scoring calls.
  - _Requirements: R-W2, R-W3 — Design: Orchestrator wiring_

### Phase 6 — Entrypoint and Rationale

- [ ] 8.1 Update `main.py`. Parse the optional `departure_time` (ISO-8601) from the payload,
  defaulting to server "now" when absent or malformed (log on malformed). Pass it through
  `orchestrator.run(...)`. Construct a keyless Open-Meteo HTTP callable and wire it into the
  orchestrator's weather scoring/discovery path. Optionally use the same keyless client to
  satisfy the existing `AdvisoryStage(weather_source=None)  # TODO` — only if the advisory's
  keyless, fail-safe behavior is preserved and the two concerns remain distinct (otherwise
  leave the advisory TODO untouched).
  - _Requirements: R-W3, R-W4, R-W8 — Design: API contract, Relationship to the Existing Weather Advisory_

- [ ] 8.2 Add a `weather` entry to `INTENT_DESCRIPTIONS` in `response_builder.py` (e.g.
  "calm and clear, steering around the worst of the weather") so the LLM rationale reflects
  the weather intent without exposing internals. Confirm the rationale prompt still receives
  no scores/weights/degraded data.
  - _Requirements: R-W6 — Design: Rationale & internals privacy_

### Phase 7 — Android

- [ ] 9.1 Add a fifth entry to the `IntentType` enum in
  `android/app/src/main/kotlin/com/routenavigator/aaos/data/api/ApiModels.kt`:
  `WEATHER("Avoid Bad Weather", "make it avoid bad weather")`. `IntentChipsBar` renders
  `IntentType.entries` automatically and `RouteViewModel.onIntentChipSelected` forwards
  `intent.prompt`, so no further UI change is needed. Confirm (do not add) that `ShapingData`
  still does not model scores/weights and `provideJson { ignoreUnknownKeys = true }` drops
  the new contract key. Optionally add a nullable `departureTime` to `RouteRequest` for
  completeness (not required; server defaults to now when absent).
  - _Requirements: R-W1, R-W6, R-W8 — Design: Naming Decisions, API contract_

### Phase 8 — Tests

- [ ] 10.1 Config and scorer unit tests. In `test_config.py`: a weight-invariant property
  test across all five presets and the sporty vector (five non-negative components summing
  to 1.0), exact values for the re-tuned presets and the new `weather` preset, and
  `SPORTY_FUN_WEIGHTS == (0.50, 0.40, 0.00, 0.00, 0.10)`. Add `compute_weather` golden cases
  (clear → high, heavy rain/low visibility → low; unavailable → 0.5 + `degraded=["weather"]`)
  and a determinism case in `test_scorer_determinism.py` (fixed snapshot → bit-identical;
  unavailable → deterministic `(0.5, ["weather"])`).
  - _Requirements: R-W5, R-W2, R-W4, R-W7 — Design: Correctness Properties 1, 2, 3_

- [ ] 10.2 Provider, ETA, intent, vehicle, and discovery tests. ETA → forecast-hour mapping
  (intermediate waypoint maps to departure + cumulative travel time; longer route → more
  points); provider timeout/error → unavailable sentinel → scorer 0.5 + `degraded=["weather"]`
  (new test module for `weather_score_provider`); intent parser accepts/validates the new
  `weather` kind with five-field weights and sum check (`test_intent_parser.py`); sporty
  five-field correctness (`test_vehicle.py`); fair-weather waypoint discovery returns
  within-budget points biased toward better forecast with mocked Open-Meteo
  (`test_waypoint_discovery.py`).
  - _Requirements: R-W1, R-W2, R-W3, R-W4, R-W5 — Design: Correctness Properties 3, 4, 5_

- [ ] 10.3 Integration and contract tests. Orchestrator + active-shaping for the `weather`
  intent with mocked Open-Meteo (snapshots threaded into scoring); contract serialization
  with the fifth `weather` key in `shaping.scores`/`weights` and `departure_time` parsed and
  threaded, with omission defaulting to now (`test_contract.py` / `test_output_contract.py`).
  Fix any fixture fallout from the added axis key across the existing suite.
  - _Requirements: R-W2, R-W3, R-W5 — Design: API contract, Orchestrator wiring_

### Phase 9 — Documentation

- [ ] 11.1 Update `/docs` everywhere the four axes / four intents are enumerated.
  `10-cloud-agent-interface.md` (five intents, five-field `Weights` block, `compute_weather`
  + five-element dot product, weather → fair-weather active shaping, keyless Open-Meteo in
  the pipeline distinct from HERE/Identity and the keyed advisory, latency profile);
  `02-api-contract.md` (five-key `shaping.weights`/`scores`, optional `departure_time` field
  + example, keep the `ignoreUnknownKeys` note); `01-system-architecture.md` (intent list);
  `03-frontend-components.md` (fifth `IntentType` entry); `09-testing-strategy.md` (manual
  fifth-chip check, new weather backend tests listed). Scan the rest of `/docs` for other
  four-axis/four-intent enumerations and update them.
  - _Requirements: R-W1, R-W2, R-W3, R-W5, R-W6 — Design: Documentation Updates_

### Phase 10 — Verification

- [ ] 12.1 Run the full backend suite via `routeagent/.venv/bin/pytest` and fix any fixture
  fallout from the added axis key. Verify the APK compiles with
  `cd android && ./gradlew assembleDebug`. Confirm all five presets and the sporty-adjusted
  vector sum to 1.0 with no negative component, the weather intent shapes toward better
  forecast within budget, and the request degrades to 0.5 + `degraded=["weather"]` when
  Open-Meteo is unavailable without failing.
  - _Requirements: R-W2, R-W3, R-W4, R-W5, R-W7 — Design: Testing Strategy, Done When (prompt)_

## Notes

- **Keyless and separate:** the weather *scoring* path uses keyless Open-Meteo and lives in
  `weather_score_provider.py` with distinctly-named tunables; it must never collide with or
  alter the keyed advisory path (`weather_provider.py` + `advisory_stage.py`).
- **Fail-safe over completeness:** any Open-Meteo failure degrades the weather axis to 0.5
  and records `degraded=["weather"]`; a route is always returned.
- **Determinism:** `compute_weather` is a pure function of its snapshot — required for
  consistent, repeatable routes (R-W7).
- **Client stays opaque:** the fifth axis appears in the contract but the APK neither models
  nor displays scores/weights; only the chip and rationale are user-facing.
