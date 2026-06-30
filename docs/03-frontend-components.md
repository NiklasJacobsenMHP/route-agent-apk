# Frontend Components — AAOS Route Navigator APK

## Overview

The frontend is a **native Android app written in Kotlin with Jetpack Compose**. UI is built from `@Composable` functions; state flows from a single `RouteViewModel` (Hilt-injected) down to the composables via Kotlin `StateFlow`. There is no web framework, no WebView, and no browser storage — state lives in the ViewModel and is lost on process death.

> Note: earlier revisions of this project used a Vanilla-JS SPA inside a WebView (factory-function components, `RouteController.js`, `IntentSuggestionsBar.js`, etc.). That frontend has been **replaced** by the native Compose app described here.

## Component Hierarchy

```
MainActivity (@AndroidEntryPoint, setContent)
└── RouteNavigatorTheme (Material3)
    └── MapScreen (Composable, hiltViewModel())
        ├── RouteMapView (MapLibre Native via AndroidView)
        └── side panel (Surface, 400dp, CenterStart)
            ├── OutlinedTextField (destination input)
            ├── AutocompleteDropdown
            ├── LoadingOverlay        (Loading state)
            ├── RouteSummaryCard      (Success state)
            ├── RationaleCard         (Success state)
            ├── IntentChipsBar        (Success state)
            └── ErrorCard             (Error state)

RouteViewModel (@HiltViewModel — state owner)
NavigationStateManager (instrument-cluster bridge)
```

## MainActivity

`ComponentActivity` annotated `@AndroidEntryPoint`. Enables edge-to-edge and sets the Compose content to `MapScreen()` wrapped in `RouteNavigatorTheme`. No XML layouts.

```kotlin
// android/app/src/main/kotlin/.../MainActivity.kt
@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { RouteNavigatorTheme { MapScreen() } }
    }
}
```

## MapScreen

The single screen. A full-screen map layer with a 400 dp side panel overlaid on the left. Collects `uiState`, `suggestions`, and `currentLocation` from the ViewModel with `collectAsStateWithLifecycle()`. The destination text field is local Compose state; origin is always the GPS position (there is no origin field).

```kotlin
// android/app/src/main/kotlin/.../ui/screens/MapScreen.kt
@Composable
fun MapScreen(viewModel: RouteViewModel = hiltViewModel()) { ... }
```

State-dependent content in the side panel switches on the sealed `RouteUiState`:
- `Idle` — nothing below the input
- `Loading` — `LoadingOverlay`
- `Success` — `RouteSummaryCard`, `RationaleCard`, and (if `showIntentChips`) `IntentChipsBar`
- `Error` — `ErrorCard` with a Retry affordance (input stays editable)

## RouteMapView + MapController

`RouteMapView` wraps MapLibre Native's `MapView` in an `AndroidView` and manages its lifecycle by forwarding `Lifecycle` events. It reacts to `routeResult` and `userLocation` changes via `LaunchedEffect`, delegating drawing to `MapController`.

```kotlin
// android/app/src/main/kotlin/.../ui/map/MapView.kt
@Composable
fun RouteMapView(
    modifier: Modifier = Modifier,
    routeResult: RouteResult? = null,
    userLocation: LatLng? = null,
    onMapReady: ((MapController) -> Unit)? = null
)
```

`MapController` owns the GeoJSON sources/layers:
- `drawRoute(points)` / `clearRoute()` — route `LineLayer`
- `addMarkers(waypoints)` / `clearMarkers()` — origin/destination/via `SymbolLayer` (colored circle bitmaps)
- `showUserLocation(position)` — pulsing GPS indicator (`ValueAnimator`)
- `fitBounds(points, animate)` — eased camera framing; `animate=false` honors reduced-motion
- `clearAll()` / `onDestroy()` — teardown

The map style is loaded from MapLibre demo tiles (`https://demotiles.maplibre.org/style.json`); the route line is Material Blue (`#2196F3`).

### Polyline Decoding

HERE Flexible Polyline decoding is implemented in-app (no JS `@here/flexpolyline` dependency):

```kotlin
// android/app/src/main/kotlin/.../data/polyline/FlexPolylineDecoder.kt
object FlexPolylineDecoder {
    fun decode(encoded: String): List<LatLng> { ... }
}
```

## Destination Input + AutocompleteDropdown

The destination `OutlinedTextField` lives directly in `MapScreen`. On each change it calls `viewModel.clearSelectedDestination()` and `viewModel.onDestinationQueryChanged(text)` (debounced in the ViewModel). Pressing the IME "Go" action triggers a route request.

`AutocompleteDropdown` renders up to 5 `PlaceSuggestion`s in a `Card`/`LazyColumn`. Tapping one calls `onPlaceSelected`, which stores the coordinate and fills the field with the place title.

