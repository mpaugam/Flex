package app.flex.mobile.ui.compare

import android.graphics.Bitmap
import androidx.compose.foundation.background
import androidx.compose.material.icons.automirrored.filled.ArrowBack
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
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SecondaryTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import app.flex.mobile.ui.timeline.formatDay

private val SLOT_NAMES = mapOf("front" to "Front", "back" to "Back", "side" to "Side", "bonus" to "Extra")

/** Before / after of one slot with a wipe: drag across the photo to move the line. */
@Composable
fun CompareScreen(container: AppContainer, onBack: () -> Unit) {
    var slots by remember { mutableStateOf<List<TimelineSlot>>(emptyList()) }
    var slotIndex by remember { mutableIntStateOf(0) }
    var timeline by remember { mutableStateOf<Timeline?>(null) }
    var a by remember { mutableIntStateOf(0) }
    var b by remember { mutableIntStateOf(0) }
    var split by remember { mutableFloatStateOf(0.5f) }

    LaunchedEffect(Unit) {
        slots = runCatching { container.api.timelineSlots().filter { it.count > 1 } }.getOrDefault(emptyList())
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
        if (slots.isNotEmpty()) {
            SecondaryTabRow(selectedTabIndex = slotIndex) {
                slots.forEachIndexed { i, s ->
                    Tab(selected = i == slotIndex, onClick = { slotIndex = i }, text = { Text(SLOT_NAMES[s.slot] ?: s.slot) })
                }
            }
        } else {
            Text("Add a second session to compare.", modifier = Modifier.padding(20.dp))
        }
        val t = timeline ?: return@Column
        val itemA = t.items.getOrNull(a) ?: return@Column
        val itemB = t.items.getOrNull(b) ?: return@Column
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {
            DatePicker("Before", t.items, a, Modifier.weight(1f)) { a = it }
            DatePicker("After", t.items, b, Modifier.weight(1f)) { b = it }
        }
        var bitmapA by remember { mutableStateOf<Bitmap?>(null) }
        var bitmapB by remember { mutableStateOf<Bitmap?>(null) }
        LaunchedEffect(itemA.photo_id) { bitmapA = container.bitmap(itemA.urls.display) }
        LaunchedEffect(itemB.photo_id) { bitmapB = container.bitmap(itemB.urls.display) }

        var widthPx by remember { mutableFloatStateOf(1f) }
        val frame = t.frame
        Box(
            Modifier
                .padding(horizontal = 20.dp, vertical = 12.dp)
                .weight(1f, fill = false)
                .aspectRatio((frame[2] / frame[3]).toFloat())
                .align(Alignment.CenterHorizontally)
                .clip(RoundedCornerShape(14.dp))
                .onSizeChanged { widthPx = it.width.toFloat().coerceAtLeast(1f) }
                .pointerInput(Unit) {
                    detectHorizontalDragGestures { change, _ -> split = (change.position.x / widthPx).coerceIn(0f, 1f) }
                }
                .pointerInput(Unit) {
                    detectTapGestures { split = (it.x / widthPx).coerceIn(0f, 1f) }
                },
        ) {
            AlignedPhoto(bitmapA, itemA.matrix, frame, Modifier.fillMaxSize())
            AlignedPhoto(
                bitmapB,
                itemB.matrix,
                frame,
                Modifier.fillMaxSize().drawWithContent {
                    clipRect(left = size.width * split) { this@drawWithContent.drawContent() }
                },
            )
            val density = LocalDensity.current
            Box(
                Modifier
                    .offset(x = with(density) { (widthPx * split).toDp() } - 1.dp)
                    .width(2.dp)
                    .fillMaxHeight()
                    .background(Color.White),
            )
        }
        Text(
            delta(itemA, itemB),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.align(Alignment.CenterHorizontally),
        )
    }
}

@Composable
private fun DatePicker(label: String, items: List<TimelineItem>, selected: Int, modifier: Modifier, onPick: (Int) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box(modifier) {
        TextButton(onClick = { open = true }) { Text("$label: ${formatDay(items[selected].taken_on)}") }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            items.forEachIndexed { i, item ->
                DropdownMenuItem(text = { Text(formatDay(item.taken_on)) }, onClick = {
                    onPick(i)
                    open = false
                })
            }
        }
    }
}

private fun delta(a: TimelineItem, b: TimelineItem): String {
    val days = java.time.temporal.ChronoUnit.DAYS.between(
        java.time.LocalDate.parse(a.taken_on),
        java.time.LocalDate.parse(b.taken_on),
    )
    val weight = if (a.weight_kg != null && b.weight_kg != null) " · %+.1f kg".format(b.weight_kg - a.weight_kg) else ""
    return "$days days apart$weight"
}

/** Top bar with a back arrow and the screen title, as on every Android app. */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
fun BackBar(title: String, onBack: () -> Unit) {
    androidx.compose.material3.TopAppBar(
        title = { Text(title) },
        navigationIcon = {
            androidx.compose.material3.IconButton(onClick = onBack) {
                androidx.compose.material3.Icon(
                    androidx.compose.material.icons.Icons.AutoMirrored.Filled.ArrowBack,
                    contentDescription = "Back",
                )
            }
        },
    )
}
