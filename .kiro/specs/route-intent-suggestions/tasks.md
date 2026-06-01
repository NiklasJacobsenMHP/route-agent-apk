# Implementation Plan: Route Intent Suggestions

## Overview

Implements place autocomplete on location inputs (via HERE Autosuggest API) and intent-based suggestion chips that appear after route calculation. Two new components (AutocompleteDropdown, IntentSuggestionsBar) are created and wired into the existing RouteController and AgentControls.

## Implementation notes (deviations)

- **Autosuggest is proxied through the backend**, not called directly from the
  browser. A new `op: "autosuggest"` branch on the agent's `/invocations`
  entrypoint (`routeagent/src/autosuggest.py` + `main.py`) performs the upstream
  HERE call with the server-side key, so no HERE key is exposed client-side. The
  `AutocompleteDropdown` therefore takes an injectable `fetchSuggestions` callable
  (default: the proxy client `autosuggest.js`) instead of an `apiKey`.
- **Tests are standard vitest/jsdom unit + integration tests** (not fast-check
  property tests). Each correctness property is covered by concrete examples.
- Intent modification reuses `RouteController.handleConversationalSubmit("make it
  <intent>")` (the existing conversational path) rather than a new request type.

## Tasks

- [x] 1. Implement AutocompleteDropdown component
  - [x] 1.1 Create `AutocompleteDropdown.js` with the factory function `createAutocompleteDropdown(options)` that attaches to a Location_Input, debounces input events (300ms), queries the HERE Autosuggest API when input length >= 3 characters, renders a positioned dropdown beneath the input with suggestion items (place name + address), handles selection (populates input, stores coordinates, closes dropdown), cancels pending requests when input drops below threshold, and closes on Escape, outside click, or input clearing. Include keyboard navigation (ArrowUp/ArrowDown cycling through 0..N-1 with wrapping, Enter to select). Add ARIA attributes: role="listbox" on dropdown, role="option" on each item, aria-activedescendant on input referencing highlighted option. Limit displayed results to max 5. Include geographic bias (`at` param) from `getLocationBias()` in API requests.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 4.1, 4.2, 4.3, 4.4_

  - [x] 1.2 Create `autocomplete-dropdown.css` with styles for the dropdown container, suggestion items (two-line: title + address), highlighted state, and positioning relative to the input. Follow the premium aesthetic established in the customer frontend theme.
    - _Requirements: 1.2_

  - [ ]* 1.3 Write property tests for AutocompleteDropdown
    - **Property 1: Character threshold triggers autocomplete** — For any string, API is queried iff length >= 3; below 3 no query is made and dropdown closes.
    - **Property 2: Suggestion rendering completeness** — For any non-empty suggestion array, dropdown renders exactly one item per suggestion with title and address.
    - **Property 3: Selection populates input and stores coordinates** — For any selected suggestion, input value equals title, dropdown closes, coordinates are stored.
    - **Property 4: Error resilience preserves input state** — For any API error/timeout, dropdown closes and input retains current text.
    - **Property 5: Keyboard navigation correctness** — For N suggestions and any ArrowDown/ArrowUp sequence, highlighted index cycles 0..N-1 with wrapping; Enter selects highlighted.
    - **Property 6: ARIA attribute completeness** — For any rendered dropdown, container has role="listbox", items have role="option", aria-activedescendant references highlighted option.
    - **Property 11: Geographic bias inclusion** — For any autocomplete query, request includes `at` parameter with current location bias.
    - **Property 12: Maximum suggestions cap** — For any result set, dropdown displays at most 5 suggestions.
    - **Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.6, 1.9, 1.10, 4.2, 4.3, 4.4**

- [x] 2. Checkpoint — Autocomplete component
  - Ensure all tests pass, ask the user if questions arise.

