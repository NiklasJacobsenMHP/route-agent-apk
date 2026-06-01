# Route Shaping Agent — Frontend

A lightweight local webapp for interacting with the deployed Route Shaping Agent.

## Features

- Interactive map (Leaflet + OpenStreetMap) for visualizing shaped routes
- Click-to-set origin and destination on the map
- Text input for driving intent (e.g. "make it scenic", "give me curves")
- Vehicle profile selector (standard / sporty)
- Displays the shaped route polyline on the map
- Shows scoring breakdown, rationale, and route summary

## Quick Start

```bash
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173

## Connecting to the Agent

### Option A: Local dev server (recommended for development)

Run the agent locally in another terminal:
```bash
cd ../routeagent
agentcore dev
```

The Vite proxy automatically forwards `/api/invoke` → `http://localhost:8080/invocations`.

### Option B: Deployed agent

Create a `.env.local` file:
```
VITE_AGENT_ENDPOINT=https://bedrock-agentcore.eu-west-1.amazonaws.com/runtimes/<your-runtime-arn>/invocations
```

Note: Calling the deployed agent directly from the browser requires CORS to be configured on the AgentCore endpoint, or you'll need a backend proxy.

## Tech Stack

- **Vite** — build tool and dev server
- **Leaflet** — interactive map
- **@here/flexpolyline** — decode HERE Flexible Polyline format
- **Vanilla JS** — no framework overhead for this POC
