# State Management — AAOS Route Navigator APK

## Overview

The application maintains all state in-memory using a Hilt-injected `RouteViewModel` and Kotlin `StateFlow`. There is no external state library, no persistence (SharedPreferences, Room, DataStore), and no browser storage. State resets completely on process death / activity recreation.

> Note: a previous revision held state in JavaScript closures inside a WebView (`RouteController.js`, etc.). That model has been replaced by the Compose + ViewModel architecture described here.

## State Ownership Model

`RouteViewModel` is the single owner of request lifecycle and route state. Composables observe its `StateFlow`s and dispatch user actions back as method calls. Cross-cutting concerns (cluster navigation) are delegated to `NavigationStateManager`.

### RouteViewModel — Central State Owner

```kotlin
// android/app/src/main/kotlin/.../viewmodel/RouteViewModel.kt
@HiltViewModel
class RouteViewModel @Inject constructor(
    private val routeRepository: RouteRepository,
    private val placeRepository: PlaceRepository,
    private val locationRepository: LocationRepository,
    private val navigationStateManager: NavigationStateManager
) : ViewModel() {

    val uiState: StateFlow<RouteUiState>             // Idle | Loading | Success | Error
    val suggestions: StateFlow<List<PlaceSuggestion>> // autocomplete results
    val currentLocation: StateFlow<LatLng?>           // GPS position (origin source)

    // Retained across re-routes for intent chips:
    private var lastOrigin: String? = null
    private var lastDestination: String? = null
    private var selectedDestinationCoordinate: LatLng? = null
    private var autocompleteJob: Job? = null
}
```

### UI State Machine (`RouteUiState`)

```kotlin
sealed interface RouteUiState {
    data object Idle : RouteUiState
    data object Loading : RouteUiState
    data class Success(val route: RouteResult, val showIntentChips: Boolean = true) : RouteUiState
    data class Error(val type: RouteErrorType, val message: String) : RouteUiState
}
```

Transitions:
- `Idle/Success/Error` → `Loading` → `Success` (route found)
- `Idle/Success/Error` → `Loading` → `Error` (failure or 30 s timeout)

### Map Render State

`RouteMapView` is a stateless consumer: it reacts to `routeResult` and `userLocation` via `LaunchedEffect` and delegates all drawing to `MapController`. It computes no geometry itself — it renders strictly from the `RouteResult`.

### Destination Input State

The destination text is local Compose state (`remember { mutableStateOf("") }`) in `MapScreen`. The selected coordinate is held in the ViewModel and cleared whenever the user edits the field, preventing stale coordinates from being sent.

### Autocomplete State

Debounced (300 ms) in the ViewModel via a cancellable `autocompleteJob`; queries shorter than 3 characters clear the suggestions list.

## Wiring Pattern (Hilt + Compose)

There is no manual `main.js`-style wiring. Hilt provides dependencies; Compose wires UI to the ViewModel:

```kotlin
// MainActivity → MapScreen
setContent { RouteNavigatorTheme { MapScreen() } }

// MapScreen obtains the ViewModel and collects state
@Composable
fun MapScreen(viewModel: RouteViewModel = hiltViewModel()) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val suggestions by viewModel.suggestions.collectAsStateWithLifecycle()
    val currentLocation by viewModel.currentLocation.collectAsStateWithLifecycle()
    // ...
}
```

Dependency bindings live in `di/AppModule.kt` (`OkHttpClient`, `Json`, agent endpoint) and `BindingsModule` (repository/service interface bindings).

## Data Flow Sequence

### Route Request

1. Driver enters a destination (or picks an autocomplete suggestion) and submits (IME "Go").
2. `MapScreen` calls `viewModel.onRouteRequested(dest, "route to destination")`.
3. ViewModel uses current GPS as origin, sets `Loading`, and guards against concurrent requests.
4. `routeRepository.requestRoute(...)` runs under a 30 s timeout.
5. On success: `lastOrigin`/`lastDestination` are retained and `uiState = Success(route)`.
6. `RouteMapView` draws the route/markers and fits bounds; `NavigationStateManager.startNavigation` runs.

### Intent Chip Re-Route

1. Driver taps a chip (Scenic/Fun/Balanced/Comfort).
2. `viewModel.onIntentChipSelected(intent)` reuses `lastOrigin`/`lastDestination` (no-op if none).
3. Re-routes with `intent.prompt` through the same request flow.

## Contract Sanitization (by construction)

There is no explicit sanitizer function. The Kotlin `ShapingData` model only deserializes `intent`, `assumed_default`, and `rationale`; the JSON parser uses `ignoreUnknownKeys = true`. `RouteRepository` maps only driver-facing fields into `RouteResult`, so internal `shaping.scores`/`shaping.weights` never reach the UI.

## AAOS-Specific Considerations

- **Activity lifecycle**: Compose + ViewModel survive configuration changes; the ViewModel is cleared (and cluster navigation stopped) when the activity is finally destroyed (`onCleared`).
- **Process death**: All state is in-memory, so a fresh process starts at `Idle`. Consider `SavedStateHandle` if last-destination continuity becomes a requirement.
- **Cluster sync**: `RouteViewModel` observes `uiState` to start/stop `NavigationStateManager`, and forwards each GPS update for distance-to-next-turn.

## Cross-References

- Component interfaces: [03-frontend-components.md](03-frontend-components.md)
- API contract consumed: [02-api-contract.md](02-api-contract.md)
- AAOS lifecycle handling: [07-aaos-integration.md](07-aaos-integration.md)
