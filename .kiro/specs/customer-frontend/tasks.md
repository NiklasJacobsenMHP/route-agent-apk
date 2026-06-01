# Implementation Plan: Customer Frontend

## Overview

Ordered plan for the premium, map-centered customer demo frontend. Consumes the routing
contract; implements no routing logic. Rendering the agent's textual replies is out of
scope this version.

## Task Dependency Graph

```json
{
  "waves": [
    {"wave": 1, "tasks": ["1.1"], "description": "AppShell layout, theme tokens, responsive regions"},
    {"wave": 2, "tasks": ["2.1"], "description": "MapView with contract rendering", "dependsOn": ["1.1"]},
    {"wave": 3, "tasks": ["3.1", "4.1"], "description": "CarSelector and MainControls (parallel)", "dependsOn": ["1.1"]},
    {"wave": 4, "tasks": ["5.1"], "description": "AgentControls", "dependsOn": ["1.1"]},
    {"wave": 5, "tasks": ["6.1"], "description": "RouteController wiring + error/empty states", "dependsOn": ["2.1", "3.1", "4.1", "5.1"]},
    {"wave": 6, "tasks": ["7.1"], "description": "Motion polish", "dependsOn": ["6.1"]},
    {"wave": 7, "tasks": ["8.1"], "description": "Component and responsive tests", "dependsOn": ["6.1"]}
  ]
}
```

## Tasks

### Phase 1 — Shell & Theme

- [x] 1.1 Build `AppShell`: map-primary region with options panel to the right and a controls dock adjacent to the map; define the premium theme tokens (deep near-black base, single warm metallic accent, off-white text) as CSS variables including a single configurable breakpoint token for the responsive threshold; enforce side-by-side layout above the breakpoint and stacked layout (map → controls → options) below it. Distinctive display + body type pairing (no generic system/Inter/Roboto). No browser storage.
  - _Requirements: R1.1, R1.3, R5.1, R5.2, R5.4 — Design: Architecture, Aesthetic & Motion Specification_

### Phase 2 — Map

- [x] 2.1 Implement `MapView` behind a thin map-library adapter: decode the polyline assuming HERE flexible polyline format, draw the route, render origin/destination/via markers distinctly, fit viewport to route bounds. Render strictly from the contract; never recompute geometry. If the polyline cannot be decoded as HERE flexible polyline format, discard the payload, display a non-technical empty state consistent with R6.3, and log the format error for developer inspection; do not attempt alternative formats.
  - _Requirements: R1.2, R6.1, R6.2 — Design: Components and Interfaces / MapView, Correctness Properties / Property 1_

### Phase 3 — Selector & Main Controls

- [x] 3.1 Implement `CarSelector`: two side-by-side cards (non-sporty, sporty) with rotoscoped placeholder/emoji images; highlight the selected card; exactly one selected at all times with a default on load; during selection transitions, remove the outgoing card's highlight before or atomically with applying the incoming card's highlight (never two highlighted simultaneously); selection sets the active `vehicle.type`. Replaces the old profile selector.
  - _Requirements: R2.1, R2.2, R2.3, R2.4 — Design: Components and Interfaces / CarSelector, Correctness Properties / Property 2_

- [x] 4.1 Implement `MainControls`: from input (defaults to detected/supplied origin), to input, add/remove stopover inputs (ordered), and a submit that assembles `{origin, destination, stopovers[], vehicle}`. Clean, uncluttered layout with clear add/remove affordances.
  - _Requirements: R3.1, R3.2, R3.3, R3.4 — Design: Components and Interfaces / MainControls_

### Phase 4 — Agent Controls

- [x] 5.1 Implement `AgentControls`: mic button, text box, suggested-prompt buttons. Suggested prompts populate the text box without auto-submitting. Voice capture and text input are mutually exclusive modes: activating the mic while text is present pauses text input and retains the text; typing while voice is active cancels capture and places the transcript into the text box as editable text; a voice capture completion event is ignored if text input mode is already active. When capture is unavailable, disable the mic with a clear visual state while keeping text input functional. Text submit emits a conversation turn to the conversational-routing layer. Render the agent's clarifying *questions* in a minimal reply surface that is only visible after the driver submits at least one conversation turn; the surface is hidden before any input and resets to hidden on session reset. The agent's non-question prose need not be rendered.
  - _Requirements: R4.1, R4.2, R4.3, R4.4, R4.5, R4.6 — Design: Components and Interfaces / AgentControls, Correctness Properties / Properties 3, 4_

### Phase 5 — Controller & States

- [x] 6.1 Implement `RouteController`: single owner of request issuance for both the structured (MainControls) and conversational (AgentControls) paths; hold the returned contract and feed `MapView`; show a calm non-technical empty/error state on failure with controls still usable; display route summary in driver-facing units, hiding internal scoring fields.
  - _Requirements: R3.3, R4.4, R6.3, R6.4 — Design: Components and Interfaces / RouteController, Correctness Properties / Property 5_

### Phase 6 — Motion

- [x] 7.1 Add the high-impact motion moments: eased route-draw reveal, viewport easing to bounds, subtle position-indicator pulse, tactile car-card selection transition. Ensure motion never delays interaction or clutters the map.
  - _Requirements: R5.3 — Design: Aesthetic & Motion Specification_

### Phase 7 — Verification

- [x] 8.1 Component and responsive tests: CarSelector single-selection (never two highlighted simultaneously) and default; MainControls stopover add/remove and request assembly; AgentControls suggested-prompt fill (no auto-submit), mutual exclusivity of voice/text modes, mic fallback, and reply surface visibility rules; MapView renders a known contract with correct markers and no geometry recompute, and shows empty state on invalid polyline format; regions stack at mobile width with all controls reachable and side-by-side is enforced above breakpoint; assert no localStorage/sessionStorage; assert no internal scoring fields rendered.
  - _Requirements: R1.1, R2.3, R2.4, R3.2, R4.2, R4.3, R4.5, R6.1, R6.4 — Design: Correctness Properties_

## Notes

- **Map-forward restraint is the aesthetic rule:** the options panel and controls are
  quiet secondary content; nothing competes with the map (Task 1.1, 7.1).
- **Render only from the contract:** MapView never recomputes geometry (Task 2.1); the
  frontend trusts the agent's polyline.
- **Two input paths, one controller:** structured controls and conversational input both
  flow through `RouteController` (Task 6.1), so route rendering is identical regardless of
  how the request was made.
- **No browser storage** anywhere; all state in-memory (Task 1.1).
