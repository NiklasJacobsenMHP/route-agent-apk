# Testing Strategy — AAOS Route Navigator APK

## Overview

The system has two independently testable parts: the **Python cloud agent** (`routeagent/`) and the **native Android app** (`android/`). The agent has a mature `pytest` suite. The Android app does **not** currently have an automated test suite — testing was deferred for the hackathon scope (see `android/HANDOFF.md`), so Android verification is manual plus a compile check.

> Note: a previous revision had a Vitest + jsdom suite for a Vanilla-JS frontend. That frontend (and its tests) no longer exist.

## Backend Test Suite (pytest)

The agent is the primary place automated coverage lives. Tests are under `routeagent/test/` and run with pytest (config and async support declared in `routeagent/pyproject.toml`, which pins `pytest` and `pytest-asyncio`).

```bash
cd routeagent
uv run pytest          # or: pytest
```

Representative coverage (non-exhaustive):
- Scoring metrics: `test_scorer_curvature.py`, `test_scorer_elevation.py`, `test_scorer_street_quality.py`, `test_route_scorer.py`
- Determinism: `test_scorer_determinism.py`
- Weights/config invariants: `test_config.py`
- Intent parsing: `test_intent_parser.py`
- Vehicle/sporty adjustment: `test_vehicle.py`
- Orchestration & reshaping: `test_orchestrator_generation.py`, `test_orchestrator_reshaping.py`, `test_reshaping.py`
- Waypoint discovery: `test_waypoint_discovery.py`
- Advisory & weather/thermal: `test_advisory.py`, `test_advisory_stage.py`, `test_advisory_wiring.py`, `test_weather_provider.py`, `test_thermal_check.py`
- Contract & output: `test_contract.py`, `test_output_contract.py`, `test_response_builder*.py`
- Statelessness / neutrality fail-safe: `test_statelessness.py`, `test_neutrality_failsafe.py`
- Polyline, autosuggest, latency, security, conversation: `test_polyline_decoder.py`, `test_autosuggest.py`, `test_latency.py`, `test_security.py`, plus the `conversation/` suite

Pattern: dependencies (LLM, HERE client, weather source) are injected as mocks/fakes so tests run offline and deterministically.

## Android App Verification

There is currently **no** unit, instrumented, or UI test module in `android/`. Verification is:

### 1. Compile / Build Check (primary gate)

```bash
cd android
./gradlew assembleDebug
```

A green build confirms Kotlin compiles, Hilt graph resolves, and Compose/serialization wiring is intact.

### 2. Manual Functional Checks

Run on an AAOS emulator or device:
- Destination entry + autocomplete → suggestions appear after 3+ chars (300 ms debounce)
- Submit → `Loading` → route renders on map, summary + rationale shown
- Intent chips (Scenic / Fun / Balanced / Comfort) → re-route renders
- Failure/timeout → `ErrorCard` with Retry; input stays editable
- No GPS/permission → clear error rather than crash

## Recommended Future Android Tests

If/when an Android test module is added:

- **Unit (JVM, `src/test`)** — `RouteViewModel` state transitions (Idle→Loading→Success/Error), debounce logic, `FlexPolylineDecoder` round-trips, `SSEParser` (JSON, SSE, double-encoded), `RouteRepository` mapping/sanitization, `NavigationStateManager` maneuver mapping. Use fake repositories and a Coroutine test dispatcher.
- **Instrumented (`src/androidTest`)** — Compose UI tests (`createComposeRule`) for `MapScreen` states and `IntentChipsBar`; Espresso/UiAutomator for AAOS checks (76 dp touch targets, no blank map, lifecycle).

## Key Test Scenarios (end-to-end)

### Route Request Flow
1. Destination + submit → loading → route rendered
2. Invalid/empty result → error state, controls remain usable
3. Network timeout → error state, no crash

### Intent Re-Route
1. Active route exists → tap "Scenic" chip → new route renders
2. Concurrent requests blocked while `Loading`

### Place Autocomplete
1. 3+ chars → debounce → suggestions appear
2. Select suggestion → coordinate stored → used in routing
3. Network failure → empty list, dropdown closes silently

### Polyline Decoding
1. Valid HERE Flexible Polyline → coordinates decoded → rendered
2. Empty/invalid string → empty list → handled as a route error

## Running Everything

```bash
# Backend
cd routeagent && uv run pytest

# Android (compile gate)
cd android && ./gradlew assembleDebug
```

## Cross-References

- Component interfaces: [03-frontend-components.md](03-frontend-components.md)
- API contract for mock data: [02-api-contract.md](02-api-contract.md)
- Cloud agent internals: [10-cloud-agent-interface.md](10-cloud-agent-interface.md)
