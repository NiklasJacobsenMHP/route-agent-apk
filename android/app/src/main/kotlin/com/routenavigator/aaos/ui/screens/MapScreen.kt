package com.routenavigator.aaos.ui.screens

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.routenavigator.aaos.ui.components.AutocompleteDropdown
import com.routenavigator.aaos.ui.components.ErrorCard
import com.routenavigator.aaos.ui.components.IntentChipsBar
import com.routenavigator.aaos.ui.components.LoadingOverlay
import com.routenavigator.aaos.ui.components.RationaleCard
import com.routenavigator.aaos.ui.components.RouteSummaryCard
import com.routenavigator.aaos.ui.map.RouteMapView
import com.routenavigator.aaos.viewmodel.RouteUiState
import com.routenavigator.aaos.viewmodel.RouteViewModel

private val SIDE_PANEL_WIDTH = 400.dp

/**
 * Main map screen with side panel overlay.
 *
 * Full-screen MapLibre map with a 400dp side panel for destination input,
 * autocomplete, intent chips, route summary, and error/loading states.
 * Origin is always GPS position — no origin input field.
 */
@Composable
fun MapScreen(
    viewModel: RouteViewModel = hiltViewModel()
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val suggestions by viewModel.suggestions.collectAsStateWithLifecycle()
    val currentLocation by viewModel.currentLocation.collectAsStateWithLifecycle()

    var destinationText by remember { mutableStateOf("") }

    // Determine route result for map
    val routeResult = (uiState as? RouteUiState.Success)?.route

    Box(modifier = Modifier.fillMaxSize()) {
        // Full-screen map layer
        RouteMapView(
            modifier = Modifier.fillMaxSize(),
            routeResult = routeResult,
            userLocation = currentLocation
        )

        // Side panel overlay
        Surface(
            modifier = Modifier
                .width(SIDE_PANEL_WIDTH)
                .fillMaxHeight()
                .align(Alignment.CenterStart),
            color = MaterialTheme.colorScheme.background.copy(alpha = 0.95f),
            shadowElevation = 8.dp
        ) {
            Column(
                modifier = Modifier
                    .fillMaxHeight()
                    .padding(16.dp)
                    .verticalScroll(rememberScrollState())
            ) {
                // Destination input field
                OutlinedTextField(
                    value = destinationText,
                    onValueChange = { text ->
                        destinationText = text
                        viewModel.clearSelectedDestination()
                        viewModel.onDestinationQueryChanged(text)
                    },
                    label = { Text("Destination") },
                    placeholder = { Text("Search for a place") },
                    leadingIcon = {
                        Icon(
                            imageVector = Icons.Default.Search,
                            contentDescription = "Search"
                        )
                    },
                    singleLine = true,
                    textStyle = MaterialTheme.typography.bodyLarge,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Go),
                    keyboardActions = KeyboardActions(
                        onGo = {
                            if (destinationText.isNotBlank()) {
                                val dest = viewModel.getDestinationForApi(destinationText)
                                viewModel.onRouteRequested(dest, "route to destination")
                            }
                        }
                    ),
                    modifier = Modifier
                        .width(SIDE_PANEL_WIDTH - 32.dp)
                )

                // Autocomplete dropdown
                AutocompleteDropdown(
                    suggestions = suggestions,
                    onPlaceSelected = { place ->
                        destinationText = place.title
                        viewModel.onPlaceSelected(place)
                    }
                )

                Spacer(modifier = Modifier.height(16.dp))

                // State-dependent content
                when (val state = uiState) {
                    is RouteUiState.Idle -> {
                        // Nothing to show
                    }

                    is RouteUiState.Loading -> {
                        LoadingOverlay()
                    }

                    is RouteUiState.Success -> {
                        // Route summary
                        RouteSummaryCard(route = state.route)

                        Spacer(modifier = Modifier.height(8.dp))

                        // Rationale
                        RationaleCard(rationale = state.route.rationale)

                        Spacer(modifier = Modifier.height(12.dp))

                        // Intent chips for re-routing
                        if (state.showIntentChips) {
                            IntentChipsBar(
                                isLoading = false,
                                onChipSelected = { intent ->
                                    viewModel.onIntentChipSelected(intent)
                                }
                            )
                        }
                    }

                    is RouteUiState.Error -> {
                        ErrorCard(
                            errorType = state.type,
                            onRetry = {
                                if (destinationText.isNotBlank()) {
                                    val dest = viewModel.getDestinationForApi(destinationText)
                                    viewModel.onRouteRequested(dest, "route to destination")
                                }
                            }
                        )
                    }
                }
            }
        }
    }
}
