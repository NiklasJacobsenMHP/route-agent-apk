# Design Document: AAOS Navigation APK (Native Kotlin/Compose)

## Overview

This document describes the technical design for a native Android Automotive OS (AAOS) navigation application built with Kotlin and Jetpack Compose. The app replaces the existing WebView-wrapped web frontend with a fully native implementation that integrates deeply with AAOS navigation APIs.

The application is a thin client that communicates with an AWS-hosted Route Shaping Agent for all intelligence (intent parsing, route generation, scoring, reshaping). It renders AI-shaped routes on a native map, exposes navigation state to the vehicle's instrument cluster via CarAppLibrary, and supports voice-driven conversational route refinement.

Key architectural departure from the existing docs: this is NOT a WebView wrapper. It is a ground-up native Kotlin/Compose application using MapLibre Native SDK for Android, OkHttp for networking, and the Android Car App Library for AAOS system integration.

## Architecture

```mermaid
graph TD
    subgraph "AAOS Vehicle"
        A[Compose UI Layer] --> B[ViewModel / State]
        B --> C[RouteRepository]
        B --> D[LocationRepository]
        C --> E[AgentApiService]
        C --> F[PolylineDecoder]
        D --> G[FusedLocationProvider]
        A --> H[MapLibre Native View]
        I[CarAppService] --> J[NavigationManager]
        J --> K[Instrument Cluster]
        B --> I
    end

    subgraph "AWS Cloud"
        E -->|HTTPS POST JSON/SSE| L[API Gateway]
        L --> M[AgentCore Runtime]
        M --> N[IntentParser + LLM]
        M --> O[HERE Routing API]
        M --> P[RouteScorer]
        M --> Q[ResponseBuilder + LLM]
    end

    subgraph "External Services"
        H -->|HTTPS| R[Tile Server OSM/MapTiler]
    end
```


## Sequence Diagrams

### Primary Flow: Route Request

```mermaid
sequenceDiagram
    participant Driver
    participant UI as Compose UI
    participant VM as RouteViewModel
    participant Repo as RouteRepository
    participant API as AgentApiService
    participant Cloud as AWS AgentCore

    Driver->>UI: Enter destination + intent
    UI->>VM: onRouteRequested(origin, dest, intent, vehicle)
    VM->>VM: state = Loading
    VM->>Repo: requestRoute(params)
    Repo->>API: postRouteRequest(payload)
    API->>Cloud: POST {prompt, origin, destination, vehicle}
    Cloud-->>API: SSE/JSON response
    API->>API: parseSSE() / parseJSON()
    API-->>Repo: RouteResponse
    Repo->>Repo: decodePolyline(response.route.polyline)
    Repo-->>VM: RouteResult(polyline, waypoints, summary, rationale)
    VM->>VM: state = Success(route)
    VM->>UI: Recompose with route data
    UI->>UI: Draw route on MapLibre, show summary
    VM->>VM: updateNavigationState()
    VM-->>Driver: Route displayed + rationale shown
```

### Conversational Re-Route Flow

```mermaid
sequenceDiagram
    participant Driver
    participant UI as Compose UI / Voice
    participant VM as RouteViewModel
    participant Repo as RouteRepository
    participant Cloud as AWS AgentCore

    Driver->>UI: "Make it scenic" (voice or chip tap)
    UI->>VM: onConversationalSubmit("make it scenic")
    VM->>VM: state = Loading (retain existing route visually)
    VM->>Repo: requestRoute(lastOrigin, lastDest, newPrompt, lastVehicle)
    Repo->>Cloud: POST {prompt: "make it scenic", origin, destination, vehicle}
    Cloud-->>Repo: New shaped route
    Repo-->>VM: RouteResult
    VM->>VM: state = Success(newRoute)
    VM->>UI: Animate route transition on map
    VM-->>Driver: New route + updated rationale
```


### Place Autocomplete Flow

```mermaid
sequenceDiagram
    participant Driver
    participant UI as Compose TextField
    participant VM as RouteViewModel
    participant Repo as PlaceRepository
    participant API as AgentApiService
    participant Cloud as AWS AgentCore

    Driver->>UI: Types "Munich air"
    UI->>VM: onDestinationQueryChanged("Munich air")
    VM->>VM: Debounce 300ms
    VM->>Repo: searchPlaces(query, locationBias)
    Repo->>API: postAutosuggest({op: "autosuggest", q, at, limit})
    API->>Cloud: POST {op: "autosuggest", q: "Munich air", at: "48.13,11.58", limit: 5}
    Cloud-->>API: {items: [{title, address, position}, ...]}
    API-->>Repo: List<PlaceSuggestion>
    Repo-->>VM: suggestions
    VM->>UI: Show autocomplete dropdown
    Driver->>UI: Selects "Munich Airport"
    UI->>VM: onPlaceSelected(place)
    VM->>VM: destination = "${place.lat},${place.lng}"
```

