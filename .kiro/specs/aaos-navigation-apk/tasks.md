# Implementation Plan: AAOS Navigation APK (Hackathon)

## Overview

Slimmed hackathon build of the AAOS Navigation APK. Removed: voice input, vehicle type selector (hardcoded "non-sporty"), day/night switching, testing phase, Cognito auth, certificate pinning, build flavors, route transition animation, and origin input field. Origin is always GPS position sent silently. Single destination input with autocomplete, intent chips for re-routing, MapLibre map, and instrument cluster integration.

## Tasks

- [x] 1. Project Scaffolding and Core Infrastructure
  - [x] 1.1 Create Android project with Kotlin DSL Gradle build
    - Create build.gradle.kts with compileSdk 34, minSdk 28, targetSdk 34
    - Add Jetpack Compose BOM, Hilt, OkHttp, kotlinx-serialization, and MapLibre dependencies
    - Configure Kotlin compiler options for Compose
    - Add single hardcoded endpoint URL in BuildConfig (no flavors)
    - _Requirements: 10.1, 10.2_

  - [x] 1.2 Configure AndroidManifest.xml
    - Add INTERNET, ACCESS_FINE_LOCATION, ACCESS_COARSE_LOCATION permissions
    - Declare android.hardware.type.automotive as required hardware feature
    - Set android:usesCleartextTraffic="false" and android:hardwareAccelerated="true"
    - Add CAR_LAUNCHER category to main activity intent filter
    - Add android:distractionOptimized="true" to activity declaration
    - _Requirements: 10.1, 10.5_

  - [x] 1.3 Set up Hilt DI module (AppModule)
    - Create AppModule with @Module and @InstallIn(SingletonComponent)
    - Provide OkHttpClient singleton with 30s timeout, Json serializer, and BuildConfig endpoint URL
    - No auth interceptor needed — plain HTTPS POST
    - _Requirements: 10.3_

  - [x] 1.4 Create Material3 theme with AAOS-compliant typography
    - Create Color.kt with a single light color scheme
    - Create Type.kt with 24sp primary and 20sp secondary text styles
    - Create Theme.kt with Material3 theming and 76dp touch target dimensions
    - _Requirements: 10.2, 6.4_

  - [x] 1.5 Create single-Activity Compose host (MainActivity)
    - Create MainActivity extending ComponentActivity with @AndroidEntryPoint
    - Set up edge-to-edge layout with setContent and Compose theme
    - _Requirements: 10.2, 10.5_

- [x] 1.6 Build APK and verify installation on AAOS emulator
    - Run ./gradlew assembleDebug to produce the APK
    - Install on Android Automotive emulator (API 28+ automotive system image)
    - Verify the app appears in the AAOS launcher and launches to a blank Compose screen
    - Confirm no manifest errors, no crash on launch
    - _Requirements: 10.1, 10.5_

