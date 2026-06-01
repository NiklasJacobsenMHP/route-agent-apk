# Requirements Document

## Introduction

This feature delivers the customer-facing demo frontend: a minimal, premium navigation
interface evoking the nav system of a high-end sports-car brand — clean and refined, not
overdesigned. It presents a map-centered route view, a two-car selector that replaces the
old vehicle-profile control, primary navigation controls (from → to with optional
stopovers), and agent-interaction controls (voice, text, and suggested-prompt buttons).
The driver can reach a route either through the classic controls or purely by talking to
the agent.

This frontend consumes the `conversational-routing` and `route-shaping-agent` output
contracts. It renders routes; it does not implement routing logic. Rendering the agent's
textual responses is explicitly not required in this version — the focus is input and map
presentation. The existing frontend becomes the separate "debug view" (covered by its own
spec) and is not modified here.

## Glossary

- **Map view** — the primary region rendering the route polyline on a map.
- **Options panel** — the region to the right of the map holding the car selector and any
  secondary options.
- **Car selector** — two side-by-side cards (one non-sporty, one sporty), each showing a
  rotoscoped vehicle image (placeholder/emoji acceptable for now); the selected card is
  highlighted. Replaces the prior vehicle-profile selector.
- **Main controls** — the from → to inputs with optional stopovers, placed adjacent to the
  map (above or below, whichever reads best).
- **Agent controls** — a mic button (voice input), a text box (written input), and
  suggested-prompt buttons; selecting a suggested prompt populates the text box.
- **Route render payload** — the polyline, waypoints, and summary from the routing
  contract that the map view decodes and draws.

## Requirements

### Requirement 1: Map-Centered Layout

**User Story:** As a driver, I want a clean map-centered view with options beside it, so
that the route is the focus and controls stay out of the way.

#### Acceptance Criteria

1. WHERE the viewport is wide enough to display the map and options panel side by side at
   their minimum usable widths, THE SYSTEM SHALL render the map as the primary region with
   the options panel to its right and the controls dock adjacent to the map, and SHALL NOT
   allow stacking in this configuration. WHERE the viewport is narrower than this
   threshold, THE SYSTEM SHALL stack the regions vertically (map, then controls, then
   options panel) while preserving all functionality. The breakpoint between the two
   layouts SHALL be a single configurable value defined in the theme tokens.

2. WHEN a route render payload is available, THE SYSTEM SHALL decode the polyline assuming
   HERE flexible polyline format, fit the viewport to the route bounds, and draw the route.
   IF the polyline cannot be decoded as HERE flexible polyline format, THE SYSTEM SHALL
   discard the payload, display a non-technical empty state consistent with acceptance
   criterion 6.3, and log the format error for developer inspection. THE SYSTEM SHALL NOT
   attempt to detect or decode alternative polyline formats.

3. THE SYSTEM SHALL place the main controls adjacent to the map view (above or below),
   positioned for visual balance, without overlapping the map content.

### Requirement 2: Car Selector

**User Story:** As a driver, I want to switch to my other car with a single tap, so that
the route suits the car I'm driving.

#### Acceptance Criteria

1. THE SYSTEM SHALL display, in the options panel, two car cards side by side: one
   non-sporty and one sporty.

2. THE SYSTEM SHALL show a rotoscoped vehicle image on each card; placeholder images or
   emojis are acceptable in this version.

3. WHEN the driver selects a card, THE SYSTEM SHALL highlight the selected card and set the
   active vehicle profile (`type` = `sporty` or `non-sporty`) used for subsequent routing
   requests. THE SYSTEM SHALL ensure that at no point — including during selection
   transitions — is more than one card in a highlighted state simultaneously. The outgoing
   card's highlight SHALL be removed before or atomically with applying the incoming card's
   highlight.

4. THE car selector SHALL replace the prior vehicle-profile selector; exactly one card
   SHALL be selected at any time, with a defined default on first load.

### Requirement 3: Main Navigation Controls

**User Story:** As a driver, I want clean from → to inputs with the option to add
stopovers, so that I can set a destination quickly.

#### Acceptance Criteria

