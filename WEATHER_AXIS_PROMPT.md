# Prompt — Implement the "Weather" Scoring Axis and "Avoid Bad Weather" Intent

You are extending the **Route Shaping Agent** — a Bedrock AgentCore Python backend (`routeagent/src/`) consumed by a **native Android Automotive (AAOS) APK** (`android/`, Kotlin + Jetpack Compose), documented in `/docs`. Today the agent scores routes on four axes — `curvature`, `elevation`, `nature`, `street_quality` — each in [0,1], combined via a weighted dot product where the weight vector always sums to 1.0. This task adds a fifth axis (`weather`) and a fifth user-facing intent (kind `weather`, label "Avoid Bad Weather") so drivers can request a route that avoids bad weather.

## The V-model artifacts already exist — read them first

This feature follows the **automotive V-model** SDLC, and the left-leg artifacts (Requirements → System Design) plus the implementation plan have **already been written** as a Kiro spec. Before changing anything, read all three:

- **Requirements (Level 1):** `.kiro/specs/weather-scoring-axis/requirements.md` — eight requirements (R-W1…R-W8) from the driver/product perspective, each with EARS acceptance criteria and a user-observable acceptance test (right leg of the R-level).
- **System Design (Level 2):** `.kiro/specs/weather-scoring-axis/design.md` — all mechanics: naming, the five-field `Weights` model and re-tuned presets, the worked `SPORTY_FUN_WEIGHTS` derivation, the keyless Open-Meteo source, the `compute_weather` formula and reference constants, the time-offset provider, active fair-weather shaping, the API contract change (`departure_time`), the rationale entry, correctness properties, error handling, and the integration-test plan (right leg of the D-level).
- **Implementation Plan (Level 3):** `.kiro/specs/weather-scoring-axis/tasks.md` — the ordered, dependency-graphed task list with the unit/integration/contract tests (right leg of the I-level). **Execute these tasks in order.**

Your job is to **implement the spec**: work through `tasks.md` top to bottom, keeping the code, the `/docs` system documentation, and the spec mutually consistent. Also read the existing implementation and `/docs` so the new axis mirrors how the existing four axes are defined, validated, scored, shaped, and documented. Update both the code and the `/docs` documentation in the same change.

If, while implementing, you discover that a design decision in the spec is wrong or incomplete, update the relevant spec document (`requirements.md` / `design.md` / `tasks.md`) in the same change so all three V-model levels stay consistent with the code.

**Critical context about the current system — read before implementing:**

- **The customer frontend is the Android APK, not a web app.** There is no `frontend/src/`. `/docs` was recently updated to describe the native Kotlin + Jetpack Compose app accurately (MapLibre Native, OkHttp, Hilt, Car App Library), so the docs are a reliable reference. The intent options are a Kotlin enum `IntentType` in `android/app/src/main/kotlin/com/routenavigator/aaos/data/api/ApiModels.kt` (`SCENIC`, `FUN`, `BALANCED`, `COMFORT`, each carrying a `label` and a `make it …` conversational `prompt`), rendered by `IntentChipsBar.kt` (which iterates `IntentType.entries`) and dispatched through `RouteViewModel.onIntentChipSelected`.
- **The client does not model `scores`/`weights`.** `ShapingData` exposes only `intent`, `assumed_default`, `rationale`; `provideJson()` sets `ignoreUnknownKeys = true`. The backend's `shaping.scores`/`shaping.weights` are therefore already invisible to the UI by construction. There is no score-bar list, no debug inspector, and no `sanitizeContract()` to update. Keep it that way (do not start surfacing scores to the client).
- **A weather *advisory* path already exists and must be preserved and kept distinct.** `routeagent/src/weather_provider.py` (`weather_along()`), wired through `advisory_stage.py`, samples the polyline and emits weather *warning* advisories, gated to fun-oriented routes via `is_fun_oriented()`, and is keyed from AgentCore Identity. It is currently constructed with `AdvisoryStage(weather_source=None)  # TODO: wire real weather source`. The **new scoring axis is a separate concern** that influences *route selection/shaping*, not warnings. The new scoring provider lives in a **new module with a distinct name** (`weather_score_provider.py`) so it never collides with the existing advisory `weather_provider.py`. Likewise the new config tunables are named distinctly from the existing advisory ones (`WEATHER_SAMPLE_SPACING_M`, `WEATHER_TIMEOUT_S`, `WEATHER_RISK_CATEGORIES` already exist).