- [x] 3. Implement IntentSuggestionsBar component
  - [x] 3.1 Create `IntentSuggestionsBar.js` with the factory function `createIntentSuggestionsBar(options)` that renders four intent chips (scenic, fun, blend, comfort) into the provided container. Implement `show()`, `hide()`, `setLoading(intent)` (disables all chips, shows spinner on selected), `clearLoading()` (re-enables all chips), and `destroy()`. When a chip is clicked, call `onIntentSelect(intent)` which triggers the route-modification request via `/api/invoke` with type `conversation` and payload text `make it <intent>`.
    - _Requirements: 2.1, 2.3, 2.4, 2.5, 2.6_

  - [x] 3.2 Create `intent-suggestions.css` with styles for the chip bar and individual chips including loading state (spinner), disabled state, and hover/active states. Style consistently with the premium automotive-grade aesthetic.
    - _Requirements: 2.7_

  - [ ]* 3.3 Write property tests for IntentSuggestionsBar
    - **Property 7: Intent suggestions visibility matches route state** — Visibility equals presence of route contract; default prompts visibility equals absence. Mutually exclusive.
    - **Property 8: Intent chip request correctness** — For any chip selected, system sends request to `/api/invoke` with type `conversation` containing the intent keyword.
    - **Property 9: Loading state disables all chips** — While request pending, all chips disabled and selected chip shows loading indicator until resolution.
    - **Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.6**

- [x] 4. Checkpoint — IntentSuggestionsBar component
  - Ensure all tests pass, ask the user if questions arise.

- [x] 5. Extend RouteController with route state callbacks
  - [x] 5.1 Modify `RouteController.js` to accept optional `onRouteAvailable` and `onRouteCleared` callbacks in its deps. Call `onRouteAvailable(contract)` synchronously after `mapView.setRoute(contract)` succeeds. Call `onRouteCleared()` synchronously when the route is cleared (new structured submit or explicit reset). Ensure callbacks fire in the same tick as the map update.
    - _Requirements: 3.1, 3.2, 3.3_

  - [ ]* 5.2 Write property test for route state callbacks
    - **Property 10: Route state callbacks are synchronous with rendering** — For any valid route contract, `onRouteAvailable` is invoked; for any clear action, `onRouteCleared` is invoked; both fire synchronously with the map update.
    - **Validates: Requirements 3.1, 3.2, 3.3**

- [x] 6. Extend AgentControls with intent suggestions integration
  - [x] 6.1 Modify `AgentControls.js` to accept an optional `intentSuggestionsContainer` element. When intent suggestions are shown (route available), hide the default `promptsRow`. When intent suggestions are hidden (route cleared), restore the default `promptsRow`. Ensure mutual exclusivity between default prompts and intent chips.
    - _Requirements: 2.1, 2.2_

  - [ ]* 6.2 Write unit tests for AgentControls intent toggling
    - Test that showing intent suggestions hides promptsRow
    - Test that hiding intent suggestions restores promptsRow
    - Test mutual exclusivity of the two states
    - _Requirements: 2.1, 2.2_

- [x] 7. Extend MainControls to store coordinates on autocomplete selection
  - [x] 7.1 Modify `MainControls.js` to integrate AutocompleteDropdown on from, to, and stopover inputs. On suggestion selection, store the `StoredLocation` (name, lat, lng) associated with that input. Use stored coordinates when assembling the route request. Pass the HERE API key from the existing configuration and provide `getLocationBias` from the map viewport center.
    - _Requirements: 4.1, 4.2, 4.4_

- [x] 8. Wire everything together in main.js
  - [x] 8.1 Modify `main.js` to instantiate IntentSuggestionsBar, pass `onRouteAvailable` and `onRouteCleared` callbacks from RouteController to AgentControls/IntentSuggestionsBar, and connect intent chip selection to `RouteController.handleConversationalSubmit("make it <intent>")`. Ensure the full data flow: route calculated → chips appear → chip clicked → route reshaped → chips re-enabled.
    - _Requirements: 2.1, 2.3, 2.5, 3.1, 3.2_

  - [ ]* 8.2 Write integration tests for the full wiring
    - Test route-available triggers intent bar visibility
    - Test route-cleared hides intent bar and restores prompts
    - Test intent chip click triggers conversational submit and loading states
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 3.1, 3.2_

- [x] 9. Final checkpoint
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties from the design document
- Unit/integration tests validate specific examples and edge cases
- All new components follow the existing vanilla JS factory function pattern (no frameworks)
- The HERE API key is shared with the existing routing integration

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "3.1", "3.2"] },
    { "id": 1, "tasks": ["1.3", "3.3", "5.1"] },
    { "id": 2, "tasks": ["5.2", "6.1"] },
    { "id": 3, "tasks": ["6.2", "7.1"] },
    { "id": 4, "tasks": ["8.1"] },
    { "id": 5, "tasks": ["8.2"] }
  ]
}
```
