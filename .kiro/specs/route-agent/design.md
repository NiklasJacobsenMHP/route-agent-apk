# Design — Route Shaping Agent

## Overview

The Route Shaping Agent converts a free-text driving intent plus an origin and
destination into a single reshaped route optimized for qualitative goals — curves,
elevation change, and proximity to nature or attractive streets — rather than the
fastest path.

The agent reasons over real road data from the HERE Routing API v8. It does not
invent geometry. Its value lies in three things HERE cannot do alone: interpreting
open-ended language into a weight vector, running a deterministic score-then-reshape
control loop over real candidate routes, and explaining its selection. All geometric
scoring is deterministic agent code; the language model is used only for intent
classification and for authoring the rationale string. This separation is what keeps
scores reproducible (Requirements 6, 11) and keeps the model off the
accuracy-critical path.

The output is a structured contract a frontend can decode and render. The frontend,
persistent per-driver preference learning, live traffic optimization, and multi-stop
planning are out of scope for v1, but the design does not preclude adding preference
memory later (see Future Extensions).

## Architecture

```
                 ┌─────────────────────────────────────────────┐
   user intent → │  AgentCore Runtime (serverless container)    │
   + O/D coords  │                                             │
                 │   Agent (Strands / LangGraph)               │
                 │   ├─ IntentParser        (LLM)              │
                 │   ├─ Orchestrator loop   (code)             │
                 │   ├─ RouteScorer         (code, deterministic)│
                 │   └─ ResponseBuilder     (code + LLM rationale)│
                 └───────────────┬─────────────────────────────┘
                                 │ MCP tool calls
                 ┌───────────────▼─────────────────────────────┐
                 │  AgentCore Gateway                          │
                 │   exposes HERE endpoints as MCP tools:      │
                 │   • here_route(origin, dest, via[], opts)   │
                 │   • here_landuse(bbox)  (or POI proximity)  │
                 └───────────────┬─────────────────────────────┘
                                 │ HTTPS (key from AgentCore Identity)
                 ┌───────────────▼─────────────────────────────┐
                 │  HERE Routing API v8 + map/POI data         │
                 └─────────────────────────────────────────────┘
```

### Why an agent and not a single API call

The objective is fuzzy and multi-objective, and HERE has no parameter for "fun" or
"scenic". The agent earns its place by (1) interpreting language into weights,
(2) running a score-then-reshape loop HERE cannot perform itself, and (3) explaining
its choice. The geometry math is deterministic code; the LLM handles only intent and
narration.

### Runtime and framework

- **AgentCore Runtime** hosts the container. Scaffold with the AgentCore CLI
  (`@aws/agentcore`) starter toolkit for local hot-reload dev and deploy.
- **Framework:** Strands Agents (best toolkit support). LangGraph is an acceptable
  alternative — the reshape loop maps cleanly to a graph with a conditional edge back
  to the generation node.
- **Model:** any Bedrock model for IntentParser and rationale (e.g. Claude Sonnet).
  The model is never on the geometry path.

### HERE v8 constraint that shapes the loop

HERE returns alternative routes **only when there are no `via` waypoints**. This
forces two distinct request modes, which the Orchestrator must treat differently:

- **Generation pass** (no via): request `alternatives=6` to obtain a spread of up to
  6 candidates in a single call.
- **Reshaping pass** (with via): alternatives are unavailable, so each via-injected
  re-route yields exactly **one** candidate.

## Components and Interfaces

| Component | Type | Responsibility | Requirements |
|---|---|---|---|
| IntentParser | LLM call | free text → `Intent` + weight vector | R1 |
| Orchestrator | code | runs generate→score→reshape loop | R2, R4 |
| RouteScorer | pure code | deterministic geometric + land-use scoring | R3, R6 |
| ResponseBuilder | code + LLM | assembles output contract; LLM writes rationale only | R5 |
| HereClient | code | thin wrapper over Gateway MCP tools | R2, R9 |

### HERE integration via Gateway

