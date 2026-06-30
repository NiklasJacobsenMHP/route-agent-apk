package com.routenavigator.aaos.ui.map

import android.provider.Settings
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import org.maplibre.android.MapLibre
import org.maplibre.android.maps.MapLibreMapOptions
import org.maplibre.android.maps.MapView
import com.routenavigator.aaos.data.api.LatLng
import com.routenavigator.aaos.data.api.RouteResult

/**
 * Light tile style URL for MapLibre — free OSM vector tiles.
 */
private const val MAP_STYLE_URL = "https://demotiles.maplibre.org/style.json"

/**
 * Composable wrapper around MapLibre's [MapView] with lifecycle management.
 *
 * Renders the map and reacts to route/location state changes by delegating
 * drawing operations to [MapController].
 *
 * @param modifier Layout modifier
 * @param routeResult Current route to display (null = no route drawn)
 * @param userLocation Current GPS position for the pulsing location indicator
 * @param onMapReady Optional callback when the MapController is ready
 */
@Composable
fun RouteMapView(
    modifier: Modifier = Modifier,
    routeResult: RouteResult? = null,
    userLocation: LatLng? = null,
    onMapReady: ((MapController) -> Unit)? = null
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current

    var mapController by remember { mutableStateOf<MapController?>(null) }

    // Detect reduced-motion accessibility preference
    val reduceMotion = remember {
        try {
            val duration = Settings.Global.getFloat(
                context.contentResolver,
                Settings.Global.ANIMATOR_DURATION_SCALE,
                1.0f
            )
            duration == 0f
        } catch (_: Exception) {
            false
        }
    }

    // Initialize MapLibre SDK (safe to call multiple times — idempotent)
    remember {
        MapLibre.getInstance(context)
    }

    // MapView instance managed across recompositions
    val mapView = remember {
        MapView(context, MapLibreMapOptions.createFromAttributes(context)).apply {
            getMapAsync { mapLibreMap ->
                mapLibreMap.setStyle(MAP_STYLE_URL) { style ->
                    val controller = MapController(context, mapLibreMap)
                    controller.initializeMarkers(style)
                    mapController = controller
                    onMapReady?.invoke(controller)
                }
            }
        }
    }

    // Lifecycle management — forward lifecycle events to MapView
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> mapView.onStart()
                Lifecycle.Event.ON_RESUME -> mapView.onResume()
                Lifecycle.Event.ON_PAUSE -> mapView.onPause()
                Lifecycle.Event.ON_STOP -> mapView.onStop()
                Lifecycle.Event.ON_DESTROY -> {
                    mapController?.onDestroy()
                    mapView.onDestroy()
                }
                else -> {}
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            mapController?.onDestroy()
            mapView.onDestroy()
        }
    }

    // React to route changes — draw/clear route and markers
    LaunchedEffect(routeResult) {
        val controller = mapController ?: return@LaunchedEffect
        if (routeResult != null) {
            controller.drawRoute(routeResult.polylinePoints)
            controller.addMarkers(routeResult.waypoints)
            controller.fitBounds(routeResult.polylinePoints, animate = !reduceMotion)
        } else {
            controller.clearAll()
        }
    }

    // React to user location changes — update pulsing indicator
    LaunchedEffect(userLocation) {
        val controller = mapController ?: return@LaunchedEffect
        if (userLocation != null) {
            controller.showUserLocation(userLocation)
        }
    }

    AndroidView(
        factory = { mapView },
        modifier = modifier
    )
}
