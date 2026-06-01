# Implementation Plan: Route Shaping Agent

## Overview

Ordered implementation plan derived from requirements and design. Tasks are grouped into phases that build on each other — each phase produces a testable increment. Tasks are sized to run one at a time. Check off as completed.

## Task Dependency Graph

```json
{
  "waves": [
    {
      "wave": 1,
      "tasks": ["0.1"],
      "description": "Project scaffolding"
    },
    {
      "wave": 2,
      "tasks": ["0.2"],
      "description": "Config module and weight presets",
      "dependsOn": ["0.1"]
    },
    {
      "wave": 3,
      "tasks": ["1.1"],
      "description": "HERE Gateway registration and credential setup",
      "dependsOn": ["0.2"]
    },
    {
      "wave": 4,
      "tasks": ["1.2", "1.3", "1.4"],
      "description": "HERE client implementation and polyline decoder",
      "dependsOn": ["1.1"]
    },
    {
      "wave": 5,
      "tasks": ["2.1", "2.2", "2.3", "2.4"],
      "description": "Individual scoring metrics (can run in parallel)",
      "dependsOn": ["1.2", "1.3", "1.4"]
    },
    {
      "wave": 6,
      "tasks": ["2.5", "2.6"],
      "description": "Weighted aggregator and determinism tests",
      "dependsOn": ["2.1", "2.2", "2.3", "2.4"]
    },
    {
      "wave": 7,
      "tasks": ["3.1", "3.2", "3.3"],
      "description": "Intent parsing, ambiguity handling, sporty adjustment",
      "dependsOn": ["2.5", "2.6"]
    },
    {
      "wave": 8,
      "tasks": ["4.1"],
      "description": "Generation pass",
      "dependsOn": ["3.1", "3.2", "3.3"]
    },
    {
      "wave": 9,
      "tasks": ["4.2"],
      "description": "Area ranking and via-point selection",
      "dependsOn": ["4.1"]
    },
    {
      "wave": 10,
      "tasks": ["4.3", "4.4"],
      "description": "Reshaping loop and stop conditions",
      "dependsOn": ["4.2"]
    },
    {
      "wave": 11,
      "tasks": ["5.1", "5.2"],
      "description": "Response assembly and LLM rationale",
      "dependsOn": ["4.3", "4.4"]
    },
    {
      "wave": 12,
      "tasks": ["5.3"],
      "description": "Output contract schema validation",
      "dependsOn": ["5.1", "5.2"]
    },
    {
      "wave": 13,
      "tasks": ["6.1", "6.2", "6.3"],
      "description": "Observability, latency, and statelessness (can run in parallel)",
      "dependsOn": ["5.3"]
    },
    {
      "wave": 14,
      "tasks": ["7.1"],
      "description": "Deploy to AgentCore Runtime",
      "dependsOn": ["6.1", "6.2", "6.3"]
    },
    {
      "wave": 15,
      "tasks": ["7.2"],
      "description": "End-to-end scenario validation",
      "dependsOn": ["7.1"]
    }
  ]
}
```

## Tasks

### Phase 0 — Scaffolding

- [x] 0.1 Initialize project with AgentCore CLI starter toolkit (`@aws/agentcore`); select Strands Agents as the framework; verify local hot-reload run works end-to-end with a no-op agent handler.
  - _Design: Architecture / Runtime and framework_

- [x] 0.2 Add a config module that centralizes all tunables (`CURV_REF`, `ELEV_REF`, `SCORE_THRESHOLD` = 0.6, `MAX_ITERS` = 2, `DETOUR_BUDGET` = +40%, `SAMPLE_SPACING_M` = 250, `here_route` timeout = 10 s, `here_landuse` timeout = 5 s) and the default weight presets table (`fun`, `scenic`, `blend`) including the sporty+fun adjusted values.
  - _Requirements: R7, R8 — Design: Data Models / Default weight presets, Configuration / tunables_

---

### Phase 1 — HERE Integration