HERE is wrapped as MCP tools by AgentCore Gateway (OpenAPI target). The API key is
stored in AgentCore Identity and injected at call time — never in code, config, or
logs (R9).

**Tool: `here_route`** maps to `GET https://router.hereapi.com/v8/routes`.
- Generation pass: `alternatives=6`, no via.
- Reshaping pass: one or more `via` parameters, single route returned.
- Always request `return=polyline,summary,actions` and
  `spans=streetAttributes,names,length` (spans require `return=polyline`).
- Geometry is HERE Flexible Polyline; decode with the official decoder library.
- A 10-second timeout applies per call (R2.3, R4.6).

**Tool: `here_landuse`** supplies nature data for scenic scoring. Two tiers:
- **Tier A (recommended first):** POI/Browse proximity — query parks, forest, water
  near sampled points; score by density and closeness.
- **Tier B (later):** land-use / map tile attributes for area classification.
- A 5-second timeout applies per call. On timeout or unavailability, the
  nature-proximity metric falls back to the neutral 0.5 (R3.4); the reshaping loop is
  not aborted by a land-use failure.

### Interface sketch

```python
@dataclass
class Weights:
    curvature: float; elevation: float; nature: float; street_quality: float
    # invariant: all >= 0 and sum == 1.0

@dataclass
class Intent:
    kind: Literal["scenic", "fun", "blend"]
    weights: Weights
    assumed_default: bool          # True when blend default applied (R1.2)

@dataclass
class Candidate:
    polyline: str                  # HERE flexible polyline, untouched
    points: list[tuple[float, float]]
    summary: RouteSummary
    spans: list[Span]
    actions: list[Action]

@dataclass
class ScoredCandidate:
    candidate: Candidate
    scores: dict[str, float]       # per-axis + total
    degraded: list[str]            # axes that used neutral fallback

class RouteScorer:                  # pure, deterministic (R6)
    def score(self, c: Candidate, w: Weights) -> ScoredCandidate: ...

class HereClient:
    def route(self, origin, dest, via=None, alternatives=0) -> list[Candidate]: ...
    def landuse(self, bbox) -> LandUse: ...
```

## Data Models

### Default weight presets

These are the baseline weights per intent **before** any sporty adjustment. The
`fun` preset is deliberately set so that nature and street_quality are each ≥ 0.15,
which guarantees the R7.1 sporty adjustment (equal −0.15 from each) can never drive a
component negative.

| Intent | curvature | elevation | nature | street_quality |
|---|---|---|---|---|
| `fun`    | 0.40 | 0.30 | 0.15 | 0.15 |
| `scenic` | 0.10 | 0.10 | 0.50 | 0.30 |
| `blend`  | 0.25 | 0.25 | 0.25 | 0.25 |

Sporty + `fun` adjustment (R7.1): curvature → 0.55, elevation → 0.45, nature → 0.00,
street_quality → 0.00 (each of nature and street_quality reduced by exactly 0.15,
equal split). Sum remains 1.0.

### Output contract

```json
{
  "route": {
    "polyline": "<HERE flexible polyline, unmodified>",
    "waypoints": [
      {"lat": 0, "lng": 0, "type": "origin"},
      {"lat": 0, "lng": 0, "type": "via"},
      {"lat": 0, "lng": 0, "type": "destination"}
    ],
    "summary": {"distance_m": 0, "duration_s": 0}
  },
  "shaping": {
    "intent": "fun",
    "assumed_default": false,
    "weights": {"curvature": 0.55, "elevation": 0.45, "nature": 0.0, "street_quality": 0.0},
    "scores": {"curvature": 0.82, "elevation": 0.6, "nature": 0.5, "street_quality": 0.7, "total": 0.71},
    "iterations": 1,
    "degraded": ["nature"],
    "rationale": "Routed via the ridge road for sustained switchbacks; ~12% longer than fastest."
  },
  "instructions": [
    {"action": "turn", "direction": "left", "road": "B500", "offset_m": 1840}
  ],
  "partial_response_blocked": false
}
```

