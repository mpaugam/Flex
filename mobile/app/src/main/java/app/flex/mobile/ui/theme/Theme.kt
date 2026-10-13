package app.flex.mobile.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// Same tokens as the web app (frontend/src/styles/tokens.css): cool neutrals, one blue accent.
// Every colour role is set so nothing falls back to the Material baseline purple.
val Accent = Color(0xFF2F5BEA)
val AccentDark = Color(0xFF8199FF)
val StageLight = Color(0xFFECEEF2)
val StageDark = Color(0xFF1A1D22)
val Warn = Color(0xFFB45309)

private val Light = lightColorScheme(
    primary = Accent,
    onPrimary = Color.White,
    primaryContainer = Color(0xFFDDE4FD),
    onPrimaryContainer = Color(0xFF14318F),
    inversePrimary = AccentDark,
    secondary = Color(0xFF4A5468),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFE3E8FB),
    onSecondaryContainer = Color(0xFF1B2F7A),
    tertiary = Color(0xFF4A5468),
    onTertiary = Color.White,
    tertiaryContainer = Color(0xFFE6E8EE),
    onTertiaryContainer = Color(0xFF111418),
    background = Color.White,
    onBackground = Color(0xFF0D1117),
    surface = Color.White,
    onSurface = Color(0xFF0D1117),
    surfaceVariant = StageLight,
    onSurfaceVariant = Color(0xFF5B6372),
    surfaceTint = Accent,
    inverseSurface = Color(0xFF1C1F25),
    inverseOnSurface = Color(0xFFEEF0F3),
    error = Color(0xFFC2410C),
    onError = Color.White,
    errorContainer = Color(0xFFFDE6DD),
    onErrorContainer = Color(0xFF7A2606),
    outline = Color(0xFFD5D9E0),
    outlineVariant = Color(0xFFE6E8EC),
    scrim = Color.Black,
    surfaceBright = Color.White,
    surfaceDim = Color(0xFFE4E6EB),
    surfaceContainerLowest = Color.White,
    surfaceContainerLow = Color(0xFFF7F8FA),
    surfaceContainer = Color(0xFFF3F4F7),
    surfaceContainerHigh = Color(0xFFEDEFF3),
    surfaceContainerHighest = Color(0xFFE7E9EE),
)

private val Dark = darkColorScheme(
    primary = AccentDark,
    onPrimary = Color(0xFF0B0D10),
    primaryContainer = Color(0xFF243A8C),
    onPrimaryContainer = Color(0xFFDDE4FF),
    inversePrimary = Accent,
    secondary = Color(0xFFA0A7B2),
    onSecondary = Color(0xFF0B0D10),
    secondaryContainer = Color(0xFF263257),
    onSecondaryContainer = Color(0xFFDDE4FF),
    tertiary = Color(0xFFA0A7B2),
    onTertiary = Color(0xFF0B0D10),
    tertiaryContainer = Color(0xFF2A2E36),
    onTertiaryContainer = Color(0xFFEEF0F3),
    background = Color(0xFF0B0C0F),
    onBackground = Color(0xFFEEF0F3),
    surface = Color(0xFF0B0C0F),
    onSurface = Color(0xFFEEF0F3),
    surfaceVariant = StageDark,
    onSurfaceVariant = Color(0xFFA0A7B2),
    surfaceTint = AccentDark,
    inverseSurface = Color(0xFFEEF0F3),
    inverseOnSurface = Color(0xFF15171C),
    error = Color(0xFFFF8A65),
    onError = Color(0xFF3A0E00),
    errorContainer = Color(0xFF5C1D06),
    onErrorContainer = Color(0xFFFFDBCF),
    outline = Color(0xFF3A3F48),
    outlineVariant = Color(0xFF262A31),
    scrim = Color.Black,
    surfaceBright = Color(0xFF2A2E36),
    surfaceDim = Color(0xFF0B0C0F),
    surfaceContainerLowest = Color(0xFF08090B),
    surfaceContainerLow = Color(0xFF111317),
    surfaceContainer = Color(0xFF15171C),
    surfaceContainerHigh = Color(0xFF1C1F25),
    surfaceContainerHighest = Color(0xFF24272E),
)

@Composable
fun FlexTheme(dark: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (dark) Dark else Light, content = content)
}
