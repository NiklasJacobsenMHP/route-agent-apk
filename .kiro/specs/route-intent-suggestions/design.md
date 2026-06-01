# Design Document

## Overview

This feature adds two complementary capabilities to the customer-facing navigation
interface: (a) place autocomplete on the from, to, and stopover inputs using the HERE
Autosuggest API, and (b) intent-based suggestion chips that appear after a route has been
calculated, allowing the driver to modify the existing route by applying intents such as
scenic, fun, blend, or comfort.

## Architecture

This feature introduces two new modules into the customer frontend and extends two existing
components:

1. **AutocompleteDropdown** — a reusable UI component that attaches to any Location_Input,
   manages the HERE Autosuggest API lifecycle (debounce, fetch, render, keyboard nav), and
   emits selection events.
2. **IntentSuggestionsBar** — a component that renders intent chips (scenic, fun, blend,
   comfort) and manages their loading/disabled states. It replaces the default suggested
   prompts in AgentControls when a route exists.
3. **RouteController (extended)** — gains route-state callbacks (`onRouteAvailable`,
   `onRouteCleared`) so dependent components can react to contract changes.
4. **AgentControls (extended)** — accepts an `IntentSuggestionsBar` instance and toggles
   between default prompts and intent chips based on route state.

All new modules follow the existing vanilla JS component pattern: factory functions that
accept a container element and options, return an instance with a `destroy()` method, and
use no framework or external state management.

## Components and Interfaces

### AutocompleteDropdown

```javascript
/**
 * @typedef {Object} PlaceSuggestion
 * @property {string} id - Unique identifier from HERE API
 * @property {string} title - Place name (primary text)
 * @property {string} address - Locality or address context (secondary text)
 * @property {{lat: number, lng: number}} position - Geographic coordinates
 */

/**
 * @typedef {Object} AutocompleteOptions
 * @property {HTMLInputElement} input - The Location_Input element to attach to
 * @property {() => {lat: number, lng: number}} getLocationBias - Returns current map center or driver location
 * @property {string} apiKey - HERE API key
 * @property {(suggestion: PlaceSuggestion) => void} onSelect - Called when a suggestion is selected
 * @property {number} [debounceMs=300] - Debounce interval in milliseconds
 * @property {number} [maxResults=5] - Maximum suggestions to display
 * @property {number} [minChars=3] - Minimum characters before querying
 */

/**
 * @typedef {Object} AutocompleteInstance
 * @property {() => void} destroy - Removes event listeners and DOM elements
 * @property {() => void} close - Programmatically closes the dropdown
 */

/**
 * Creates an AutocompleteDropdown attached to the given input.
 * @param {AutocompleteOptions} options
 * @returns {AutocompleteInstance}
 */
export function createAutocompleteDropdown(options) { /* ... */ }
```

**Responsibilities:**
- Listens to `input` events on the target Location_Input
- Debounces API calls (300ms default)
- Calls HERE Autosuggest API when input length >= 3 characters
- Renders a positioned dropdown beneath the input with suggestions
- Manages keyboard navigation (ArrowUp, ArrowDown, Enter, Escape)
- Closes on outside click, Escape, or input clearing
- Cancels pending fetch requests when input drops below threshold
- Emits `onSelect` with the full `PlaceSuggestion` including coordinates

### IntentSuggestionsBar

```javascript
/**
 * @typedef {'scenic' | 'fun' | 'blend' | 'comfort'} IntentType
 *
 * @typedef {Object} IntentSuggestionsBarOptions
 * @property {HTMLElement} container - Element to render chips into
 * @property {(intent: IntentType) => Promise<void>} onIntentSelect - Called when a chip is clicked
 *
 * @typedef {Object} IntentSuggestionsBarInstance
 * @property {() => void} show - Makes the bar visible
 * @property {() => void} hide - Hides the bar
 * @property {(intent: IntentType) => void} setLoading - Sets a chip to loading state, disables all
 * @property {() => void} clearLoading - Re-enables all chips, removes loading state
 * @property {() => void} destroy - Removes DOM and listeners
 */

/**
 * Creates the IntentSuggestionsBar.
 * @param {IntentSuggestionsBarOptions} options
 * @returns {IntentSuggestionsBarInstance}
 */
export function createIntentSuggestionsBar(options) { /* ... */ }
```

**Responsibilities:**
- Renders four intent chips: scenic, fun, blend, comfort
- Manages show/hide visibility based on route state
- Handles loading state: disables all chips, shows spinner on selected chip
- Re-enables chips on success or failure
- Calls `onIntentSelect` which triggers the route-modification request

### RouteController Extensions

