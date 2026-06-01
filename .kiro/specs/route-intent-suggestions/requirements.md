# Requirements Document

## Introduction

This feature adds two complementary capabilities to the customer-facing navigation
interface: (a) place autocomplete on the from, to, and stopover inputs using the HERE
Autosuggest API, and (b) intent-based suggestion chips that appear after a route has been
calculated, allowing the driver to modify the existing route by applying intents such as
scenic, fun, blend, or comfort.

Place autocomplete reduces friction when entering locations by providing real-time
suggestions as the driver types. Intent suggestions replace the current static suggested
prompts in AgentControls and are visible only when a route exists, making it clear they
modify the current route rather than starting a new one. Intent requests are sent to the
backend via the existing `/api/invoke` endpoint with type `conversation`, leveraging the
IntentParser to reshape the active route.

## Glossary

- **Autocomplete_Dropdown** — the dropdown list rendered beneath a location input showing
  place suggestions returned by the HERE Autosuggest API.
- **HERE_Autosuggest_API** — the HERE platform endpoint that returns place suggestions
  based on a partial text query and optional geographic bias.
- **Intent_Chip** — a clickable button representing a route-modification intent (e.g.
  scenic, fun, blend, comfort) displayed after a route is calculated.
- **Intent_Suggestions_Bar** — the container holding Intent_Chips, rendered in place of the
  default suggested prompts in AgentControls when a route exists.
- **Route_State** — the application state indicating whether a valid route contract is
  currently held by RouteController.
- **IntentParser** — the backend component that interprets intent keywords and reshapes an
  existing route accordingly.
- **Location_Input** — any text input used for entering a place (from, to, or stopover
  inputs in MainControls).

## Requirements

### Requirement 1: Place Autocomplete on Location Inputs

**User Story:** As a driver, I want place suggestions as I type in the from, to, or
stopover fields, so that I can select a destination quickly without typing the full address.

#### Acceptance Criteria

1. WHEN the driver types at least 3 characters into a Location_Input, THE
   Autocomplete_Dropdown SHALL query the HERE_Autosuggest_API and display matching place
   suggestions beneath the active input.

2. WHEN the HERE_Autosuggest_API returns results, THE Autocomplete_Dropdown SHALL display
   each suggestion showing the place name and a secondary line with the locality or address
   context.

3. WHEN the driver selects a suggestion from the Autocomplete_Dropdown, THE Location_Input
   SHALL be populated with the selected place name and the Autocomplete_Dropdown SHALL
   close.

4. WHEN the driver clears the Location_Input or the input value drops below 3 characters,
   THE Autocomplete_Dropdown SHALL close and pending API requests for that input SHALL be
   cancelled.

5. WHILE the driver is typing, THE Autocomplete_Dropdown SHALL debounce requests to the
   HERE_Autosuggest_API with a minimum interval of 300 milliseconds between consecutive
   calls.

6. IF the HERE_Autosuggest_API returns an error or times out, THEN THE
   Autocomplete_Dropdown SHALL close without displaying an error to the driver, and the
   Location_Input SHALL remain editable with the current text intact.

7. WHEN the driver presses Escape while the Autocomplete_Dropdown is open, THE
   Autocomplete_Dropdown SHALL close without modifying the Location_Input value.

8. WHEN the driver clicks outside the Autocomplete_Dropdown, THE Autocomplete_Dropdown
   SHALL close without modifying the Location_Input value.

9. THE Autocomplete_Dropdown SHALL support keyboard navigation: arrow keys to move between
   suggestions, Enter to select the highlighted suggestion, and Escape to dismiss.

10. THE Autocomplete_Dropdown SHALL include appropriate ARIA attributes (role listbox,
    option roles, aria-activedescendant) to ensure screen reader accessibility.

### Requirement 2: Intent Suggestion Chips Post-Route

**User Story:** As a driver, I want to see intent options after my route is calculated, so
that I can quickly reshape the route to be more scenic, fun, or comfortable without
re-entering my destination.

#### Acceptance Criteria

1. WHEN the Route_State indicates a valid route contract exists, THE Intent_Suggestions_Bar
   SHALL be visible in place of the default suggested prompts in AgentControls, displaying
   Intent_Chips for the supported intents: scenic, fun, blend, and comfort.

2. WHILE the Route_State indicates no valid route contract exists, THE
   Intent_Suggestions_Bar SHALL be hidden and the default suggested prompts SHALL be
   displayed in AgentControls.

3. WHEN the driver selects an Intent_Chip, THE system SHALL send a route-modification
   request to the `/api/invoke` endpoint with type `conversation` containing the selected
   intent keyword, and the existing route SHALL be reshaped according to the intent.

4. WHILE a route-modification request triggered by an Intent_Chip is in progress, THE
   selected Intent_Chip SHALL display a loading state and all Intent_Chips SHALL be
   disabled to prevent concurrent modification requests.

5. WHEN a route-modification request completes successfully, THE Intent_Suggestions_Bar
   SHALL re-enable all Intent_Chips and the map SHALL display the modified route.

6. IF a route-modification request fails, THEN THE Intent_Suggestions_Bar SHALL re-enable
   all Intent_Chips and the existing route SHALL remain displayed without change.

7. THE Intent_Chips SHALL be styled consistently with the premium aesthetic established in
   the customer frontend, using restrained typography and spacing appropriate for
   automotive-grade UI.

### Requirement 3: Route State Communication

**User Story:** As a frontend component, I want to know when a route exists, so that I can
show or hide intent suggestions at the correct time.

#### Acceptance Criteria

1. WHEN RouteController receives a valid route contract from the backend, THE
   RouteController SHALL emit a route-available event or invoke a callback that
   AgentControls can observe.

2. WHEN RouteController clears the current route (due to a new structured submission or
   session reset), THE RouteController SHALL emit a route-cleared event or invoke a
   callback so that AgentControls hides the Intent_Suggestions_Bar.

3. THE route state communication mechanism SHALL be synchronous with the route rendering,
   ensuring the Intent_Suggestions_Bar visibility is consistent with what is displayed on
   the map.

### Requirement 4: Autocomplete API Integration

**User Story:** As a system, I want to call the HERE Autosuggest API consistently with the
existing HERE routing integration, so that place resolution is reliable and maintainable.

#### Acceptance Criteria

1. THE system SHALL authenticate requests to the HERE_Autosuggest_API using the same API
   key configuration used for HERE routing requests.

2. WHEN querying the HERE_Autosuggest_API, THE system SHALL include a geographic bias
   parameter based on the current map viewport center or the driver's known location, to
   prioritize locally relevant results.

3. THE system SHALL limit the number of suggestions displayed in the Autocomplete_Dropdown
   to a maximum of 5 items per query.

4. WHEN the driver has selected a place from the Autocomplete_Dropdown, THE system SHALL
   store the geographic coordinates associated with that place for use in subsequent
   routing requests.
