package app.flex.mobile.ui.timeline

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateCentroid
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.Icon
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import app.flex.mobile.ui.common.TNUM
import kotlinx.coroutines.launch
import kotlin.math.abs

/**
 * Zoom of the timeline photo, in the photo frame's own terms: a scale around the frame's
 * centre and a translation as a fraction of the frame size. Every photo of a timeline is drawn
 * in the same display frame, so one zoom shows the same part of the body on every session.
 */
@Immutable
data class PhotoZoom(val scale: Float = 1f, val x: Float = 0f, val y: Float = 0f) {
    val zoomed: Boolean get() = scale > 1.01f
}

const val MAX_ZOOM = 5f
private const val DOUBLE_TAP_ZOOM = 2.5f

/** Zoom by [factor] keeping [centroid] still, then pan; the photo never leaves the frame. */
fun PhotoZoom.transformed(factor: Float, pan: Offset, centroid: Offset, size: IntSize): PhotoZoom {
    val w = size.width.toFloat().coerceAtLeast(1f)
    val h = size.height.toFloat().coerceAtLeast(1f)
    val s2 = (scale * factor).coerceIn(1f, MAX_ZOOM)
    // Screen point p = c + s (q - c) + t, with c the centre: keep the content under the centroid.
    val gx = centroid.x - w / 2
    val gy = centroid.y - h / 2
    val tx = gx - (s2 / scale) * (gx - x * w) + pan.x
    val ty = gy - (s2 / scale) * (gy - y * h) + pan.y
    return clamped(s2, tx / w, ty / h)
}

private fun clamped(scale: Float, x: Float, y: Float): PhotoZoom {
    if (scale <= 1.01f) return PhotoZoom()
    val limit = (scale - 1f) / 2f // the scaled edge may reach the frame edge, no further
    return PhotoZoom(scale, x.coerceIn(-limit, limit), y.coerceIn(-limit, limit))
}

/**
 * The photo stage of the timeline. Pinch zooms, one finger pans while zoomed, a tap on the left
 * third goes to the previous session and on the right third to the next (stories style), and a
 * double tap in the middle zooms in there or back out. [onStep] returns false at either end.
 */