---

## What the spec already decided (summary — see the spec files for the authoritative detail)

These are the key decisions recorded in `.kiro/specs/weather-scoring-axis/design.md`. Implement to the spec; this summary is a map, not a substitute.

- **Naming.** Axis key `weather`; intent kind `weather`; chip label "Avoid Bad Weather"; Android enum entry `WEATHER("Avoid Bad Weather", "make it avoid bad weather")`; new provider module `weather_score_provider.py`; new scorer metric `compute_weather(...)`; new discovery `discover_fair_weather_waypoints(...)`; new preset key `weather`. Apply consistently across backend, the contract, the Android enum, and docs.
- **Scoring axis (R-W2).** Fifth axis `weather` ∈ [0,1], higher = less bad weather; contributes a weighted term to the total for every intent.
- **Weight model & invariant (R-W5).** `Weights` gains a fifth field `weather`; `__post_init__` checks five non-negative components summing to 1.0 within 1e-9. Re-tuned presets (all sum to 1.0): `fun` 0.35/0.25/0.15/0.15/0.10, `scenic` 0.10/0.10/0.45/0.25/0.10, `blend` 0.20×5, `comfort` 0.05/0.05/0.10/0.70/0.10; new `weather` preset 0.05/0.05/0.05/0.05/0.80 (weather-dominant). `SPORTY_FUN_WEIGHTS` re-derived to five fields `(0.50, 0.40, 0.00, 0.00, 0.10)` — leaving `weather` untouched and keeping the −0.15/−0.15 split on `nature`/`street_quality`; the worked sum is in the design.
- **Weather data source (R-W3, R-W8).** Keyless **Open-Meteo** (no API key, separate from both the HERE/AgentCore-Identity key path and the keyed advisory source): current conditions + short-horizon hourly forecast, multi-point per-waypoint queries, no new persisted state, fetched per request.
- **Weather scoring component (R-W2, R-W7).** Pure, deterministic `compute_weather(...)` returning `(score, degraded)` like `compute_elevation`, derived from precipitation probability/intensity, cloud cover, wind, visibility, with reference constants alongside `CURV_REF`/`ELEV_REF`.
- **Weather provider & time-offset (R-W3).** `weather_score_provider.py` samples the polyline (more points for longer routes), computes per-waypoint ETA (`departure_time + cumulative travel time`) to select the forecast hour, is timeout-bounded, and returns an unavailable sentinel on failure. The route ETA-walking logic from `warmup_estimator.py` (`_build_sections` / `_walk_sections` / `_uniform_speed_waypoint`) is factored into a shared helper (`route_eta.py`) rather than duplicated. Reuse `scorer.sample_points_along_route`.
- **Graceful degradation (R-W4).** Open-Meteo unavailable/timeout ⇒ `weather` axis falls back to 0.5 and is recorded in `degraded` (mirroring `compute_elevation` / `compute_nature_proximity`); the request never fails.
- **Active route shaping (R-W2).** New intent uses active waypoint discovery toward fair weather, mirroring scenic/fun discovery in `waypoint_discovery.py` (reuse `_sample_corridor_points`, `_compute_search_params`, `_validate_waypoints_within_budget`), biased toward the best forecast within the detour budget.
- **API contract.** Optional `departure_time` (ISO-8601, default = server "now") on the route request, parsed in `main.py` and threaded through `orchestrator.run(...)`. The Android client is not required to send it (chip re-route is implicitly "now"); omission ⇒ default now. The fifth key is added to the `shaping.scores`/`shaping.weights` contract examples (the client ignores them via `ignoreUnknownKeys`).
- **Rationale & internals privacy (R-W6, R-W8).** Add a `weather` entry to `INTENT_DESCRIPTIONS` in `response_builder.py`. No client-side stripping needed — `ShapingData` does not model scores/weights and unknown keys are ignored.
- **Relationship to the existing weather advisory.** The advisory path produces *warnings* gated to fun-oriented routes; the new axis influences *route selection/shaping*. Keep both, document the distinction; a single keyless Open-Meteo client *could* also satisfy the still-open `AdvisoryStage(weather_source=None)` TODO — but only if its keyless, fail-safe behavior is preserved and the concerns stay separate.
- **Data-flow / topology updates** in the architecture docs (new keyless provider, new pipeline stage, latency impact).

