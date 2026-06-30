# Design Document

## Overview

This design adds a fifth scoring axis (`weather`) and a fifth intent (`weather`, labeled
"Avoid Bad Weather") to the Route Shaping Agent. It mirrors how the four existing axes
(`curvature`, `elevation`, `nature`, `street_quality`) are defined, validated, scored,
shaped, and documented, and follows the existing active-shaping pattern used for scenic
and fun intents.

The weather axis is computed from an Open-Meteo snapshot at each sampled waypoint, where
the forecast hour is chosen by the driver's expected arrival time at that waypoint
(departure time plus cumulative travel time). The axis is a pure, deterministic function
of a given snapshot, fails safe to the neutral `0.5` value when Open-Meteo is unavailable,
and biases active waypoint discovery toward better-forecast areas within the existing
detour budget.

This is a separate concern from the existing weather *advisory* path
(`weather_provider.py` + `advisory_stage.py`), which emits warnings for fun-oriented
routes. The new scoring provider lives in a **new module** (`weather_score_provider.py`)
with **distinctly named config tunables** so the two never collide.

## Naming Decisions

| Concept | Final name |
|---|---|
| Scoring axis key | `weather` |
| Intent kind | `weather` |
| Driver-facing chip label | `Avoid Bad Weather` |
| Android `IntentType` entry | `WEATHER("Avoid Bad Weather", "make it avoid bad weather")` |
| New scoring provider module | `weather_score_provider.py` |
| New scorer metric | `compute_weather(...)` |
| New waypoint discovery | `discover_fair_weather_waypoints(...)` |
| New weight preset key | `weather` |

These names apply consistently across the backend, the API contract, the Android enum,
and the `/docs` documentation.

## Architecture

The weather axis plugs into the existing pipeline at the same points as the other axes:

```
main.py (parse payload incl. optional departure_time)
        │
        ▼
IntentParser ── classifies "weather" intent ──► weights preset (weather-dominant)
        │
        ▼
Orchestrator.run(intent_kind="weather", departure_time=...)
        │
        ├─ active shaping branch (now includes "weather")
        │     └─ discover_fair_weather_waypoints(...)  ── Open-Meteo per candidate point
        │                                                  (keyless, time-offset aware)
        │
        ├─ fetch weather snapshots for the chosen route's waypoints
        │     └─ weather_score_provider.py  ── ETA walk + Open-Meteo + compute_weather
        │
        ▼
RouteScorer.score(..., weather_snapshot=...) ── fifth dot-product term
        │
        ▼
ResponseBuilder ── rationale reflects weather intent (INTENT_DESCRIPTIONS["weather"])
        │
        ▼
Response contract ── shaping.scores/weights now have 5 keys (client ignores them)
```

Open-Meteo is keyless and entirely separate from both the HERE/AgentCore-Identity key
path and the keyed advisory weather source.

## Components and Interfaces

| Component | File | Responsibility | Requirements |
|---|---|---|---|
| `Weights` (5 fields) | `config.py` | Five-axis weight vector + invariant | R-W5 |
| `WEIGHT_PRESETS` (re-tuned) + `weather` preset | `config.py` | Five-axis presets summing to 1.0 | R-W5 |
| `SPORTY_FUN_WEIGHTS` (5 fields) | `config.py` | Sporty adjustment over five axes | R-W5 |
| Open-Meteo tunables | `config.py` | Distinctly named weather-score config | R-W3, R-W8 |
| `Intent.kind` Literal (+`weather`) | `models.py` | Type the new intent kind | R-W1 |
| `WeatherSnapshot` + `unavailable()` | `models.py` | Typed snapshot with sentinel | R-W4 |
| IntentParser (new kind) | `intent_parser.py` | Classify weather-avoidance intent | R-W1 |
| `compute_weather(...)` | `scorer.py` | Snapshot → [0,1], deterministic | R-W2, R-W7 |
| `RouteScorer.score(...)` (5th term) | `scorer.py` | Fifth weighted dot-product term | R-W2, R-W4 |
| `weather_score_provider.py` | new | Keyless Open-Meteo client + ETA offset | R-W3, R-W4, R-W8 |
| Shared ETA walker | `route_eta.py` (factored from `warmup_estimator.py`) | Per-waypoint ETA | R-W3 |
| `discover_fair_weather_waypoints(...)` | `waypoint_discovery.py` | Active fair-weather shaping | R-W2 |
| Orchestrator (weather branch) | `orchestrator.py` | Wire intent → discovery + scoring | R-W2, R-W3 |
| `apply_sporty_adjustment` (5 fields) | `vehicle.py` | Five-field assertions | R-W5 |
| `departure_time` parse + thread | `main.py` | Optional ISO-8601 request field | R-W3 |
| `INTENT_DESCRIPTIONS["weather"]` | `response_builder.py` | Driver-facing rationale | R-W6 |
| `IntentType.WEATHER` | `ApiModels.kt` | Fifth chip | R-W1 |