`instructions` derive from HERE section `actions`. `rationale` is the only
LLM-authored field. `partial_response_blocked` is `true` only in the error case of
R5.4 (a required HERE field was absent and no partial object is returned);
in that case the body is an error response, not the object above.

### Scoring model (deterministic — RouteScorer)

All metrics normalized to [0,1]; final score = dot product of weights and metrics.

- **Curvature (fun):** decode polyline → ordered points; sum absolute bearing deltas
  over consecutive triples; divide by route km → `deg_per_km`; normalize as
  `min(deg_per_km / CURV_REF, 1.0)`. Straight motorway ≈ 0; mountain pass ≈ 1.
- **Elevation (fun):** sample elevation along the polyline; sum absolute deltas →
  `m_per_km`; normalize against `ELEV_REF`. Neutral 0.5 if no source (R3.3).
- **Nature proximity (scenic):** sample polyline every `SAMPLE_SPACING_M` (~250 m);
  score nearness to parks/water/forest; route metric = mean of samples. Neutral 0.5
  if no source (R3.4).
- **Street quality (scenic):** from `streetAttributes` spans, penalize
  controlledAccess/motorway/tunnel length fraction. Start heuristic:
  `1 - motorway_length_fraction`.

### Reshaping loop (Orchestrator)

Reflects R4.1 (always inject 1–3 highest-scoring areas, regardless of absolute
score) and the single-candidate nature of reshaping passes.

```
parse intent → weights
candidates = here_route(O, D, alternatives=6)         # generation pass → up to 6
best = argmax(score(c) for c in candidates)
iters = 0
while score(best) < THRESHOLD and iters < MAX_ITERS:
    areas = rank_areas_by_segment_score(candidates, weights)
    targets = top_n(areas, n=3)                       # ALWAYS 1..3, even if all < 0.7 (R4.1)
    if targets is empty:                              # no usable geometry at all
        break                                         # retain best, stop (R4.5-style)
    via = choose_via_points(targets, corridor=O→D, budget=DETOUR_BUDGET)
    try:
        shaped = here_route(O, D, via=via)            # reshaping pass → SINGLE candidate
    except (Timeout, HereError):                      # R4.6: abandon iteration,
        break                                         #   retain best, don't burn budget
    best = max(best, shaped, key=score)
    iters += 1
return best
```

`rank_areas_by_segment_score` is a "best available" selector, not a filter: it
returns the highest-scoring areas near the corridor whether or not they clear 0.7
(R4.1). `DETOUR_BUDGET` (default max +40% distance vs. fastest) keeps reshaped routes
sane; it is an implementation-level design constraint, not a requirement — exposed as
a tunable but not part of the requirements contract.

### Configuration / tunables

`CURV_REF`, `ELEV_REF`, `SCORE_THRESHOLD` (default 0.6), `MAX_ITERS` (default 2),
`DETOUR_BUDGET` (default +40%), `SAMPLE_SPACING_M` (default 250), `here_route`
timeout (10 s), `here_landuse` timeout (5 s), and the default weight presets above.

## Correctness Properties

These are invariants the implementation must uphold; they trace directly to
requirements and are the basis for the test strategy.

### Property 1: Weight Normalization (R1, R7)

**Validates: Requirements 1.1, 7.1**

Every weight vector emitted by IntentParser or produced by the sporty adjustment has
four non-negative components summing to 1.0 (within floating-point tolerance). The
sporty adjustment never produces a negative component, guaranteed by the `fun` preset
having nature, street_quality ≥ 0.15.

### Property 2: Scoring Determinism (R6.2)

**Validates: Requirements 6.1, 6.2**

Curvature and street_quality are pure functions of the decoded polyline (and spans)
and are bit-for-bit reproducible. Elevation and nature are deterministic given the
same external data; absent or inconsistent external data deterministically yields the
neutral 0.5 fallback (R3.3, R3.4).

### Property 3: Best-Retained Monotonicity (R4.3)

**Validates: Requirements 4.3**

