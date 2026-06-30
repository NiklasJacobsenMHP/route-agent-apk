Now let me read the signal injection guide and related documentation:Now let me also read the HERE Navigation guide for more context on what a navigation APK needs:Based on the steering files and design guides, here's what a navigation APK needs to support in this demo environment for geo location and vehicle signals:

---

## GPS / Geo Location

The platform injects GPS via Android's **mock location provider** (system-level, not app-specific). Your APK needs to:

1. **Use Android's native `LocationManager`** with `GPS_PROVIDER` — do NOT rely on WebView's `navigator.geolocation`. The mock provider updates don't propagate reliably through WebView geolocation.

2. **Declare permissions in the manifest:**
   ```xml
   <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
   <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
   <uses-permission android:name="android.permission.ACCESS_BACKGROUND_LOCATION" />
   ```

3. **Call `requestLocationUpdates(GPS_PROVIDER, ...)`** — the mock provider feeds lat/lng/accuracy at roughly 5 Hz from the test drive UI. The boot-setup grants location permissions at runtime for user 10.

4. **Derive heading from consecutive GPS points** — Android 15's `cmd location` doesn't support `--bearing`, so heading is not injected. Navigation apps must calculate bearing from the direction of movement between consecutive lat/lng updates.

---

## Vehicle Signals (via VHAL)

Signals flow: **Test Drive UI → Backend → MQTT → Signal Agent → gRPC → VHAL → CarService → Your App**

Your APK can consume VHAL properties through `CarPropertyManager`. Two approaches:

### Option A: Reflection (no compile-time car dependency)
Like Signal Map does — use reflection to call `android.car.Car.createCar()` and `CarPropertyManager.getProperty()`. Compiles against standard `android.jar` only.

### Option B: Direct Car API (needs android.car.jar at compile time)
Standard approach for automotive apps — import `android.car.*` directly.

### Key signals available to consume:

| Signal | VHAL Property | ID | Type | Permission needed |
|---|---|---|---|---|
| **Speed** | `PERF_VEHICLE_SPEED` | 291504647 | float (m/s) | `CAR_SPEED` |
| **Gear** | `GEAR_SELECTION` | 289408000 | int32 (1=N, 2=R, 4=P, 8=D) | `CAR_POWERTRAIN` |
| **Fuel level** | `FUEL_LEVEL` | 291504903 | float (mL) | `CAR_ENERGY` |
| **EV battery** | `EV_BATTERY_LEVEL` | 291504905 | float (Wh) | `CAR_ENERGY` |
| **Range** | `RANGE_REMAINING` | 291504904 | float (meters) | `CAR_ENERGY` |
| **Tire pressure** | `TIRE_PRESSURE` | 392168201 | float (kPa), per wheel | `CAR_TIRES` |
| **Temperature** | `ENV_OUTSIDE_TEMPERATURE` | 291505923 | float (°C) | `CAR_EXTERIOR_ENVIRONMENT` |
| **Night mode** | `NIGHT_MODE` | 287310855 | int32 (bool) | `CAR_EXTERIOR_ENVIRONMENT` |

### Manifest permissions for VHAL:
```xml
<uses-permission android:name="android.car.permission.CAR_SPEED" />
<uses-permission android:name="android.car.permission.CAR_POWERTRAIN" />
<uses-permission android:name="android.car.permission.CAR_ENERGY" />
<uses-permission android:name="android.car.permission.CAR_EXTERIOR_ENVIRONMENT" />
<uses-permission android:name="android.car.permission.CAR_TIRES" />
```

These are all `normal` protection level on the current AMI (patched in the build), so they auto-grant — no priv-app installation needed.

---

## Android 15 / AAOS Specifics

1. **Use `getProperty(int, int)` not `getFloatProperty()`** — deprecated methods were removed in Android 15. Returns `CarPropertyValue`, call `.getValue()` on it.

2. **Add `distractionOptimized` metadata** — otherwise AAOS blocks the app when the car is in "drive":
   ```xml
   <meta-data android:name="distractionOptimized" android:value="true" />
   ```

3. **Apps run as user 10** — permissions are granted for user 10 by boot-setup.

4. **Declare `APP_MAPS` category** for the AAOS launcher navigation tile:
   ```xml
   <category android:name="android.intent.category.APP_MAPS" />
   ```

5. **Declare `android.automotive` metadata** to identify as an automotive app:
   ```xml
   <meta-data android:name="android.automotive" android:value="true" />
   ```

---

## Summary: Minimum APK Requirements

For a navigation app to show geo location and vehicle signals in this environment:

- Native `LocationManager` with `GPS_PROVIDER` for position
- Heading derived from consecutive GPS points
- `CarPropertyManager` access (reflection or direct) for speed, gear, etc.
- Correct Android 15 API usage (`getProperty` not deprecated methods)
- `distractionOptimized` so it's usable while "driving"
- All required `car.permission.*` declarations in manifest
- `ACCESS_FINE_LOCATION` + `ACCESS_COARSE_LOCATION` permissions
- Internet access (`android.permission.INTERNET`) for map tiles

The platform handles the rest: signal injection, mock GPS setup, permission granting at boot, and VHAL property propagation.