## Components and Interfaces

### Module Decomposition

```
app/
├── src/main/kotlin/com/routenavigator/aaos/
│   ├── RouteNavigatorApp.kt          // Application class, DI setup
│   ├── MainActivity.kt               // Single Activity, Compose host
│   ├── navigation/
│   │   ├── CarNavigationService.kt   // CarAppService for cluster integration
│   │   └── NavigationStateManager.kt // Manages TBT state for instrument cluster
│   ├── ui/
│   │   ├── theme/
│   │   │   ├── Theme.kt              // Day/night Material3 auto theme
│   │   │   ├── Color.kt
│   │   │   └── Type.kt               // AAOS-compliant typography (24sp+)
│   │   ├── screens/
│   │   │   ├── MapScreen.kt          // Main screen: map + controls overlay
│   │   │   └── SettingsScreen.kt     // Vehicle type, endpoint config
│   │   ├── components/
│   │   │   ├── MapView.kt            // MapLibre AndroidView wrapper
│   │   │   ├── RouteForm.kt          // Origin (GPS auto) + Destination input
│   │   │   ├── AutocompleteDropdown.kt
│   │   │   ├── IntentChipsBar.kt     // Scenic/Fun/Balanced/Comfort
│   │   │   ├── VehicleSelector.kt    // Comfort/Sport toggle
│   │   │   ├── AgentInput.kt         // Voice + text conversational input
│   │   │   ├── RouteSummary.kt       // Distance + duration display
│   │   │   ├── RationaleCard.kt      // Agent reasoning display
│   │   │   └── LoadingOverlay.kt     // Distraction-safe loading state
│   │   └── map/
│   │       ├── MapController.kt      // Route drawing, markers, bounds
│   │       └── RouteAnimator.kt      // Smooth route transition animations
│   ├── data/
│   │   ├── api/
│   │   │   ├── AgentApiService.kt    // OkHttp client, SSE parsing
│   │   │   ├── ApiModels.kt          // Request/response DTOs
│   │   │   └── SSEParser.kt          // Server-Sent Events stream parser
│   │   ├── location/
│   │   │   └── LocationRepository.kt // FusedLocationProvider wrapper
│   │   ├── polyline/
│   │   │   └── FlexPolylineDecoder.kt // HERE Flexible Polyline decoder
│   │   └── repository/
│   │       ├── RouteRepository.kt    // Orchestrates API + decode
│   │       └── PlaceRepository.kt    // Autocomplete queries
│   ├── viewmodel/
│   │   └── RouteViewModel.kt         // UI state holder, coordinates flows
│   └── di/
│       └── AppModule.kt              // Hilt/Koin DI module
```


### Component 1: AgentApiService

**Purpose**: HTTP client that communicates with the AWS AgentCore Runtime endpoint. Handles both JSON and SSE response formats.

```kotlin
interface AgentApiService {
    suspend fun requestRoute(request: RouteRequest): Result<RouteResponse>
    suspend fun searchPlaces(query: String, at: String?, limit: Int = 5): Result<List<PlaceSuggestion>>
}
```

**Responsibilities**:
- POST JSON payloads to the single agent endpoint
- Parse SSE streams (extract last `data:` line, handle double-encoded JSON)
- Parse plain JSON responses
- Map HTTP errors to domain error types
- Enforce 30-second timeout
- Attach authentication headers (Cognito Bearer token)

### Component 2: RouteRepository

**Purpose**: Orchestrates route requests and polyline decoding. Single source of truth for route data.

```kotlin
interface RouteRepository {
    suspend fun requestRoute(
        prompt: String,
        origin: String,
        destination: String,
        vehicle: VehicleProfile?
    ): Result<RouteResult>
}
```

**Responsibilities**:
- Delegates API calls to AgentApiService
- Decodes HERE Flexible Polyline to List<LatLng>
- Sanitizes response (strips scoring internals, keeps only driver-facing fields)
- Maps API error codes to user-friendly error types

### Component 3: RouteViewModel

**Purpose**: Manages UI state, coordinates between location, route data, and navigation state.

```kotlin
class RouteViewModel(
    private val routeRepository: RouteRepository,
    private val placeRepository: PlaceRepository,
    private val locationRepository: LocationRepository,
    private val navigationStateManager: NavigationStateManager
) : ViewModel() {

    val uiState: StateFlow<RouteUiState>
    val suggestions: StateFlow<List<PlaceSuggestion>>
    val currentLocation: StateFlow<LatLng?>

    fun onRouteRequested(destination: String, prompt: String, vehicle: VehicleProfile?)
    fun onConversationalSubmit(text: String)
    fun onIntentChipSelected(intent: IntentType)
    fun onDestinationQueryChanged(query: String)
    fun onPlaceSelected(place: PlaceSuggestion)
    fun onVehicleTypeChanged(type: VehicleType)
}
```

