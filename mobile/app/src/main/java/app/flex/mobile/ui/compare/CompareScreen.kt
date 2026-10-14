package app.flex.mobile.ui.compare

import android.graphics.Bitmap
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.api.Timeline
import app.flex.mobile.data.api.TimelineItem
import app.flex.mobile.data.api.TimelineSlot
import app.flex.mobile.ui.timeline.AlignedPhoto
import app.flex.mobile.ui.common.BackBar
import app.flex.mobile.ui.common.SessionPicker
import app.flex.mobile.ui.common.SlotSwitcher
import app.flex.mobile.ui.common.TNUM
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.UnfoldMore
import androidx.compose.material3.Icon
import androidx.compose.material3.Surface
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.text.font.FontWeight


/** Before / after of one slot with a wipe: drag across the photo to move the line. */
@Composable
fun CompareScreen(container: AppContainer, onBack: () -> Unit) {
    var slots by remember { mutableStateOf<List<TimelineSlot>>(emptyList()) }
    var slotIndex by remember { mutableIntStateOf(0) }
    var timeline by remember { mutableStateOf<Timeline?>(null) }
    var a by remember { mutableIntStateOf(0) }
    var b by remember { mutableIntStateOf(0) }
    var split by remember { mutableFloatStateOf(0.5f) }

    var imperial by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        slots = runCatching { container.api.timelineSlots().filter { it.count > 1 } }.getOrDefault(emptyList())
        imperial = runCatching { container.api.me().weight_unit == "lb" }.getOrDefault(false)
    }
    val slot = slots.getOrNull(slotIndex)
    LaunchedEffect(slot) {
        if (slot == null) return@LaunchedEffect
        runCatching { container.api.timeline(slot.slot, slot.label) }.onSuccess {
            timeline = it
            a = 0
            b = it.items.lastIndex
        }
    }

    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        BackBar("Compare", onBack)
        if (slots.size > 1) {
            SlotSwitcher(slots.map { it.slot }, slotIndex, { slotIndex = it }, Modifier.padding(horizontal = 16.dp))
        } else if (slots.isEmpty()) {
            Text(
                "Add a second session to compare.",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(20.dp),
            )
        }
        val t = timeline ?: return@Column
        val itemA = t.items.getOrNull(a) ?: return@Column
        val itemB = t.items.getOrNull(b) ?: return@Column
        Row(
            Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            SessionPicker("Before", t.items, a, Modifier.weight(1f)) { a = it }
            SessionPicker("After", t.items, b, Modifier.weight(1f), accent = true) { b = it }
        }
        var bitmapA by remember { mutableStateOf<Bitmap?>(null) }
        var bitmapB by remember { mutableStateOf<Bitmap?>(null) }
        LaunchedEffect(itemA.photo_id) { bitmapA = container.bitmap(itemA.urls.display) }
        LaunchedEffect(itemB.photo_id) { bitmapB = container.bitmap(itemB.urls.display) }

        var widthPx by remember { mutableFloatStateOf(1f) }
        val frame = t.frame
        Box(
            Modifier
                .padding(start = 16.dp, end = 16.dp, top = 16.dp)
                .weight(1f, fill = false)
                .aspectRatio((frame[2] / frame[3]).toFloat())
                .align(Alignment.CenterHorizontally)
                .clip(RoundedCornerShape(24.dp))
                .onSizeChanged { widthPx = it.width.toFloat().coerceAtLeast(1f) }
                .pointerInput(Unit) {
                    detectHorizontalDragGestures { change, _ -> split = (change.position.x / widthPx).coerceIn(0f, 1f) }
                }
                .pointerInput(Unit) {
                    detectTapGestures { split = (it.x / widthPx).coerceIn(0f, 1f) }
                },
        ) {
            // Even colours follows the viewer's toggle.
            val even = container.prefs.evenColours
            AlignedPhoto(bitmapA, itemA.matrix, frame, Modifier.fillMaxSize(), gain = itemA.colour_gain.takeIf { even })
            AlignedPhoto(
                bitmapB,
                itemB.matrix,
                frame,
                Modifier.fillMaxSize().drawWithContent {
                    clipRect(left = size.width * split) { this@drawWithContent.drawContent() }
                },
                gain = itemB.colour_gain.takeIf { even },
            )
            val density = LocalDensity.current
            val x = with(density) { (widthPx * split).toDp() }
            Box(
                Modifier
                    .offset(x = x - 1.dp)
                    .width(2.dp)
                    .fillMaxHeight()
                    .background(Color.White),
            )
            // The handle: a round grip on the line, so the wipe reads as draggable.
            Surface(
                shape = CircleShape,
                color = Color.White,
                contentColor = Color(0xFF0D1117),
                shadowElevation = 3.dp,
                modifier = Modifier.align(Alignment.CenterStart).offset(x = x - 20.dp).size(40.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(Icons.Outlined.UnfoldMore, contentDescription = null, modifier = Modifier.rotate(90f).size(22.dp))
                }
            }
            PhotoTag("Before", Modifier.align(Alignment.BottomStart))
            PhotoTag("After", Modifier.align(Alignment.BottomEnd))
        }
        Row(
            Modifier.align(Alignment.CenterHorizontally).padding(top = 12.dp, bottom = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            deltas(itemA, itemB, imperial).forEach { DeltaChip(it) }
        }
    }
}

@Composable
private fun PhotoTag(text: String, modifier: Modifier) {
    Surface(
        shape = CircleShape,
        color = Color.Black.copy(alpha = 0.5f),
        contentColor = Color.White,
        modifier = modifier.padding(12.dp),
    ) {
        Text(
            text,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
        )
    }
}

@Composable
private fun DeltaChip(text: String) {
    Surface(shape = CircleShape, color = MaterialTheme.colorScheme.secondaryContainer) {
        Text(
            text,
            style = MaterialTheme.typography.labelLarge.copy(fontFeatureSettings = TNUM),
            color = MaterialTheme.colorScheme.onSecondaryContainer,
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
        )
    }
}

private fun deltas(a: TimelineItem, b: TimelineItem, imperial: Boolean): List<String> {
    val days = java.time.temporal.ChronoUnit.DAYS.between(
        java.time.LocalDate.parse(a.taken_on),
        java.time.LocalDate.parse(b.taken_on),
    )
    val out = mutableListOf("$days days apart")
    if (a.weight_kg != null && b.weight_kg != null) {
        val change = (b.weight_kg - a.weight_kg) * if (imperial) 2.20462262185 else 1.0
        out += "%+.1f %s".format(change, if (imperial) "lb" else "kg").replace('-', '−')
    }
    return out
}
