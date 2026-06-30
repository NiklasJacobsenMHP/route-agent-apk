package com.routenavigator.aaos.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.routenavigator.aaos.data.api.IntentType
import com.routenavigator.aaos.ui.theme.AaosTouchTargetSize

/**
 * Bar of intent chips for re-routing (Scenic, Fun, Balanced, Comfort).
 *
 * Displayed only after a valid route is received. All chips are disabled
 * and a loading indicator is shown during a re-route request.
 *
 * @param isLoading Whether a re-route request is in progress
 * @param onChipSelected Callback when a chip is tapped
 * @param modifier Layout modifier
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun IntentChipsBar(
    isLoading: Boolean,
    onChipSelected: (IntentType) -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .padding(vertical = 8.dp),
        contentAlignment = Alignment.Center
    ) {
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            IntentType.entries.forEach { intent ->
                FilterChip(
                    selected = false,
                    onClick = { onChipSelected(intent) },
                    label = {
                        Text(
                            text = intent.label,
                            style = MaterialTheme.typography.labelLarge
                        )
                    },
                    enabled = !isLoading,
                    modifier = Modifier.size(width = 120.dp, height = AaosTouchTargetSize),
                    colors = FilterChipDefaults.filterChipColors(
                        containerColor = MaterialTheme.colorScheme.secondaryContainer,
                        labelColor = MaterialTheme.colorScheme.onSecondaryContainer,
                        disabledContainerColor = MaterialTheme.colorScheme.surfaceVariant,
                        disabledLabelColor = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                )
            }
        }

        if (isLoading) {
            CircularProgressIndicator(
                modifier = Modifier
                    .size(24.dp)
                    .align(Alignment.CenterEnd)
                    .padding(end = 8.dp),
                strokeWidth = 2.dp,
                color = MaterialTheme.colorScheme.primary
            )
        }
    }
}
