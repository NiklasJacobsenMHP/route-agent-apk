package com.routenavigator.aaos.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.routenavigator.aaos.data.api.IntentType
import com.routenavigator.aaos.data.api.LatLng
import com.routenavigator.aaos.data.api.PlaceSuggestion
import com.routenavigator.aaos.data.api.RouteErrorType
import com.routenavigator.aaos.data.api.RouteException
import com.routenavigator.aaos.data.location.LocationRepository
import com.routenavigator.aaos.data.repository.PlaceRepository
import com.routenavigator.aaos.data.repository.RouteRepository
import com.routenavigator.aaos.navigation.NavigationStateManager
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import javax.inject.Inject

/**
 * ViewModel managing route navigation state, autocomplete, and intent-chip re-routing.
 *
 * Origin is always the vehicle GPS position (no origin UI field).
 * Vehicle type is hardcoded inside RouteRepository — not passed from here.
 */
@HiltViewModel
class RouteViewModel @Inject constructor(
    private val routeRepository: RouteRepository,
    private val placeRepository: PlaceRepository,
    private val locationRepository: LocationRepository,
    private val navigationStateManager: NavigationStateManager
) : ViewModel() {

    companion object {
        private const val ROUTE_TIMEOUT_MS = 30_000L
        private const val DEBOUNCE_MS = 300L
        private const val MIN_QUERY_LENGTH = 3
    }

    // ─── UI State ─────────────────────────────────────────────────────────────

    private val _uiState = MutableStateFlow<RouteUiState>(RouteUiState.Idle)
    val uiState: StateFlow<RouteUiState> = _uiState.asStateFlow()

    // ─── Autocomplete ─────────────────────────────────────────────────────────

    private val _suggestions = MutableStateFlow<List<PlaceSuggestion>>(emptyList())
    val suggestions: StateFlow<List<PlaceSuggestion>> = _suggestions.asStateFlow()

    // ─── Location ─────────────────────────────────────────────────────────────

    private val _currentLocation = MutableStateFlow<LatLng?>(null)
    val currentLocation: StateFlow<LatLng?> = _currentLocation.asStateFlow()

    // ─── Internal State ───────────────────────────────────────────────────────

    /** Retained origin/destination from last successful route for intent chip re-routing. */
    private var lastOrigin: String? = null
    private var lastDestination: String? = null

    /** Selected place coordinate from autocomplete. */
    private var selectedDestinationCoordinate: LatLng? = null

    /** Active autocomplete debounce job. */
    private var autocompleteJob: Job? = null

    init {
        // Collect GPS location updates into StateFlow and forward to NavigationStateManager
        viewModelScope.launch {
            locationRepository.currentLocation.collect { location ->
                _currentLocation.value = location
                // Update cluster with current position for distance-to-next-turn
                if (location != null) {
                    navigationStateManager.updatePosition(location)
                }
            }
        }

        // Observe uiState to start/stop cluster navigation
        viewModelScope.launch {
            uiState.collect { state ->
                when (state) {
                    is RouteUiState.Success -> {
                        navigationStateManager.startNavigation(state.route)
                    }
                    is RouteUiState.Idle -> {
                        navigationStateManager.stopNavigation()
                    }
                    else -> {
                        // Loading/Error: don't change navigation state
                    }
                }
            }
        }
    }

    // ─── Route Request (4.2) ──────────────────────────────────────────────────

    /**
     * Submit a route request using current GPS as origin.
     *
     * @param destination Destination string (place name or coordinate)
     * @param prompt Shaping prompt (e.g., "route to destination" or intent chip prompt)
     */
    fun onRouteRequested(destination: String, prompt: String) {
        // Guard: block concurrent requests while loading
        if (_uiState.value is RouteUiState.Loading) return

        val location = _currentLocation.value
        if (location == null) {
            _uiState.value = RouteUiState.Error(
                type = RouteErrorType.NETWORK_ERROR,
                message = "Unable to determine current location"
            )
            return
        }

        val origin = locationRepository.formatForApi(location)

        _uiState.value = RouteUiState.Loading

        viewModelScope.launch {
            val result = withTimeoutOrNull(ROUTE_TIMEOUT_MS) {
                routeRepository.requestRoute(prompt, origin, destination)
            }

            if (result == null) {
                // Timeout
                _uiState.value = RouteUiState.Error(
                    type = RouteErrorType.NETWORK_ERROR,
                    message = "Request timed out"
                )
            } else {
                result.fold(
                    onSuccess = { routeResult ->
                        // Retain origin/destination for intent chip re-routing
                        lastOrigin = origin
                        lastDestination = destination
                        _uiState.value = RouteUiState.Success(route = routeResult)
                    },
                    onFailure = { throwable ->
                        val (errorType, message) = when (throwable) {
                            is RouteException -> throwable.errorType to throwable.message
                            else -> RouteErrorType.SERVER_ERROR to (throwable.message ?: "Unknown error")
                        }
                        _uiState.value = RouteUiState.Error(
                            type = errorType,
                            message = message
                        )
                    }
                )
            }
        }
    }

    // ─── Intent Chip Re-route (4.3) ──────────────────────────────────────────

    /**
     * Re-route with an intent chip prompt, reusing last origin/destination.
     * No-op if no prior route exists.
     */
    fun onIntentChipSelected(intent: IntentType) {
        val origin = lastOrigin ?: return
        val destination = lastDestination ?: return

        // Guard: block concurrent requests while loading
        if (_uiState.value is RouteUiState.Loading) return

        _uiState.value = RouteUiState.Loading

        viewModelScope.launch {
            val result = withTimeoutOrNull(ROUTE_TIMEOUT_MS) {
                routeRepository.requestRoute(intent.prompt, origin, destination)
            }

            if (result == null) {
                _uiState.value = RouteUiState.Error(
                    type = RouteErrorType.NETWORK_ERROR,
                    message = "Request timed out"
                )
            } else {
                result.fold(
                    onSuccess = { routeResult ->
                        _uiState.value = RouteUiState.Success(route = routeResult)
                    },
                    onFailure = { throwable ->
                        val (errorType, message) = when (throwable) {
                            is RouteException -> throwable.errorType to throwable.message
                            else -> RouteErrorType.SERVER_ERROR to (throwable.message ?: "Unknown error")
                        }
                        _uiState.value = RouteUiState.Error(
                            type = errorType,
                            message = message
                        )
                    }
                )
            }
        }
    }

    // ─── Autocomplete (4.4) ──────────────────────────────────────────────────

    /**
     * Handle destination query changes with 300ms debounce.
     * Clears suggestions when query is below minimum length.
     */
    fun onDestinationQueryChanged(query: String) {
        // Cancel any pending autocomplete
        autocompleteJob?.cancel()

        if (query.length < MIN_QUERY_LENGTH) {
            _suggestions.value = emptyList()
            return
        }

        autocompleteJob = viewModelScope.launch {
            delay(DEBOUNCE_MS)
            val locationBias = _currentLocation.value?.let {
                locationRepository.formatForApi(it)
            }
            val results = placeRepository.searchPlaces(query, locationBias)
            _suggestions.value = results
        }
    }

    /**
     * Handle place selection from autocomplete dropdown.
     * Stores the selected coordinate for use in route requests.
     */
    fun onPlaceSelected(place: PlaceSuggestion) {
        selectedDestinationCoordinate = place.position
        _suggestions.value = emptyList()
        autocompleteJob?.cancel()
    }

    /**
     * Get the formatted destination string for API use.
     * Uses selected coordinate if available, otherwise falls back to text input.
     */
    fun getDestinationForApi(textInput: String): String {
        val coord = selectedDestinationCoordinate
        return if (coord != null) {
            locationRepository.formatForApi(coord)
        } else {
            textInput
        }
    }

    /**
     * Clear selected destination coordinate (e.g., when user edits the text field after selection).
     */
    fun clearSelectedDestination() {
        selectedDestinationCoordinate = null
    }

    /**
     * Clear the current route and stop cluster navigation.
     */
    fun clearRoute() {
        navigationStateManager.stopNavigation()
        _uiState.value = RouteUiState.Idle
        lastOrigin = null
        lastDestination = null
    }

    override fun onCleared() {
        super.onCleared()
        navigationStateManager.stopNavigation()
    }
}
