# AAOS Integration — Route Navigator APK

## Overview

This document covers the Android Automotive OS-specific integration points for the **native Compose** app: how the UI adapts to automotive constraints, display considerations, input methods, instrument-cluster integration, and platform APIs.

> Note: this app no longer uses a WebView. References to WebView settings, JavaScript bridges, and CSS overrides from earlier revisions no longer apply.

## AAOS Platform Requirements

### Target Configuration

- **Minimum SDK**: 29
- **Target/Compile SDK**: 34
- **Hardware feature**: `android.hardware.type.automotive` (required)
- **Category**: `CAR_LAUNCHER` (appears in the AAOS app launcher)

### Distraction Optimization

The activity declares distraction-optimization compliance:

```xml
<activity android:name=".MainActivity" android:exported="true" ...>
    <meta-data android:name="distractionOptimized" android:value="true" />
</activity>
```

The UI is built to AAOS UX restrictions:
- Touch targets at a minimum of 76×76 dp (`AaosTouchTargetSize = 76.dp`)
- Primary text ≥ 24sp, secondary text ≥ 20sp (see `Type.kt`)
- Limited scrollable content; calm, single-screen layout
- No gratuitous animation; reduced-motion is honored for camera transitions

### Display Characteristics

AAOS displays are typically wide landscape, fixed orientation, with day/night switching. `MapScreen` uses a full-screen map with a fixed 400 dp side panel anchored to the start edge — well suited to wide automotive displays.

## Input Handling

### Touch

Primary input. Compose components use Material3 with AAOS-sized touch targets (76 dp where interactive, e.g. the Retry button and intent chips).

### Text Entry

The destination `OutlinedTextField` uses an IME "Go" action to submit. On AAOS, text entry is restricted while driving; pair with voice input for in-motion use.

### Voice (future)

Voice is not yet implemented natively. To add it, integrate Android's `SpeechRecognizer` (or the platform assistant) and feed the recognized text into `viewModel.onRouteRequested(...)`.

### Rotary Controller / Knob

Some AAOS vehicles use a rotary encoder. Ensure all interactive composables are focusable with visible focus indicators so list/chip navigation works with rotary input.

## Day/Night Mode

The current theme is a single Material3 **light** color scheme (`LightColorScheme` in `Color.kt`), applied by `RouteNavigatorTheme`. Day/night switching was intentionally simplified out for the hackathon build. To add night mode, define a `darkColorScheme` and select it via `isSystemInDarkTheme()` in `RouteNavigatorTheme`; the map style URL should also switch to a dark basemap.

## Map Rendering

Maps render with the **MapLibre Native** Android SDK (`org.maplibre.gl:android-sdk`), not WebGL-in-WebView. `RouteMapView` hosts MapLibre's `MapView` inside an `AndroidView`, manages its lifecycle via a `LifecycleEventObserver`, and delegates route/marker/camera operations to `MapController`. Hardware acceleration is enabled at the application level:

```xml
<application android:hardwareAccelerated="true" ...>
```

## Instrument Cluster Integration (Car App Library)

The app integrates with the AAOS instrument cluster via the Car App Library:

- `CarNavigationService` — a `CarAppService` with the `NAVIGATION` category; creates a `NavigationSession` → `NavigationScreen`.
- `NavigationStateManager` — obtains `NavigationManager` from the `CarContext`, converts `RouteResult.instructions` into `Step`/`Maneuver`/`Trip` models, and pushes trip updates as the vehicle moves.

```xml
<service android:name=".navigation.CarNavigationService" android:exported="true">
    <intent-filter>
        <action android:name="androidx.car.app.CarAppService" />
        <category android:name="androidx.car.app.category.NAVIGATION" />
    </intent-filter>
</service>
<meta-data android:name="androidx.car.app.minCarApiLevel" android:value="1" />
<meta-data android:name="com.android.automotive" android:resource="@xml/automotive_app_desc" />
```

**Graceful degradation**: if `NavigationManager` is unavailable (not all hosts support it), in-app navigation continues normally — cluster updates are suppressed silently and resumed when available.

## GPS Integration

Location comes from `FusedLocationProviderClient`, wrapped by `LocationRepository` as a `Flow<LatLng?>` (5 s interval, high accuracy). This position:
1. Is the origin for every route request (there is no origin input field).
2. Drives the pulsing user-location indicator on the map.
3. Feeds `NavigationStateManager.updatePosition(...)` for distance-to-next-turn.

If location permission is missing, the flow emits null and the ViewModel surfaces a clear error rather than crashing.

## Permissions

```xml
<uses-permission android:name="android.permission.INTERNET" />
<uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
<uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
```

Internet is mandatory (API calls + map tiles). Location enables GPS origin and autocomplete bias.

## Performance Considerations

- **MapLibre Native** performance varies across automotive GPUs; test on target hardware and tune line/marker complexity if needed.
- **Memory**: keep route geometry and marker bitmaps lean; `MapController` reuses sources/layers and tears them down on clear/destroy.
- **Startup**: Compose + Hilt initialization is fast; the MapLibre style load is the main first-frame cost.

## Cross-References

- Build and packaging: [06-build-and-packaging.md](06-build-and-packaging.md)
- Frontend components: [03-frontend-components.md](03-frontend-components.md)
- State management lifecycle: [05-state-management.md](05-state-management.md)
- Styling and theming: [08-styling-and-theming.md](08-styling-and-theming.md)
