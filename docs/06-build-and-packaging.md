# Build and Packaging — AAOS Route Navigator APK

## Overview

The AAOS APK wraps the existing Vanilla JS frontend in an Android WebView activity. The build pipeline compiles the web assets with Vite, then packages them inside an Android project that targets the AAOS platform.

## Current Web Build

### Dependencies

```json
{
  "dependencies": {
    "@here/flexpolyline": "^0.1.0",
    "leaflet": "^1.9.4",
    "maplibre-gl": "^4.7.1"
  },
  "devDependencies": {
    "jsdom": "^25.0.1",
    "vite": "^8.0.12",
    "vitest": "^3.2.1"
  }
}
```

Note: `leaflet` is a legacy dependency; the active frontend uses MapLibre GL JS exclusively.

### Vite Configuration

```javascript
// frontend/vite.config.js
export default defineConfig({
  build: {
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
      },
    },
  },
  server: {
    proxy: {
      '/api/invoke': {
        target: 'http://localhost:8081',
        changeOrigin: true,
        rewrite: (path) => '/invocations',
        headers: { 'X-Agentcore-Local': 'true' },
      },
    },
  },
});
```

### Build Output

```bash
cd frontend && npm run build
# Output: frontend/dist/
#   ├── index.html
#   ├── assets/
#   │   ├── index-[hash].js
#   │   └── index-[hash].css
#   └── (public assets: favicon, icons)
```

## AAOS APK Structure

### Proposed Project Layout

```
android/
├── app/
│   ├── src/main/
│   │   ├── java/com/routenavigator/aaos/
│   │   │   ├── MainActivity.kt
│   │   │   ├── WebViewActivity.kt
│   │   │   └── NetworkConfig.kt
│   │   ├── assets/
│   │   │   └── web/              ← Vite dist/ output copied here
│   │   │       ├── index.html
│   │   │       └── assets/
│   │   ├── res/
│   │   │   ├── values/
│   │   │   └── xml/
│   │   │       └── network_security_config.xml
│   │   └── AndroidManifest.xml
│   └── build.gradle.kts
├── build.gradle.kts
├── settings.gradle.kts
└── gradle/
```

### AndroidManifest.xml Essentials

```xml
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.routenavigator.aaos">

    <uses-permission android:name="android.permission.INTERNET" />

    <uses-feature android:name="android.hardware.type.automotive" android:required="true" />

    <application
        android:label="Route Navigator"
        android:networkSecurityConfig="@xml/network_security_config"
        android:usesCleartextTraffic="false">

        <activity
            android:name=".WebViewActivity"
            android:exported="true"
            android:configChanges="orientation|screenSize|uiMode">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
                <category android:name="android.intent.category.CAR_LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
```

### WebView Activity

```kotlin
class WebViewActivity : Activity() {
    private lateinit var webView: WebView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        webView = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = true
            settings.mediaPlaybackRequiresUserGesture = false
            webViewClient = WebViewClient()
        }
        setContentView(webView)
        webView.loadUrl("file:///android_asset/web/index.html")
    }
}
```

## Build Pipeline

### Two-Stage Build

1. **Web assets** — Vite bundles the SPA with the AAOS-specific endpoint baked in:
   ```bash
   VITE_AGENT_ENDPOINT=https://your-api-gateway.execute-api.eu-west-1.amazonaws.com/prod/invoke \
     npm run build
   ```

2. **Android APK** — Gradle assembles the APK with web assets in `assets/web/`:
   ```bash
   cp -r frontend/dist/* android/app/src/main/assets/web/
   cd android && ./gradlew assembleRelease
   ```

### Gradle Configuration

```kotlin
// android/app/build.gradle.kts
android {
    compileSdk = 34
    defaultConfig {
        applicationId = "com.routenavigator.aaos"
        minSdk = 28          // AAOS minimum
        targetSdk = 34
        versionCode = 1
        versionName = "1.0.0"
    }
    buildTypes {
        release {
            isMinifyEnabled = false  // WebView assets are pre-minified by Vite
        }
    }
}
```

## Environment Configuration

The endpoint URL must be injected at web build time via Vite's environment variable system:

```bash
# .env.production (committed, non-secret)
VITE_AGENT_ENDPOINT=https://api.routenavigator.example.com/invoke
```

For different environments (dev, staging, production), use separate `.env` files or CI variable injection.

## APK Signing

For AAOS distribution:
- Use a platform signing key if distributing as a system app
- Use a standard release keystore for sideloading or Play Store distribution
- Ensure the signing certificate is registered with any API Gateway client verification

## Cross-References

- System architecture: [01-system-architecture.md](01-system-architecture.md)
- AAOS platform integration: [07-aaos-integration.md](07-aaos-integration.md)
- Network configuration: [04-networking-layer.md](04-networking-layer.md)