**Responsibilities**:
- Holds reactive UI state as StateFlow
- Debounces autocomplete queries (300ms)
- Retains last origin/destination/vehicle for conversational re-routing
- Updates NavigationStateManager when route changes
- Manages loading/error/success state transitions


### Component 4: CarNavigationService

**Purpose**: AAOS system integration. Registers the app as a navigation provider so the instrument cluster can display turn-by-turn information.

```kotlin
class CarNavigationService : CarAppService() {
    override fun createHostValidator(): HostValidator
    override fun onCreateSession(): Session
}

class NavigationSession : Session() {
    override fun onCreateScreen(intent: Intent): Screen
}
```

**Responsibilities**:
- Declares the app as an AAOS navigation app via CarAppService
- Provides NavigationTemplate screens for distraction-optimized driving mode
- Feeds turn-by-turn instructions to NavigationManager for cluster rendering
- Handles lifecycle (foreground/background, day/night transitions)

### Component 5: NavigationStateManager

**Purpose**: Bridges route data from the ViewModel to the Car App Library's NavigationManager.

```kotlin
class NavigationStateManager(
    private val navigationManager: NavigationManager
) {
    fun startNavigation(route: RouteResult)
    fun updatePosition(currentLocation: LatLng)
    fun stopNavigation()
    fun buildTripStatus(route: RouteResult, position: LatLng): TripStatus
    fun buildNextStep(instructions: List<Instruction>, position: LatLng): Step
}
```

**Responsibilities**:
- Converts RouteResult instructions to Car App Library Step/Maneuver models
- Calculates distance-to-next-turn from current GPS position
- Emits navigation state updates to the instrument cluster
- Handles navigation start/stop lifecycle

### Component 6: MapController

**Purpose**: Encapsulates all MapLibre Native SDK interactions for route rendering.

```kotlin
class MapController(private val mapView: MapLibreMap) {
    fun drawRoute(coordinates: List<LatLng>, style: RouteStyle)
    fun clearRoute()
    fun addMarker(position: LatLng, type: MarkerType, label: String?)
    fun clearMarkers()
    fun fitBounds(coordinates: List<LatLng>, padding: Int)
    fun showUserLocation(position: LatLng)
    fun animateRouteTransition(from: List<LatLng>, to: List<LatLng>)
}
```

**Responsibilities**:
- Adds/removes GeoJSON route line layers
- Places origin/destination markers with distinct styling
- Calculates and animates camera bounds to fit route
- Shows pulsing user location indicator
- Handles day/night map style switching


## Data Models

### Request Models

```kotlin
@Serializable
data class RouteRequest(
    val prompt: String,
    val origin: String,           // "lat,lng"
    val destination: String,      // "lat,lng"
    val vehicle: VehicleProfile? = null
)

@Serializable
data class VehicleProfile(
    val type: VehicleType         // "sporty" or "non-sporty"
)

@Serializable
enum class VehicleType {
    @SerialName("sporty") SPORTY,
    @SerialName("non-sporty") NON_SPORTY
}

@Serializable
data class AutosuggestRequest(
    val op: String = "autosuggest",
    val q: String,
    val at: String? = null,
    val limit: Int = 5
)
```

### Response Models

```kotlin
@Serializable
data class RouteResponse(
    val route: RouteData? = null,
    val shaping: ShapingData? = null,
    val instructions: List<InstructionData> = emptyList(),
    val error: String? = null,
    val message: String? = null,
    @SerialName("partial_response_blocked")
    val partialResponseBlocked: Boolean = false
)

@Serializable
data class RouteData(
    val polyline: String,
    val waypoints: List<WaypointData> = emptyList(),
    val summary: RouteSummaryData? = null
)

@Serializable
data class RouteSummaryData(
    @SerialName("distance_m") val distanceM: Int,
    @SerialName("duration_s") val durationS: Int
)

@Serializable
data class WaypointData(
    val lat: Double,
    val lng: Double,
    val type: String,  // "origin", "destination", "via"
    val name: String? = null
)

@Serializable
data class ShapingData(
    val intent: String,
    @SerialName("assumed_default") val assumedDefault: Boolean = false,
    val rationale: String = ""
)

@Serializable
data class InstructionData(
    val action: String,
    val direction: String? = null,
    val road: String? = null,
    @SerialName("offset_m") val offsetM: Int = 0
)

@Serializable
data class AutosuggestResponse(
    val items: List<PlaceSuggestionData> = emptyList()
)

@Serializable
data class PlaceSuggestionData(
    val id: String,
    val title: String,
    val address: String? = null,
    val position: PositionData? = null
)

@Serializable
data class PositionData(
    val lat: Double,
    val lng: Double
)
```


