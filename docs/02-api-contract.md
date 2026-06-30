# API Contract — AAOS Route Navigator APK

## Overview

The APK communicates with the AWS-hosted Route Shaping Agent through a single HTTPS endpoint. All operations are POST requests with JSON bodies. Responses may arrive as plain JSON or Server-Sent Events (SSE).

## Endpoint

```
POST {AGENT_ENDPOINT}
Content-Type: application/json
```

The endpoint URL is configured at build time. In the current web frontend:

```javascript
// frontend/src/agent.js
const AGENT_ENDPOINT = import.meta.env.VITE_AGENT_ENDPOINT || '/api/invoke';
```

For the AAOS APK, this resolves to the deployed AgentCore Runtime URL:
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
| `route.polyline` | Decoded via `@here/flexpolyline` and rendered on MapLibre |
| `route.waypoints` | Rendered as distinct markers (origin, destination, via) |
| `route.summary` | Displayed as formatted distance and duration |
| `shaping.rationale` | Shown in the reasoning box below the input |
| `shaping.intent` | May be used to style route color or UI hints |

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

The agent returns responses as SSE (`text/event-stream`). The APK must handle both formats:

```javascript
// frontend/src/agent.js — SSE parsing logic
async function parseSSEResponse(response) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let lastData = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      if (line.startsWith('data: ')) {
        lastData = line.slice(6);
      }
    }
  }
  // Handle double-encoded JSON
  let parsed = JSON.parse(lastData);
  if (typeof parsed === 'string') parsed = JSON.parse(parsed);
  return parsed;
}
```

## Cross-References

- System architecture: [01-system-architecture.md](01-system-architecture.md)
- Network layer implementation: [04-networking-layer.md](04-networking-layer.md)
- Frontend components consuming this contract: [03-frontend-components.md](03-frontend-components.md)