1. THE SYSTEM SHALL provide a "from" input and a "to" input, with the "from" defaulting to
   the supplied or detected current location when available.

2. THE SYSTEM SHALL allow adding one or more stopover inputs between "from" and "to," and
   allow removing them.

3. WHEN the driver submits the controls with at least a destination, THE SYSTEM SHALL issue
   a routing request including origin, destination, ordered stopovers, and the active
   vehicle profile.

4. THE main controls SHALL present a clean, uncluttered layout consistent with the premium
   aesthetic, with clear affordances for adding/removing stopovers.

### Requirement 4: Agent Interaction Controls

**User Story:** As a driver, I want to talk or type to the agent and use quick suggestions,
so that I can express where I want to go naturally.

#### Acceptance Criteria

1. THE SYSTEM SHALL provide agent controls consisting of a mic button for voice input, a
   text box for written input, and a set of suggested-prompt buttons.

2. WHEN the driver selects a suggested-prompt button, THE SYSTEM SHALL populate the text
   box with that prompt's text (rather than submitting silently).

3. THE SYSTEM SHALL ensure that voice capture and text input are mutually exclusive modes
   at any point in time. WHEN the driver activates the mic while text is present in the
   input box, THE SYSTEM SHALL pause text input, retain the existing text, and begin voice
   capture; if voice capture is cancelled, the retained text SHALL be restored. WHEN the
   driver begins typing while voice capture is active, THE SYSTEM SHALL cancel voice
   capture, place any accumulated transcript into the input box as editable text, and enter
   text input mode. A voice capture completion event SHALL be ignored if text input mode is
   already active. WHERE voice capture is unavailable, THE SYSTEM SHALL disable the mic
   button with a clear visual state and leave text input fully functional.

4. WHEN the driver submits text input, THE SYSTEM SHALL send it to the conversational
   routing layer as a conversation turn.

5. THE SYSTEM SHALL render the agent's clarifying questions in a minimal reply surface only
   after the driver has submitted at least one conversation turn in the current session via
   voice or text input. Before any input is submitted, the reply surface SHALL NOT be
   visible. THE SYSTEM SHALL NOT display placeholder text, welcome messages, or suggested
   responses in the reply surface prior to driver initiation. The reply surface SHALL
   return to a non-visible state when the session resets. THE SYSTEM SHALL NOT be required
   to render the agent's non-question prose (rationale, narration) in this version, and
   SHALL render the resulting route when one is returned.

6. THE agent controls MAY be grouped with the main controls or placed in a distinct area,
   provided both are clearly accessible.

### Requirement 5: Premium Aesthetic

**User Story:** As a stakeholder, I want the UI to feel like a premium sports-car nav
system, so that the demo communicates the product's positioning.

#### Acceptance Criteria

1. THE SYSTEM SHALL present a cohesive premium visual identity (refined typography,
   restrained palette, deliberate spacing) consistent with a high-end automotive nav
   system, avoiding generic or cluttered styling.

2. THE SYSTEM SHALL maintain a clean, uncluttered composition; secondary options SHALL NOT
   crowd the map or primary controls.

3. WHERE feasible, THE SYSTEM SHALL apply subtle map-view animations (e.g. smooth viewport
   transitions, an animated route draw, a moving position indicator) to add a sense of
   realism, without compromising clarity or performance.

4. THE SYSTEM SHALL be visually consistent across the supported viewport sizes defined in
   Requirement 1.

### Requirement 6: Routing Contract Consumption

**User Story:** As a frontend, I want to consume the routing contract directly, so that the
map reflects exactly what the agent produced.

#### Acceptance Criteria

1. THE SYSTEM SHALL render routes solely from the routing contract (polyline, waypoints,
   summary) and SHALL NOT recompute or alter the geometry.

2. WHEN the contract includes injected via/stopover waypoints, THE SYSTEM SHALL render them
   as distinct markers along the route.

3. IF a routing request fails or returns no route, THEN THE SYSTEM SHALL present a calm,
   non-technical empty/error state and leave the controls usable for a retry.

4. THE SYSTEM SHALL display the route summary (distance, duration) in driver-facing units
   without exposing internal scoring fields.
