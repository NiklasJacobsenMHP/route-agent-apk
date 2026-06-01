# Design Document

## Overview

The customer frontend is a minimal, premium navigation interface in the spirit of a
high-end sports-car nav system: map-forward, restrained, and tactile. It consumes the
routing contract and renders routes; it owns no routing logic. The layout centers a map
with an options panel to its right (car selector + secondary options), main from → to
controls adjacent to the map, and agent controls (mic, text box, suggested prompts) for
natural input. Rendering the agent's textual replies is out of scope this version; the
deliverable is input + map presentation.

Aesthetic direction: **refined luxury-industrial** — deep near-black canvas, a single
warm metallic accent, precise typography, generous negative space, and a few high-impact
motion moments (route draw, viewport easing, a subtle position pulse). Restraint is the
point; nothing competes with the map.

## Architecture

```
 ┌───────────────────────────────────────────────────────────┐
 │  AppShell                                                  │
 │ ┌───────────────────────────────┐  ┌─────────────────────┐ │
 │ │  MapView (primary)            │  │ OptionsPanel        │ │
 │ │   • route polyline            │  │  ┌────────┬────────┐ │ │
 │ │   • waypoint markers          │  │  │ Car A  │ Car B  │ │ │
 │ │   • position indicator        │  │  │ normal │ sporty │ │ │
 │ │   • animated draw/ease         │  │  └────────┴────────┘ │ │
 │ │                               │  │  (secondary options) │ │
 │ └───────────────────────────────┘  └─────────────────────┘ │
 │ ┌───────────────────────────────────────────────────────┐ │
 │ │  ControlsDock (adjacent to map)                        │ │
 │ │   MainControls: from → [stopover…] → to                │ │
 │ │   AgentControls: 🎤  [ text box ]  [suggested prompts] │ │
 │ └───────────────────────────────────────────────────────┘ │
 └───────────────────────────────────────────────────────────┘
```

State is local to the app (no browser storage). A single `RouteController` issues
requests to the conversational/routing layer and exposes the contract to `MapView`.

## Components and Interfaces

| Component | Responsibility | Requirements |
|---|---|---|
| AppShell | layout, responsive regions, theme tokens | R1, R5 |
| MapView | decode polyline, draw route + markers, animations | R1, R6 |
| OptionsPanel | hosts car selector and secondary options | R1, R2 |
| CarSelector | two cards, selection, active vehicle profile | R2 |
| MainControls | from/to/stopover inputs, submit | R3 |
| AgentControls | mic, text box, suggested prompts, submit | R4 |
| RouteController | issue requests, hold contract, error/empty states | R3, R4, R6 |

### MapView

Decodes the polyline assuming HERE flexible polyline format and draws it; fits viewport to
route bounds with an eased transition (R1.2, R5.3). If the polyline cannot be decoded as
HERE flexible polyline format, the payload is discarded, a non-technical empty state is
shown (consistent with R6.3), and the format error is logged for developer inspection; no
alternative formats are attempted (R1.2). Renders origin/destination/via markers
distinctly (R6.2). Optional position indicator with a subtle pulse. Renders only from the
contract; never recomputes geometry (R6.1). A map library (e.g. HERE Maps JS or MapLibre)
backs this; the choice is an implementation detail behind a thin adapter so the component
API stays stable.

### CarSelector

Two cards side by side in the options panel: non-sporty and sporty, each with a rotoscoped
vehicle image (placeholder/emoji acceptable now, R2.2). Exactly one selected at a time
(R2.4) with a default on load; selection sets the active `vehicle.type` used by
`RouteController` (R2.3). During selection transitions, the outgoing card's highlight is
removed before or atomically with applying the incoming card's highlight — at no point are
two cards highlighted simultaneously (R2.3). Replaces the old profile selector entirely.

### MainControls

From input (defaults to detected/supplied origin, R3.1), to input, and a dynamic list of
stopover inputs that can be added and removed (R3.2). Submit assembles
`{origin, destination, stopovers[], vehicle}` and hands it to `RouteController` (R3.3).
Clean, uncluttered layout with obvious add/remove affordances (R3.4).

### AgentControls

Mic button, text box, and suggested-prompt buttons. Suggested prompts populate the text
box rather than submitting (R4.2). Voice capture and text input are mutually exclusive
modes: activating the mic while text is present pauses text input and retains the text;
typing while voice is active cancels capture and places the transcript into the text box
as editable text (R4.3). When speech capture is unavailable, the mic is disabled with a
clear visual state and text input still works (R4.3). Text submit sends a conversation
turn to the conversational-routing layer (R4.4). The agent's clarifying *questions* are
rendered in a minimal reply surface that is only visible after the driver has submitted at
least one conversation turn; the surface is hidden before any input and resets to hidden
when the session resets. The agent's non-question prose (rationale/narration) need not be
rendered this version (R4.5). May sit within the controls dock or as a distinct strip
(R4.6).