- [x] 2. Data Layer — API Client, Models, and Repositories
  - [x] 2.1 Implement API request/response data models
    - Create RouteRequest (prompt, origin, destination, vehicle hardcoded to "non-sporty"), RouteResponse, AutosuggestRequest, AutosuggestResponse with kotlinx-serialization annotations
    - Create domain models: RouteResult, LatLng, Waypoint, RouteSummary (with formattedDistance/formattedDuration), Instruction, PlaceSuggestion, IntentType enum
    - _Requirements: 7.1, 7.2, 7.3, 1.4_

  - [x] 2.2 Implement SSEParser
    - Extract the last `data:` line from SSE text
    - Handle double-encoded JSON (first parse yields string, second yields object)
    - Throw ParseException when no valid data: lines exist
    - _Requirements: 7.2_

  - [x] 2.3 Implement AgentApiService with OkHttp
    - POST JSON to BuildConfig endpoint URL (no auth headers)
    - Detect Content-Type: delegate to SSEParser for text/event-stream, direct JSON deserialization for application/json
    - Enforce 30-second timeout, map HTTP errors to domain error types
    - Implement searchPlaces() with `{op: "autosuggest"}` payload format
    - _Requirements: 7.1, 7.2, 7.3, 7.5, 7.6, 7.8, 3.1_

  - [x] 2.4 Implement FlexPolylineDecoder
    - Decode HERE Flexible Polyline format to List<LatLng>
    - Variable-length quantity decoding with ZigZag sign restoration
    - Header parsing for precision, accumulate signed deltas into absolute lat/lng
    - _Requirements: 1.3, 5.6_

  - [x] 2.5 Implement RouteRepository
    - Orchestrate API call, polyline decoding, response sanitization (strip weights/scores/degraded)
    - Hardcode vehicle as VehicleProfile(type = "non-sporty") in all requests
    - Map API error codes to user-friendly RouteErrorType enum values
    - Return Result<RouteResult>
    - _Requirements: 1.3, 1.6, 8.2_

  - [x] 2.6 Implement PlaceRepository
    - Delegate autosuggest queries to AgentApiService.searchPlaces() with location bias
    - Map PlaceSuggestionData to PlaceSuggestion domain model
    - Return empty list on failure
    - _Requirements: 3.1, 3.3, 3.5_

  - [x] 2.7 Implement LocationRepository
    - Wrap FusedLocationProviderClient, emit current position as Flow<LatLng?>
    - Handle permission denied gracefully by emitting null
    - Format position as "lat,lng" with up to 6 decimal places
    - _Requirements: 1.1, 1.2_

- [x] 3. Checkpoint - Data layer complete
  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. ViewModel and State Management
  - [x] 4.1 Implement RouteUiState sealed interface and RouteErrorType enum
    - Create RouteUiState with Idle, Loading, Success, Error variants (mutually exclusive)
    - Create RouteErrorType enum (NETWORK_ERROR, NO_ROUTE_FOUND, INVALID_INPUT, SERVER_ERROR)
    - _Requirements: 9.3_

  - [x] 4.2 Implement RouteViewModel core
    - Manage uiState StateFlow with structured route submission
    - Obtain origin silently from LocationRepository (no origin field in UI)
    - Enforce loading-blocks-concurrent-requests guard
    - Implement 30s timeout transition from Loading to Error state
    - _Requirements: 9.2, 9.4, 9.5, 1.7, 1.1_

  - [x] 4.3 Add intent chip re-route support to RouteViewModel
    - Retain last origin/destination after each successful route
    - Handle onIntentChipSelected with "make it [label]" prompt, reusing last origin/destination and hardcoded vehicle
    - Block if no prior route exists
    - _Requirements: 2.2, 2.3, 2.6_

  - [x] 4.4 Add autocomplete support to RouteViewModel
    - Debounce 300ms, cancel stale queries, expose suggestions StateFlow
    - Clear suggestions when input drops below 3 characters
    - Implement onPlaceSelected to populate destination coordinate
    - _Requirements: 3.1, 3.2, 3.7_

- [x] 5. Map Integration
  - [x] 5.1 Add MapLibre Native SDK and create MapView Composable
    - Add MapLibre Native SDK for Android dependency
    - Create MapView Composable (AndroidView wrapper with lifecycle management via DisposableEffect)
    - Single light tile style URL
    - _Requirements: 5.1_

  - [x] 5.2 Implement MapController route drawing and markers
    - drawRoute() with GeoJSON LineString source and line layer
    - clearRoute() removing source and layer
    - addMarker with MarkerType-based color (origin green, destination red, via blue) — 48×48 dp minimum
    - Pulsing user location indicator with 2-second animation cycle
    - _Requirements: 5.4, 5.6, 5.2, 1.3_

  - [x] 5.3 Implement MapController.fitBounds()
    - Animate camera to fit route coordinates with at least 60px padding within 1000ms
    - Support reduced-motion preference — snap viewport instantly when enabled
    - _Requirements: 5.4, 5.5_

