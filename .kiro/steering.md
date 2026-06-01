# Steering

Project-wide conventions and cross-spec decisions. Kiro reads this before every spec
action, so it governs execution across all specs.

## Project conventions

- Agent framework: Strands Agents, deployed on AWS AgentCore Runtime via the AgentCore
  CLI (`@aws/agentcore`).
- Language: Python for the agent; the frontends are separate UI projects.
- Python environment: the `routeagent` project uses a local venv at
  `routeagent/.venv`. Always activate it (or invoke its interpreter directly) when
  running Python, pytest, pip, or any other Python tooling for the agent. Example:
  `source routeagent/.venv/bin/activate` or use
  `routeagent/.venv/bin/python` / `routeagent/.venv/bin/pytest` directly.
- Credentials: all API keys (HERE, weather) come exclusively from AgentCore Identity at
  runtime. Never hardcode, never put in config/env literals/container images, never log.
- Frontend storage: no `localStorage`/`sessionStorage` or any browser storage. All UI
  state is in-memory this version.
- Driver-facing language: internal terms (reshaping, weights, candidate, detour budget,
  score, threshold, polyline, iteration) must never reach a customer-facing surface.

## Spec build order

Build in this order; each layer assumes the ones above it exist.

1. `route-shaping-agent` — core routing, scoring, reshaping. Foundation for everything.
2. `vehicle-environment-awareness` — additive advisory layer (weather + thermal). Depends
   on route-shaping-agent through its ResponseBuilder.
3. `conversational-routing` — dialogue layer wrapping the agent. Depends on 1; relays
   advisories from 2 when present.
4. `customer-frontend` and `debug-view` — independent UI surfaces, buildable in parallel
   once 1–3 exist. They depend on the contracts, not on each other.

## Cross-spec dependency handling (addresses sequencing concerns)

The frontend and conversational specs reference fields from
`vehicle-environment-awareness` (advisories, telemetry). To avoid blocking on a
not-yet-built dependency during execution:

- **If building strictly in the order above:** no action needed; dependencies are
  satisfied as you go.
- **If building a downstream spec before `vehicle-environment-awareness` exists:** treat
  the advisory-related tasks as optional/deferred. Specifically:
  - conversational-routing Task 4.1 / R5.3 (advisory relay): if no advisories field is
    present in the contract yet, skip relay and proceed — do not block on it.
  - customer-frontend and debug-view: the advisory/telemetry UI is additive; render it
    only when the contract carries those fields. Absence is a valid state, not an error.
- In all cases, a missing advisory capability degrades to "no advisory shown," never to a
  routing failure. This mirrors the fail-safe rule already in
  vehicle-environment-awareness (any check failure → valid route, `*_checked=false`).

## Resolved decision: advisory gating (addresses fun-gating concern)

Weather and thermal checks run **only for fun-oriented routes** by design (a fun route is
where cold tires or rain actually change the risk calculus). This is intentional, not an
oversight.

- Keep this gating as specified (vehicle-environment-awareness R1.3, R2.4) unless the
  product decision changes.
- If you later want weather warnings on *any* route, the change is localized: relax the
  `is_fun_oriented` gate for the weather check only (vehicle-environment-awareness R1.3 and
  the `AdvisoryStage` gate). Thermal warnings should remain fun-gated — a cold engine only
  matters when spirited driving is intended.

## Resolved decision: agent replies in the customer frontend (addresses reply-rendering concern)

The customer frontend renders the agent's clarifying **questions** (the single
plain-language detour follow-up) in a minimal reply surface, so a conversation that needs
one follow-up can complete. It does **not** render the agent's non-question prose
(rationale, narration) this version. See customer-frontend R4.5. This resolves the prior
tension between "don't render replies" and "the follow-up question must reach the user":
questions are rendered, prose is not.
