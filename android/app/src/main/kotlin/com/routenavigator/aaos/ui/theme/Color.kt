package com.routenavigator.aaos.ui.theme

import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color

// Navigation-appropriate color palette
val NavigationBlue = Color(0xFF1565C0)
val NavigationBlueDark = Color(0xFF0D47A1)
val NavigationBlueLight = Color(0xFF42A5F5)
val SecondaryTeal = Color(0xFF00897B)
val SecondaryTealDark = Color(0xFF00695C)
val SurfaceGray = Color(0xFFF5F5F5)
val BackgroundWhite = Color(0xFFFFFFFF)
val OnSurfaceDark = Color(0xFF1C1B1F)
val ErrorRed = Color(0xFFB3261E)

val LightColorScheme = lightColorScheme(
    primary = NavigationBlue,
    onPrimary = Color.White,
    primaryContainer = NavigationBlueLight,
    onPrimaryContainer = NavigationBlueDark,
    secondary = SecondaryTeal,
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFB2DFDB),
    onSecondaryContainer = SecondaryTealDark,
    surface = SurfaceGray,
    onSurface = OnSurfaceDark,
    background = BackgroundWhite,
    onBackground = OnSurfaceDark,
    error = ErrorRed,
    onError = Color.White
)
