package com.routenavigator.aaos.viewmodel

import com.routenavigator.aaos.data.api.RouteErrorType
import com.routenavigator.aaos.data.api.RouteResult

/**
 * Sealed interface representing mutually exclusive UI states for route navigation.
 */
sealed interface RouteUiState {
    /** Initial state — no route requested yet. */
    data object Idle : RouteUiState

    /** Route request in progress. */
    data object Loading : RouteUiState

    /** Route successfully received and decoded. */
    data class Success(
        val route: RouteResult,
        val showIntentChips: Boolean = true
    ) : RouteUiState

    /** Route request failed. */
    data class Error(
        val type: RouteErrorType,
        val message: String
    ) : RouteUiState
}
