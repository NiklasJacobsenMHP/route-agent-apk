# System Architecture — AAOS Route Navigator APK

## Overview

The Route Navigator APK is an Android Automotive OS application that provides an in-vehicle navigation experience. The app renders a map-centric interface where drivers enter origin/destination, express a driving intent (scenic, fun, balanced, comfort), and receive an AI-shaped route. All intelligence runs on AWS cloud; the APK is a thin presentation layer.

## High-Level Architecture

The system follows a client-server split:

- **AAOS APK (this project)** — Android WebView-based frontend rendering a Vanilla JS SPA. Communicates exclusively through a single HTTPS endpoint.
- **AWS Cloud Agent** — A Python-based Bedrock AgentCore Runtime that handles intent parsing (LLM), route generation (HERE API), deterministic scoring, reshaping, and response assembly.

## Component Topology

```
┌─────────────────────────────────────┐
│          AAOS APK (WebView)         │
│                                     │
│  AppShell → MapView + ControlPanel  │
│       │                             │
│  RouteController (state owner)      │
│       │                             │
│  agent.js → POST /api/invoke        │
└──────────────┬──────────────────────┘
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

1. Driver sets origin/destination and optionally types a driving intent.
2. APK POSTs a JSON payload to the agent endpoint.
3. Agent classifies intent, generates/scores/reshapes routes, builds a response contract.
4. APK receives the contract (polyline, waypoints, summary, rationale) and renders it on-map.

## Key Architectural Decisions

### WebView SPA vs Native

The frontend is a Vanilla JS SPA loaded inside an Android WebView. This approach:
- Allows code reuse from the existing web frontend
- Simplifies map rendering (MapLibre GL JS works natively in WebView)
- Reduces AAOS-specific development effort

### Single Endpoint API

All communication funnels through one endpoint (`/api/invoke`). The payload discriminates operations:
- Route requests: `{prompt, origin, destination, vehicle}`
- Place autocomplete: `{op: "autosuggest", q, at, limit}`

### Stateless Agent

The cloud agent is fully stateless per-request. No session or conversation history is maintained server-side. Each request is self-contained.

### No Local Storage

All state is in-memory. The APK never persists to SharedPreferences, local files, or databases. Navigation state is transient and resets on activity recreation.

## Cross-References

- API contract details: [02-api-contract.md](02-api-contract.md)
- Frontend component breakdown: [03-frontend-components.md](03-frontend-components.md)
- Build and packaging: [06-build-and-packaging.md](06-build-and-packaging.md)
- Network and connectivity: [04-networking-layer.md](04-networking-layer.md)
