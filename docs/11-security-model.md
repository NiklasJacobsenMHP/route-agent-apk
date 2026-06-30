# Security Model — AAOS Route Navigator APK

## Overview

The APK's security posture is straightforward: it's a thin presentation layer that holds no secrets locally and delegates all sensitive operations to the cloud agent. This document covers API key management, transport security, app hardening, and data handling.

## API Key Architecture

### HERE API Key — Server-Side Only

The HERE Maps API key never reaches the client. It's managed by AWS Bedrock AgentCore Identity:

```python
# routeagent/src/main.py
async def _get_here_api_key() -> str | None:
    from bedrock_agentcore.services.identity import IdentityClient
    identity_client = IdentityClient(region=region)
    wat_response = identity_client.get_workload_access_token(workload_name="routeagent")
    return await identity_client.get_api_key(
        provider_name="here-api-key",
        agent_identity_token=agent_token,
    )
```

The APK never holds a HERE API key. Autosuggest requests are POSTed to the same agent invocation endpoint as routing (`{op: "autosuggest"}`); the backend performs the upstream HERE call with the server-side key. The native `AgentApiService`/`PlaceRepository` only ever send the partial query text and an optional location bias.

### Agent Endpoint Authentication

The APK must authenticate to the API Gateway / AgentCore endpoint. Options:

1. **Cognito JWT** — The APK obtains tokens via Cognito and attaches them as Bearer tokens.
2. **API Key** — A static API key stored in Android Keystore (less secure, simpler).
3. **IAM SigV4** — Sign requests using temporary AWS credentials (most secure, complex).

**Recommendation**: Cognito with a device-bound refresh token stored in Android Keystore. The token is obtained once (at first launch or login) and refreshed silently.

## Transport Security

### HTTPS Only

All communication uses HTTPS. Cleartext traffic is explicitly disabled:

```xml
<!-- AndroidManifest.xml -->
<application android:usesCleartextTraffic="false">
```

Network security config enforces certificate pinning for the API endpoint:

```xml
<!-- res/xml/network_security_config.xml -->
<network-security-config>
    <domain-config cleartextTrafficPermitted="false">
        <domain includeSubdomains="true">bedrock-agentcore.eu-west-1.amazonaws.com</domain>
        <pin-set>
            <pin digest="SHA-256">base64-encoded-pin</pin>
        </pin-set>
    </domain-config>
</network-security-config>
```

### Map Tile Traffic

MapLibre style/tiles load over HTTPS. If switching to a commercial tile/style provider, ensure their endpoints support HTTPS and consider certificate pinning for that domain as well.

## App Hardening

This is a native Compose app — there is no WebView, so the WebView-specific attack surface (JavaScript bridges, `file://` XSS, mixed content, `evaluateJavascript`) does not apply.

### Content & Code

- UI is native Kotlin/Compose; no remote HTML or dynamic code loading.
- Responses are parsed with kotlinx-serialization configured to `ignoreUnknownKeys`, so unexpected server fields are dropped rather than acted upon.
- The agent endpoint is a compile-time `BuildConfig` constant; there is no user-controllable endpoint.

### Recommended Network Hardening

- Add an OkHttp `CertificatePinner` for the API domain.
- Add a `network_security_config.xml` (`cleartextTrafficPermitted="false"`) and reference it from the manifest.

## Data Handling

### No Persistent Storage

The app stores nothing:
- No SharedPreferences for user data
- No local database (Room) or DataStore
- No file-system writes
- No cookies

State lives in the `RouteViewModel` (in-memory `StateFlow`) and is lost on process death / activity recreation.

### No PII Collection

The app does not collect or transmit personally identifiable information beyond:
- GPS coordinates (transient, used only for routing, not stored)
- Text input (sent to the agent for intent parsing, not logged client-side)

### Agent-Side Data

The agent is also stateless — it logs requests for operational monitoring but does not persist user data between requests. The HERE API calls contain coordinates only (no user identifiers).

## Input Validation

### Client-Side

```kotlin
// MapScreen: only submit when the destination field is non-blank
if (destinationText.isNotBlank()) {
    val dest = viewModel.getDestinationForApi(destinationText)
    viewModel.onRouteRequested(dest, "route to destination")
}
```

`LocationRepository.formatForApi` formats coordinates as `"lat,lng"` with bounded precision before they leave the device.

### Agent-Side

The agent validates all inputs before processing:

```python
# routeagent/src/main.py
if not origin or not destination:
    yield json.dumps({"error": "missing_coordinates", ...})
    return

# Stopover validation
def _parse_stopovers(raw) -> list[str]:
    # Validates each entry is a valid "lat,lng" pair
    # Drops invalid entries with warnings (never crashes)
```

## Threat Model

| Threat | Mitigation |
|--------|-----------|
| Man-in-the-middle on API calls | HTTPS + (recommended) OkHttp certificate pinning |
| API key exposure | Key never leaves server; auth (Cognito/API Gateway) for APK |
| Untrusted server response | kotlinx-serialization with `ignoreUnknownKeys`; only driver-facing fields mapped |
| Malicious tile server | HTTPS tiles/style; optional pinning |
| Replay attacks | Cognito tokens have short expiry; SigV4 includes timestamp |
| Device compromise | No secrets stored locally; tokens in Android Keystore |
| Agent DoS | API Gateway rate limiting; per-device throttling |

## Permissions Justification

| Permission | Purpose | Risk Level |
|-----------|---------|-----------|
| `INTERNET` | API calls + map tiles | Required |
| `ACCESS_FINE_LOCATION` | GPS origin, bias autocomplete | Optional (graceful fallback) |
| `ACCESS_COARSE_LOCATION` | Fallback location for autocomplete bias | Optional |

No dangerous permissions beyond location. No camera, microphone, contacts, or storage access.

## Cross-References

- Network layer: [04-networking-layer.md](04-networking-layer.md)
- AAOS integration: [07-aaos-integration.md](07-aaos-integration.md)
- Agent architecture: [10-cloud-agent-interface.md](10-cloud-agent-interface.md)