```kotlin
// android/app/src/main/kotlin/.../ui/components/AutocompleteDropdown.kt
@Composable
fun AutocompleteDropdown(
    suggestions: List<PlaceSuggestion>,
    onPlaceSelected: (PlaceSuggestion) -> Unit,
    modifier: Modifier = Modifier
)
```

Suggestions are fetched through the agent endpoint (`{op: 'autosuggest'}`) — the HERE API key never reaches the client.

## IntentChipsBar

A `FlowRow` of `FilterChip`s shown after a route exists. It renders `IntentType.entries`, so the chips are driven by the `IntentType` enum (Scenic, Fun, Balanced, Comfort). Selecting a chip calls `viewModel.onIntentChipSelected(intent)`, which re-routes using the chip's conversational `prompt` and the retained origin/destination.

```kotlin
// android/app/src/main/kotlin/.../ui/components/IntentChipsBar.kt
@Composable
fun IntentChipsBar(
    isLoading: Boolean,
    onChipSelected: (IntentType) -> Unit,
    modifier: Modifier = Modifier
)

// android/app/src/main/kotlin/.../data/api/ApiModels.kt
enum class IntentType(val label: String, val prompt: String) {
    SCENIC("Scenic", "make it scenic"),
    FUN("Fun", "make it fun"),
    BALANCED("Balanced", "make it balanced"),
    COMFORT("Comfort", "make it comfortable")
}
```

## RouteSummaryCard + RationaleCard

`RouteSummaryCard` shows formatted distance and duration (from `RouteSummary.formattedDistance` / `formattedDuration`). `RationaleCard` shows the agent's driver-facing rationale text and renders nothing when the rationale is blank.

## LoadingOverlay + ErrorCard

`LoadingOverlay` is a centered `CircularProgressIndicator` with "Finding your route…". `ErrorCard` maps a `RouteErrorType` to a calm message and shows a 76 dp-tall Retry button; the destination input remains usable.

## RouteViewModel

The single owner of request state and orchestration, `@HiltViewModel`. Exposes `StateFlow`s for `uiState` (`RouteUiState`), `suggestions`, and `currentLocation`.

```kotlin
// android/app/src/main/kotlin/.../viewmodel/RouteViewModel.kt
@HiltViewModel
class RouteViewModel @Inject constructor(
    private val routeRepository: RouteRepository,
    private val placeRepository: PlaceRepository,
    private val locationRepository: LocationRepository,
    private val navigationStateManager: NavigationStateManager
) : ViewModel()
```

Responsibilities:
- `onRouteRequested(destination, prompt)` — uses current GPS as origin, guards concurrent requests, applies a 30 s timeout, retains origin/destination on success
- `onIntentChipSelected(intent)` — re-routes with the chip prompt reusing the retained origin/destination (no-op if no prior route)
- `onDestinationQueryChanged` / `onPlaceSelected` — 300 ms debounced autocomplete and coordinate selection
- Collects `locationRepository.currentLocation` and forwards positions to `NavigationStateManager`
- Drives cluster navigation on `Success`/`Idle` transitions

### State Machine (`RouteUiState`)

```kotlin
sealed interface RouteUiState {
    data object Idle : RouteUiState
    data object Loading : RouteUiState
    data class Success(val route: RouteResult, val showIntentChips: Boolean = true) : RouteUiState
    data class Error(val type: RouteErrorType, val message: String) : RouteUiState
}
```

## Data Layer (repositories)

- `RouteRepository` — builds the `RouteRequest` (vehicle hardcoded to `non-sporty`), calls `AgentApiService`, decodes the polyline, and maps the contract to `RouteResult`. Internal scoring fields are not modeled — only driver-facing data propagates.
- `PlaceRepository` — autosuggest queries.
- `LocationRepository` — wraps `FusedLocationProviderClient` as a `Flow<LatLng?>`; emits null when permission is missing. Formats coordinates as `"lat,lng"` for the API.
- `AgentApiService` — OkHttp `POST` to the agent endpoint; routes responses through `SSEParser`.

## AAOS Cluster Integration

`NavigationStateManager` converts `RouteResult.instructions` into Car App Library `Step`/`Maneuver`/`Trip` models and pushes them to the instrument cluster via `NavigationManager`. `CarNavigationService` (a `CarAppService`) provides the navigation session. If `NavigationManager` is unavailable, in-app navigation continues without error.

## Cross-References

- Entry point wiring & state: [05-state-management.md](05-state-management.md)
- API integration: [02-api-contract.md](02-api-contract.md)
- Map / networking layer: [04-networking-layer.md](04-networking-layer.md)
- AAOS-specific adaptations: [07-aaos-integration.md](07-aaos-integration.md)
