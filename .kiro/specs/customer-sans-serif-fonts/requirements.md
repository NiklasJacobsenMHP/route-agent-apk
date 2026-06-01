# Requirements Document

## Introduction

This feature is a visual and usability refresh of the customer-facing navigation
page. It began as a font change (standardizing on the DM Sans sans-serif family)
and has grown to address five related problems that make the current page hard to
read and confusing to use:

1. The typography mixes serif (Playfair Display) and sans-serif (DM Sans).
2. The page still shows the old free-text suggestion chips ("Take me somewhere
   scenic", etc.) alongside the newer route-reshaping chips, which is redundant.
3. The dark, low-contrast amber-on-near-black color theme is hard to read.
4. The map is hidden behind an opaque overlay until a route is calculated.
5. The interface presents two competing input paradigms — a structured route form
   and a conversational assistant — plus a detached vehicle panel, with no clear
   primary flow, and uses heavy rounded corners throughout.

The refresh standardizes typography, removes the legacy suggestion chips (leaving
only the reshape chips with a friendlier label), introduces a readable light theme
with a teal accent, keeps the map permanently visible, consolidates the controls
into a single coherent panel with a clear primary flow, and removes rounded corners
— all without removing existing functionality.

## Glossary

- **Customer_Page**: The customer-facing page served from `frontend/customer.html`
  and its associated CSS/JS assets under `frontend/src/customer/`.
- **Theme_CSS**: The CSS custom-properties file at `frontend/src/customer/theme.css`
  that defines the design tokens (color, spacing, radii, typography).
- **Font_Display_Variable** / **Font_Body_Variable**: The `--font-display` and
  `--font-body` CSS custom properties.
- **Google_Fonts_Link**: The `<link>` element in `customer.html` that loads fonts.
- **Suggested_Prompt_Chips**: The legacy free-text prompt buttons rendered by
  AgentControls (e.g. "Take me somewhere scenic").
- **Reshape_Chips**: The route-modification chips (scenic, fun, blend, comfort)
  rendered by IntentSuggestionsBar after a route exists.
- **Control_Panel**: The single consolidated panel holding the route form, vehicle
  selection, route summary, reshape chips, and the assistant input.
- **Map_View**: The always-visible map rendered by MapView.
- **Radius_Tokens**: The `--radius-sm`, `--radius-md`, and `--radius-lg` tokens.

## Requirements

### Requirement 1: Sans-serif typography

**User Story:** As a driver, I want consistent, modern typography, so that the page
is easy to read.

#### Acceptance Criteria

1. THE Theme_CSS SHALL define Font_Display_Variable with 'DM Sans' as the primary
   font family.
2. THE Theme_CSS SHALL define Font_Body_Variable with 'DM Sans' as the primary font
   family.
3. THE Theme_CSS SHALL specify only sans-serif fonts (and the generic `sans-serif`
   keyword) in both font fallback stacks — no serif font or the generic `serif`
   keyword SHALL appear.
4. THE Customer_Page SHALL load DM Sans from Google Fonts with weights 300, 400,
   500, 600, and 700, and SHALL NOT load the Playfair Display family.
5. THE Theme_CSS SHALL keep Font_Display_Variable and Font_Body_Variable as
   separate tokens, with `--text-display-*` shorthands referencing
   Font_Display_Variable and `--text-body-*` shorthands referencing
   Font_Body_Variable.

### Requirement 2: Remove legacy suggestion chips; keep reshape chips only

**User Story:** As a driver, I want one clear set of route-modification options, so
that I am not confused by two overlapping sets of suggestions.

#### Acceptance Criteria

1. THE AgentControls component SHALL NOT render any Suggested_Prompt_Chips by
   default.
2. WHEN a valid route exists, THE Control_Panel SHALL display the Reshape_Chips
   (scenic, fun, blend, comfort) and no Suggested_Prompt_Chips.
3. WHILE no valid route exists, THE Control_Panel SHALL display neither
   Suggested_Prompt_Chips nor Reshape_Chips.
4. THE Reshape_Chips group SHALL be introduced by a friendly, non-technical label
   (e.g. "Make it…") rather than the word "Reshape".
5. THE removal of Suggested_Prompt_Chips SHALL NOT remove the assistant's free-text
   or voice input — the driver SHALL still be able to type or speak a request.

### Requirement 3: Readable light theme with indigo accent

**User Story:** As a driver, I want a readable, pleasant color scheme, so that I can
use the app comfortably against the light map.

#### Acceptance Criteria

1. THE Theme_CSS SHALL define a light theme: light surfaces, dark near-black text,
   and an indigo accent.
2. THE body text color on the primary surface SHALL meet a contrast ratio of at
   least 4.5:1 against that surface (WCAG AA for normal text).
3. THE accent color SHALL be used consistently for primary actions, focus rings,
   the route line, and active states.
4. THE Map_View route line SHALL be rendered in the indigo accent with a soft,
   translucent dark casing for contrast (a white casing washes out on the pale
   basemap and SHALL NOT be used).
5. THE error feedback color SHALL remain clearly distinguishable from the accent.

### Requirement 4: Map always visible

**User Story:** As a driver, I want to see the map immediately, so that I have
spatial context before and after planning a route.

#### Acceptance Criteria

1. THE Map_View SHALL be visible on initial page load, before any route is
   calculated.
2. THE empty-state messaging SHALL NOT opaquely cover the map; any "enter a
   destination" hint SHALL be an unobtrusive overlay that leaves the map visible.
3. WHEN a route is calculated, THE Map_View SHALL display the route without a
   preceding blank/empty screen.

### Requirement 5: Consolidated, low-confusion control layout

**User Story:** As a driver, I want a single, clearly ordered set of controls, so
that I know where to start and how to refine my route.

#### Acceptance Criteria

1. THE Control_Panel SHALL present its sections in a single coherent top-to-bottom
   flow: plan the route (from / to / stops), select the vehicle, view the route
   summary, reshape the route, and (secondarily) ask the assistant.
2. THE vehicle selection SHALL be part of the Control_Panel flow rather than a
   visually detached panel.
3. THE assistant (free-text / voice) input SHALL be visually presented as a
   secondary refinement tool, clearly separated from the primary route form.
4. THE Map_View SHALL remain the dominant visual element at all viewport sizes,
   with the Control_Panel beside it (wide screens) or below it (narrow screens).
5. THE refresh SHALL preserve all existing functionality: structured route entry
   with autocomplete, stopovers, vehicle selection, route summary/status,
   conversational input, and reshape chips.

### Requirement 6: Remove rounded corners

**User Story:** As a designer, I want a crisp, squared-off visual style, so that the
UI looks intentional and modern.

#### Acceptance Criteria

1. THE Radius_Tokens (`--radius-sm`, `--radius-md`, `--radius-lg`) SHALL all be set
   to `0`.
2. Rectangular UI elements (inputs, buttons, cards, panels, dropdown, chips) SHALL
   render with square (non-rounded) corners.
3. Intentionally circular elements (map point markers, loading spinners) MAY remain
   circular — the requirement targets rounded rectangles, not circles.

### Requirement 7: Show the agent's reasoning

**User Story:** As a driver, I want to see the assistant's short explanation of the
route, so that I understand why it was chosen.

#### Acceptance Criteria

1. WHEN a route response includes the agent's prose rationale, THE Control_Panel
   SHALL display that text in a box directly under the assistant prompt input.
2. WHILE no rationale is available (no route, an error, or an empty rationale),
   THE reasoning box SHALL be hidden.
3. THE reasoning box SHALL show only the prose rationale — internal scoring fields
   (weights, scores) SHALL NOT be exposed (consistent with R6.4 of the routing UI).

### Requirement 8: Vehicle selection lives in the debug view

**User Story:** As a driver, I want an uncluttered planning panel, so the customer
page is not crowded with developer-oriented controls.

#### Acceptance Criteria

1. THE customer Control_Panel SHALL NOT render the vehicle (car-type) selector.
2. THE customer page SHALL route with a default vehicle profile (non-sporty).
3. THE debug view SHALL render the vehicle selector, and the selected vehicle type
   SHALL be applied to debug routing requests.
