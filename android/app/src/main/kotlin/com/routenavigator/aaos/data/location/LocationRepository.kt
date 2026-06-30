package com.routenavigator.aaos.data.location

import android.annotation.SuppressLint
import android.content.Context
import android.os.Looper
import com.google.android.gms.location.FusedLocationProviderClient
import com.google.android.gms.location.LocationCallback
import com.google.android.gms.location.LocationRequest
import com.google.android.gms.location.LocationResult
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.routenavigator.aaos.data.api.LatLng
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Repository wrapping FusedLocationProviderClient to emit the vehicle's GPS position.
 *
 * Emits null if location permissions are not granted or location is unavailable.
 * Origin for all route requests is derived from this position.
 */
interface LocationRepository {
    /** Flow emitting the current position, or null if unavailable. */
    val currentLocation: Flow<LatLng?>

    /** Format a LatLng as "lat,lng" with up to 6 decimal places for API use. */
    fun formatForApi(latLng: LatLng): String
}

@Singleton
class LocationRepositoryImpl @Inject constructor(
    @ApplicationContext private val context: Context
) : LocationRepository {

    private val fusedClient: FusedLocationProviderClient =
        LocationServices.getFusedLocationProviderClient(context)

    @SuppressLint("MissingPermission")
    override val currentLocation: Flow<LatLng?> = callbackFlow {
        val locationRequest = LocationRequest.Builder(
            Priority.PRIORITY_HIGH_ACCURACY,
            5_000L // Update interval: 5 seconds
        ).setMinUpdateIntervalMillis(2_000L).build()

        val callback = object : LocationCallback() {
            override fun onLocationResult(result: LocationResult) {
                val location = result.lastLocation
                if (location != null) {
                    trySend(LatLng(location.latitude, location.longitude))
                } else {
                    trySend(null)
                }
            }
        }

        try {
            fusedClient.requestLocationUpdates(
                locationRequest,
                callback,
                Looper.getMainLooper()
            )
        } catch (e: SecurityException) {
            // Permission not granted — emit null
            trySend(null)
        }

        awaitClose {
            fusedClient.removeLocationUpdates(callback)
        }
    }

    override fun formatForApi(latLng: LatLng): String {
        return "%.6f,%.6f".format(latLng.lat, latLng.lng)
    }
}