### Domain Models (UI Layer)

```kotlin
data class RouteResult(
    val polylinePoints: List<LatLng>,
    val waypoints: List<Waypoint>,
    val summary: RouteSummary,
    val rationale: String,
    val instructions: List<Instruction>
)

data class LatLng(val lat: Double, val lng: Double)

data class Waypoint(
    val position: LatLng,
    val type: WaypointType,
    val name: String? = null
)

enum class WaypointType { ORIGIN, DESTINATION, VIA }

data class RouteSummary(
    val distanceM: Int,
    val durationS: Int
) {
    val formattedDistance: String get() = when {
        distanceM >= 100_000 -> "${distanceM / 1000} km"
        distanceM >= 1000 -> "${"%.1f".format(distanceM / 1000.0)} km"
        else -> "$distanceM m"
    }
    val formattedDuration: String get() = when {
        durationS < 60 -> "< 1 min"
        durationS < 3600 -> "${durationS / 60} min"
        else -> "${durationS / 3600} h ${(durationS % 3600) / 60} min"
    }
}

data class Instruction(
    val action: String,
    val direction: String?,
    val road: String?,
    val offsetM: Int
)

data class PlaceSuggestion(
    val id: String,
    val title: String,
    val address: String?,
    val position: LatLng?
)

enum class IntentType(val label: String, val prompt: String) {
    SCENIC("Scenic", "make it scenic"),
    FUN("Fun", "make it fun"),
    BALANCED("Balanced", "make it balanced"),
    COMFORT("Comfort", "make it comfortable")
}
```

### UI State Model

```kotlin
sealed interface RouteUiState {
    data object Idle : RouteUiState
    data object Loading : RouteUiState
    data class Success(
        val route: RouteResult,
        val showIntentChips: Boolean = true
    ) : RouteUiState
    data class Error(
        val type: RouteErrorType,
        val message: String
    ) : RouteUiState
}

enum class RouteErrorType {
    NETWORK_ERROR,
    NO_ROUTE_FOUND,
    INVALID_INPUT,
    SERVER_ERROR
}
```

**Validation Rules**:
- `origin` and `destination` must be non-empty "lat,lng" format strings
- `prompt` must be non-empty for route requests
- `vehicle.type` must be either "sporty" or "non-sporty"
- Autocomplete `q` must be at least 2 characters before querying


## Key Functions with Formal Specifications

### Function 1: FlexPolylineDecoder.decode()

```kotlin
object FlexPolylineDecoder {
    fun decode(encoded: String): List<LatLng>
}
```

**Preconditions:**
- `encoded` is a non-empty string conforming to HERE Flexible Polyline encoding
- String contains only valid base64-like characters from the Flexible Polyline alphabet

**Postconditions:**
- Returns a non-empty list of LatLng points
- Each LatLng has lat in [-90, 90] and lng in [-180, 180]
- Point order matches the encoded sequence exactly (no reordering)
- Decoding is deterministic: same input always produces same output
- HERE uses [lat, lng] order internally; output LatLng preserves this

**Loop Invariants:**
- At each iteration, the accumulated lat/lng deltas form valid coordinates
- The character index advances by exactly the number of chars consumed per value

### Function 2: SSEParser.parse()

```kotlin
object SSEParser {
    fun parse(rawText: String): RouteResponse
}
```

**Preconditions:**
- `rawText` is a non-empty string (may be JSON or SSE format)
- If SSE: contains at least one line starting with "data: "

**Postconditions:**
- Returns a valid RouteResponse (possibly with `error` field set)
- Handles double-encoded JSON (data: "{ ... }" where first parse yields a string)
- If multiple `data:` lines exist, uses the last one (agent streams chunks)
- Throws ParseException only if no valid JSON can be extracted

### Function 3: RouteRepository.requestRoute()

```kotlin
suspend fun requestRoute(
    prompt: String,
    origin: String,
    destination: String,
    vehicle: VehicleProfile?
): Result<RouteResult>
```

**Preconditions:**
- `prompt` is non-empty
- `origin` is a valid "lat,lng" coordinate string
- `destination` is a valid "lat,lng" coordinate string
- Network connectivity is available

**Postconditions:**
- On success: returns Result.success with a fully populated RouteResult
- On API error: returns Result.failure with a mapped RouteException
- The polyline is decoded to LatLng points before returning
- Internal scoring fields (weights, scores, degraded) are stripped
- Only driver-facing data propagates: polyline points, waypoints, summary, rationale, instructions

