# API Contract — AAOS Route Navigator APK

## Overview

The APK communicates with the AWS-hosted Route Shaping Agent through a single HTTPS endpoint. All operations are POST requests with JSON bodies. Responses may arrive as plain JSON or Server-Sent Events (SSE).

## Endpoint

```
POST {AGENT_ENDPOINT}
Content-Type: application/json
```

The endpoint URL is configured at build time as a `BuildConfig` field and injected via Hilt:

```kotlin
// android/app/build.gradle.kts
buildConfigField(
    "String",
    "AGENT_ENDPOINT_URL",
    "\"https://api.routenavigator.example.com/agent\""
)

// android/app/src/main/kotlin/.../di/AppModule.kt
@Provides @Singleton @Named("agentEndpoint")
fun provideAgentEndpointUrl(): String = BuildConfig.AGENT_ENDPOINT_URL
```

For production this resolves to the deployed AgentCore Runtime URL (fronted by an API Gateway), e.g.:
```
https://bedrock-agentcore.eu-west-1.amazonaws.com/runtimes/{runtime-arn}/invocations
```

## Route Request

### Request Payload

```json
{
  "prompt": "make it scenic",
  "origin": "48.1351,11.5820",
  "destination": "47.3769,8.5417",
  "vehicle": { "type": "sporty" }
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `prompt` | string | Yes | Free-text driving intent |
| `origin` | string | Yes | Origin as `"lat,lng"` |
| `destination` | string | Yes | Destination as `"lat,lng"` |
| `vehicle` | object | No | Vehicle profile; `type` is `"sporty"` or `"non-sporty"` |

### Success Response

```json
{
  "route": {
    "polyline": "BFoz5JA7e5ZAA...",
    "waypoints": [
      { "lat": 48.1351, "lng": 11.582, "type": "origin" },
      { "lat": 47.3769, "lng": 8.5417, "type": "destination" }
    ],
    "summary": {
      "distance_m": 312400,
      "duration_s": 11520
    }
  },
  "shaping": {
    "intent": "scenic",
    "assumed_default": false,
    "weights": { "curvature": 0.1, "elevation": 0.1, "nature": 0.5, "street_quality": 0.3 },
    "scores": { "curvature": 0.42, "elevation": 0.61, "nature": 0.78, "street_quality": 0.85, "total": 0.72 },
    "iterations": 1,
    "degraded": [],
    "rationale": "I've found you a route through some beautiful countryside with plenty of green views along the way."
  },
  "instructions": [
    { "action": "depart", "direction": null, "road": null, "offset_m": 0 },
    { "action": "turn", "direction": "right", "road": "B2", "offset_m": 1200 }
  ],
  "partial_response_blocked": false
}
```

### Key Response Fields for the APK

| Field | Usage in APK |
|-------|-------------|
| `route.polyline` | Decoded by the in-app `FlexPolylineDecoder` and rendered on MapLibre Native |
| `route.waypoints` | Rendered as distinct markers (origin, destination, via) |
| `route.summary` | Displayed as formatted distance and duration |
| `shaping.rationale` | Shown in the `RationaleCard` below the input |
| `shaping.intent` | Available on `ShapingData`; may drive UI hints |
| `instructions` | Converted to Car App Library `Step`/`Maneuver` for the instrument cluster |

The Kotlin `ShapingData` model deserializes only `intent`, `assumed_default`, and `rationale`. The agent still emits `shaping.scores` and `shaping.weights`, but the client never models them — `provideJson()` sets `ignoreUnknownKeys = true`, so those internal fields are silently dropped on the client and never reach the UI.

### Error Responses

```json
{ "error": "empty_intent", "message": "A qualitative intent description is required." }
{ "error": "route_retrieval_failed", "message": "HERE route call returned HTTP 400" }
{ "error": "missing_coordinates", "message": "Both 'origin' and 'destination' are required." }
```

## Place Autocomplete Request

### Request Payload

```json
{
  "op": "autosuggest",
  "q": "Munich air",
  "at": "48.13,11.58",
  "limit": 5
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `op` | string | Yes | Must be `"autosuggest"` |
| `q` | string | Yes | Partial query text |
| `at` | string | No | Geographic bias as `"lat,lng"` |
| `limit` | number | No | Max results (default 5) |

### Response

```json
{
  "items": [
    {
      "id": "here:pds:place:276u33dc",
      "title": "Munich Airport",
      "address": "Nordallee 25, 85356 Munich",
      "position": { "lat": 48.3537, "lng": 11.7750 }
    }
  ]
}
```

## Response Format Handling

The agent may return responses as plain JSON (`application/json`) or as Server-Sent Events (`text/event-stream`). The APK detects the format from the `Content-Type` header and parses accordingly in `SSEParser`:

```kotlin
// android/app/src/main/kotlin/.../data/api/SSEParser.kt
fun parse(rawText: String, contentType: String, json: Json): RouteResponse {
    val rawJson = when {
        contentType.contains("text/event-stream") -> extractLastSSEData(rawText)
        contentType.contains("application/json") -> rawText
        else -> tryExtractJson(rawText)
    }

    // Handle double-encoded JSON: the first decode may yield a JSON string
    var parsed: JsonElement = json.decodeFromString(JsonElement.serializer(), rawJson)
    if (parsed is JsonPrimitive && parsed.isString) {
        parsed = json.decodeFromString(JsonElement.serializer(), parsed.jsonPrimitive.content)
    }
    return json.decodeFromJsonElement(RouteResponse.serializer(), parsed)
}
```

For SSE streams the parser keeps the last `data:` line (the final complete response). The same double-decode handling applies to the autosuggest response via `parseAutosuggest`.

## Cross-References

- System architecture: [01-system-architecture.md](01-system-architecture.md)
- Network layer implementation: [04-networking-layer.md](04-networking-layer.md)
- Frontend components consuming this contract: [03-frontend-components.md](03-frontend-components.md)
