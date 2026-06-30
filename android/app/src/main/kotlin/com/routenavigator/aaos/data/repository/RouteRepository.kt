package com.routenavigator.aaos.data.repository

import com.routenavigator.aaos.data.api.AgentApiService
import com.routenavigator.aaos.data.api.InstructionData
import com.routenavigator.aaos.data.api.Instruction
import com.routenavigator.aaos.data.api.LatLng
import com.routenavigator.aaos.data.api.RouteErrorType
import com.routenavigator.aaos.data.api.RouteException
import com.routenavigator.aaos.data.api.RouteRequest
import com.routenavigator.aaos.data.api.RouteResult
import com.routenavigator.aaos.data.api.RouteSummary
import com.routenavigator.aaos.data.api.VehicleProfile
import com.routenavigator.aaos.data.api.VehicleType
import com.routenavigator.aaos.data.api.Waypoint
import com.routenavigator.aaos.data.api.WaypointData
import com.routenavigator.aaos.data.api.WaypointType
import com.routenavigator.aaos.data.polyline.FlexPolylineDecoder
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Orchestrates route requests: calls API, decodes polyline, sanitizes response.
 *
 * Vehicle type is always hardcoded to "non-sporty" per hackathon spec.
 * Internal scoring fields (weights, scores, degraded) are stripped — only
 * driver-facing data propagates to the UI layer.
 */
interface RouteRepository {
    suspend fun requestRoute(
        prompt: String,
        origin: String,
        destination: String
    ): Result<RouteResult>
}

@Singleton
class RouteRepositoryImpl @Inject constructor(
    private val apiService: AgentApiService
) : RouteRepository {

    companion object {
        // Hardcoded vehicle profile — no vehicle selector in hackathon build
        private val HARDCODED_VEHICLE = VehicleProfile(type = VehicleType.NON_SPORTY)
    }

    override suspend fun requestRoute(
        prompt: String,
        origin: String,
        destination: String
    ): Result<RouteResult> {
        return try {
            val request = RouteRequest(
                prompt = prompt,
                origin = origin,
                destination = destination,
                vehicle = HARDCODED_VEHICLE
            )

            val response = apiService.requestRoute(request).getOrThrow()

            // Check for API-level error in response body
            if (response.error != null) {
                return Result.failure(
                    RouteException(
                        mapErrorString(response.error),
                        response.message ?: response.error
                    )
                )
            }

            val routeData = response.route
                ?: return Result.failure(
                    RouteException(RouteErrorType.NO_ROUTE_FOUND, "No route returned")
                )

            // Decode HERE Flexible Polyline to coordinate list
            val polylinePoints = FlexPolylineDecoder.decode(routeData.polyline)
            if (polylinePoints.isEmpty()) {
                return Result.failure(
                    RouteException(RouteErrorType.SERVER_ERROR, "Failed to decode route polyline")
                )
            }

            // Map waypoints to domain model
            val waypoints = routeData.waypoints.map { it.toDomain() }

            // Extract summary
            val summary = routeData.summary?.let {
                RouteSummary(distanceM = it.distanceM, durationS = it.durationS)
            } ?: return Result.failure(
                RouteException(RouteErrorType.SERVER_ERROR, "Missing route summary")
            )

            // Extract rationale (sanitized — only the text, no weights/scores/degraded)
            val rationale = response.shaping?.rationale ?: ""

            // Map instructions
            val instructions = response.instructions.map { it.toDomain() }

            Result.success(
                RouteResult(
                    polylinePoints = polylinePoints,
                    waypoints = waypoints,
                    summary = summary,
                    rationale = rationale,
                    instructions = instructions
                )
            )
        } catch (e: RouteException) {
            Result.failure(e)
        } catch (e: Exception) {
            Result.failure(
                RouteException(RouteErrorType.SERVER_ERROR, "Unexpected error: ${e.message}")
            )
        }
    }

    private fun mapErrorString(error: String): RouteErrorType = when {
        error.contains("no_route", ignoreCase = true) -> RouteErrorType.NO_ROUTE_FOUND
        error.contains("invalid", ignoreCase = true) -> RouteErrorType.INVALID_INPUT
        error.contains("network", ignoreCase = true) -> RouteErrorType.NETWORK_ERROR
        else -> RouteErrorType.SERVER_ERROR
    }
}

// ─── Extension mapping functions ──────────────────────────────────────────────

private fun WaypointData.toDomain(): Waypoint = Waypoint(
    position = LatLng(lat, lng),
    type = when (type.lowercase()) {
        "origin" -> WaypointType.ORIGIN
        "destination" -> WaypointType.DESTINATION
        "via" -> WaypointType.VIA
        else -> WaypointType.VIA
    },
    name = name
)

private fun InstructionData.toDomain(): Instruction = Instruction(
    action = action,
    direction = direction,
    road = road,
    offsetM = offsetM
)