- [x] 1.1 Register HERE Routing API v8 as an AgentCore Gateway OpenAPI target. Store the HERE API key in AgentCore Identity; confirm the key is injected at call time and does not appear in source code, config files, container images, or logs. Write a security scan step that asserts key absence.
  - _Requirements: R2, R9_

- [x] 1.2 Implement `HereClient.route()`: generation mode (`alternatives=6`, no via, `return=polyline,summary,actions`, `spans=streetAttributes,names,length`) and reshaping mode (one or more `via` params, single route returned). Apply the 10-second timeout. On error or timeout, raise a typed `HereRouteError`.
  - _Requirements: R2.1, R2.2, R2.3, R4.6 — Design: Components and Interfaces / HERE integration_

- [x] 1.3 Integrate the HERE Flexible Polyline decoder library. Unit-test decoding against a known encoded sample; assert round-trip fidelity (decoded → re-encoded matches original).
  - _Requirements: R3.1, R5.2 — Design: Data Models / Scoring model_

- [x] 1.4 Implement `HereClient.landuse()` using Tier A (POI/Browse proximity for parks, forest, water). Apply the 5-second timeout. On timeout or unavailability, return a sentinel that signals the neutral fallback; do not raise.
  - _Requirements: R3.4 — Design: Components and Interfaces / HERE integration (Tier A)_

---

### Phase 2 — Deterministic Scoring (RouteScorer)

- [x] 2.1 Implement the curvature metric: decode polyline to ordered points, sum absolute bearing deltas over consecutive triples, divide by route length in km, normalize with `min(deg_per_km / CURV_REF, 1.0)`. Unit-test: straight line → ≈ 0, synthetic zigzag → high value near 1.
  - _Requirements: R3.1, R6.1 — Design: Data Models / Scoring model (Curvature)_

- [x] 2.2 Implement the elevation metric: sample elevation along the polyline, sum absolute deltas → `m_per_km`, normalize against `ELEV_REF`. When the elevation source is unavailable, return 0.5 and record `"elevation"` in the `degraded` list.
  - _Requirements: R3.1, R3.3, R6.1 — Design: Data Models / Scoring model (Elevation)_

- [x] 2.3 Implement the nature-proximity metric: sample the polyline every `SAMPLE_SPACING_M`, score nearness to parks/water/forest via `HereClient.landuse()`, compute mean of samples. When the land-use source is unavailable, return 0.5 and record `"nature"` in the `degraded` list.
  - _Requirements: R3.1, R3.4 — Design: Data Models / Scoring model (Nature proximity)_

- [x] 2.4 Implement the street-quality metric from `streetAttributes` spans: penalize controlledAccess/motorway/tunnel length fraction using `1 - motorway_length_fraction` as the starting heuristic.
  - _Requirements: R3.1 — Design: Data Models / Scoring model (Street quality)_

- [x] 2.5 Implement the weighted aggregator in `RouteScorer.score()`: compute the dot product of the weight vector and the four metric values → `total` score in [0, 1]. Return a `ScoredCandidate` with per-axis scores, total, and the `degraded` list.
  - _Requirements: R3.2 — Design: Components and Interfaces / Interface sketch_

- [x] 2.6 Write determinism tests: assert identical polyline input → bit-identical curvature and street_quality across repeated calls (unconditional). Assert identical polyline + identical mock external data → identical elevation and nature. Assert unavailable external data → deterministic 0.5 fallback for both axes.
  - _Requirements: R6.2 — Design: Correctness Properties / Property 2_

---

### Phase 3 — Intent Parsing

- [x] 3.1 Implement `IntentParser` as a structured LLM call (constrained/JSON output) that maps free-text input to `Intent.kind` ∈ {`scenic`, `fun`, `blend`} and a `Weights` object whose four components sum to 1.0. Validate the sum invariant in code after every LLM response; raise if violated.
  - _Requirements: R1.1 — Design: Correctness Properties / Property 1_

- [x] 3.2 Handle the ambiguity case: when the LLM detects no scenic or fun vocabulary, set `kind = "blend"`, weights to `{0.25, 0.25, 0.25, 0.25}`, and `assumed_default = true`. Handle the empty/whitespace input case: reject immediately with a structured error before any LLM call.
  - _Requirements: R1.2, R1.3_