@Composable
fun ZoomStage(
    zoom: PhotoZoom,
    onZoom: (PhotoZoom) -> Unit,
    onStep: (Int) -> Boolean,
    modifier: Modifier = Modifier,
    badgeAlignment: Alignment? = Alignment.TopEnd,
    content: @Composable BoxScope.() -> Unit,
) {
    val currentZoom by rememberUpdatedState(zoom)
    val zoomTo by rememberUpdatedState(onZoom)
    val step by rememberUpdatedState(onStep)
    val haptics = LocalHapticFeedback.current
    val scope = rememberCoroutineScope()
    // A chevron that flashes on the side that was tapped.
    val hint = remember { Animatable(0f) }
    var hintSide by remember { mutableIntStateOf(0) }

    Box(
        modifier
            .semantics { contentDescription = "Photo. Tap left or right for the previous or next session; pinch to zoom." }
            .pointerInput(Unit) {
                var lastCentreTap = 0L
                var lastCentrePos = Offset.Zero
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    val slop = viewConfiguration.touchSlop
                    var drift = Offset.Zero
                    var moved = false
                    var multi = false
                    var event: androidx.compose.ui.input.pointer.PointerEvent
                    // Accumulated here: pointer events can outpace recomposition.
                    var z = currentZoom
                    do {
                        event = awaitPointerEvent()
                        if (event.changes.count { it.pressed } > 1) multi = true
                        val factor = event.calculateZoom()
                        val pan = event.calculatePan()
                        if (!moved) {
                            drift += pan
                            moved = drift.getDistance() > slop || abs(factor - 1f) > 0.02f
                        }
                        if (moved && (multi || z.zoomed)) {
                            val centroid = event.calculateCentroid(useCurrent = false)
                            if (centroid.isSpecified()) {
                                z = z.transformed(factor, pan, centroid, size)
                                zoomTo(z)
                            }
                            event.changes.forEach { if (it.positionChanged()) it.consume() }
                        }
                    } while (event.changes.any { it.pressed })
                    // A child (the zoom badge) handled it, or it was a drag or a pinch: not a tap.
                    if (moved || multi || event.changes.any { it.isConsumed }) return@awaitEachGesture

                    val x = down.position.x / size.width
                    when {
                        x < 1f / 3 || x > 2f / 3 -> {
                            val dir = if (x < 1f / 3) -1 else 1
                            val ok = step(dir)
                            haptics.performHapticFeedback(if (ok) HapticFeedbackType.SegmentTick else HapticFeedbackType.Reject)
                            hintSide = dir
                            scope.launch {
                                hint.snapTo(if (ok) 1f else 0.4f)
                                hint.animateTo(0f, tween(450))
                            }
                        }
                        down.uptimeMillis - lastCentreTap < viewConfiguration.doubleTapTimeoutMillis &&
                            (down.position - lastCentrePos).getDistance() < slop * 4 -> {
                            lastCentreTap = 0L
                            zoomTo(
                                if (currentZoom.zoomed) {
                                    PhotoZoom()
                                } else {
                                    PhotoZoom().transformed(DOUBLE_TAP_ZOOM, Offset.Zero, down.position, size)
                                },
                            )
                            haptics.performHapticFeedback(HapticFeedbackType.ContextClick)
                        }
                        else -> {
                            lastCentreTap = down.uptimeMillis
                            lastCentrePos = down.position
                        }
                    }
                }
            },
    ) {
        Box(
            Modifier
                .fillMaxSize()
                .graphicsLayer {
                    scaleX = zoom.scale
                    scaleY = zoom.scale
                    translationX = zoom.x * size.width
                    translationY = zoom.y * size.height
                },
            content = content,
        )
        if (hintSide != 0 && hint.value > 0f) {
            val left = hintSide < 0
            Box(
                Modifier
                    .align(if (left) Alignment.CenterStart else Alignment.CenterEnd)
                    .fillMaxHeight()
                    .fillMaxWidth(0.22f)
                    .alpha(hint.value)
                    .background(
                        Brush.horizontalGradient(
                            if (left) listOf(Color.Black.copy(alpha = 0.28f), Color.Transparent)
                            else listOf(Color.Transparent, Color.Black.copy(alpha = 0.28f)),
                        ),
                    ),
                contentAlignment = if (left) Alignment.CenterStart else Alignment.CenterEnd,
            ) {
                Icon(
                    if (left) Icons.AutoMirrored.Filled.KeyboardArrowLeft else Icons.AutoMirrored.Filled.KeyboardArrowRight,
                    contentDescription = null,
                    tint = Color.White,
                    modifier = Modifier.padding(horizontal = 4.dp).size(36.dp),
                )
            }
        }
        if (zoom.zoomed && badgeAlignment != null) {
            ZoomBadge(zoom, { zoomTo(PhotoZoom()) }, Modifier.align(badgeAlignment).padding(12.dp))
        }
    }
}

/** The zoom level as a dark chip; tapping it resets (the same as a double tap in the middle). */
@Composable
fun ZoomBadge(zoom: PhotoZoom, onReset: () -> Unit, modifier: Modifier = Modifier) {
    Surface(
        onClick = onReset,
        shape = CircleShape,
        color = Color.Black.copy(alpha = 0.55f),
        contentColor = Color.White,
        modifier = modifier.semantics { contentDescription = "Zoom %.1f times, tap to reset".format(zoom.scale) },
    ) {
        Text(
            "%.1f×".format(zoom.scale),
            style = MaterialTheme.typography.labelLarge.copy(fontFeatureSettings = TNUM),
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
        )
    }
}

private fun Offset.isSpecified(): Boolean = this != Offset.Unspecified
