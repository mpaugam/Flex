package app.flex.mobile.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// Same tokens as the web app (frontend/src/styles/tokens.css): neutrals, one accent.
val Accent = Color(0xFF2F5BEA)
val AccentDark = Color(0xFF6D8DFF)
val StageLight = Color(0xFFF6F7F9)
val StageDark = Color(0xFF1A1D22)
val Warn = Color(0xFFB45309)

private val Light = lightColorScheme(
    primary = Accent,
    onPrimary = Color.White,
    background = Color.White,
    surface = Color.White,
    surfaceVariant = StageLight,
    onSurface = Color(0xFF111418),
    onSurfaceVariant = Color(0xFF6B7280),
    outline = Color(0xFFE6E8EC),
)

private val Dark = darkColorScheme(
    primary = AccentDark,
    onPrimary = Color(0xFF0B0D10),
    background = Color(0xFF0B0D10),
    surface = Color(0xFF121519),
    surfaceVariant = StageDark,
    onSurface = Color(0xFFE8EAED),
    onSurfaceVariant = Color(0xFF9AA1AC),
    outline = Color(0xFF262A31),
)

@Composable
fun FlexTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (isSystemInDarkTheme()) Dark else Light, content = content)
}