---

## Implementation order (per `tasks.md`)

Work through the tasks in `.kiro/specs/weather-scoring-axis/tasks.md`. The suggested order matches the dependency graph there: config/models → intent_parser → scorer + Open-Meteo provider (with ETA/time-offset) → vehicle (sporty) → reshaping → waypoint_discovery → orchestrator → main.py (payload + wiring) → Android `IntentType` → docs → verification.

**Backend (`routeagent/src/`)**

1. **`config.py`** — add the fifth field to `Weights` (and the `__post_init__` validation loop + sum check). Re-tune `WEIGHT_PRESETS` (all four) to five-axis sums of 1.0; add the `weather` preset (weather-dominant); keep `blend` 0.20×5. Update `SPORTY_FUN_WEIGHTS` to five fields per the design. Add distinctly-named Open-Meteo tunables (`WEATHER_SCORE_TIMEOUT_S`, `WEATHER_SCORE_SAMPLE_SPACING_M`, weather-score reference constants) — do not reuse the existing advisory `WEATHER_*` names.
2. **`models.py`** — extend `Intent.kind` `Literal` to include `"weather"`; update the `Intent` and `ScoredCandidate.scores` docstrings (keys now include `weather`); add the typed `WeatherSnapshot` with an `unavailable()` sentinel (mirror `LandUseResult`).
3. **`intent_parser.py`** — add the new kind to `INTENT_PROMPT_TEMPLATE`'s schema and rules, the allowed-kind validation set (`("scenic", "fun", "blend", "comfort")` → add `"weather"`), the weight schema (fifth field) and sum validation; update the `assumed_default` blend path so blend weights are 0.20×5; describe when the new intent applies (avoid rain/storms/bad weather, prefer clear conditions).
4. **`scorer.py`** — add `compute_weather(...)` (pure; returns `(score, degraded)` like `compute_elevation`). Extend `RouteScorer.score(...)` to accept the weather snapshot (new keyword arg defaulting to unavailable → 0.5 + `degraded=["weather"]`), add the fifth dot-product term, and add `"weather"` to the returned `scores` dict.
5. **`route_eta.py` (new) + `weather_score_provider.py` (new)** — factor the ETA-walking logic out of `warmup_estimator.py` into `route_eta.py` (keeping `warmup_estimator.py` behavior identical), then implement the keyless Open-Meteo client: sample polyline points, compute per-waypoint ETA via the shared helper, query current + hourly forecast at the correct offset hour, map to [0,1], timeout-bounded and fail-safe with an unavailable sentinel.
6. **`reshaping.py`** — include the fifth weight term in `_score_segment(...)`, using neutral 0.5 for `weather` at segment granularity (consistent with elevation/nature there).
7. **`waypoint_discovery.py`** — add `discover_fair_weather_waypoints(...)` following `discover_scenic_waypoints` / `discover_fun_waypoints` (reuse `_sample_corridor_points`, `_compute_search_params`, `_validate_waypoints_within_budget`); query Open-Meteo per candidate point with the time offset; return `"lat,lng"` via-points within budget.
8. **`orchestrator.py`** — add the new intent to the active-shaping branch in `run(...)` (`intent_kind in ("scenic","fun")`) and the dispatch in `_active_route_shaping(...)`, routing to fair-weather discovery; fetch weather snapshots for candidates and pass them into `RouteScorer.score(...)` (mirror `_fetch_nature_samples` → `sample_results`); thread `departure_time`.
9. **`vehicle.py`** — update `apply_sporty_adjustment` so its sum/non-negativity assertions cover five fields (the adjusted vector still comes from the `SPORTY_FUN_WEIGHTS` constant).
10. **`main.py`** — parse optional `departure_time` from the payload and pass it through `orchestrator.run(...)`; construct the keyless Open-Meteo HTTP callable and wire it into the weather scoring/discovery path. Optionally use the same keyless client to also satisfy the existing `AdvisoryStage(weather_source=None)  # TODO` while keeping advisory vs. scoring concerns distinct and preserving the advisory's fail-safe behavior.