```javascript
/**
 * Extended RouteControllerDeps with route state callbacks.
 *
 * @typedef {Object} RouteControllerDeps
 * @property {{setRoute: function, clear: function}} mapView
 * @property {{showQuestions?: function}} [agentControls]
 * @property {HTMLElement} summaryContainer
 * @property {HTMLElement} statusContainer
 * @property {typeof fetch} [fetchFn]
 * @property {(contract: RouteContract) => void} [onRouteAvailable] - Called when a valid route is received
 * @property {() => void} [onRouteCleared] - Called when the route is cleared
 */
```

The existing `createRouteController` is extended to:
- Call `onRouteAvailable(contract)` synchronously after setting the route on the map
- Call `onRouteCleared()` synchronously when the route is cleared (new structured submit
  or explicit clear)

### AgentControls Extensions

```javascript
/**
 * Extended AgentControlsOptions with intent suggestions support.
 *
 * @typedef {Object} AgentControlsOptions
 * @property {(text: string) => void} onSubmit
 * @property {string[]} [suggestedPrompts]
 * @property {HTMLElement} [intentSuggestionsContainer] - Container for IntentSuggestionsBar (optional)
 */
```

AgentControls is extended to:
- Accept an optional `intentSuggestionsContainer` element
- When intent suggestions are shown, hide the default `promptsRow`
- When intent suggestions are hidden, restore the default `promptsRow`

## Data Flow

```
Driver types in Location_Input
  → AutocompleteDropdown listens to input event
  → Debounce (300ms)
  → Fetch HERE Autosuggest API (with location bias, max 5 results)
  → Render dropdown with suggestions
  → Driver selects suggestion
  → onSelect callback fires
  → Location_Input populated with place name
  → Coordinates stored for routing request

Driver submits route (MainControls)
  → RouteController issues request
  → Backend returns route contract
  → RouteController calls mapView.setRoute(contract)
  → RouteController calls onRouteAvailable(contract) [synchronous]
  → AgentControls shows IntentSuggestionsBar, hides default prompts

Driver clicks Intent_Chip
  → IntentSuggestionsBar.setLoading(intent)
  → onIntentSelect(intent) fires
  → RouteController.handleConversationalSubmit("make it <intent>")
  → Backend reshapes route
  → RouteController updates map with new route
  → IntentSuggestionsBar.clearLoading()

Route cleared (new structured submit or reset)
  → RouteController calls onRouteCleared() [synchronous]
  → AgentControls hides IntentSuggestionsBar, shows default prompts
```

## Interfaces

### HERE Autosuggest API Request

```javascript
// GET https://autosuggest.search.hereapi.com/v1/autosuggest
const params = {
  q: inputText,           // The partial query string
  at: `${lat},${lng}`,   // Geographic bias (map center or driver location)
  limit: 5,              // Max results
  apiKey: HERE_API_KEY,  // Same key as routing
};
```

### HERE Autosuggest API Response (simplified)

```javascript
/**
 * @typedef {Object} HereAutosuggestItem
 * @property {string} id
 * @property {string} title - Place name
 * @property {{label: string}} address - Full address
 * @property {{lat: number, lng: number}} position - Coordinates
 */

// Response shape: { items: HereAutosuggestItem[] }
```

### Intent Modification Request

```javascript
// POST /api/invoke
{
  type: 'conversation',
  payload: { text: 'make it scenic' }  // or fun, blend, comfort
}
```

The backend IntentParser recognizes these keywords and reshapes the active route.

## Data Models

### PlaceSuggestion (internal)

```javascript
/**
 * Normalized suggestion object used internally by AutocompleteDropdown.
 * @typedef {Object} PlaceSuggestion
 * @property {string} id
 * @property {string} title - Primary display text (place name)
 * @property {string} address - Secondary display text (locality/address)
 * @property {{lat: number, lng: number}} position
 */
```

### StoredLocation (attached to Location_Input)

```javascript
/**
 * Coordinates stored after a place is selected from autocomplete.
 * Used by MainControls when assembling the RouteRequest.
 * @typedef {Object} StoredLocation
 * @property {string} name - The selected place name
 * @property {number} lat
 * @property {number} lng
 */
```

## Error Handling

| Scenario | Behavior |
|----------|----------|
| HERE Autosuggest API error/timeout | Dropdown closes silently; input remains editable with current text |
| HERE Autosuggest returns empty results | Dropdown closes (nothing to show) |
| Intent modification request fails | Chips re-enable; existing route remains unchanged on map |
| Network unavailable during autocomplete | Same as API error — silent close |
| Invalid/malformed API response | Treated as empty results; dropdown closes |

