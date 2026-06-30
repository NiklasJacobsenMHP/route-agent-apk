# Networking Layer — AAOS Route Navigator APK

## Overview

The APK's network communication is minimal by design. All intelligence resides on the AWS cloud agent; the APK only needs to reach one endpoint. This document covers the network architecture, authentication considerations, tile loading, and offline behavior.

## Endpoint Configuration

### Agent API Endpoint

The single API endpoint is configured at build time:

```javascript
// frontend/src/agent.js
const AGENT_ENDPOINT = import.meta.env.VITE_AGENT_ENDPOINT || '/api/invoke';
```

For the AAOS APK build, this must resolve to the deployed AgentCore Runtime:
```
https://bedrock-agentcore.eu-west-1.amazonaws.com/runtimes/{runtime-arn}/invocations
```

### Map Tile Source

The map uses OpenStreetMap raster tiles (no API key required):

```javascript
// frontend/src/customer/mapAdapter.js
sources: {
  'osm-tiles': {
    type: 'raster',
    tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
    tileSize: 256,
  },
}
```

For the AAOS APK, consider using a self-hosted tile server or a commercial provider (Mapbox, HERE) for reliability and offline caching.

## Request/Response Flow

### Invoking the Agent

```javascript
// frontend/src/agent.js
export async function invokeAgent(payload) {
  const response = await fetch(AGENT_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
  }

  const contentType = response.headers.get('content-type') || '';

  if (contentType.includes('text/event-stream')) {
    return parseSSEResponse(response);
  }
  if (contentType.includes('application/json')) {
    return response.json();
  }
  return parseResponseText(await response.text());
}
```

### Place Autocomplete

Autocomplete queries go through the same endpoint. The HERE API key is never exposed to the client:

```javascript
// frontend/src/customer/autosuggest.js
export async function fetchPlaceSuggestions(query, bias, opts = {}) {
  const body = { op: 'autosuggest', q: query, limit: 5 };
  if (bias) body.at = `${bias.lat},${bias.lng}`;

  const response = await fetch(AGENT_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal: opts.signal,
  });

  if (!response.ok) return [];
  const data = await parsePayload(response);
  return Array.isArray(data?.items) ? data.items : [];
}
```

## Authentication for AAOS

The current web frontend relies on a Vite dev proxy or direct browser calls. For the AAOS APK, authentication must be handled differently:

### Options

1. **API Gateway + IAM Auth** — Place an API Gateway in front of AgentCore, use Cognito or IAM-based auth with tokens stored in the Android Keystore.
2. **Pre-signed URLs** — Generate short-lived pre-signed request URLs from a companion auth service.
3. **Custom Auth Header** — The APK obtains a JWT at launch and attaches it to every request.

### Recommendation

Use an API Gateway with Cognito User Pool tokens. The Android app authenticates via Cognito at launch, obtains an ID token, and passes it as a `Bearer` token in the `Authorization` header. The gateway validates the token before proxying to AgentCore.

## SSE Handling on Android WebView

Android WebView supports `fetch()` with streaming bodies on API 24+. The SSE parsing logic in `agent.js` uses `ReadableStream`:

```javascript
const reader = response.body.getReader();
const decoder = new TextDecoder();
```

This works in modern WebView (Chromium-based). Verify compatibility with the target AAOS system image.

## Timeout and Retry Strategy

The agent performs multiple external API calls (HERE routing, HERE Browse, Bedrock LLM). End-to-end latency can reach 5–15 seconds. The APK should:

- Set a fetch timeout of 30 seconds
- Show a loading state immediately on request
- Not retry automatically (the user can re-submit)
- On network failure, show a calm error message without technical details

## Offline Behavior

The APK depends on network connectivity for all functionality (routing, autocomplete, map tiles). Offline mode:

- Map tiles: Consider pre-caching a regional tile set for the map background
- Routing: Not possible offline — show a clear "No connection" state
- No offline route calculation is planned for v1

## CORS Considerations

When calling AgentCore directly from a WebView, CORS headers may not be required (WebView local assets don't have a strict origin). However, if the APK loads from a `file://` or custom scheme origin, ensure the API Gateway returns:
```
Access-Control-Allow-Origin: *
Access-Control-Allow-Headers: Content-Type, Authorization
```

## Cross-References

- API contract details: [02-api-contract.md](02-api-contract.md)
- System architecture: [01-system-architecture.md](01-system-architecture.md)
- AAOS integration specifics: [07-aaos-integration.md](07-aaos-integration.md)
