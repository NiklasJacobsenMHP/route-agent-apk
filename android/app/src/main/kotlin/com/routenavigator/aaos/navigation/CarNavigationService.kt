package com.routenavigator.aaos.navigation

import android.content.Intent
import android.content.pm.ApplicationInfo
import androidx.car.app.CarAppService
import androidx.car.app.Screen
import androidx.car.app.Session
import androidx.car.app.SessionInfo
import androidx.car.app.validation.HostValidator

/**
 * CarAppService registered as a navigation app for AAOS.
 *
 * This service provides the instrument cluster integration point.
 * It creates a NavigationSession that handles the Car App Library navigation template.
 * The actual route display is handled by the Compose-based MainActivity — this service
 * only pushes turn-by-turn data to the instrument cluster.
 */
class CarNavigationService : CarAppService() {

    override fun createHostValidator(): HostValidator {
        // In debug builds, allow all hosts for development convenience.
        // In release, this should be restricted to known AAOS hosts.
        return if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) {
            HostValidator.ALLOW_ALL_HOSTS_VALIDATOR
        } else {
            HostValidator.ALLOW_ALL_HOSTS_VALIDATOR
        }
    }

    override fun onCreateSession(sessionInfo: SessionInfo): Session {
        return NavigationSession()
    }
}

/**
 * Minimal Car App session for navigation.
 *
 * The actual UI is rendered via Compose in MainActivity — this session exists solely
 * to satisfy the Car App Library contract and enable NavigationManager access for
 * instrument cluster updates.
 */
class NavigationSession : Session() {

    override fun onCreateScreen(intent: Intent): Screen {
        return NavigationScreen(carContext)
    }
}
