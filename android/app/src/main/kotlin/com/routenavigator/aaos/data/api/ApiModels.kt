package com.routenavigator.aaos.data.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// ─── Request Models ───────────────────────────────────────────────────────────

@Serializable
data class RouteRequest(
    val prompt: String,
    val origin: String,
    val destination: String,
    val vehicle: VehicleProfile? = null
)

@Serializable
data class VehicleProfile(
    val type: VehicleType
)

@Serializable
enum class VehicleType {
    @SerialName("sporty") SPORTY,
    @SerialName("non-sporty") NON_SPORTY
}

@Serializable
data class AutosuggestRequest(
    val op: String = "autosuggest",
    val q: String,
    val at: String? = null,
    val limit: Int = 5
)

// ─── Response Models ──────────────────────────────────────────────────────────

@Serializable
data class RouteResponse(
    val route: RouteData? = null,
    val shaping: ShapingData? = null,
    val instructions: List<InstructionData> = emptyList(),
    val error: String? = null,
    val message: String? = null,
    @SerialName("partial_response_blocked")
    val partialResponseBlocked: Boolean = false
)

@Serializable
data class RouteData(
    val polyline: String,
    val waypoints: List<WaypointData> = emptyList(),
    val summary: RouteSummaryData? = null
)

@Serializable
data class RouteSummaryData(
    @SerialName("distance_m") val distanceM: Int,
    @SerialName("duration_s") val durationS: Int
)

@Serializable
data class WaypointData(
    val lat: Double,
    val lng: Double,
    val type: String,
    val name: String? = null
)

@Serializable
data class ShapingData(
    val intent: String,
    @SerialName("assumed_default") val assumedDefault: Boolean = false,
    val rationale: String = ""
)

@Serializable
data class InstructionData(
    val action: String,
    val direction: String? = null,
    val road: String? = null,
    @SerialName("offset_m") val offsetM: Int = 0
)

@Serializable
data class AutosuggestResponse(
    val items: List<PlaceSuggestionData> = emptyList()
)

@Serializable
data class PlaceSuggestionData(
    val id: String,
    val title: String,
    val address: String? = null,
    val position: PositionData? = null
)

@Serializable
data class PositionData(
    val lat: Double,
    val lng: Double
)

// ─── Domain Models ────────────────────────────────────────────────────────────

data class RouteResult(
    val polylinePoints: List<LatLng>,
    val waypoints: List<Waypoint>,
    val summary: RouteSummary,
    val rationale: String,
    val instructions: List<Instruction>
)

data class LatLng(val lat: Double, val lng: Double)

data class Waypoint(
    val position: LatLng,
    val type: WaypointType,
    val name: String? = null
)

enum class WaypointType { ORIGIN, DESTINATION, VIA }

data class RouteSummary(
    val distanceM: Int,
    val durationS: Int
) {
    val formattedDistance: String get() = when {
        distanceM >= 100_000 -> "${distanceM / 1000} km"
        distanceM >= 1000 -> "${"%.1f".format(distanceM / 1000.0)} km"
        else -> "$distanceM m"
    }
    val formattedDuration: String get() = when {
        durationS < 60 -> "< 1 min"
        durationS < 3600 -> "${durationS / 60} min"
        else -> "${durationS / 3600} h ${(durationS % 3600) / 60} min"
    }
}

data class Instruction(
    val action: String,
    val direction: String?,
    val road: String?,
    val offsetM: Int
)

data class PlaceSuggestion(
    val id: String,
    val title: String,
    val address: String?,
    val position: LatLng?
)

enum class IntentType(val label: String, val prompt: String) {
    SCENIC("Scenic", "make it scenic"),
    FUN("Fun", "make it fun"),
    BALANCED("Balanced", "make it balanced"),
    COMFORT("Comfort", "make it comfortable")
}

// ─── Error Types ──────────────────────────────────────────────────────────────

enum class RouteErrorType {
    NETWORK_ERROR,
    NO_ROUTE_FOUND,
    INVALID_INPUT,
    SERVER_ERROR
}

class RouteException(
    val errorType: RouteErrorType,
    override val message: String
) : Exception(message)
