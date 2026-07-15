package com.alsaeb.crm.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val Gold = Color(0xFFD4A847)
val GoldLight = Color(0xFFF4C962)
val GoldDark = Color(0xFFA88128)

private val LightColors = lightColorScheme(
    primary = Gold,
    onPrimary = Color.White,
    secondary = GoldDark,
    background = Color(0xFFF6F7FB),
    surface = Color.White,
    onSurface = Color(0xFF1A1A1A),
    surfaceVariant = Color(0xFFEFF1F6),
)

private val DarkColors = darkColorScheme(
    primary = Gold,
    onPrimary = Color(0xFF1A1400),
    secondary = GoldLight,
    background = Color(0xFF0A0A0A),
    surface = Color(0xFF161616),
    onSurface = Color(0xFFE8E8E8),
    surfaceVariant = Color(0xFF1F1F1F),
)

@Composable
fun AlSaebTheme(dark: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (dark) DarkColors else LightColors,
        typography = Typography(),
        content = content
    )
}
