package com.routenavigator.aaos.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp

/**
 * Minimum touch target size for AAOS compliance.
 * Requirement 6.4: All interactive touch targets at a minimum of 76×76 dp.
 */
val AaosTouchTargetSize = 76.dp

/**
 * Route Navigator application theme.
 *
 * Uses Material3 with a single light color scheme (no day/night switching per hackathon
 * simplification) and AAOS-compliant typography and touch targets.
 */
@Composable
fun RouteNavigatorTheme(
    content: @Composable () -> Unit
) {
    MaterialTheme(
        colorScheme = LightColorScheme,
        typography = AppTypography,
        content = content
    )
}
