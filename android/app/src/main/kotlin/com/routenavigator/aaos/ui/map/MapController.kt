package com.routenavigator.aaos.ui.map

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.animation.LinearInterpolator
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.Style
import org.maplibre.android.style.expressions.Expression
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.Property
import org.maplibre.android.style.layers.PropertyFactory
import org.maplibre.android.style.layers.SymbolLayer
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.geojson.Feature
import org.maplibre.geojson.FeatureCollection
import org.maplibre.geojson.LineString
import org.maplibre.geojson.Point
import com.routenavigator.aaos.data.api.Waypoint
import com.routenavigator.aaos.data.api.WaypointType

/**
 * Controls route drawing, markers, and camera framing on the MapLibre map.
 *
 * Operates on the MapLibre [MapLibreMap] instance and its [Style] to manage
 * GeoJSON sources and layers for the route line and waypoint markers.
 */
class MapController(
    private val context: Context,
    private val map: MapLibreMap
) {

    companion object {
        private const val ROUTE_SOURCE_ID = "route-source"
        private const val ROUTE_LAYER_ID = "route-layer"
        private const val MARKERS_SOURCE_ID = "markers-source"
        private const val MARKERS_LAYER_ID = "markers-layer"
        private const val USER_LOCATION_SOURCE_ID = "user-location-source"
        private const val USER_LOCATION_LAYER_ID = "user-location-layer"

        private const val ROUTE_LINE_WIDTH = 4f
        private const val ROUTE_LINE_COLOR = "#2196F3" // Material Blue
        private const val FIT_BOUNDS_PADDING_PX = 60
        private const val FIT_BOUNDS_DURATION_MS = 1000

        private const val MARKER_SIZE_DP = 48
        private const val PULSE_DURATION_MS = 2000L

        // Marker image IDs
        private const val MARKER_ORIGIN = "marker-origin"
        private const val MARKER_DESTINATION = "marker-destination"
        private const val MARKER_VIA = "marker-via"
        private const val MARKER_USER_LOCATION = "marker-user-location"
    }

    private var pulseAnimator: ValueAnimator? = null

    /**
     * Initializes marker images in the map style.
     * Must be called after the style has loaded.
     */
    fun initializeMarkers(style: Style) {
        val sizePx = (MARKER_SIZE_DP * context.resources.displayMetrics.density).toInt()

        style.addImage(MARKER_ORIGIN, createCircleMarkerBitmap(sizePx, Color.parseColor("#4CAF50")))
        style.addImage(MARKER_DESTINATION, createCircleMarkerBitmap(sizePx, Color.parseColor("#F44336")))
        style.addImage(MARKER_VIA, createCircleMarkerBitmap(sizePx, Color.parseColor("#2196F3")))
        style.addImage(MARKER_USER_LOCATION, createCircleMarkerBitmap(sizePx / 2, Color.parseColor("#1976D2")))
    }

    /**
     * Draws a route polyline on the map from the given points.
     * Clears any existing route before drawing.
     *
     * @param points List of domain LatLng coordinates forming the route
     */
    fun drawRoute(points: List<com.routenavigator.aaos.data.api.LatLng>) {
        val style = map.style ?: return
        clearRoute()

        val lineString = LineString.fromLngLats(
            points.map { Point.fromLngLat(it.lng, it.lat) }
        )

        val source = GeoJsonSource(ROUTE_SOURCE_ID, Feature.fromGeometry(lineString))
        style.addSource(source)

        val layer = LineLayer(ROUTE_LAYER_ID, ROUTE_SOURCE_ID).withProperties(
            PropertyFactory.lineColor(ROUTE_LINE_COLOR),
            PropertyFactory.lineWidth(ROUTE_LINE_WIDTH),
            PropertyFactory.lineCap(Property.LINE_CAP_ROUND),
            PropertyFactory.lineJoin(Property.LINE_JOIN_ROUND)
        )
        style.addLayer(layer)
    }

    /**
     * Removes the route line from the map.
     */
    fun clearRoute() {
        val style = map.style ?: return
        style.getLayer(ROUTE_LAYER_ID)?.let { style.removeLayer(it) }
        style.getSource(ROUTE_SOURCE_ID)?.let { style.removeSource(it) }
    }

    /**
     * Places waypoint markers on the map.
     * Clears existing markers before placing new ones.
     *
     * @param waypoints List of waypoints with position and type
     */
    fun addMarkers(waypoints: List<Waypoint>) {
        val style = map.style ?: return
        clearMarkers()

        val features = waypoints.map { waypoint ->
            Feature.fromGeometry(
                Point.fromLngLat(waypoint.position.lng, waypoint.position.lat)
            ).apply {
                addStringProperty("marker-type", waypoint.type.name)
            }
        }

        val source = GeoJsonSource(MARKERS_SOURCE_ID, FeatureCollection.fromFeatures(features))
        style.addSource(source)

        val layer = SymbolLayer(MARKERS_LAYER_ID, MARKERS_SOURCE_ID).withProperties(
            PropertyFactory.iconImage(
                Expression.match(
                    Expression.get("marker-type"),
                    Expression.literal(MARKER_ORIGIN), // default/fallback
                    Expression.stop(WaypointType.ORIGIN.name, MARKER_ORIGIN),
                    Expression.stop(WaypointType.DESTINATION.name, MARKER_DESTINATION),
                    Expression.stop(WaypointType.VIA.name, MARKER_VIA)
                )
            ),
            PropertyFactory.iconAllowOverlap(true),
            PropertyFactory.iconIgnorePlacement(true)
        )
        style.addLayer(layer)
    }

    /**
     * Removes all waypoint markers from the map.
     */
    fun clearMarkers() {
        val style = map.style ?: return
        style.getLayer(MARKERS_LAYER_ID)?.let { style.removeLayer(it) }
        style.getSource(MARKERS_SOURCE_ID)?.let { style.removeSource(it) }
    }

    /**
     * Shows a pulsing user location indicator at the given position.
     *
     * @param position The user's current GPS position
     */
    fun showUserLocation(position: com.routenavigator.aaos.data.api.LatLng) {
        val style = map.style ?: return

        // Remove existing user location layer/source
        style.getLayer(USER_LOCATION_LAYER_ID)?.let { style.removeLayer(it) }
        style.getSource(USER_LOCATION_SOURCE_ID)?.let { style.removeSource(it) }

        val point = Point.fromLngLat(position.lng, position.lat)
        val source = GeoJsonSource(USER_LOCATION_SOURCE_ID, Feature.fromGeometry(point))
        style.addSource(source)

        val layer = SymbolLayer(USER_LOCATION_LAYER_ID, USER_LOCATION_SOURCE_ID).withProperties(
            PropertyFactory.iconImage(MARKER_USER_LOCATION),
            PropertyFactory.iconAllowOverlap(true),
            PropertyFactory.iconIgnorePlacement(true)
        )
        style.addLayer(layer)

        startPulseAnimation(layer)
    }

    /**
     * Animates the camera to fit all route coordinates within the viewport.
     *
     * @param points Route coordinates to fit
     * @param animate Whether to animate (false = instant snap for reduced-motion preference)
     */
    fun fitBounds(
        points: List<com.routenavigator.aaos.data.api.LatLng>,
        animate: Boolean = true
    ) {
        if (points.isEmpty()) return

        val bounds = LatLngBounds.Builder().apply {
            points.forEach { include(LatLng(it.lat, it.lng)) }
        }.build()

        val cameraUpdate = CameraUpdateFactory.newLatLngBounds(
            bounds,
            FIT_BOUNDS_PADDING_PX
        )

        if (animate) {
            map.animateCamera(cameraUpdate, FIT_BOUNDS_DURATION_MS)
        } else {
            map.moveCamera(cameraUpdate)
        }
    }

    /**
     * Clears all map overlays (route, markers, user location) and stops animations.
     */
    fun clearAll() {
        clearRoute()
        clearMarkers()
        stopPulseAnimation()
        val style = map.style ?: return
        style.getLayer(USER_LOCATION_LAYER_ID)?.let { style.removeLayer(it) }
        style.getSource(USER_LOCATION_SOURCE_ID)?.let { style.removeSource(it) }
    }

    /**
     * Releases resources. Call when the map is being destroyed.
     */
    fun onDestroy() {
        stopPulseAnimation()
    }

    // ─── Private Helpers ──────────────────────────────────────────────────────

    private fun startPulseAnimation(layer: SymbolLayer) {
        stopPulseAnimation()

        pulseAnimator = ValueAnimator.ofFloat(0.6f, 1.0f).apply {
            duration = PULSE_DURATION_MS
            repeatCount = ValueAnimator.INFINITE
            repeatMode = ValueAnimator.REVERSE
            interpolator = LinearInterpolator()
            addUpdateListener { animator ->
                val scale = animator.animatedValue as Float
                layer.setProperties(PropertyFactory.iconSize(scale))
            }
            start()
        }
    }

    private fun stopPulseAnimation() {
        pulseAnimator?.cancel()
        pulseAnimator = null
    }

    private fun createCircleMarkerBitmap(sizePx: Int, color: Int): Bitmap {
        val bitmap = Bitmap.createBitmap(sizePx, sizePx, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bitmap)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            this.color = color
            style = Paint.Style.FILL
        }
        val borderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            this.color = Color.WHITE
            style = Paint.Style.STROKE
            strokeWidth = sizePx * 0.08f
        }
        val radius = sizePx / 2f
        canvas.drawCircle(radius, radius, radius - sizePx * 0.04f, paint)
        canvas.drawCircle(radius, radius, radius - sizePx * 0.04f, borderPaint)
        return bitmap
    }
}