- [x] 3.3 Apply sporty-profile weight adjustment: when `vehicle.type == "sporty"` and `intent.kind == "fun"`, add 0.15 to curvature and elevation, subtract 0.15 from each of nature and street_quality. Assert the result sums to 1.0 and no component is negative. Ensure winding-road avoidance is never set for sporty profiles.
  - _Requirements: R7.1, R7.2 — Design: Data Models / Default weight presets_

---

### Phase 4 — Orchestration Loop

- [x] 4.1 Implement the generation pass: call `HereClient.route()` with `alternatives=6`, score all returned candidates with `RouteScorer`, select the best by total score. On `HereRouteError`, return a structured error response to the caller immediately.
  - _Requirements: R2.1, R2.2, R2.3, R3.1, R3.2_

- [x] 4.2 Implement `rank_areas_by_segment_score()` and `choose_via_points()`: rank geographic areas near the route corridor by per-segment score (best-available, not filtered by threshold), select the top 1–3, and project them to `via` coordinates within `DETOUR_BUDGET`.
  - _Requirements: R4.1 — Design: Data Models / Reshaping loop_

- [x] 4.3 Implement the reshaping loop: while `score(best) < SCORE_THRESHOLD` and `iters < MAX_ITERS`, call `rank_areas_by_segment_score`, inject 1–3 via waypoints, call `HereClient.route()` in reshaping mode (single candidate), update `best` if the new candidate scores higher. On `HereRouteError` during reshaping, abandon the iteration, retain the current best, and do not increment `iters`.
  - _Requirements: R4.1, R4.2, R4.3, R4.6 — Design: Correctness Properties / Property 3, Property 4_

- [x] 4.4 Implement stop conditions: exit the loop when `score(best) >= SCORE_THRESHOLD` (early exit) or `iters == MAX_ITERS` (budget exhausted). In both cases, proceed with the retained best candidate.
  - _Requirements: R4.4, R4.5_

---

### Phase 5 — Output and Narration

- [x] 5.1 Implement `ResponseBuilder`: assemble the JSON output contract from the best `ScoredCandidate`. Pass the HERE flexible polyline through byte-for-byte without re-encoding. Map HERE `actions` to the `instructions` list. Populate `shaping` with intent, `assumed_default`, weights, per-axis scores, iterations, and `degraded`. If any required HERE field is absent, return a structured error response naming the absent field and set `partial_response_blocked = true`; never return a partial object.
  - _Requirements: R5.1, R5.2, R5.4 — Design: Data Models / Output contract_

- [x] 5.2 Add the LLM rationale call in `ResponseBuilder`: pass the `degraded` list as a required input to the LLM prompt; when `degraded` is non-empty, the prompt must instruct the model to mention each degraded axis by name (e.g. "elevation data was unavailable"). After receiving the LLM response, post-process it to enforce the 1–3 sentence limit: split on sentence boundaries and truncate to 3 sentences before writing to `shaping.rationale`. This is the only LLM-authored field in the output.
  - _Requirements: R3.3, R3.4, R5.3_

- [x] 5.3 Schema-validate the complete output contract in tests: assert all required fields are present, `partial_response_blocked` is present and boolean, `degraded` is a list, `assumed_default` is boolean, and the polyline in the response is byte-identical to the HERE source. Additionally assert that `shaping.rationale` contains between 1 and 3 sentences (by sentence count), and that when `degraded` is non-empty the rationale string contains a mention of each degraded axis.
  - _Requirements: R3.3, R3.4, R5.1, R5.2, R5.3, R5.4_

---

### Phase 6 — Cross-cutting

- [x] 6.1 Instrument with OpenTelemetry via AgentCore Observability: emit one structured trace per request containing intent, weight vector, total candidate count across all passes, per-candidate weighted scores, and reshaping iteration count. When a request fails before intent classification, still emit a trace with determined fields and `null` for absent ones.
  - _Requirements: R10.1, R10.2_

