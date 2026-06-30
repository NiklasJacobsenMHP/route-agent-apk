# Cloud Agent Interface — AAOS Route Navigator APK

## Overview

The AAOS APK is a thin client that depends entirely on the AWS-hosted Route Shaping Agent for intelligence. This document describes the agent's capabilities, processing pipeline, and how the APK interacts with it. The APK never runs scoring, intent parsing, or routing logic locally.

## Agent Platform

The agent runs on **AWS Bedrock AgentCore Runtime**:

```json
{
  "name": "routeagent",
  "runtimes": [{
    "name": "routeagent",
    "entrypoint": "main.py",
    "runtimeVersion": "PYTHON_3_13",
    "networkMode": "PUBLIC",
    "protocol": "HTTP"
  }],
  "credentials": [{
    "authorizerType": "ApiKeyCredentialProvider",
    "name": "here-api-key"
  }]
}
```

The agent is stateless — no session or memory is retained between requests. Each call is fully self-contained.

## Agent Processing Pipeline

When the APK sends a route request, the agent executes:

### 1. Intent Parsing (LLM)

Classifies free-text input into one of four intents with a weight vector:

```python
# routeagent/src/intent_parser.py
class IntentParser:
    async def parse(self, text: str) -> Intent:
        # Returns: Intent(kind, weights, assumed_default)
```

Intent types and their weight emphasis:
- `scenic` — nature + street_quality (parks, views, green roads)
- `fun` — curvature + elevation (curves, hills, mountain passes)
- `comfort` — street_quality dominant (smooth highways, no turns)
- `blend` — all four equally weighted (default when no intent detected)

Weight vector (always sums to 1.0):
```python
@dataclass(frozen=True)
class Weights:
    curvature: float    # Curves and turns
    elevation: float    # Hills and elevation changes
    nature: float       # Proximity to nature/parks
    street_quality: float  # Road smoothness, speed
```

### 2. Vehicle Adjustment

If `vehicle.type == "sporty"`, the weight vector shifts toward curvature and elevation:

```
curvature +0.15, elevation +0.15, nature −0.15, street_quality −0.15
```

### 3. Route Orchestration

The orchestrator runs a generate → score → reshape loop:

```python
# routeagent/src/orchestrator.py
class Orchestrator:
    async def run(self, origin, dest, weights, intent_kind, ...) -> ScoredCandidate:
```

For scenic/fun intents, uses **active route shaping**:
1. Get a baseline fastest route
2. Discover interesting via-waypoints (scenic POIs or hill/curve areas)
3. Route through discovered waypoints
4. Score and compare against standard alternatives
5. Return the best candidate

For blend/comfort, uses standard HERE alternatives (up to 6 candidates).

### 4. Deterministic Scoring

Four axes, each normalized to [0, 1]:

```python
# routeagent/src/scorer.py
class RouteScorer:
    def score(self, candidate, weights, ...) -> ScoredCandidate:
        curvature = compute_curvature(points, length_m)     # Bearing deltas / km
        elevation = compute_elevation(elevation_data, length_m)  # Gain+loss / km
        nature = compute_nature_proximity(sample_results, length_m)  # POI distance
        street_quality = compute_street_quality(spans, length_m, intent_kind)
        total = dot_product(weights, [curvature, elevation, nature, street_quality])
```

### 5. Response Assembly (LLM Rationale)

```python
# routeagent/src/response_builder.py
class ResponseBuilder:
    async def build_with_rationale(self, scored, intent, ...) -> dict:
        # Generates a 1-2 sentence friendly explanation for the driver
```

The rationale is the only LLM-generated text in the response. It never mentions scores or technical details.

## What the APK Receives

The APK only consumes the output contract — it never sees:
- Raw HERE API responses
- Scoring internals or weight vectors
- LLM prompts or intermediate reasoning
- Candidate alternatives that weren't selected

The contract includes `shaping.scores` and `shaping.weights`, but the Android client never models them. The Kotlin `ShapingData` deserializes only `intent`, `assumed_default`, and `rationale`, and the JSON parser is configured with `ignoreUnknownKeys = true`:

```kotlin
// android/app/src/main/kotlin/.../data/api/ApiModels.kt
@Serializable
data class ShapingData(
    val intent: String,
    @SerialName("assumed_default") val assumedDefault: Boolean = false,
    val rationale: String = ""
)

// android/app/src/main/kotlin/.../di/AppModule.kt
fun provideJson(): Json = Json { ignoreUnknownKeys = true; isLenient = true }
```

So internal scores/weights are dropped on the client by construction — `RouteRepository` maps only `polyline`, `waypoints`, `summary`, `rationale`, and `instructions` into the `RouteResult` domain model the UI consumes.

## Agent Operations

### Route Request

The primary operation. APK sends intent + coordinates, receives a shaped route.

### Autosuggest

Place autocomplete proxied through the agent (keeps HERE API key server-side):

```python
# routeagent/src/main.py
async def _handle_autosuggest(payload: dict):
    # Proxies to HERE Autosuggest API with server-side key
    yield json.dumps({"items": items})
```

## Error Contract

The agent returns structured errors the APK can display gracefully:

| Error Code | Cause | APK Behavior |
|-----------|-------|-------------|
| `empty_intent` | Empty prompt string | Show "enter a driving preference" hint |
| `route_retrieval_failed` | HERE API error/timeout | Show "couldn't find a route" |
| `missing_coordinates` | No origin or destination | Form validation handles this |
| `intent_parse_failed` | LLM failure | Show generic error |

## Latency Profile

Typical end-to-end latency breakdown:
- Intent parsing (LLM): 1–3s
- HERE route request: 1–2s per call
- Active waypoint discovery: 1–3s (parallel HERE Browse calls)
- Scoring: <50ms (deterministic, CPU-only)
- Rationale generation (LLM): 1–2s

**Total**: 5–12s for scenic/fun intents, 3–7s for blend/comfort.

The APK must show a loading state immediately and keep the UI responsive during this window.

## Endpoint Availability

The AgentCore Runtime is deployed in `eu-west-1`. For AAOS vehicles in other regions:
- Add multi-region deployment if latency is critical
- Or accept cross-region latency (~100–200ms additional RTT)
- The agent is stateless so multi-region is a simple deployment copy

## Cross-References

- API contract format: [02-api-contract.md](02-api-contract.md)
- Network layer / authentication: [04-networking-layer.md](04-networking-layer.md)
- System architecture: [01-system-architecture.md](01-system-architecture.md)