The retained best candidate's score is non-decreasing across passes — a reshaping
pass can only replace the best if it scores strictly higher.

### Property 4: Budget Safety (R4.2, R4.6)

**Validates: Requirements 4.2, 4.6**

The loop performs at most MAX_ITERS reshaping passes. A failed or empty reshaping
pass does not consume budget and does not discard the retained best.

### Property 5: Polyline Pass-Through (R5.2)

**Validates: Requirements 5.2**

The polyline in the response is byte-identical to the one HERE returned for the
selected candidate.

### Property 6: Statelessness (R11)

**Validates: Requirements 11.1, 11.2**

Identical input fields produce identical responses regardless of intervening
requests; no per-request state is read or written between calls.

### Property 7: No Key Leakage (R9)

**Validates: Requirements 9.1, 9.2**

The HERE API key never appears in source code, config files, container images, logs,
traces, error messages, or response bodies.

## Error Handling

| Condition | Behavior | Req |
|---|---|---|
| Empty/whitespace intent text | Reject before generation with an error response asking for a qualitative description | R1.3 |
| HERE route call errors or exceeds 10 s on generation pass | Return error response ("route retrieval failed"); never fabricate or partially return | R2.3 |
| Elevation source unavailable | Set elevation metric to 0.5, record `nature`/`elevation` in `degraded`, note in rationale | R3.3 |
| Land-use source unavailable or exceeds 5 s | Set nature metric to 0.5, record in `degraded`, note in rationale; do not abort loop | R3.4 |
| HERE call errors or exceeds 10 s during reshaping | Abandon iteration, retain best so far, proceed to output without consuming remaining budget | R4.6 |
| No usable areas to inject | Break loop, proceed with retained best | R4.1/4.5 |
| Required HERE field absent when building response | Return error response naming the absent field; set `partial_response_blocked=true`; never return partial object | R5.4 |
| Failure before intent classification | Still emit trace with determined fields, absent fields null | R10.2 |

All error responses are structured (not free text) and never include the API key
(R9.2).

## Testing Strategy

- **Unit — scoring (R3, R6):** golden tests for curvature (straight line ≈ 0,
  synthetic zigzag high) and a determinism test asserting identical inputs →
  bit-identical curvature/street_quality across repeated calls. Elevation/nature
  determinism tested with fixed mock external data, plus fallback-to-0.5 tests.
- **Unit — weights (R1, R7):** property test that every emitted/adjusted weight
  vector sums to 1.0 and is non-negative; explicit test that sporty+fun yields
  (0.55, 0.45, 0.0, 0.0).
- **Unit — polyline pass-through (R5.2):** assert response polyline equals HERE input
  byte-for-byte.
- **Integration — loop (R4):** mocked HereClient returning low-scoring candidates to
  force reshaping; assert ≤ MAX_ITERS passes, best-retained monotonicity, early stop
  on threshold, and that a mid-loop HERE error abandons the iteration without burning
  budget (R4.6).
- **Integration — generation modes:** assert generation pass requests
  `alternatives=6` with no via, and reshaping pass sends via and consumes a single
  candidate.
- **Contract — output (R5):** schema-validate the response object, including
  `assumed_default`, `degraded`, and `partial_response_blocked`.
- **Security (R9):** scan source/config/build artifacts and captured logs/traces for
  the key value; assert absence.
- **Statelessness (R11):** issue identical requests interleaved with others; assert
  identical responses.
- **Latency (R8):** measure single-pass < 10 s and full-reshape < 25 s against mocked
  HERE latencies; tune budgets if exceeded.
- **Scenario — end-to-end:** "scenic", "fun", blended, ambiguous (blend default
  applied), empty (rejected), and sporty profile — each returns a valid,
  sensibly-scored contract.

## Future Extensions (non-breaking)

- AgentCore **Memory** for per-driver preference recall (R11 leaves room — would be
  additive, not a change to per-request processing).
- Richer scenic data (Tier B land use).
- Frontend consuming the contract (HERE Maps JS decodes the flexible polyline).