### Function 4: NavigationStateManager.buildNextStep()

```kotlin
fun buildNextStep(
    instructions: List<Instruction>,
    currentPosition: LatLng,
    routePoints: List<LatLng>
): Step?
```

**Preconditions:**
- `instructions` is non-empty (at least depart + arrive)
- `currentPosition` is a valid GPS coordinate
- `routePoints` is the decoded polyline (non-empty, matching instruction offsets)

**Postconditions:**
- Returns the next upcoming instruction as a Car App Library Step
- Distance-to-next-turn is calculated from current position to the instruction's offset point
- Returns null if the driver has passed the last instruction (arrived)
- Maneuver type is mapped from instruction action/direction to CarApp Maneuver enum


## Algorithmic Pseudocode

### SSE Response Parsing Algorithm

```kotlin
fun parseAgentResponse(responseBody: String, contentType: String): RouteResponse {
    // Determine format from content type
    val rawJson: String = when {
        contentType.contains("text/event-stream") -> extractLastSSEData(responseBody)
        contentType.contains("application/json") -> responseBody
        else -> tryExtractJSON(responseBody)
    }

    // Handle double-encoded JSON (agent may yield: data: "{ ... }")
    var parsed = Json.decodeFromString<JsonElement>(rawJson)
    if (parsed is JsonPrimitive && parsed.isString) {
        parsed = Json.decodeFromString<JsonElement>(parsed.content)
    }

    return Json.decodeFromJsonElement<RouteResponse>(parsed)
}

private fun extractLastSSEData(text: String): String {
    var lastData = ""
    for (line in text.lines()) {
        if (line.startsWith("data: ")) {
            lastData = line.removePrefix("data: ")
        }
    }
    if (lastData.isEmpty()) throw ParseException("No data: lines in SSE response")
    return lastData
}
```

**Preconditions:**
- responseBody is non-empty
- contentType is available from the HTTP response headers

**Postconditions:**
- Returns a valid RouteResponse object
- Correctly handles SSE, plain JSON, and double-encoded responses
- Uses the LAST data: line when multiple exist (streaming chunks)

### HERE Flexible Polyline Decoding Algorithm

```kotlin
fun decodeFlexPolyline(encoded: String): List<LatLng> {
    // Header: first char encodes precision and third dimension info
    var index = 0
    val (precision, thirdDimPrecision, thirdDimType) = decodeHeader(encoded, index)
    index = headerLength

    val multiplier = 10.0.pow(precision)
    val points = mutableListOf<LatLng>()
    var lat = 0L
    var lng = 0L

    // Decode delta-encoded coordinate pairs
    while (index < encoded.length) {
        val (latDelta, newIdx1) = decodeSignedValue(encoded, index)
        index = newIdx1
        val (lngDelta, newIdx2) = decodeSignedValue(encoded, index)
        index = newIdx2

        // Skip third dimension if present
        if (thirdDimType != 0) {
            val (_, newIdx3) = decodeSignedValue(encoded, index)
            index = newIdx3
        }

        lat += latDelta
        lng += lngDelta
        points.add(LatLng(lat / multiplier, lng / multiplier))
    }

    return points
}

private fun decodeSignedValue(encoded: String, startIndex: Int): Pair<Long, Int> {
    var index = startIndex
    var result = 0L
    var shift = 0

    // Variable-length quantity decoding
    do {
        val char = DECODING_TABLE[encoded[index].code - 45]
        index++
        result = result or ((char.toLong() and 0x1F) shl shift)
        shift += 5
    } while (char and 0x20 != 0)

    // ZigZag decode: restore sign
    val value = if (result and 1L != 0L) (result shr 1).inv() else result shr 1
    return Pair(value, index)
}
```

**Preconditions:**
- encoded string uses HERE Flexible Polyline format (header + base64-like chars)
- Encoding precision is embedded in the header (typically 5 = 10^-5 degrees)

**Postconditions:**
- Returns coordinates in (lat, lng) order matching HERE's convention
- Coordinates are within valid geographic bounds
- Empty input returns empty list

**Loop Invariants:**
- `lat` and `lng` accumulate signed deltas; at each step they represent the absolute coordinate of the last decoded point
- `index` always advances (no infinite loop possible since each value consumes at least one char)


### Navigation State Machine

