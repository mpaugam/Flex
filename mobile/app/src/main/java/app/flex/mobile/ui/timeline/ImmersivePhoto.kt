package app.flex.mobile.ui.timeline

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.graphics.Bitmap
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CloseFullscreen
import androidx.compose.material.icons.outlined.Contrast
import androidx.compose.material.icons.outlined.Layers
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import app.flex.mobile.data.api.Entry
import app.flex.mobile.data.api.Timeline
import app.flex.mobile.ui.common.GlassIconButton
import app.flex.mobile.ui.common.OverlaySlotSwitcher
import app.flex.mobile.ui.common.TNUM

/**
 * The timeline photo on the whole screen, on black, system bars hidden (a swipe from an edge
 * shows them for a moment). The aligned frame is fitted, never cropped, so the zoom (a fraction
 * of the frame) shows exactly the same part of the body as on the timeline, and every gesture of
 * [ZoomStage] works the same. Over the photo, on scrims: the date, weight and body fat at the
 * top with the exit button; the time control, the slots and the overlay toggle at the bottom.
 */
@Composable
fun ImmersivePhoto(
    timeline: Timeline,
    index: Int,
    onIndex: (Int) -> Unit,
    bitmap: Bitmap?,
    ghostBitmap: Bitmap?,
    ghost: Boolean,
    onGhost: () -> Unit,
    evenColours: Boolean,
    onEvenColours: () -> Unit,
    zoom: PhotoZoom,
    onZoom: (PhotoZoom) -> Unit,
    onStep: (Int) -> Boolean,
    dayLine: String,
    entry: Entry?,
    entries: List<Entry>,
    imperial: Boolean,
    slots: List<String>,
    slotIndex: Int,
    onSlot: (Int) -> Unit,
    onExit: () -> Unit,
) {
    HideSystemBars()
    val item = timeline.items[index]
    val previous = timeline.items.getOrNull(index - 1)
    val frame = timeline.frame
    Box(Modifier.fillMaxSize().background(Color.Black)) {
        // Not clipped: zoomed in, the photo may spill over the black bands, under the overlays.
        ZoomStage(
            zoom = zoom,
            onZoom = onZoom,
            onStep = onStep,
            badgeAlignment = null,
            modifier = Modifier.align(Alignment.Center).aspectRatio((frame[2] / frame[3]).toFloat()),
        ) {
            AlignedPhoto(
                bitmap = bitmap,
                matrix = item.matrix,
                frame = frame,
                ghost = ghostBitmap,
                ghostMatrix = previous?.matrix,
                gain = item.colour_gain.takeIf { evenColours },
                ghostGain = previous?.colour_gain.takeIf { evenColours },
                modifier = Modifier.fillMaxSize(),
            )
        }

        // Top: date and numbers on a scrim, exit at the end.
        Column(
            Modifier
                .align(Alignment.TopCenter)
                .fillMaxWidth()
                .background(Brush.verticalGradient(0f to Color.Black.copy(alpha = 0.7f), 0.6f to Color.Black.copy(alpha = 0.35f), 1f to Color.Transparent))
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .padding(start = 20.dp, end = 12.dp, top = 12.dp, bottom = 40.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(
                        dayLine,
                        style = MaterialTheme.typography.labelLarge,
                        color = Color.White.copy(alpha = 0.78f),
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                        formatDay(item.taken_on),
                        style = MaterialTheme.typography.headlineSmall.copy(fontFeatureSettings = TNUM),
                        color = Color.White,
                        fontWeight = FontWeight.SemiBold,
                    )
                }
                if (zoom.zoomed) {
                    ZoomBadge(zoom, { onZoom(PhotoZoom()) })
                    Spacer(Modifier.width(4.dp))
                }
                GlassIconButton(Icons.Outlined.CloseFullscreen, "Exit full screen", onClick = onExit)
            }
            if (entry != null) {
                MetricOverlay(entry, entries, imperial, Modifier.padding(top = 12.dp))
            }
        }

        // Bottom: the time control, then the slots and the overlay toggle.
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .background(Brush.verticalGradient(0f to Color.Transparent, 0.35f to Color.Black.copy(alpha = 0.45f), 1f to Color.Black.copy(alpha = 0.8f)))
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .padding(start = 16.dp, end = 16.dp, top = 48.dp, bottom = 12.dp),
        ) {
            // An overlay like the rest: the photo never moves for it.
            FramingChip(item.framing, item.photo_id, Modifier.padding(bottom = 12.dp))
            if (timeline.items.size > 1) {
                TimeControl(
                    index = index,
                    count = timeline.items.size,
                    first = timeline.items.first().taken_on,
                    last = timeline.items.last().taken_on,
                    onIndex = onIndex,
                    onImage = true,
                )
                Spacer(Modifier.height(12.dp))
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (slots.size > 1) OverlaySlotSwitcher(slots, slotIndex, onSlot)
                Spacer(Modifier.weight(1f))
                GlassIconButton(Icons.Outlined.Contrast, "Even colours", onClick = onEvenColours, selected = evenColours)
                if (timeline.items.size > 1) {
                    GlassIconButton(Icons.Outlined.Layers, "Overlay the previous session", onClick = onGhost, selected = ghost)
                }
            }
        }
    }
}

/** Hides the status and navigation bars while composed; an edge swipe shows them briefly. */
@Composable
private fun HideSystemBars() {
    val view = LocalView.current
    DisposableEffect(view) {
        val window = view.context.findActivity()?.window ?: return@DisposableEffect onDispose {}
        val bars = WindowCompat.getInsetsController(window, view)
        val lightStatus = bars.isAppearanceLightStatusBars
        val lightNav = bars.isAppearanceLightNavigationBars
        bars.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        // Light icons when the bars show for a moment over the black.
        bars.isAppearanceLightStatusBars = false
        bars.isAppearanceLightNavigationBars = false
        bars.hide(WindowInsetsCompat.Type.systemBars())
        onDispose {
            bars.show(WindowInsetsCompat.Type.systemBars())
            bars.isAppearanceLightStatusBars = lightStatus
            bars.isAppearanceLightNavigationBars = lightNav
        }
    }
}

private tailrec fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}