**Frontend (Android — `android/app/src/main/kotlin/com/routenavigator/aaos/`)**

- `data/api/ApiModels.kt` — add the fifth entry to the `IntentType` enum: `WEATHER("Avoid Bad Weather", "make it avoid bad weather")` (or an equivalent natural conversational prompt). `IntentChipsBar` renders `IntentType.entries` automatically, so the chip appears with no further UI change; `RouteViewModel.onIntentChipSelected` already forwards `intent.prompt`.
- No score-bar / inspector / sanitizer changes exist to make — `ShapingData` does not model scores/weights and `provideJson { ignoreUnknownKeys = true }` drops the new contract key. Confirm (do not add) that internals remain unmodeled on the client.
- `RouteRequest` (optional) — you *may* add a nullable `departureTime` field for completeness, but it is not required; the server defaults to now when absent.

**Documentation (`/docs`)** — add the fifth axis / intent everywhere the four are enumerated:

- `10-cloud-agent-interface.md` — intent list (five), the `Weights` dataclass block, the deterministic-scoring block (`compute_weather` + five-element dot product), the active-shaping description (new intent → fair-weather discovery), Open-Meteo in the pipeline (note it is keyless, separate from both the HERE/Identity path and the keyed advisory source), latency profile.
- `02-api-contract.md` — five-key `shaping.weights`/`shaping.scores` examples; add the optional `departure_time` request field to the table and example payload. (This doc already notes the client drops `scores`/`weights` via `ignoreUnknownKeys` — keep that note accurate.)
- `01-system-architecture.md` — intent list "(scenic, fun, balanced, comfort)" → add the new intent.
- `03-frontend-components.md` — add the fifth `IntentType` entry where the enum and chips are enumerated (no structural rewrite needed).
- `09-testing-strategy.md` — note that the fifth-chip check is manual and that the automated coverage for this feature is the backend pytest suite; add the new weather tests to the listed backend coverage.
- Scan the rest of `/docs` for other four-axis/four-intent enumerations and update them.

**Unit / integration tests (right leg — backend `routeagent/test/`, pytest):** weight-invariant property test across all five-field presets and the sporty vector (`test_config.py`); `compute_weather` golden cases (clear → high, heavy rain → low) plus unavailable → 0.5 + `degraded=["weather"]`; determinism for a fixed snapshot (`test_scorer_determinism.py`); ETA→forecast-hour mapping; provider timeout → sentinel → scorer 0.5 + `degraded=["weather"]`; intent parser accepts/validates the new kind with five-field weights (`test_intent_parser.py`); sporty five-field correctness (`test_vehicle.py`); fair-weather waypoint discovery (`test_waypoint_discovery.py`); orchestrator + active-shaping for the new intent with mocked Open-Meteo; contract serialization with the fifth key and `departure_time` (`test_contract.py` / `test_output_contract.py`). Run the full backend suite (the project steering requires the local venv — `routeagent/.venv/bin/pytest`) and fix fixture fallout from the added axis key. There is **no** frontend test suite to run; verify the APK still compiles with `cd android && ./gradlew assembleDebug`.

---

## Done When

- The implementation matches the spec, and code, `/docs`, and the three spec documents (`requirements.md`, `design.md`, `tasks.md`) are all present and mutually consistent, with verification defined at each V-model level. Every task in `tasks.md` is checked off.
- All five presets and the sporty-adjusted vector sum to 1.0 with no negative component.
- A weather-avoidance request classifies to the new intent, queries Open-Meteo at start/destination/intermediate waypoints with correct per-waypoint time offsets, scores deterministically, actively shapes toward better-forecast areas within the detour budget, and degrades to 0.5 + `degraded=["weather"]` when Open-Meteo is unavailable — without failing the request.
- The fifth axis appears in `shaping.scores`/`shaping.weights`; the customer APK still shows only the rationale (scores/weights remain unmodeled and ignored client-side). The "Avoid Bad Weather" chip appears in the Android UI via the `IntentType` enum.
- Existing four-axis behavior, the keyed weather *advisory* path, statelessness, and determinism guarantees are unchanged.
- The backend pytest suite passes (run via `routeagent/.venv/bin/pytest`) and `./gradlew assembleDebug` succeeds; `/docs` reflects the fifth axis and intent everywhere the original four are described.
