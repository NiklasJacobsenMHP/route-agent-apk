# Task 8 Handoff — AAOS Cluster Integration

## Project Overview

Native AAOS navigation APK built with Kotlin + Jetpack Compose. Communicates with an AWS-hosted Route Shaping Agent via HTTPS POST (JSON/SSE responses). Tasks 1–7 are complete — project scaffolding, data layer, ViewModel/state management, map integration, and Compose UI are all built and compiling.

## Environment

- **JDK**: Temurin 17.0.19 at `/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home`
- **Android SDK**: `/opt/homebrew/share/android-commandlinetools` (platforms;android-34, build-tools;34.0.0)
- **Gradle**: 8.5 (via wrapper — run `./gradlew` from `android/`)
- **Build command**: `cd android && ./gradlew assembleDebug`
- **JAVA_HOME**: Set in `android/gradle.properties` (no shell env needed)
- **SDK path**: Set in `android/local.properties`

## Project Structure

```
android/app/src/main/kotlin/com/routenavigator/aaos/
├── RouteNavigatorApp.kt                    # @HiltAndroidApp Application class
├── MainActivity.kt                         # @AndroidEntryPoint, setContent → MapScreen()
├── di/
│   └── AppModule.kt                        # Hilt modules: providers + interface bindings
├── ui/theme/
│   ├── Color.kt                            # lightColorScheme (blues/grays)
│   ├── Type.kt                             # AAOS typography (24sp headings, 20sp body)
│   └── Theme.kt                            # RouteNavigatorTheme composable
├── data/
│   ├── api/
│   │   ├── ApiModels.kt                    # Request/response DTOs + domain models + error types
│   │   ├── SSEParser.kt                    # SSE data: line extraction + double-encode handling
│   │   └── AgentApiService.kt              # OkHttp POST client (interface + impl)
│   ├── location/
│   │   └── LocationRepository.kt           # FusedLocationProvider Flow<LatLng?> wrapper
│   ├── polyline/
│   │   └── FlexPolylineDecoder.kt          # HERE Flexible Polyline → List<LatLng>
│   └── repository/
│       ├── RouteRepository.kt              # Orchestrates API + decode + sanitize
│       └── PlaceRepository.kt              # Autosuggest queries
├── viewmodel/
│   ├── RouteUiState.kt                     # Sealed interface: Idle, Loading, Success, Error
│   └── RouteViewModel.kt                   # @HiltViewModel — state, autocomplete, intent chips
├── ui/map/
│   ├── MapView.kt                          # RouteMapView Composable (AndroidView + lifecycle)
│   └── MapController.kt                    # Route drawing, markers, fitBounds, pulse animation
├── ui/screens/
│   └── MapScreen.kt                        # Full-screen map + 400dp side panel (Task 6.1)
├── ui/components/
│   ├── AutocompleteDropdown.kt             # Place suggestions dropdown (Task 6.2)
│   ├── IntentChipsBar.kt                   # Scenic/Fun/Balanced/Comfort chips (Task 6.3)
│   ├── RouteSummary.kt                     # RouteSummaryCard + RationaleCard (Task 6.4)
│   └── LoadingOverlay.kt                   # LoadingOverlay + ErrorCard (Task 6.5)
└── navigation/                             # EMPTY — Task 8 goes here
```

## Task 8 Subtasks (AAOS Cluster Integration)

| Task | Target File(s) | Package |
|------|---------------|---------|
| 8.1 CarNavigationService | `navigation/CarNavigationService.kt` | `com.routenavigator.aaos.navigation` |
| 8.2 NavigationStateManager | `navigation/NavigationStateManager.kt` | `com.routenavigator.aaos.navigation` |
| 8.3 Wire to RouteViewModel | Update `RouteViewModel.kt` | `com.routenavigator.aaos.viewmodel` |

### 8.1 Implement CarNavigationService (CarAppService)
- Register as navigation app via `CarAppService`
- Create `NavigationSession` extending `Screen` with NAVIGATION template
- Implement `createHostValidator()` for AAOS host validation
- Add `CarAppService` with NAVIGATION category intent filter in AndroidManifest.xml
- Add distraction optimization metadata and required automotive permissions
- Requirements: 6.1, 10.5

### 8.2 Implement NavigationStateManager
- Convert `RouteResult.instructions` to Car App Library `Step`/`Maneuver` models
- Map instruction `action`/`direction` strings to `Maneuver.TYPE_*` enum values
- Send maneuver type, distance, and road name to instrument cluster
- Calculate distance-to-next-turn from GPS position
- Requirements: 6.2, 6.3

### 8.3 Wire NavigationStateManager to RouteViewModel
- Start navigation on route success, stop on clear/close
- Handle `NavigationManager` unavailability gracefully (continue in-app navigation)
- Suppress cluster updates until connection is restored if it fails
- Requirements: 6.2, 6.3, 6.6

## Car App Library Dependencies (Already in build.gradle.kts)

```kotlin
implementation("androidx.car.app:app:1.4.0")
implementation("androidx.car.app:app-automotive:1.4.0")
```

These are already included — no need to add them.

## Current AndroidManifest.xml State

