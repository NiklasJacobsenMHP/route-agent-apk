# Styling and Theming — AAOS Route Navigator APK

## Overview

The app styles its UI with **Jetpack Compose Material3**. The theme is centralized in `ui/theme/` (`Color.kt`, `Type.kt`, `Theme.kt`) and applied once at the top of the tree by `RouteNavigatorTheme`. There is no CSS, no design-token stylesheet, and no preprocessor.

> Note: earlier revisions used CSS custom properties (`theme.css`) inside a WebView. That styling system has been replaced by the Compose theme described here.

## Theme Entry Point

```kotlin
// android/app/src/main/kotlin/.../ui/theme/Theme.kt
val AaosTouchTargetSize = 76.dp   // AAOS minimum interactive target

@Composable
fun RouteNavigatorTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = LightColorScheme,
        typography = AppTypography,
        content = content
    )
}
```

A single light color scheme is used (no day/night switching — a deliberate hackathon simplification).

## Color Scheme

```kotlin
// android/app/src/main/kotlin/.../ui/theme/Color.kt
val NavigationBlue = Color(0xFF1565C0)
val NavigationBlueDark = Color(0xFF0D47A1)
val NavigationBlueLight = Color(0xFF42A5F5)
val SecondaryTeal = Color(0xFF00897B)
val SurfaceGray = Color(0xFFF5F5F5)
val BackgroundWhite = Color(0xFFFFFFFF)
val OnSurfaceDark = Color(0xFF1C1B1F)
val ErrorRed = Color(0xFFB3261E)

val LightColorScheme = lightColorScheme(
    primary = NavigationBlue,
    onPrimary = Color.White,
    primaryContainer = NavigationBlueLight,
    onPrimaryContainer = NavigationBlueDark,
    secondary = SecondaryTeal,
    secondaryContainer = Color(0xFFB2DFDB),
    surface = SurfaceGray,
    onSurface = OnSurfaceDark,
    background = BackgroundWhite,
    onBackground = OnSurfaceDark,
    error = ErrorRed,
    onError = Color.White
)
```

Components reference `MaterialTheme.colorScheme.*` roles rather than raw colors, so re-theming is centralized.

## Typography

AAOS-readable type scale (primary ≥ 24sp, secondary ≥ 20sp):

```kotlin
// android/app/src/main/kotlin/.../ui/theme/Type.kt
val AppTypography = Typography(
    headlineMedium = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.Bold,     lineHeight = 32.sp),
    titleLarge     = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.SemiBold, lineHeight = 32.sp),
    titleMedium    = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.Medium,   lineHeight = 28.sp),
    bodyLarge      = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.Normal,   lineHeight = 28.sp),
    bodyMedium     = TextStyle(fontSize = 18.sp, fontWeight = FontWeight.Normal,   lineHeight = 24.sp),
    labelLarge     = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.Medium,   lineHeight = 26.sp)
)
```

The default platform font is used (no custom font asset bundled).

## Layout Architecture

`MapScreen` overlays a fixed-width side panel on a full-screen map:

```kotlin
// android/app/src/main/kotlin/.../ui/screens/MapScreen.kt
private val SIDE_PANEL_WIDTH = 400.dp

Box(Modifier.fillMaxSize()) {
    RouteMapView(Modifier.fillMaxSize(), ...)          // full-screen map
    Surface(
        Modifier.width(SIDE_PANEL_WIDTH).fillMaxHeight().align(Alignment.CenterStart),
        color = MaterialTheme.colorScheme.background.copy(alpha = 0.95f),
        shadowElevation = 8.dp
    ) { Column(Modifier.verticalScroll(...)) { /* input, results, chips */ } }
}
```

The 400 dp panel suits wide AAOS landscape displays; the map fills the remaining width.

## Component Styling

### Touch Targets

Interactive elements use `AaosTouchTargetSize` (76 dp) where required — e.g. the `ErrorCard` Retry `Button` and `IntentChipsBar` chips.

### Route Line & Markers

Drawn by `MapController` on MapLibre Native:
- Route line: Material Blue `#2196F3`, width 4, rounded caps/joins
- Markers: colored circle bitmaps with a white border — origin `#4CAF50` (green), destination `#F44336` (red), via `#2196F3` (blue)
- User location: smaller blue dot `#1976D2` with a pulsing `iconSize` animation

### Cards & Surfaces

`RouteSummaryCard`, `RationaleCard`, `AutocompleteDropdown`, and `ErrorCard` use Material3 `Card`/`Surface` with `colorScheme` container roles (`surfaceVariant`, `errorContainer`, etc.).

## Dark Mode for AAOS

Not currently implemented. To add night mode, define a `darkColorScheme` and select it in `RouteNavigatorTheme` via `isSystemInDarkTheme()`, and switch the MapLibre style URL to a dark basemap.

## Accessibility

### Color Contrast

The navigation blue / dark-on-light palette provides strong contrast for primary text and accents. Verify AA ratios if colors are re-tuned.

### Motion Preferences

`RouteMapView` reads the system `ANIMATOR_DURATION_SCALE`; when animations are disabled, `fitBounds` snaps instantly (`animate = false`) instead of easing the camera.

### Touch Target Sizes

The 76 dp minimum (`AaosTouchTargetSize`) satisfies AAOS interactive-target requirements.

## Cross-References

- Component structure: [03-frontend-components.md](03-frontend-components.md)
- AAOS display requirements: [07-aaos-integration.md](07-aaos-integration.md)
- Build pipeline: [06-build-and-packaging.md](06-build-and-packaging.md)
