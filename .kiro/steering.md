# Steering

Project-wide conventions for the AAOS Navigation APK implementation.

## Project structure

- `routeagent/` — Python agent deployed on AWS AgentCore Runtime (NOT modified by APK tasks)
- `android/` — Native Kotlin/Compose AAOS navigation app (the build target)
- `frontend/` — Existing web frontend (reference only, not part of APK build)
- `docs/` — Architecture documentation

## Language and framework

- APK: Kotlin with Jetpack Compose, targeting Android Automotive OS
- Build system: Gradle with Kotlin DSL
- DI: Hilt
- Networking: OkHttp + kotlinx-serialization
- Map: MapLibre Native SDK for Android
- AAOS integration: AndroidX Car App Library (`androidx.car.app`)

## Agent backend (reference, not modified)

- Framework: Strands Agents on AWS Bedrock AgentCore Runtime
- Language: Python 3.13
- Deployment: `agentcore` CLI, PUBLIC networkMode, HTTP protocol
- Credentials: HERE API key from AgentCore Identity (never hardcoded)
- The APK connects to the agent through an API Gateway (plain HTTPS, no auth)

## Android Automotive OS specifics

### GPS / Location

- Use Android's native `LocationManager` with `GPS_PROVIDER`
- Do NOT use WebView geolocation or FusedLocationProvider — the AAOS platform
  injects mock GPS via the system-level mock location provider which propagates
  through `GPS_PROVIDER`
- Derive heading from consecutive GPS points (bearing is not injected)
- GPS updates arrive at ~5 Hz from the test drive UI

### Required manifest permissions

```xml
<uses-permission android:name="android.permission.INTERNET" />
<uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
<uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
<uses-permission android:name="android.permission.ACCESS_BACKGROUND_LOCATION" />
```

### Required manifest metadata and categories

```xml
<!-- AAOS navigation app identification -->
<category android:name="android.intent.category.CAR_LAUNCHER" />
<category android:name="android.intent.category.APP_MAPS" />
<meta-data android:name="distractionOptimized" android:value="true" />
<meta-data android:name="android.automotive" android:value="true" />

<!-- Hardware feature -->
<uses-feature android:name="android.hardware.type.automotive" android:required="true" />
```

### Android 15 / AAOS runtime notes

- Apps run as user 10 — permissions are granted for user 10 by boot-setup
- Use `getProperty(int, int)` not deprecated `getFloatProperty()` for CarPropertyManager
- `distractionOptimized` metadata is REQUIRED or AAOS blocks the app when driving
- Hardware acceleration must be enabled for MapLibre: `android:hardwareAccelerated="true"`
- Cleartext traffic disabled: `android:usesCleartextTraffic="false"`

### Vehicle signals (via VHAL + CarPropertyManager)

Available for instrument cluster integration:

| Signal | VHAL Property | ID | Type |
|--------|--------------|-----|------|
| Speed | PERF_VEHICLE_SPEED | 291504647 | float (m/s) |
| Gear | GEAR_SELECTION | 289408000 | int32 |
| Night mode | NIGHT_MODE | 287310855 | int32 (bool) |

Access via `CarPropertyManager` — use reflection or direct `android.car.*` import.

## API contract (APK ↔ Agent)

Single endpoint, plain HTTPS POST (API Gateway proxying to AgentCore):

### Route request
```json
{"prompt": "make it scenic", "origin": "48.13,11.58", "destination": "47.37,8.54", "vehicle": {"type": "non-sporty"}}
```

### Autosuggest request
```json
{"op": "autosuggest", "q": "Munich air", "at": "48.13,11.58", "limit": 5}
```

### Response format
Agent returns SSE (`text/event-stream`) or JSON. SSE uses `data:` lines, possibly
double-encoded (parse JSON, if result is string, parse again).

### Key response fields consumed by APK
- `route.polyline` — HERE Flexible Polyline, decode to List<LatLng>
- `route.waypoints` — origin/destination/via markers
- `route.summary.distance_m`, `route.summary.duration_s`
- `shaping.rationale` — driver-facing explanation text
- `instructions[]` — turn-by-turn for instrument cluster

### Fields stripped (never shown to driver)
- `shaping.weights`, `shaping.scores`, `shaping.degraded`

## Hackathon scope decisions

- **No auth**: API Gateway endpoint is open, no tokens needed
- **No voice input**: Only chips + destination search for interaction
- **No vehicle selector**: Hardcode `vehicle.type = "non-sporty"` always
- **No day/night switching**: Single light theme
- **No build flavors**: Single endpoint in BuildConfig
- **No testing phase**: Validate by running on emulator
- **Origin = GPS always**: No origin input field, position sent silently
- **Single destination input**: Only a destination TextField with autocomplete

## Driver-facing language rule

Internal terms must NEVER reach the UI: reshaping, weights, candidate, detour budget,
score, threshold, polyline, iteration, degraded, scoring axes. Use only: distance,
duration, route rationale text from the agent.
