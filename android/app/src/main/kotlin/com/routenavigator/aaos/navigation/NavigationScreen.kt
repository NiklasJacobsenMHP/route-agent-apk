package com.routenavigator.aaos.navigation

import androidx.car.app.CarContext
import androidx.car.app.Screen
import androidx.car.app.model.Action
import androidx.car.app.model.Template
import androidx.car.app.navigation.model.NavigationTemplate

/**
 * Minimal navigation screen for the Car App Library.
 *
 * This screen satisfies the CarAppService/Session contract but does not render
 * meaningful UI — the actual navigation interface lives in the Compose-based
 * MainActivity. This screen enables NavigationManager access for sending
 * turn-by-turn data to the AAOS instrument cluster.
 */
class NavigationScreen(carContext: CarContext) : Screen(carContext) {

    override fun onGetTemplate(): Template {
        return NavigationTemplate.Builder()
            .setActionStrip(
                androidx.car.app.model.ActionStrip.Builder()
                    .addAction(Action.APP_ICON)
                    .build()
            )
            .build()
    }
}
