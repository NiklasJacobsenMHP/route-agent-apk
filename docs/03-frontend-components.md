# Frontend Components — AAOS Route Navigator APK

## Overview

The frontend uses a factory-function component pattern with no framework dependency. Each component is a function that creates DOM elements, mounts them, and returns an instance object with methods. State is managed in closures — no external state library, no browser storage.

## Component Hierarchy

```
main.js (entry point, wiring)
├── AppShell (layout: map + controls)
│   ├── MapView (MapLibre GL, route rendering)
│   └── ControlPanel
│       ├── MainControls (origin/destination form)
│       ├── RouteSummary (distance + duration display)
│       ├── StatusContainer (loading/error states)
│       └── AgentControls (conversational input)
│           └── IntentSuggestionsBar (scenic/fun/blend/comfort chips)
└── RouteController (request orchestration, state owner)
```

## AppShell

Creates the top-level layout with three responsive regions.

```javascript
// frontend/src/customer/AppShell.js
export function createAppShell(container) {
  // Returns: { mapRegion, optionsRegion, controlsRegion }
}
```

For the AAOS APK, the layout must adapt to automotive display dimensions (typically wide landscape). The shell provides:
- `mapRegion` — primary map canvas (takes majority of screen)
- `controlsRegion` — side panel with route form and assistant

## MapView

Renders routes decoded from the agent's HERE Flexible Polyline format onto MapLibre GL JS.

```javascript
// frontend/src/customer/MapView.js
export function createMapView(container) {
  return {
    setRoute(contract),   // Decode polyline, draw route, fit bounds
    clear(),              // Remove route and markers
    getCenter(),          // Current viewport center for autocomplete bias
    destroy()
  };
}
```

### Polyline Decoding

```javascript
import { decode } from '@here/flexpolyline';

function decodePolyline(encoded) {
  const result = decode(encoded);
  // HERE returns [lat, lng] — convert to [lng, lat] for GeoJSON/MapLibre
  return result.polyline.map(([lat, lng]) => [lng, lat]);
}
```

### Map Adapter

The `mapAdapter.js` module isolates all MapLibre-specific calls:

```javascript
// frontend/src/customer/mapAdapter.js
export function createMap(container)           // Initialize MapLibre instance
export function drawRoute(map, coordinates)    // GeoJSON line layer with animation
export function clearRoute(map)                // Remove route layers
export function addMarker(map, { lngLat, type, label, pulse })
export function fitBounds(map, coordinates)    // Eased viewport transition
```

## MainControls

Route planning form with origin/destination inputs. For the AAOS APK, stopovers are removed.

```javascript
// frontend/src/customer/MainControls.js
export function createMainControls(container, options) {
  // options: { defaultOrigin, getVehicleType, onSubmit, attachAutocomplete }
  return { destroy() };
}
```

Key behaviors:
- Assembles a `RouteRequest` on submit: `{ origin, destination, vehicle }`
- Integrates with `AutocompleteDropdown` for place search
- Resolves input values as `"lat,lng"` when a place is selected from autocomplete

## AgentControls

Conversational refinement input — voice and text modes.

```javascript
// frontend/src/customer/AgentControls.js
export function createAgentControls(container, options) {
  // options: { onSubmit, intentSuggestionsContainer }
  return {
    showQuestions(questions),
    showReasoning(text),
    clearReasoning(),
    showIntentSuggestions(),
    hideIntentSuggestions(),
    resetSession(),
    destroy()
  };
}
```

Modes: `idle` → `text` (typing) or `voice` (SpeechRecognition). Voice and text are mutually exclusive — activating one cancels the other.

## IntentSuggestionsBar

Four chips (Scenic, Fun, Balanced, Comfort) shown after a route exists. Selecting a chip triggers a conversational re-route.

```javascript
// frontend/src/customer/IntentSuggestionsBar.js
export function createIntentSuggestionsBar({ container, onIntentSelect }) {
  return { show(), hide(), isVisible(), setLoading(intent), clearLoading(), destroy() };
}
```

Chip selection triggers: `routeController.handleConversationalSubmit('make it scenic')`

## RouteController

Single owner of request state and API communication. Bridges MainControls (structured) and AgentControls (conversational) inputs.

```javascript
// frontend/src/customer/RouteController.js
export function createRouteController(deps) {
  // deps: { mapView, agentControls, summaryContainer, statusContainer, onRouteAvailable, onRouteCleared }
  return {
    handleStructuredSubmit(request),
    handleConversationalSubmit(text),
    getContract(),
    destroy()
  };
}
```

### State Machine

- `idle` — no active request
- `loading` — request in-flight (shows loading indicator)
- `success` — route rendered on map
- `error` — calm error message, controls remain usable
- `empty` — no route available for the given input

## AutocompleteDropdown

Place search with debounced queries, keyboard navigation, and ARIA support.

```javascript
// frontend/src/customer/AutocompleteDropdown.js
export function createAutocompleteDropdown(options) {
  // options: { input, getLocationBias, onSelect, fetchSuggestions, debounceMs, minChars }
  return { close(), destroy() };
}
```

Queries proxy through the agent endpoint (`{op: 'autosuggest'}`) — the HERE API key never reaches the client.

## CarSelector

Vehicle type toggle (Comfort / Sport). In the AAOS APK, this could be simplified to a single default or derived from vehicle properties.

```javascript
// frontend/src/customer/CarSelector.js
export function createCarSelector(container, options) {
  return { getVehicleType(), subscribe(listener), destroy() };
}
```

## Cross-References

- Entry point wiring: [05-state-management.md](05-state-management.md)
- API integration: [02-api-contract.md](02-api-contract.md)
- Map layer details: [04-networking-layer.md](04-networking-layer.md)
- AAOS-specific adaptations: [07-aaos-integration.md](07-aaos-integration.md)