```kotlin
// State machine for the route UI
sealed interface RouteUiState {
    object Idle : RouteUiState                    // No route, no request
    object Loading : RouteUiState                 // Request in-flight
    data class Success(val route: RouteResult) : RouteUiState  // Route displayed
    data class Error(val type: RouteErrorType, val message: String) : RouteUiState
}

// Valid transitions:
// Idle → Loading         (user submits route request)
// Loading → Success      (API returns valid route)
// Loading → Error        (API error or network failure)
// Loading → Idle         (request cancelled)
// Success → Loading      (user requests re-route or conversational refinement)
// Error → Loading        (user retries)
// Error → Idle           (user clears/starts over)

fun transition(current: RouteUiState, event: RouteEvent): RouteUiState = when (event) {
    is RouteEvent.RequestStarted -> RouteUiState.Loading
    is RouteEvent.RouteReceived -> RouteUiState.Success(event.route)
    is RouteEvent.RequestFailed -> RouteUiState.Error(event.type, event.message)
    is RouteEvent.Cleared -> RouteUiState.Idle
}
```

**Preconditions:**
- State transitions are always triggered by explicit events
- No implicit state changes from external sources

**Postconditions:**
- State is always one of the four variants
- Loading prevents concurrent requests (isLoading guard in ViewModel)
- Success always contains a fully populated RouteResult
- Error always contains a user-friendly message (no technical details)

## Example Usage

### Compose Screen Structure

```kotlin
@Composable
fun MapScreen(viewModel: RouteViewModel = hiltViewModel()) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val suggestions by viewModel.suggestions.collectAsStateWithLifecycle()
    val currentLocation by viewModel.currentLocation.collectAsStateWithLifecycle()

    Box(modifier = Modifier.fillMaxSize()) {
        // Full-screen map
        MapView(
            route = (uiState as? RouteUiState.Success)?.route,
            currentLocation = currentLocation,
            modifier = Modifier.fillMaxSize()
        )

        // Controls overlay (side panel on wide automotive display)
        ControlsPanel(
            modifier = Modifier
                .align(Alignment.CenterEnd)
                .width(400.dp)
                .fillMaxHeight()
        ) {
            RouteForm(
                currentLocation = currentLocation,
                suggestions = suggestions,
                onDestinationQueryChanged = viewModel::onDestinationQueryChanged,
                onPlaceSelected = viewModel::onPlaceSelected,
                onSubmit = { dest, prompt ->
                    viewModel.onRouteRequested(dest, prompt, null)
                }
            )

            VehicleSelector(
                onVehicleChanged = viewModel::onVehicleTypeChanged
            )

            when (val state = uiState) {
                is RouteUiState.Loading -> LoadingOverlay()
                is RouteUiState.Success -> {
                    RouteSummary(summary = state.route.summary)
                    RationaleCard(text = state.route.rationale)
                    IntentChipsBar(
                        onChipSelected = viewModel::onIntentChipSelected
                    )
                }
                is RouteUiState.Error -> ErrorCard(message = state.message)
                else -> {}
            }

            AgentInput(
                onSubmit = viewModel::onConversationalSubmit
            )
        }
    }
}
```


### API Service Usage

```kotlin
// Using the AgentApiService
class RouteRepositoryImpl(
    private val api: AgentApiService,
    private val decoder: FlexPolylineDecoder
) : RouteRepository {

    override suspend fun requestRoute(
        prompt: String,
        origin: String,
        destination: String,
        vehicle: VehicleProfile?
    ): Result<RouteResult> = runCatching {
        val request = RouteRequest(prompt, origin, destination, vehicle)
        val response = api.requestRoute(request).getOrThrow()

        if (response.error != null) {
            throw RouteException(mapErrorType(response.error), response.message ?: "")
        }

        val route = response.route ?: throw RouteException(RouteErrorType.NO_ROUTE_FOUND, "")
        val points = decoder.decode(route.polyline)

        RouteResult(
            polylinePoints = points,
            waypoints = route.waypoints.map { it.toDomain() },
            summary = route.summary?.toDomain() ?: throw RouteException(
                RouteErrorType.SERVER_ERROR, "Missing summary"
            ),
            rationale = response.shaping?.rationale ?: "",
            instructions = response.instructions.map { it.toDomain() }
        )
    }
}
```

### Voice Input Integration

```kotlin
@Composable
fun AgentInput(onSubmit: (String) -> Unit) {
    var text by remember { mutableStateOf("") }
    var isListening by remember { mutableStateOf(false) }
    val speechRecognizer = rememberSpeechRecognizer()

    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically
    ) {
        TextField(
            value = text,
            onValueChange = { text = it },
            placeholder = { Text("Refine your route...") },
            modifier = Modifier.weight(1f),
            singleLine = true,
            keyboardActions = KeyboardActions(onDone = {
                if (text.isNotBlank()) {
                    onSubmit(text)
                    text = ""
                }
            })
        )

        IconButton(onClick = {
            if (isListening) {
                speechRecognizer.stop()
                isListening = false
            } else {
                speechRecognizer.start { result ->
                    onSubmit(result)
                    isListening = false
                }
                isListening = true
            }
        }) {
            Icon(
                imageVector = if (isListening) Icons.Default.MicOff else Icons.Default.Mic,
                contentDescription = if (isListening) "Stop listening" else "Voice input"
            )
        }
    }
}
```


