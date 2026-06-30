# AAOS Integration — Route Navigator APK

## Overview

This document covers the Android Automotive OS-specific integration points: how the WebView-based frontend adapts to automotive constraints, display considerations, input methods, and platform APIs.

## AAOS Platform Requirements

### Target Configuration

- **Minimum SDK**: 28 (Android 9, initial AAOS support)
- **Target SDK**: 34
- **Hardware feature**: `android.hardware.type.automotive`
- **Category**: `CAR_LAUNCHER` (appears in the AAOS app launcher)

### Distraction Optimization

AAOS enforces UX restrictions while driving. The APK must declare distraction optimization compliance:

```xml
<activity
    android:name=".WebViewActivity"
    android:distractionOptimized="true">
```

This means:
- No full-screen video or animations that require sustained attention
- Touch targets minimum 76×76 dp
- Text minimum 24sp for primary, 20sp for secondary
- Limited scrollable content
- No manual text input while driving (voice input only when car is in motion)

### Display Characteristics

AAOS displays are typically:
- Wide landscape (1920×1080 or 2560×1080 ultrawide)
- Fixed orientation (no rotation)
- Day/night mode switching via `UiModeManager`
- Variable DPI depending on display size and distance

The existing CSS layout handles this well — the AppShell uses a side-by-side layout at widths above `960px`:

```css
/* frontend/src/customer/theme.css */
:root {
  --breakpoint-side-by-side: 960px;
}
```

## Input Handling

### Touch

Primary input method. The existing form components have adequate touch targets for web, but AAOS requires larger targets. Adjust:

```css
/* AAOS overrides */
.main-controls__input {
  min-height: 56px;  /* Increased from default */
  font-size: 18px;
}
.intent-suggestions__chip {
  min-height: 56px;
  min-width: 80px;
  font-size: 16px;
}
```

### Voice

The `AgentControls` component already supports voice via Web Speech API:

```javascript
// frontend/src/customer/AgentControls.js
const speechAvailable = typeof window !== 'undefined' &&
  ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window);
```

On AAOS, voice input may integrate with the platform's built-in speech recognizer. Two approaches:
1. **WebView Speech API** — Use the existing implementation; works if the WebView's Chromium supports it.
2. **Android Bridge** — Expose a JavaScript interface that invokes Android's `SpeechRecognizer` and passes results back to the WebView.

### Rotary Controller / Knob

Some AAOS vehicles use a rotary encoder for navigation. The existing keyboard navigation (ArrowUp/ArrowDown in AutocompleteDropdown) maps naturally to rotary input. Ensure all interactive elements are focusable and have visible focus indicators.

## Day/Night Mode

AAOS switches between day and night themes based on ambient light. The current frontend uses a light theme:

```css
:root {
  --color-base: #eceef6;
  --color-surface: #ffffff;
  --color-text-primary: #1b1830;
}
```

For AAOS, add a dark variant:

```css
@media (prefers-color-scheme: dark) {
  :root {
    --color-base: #0f0f14;
    --color-surface: #1a1a24;
    --color-text-primary: #e8e8f0;
    --color-accent: #818cf8;
  }
}
```

The WebView inherits system dark mode preferences. Alternatively, listen for AAOS `UiModeManager` changes via a JavaScript bridge.

## WebView Configuration

### Required Settings

```kotlin
webView.settings.apply {
    javaScriptEnabled = true
    domStorageEnabled = true           // MapLibre uses DOM storage for tiles
    allowFileAccess = true             // Load from assets
    mediaPlaybackRequiresUserGesture = false  // Voice input
    mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
    cacheMode = WebSettings.LOAD_DEFAULT
}
```

### Hardware Acceleration

MapLibre GL JS requires WebGL. Ensure hardware acceleration is enabled:

```xml
<application android:hardwareAccelerated="true">
```

And on the WebView:
```kotlin
webView.setLayerType(View.LAYER_TYPE_HARDWARE, null)
```

### JavaScript Bridge (Optional)

For tighter AAOS integration, expose a bridge:

```kotlin
class AAOSBridge(private val activity: Activity) {
    @JavascriptInterface
    fun getVehicleType(): String {
        // Query Car API for vehicle properties
        return "sporty"
    }

    @JavascriptInterface
    fun getCurrentLocation(): String {
        // Return cached GPS position as "lat,lng"
        return "$lat,$lng"
    }
}

webView.addJavascriptInterface(AAOSBridge(this), "AAOS")
```

Frontend usage:
```javascript
const vehicleType = window.AAOS?.getVehicleType() || 'non-sporty';
const location = window.AAOS?.getCurrentLocation();
```

## GPS Integration

AAOS provides location via `LocationManager` or the Car property API. The APK can:
1. Pre-fill the origin field with current position
2. Bias autocomplete results toward current location

Inject current position via the JavaScript bridge or by modifying the loaded URL with query parameters.

## Permissions

```xml
<uses-permission android:name="android.permission.INTERNET" />
<uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
<uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
```

Location permissions enable GPS-based origin pre-fill. Network permission is mandatory for API calls and map tiles.

## Performance Considerations

- **MapLibre GL** performance on automotive GPUs varies. Test on target hardware; consider reducing tile detail or disabling route animation on lower-end SOCs.
- **Memory**: WebView apps on AAOS share memory with the system. Keep the JS bundle lean (current Vite build is already minimal with no framework).
- **Startup time**: Load the WebView early; pre-warm it in `onCreate` to reduce perceived latency.

## Cross-References

- Build and packaging: [06-build-and-packaging.md](06-build-and-packaging.md)
- Frontend components: [03-frontend-components.md](03-frontend-components.md)
- State management lifecycle: [05-state-management.md](05-state-management.md)
- Styling and theming: [08-styling-and-theming.md](08-styling-and-theming.md)
