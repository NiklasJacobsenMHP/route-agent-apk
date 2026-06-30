# Networking Layer — AAOS Route Navigator APK

## Overview

The APK's network communication is minimal by design. All intelligence resides on the AWS cloud agent; the APK only needs to reach one endpoint. Networking is implemented natively with **OkHttp** and **kotlinx-serialization**, wired through Hilt. This document covers the network architecture, authentication considerations, tile loading, and offline behavior.

## Endpoint Configuration

### Agent API Endpoint

The single API endpoint is a build-time `BuildConfig` field, provided via Hilt:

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

For production this resolves to the deployed AgentCore Runtime (typically behind an API Gateway).

### Map Tile Source

The map uses MapLibre Native with a vector style loaded at runtime:

```kotlin
// android/app/src/main/kotlin/.../ui/map/MapView.kt
private const val MAP_STYLE_URL = "https://demotiles.maplibre.org/style.json"
```

For production AAOS deployment, consider a self-hosted style/tile server or a commercial provider (e.g. MapTiler, HERE) for reliability, styling control, and offline caching.

## Request/Response Flow

### Invoking the Agent

`AgentApiService` issues an OkHttp `POST` with a serialized JSON body and routes the response body through `SSEParser` (which handles both `application/json` and `text/event-stream`):

```kotlin
// android/app/src/main/kotlin/.../data/api/AgentApiService.kt
override suspend fun requestRoute(request: RouteRequest): Result<RouteResponse> =
    withContext(Dispatchers.IO) {
        val body = json.encodeToString(request).toRequestBody(jsonMediaType)
        val httpRequest = Request.Builder()
            .url(endpointUrl)
            .post(body)
            .header("Content-Type", "application/json")
            .header("Accept", "application/json, text/event-stream")
            .build()
        val response = client.newCall(httpRequest).execute()
        // ...map errors / parse via SSEParser...
    }
```

Failures are mapped to a `RouteException` carrying a `RouteErrorType` (`NETWORK_ERROR`, `NO_ROUTE_FOUND`, `INVALID_INPUT`, `SERVER_ERROR`).

### Place Autocomplete

Autocomplete queries go through the same endpoint with `op = "autosuggest"`. The HERE API key is never exposed to the client. On any failure, `searchPlaces` returns an empty list so the dropdown simply closes:

```kotlin
override suspend fun searchPlaces(query: String, at: String?, limit: Int): Result<List<PlaceSuggestion>> =
    withContext(Dispatchers.IO) {
        val request = AutosuggestRequest(op = "autosuggest", q = query, at = at, limit = limit)
        // ...POST, then SSEParser.parseAutosuggest(...)...
    }
```

## Authentication for AAOS

The current build sends plain HTTPS POSTs with no auth header (hackathon simplification). For production, authentication should be added at the network boundary:

### Options

1. **API Gateway + Cognito/IAM** — Place an API Gateway in front of AgentCore; attach Cognito ID tokens or SigV4-signed requests.
2. **Pre-signed URLs** — Generate short-lived signed request URLs from a companion auth service.
3. **Custom Auth Header** — Obtain a JWT at launch and attach it as a `Bearer` token via an OkHttp interceptor.

### Recommendation

Use an API Gateway with Cognito User Pool tokens. Add an OkHttp `Interceptor` that attaches the `Authorization: Bearer <id-token>` header and refreshes silently; store the refresh token in the Android Keystore.

## OkHttp Client Configuration

A single `OkHttpClient` is provided as a Hilt singleton with 30 s timeouts:

```kotlin
// android/app/src/main/kotlin/.../di/AppModule.kt
OkHttpClient.Builder()
    .connectTimeout(30, TimeUnit.SECONDS)
    .readTimeout(30, TimeUnit.SECONDS)
    .writeTimeout(30, TimeUnit.SECONDS)
    .build()
```

## Timeout and Retry Strategy

The agent performs multiple external API calls (HERE routing, HERE Browse, Bedrock LLM). End-to-end latency can reach 5–15 seconds. The APK:

- Uses 30 s OkHttp timeouts, plus a `withTimeoutOrNull(30_000)` guard in `RouteViewModel`
- Shows a loading state immediately on request (`RouteUiState.Loading`)
- Does not retry automatically — `ErrorCard` offers a manual Retry
- Shows a calm, non-technical error message on failure

## Offline Behavior

The APK depends on network connectivity for all functionality (routing, autocomplete, map tiles). Offline mode:

- Map tiles/style: consider pre-caching a regional set for the map background
- Routing: not possible offline — show a clear error state
- No offline route calculation is planned for v1

## Cross-References

- API contract details: [02-api-contract.md](02-api-contract.md)
- System architecture: [01-system-architecture.md](01-system-architecture.md)
- AAOS integration specifics: [07-aaos-integration.md](07-aaos-integration.md)