## Correctness Properties

### Property 1: Polyline Decode Fidelity
∀ encoded polyline `p` received from the agent, `decode(p)` produces the exact same coordinate sequence that the web frontend's `@here/flexpolyline` library produces for `p`. No lossy transformation occurs.
**Validates: Requirements 1.3**

### Property 2: Response Sanitization
∀ API responses `r`, the domain model exposed to the UI never contains `shaping.weights`, `shaping.scores`, or `shaping.degraded`. Only `rationale`, `polyline`, `waypoints`, `summary`, and `instructions` propagate.
**Validates: Requirements 1.6**

### Property 3: State Machine Validity
The UI state is always exactly one of {Idle, Loading, Success, Error}. No concurrent requests are possible (Loading blocks further submissions until resolved).
**Validates: Requirements 9.3**

### Property 4: Coordinate Format Consistency
All coordinates exchanged with the API use "lat,lng" string format. MapLibre rendering uses LatLng(lat, lng). No lat/lng transposition occurs in the pipeline.
**Validates: Requirements 1.2**

### Property 5: Navigation State Synchronization
When a route is active, the NavigationStateManager emits turn-by-turn steps to the instrument cluster that match the instructions in the current RouteResult. Clearing or replacing a route immediately stops the previous navigation session.
**Validates: Requirements 6.2, 6.3**

### Property 6: Autocomplete Isolation
Place autocomplete queries are debounced (300ms) and cancellable. A newer query always supersedes an older one (no race condition where stale results overwrite fresh ones).
**Validates: Requirements 3.2, 3.3**

### Property 7: Intent Chip Idempotency
Selecting an intent chip while a route modification is in-flight is blocked. Only one conversational re-route request can be active at a time.
**Validates: Requirements 2.2**

### Property 8: GPS Origin Auto-Fill
When GPS is available, the origin field is populated with the current coordinate. The origin is always sent as a "lat,lng" string, never as a place name.
**Validates: Requirements 1.2**

## Error Handling

### Error Scenario 1: Network Timeout

**Condition**: Agent endpoint does not respond within 30 seconds
**Response**: Show "Couldn't reach the route service. Check your connection." in the error card
**Recovery**: User can retry the same request; the form state is preserved

### Error Scenario 2: Agent Returns Error

**Condition**: Response contains `error` field (e.g., "empty_intent", "route_retrieval_failed", "missing_coordinates")
**Response**: Map error codes to user-friendly messages:
- `empty_intent` → "Tell me what kind of drive you'd like."
- `route_retrieval_failed` → "Couldn't find a route between those points."
- `missing_coordinates` → "Please select a destination first."
- `intent_parse_failed` → "I didn't understand that. Try something like 'scenic' or 'fun'."
**Recovery**: User corrects input and resubmits

### Error Scenario 3: GPS Unavailable

**Condition**: FusedLocationProvider returns null or permission denied
**Response**: Origin field remains empty; user must enter origin manually
**Recovery**: Graceful degradation — autocomplete still works without location bias

### Error Scenario 4: SSE Parse Failure

**Condition**: Response body cannot be parsed as JSON or SSE
**Response**: Generic "Something went wrong. Please try again."
**Recovery**: Log the raw response for debugging; user retries


## Testing Strategy

### Unit Testing Approach

- **FlexPolylineDecoder**: Test against known encoded/decoded pairs from the HERE specification. Verify boundary conditions (empty string, single point, max precision).
- **SSEParser**: Test all three response formats (pure JSON, SSE with single data line, SSE with multiple data lines, double-encoded JSON).
- **RouteViewModel**: Test state transitions with fake repositories. Verify loading/success/error states, debounce behavior, intent chip blocking.
- **NavigationStateManager**: Test instruction-to-Step mapping, distance calculation, edge cases (arrived, off-route).
- **Data model mapping**: Verify sanitization strips internal fields, handles null optionals gracefully.

### Property-Based Testing Approach

**Property Test Library**: Kotest with property-based testing (io.kotest:kotest-property)

- **Polyline roundtrip**: For any valid list of coordinates, encoding then decoding produces the original coordinates within precision tolerance.
- **State machine coverage**: For any random sequence of events, the state machine never enters an invalid state and always terminates in a valid state.
- **Coordinate format**: For any lat in [-90, 90] and lng in [-180, 180], formatting to "lat,lng" and parsing back yields the original values.

