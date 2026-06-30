# State Management — AAOS Route Navigator APK

## Overview

The application maintains all state in-memory using JavaScript closures. There is no external state library, no Redux/MobX pattern, and no browser storage (localStorage, IndexedDB, cookies). State resets completely on activity/page reload.

## State Ownership Model

Each component owns its own local state. Cross-component coordination happens through explicit callback wiring in the entry point (`main.js`).

### RouteController — Central State Owner

The `RouteController` is the single owner of request lifecycle and route contract state:

```javascript
// frontend/src/customer/RouteController.js
export function createRouteController(deps) {
  let currentContract = null;  // The active route contract
  let isLoading = false;       // Request in-flight guard
  let lastOrigin = '';         // Retained for conversational re-routing
  let lastDestination = '';
  let lastVehicle = undefined;

  return {
    handleStructuredSubmit(request),
    handleConversationalSubmit(text),
    getContract(),
    destroy()
  };
}
```

State transitions:
- `null` → loading → contract (success)
- `null` → loading → `null` (error/empty)
- contract → loading → new contract (re-route)

### MapView — Render State

MapView tracks its own render state (current markers, route presence):

```javascript
let currentMarkers = [];
let hasRoute = false;
```

It never computes geometry — it renders strictly from the contract passed via `setRoute()`.

### AgentControls — Input Mode State

Manages the voice/text input mode FSM:

```javascript
let mode = 'idle';       // 'idle' | 'text' | 'voice'
let hasSubmitted = false; // Controls reply surface visibility
let retainedText = '';   // Preserved when switching to voice mode
```

### MainControls — Coordinate Storage

Stores selected place coordinates tied to input elements:

```javascript
const storedLocations = new Map();  // HTMLInputElement → StoredLocation
```

Cleared on manual text edits to prevent stale coordinates from being sent.

### IntentSuggestionsBar — Loading State

```javascript
let isLoading = false;  // Prevents concurrent chip activations
```

## Wiring Pattern (Entry Point)

The `main.js` entry point creates all components and wires them together via callbacks:

```javascript
// frontend/src/customer/main.js

// 1. Create layout
const { mapRegion, controlsRegion } = createAppShell(app);

// 2. Create MapView
const mapView = createMapView(mapRegion);

// 3. Create RouteController with cross-component callbacks
const routeController = createRouteController({
  mapView,
  agentControls,
  summaryContainer,
  statusContainer,
  onRouteAvailable: () => {
    intentSuggestions.show();
    agentControls.showIntentSuggestions();
  },
  onRouteCleared: () => {
    intentSuggestions.hide();
    agentControls.hideIntentSuggestions();
  },
});

// 4. Wire MainControls → RouteController
const mainControls = createMainControls(routeFormMount, {
  getVehicleType: () => 'non-sporty',
  onSubmit: (request) => routeController.handleStructuredSubmit(request),
});

// 5. Wire AgentControls → RouteController
const agentControls = createAgentControls(agentMount, {
  onSubmit: (text) => routeController.handleConversationalSubmit(text),
});

// 6. Wire IntentChips → RouteController
const intentSuggestions = createIntentSuggestionsBar({
  container: intentSuggestionsContainer,
  onIntentSelect: (intent) =>
    routeController.handleConversationalSubmit(`make it ${intent}`),
});
```

## Data Flow Sequence

### Structured Route Request

1. Driver fills form, clicks "Find route"
2. `MainControls.onSubmit()` → `routeController.handleStructuredSubmit(request)`
3. RouteController sets `isLoading = true`, clears existing contract
4. `onRouteCleared()` fires → hides intent chips
5. `invokeAgent(payload)` fires API call
6. On success: `currentContract = sanitizeContract(response)`
7. `mapView.setRoute(contract)` renders route
8. `onRouteAvailable()` fires → shows intent chips
9. Reasoning text shown in AgentControls

### Conversational Re-Route

1. Driver types "make it fun" or taps a chip
2. `AgentControls.onSubmit()` → `routeController.handleConversationalSubmit(text)`
3. RouteController reuses `lastOrigin`, `lastDestination`, `lastVehicle`
4. Same API call + render flow as above

## Contract Sanitization

The RouteController strips internal scoring fields before storing the contract:

```javascript
// frontend/src/customer/RouteController.js
export function sanitizeContract(response) {
  if (!response || !response.route) return null;
  const { polyline, waypoints, summary } = response.route;
  return {
    polyline,
    waypoints: waypoints || [],
    summary: summary ? { distance_m: summary.distance_m, duration_s: summary.duration_s } : undefined,
  };
}
```

## AAOS-Specific Considerations

- **Activity lifecycle**: On Android, activities can be destroyed and recreated. Since all state is in-memory, a recreated activity starts fresh. Consider persisting the last origin/destination to `savedInstanceState` for continuity.
- **Configuration changes**: Automotive displays don't typically rotate, but day/night mode changes may trigger activity recreation. The WebView should handle this gracefully.
- **No background state**: The app does not maintain state when backgrounded. Re-foregrounding shows the initial empty state.

## Cross-References

- Component interfaces: [03-frontend-components.md](03-frontend-components.md)
- API contract consumed: [02-api-contract.md](02-api-contract.md)
- AAOS lifecycle handling: [07-aaos-integration.md](07-aaos-integration.md)