```xml
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    xmlns:tools="http://schemas.android.com/tools">

    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
    <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />

    <uses-feature android:name="android.hardware.type.automotive" android:required="true" />

    <application
        android:name=".RouteNavigatorApp"
        android:allowBackup="false"
        android:hardwareAccelerated="true"
        android:label="@string/app_name"
        android:supportsRtl="true"
        android:theme="@style/Theme.RouteNavigator"
        android:usesCleartextTraffic="false">

        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:windowSoftInputMode="adjustResize">
            <meta-data android:name="distractionOptimized" android:value="true" />
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
                <category android:name="android.intent.category.CAR_LAUNCHER" />
            </intent-filter>
        </activity>

        <!-- Task 8: Add CarAppService declaration here -->

    </application>
</manifest>
```

Task 8.1 needs to add a `<service>` element for the CarAppService with:
- `android:name=".navigation.CarNavigationService"`
- `android:exported="true"`
- Intent filter: `<action android:name="androidx.car.app.CarAppService" />`
- Category: `<category android:name="androidx.car.app.category.NAVIGATION" />`
- Permission: `androidx.car.app.permission.FOREGROUND_SERVICE` may be needed

## Domain Models Relevant to Task 8

```kotlin
data class RouteResult(
    val polylinePoints: List<LatLng>,
    val waypoints: List<Waypoint>,
    val summary: RouteSummary,
    val rationale: String,
    val instructions: List<Instruction>   // ← Key for cluster integration
)

data class Instruction(
    val action: String,      // e.g., "turn", "depart", "arrive", "continue"
    val direction: String?,  // e.g., "left", "right", "straight", "slight-left"
    val road: String?,       // Road name, e.g., "Main Street"
    val offsetM: Int         // Distance from route start in meters
)

data class LatLng(val lat: Double, val lng: Double)
```

### Action → Maneuver Mapping Guidance

| Instruction action | Instruction direction | Car App Maneuver Type |
|---|---|---|
| `"depart"` | — | `Maneuver.TYPE_DEPART` |
| `"arrive"` | — | `Maneuver.TYPE_DESTINATION` |
| `"turn"` | `"left"` | `Maneuver.TYPE_TURN_NORMAL_LEFT` |
| `"turn"` | `"right"` | `Maneuver.TYPE_TURN_NORMAL_RIGHT` |
| `"turn"` | `"slight-left"` | `Maneuver.TYPE_TURN_SLIGHT_LEFT` |
| `"turn"` | `"slight-right"` | `Maneuver.TYPE_TURN_SLIGHT_RIGHT` |
| `"turn"` | `"sharp-left"` | `Maneuver.TYPE_TURN_SHARP_LEFT` |
| `"turn"` | `"sharp-right"` | `Maneuver.TYPE_TURN_SHARP_RIGHT` |
| `"continue"` | `"straight"` | `Maneuver.TYPE_STRAIGHT` |
| `"roundabout"` | — | `Maneuver.TYPE_ROUNDABOUT_ENTER_AND_EXIT_CW` |
| `"u-turn"` | — | `Maneuver.TYPE_U_TURN_LEFT` |
| (unknown) | — | `Maneuver.TYPE_UNKNOWN` |

## ViewModel API for Task 8.3

The `RouteViewModel` exposes:

```kotlin
val uiState: StateFlow<RouteUiState>          // Subscribe to Success for route instructions
val currentLocation: StateFlow<LatLng?>       // GPS for distance-to-next-turn calculation
```

Task 8.3 should:
1. Inject `NavigationStateManager` into `RouteViewModel` (or observe uiState from the service)
2. On `RouteUiState.Success`: call `navigationStateManager.startNavigation(route)`
3. On location update while navigating: call `navigationStateManager.updatePosition(latLng)` to recalculate distance-to-next-turn
4. On new route / clear: call `navigationStateManager.stopNavigation()`

## DI Available (from AppModule.kt)

```kotlin
// Providers
@Provides @Singleton fun provideOkHttpClient(): OkHttpClient
@Provides @Singleton fun provideJson(): Json
@Provides @Singleton @Named("agentEndpoint") fun provideAgentEndpointUrl(): String

// Bindings
@Binds @Singleton abstract fun bindAgentApiService(impl: AgentApiServiceImpl): AgentApiService
@Binds @Singleton abstract fun bindLocationRepository(impl: LocationRepositoryImpl): LocationRepository
@Binds @Singleton abstract fun bindRouteRepository(impl: RouteRepositoryImpl): RouteRepository
@Binds @Singleton abstract fun bindPlaceRepository(impl: PlaceRepositoryImpl): PlaceRepository
```

Task 8 will likely need to add a binding for `NavigationStateManager` here.

## Key Design Decisions for Task 8

1. **Graceful degradation** — If NavigationManager is unavailable (not all AAOS hosts support it), in-app navigation continues normally. Don't crash or block.
2. **No projected mode** — This is automotive-only (`app-automotive`), not phone-projected (`app-projected`).
3. **Distance-to-next-turn** — Calculate from `currentLocation` to the next instruction's `offsetM` along the route polyline. Simplest approach: use Haversine distance from GPS to the next instruction waypoint.
4. **Lifecycle** — `CarAppService` lifecycle is independent from `MainActivity`. The service may persist while the activity is backgrounded.
5. **Suppress on failure** — If cluster updates fail, suppress silently and resume when connection is restored. Do not surface errors to the user.

## Spec Reference Files

- Requirements: `.kiro/specs/aaos-navigation-apk/requirements.md`
- Design: `.kiro/specs/aaos-navigation-apk/design.md`
- Tasks: `.kiro/specs/aaos-navigation-apk/tasks.md`

## Build Verification

After implementing, run `cd android && ./gradlew assembleDebug` to confirm compilation. No test framework is set up (testing deferred per hackathon scope).