### Scoring axis (R-W2)

A fifth axis `weather` in [0, 1] where **higher = less bad weather**. It contributes a
weighted term to the total score for every intent, exactly like the other four axes:

```
total = w.curvature*curvature + w.elevation*elevation + w.nature*nature
      + w.street_quality*street_quality + w.weather*weather
```

### Weight model & invariant (R-W5)

`Weights` gains a fifth field `weather`. The `__post_init__` validation loop checks all
five components for non-negativity and that they sum to 1.0 within `1e-9`.

Re-tuned presets (all five axes, summing to 1.0):

| Preset | curvature | elevation | nature | street_quality | weather | sum |
|---|---|---|---|---|---|---|
| `fun` | 0.35 | 0.25 | 0.15 | 0.15 | 0.10 | 1.00 |
| `scenic` | 0.10 | 0.10 | 0.45 | 0.25 | 0.10 | 1.00 |
| `blend` | 0.20 | 0.20 | 0.20 | 0.20 | 0.20 | 1.00 |
| `comfort` | 0.05 | 0.05 | 0.10 | 0.70 | 0.10 | 1.00 |
| `weather` | 0.05 | 0.05 | 0.05 | 0.05 | 0.80 | 1.00 |

Design notes:
- `blend` stays uniform at 0.20 across five axes (per the prompt).
- The new `weather` preset makes `weather` dominant at 0.80 — analogous to how `comfort`
  makes `street_quality` 0.80.
- The existing `fun` preset kept `nature` and `street_quality` at 0.15 each so the sporty
  adjustment (−0.15 each) could never go negative. That property is preserved below.

#### Re-derived `SPORTY_FUN_WEIGHTS` (R-W5)

The existing sporty rule for `vehicle.type == "sporty"` and `intent.kind == "fun"` is:
`curvature +0.15, elevation +0.15, nature −0.15, street_quality −0.15`. We **leave
`weather` untouched** and keep the −0.15/−0.15 split on `nature`/`street_quality`.

Starting from the re-tuned five-axis `fun` preset
`(curvature=0.35, elevation=0.25, nature=0.15, street_quality=0.15, weather=0.10)`:

```
curvature      = 0.35 + 0.15 = 0.50
elevation      = 0.25 + 0.15 = 0.40
nature         = 0.15 − 0.15 = 0.00
street_quality = 0.15 − 0.15 = 0.00
weather        = 0.10 + 0.00 = 0.10
-------------------------------------------------
sum            = 0.50 + 0.40 + 0.00 + 0.00 + 0.10 = 1.00  ✓  (no negative component)
```

So `SPORTY_FUN_WEIGHTS = Weights(curvature=0.50, elevation=0.40, nature=0.00,
street_quality=0.00, weather=0.10)`.

### Weather data source (R-W3, R-W8)

Use the **Open-Meteo Forecast API** (`https://api.open-meteo.com/v1/forecast`):
- **Keyless** — no API key, completely separate from the HERE/AgentCore-Identity path and
  from the keyed advisory weather source.
- Requests current conditions plus a short-horizon hourly forecast (next ~1–6 h).
- Queried per waypoint (multi-point), each at the forecast hour matching that waypoint's
  expected arrival time.
- No persisted state; weather is fetched per request only.

Variables requested (sufficient for the scoring formula): `precipitation_probability`,
`precipitation`, `cloud_cover`, `wind_speed_10m`, `visibility`. Current conditions used
for the origin / near-term; hourly array indexed by the computed offset hour for later
waypoints.

### Weather scoring component (R-W2, R-W7)

`compute_weather(snapshot)` is a pure, deterministic function mapping an Open-Meteo
snapshot to [0, 1] (higher = less bad weather). It mirrors `compute_elevation` /
`compute_nature_proximity` by returning `(score, degraded)`.

Normalization (each sub-term in [0, 1], where 1 = good), combined as a weighted penalty:

```
precip_penalty   = clamp(precip_prob/100, 0, 1) * clamp(precip_mm / WEATHER_PRECIP_REF_MM, 0, 1)
cloud_penalty    = clamp(cloud_cover/100, 0, 1)
wind_penalty     = clamp(wind_kmh / WEATHER_WIND_REF_KMH, 0, 1)
visibility_pen   = 1 - clamp(visibility_m / WEATHER_VIS_REF_M, 0, 1)

penalty = WEATHER_W_PRECIP*precip_penalty + WEATHER_W_CLOUD*cloud_penalty
        + WEATHER_W_WIND*wind_penalty + WEATHER_W_VIS*visibility_pen
        (sub-weights sum to 1.0)

weather_score = clamp(1.0 - penalty, 0.0, 1.0)
```

Reference constants live in `config.py` alongside `CURV_REF` / `ELEV_REF`:
`WEATHER_PRECIP_REF_MM`, `WEATHER_WIND_REF_KMH`, `WEATHER_VIS_REF_M`, and the sub-weights
`WEATHER_W_PRECIP`, `WEATHER_W_CLOUD`, `WEATHER_W_WIND`, `WEATHER_W_VIS`.

Given a fixed snapshot, `compute_weather` always returns the same value (R-W7), consistent
with the existing scoring-determinism property in `test_scorer_determinism.py`.

For a route (multiple waypoints), the route-level weather score is the mean of the
per-waypoint scores, mirroring `compute_nature_proximity`'s mean-of-samples approach.

### Weather provider & time-offset (R-W3)

New module `weather_score_provider.py` (keyless Open-Meteo). Responsibilities:
1. Sample polyline points using the existing `scorer.sample_points_along_route` helper —
   start, destination, and intermediate points; more points for longer routes.
2. Compute each waypoint's ETA = `departure_time + cumulative travel time` to that
   waypoint, selecting the forecast hour index. The ETA-walking logic is **reused** from
   `warmup_estimator.py` (`_build_sections` / `_walk_sections` / `_uniform_speed_waypoint`)
   by **factoring it into a shared helper** (`route_eta.py`) imported by both modules.
3. Query Open-Meteo current + hourly at each point, build a `WeatherSnapshot`.
4. Timeout-bounded (`WEATHER_SCORE_TIMEOUT_S`); on any failure return the unavailable
   sentinel.

Interface sketch:

```python
async def fetch_weather_snapshots(
    route: Candidate,
    departure_time: datetime,
    *,
    http_call: WeatherHttpCallable,
    timeout_s: int = WEATHER_SCORE_TIMEOUT_S,
    spacing_m: int = WEATHER_SCORE_SAMPLE_SPACING_M,
) -> list[WeatherSnapshot]:  # one per sampled waypoint; [] or unavailable() on failure
    ...
```

`WeatherSnapshot` is modeled in `models.py` with an `unavailable()` classmethod, mirroring
`LandUseResult.unavailable()`.

### Graceful degradation (R-W4)

When Open-Meteo is unavailable or times out, `RouteScorer.score(...)` receives no usable
snapshot (or the unavailable sentinel). It falls back to `weather = 0.5` and records
`"weather"` in the `degraded` list — exactly mirroring `compute_elevation` /
`compute_nature_proximity`. The request never fails because of weather.

`RouteScorer.score` gains a new keyword argument `weather_snapshot` (or
`weather_snapshots`) defaulting to `None`/unavailable → `0.5` + `degraded=["weather"]`.

### Active route shaping (R-W2)

The new intent uses active waypoint discovery toward fair weather, following the existing
scenic/fun discovery pattern in `waypoint_discovery.py`:
- Reuse `_sample_corridor_points`, `_compute_search_params`,
  `_validate_waypoints_within_budget`.
- For each candidate corridor point, query Open-Meteo at the time offset and score it via
  `compute_weather`.
- Rank points by forecast quality and return `"lat,lng"` via-points within the detour
  budget.

`discover_fair_weather_waypoints(origin, dest, here_client, weather_http, departure_time,
max_detour_factor, max_waypoints)` returns the same `list[str]` shape as
`discover_scenic_waypoints` / `discover_fun_waypoints`.

### Orchestrator wiring (R-W2, R-W3)

- `run(...)`: add `"weather"` to the active-shaping branch condition (currently
  `intent_kind in ("scenic", "fun")` → add `"weather"`).
- `_active_route_shaping(...)`: dispatch `intent_kind == "weather"` to
  `discover_fair_weather_waypoints`.
- Fetch weather snapshots for the chosen route's waypoints (mirroring `_fetch_nature_samples`
  → `sample_results`) and pass them into `RouteScorer.score(...)`.
- Thread `departure_time` through `run(...)`, `_active_route_shaping(...)`, and the
  scoring/discovery calls.

### API contract (R-W3)

Add an optional `departure_time` (ISO-8601) field to the route request, default =
server-side "now". Parsed in `main.py` and threaded through `orchestrator.run(...)`. The
Android client is **not required** to send it (chip-driven re-route is implicitly "now");
omission ⇒ default now.