## File Structure

```
frontend/src/customer/
├── AutocompleteDropdown.js       # New: autocomplete component
├── AutocompleteDropdown.test.js  # New: unit + property tests
├── IntentSuggestionsBar.js       # New: intent chips component
├── IntentSuggestionsBar.test.js  # New: unit + property tests
├── autocomplete-dropdown.css     # New: dropdown styles
├── intent-suggestions.css        # New: chip styles
├── AgentControls.js              # Modified: intent suggestions integration
├── RouteController.js            # Modified: route state callbacks
├── MainControls.js               # Modified: coordinate storage on selection
└── main.js                       # Modified: wiring new components
```

## Testing Strategy

- **Property-based tests** (vitest + fast-check): Validate universal properties across
  generated inputs for AutocompleteDropdown logic (threshold, rendering, selection,
  keyboard nav, ARIA) and IntentSuggestionsBar state management (visibility, loading,
  request correctness).
- **Unit tests** (vitest + jsdom): Cover specific examples like Escape key dismissal,
  outside click, debounce timing, and successful intent modification flow.
- **Integration tests** (vitest + jsdom): Verify wiring between RouteController callbacks
  and AgentControls visibility toggling.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Character threshold triggers autocomplete

*For any* string typed into a Location_Input, the HERE Autosuggest API SHALL be queried if and only if the string length is >= 3 characters. For strings below 3 characters, no query is made and any open dropdown is closed.

**Validates: Requirements 1.1, 1.4**

### Property 2: Suggestion rendering completeness

*For any* non-empty array of place suggestions returned by the HERE Autosuggest API, the rendered Autocomplete_Dropdown SHALL contain exactly one item per suggestion, each displaying both the place name (title) and the locality/address context.

**Validates: Requirements 1.2**

### Property 3: Selection populates input and stores coordinates

*For any* suggestion selected from the Autocomplete_Dropdown, the Location_Input value SHALL equal the suggestion's title, the dropdown SHALL be closed, and the geographic coordinates from the suggestion SHALL be stored for subsequent routing requests.

**Validates: Requirements 1.3, 4.4**

### Property 4: Error resilience preserves input state

*For any* error response or timeout from the HERE Autosuggest API, the Autocomplete_Dropdown SHALL be closed and the Location_Input SHALL retain its current text value unchanged.

**Validates: Requirements 1.6**

### Property 5: Keyboard navigation correctness

*For any* list of N suggestions displayed in the Autocomplete_Dropdown and any sequence of ArrowDown/ArrowUp key presses, the highlighted index SHALL cycle through 0..N-1 wrapping at boundaries, and pressing Enter SHALL select the currently highlighted suggestion.

**Validates: Requirements 1.9**

### Property 6: ARIA attribute completeness

*For any* rendered Autocomplete_Dropdown with suggestions, the dropdown container SHALL have role="listbox", each suggestion SHALL have role="option", and aria-activedescendant on the input SHALL reference the currently highlighted option's id.

**Validates: Requirements 1.10**

### Property 7: Intent suggestions visibility matches route state

*For any* route state (present or absent), the Intent_Suggestions_Bar visibility SHALL equal the presence of a valid route contract, and the default suggested prompts visibility SHALL equal the absence of a route contract. These states are mutually exclusive.

**Validates: Requirements 2.1, 2.2**

### Property 8: Intent chip request correctness

*For any* intent chip (scenic, fun, blend, comfort) selected by the driver, the system SHALL send a request to `/api/invoke` with type `conversation` containing the selected intent keyword in the payload text.

**Validates: Requirements 2.3**

### Property 9: Loading state disables all chips

*For any* intent chip selection that triggers a pending route-modification request, all intent chips SHALL be disabled and the selected chip SHALL display a loading indicator until the request resolves (success or failure).

**Validates: Requirements 2.4, 2.6**

### Property 10: Route state callbacks are synchronous with rendering

*For any* valid route contract received by RouteController, the `onRouteAvailable` callback SHALL be invoked. For any route clear action, the `onRouteCleared` callback SHALL be invoked. Both callbacks fire synchronously with the corresponding map update.

**Validates: Requirements 3.1, 3.2, 3.3**

### Property 11: Geographic bias inclusion

*For any* autocomplete query sent to the HERE Autosuggest API, the request SHALL include a geographic bias parameter (`at`) reflecting the current map viewport center or driver's known location.

**Validates: Requirements 4.2**

### Property 12: Maximum suggestions cap

*For any* result set returned by the HERE Autosuggest API regardless of size, the Autocomplete_Dropdown SHALL display at most 5 suggestions.

**Validates: Requirements 4.3**
