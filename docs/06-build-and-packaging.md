# Build and Packaging — AAOS Route Navigator APK

## Overview

The AAOS APK is a **native Android application** built with Gradle (Kotlin DSL), Jetpack Compose, and Hilt. There is no web build step — the previous two-stage "Vite bundle → copy into WebView assets" pipeline has been removed. The app compiles directly to an APK that targets the AAOS platform.

## Toolchain

From `android/HANDOFF.md`:

- **JDK**: Temurin 17
- **Android SDK**: platforms;android-34, build-tools;34.0.0
- **Gradle**: 8.5 (via the `./gradlew` wrapper in `android/`)
- **Build command**: `cd android && ./gradlew assembleDebug`
- `JAVA_HOME` is set in `android/gradle.properties`; the SDK path in `android/local.properties`

## Project Layout

```
android/app/src/main/kotlin/com/routenavigator/aaos/
├── RouteNavigatorApp.kt        # @HiltAndroidApp Application
├── MainActivity.kt             # @AndroidEntryPoint → setContent { MapScreen() }
├── di/AppModule.kt             # Hilt providers + interface bindings
├── data/
│   ├── api/                    # ApiModels, SSEParser, AgentApiService
│   ├── location/               # LocationRepository (FusedLocationProvider)
│   ├── polyline/               # FlexPolylineDecoder
│   └── repository/             # RouteRepository, PlaceRepository
├── viewmodel/                  # RouteViewModel, RouteUiState
├── ui/
│   ├── map/                    # RouteMapView, MapController (MapLibre Native)
│   ├── screens/                # MapScreen
│   ├── components/             # AutocompleteDropdown, IntentChipsBar, RouteSummary, LoadingOverlay
│   └── theme/                  # Color, Type, Theme
└── navigation/                 # CarNavigationService, NavigationStateManager, NavigationScreen
```

## Gradle Configuration

```kotlin
// android/app/build.gradle.kts
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.google.dagger.hilt.android")
    id("org.jetbrains.kotlin.plugin.serialization")
    kotlin("kapt")
}

android {
    namespace = "com.routenavigator.aaos"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.routenavigator.aaos"
        minSdk = 29          // AAOS target
        targetSdk = 34
        versionCode = 1
        versionName = "1.0.0"
        buildConfigField("String", "AGENT_ENDPOINT_URL",
            "\"https://api.routenavigator.example.com/agent\"")
    }
    buildFeatures { compose = true; buildConfig = true }
    composeOptions { kotlinCompilerExtensionVersion = "1.5.8" }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
```

### Key Dependencies

- Jetpack Compose (BOM `2024.02.00`), Material3, Activity/Lifecycle Compose
- Hilt `2.50` (+ `hilt-navigation-compose`)
- OkHttp `4.12.0`
- kotlinx-serialization-json `1.6.2`
- MapLibre Native Android SDK `org.maplibre.gl:android-sdk:11.0.0`
- Car App Library `androidx.car.app:app:1.4.0` and `app-automotive:1.4.0`
- Play Services Location `21.1.0`
- Coroutines `1.7.3`

## Configuration Injection

The agent endpoint is baked in at build time via `buildConfigField` and read through Hilt (`@Named("agentEndpoint")`). For multiple environments, override `AGENT_ENDPOINT_URL` per build type/flavor or via a Gradle property in CI.

## Build Pipeline

Single-stage Gradle build:

```bash
cd android
./gradlew assembleDebug      # debug APK
./gradlew assembleRelease    # release APK (configure signing first)
```

Output: `android/app/build/outputs/apk/`.

## APK Signing

For AAOS distribution:
- Use a platform signing key if distributing as a system app
- Use a standard release keystore for sideloading or store distribution
- Register the signing certificate with any API Gateway client verification

## Manifest Essentials

```xml
<!-- android/app/src/main/AndroidManifest.xml -->
<uses-feature android:name="android.hardware.type.automotive" android:required="true" />

<application android:name=".RouteNavigatorApp" android:usesCleartextTraffic="false" ...>
    <activity android:name=".MainActivity" android:exported="true">
        <meta-data android:name="distractionOptimized" android:value="true" />
        <intent-filter>
            <action android:name="android.intent.action.MAIN" />
            <category android:name="android.intent.category.LAUNCHER" />
            <category android:name="android.intent.category.CAR_LAUNCHER" />
        </intent-filter>
    </activity>

    <service android:name=".navigation.CarNavigationService" android:exported="true">
        <intent-filter>
            <action android:name="androidx.car.app.CarAppService" />
            <category android:name="androidx.car.app.category.NAVIGATION" />
        </intent-filter>
    </service>

    <meta-data android:name="androidx.car.app.minCarApiLevel" android:value="1" />
    <meta-data android:name="com.android.automotive" android:resource="@xml/automotive_app_desc" />
</application>
```

## Cross-References

- System architecture: [01-system-architecture.md](01-system-architecture.md)
- AAOS platform integration: [07-aaos-integration.md](07-aaos-integration.md)
- Network configuration: [04-networking-layer.md](04-networking-layer.md)