The fifth key `weather` is added to `shaping.scores` and `shaping.weights` in the contract
examples. The Android client ignores these via `ignoreUnknownKeys = true` and does not
model scores/weights, so no client-side change is needed there.

### Rationale & internals privacy (R-W6, R-W8)

Add a `weather` entry to `INTENT_DESCRIPTIONS` in `response_builder.py`, e.g.
`"weather": "calm and clear, steering around the worst of the weather"`. The rationale
prompt already excludes scores and the degraded list, so internals never surface. No
client-side stripping work is required — `ShapingData` does not model scores/weights and
unknown keys are dropped.

## Data Models

### `WeatherSnapshot` (added to `models.py`)

```python
@dataclass
class WeatherSnapshot:
    precip_prob: float       # %
    precip_mm: float         # mm
    cloud_cover: float       # %
    wind_kmh: float          # km/h
    visibility_m: float      # metres
    is_available: bool

    @classmethod
    def unavailable(cls) -> "WeatherSnapshot":
        return cls(0.0, 0.0, 0.0, 0.0, 0.0, is_available=False)
```

### Request (added field)

```json
{
  "prompt": "keep me out of the rain",
  "origin": "48.1351,11.5820",
  "destination": "47.3769,8.5417",
  "departure_time": "2026-06-30T14:00:00Z",
  "vehicle": { "type": "non-sporty" }
}
```
`departure_time` is optional; absence ⇒ server "now".

### Response (five-key shaping examples)

```json
{
  "shaping": {
    "intent": "weather",
    "assumed_default": false,
    "weights": { "curvature": 0.05, "elevation": 0.05, "nature": 0.05, "street_quality": 0.05, "weather": 0.80 },
    "scores": { "curvature": 0.40, "elevation": 0.55, "nature": 0.30, "street_quality": 0.70, "weather": 0.82, "total": 0.74 },
    "iterations": 1,
    "degraded": [],
    "rationale": "I've routed you around the worst of the weather so you should stay clear of the rain."
  }
}
```

### Configuration / tunables (distinct from advisory `WEATHER_*`)

New in `config.py`:
- `WEATHER_SCORE_TIMEOUT_S` — Open-Meteo call timeout for scoring.
- `WEATHER_SCORE_SAMPLE_SPACING_M` — spacing between scored waypoints.
- `WEATHER_PRECIP_REF_MM`, `WEATHER_WIND_REF_KMH`, `WEATHER_VIS_REF_M` — normalization
  references.
- `WEATHER_W_PRECIP`, `WEATHER_W_CLOUD`, `WEATHER_W_WIND`, `WEATHER_W_VIS` — sub-weights
  (sum to 1.0).
- `WEATHER_SCORE_MAX_SAMPLES` — cap on scored waypoints to bound latency.

The existing advisory tunables (`WEATHER_SAMPLE_SPACING_M`, `WEATHER_TIMEOUT_S`,
`WEATHER_RISK_CATEGORIES`) are **not reused or renamed**.

## Correctness Properties

### Property 1: Weight invariant (R-W5)

Every preset and the sporty-adjusted vector has five non-negative components summing to 1.0
within `1e-9`.

**Validates: Requirements 5.4**

### Property 2: Determinism (R-W7)

`compute_weather` is a pure function of its snapshot; identical snapshot ⇒ identical score.

**Validates: Requirements 7.1, 7.2**

### Property 3: Graceful degradation (R-W4)

Unavailable/timeout weather ⇒ `weather = 0.5` + `degraded=["weather"]`; the request never
fails.

**Validates: Requirements 4.1, 4.2, 4.3**

### Property 4: Time-offset correctness (R-W3)

The forecast hour for a waypoint equals departure time plus cumulative travel time to that
waypoint; more points for longer routes.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4**

### Property 5: Detour respect (R-W2)

Fair-weather discovery only emits via-points that keep the route within the detour budget
(reuses `_validate_waypoints_within_budget`).

**Validates: Requirements 2.1, 2.2, 2.3**

### Property 6: Advisory isolation

The existing advisory path (`weather_provider.py` + `advisory_stage.py`) is unchanged; the
new scoring concern lives in `weather_score_provider.py` with distinct config names.

**Validates: Requirements 5.2, 8.3**

### Property 7: Client opacity (R-W6, R-W8)

The fifth axis appears in `shaping.scores`/`weights` but the Android client neither models
nor displays it.

**Validates: Requirements 6.2, 8.1**

## Error Handling

