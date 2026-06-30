package com.routenavigator.aaos.navigation

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.IBinder
import android.util.Log
import androidx.car.app.CarContext
import androidx.car.app.model.Distance
import androidx.car.app.navigation.NavigationManager
import androidx.car.app.navigation.NavigationManagerCallback
import androidx.car.app.navigation.model.Destination
import androidx.car.app.navigation.model.Maneuver
import androidx.car.app.navigation.model.Step
import androidx.car.app.navigation.model.TravelEstimate
import androidx.car.app.navigation.model.Trip
import com.routenavigator.aaos.data.api.Instruction
import com.routenavigator.aaos.data.api.LatLng
import com.routenavigator.aaos.data.api.RouteResult
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Manages navigation state updates to the AAOS instrument cluster via Car App Library.
 *
 * Converts RouteResult instructions to Step/Maneuver models and pushes trip updates
 * to the NavigationManager. Handles unavailability gracefully — if the cluster connection
 * is not available, navigation continues in-app without errors.
 */
@Singleton
class NavigationStateManager @Inject constructor(
    @ApplicationContext private val context: Context
) {
    companion object {
        private const val TAG = "NavigationStateManager"
    }

    private var navigationManager: NavigationManager? = null
    private var isNavigating = false
    private var currentRoute: RouteResult? = null
    private var currentInstructions: List<Instruction> = emptyList()
    private var currentStepIndex = 0

    /**
     * Attach a NavigationManager from the CarContext.
     * Called when the CarAppService session is active.
     */
    fun attachNavigationManager(carContext: CarContext) {
        try {
            navigationManager = carContext.getCarService(NavigationManager::class.java)
            navigationManager?.setNavigationManagerCallback(object : NavigationManagerCallback {
                override fun onStopNavigation() {
                    Log.d(TAG, "Cluster requested navigation stop")
                    isNavigating = false
                }

                override fun onAutoDriveEnabled() {
                    Log.d(TAG, "Auto-drive enabled")
                }
            })
            Log.d(TAG, "NavigationManager attached")
        } catch (e: Exception) {
            Log.w(TAG, "NavigationManager unavailable: ${e.message}")
            navigationManager = null
        }
    }

    /**
     * Detach NavigationManager when service is destroyed.
     */
    fun detachNavigationManager() {
        try {
            if (isNavigating) {
                navigationManager?.navigationEnded()
            }
            navigationManager?.clearNavigationManagerCallback()
        } catch (e: Exception) {
            Log.w(TAG, "Error detaching NavigationManager: ${e.message}")
        }
        navigationManager = null
        isNavigating = false
    }

    /**
     * Start navigation with a new route result.
     * Sends initial trip state to the instrument cluster.
     */
    fun startNavigation(route: RouteResult) {
        currentRoute = route
        currentInstructions = route.instructions
        currentStepIndex = 0
        isNavigating = true

        val manager = navigationManager
        if (manager == null) {
            Log.d(TAG, "No NavigationManager — continuing in-app only")
            return
        }

        try {
            manager.navigationStarted()
            sendTripUpdate()
        } catch (e: Exception) {
            Log.w(TAG, "Failed to start cluster navigation: ${e.message}")
            // Continue in-app navigation gracefully
        }
    }

    /**
     * Stop active navigation and clear cluster state.
     */
    fun stopNavigation() {
        if (!isNavigating) return
        isNavigating = false
        currentRoute = null
        currentInstructions = emptyList()
        currentStepIndex = 0

        try {
            navigationManager?.navigationEnded()
        } catch (e: Exception) {
            Log.w(TAG, "Failed to stop cluster navigation: ${e.message}")
        }
    }

    /**
     * Update position and recalculate distance-to-next-turn.
     * Advances the step index when the driver passes a maneuver point.
     */
    fun updatePosition(position: LatLng) {
        if (!isNavigating || currentInstructions.isEmpty()) return

        // Advance step index if we've passed the current instruction's offset
        advanceStepIfNeeded(position)

        // Send updated trip to cluster
        try {
            sendTripUpdate(position)
        } catch (e: Exception) {
            // Suppress cluster update errors silently
            Log.w(TAG, "Cluster update suppressed: ${e.message}")
        }
    }

    // ─── Private Helpers ──────────────────────────────────────────────────────

    private fun advanceStepIfNeeded(position: LatLng) {
        if (currentStepIndex >= currentInstructions.size - 1) return

        val route = currentRoute ?: return
        val nextInstruction = currentInstructions[currentStepIndex + 1]

        // Find the point on the polyline closest to the next instruction's offset
        val instructionPoint = getPointAtOffset(route.polylinePoints, nextInstruction.offsetM)
        if (instructionPoint != null) {
            val distanceToNext = haversineDistance(position, instructionPoint)
            // Advance if within 30 meters of the next instruction point
            if (distanceToNext < 30.0) {
                currentStepIndex++
            }
        }
    }

    private fun sendTripUpdate(position: LatLng? = null) {
        val manager = navigationManager ?: return
        if (currentInstructions.isEmpty()) return

        val steps = buildSteps()
        if (steps.isEmpty()) return

        val tripBuilder = Trip.Builder()

        // Add current and next step
        val currentStep = steps.getOrNull(currentStepIndex)
        if (currentStep != null) {
            tripBuilder.addStep(currentStep, buildTravelEstimate(position))
        }

        // Add destination
        val route = currentRoute
        if (route != null) {
            tripBuilder.addDestination(
                Destination.Builder()
                    .setName(route.waypoints.lastOrNull()?.name ?: "Destination")
                    .build(),
                buildDestinationEstimate(route, position)
            )
        }

        tripBuilder.setLoading(false)

        try {
            manager.updateTrip(tripBuilder.build())
        } catch (e: Exception) {
            Log.w(TAG, "Trip update failed: ${e.message}")
        }
    }

    private fun buildSteps(): List<Step> {
        return currentInstructions.mapNotNull { instruction ->
            val maneuver = mapToManeuver(instruction) ?: return@mapNotNull null
            Step.Builder(instruction.road ?: "")
                .setManeuver(maneuver)
                .build()
        }
    }

    private fun buildTravelEstimate(position: LatLng?): TravelEstimate {
        val distanceMeters = if (position != null && currentStepIndex < currentInstructions.size) {
            val instruction = currentInstructions[currentStepIndex]
            val route = currentRoute
            if (route != null) {
                val instructionPoint = getPointAtOffset(route.polylinePoints, instruction.offsetM)
                if (instructionPoint != null) {
                    haversineDistance(position, instructionPoint).toInt()
                } else {
                    0
                }
            } else {
                0
            }
        } else {
            0
        }

        return TravelEstimate.Builder(
            Distance.create(distanceMeters.toDouble(), Distance.UNIT_METERS),
            // No arrival time for individual steps
            androidx.car.app.model.DateTimeWithZone.create(0, 0, "UTC")
        ).build()
    }

    private fun buildDestinationEstimate(route: RouteResult, position: LatLng?): TravelEstimate {
        val remainingDistanceM = if (position != null) {
            // Rough estimate: total distance minus distance traveled
            val totalDistance = route.summary.distanceM
            val currentOffset = estimateCurrentOffset(route, position)
            (totalDistance - currentOffset).coerceAtLeast(0)
        } else {
            route.summary.distanceM
        }

        return TravelEstimate.Builder(
            Distance.create(remainingDistanceM.toDouble(), Distance.UNIT_METERS),
            androidx.car.app.model.DateTimeWithZone.create(0, 0, "UTC")
        ).build()
    }

    private fun estimateCurrentOffset(route: RouteResult, position: LatLng): Int {
        // Use polyline to estimate how far along the route the position is
        val polyline = route.polylinePoints
        if (polyline.isEmpty()) return 0

        // Find the closest instruction we've already passed
        if (currentStepIndex > 0 && currentStepIndex < currentInstructions.size) {
            return currentInstructions[currentStepIndex].offsetM
        }

        // Fallback: compute cumulative distance along polyline to closest point
        var minDist = Double.MAX_VALUE
        var offsetAtClosest = 0.0
        var accumulated = 0.0
        for (i in polyline.indices) {
            val d = haversineDistance(position, polyline[i])
            if (d < minDist) {
                minDist = d
                offsetAtClosest = accumulated
            }
            if (i < polyline.size - 1) {
                accumulated += haversineDistance(polyline[i], polyline[i + 1])
            }
        }
        return offsetAtClosest.toInt()
    }

    /**
     * Map an Instruction's action/direction to a Car App Maneuver.
     */
    private fun mapToManeuver(instruction: Instruction): Maneuver? {
        val type = when (instruction.action) {
            "depart" -> Maneuver.TYPE_DEPART
            "arrive" -> Maneuver.TYPE_DESTINATION
            "continue" -> Maneuver.TYPE_STRAIGHT
            "u-turn" -> Maneuver.TYPE_U_TURN_LEFT
            "roundabout" -> Maneuver.TYPE_ROUNDABOUT_ENTER_AND_EXIT_CW
            "turn" -> when (instruction.direction) {
                "left" -> Maneuver.TYPE_TURN_NORMAL_LEFT
                "right" -> Maneuver.TYPE_TURN_NORMAL_RIGHT
                "slight-left" -> Maneuver.TYPE_TURN_SLIGHT_LEFT
                "slight-right" -> Maneuver.TYPE_TURN_SLIGHT_RIGHT
                "sharp-left" -> Maneuver.TYPE_TURN_SHARP_LEFT
                "sharp-right" -> Maneuver.TYPE_TURN_SHARP_RIGHT
                else -> Maneuver.TYPE_UNKNOWN
            }
            else -> Maneuver.TYPE_UNKNOWN
        }

        return Maneuver.Builder(type).build()
    }

    /**
     * Get the approximate LatLng point on the polyline at a given offset in meters.
     */
    private fun getPointAtOffset(polyline: List<LatLng>, offsetM: Int): LatLng? {
        if (polyline.isEmpty()) return null
        if (offsetM <= 0) return polyline.first()

        var accumulated = 0.0
        for (i in 0 until polyline.size - 1) {
            val segmentLength = haversineDistance(polyline[i], polyline[i + 1])
            if (accumulated + segmentLength >= offsetM) {
                // Interpolate within this segment
                val fraction = (offsetM - accumulated) / segmentLength
                return LatLng(
                    lat = polyline[i].lat + (polyline[i + 1].lat - polyline[i].lat) * fraction,
                    lng = polyline[i].lng + (polyline[i + 1].lng - polyline[i].lng) * fraction
                )
            }
            accumulated += segmentLength
        }
        return polyline.last()
    }

    /**
     * Haversine distance between two LatLng points in meters.
     */
    private fun haversineDistance(a: LatLng, b: LatLng): Double {
        val r = 6_371_000.0 // Earth radius in meters
        val dLat = Math.toRadians(b.lat - a.lat)
        val dLng = Math.toRadians(b.lng - a.lng)
        val aLat = Math.toRadians(a.lat)
        val bLat = Math.toRadians(b.lat)

        val h = sin(dLat / 2) * sin(dLat / 2) +
                cos(aLat) * cos(bLat) * sin(dLng / 2) * sin(dLng / 2)
        val c = 2 * atan2(sqrt(h), sqrt(1 - h))
        return r * c
    }
}