### Integration Testing Approach

- **API integration**: Use MockWebServer to simulate agent responses (success, error, SSE, timeout). Verify end-to-end from ViewModel through to UI state.
- **MapLibre rendering**: Instrumented tests on an emulator verifying route layers are added/removed correctly.
- **CarAppLibrary**: Test NavigationSession lifecycle with the Car App testing library (androidx.car.app:app-testing).

## Performance Considerations

- **Startup time**: Use a splash screen while the map initializes. MapLibre tile loading should not block UI interaction.
- **Route rendering latency**: Target < 100ms from API response received to route drawn on map. Polyline decoding is O(n) and lightweight.
- **Memory**: MapLibre Native is memory-efficient compared to WebView + MapLibre GL JS. Target < 150MB total app memory.
- **API response time**: The agent takes 5–12s for scenic/fun routes. Show loading state immediately; keep UI responsive throughout.
- **Autocomplete responsiveness**: 300ms debounce + 30-second timeout. Cancel in-flight queries when new input arrives.

## Security Considerations

- **No secrets on device**: HERE API key remains server-side. The app only holds a Cognito session token.
- **Transport security**: HTTPS only; `android:usesCleartextTraffic="false"`. Consider certificate pinning for the agent endpoint.
- **Token storage**: Cognito tokens stored in Android Keystore, not SharedPreferences.
- **No PII persistence**: GPS coordinates are transient (used for routing, never stored). Text input is ephemeral.
- **Input validation**: All user input is validated before sending to the API. Coordinates are validated as parseable floats.

## Dependencies

| Dependency | Purpose | Version |
|-----------|---------|---------|
| `org.jetbrains.kotlin:kotlin-stdlib` | Language runtime | 1.9.x |
| `androidx.compose.ui:ui` | UI framework | BOM 2024.x |
| `androidx.compose.material3:material3` | Material Design 3 | via BOM |
| `androidx.lifecycle:lifecycle-viewmodel-compose` | ViewModel integration | 2.7.x |
| `androidx.car.app:app` | Car App Library (AAOS navigation) | 1.4.x |
| `org.maplibre.gl:android-sdk` | MapLibre Native Android | 11.x |
| `com.squareup.okhttp3:okhttp` | HTTP client with SSE support | 4.12.x |
| `org.jetbrains.kotlinx:kotlinx-serialization-json` | JSON serialization | 1.6.x |
| `com.google.dagger:hilt-android` | Dependency injection | 2.50.x |
| `com.google.android.gms:play-services-location` | Fused location provider | 21.x |
| `io.kotest:kotest-property` | Property-based testing | 5.8.x |
| `com.squareup.okhttp3:mockwebserver` | API mocking in tests | 4.12.x |
| `androidx.car.app:app-testing` | Car App Library test support | 1.4.x |

## AAOS-Specific Design Decisions

### Why Native Kotlin/Compose Instead of WebView

The existing docs describe a WebView wrapper approach. This design intentionally departs from that:

1. **Navigation system integration**: CarAppLibrary requires a native CarAppService. A WebView cannot register as a navigation provider or feed turn-by-turn to the instrument cluster.
2. **Performance**: Native MapLibre SDK is more performant on automotive GPUs than WebGL in a WebView.
3. **Voice integration**: Android's native SpeechRecognizer integrates directly with AAOS voice infrastructure.
4. **Distraction compliance**: Compose with Material3 automotive guidelines is purpose-built for AAOS UX restrictions.
5. **Lifecycle management**: Native Activity/ViewModel lifecycle integrates properly with AAOS process management.

### Distraction Optimization Strategy

- Touch targets: minimum 76×76 dp
- Typography: 24sp primary, 20sp secondary
- Intent chips and buttons are always visible (no scrolling required to reach core actions)
- Loading states use subtle pulsing animation (not full-screen blocking)
- When driving: disable keyboard text input, promote voice input
- Route summary and rationale use large, glanceable text

### Day/Night Theme

Material3's dynamic theming with `isSystemInDarkTheme()` integrates directly with AAOS UiModeManager. The app automatically switches themes based on system configuration (ambient light sensor / time of day).

### CarAppService Registration

The app registers as a navigation app in AndroidManifest.xml:

```xml
<service
    android:name=".navigation.CarNavigationService"
    android:exported="true">
    <intent-filter>
        <action android:name="androidx.car.app.CarAppService" />
        <category android:name="androidx.car.app.category.NAVIGATION" />
    </intent-filter>
</service>
```

This enables:
- Instrument cluster rendering of navigation state
- System-level navigation intent handling
- Integration with AAOS navigation focus management