### RouteController

Single owner of request issuance and contract state. Surfaces a calm, non-technical
empty/error state on failure and keeps controls usable for retry (R6.3). Exposes the route
summary in driver-facing units, hiding internal scoring fields (R6.4).

## Data Models

### Active selection / request assembly

```ts
type VehicleType = "sporty" | "non-sporty";

interface RouteRequest {
  origin?: Place;          // defaults to detected origin
  destination: Place;      // required
  stopovers: Place[];      // ordered, may be empty
  vehicle: { type: VehicleType };
  // conversational path supplies free text instead of structured fields
}
```

### Contract consumed (from routing spec — unchanged)

`route.polyline`, `route.waypoints[]` (origin/via/destination), `route.summary`
(`distance_m`, `duration_s`). Internal `shaping.scores`/weights are ignored by this
frontend (R6.4).

### Suggested prompts (seed set)

Plain, driver-facing strings, e.g. "Take me somewhere scenic", "Give me a fun drive to the
coast", "Quickest way home". These populate the text box on tap (R4.2).

## Aesthetic & Motion Specification

- **Theme:** deep near-black base, one warm metallic accent (e.g. brushed amber/bronze),
  high-contrast off-white text. CSS variables for all tokens; dark theme primary. The
  responsive breakpoint between side-by-side and stacked layouts is a single configurable
  value defined in the theme tokens (R1.1).
- **Typography:** a distinctive display face for headings/route summary paired with a
  precise, legible body face for inputs — not generic system/Inter/Roboto defaults.
- **Spacing:** generous negative space around the map; the options panel reads as quiet
  secondary content.
- **Motion (high-impact, few):** (1) route draws on with an eased stroke reveal; (2)
  viewport eases to route bounds rather than snapping; (3) subtle position-indicator pulse;
  (4) car-card selection has a tactile highlight transition. Motion must never delay
  interaction or clutter the map (R5.3).
- **No browser storage** of any kind; all UI state is in-memory.

## Correctness Properties

1. **Render fidelity (R6.1):** the drawn route is derived only from the contract polyline;
   no client-side geometry recomputation.
2. **Single selection (R2.4):** exactly one car card is selected at all times.
3. **Suggested-prompt behavior (R4.2):** tapping a suggestion fills the text box and does
   not auto-submit.
4. **Mutual exclusivity of input modes (R4.3):** voice capture and text input never
   coexist; activating one pauses/cancels the other deterministically.
5. **Graceful voice fallback (R4.3):** with speech capture unavailable, mic is visibly
   disabled and text input remains fully functional.
6. **No internals leaked (R6.4):** only driver-facing summary fields are displayed; no
   scores/weights/thresholds appear in the UI.
7. **Responsive integrity (R1.1):** all functions remain available when regions stack at
   narrow widths; side-by-side layout is enforced when the viewport exceeds the breakpoint.
8. **Reply surface visibility (R4.5):** the reply surface is not visible until the driver
   submits at least one conversation turn; it resets to hidden on session reset.

## Error Handling

| Condition | Behavior | Req |
|---|---|---|
| Routing request fails / no route | Calm non-technical empty state; controls stay usable | R6.3 |
| Polyline missing/undecodable | Show empty map state, no crash; prompt retry | R6.1, R6.3 |
| Speech capture unsupported/denied | Disable mic with clear state; text input unaffected | R4.3 |
| Narrow viewport | Stack regions vertically, preserve all controls | R1.4 |

## Testing Strategy

- **Component — CarSelector:** exactly one selected; selection updates active vehicle type;
  default on load.
- **Component — MainControls:** add/remove stopovers; submit assembles ordered request with
  origin default.
- **Component — AgentControls:** suggested prompt fills text box without submitting; mic
  disabled state when capture unavailable; text submit emits a conversation turn.
- **Component — MapView:** renders a known contract polyline with correct markers; fits
  bounds; does not recompute geometry.
- **Responsive:** regions stack at mobile width with all controls reachable.
- **Visual/no-storage:** assert no localStorage/sessionStorage usage; theme tokens applied
  consistently.
- **Contract:** internal scoring fields never rendered.

## Future Extensions

- Render the agent's conversational replies inline (deferred this version).
- Real rotoscoped vehicle artwork replacing placeholders.
- Live position/turn-by-turn playback driven by the instructions list.