| Condition | Behavior | Req |
|---|---|---|
| Open-Meteo error/timeout | `weather = 0.5`, `degraded=["weather"]`, route still returned | R-W4 |
| `departure_time` absent | Default to server "now" | R-W3 |
| `departure_time` malformed | Default to server "now" (logged) | R-W3 |
| No fair-weather waypoint within budget | Fall back to standard generation; valid route | R-W2 |
| Forecast hour beyond available horizon | Clamp to last available hourly index | R-W3 |

## Testing Strategy

Backend pytest suite (run via `routeagent/.venv/bin/pytest`):

- **Weight invariant (`test_config.py`):** property test across all five presets and the
  sporty vector — five non-negative components summing to 1.0; exact values for the
  re-tuned presets and the new `weather` preset; `SPORTY_FUN_WEIGHTS` equals
  `(0.50, 0.40, 0.00, 0.00, 0.10)`.
- **`compute_weather` golden cases (`test_route_scorer.py` / new test):** clear snapshot →
  high score; heavy-rain/low-visibility snapshot → low score; unavailable → `0.5` +
  `degraded=["weather"]`.
- **Determinism (`test_scorer_determinism.py`):** fixed snapshot → bit-identical weather
  score over repeated calls; unavailable → deterministic `(0.5, ["weather"])`.
- **ETA → forecast-hour mapping (new test):** intermediate waypoint maps to departure +
  cumulative travel time; longer route yields more sampled points.
- **Provider fail-safe (new test):** timeout/error → unavailable sentinel → scorer `0.5` +
  `degraded=["weather"]`.
- **Intent parser (`test_intent_parser.py`):** accepts and validates the new `weather`
  kind with five-field weights and the five-field sum check; blend path is 0.20×5.
- **Sporty five-field (`test_vehicle.py`):** sporty + fun → five-field vector, sum 1.0, no
  negatives.
- **Fair-weather discovery (`test_waypoint_discovery.py`):** returns within-budget
  `"lat,lng"` via-points, biased toward better forecast (mocked Open-Meteo).
- **Orchestrator integration (`test_orchestrator_*`):** `weather` intent → active shaping →
  fair-weather discovery → weather snapshots passed into scoring (mocked Open-Meteo).
- **Contract serialization (`test_contract.py` / `test_output_contract.py`):** five-key
  `shaping.scores`/`weights`; `departure_time` parsed and threaded; omission defaults now.

Frontend / APK: there is no automated UI test harness (Android testing deferred per
`android/HANDOFF.md` and `docs/09-testing-strategy.md`). The fifth-chip check is manual
(chip appears, is tappable, re-route renders). Verify the APK still compiles with
`cd android && ./gradlew assembleDebug`.

## Documentation Updates (`/docs`)

Update everywhere the four axes / four intents are enumerated:
- `10-cloud-agent-interface.md` — intent list (five), `Weights` dataclass block,
  deterministic-scoring block (`compute_weather` + five-element dot product),
  active-shaping description (weather → fair-weather discovery), Open-Meteo in the pipeline
  (keyless, separate from HERE/Identity and from the keyed advisory source), latency
  profile.
- `02-api-contract.md` — five-key `shaping.weights`/`scores` examples; add optional
  `departure_time` request field to the table and example payload; keep the note that the
  client drops `scores`/`weights` via `ignoreUnknownKeys`.
- `01-system-architecture.md` — intent list "(scenic, fun, balanced, comfort)" → add the
  weather intent.
- `03-frontend-components.md` — add the fifth `IntentType` entry where the enum and chips
  are enumerated.
- `09-testing-strategy.md` — note the fifth-chip check is manual; add the new weather
  backend tests to the listed coverage.
- Scan the rest of `/docs` for other four-axis/four-intent enumerations and update them.

## Relationship to the Existing Weather Advisory

The advisory path (`weather_provider.py` + `advisory_stage.py`) produces risk *warnings*
gated to fun-oriented routes and is keyed from AgentCore Identity. The new axis influences
*route selection/shaping* and is keyless. Both are kept and documented as distinct. A
single keyless Open-Meteo client *could* also satisfy the still-open
`AdvisoryStage(weather_source=None)  # TODO` — but only if its keyless, fail-safe behavior
is preserved and the two concerns stay separate. Wiring that TODO is optional and must not
change advisory semantics.

## Future Extensions

- Severity-graded weather scoring (e.g. distinguishing light vs. heavy precipitation
  beyond the current normalization).
- Sharing one keyless Open-Meteo client between the scoring axis and the advisory TODO.
- Surfacing a weather hint in the UI (currently out of scope; client stays opaque).
