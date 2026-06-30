# System Architecture — AAOS Route Navigator APK

## Overview

The Route Navigator APK is an Android Automotive OS application that provides an in-vehicle navigation experience. The app renders a map-centric interface where the driver enters a destination (origin is the vehicle's GPS position), expresses a driving intent (scenic, fun, balanced, comfort), and receives an AI-shaped route. All intelligence runs on AWS cloud; the APK is a thin presentation layer.

## High-Level Architecture

The system follows a client-server split:

- **AAOS APK (this project)** — A **native Android app** built with Kotlin and Jetpack Compose. Maps render with the **MapLibre Native** Android SDK; networking uses OkHttp; dependency injection uses Hilt. Communicates exclusively through a single HTTPS endpoint.
- **AWS Cloud Agent** — A Python-based Bedrock AgentCore Runtime that handles intent parsing (LLM), route generation (HERE API), deterministic scoring, reshaping, and response assembly.

## Component Topology

```
┌─────────────────────────────────────────┐
│        AAOS APK (native Compose)         │
│                                          │
│  MainActivity → MapScreen (Compose)      │
│       │            ├── RouteMapView      │
│       │            │   (MapLibre Native) │
│       │            └── side panel UI     │
│  RouteViewModel (state owner, StateFlow) │
│       │                                  │
│  RouteRepository → AgentApiService       │
│       │              (OkHttp POST)       │
│  NavigationStateManager → Car App Lib    │
│       │              (instrument cluster)│
└──────────────┬───────────────────────────┘
               │ HTTPS (JSON / SSE)
               ▼
┌─────────────────────────────────────┐
│   AWS Bedrock AgentCore Runtime     │
│                                     │
│  main.py → IntentParser → LLM      │
│         → Orchestrator → HERE API   │
│         → RouteScorer (deterministic)│
│         → ResponseBuilder → LLM     │
└─────────────────────────────────────┘
```

## Data Flow

1. The vehicle's GPS position becomes the origin; the driver enters a destination (with autocomplete) and optionally selects a driving intent.
2. `RouteViewModel` asks `RouteRepository` to build a request, which `AgentApiService` POSTs to the agent endpoint.
3. The agent classifies intent, generates/scores/reshapes routes, and builds a response contract.
4. `RouteRepository` decodes the polyline and maps the contract to domain models; `MapScreen`/`RouteMapView` render the route, and `NavigationStateManager` forwards turn-by-turn data to the AAOS instrument cluster.

## Key Architectural Decisions

### Native Compose UI vs WebView

The frontend is a native Kotlin + Jetpack Compose app (it previously was a Vanilla-JS SPA in a WebView). This approach:
- Uses MapLibre Native (`org.maplibre.gl:android-sdk`) for hardware-accelerated map rendering without a WebView/WebGL dependency
- Integrates directly with AAOS platform APIs (Car App Library, FusedLocationProvider)
- Gives precise control over distraction-optimized layout, touch targets, and typography

### Single Endpoint API

All communication funnels through one endpoint (`BuildConfig.AGENT_ENDPOINT_URL`). The payload discriminates operations:
- Route requests: `{prompt, origin, destination, vehicle}`
- Place autocomplete: `{op: "autosuggest", q, at, limit}`

### Stateless Agent

The cloud agent is fully stateless per-request. No session or conversation history is maintained server-side. Each request is self-contained.

### No Local Storage

All state is in-memory, held in `RouteViewModel` via Kotlin `StateFlow`. The APK never persists to SharedPreferences, local files, or databases. Navigation state is transient and resets on process death / activity recreation.

## Cross-References

- API contract details: [02-api-contract.md](02-api-contract.md)
- Frontend component breakdown: [03-frontend-components.md](03-frontend-components.md)
- Build and packaging: [06-build-and-packaging.md](06-build-and-packaging.md)
- Network and connectivity: [04-networking-layer.md](04-networking-layer.md)
