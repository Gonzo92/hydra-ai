package net.hydra.assistant.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

object Obsidian {
    val Bg = Color(0xFF08090A)
    val Surface = Color(0xFF101214)
    val SurfaceHigh = Color(0xFF171A1D)
    val Border = Color(0xFF262B31)
    val Text = Color(0xFFF4F5F7)
    val Muted = Color(0xFFA8B0B8)
    val Dim = Color(0xFF7C858E)
    val Danger = Color(0xFFE8858C)
    val Ok = Color(0xFF8CCB9B)
}

private val Scheme = darkColorScheme(
    primary = Obsidian.Text,
    onPrimary = Obsidian.Bg,
    secondary = Obsidian.Muted,
    onSecondary = Obsidian.Bg,
    background = Obsidian.Bg,
    onBackground = Obsidian.Text,
    surface = Obsidian.Surface,
    onSurface = Obsidian.Text,
    surfaceVariant = Obsidian.SurfaceHigh,
    onSurfaceVariant = Obsidian.Muted,
    outline = Obsidian.Border,
    error = Obsidian.Danger,
)

private val baseline = Typography()

private val HydraTypography = Typography(
    displaySmall = baseline.displaySmall.copy(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Light,
        letterSpacing = 6.sp,
    ),
    headlineSmall = baseline.headlineSmall.copy(fontWeight = FontWeight.Light, letterSpacing = 0.2.sp),
    titleMedium = baseline.titleMedium.copy(fontWeight = FontWeight.Medium, letterSpacing = 0.1.sp),
    bodyLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 16.sp,
        lineHeight = 24.sp,
        letterSpacing = 0.1.sp,
    ),
    bodyMedium = baseline.bodyMedium.copy(fontSize = 14.sp, lineHeight = 21.sp),
    labelSmall = baseline.labelSmall.copy(
        fontSize = 11.sp,
        letterSpacing = 1.2.sp,
        fontWeight = FontWeight.Medium,
    ),
)

@Composable
fun HydraTheme(content: @Composable () -> Unit) {
    // Obsidian is intentionally dark-only; the flag is read so the preview and
    // system theme changes still recompose consistently.
    isSystemInDarkTheme()
    MaterialTheme(colorScheme = Scheme, typography = HydraTypography, content = content)
}