- [x] 6.2 Measure latency under mocked HERE response times: assert single-pass (zero reshaping iterations) completes in < 10 s; assert full-reshape (2 iterations) completes in < 25 s. Tune `DETOUR_BUDGET` or timeout values if either bound is exceeded.
  - _Requirements: R8.1, R8.2_

- [x] 6.3 Verify statelessness: issue two identical requests interleaved with unrelated requests and assert identical responses. Document the Memory extension seam (where per-driver preference data would be injected in a future version) without implementing it.
  - _Requirements: R11.1, R11.2_

---

### Phase 7 — Deploy and Validate

- [x] 7.1 Deploy to AgentCore Runtime using the AgentCore CLI. Invoke the agent end-to-end against the live HERE API with a real origin/destination pair; confirm the response contract is valid and the API key does not appear in any log or trace output.
  - _Requirements: R9, R10_

- [x] 7.2 Run scenario tests end-to-end: "scenic" intent, "fun" intent, blended/ambiguous (blend default applied and noted in rationale), empty intent (rejected before generation), and sporty vehicle profile with fun intent (weights adjusted to 0.55/0.45/0.00/0.00). Each scenario must return a valid, sensibly-scored output contract.
  - _Requirements: R1, R3, R5, R7_

---

### Phase 8 — Frontend (Local Webapp)

- [x] 8.1 Scaffold the frontend project in `/frontend`: initialize a lightweight webapp (Vite + vanilla JS or React) with a map library (Leaflet or Mapbox GL JS) and a text input for the driving intent. Include a `package.json` with dev/build scripts.

- [x] 8.2 Implement the map view: display a full-screen map centered on Europe. Add origin/destination selection via click (or text input for coordinates). Show a "Go" button that triggers the agent call.

- [x] 8.3 Implement the agent communication layer: call the deployed AgentCore Runtime endpoint (`POST /invocations`) with the payload `{prompt, origin, destination, vehicle}`. Parse the SSE/JSON response and extract the output contract. Handle errors gracefully (show error messages in the UI).

- [x] 8.4 Render the route on the map: decode the HERE Flexible Polyline from the response and draw it on the map. Display the `shaping` block (intent, scores, rationale) in a sidebar or overlay panel.

- [x] 8.5 Add the intent input UX: a text field for the driving intent (e.g. "make it scenic"), an optional vehicle type selector (standard/sporty), and display the rationale and scoring breakdown after the route is returned.

- [x] 8.6 Polish and test: ensure the frontend works end-to-end against the deployed agent, handle loading states, add basic responsive styling, and document how to run locally (`npm run dev`).

---

### Phase 9 — Additional Hardening

- [x] 9.1 Wire the HERE API key credential into the live `HereClient`: ensure the deployed agent retrieves the key from AgentCore Identity at runtime (via the Gateway credential provider) rather than requiring it in environment variables. Verify with a live invocation.

- [x] 9.2 Confirm Bedrock model access: verify the execution role has `bedrock:InvokeModel` permission for the configured model (Claude Sonnet). If not, update the IAM policy and redeploy.

- [ ] 9.3 Live end-to-end smoke test: invoke the deployed agent with a real origin/destination pair (e.g. Munich → Stuttgart) and a "scenic" intent. Confirm the response contains a valid polyline, sensible scores, and a rationale string. Fix any runtime issues discovered.

---

## Notes

- **Deferred (out of scope, design-compatible):** AgentCore Memory for per-driver preferences (R11 leaves room); Tier B land-use scenic scoring; rendering frontend consuming the contract.
- **HERE v8 constraint:** alternatives are only returned on generation passes (no via). Reshaping passes always yield exactly one candidate. Tasks 1.2 and 4.3 must respect this distinction.
- **Sporty weight floor:** the `fun` preset (nature = 0.15, street_quality = 0.15) is deliberately chosen so the R7.1 sporty adjustment (−0.15 each) never produces a negative component. Task 3.3 must assert this post-adjustment.
- **`DETOUR_BUDGET`** is an implementation-level tunable, not a requirement. It is not part of the output contract and does not need to be exposed to callers.
