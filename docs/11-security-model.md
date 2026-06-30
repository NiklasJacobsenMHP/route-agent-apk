# Security Model — AAOS Route Navigator APK

## Overview

The APK's security posture is straightforward: it's a thin presentation layer that holds no secrets locally and delegates all sensitive operations to the cloud agent. This document covers API key management, transport security, WebView hardening, and data handling.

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

The frontend confirms this pattern:

```javascript
// frontend/src/customer/autosuggest.js — header comment
// The browser never holds a HERE API key. Autosuggest requests are posted to the
// same agent invocation endpoint as routing; the backend performs the upstream
// HERE call with the server-side key.
```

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

OSM tiles load over HTTPS. If switching to a commercial tile provider, ensure their endpoints support HTTPS and consider certificate pinning for that domain as well.

## WebView Hardening

### Content Loading

The WebView loads only local assets — no remote HTML:

```kotlin
webView.loadUrl("file:///android_asset/web/index.html")
```

### JavaScript Interface Exposure

If a JavaScript bridge is used, minimize the attack surface:

```kotlin
// Only expose read-only methods
class AAOSBridge {
    @JavascriptInterface
    fun getVehicleType(): String { ... }  // No setters, no write operations
}
```

### Restrictions

```kotlin
webView.settings.apply {
    allowFileAccess = true            // Required: load from assets/
    allowContentAccess = false        // Deny content:// access
    allowFileAccessFromFileURLs = false  // Prevent file:// XSS
    allowUniversalAccessFromFileURLs = false
}
```

### Mixed Content

```kotlin
webView.settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
```

## Data Handling

### No Persistent Storage

The app stores nothing:
- No SharedPreferences for user data
- No local database
- No file-system writes
- No cookies (WebView `CookieManager` not configured)

State lives in JS closures and is lost on activity recreation.

### No PII Collection

The app does not collect or transmit personally identifiable information beyond:
- GPS coordinates (transient, used only for routing, not stored)
- Text input (sent to the agent for intent parsing, not logged client-side)

### Agent-Side Data

The agent is also stateless — it logs requests for operational monitoring but does not persist user data between requests. The HERE API calls contain coordinates only (no user identifiers).

## Input Validation

### Client-Side

```javascript
// MainControls validates before submission
if (!destination) {
  toGroup.input.focus();
  return;  // Prevent empty submission
}
```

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
| Man-in-the-middle on API calls | HTTPS + certificate pinning |
| API key exposure | Key never leaves server; Cognito auth for APK |
| WebView code injection | Load only local assets; no `evaluateJavascript` with user input |
| Malicious tile server | HTTPS tiles; optional pinning |
| Replay attacks | Cognito tokens have short expiry; SigV4 includes timestamp |
| Device compromise | No secrets stored locally; tokens in Android Keystore |
| Agent DoS | API Gateway rate limiting; per-device throttling |

## Permissions Justification

| Permission | Purpose | Risk Level |
|-----------|---------|-----------|
| `INTERNET` | API calls + map tiles | Required |
| `ACCESS_FINE_LOCATION` | Pre-fill origin, bias autocomplete | Optional (graceful fallback) |
| `ACCESS_COARSE_LOCATION` | Fallback location for autocomplete bias | Optional |

No dangerous permissions beyond location. No camera, microphone (voice input uses WebView's built-in speech, which handles its own permissions), contacts, or storage access.

## Cross-References

- Network layer: [04-networking-layer.md](04-networking-layer.md)
- AAOS integration (WebView config): [07-aaos-integration.md](07-aaos-integration.md)
- Agent architecture: [10-cloud-agent-interface.md](10-cloud-agent-interface.md)