- [x] 6. Compose UI — MapScreen and Controls
  - [x] 6.1 Implement MapScreen Composable
    - Full-screen map with side panel overlay (400dp width)
    - Wire ViewModel state collection with collectAsStateWithLifecycle
    - Single destination TextField (no origin field) — origin obtained silently from GPS
    - _Requirements: 1.1, 1.2, 6.4_

  - [x] 6.2 Implement AutocompleteDropdown Composable
    - Dropdown list below destination field displaying up to 5 suggestions
    - Place selection populates destination field with title and stores coordinate
    - Dismiss on selection or Escape
    - _Requirements: 3.4, 3.5, 3.6_

  - [x] 6.3 Implement IntentChipsBar Composable
    - Four chips (Scenic, Fun, Balanced, Comfort), displayed after valid route received
    - Disable all chips and show loading indicator during re-route request
    - _Requirements: 2.1, 2.2, 2.3_

  - [x] 6.4 Implement RouteSummary and RationaleCard Composables
    - RouteSummary: formatted distance and duration display with 24sp minimum text
    - RationaleCard: display agent rationale text in a card below route form
    - Show only when uiState is Success
    - _Requirements: 1.4, 1.5_

  - [x] 6.5 Implement LoadingOverlay and ErrorCard Composables
    - Distraction-safe loading indicator
    - User-friendly mapped error messages with retry affordance
    - Keep destination input editable while error displayed
    - Transition from loading to error within 1 second of receiving error
    - _Requirements: 8.1, 8.2, 8.4, 8.5_

- [x] 7. Checkpoint - UI complete
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 8. AAOS Cluster Integration
  - [x] 8.1 Implement CarNavigationService (CarAppService)
    - Register as navigation app, create NavigationSession
    - Implement createHostValidator() for AAOS host validation
    - Add CarAppService with NAVIGATION category intent filter in manifest
    - Add distraction optimization metadata and required automotive permissions
    - _Requirements: 6.1, 10.5_

  - [x] 8.2 Implement NavigationStateManager
    - Convert RouteResult instructions to Car App Library Step/Maneuver models
    - Map instruction action/direction to CarApp Maneuver enum values
    - Send maneuver type, distance, and road name to instrument cluster
    - Calculate distance-to-next-turn from GPS position
    - _Requirements: 6.2, 6.3_

  - [x] 8.3 Wire NavigationStateManager to RouteViewModel
    - Start navigation on route success, stop on clear/close
    - Handle NavigationManager unavailability gracefully (continue in-app navigation)
    - Suppress cluster updates until connection is restored if it fails
    - _Requirements: 6.2, 6.3, 6.6_

- [x] 9. Final Checkpoint
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Origin is ALWAYS the vehicle GPS position — no origin input field in the UI
- Vehicle type is hardcoded to "non-sporty" in all API requests — no vehicle selector UI
- No Cognito auth — all requests are plain HTTPS POST to a single API Gateway URL
- No day/night theme switching — single light theme
- No voice input — interaction is destination search + intent chips only
- No build flavors — single hardcoded endpoint in BuildConfig
- No route transition animation — new route replaces old instantly
- FlexPolylineDecoder (2.4) can reference the open-source `heremaps/flexible-polyline` Kotlin implementation
- Tasks marked with `*` are optional and can be skipped for faster MVP

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "1.3", "1.4", "1.5"] },
    { "id": 1, "tasks": ["1.6"] },
    { "id": 2, "tasks": ["2.1", "2.2", "2.4"] },
    { "id": 3, "tasks": ["2.3", "2.7"] },
    { "id": 4, "tasks": ["2.5", "2.6"] },
    { "id": 5, "tasks": ["4.1"] },
    { "id": 6, "tasks": ["4.2", "4.3", "4.4", "5.1"] },
    { "id": 7, "tasks": ["5.2", "5.3"] },
    { "id": 8, "tasks": ["6.1", "6.2", "6.3", "6.4", "6.5"] },
    { "id": 9, "tasks": ["8.1", "8.2"] },
    { "id": 10, "tasks": ["8.3"] }
  ]
}
```
