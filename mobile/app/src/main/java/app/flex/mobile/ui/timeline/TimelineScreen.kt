package app.flex.mobile.ui.timeline

import android.graphics.Bitmap
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.PhotoCamera
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SecondaryTabRow
import androidx.compose.material3.Slider
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.api.Timeline
import app.flex.mobile.data.api.TimelineSlot
import app.flex.mobile.ui.theme.Warn
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

private val SLOT_NAMES = mapOf("front" to "Front", "back" to "Back", "side" to "Side", "bonus" to "Extra")
private val DAY = DateTimeFormatter.ofPattern("d MMMM yyyy", Locale.ENGLISH)

fun formatDay(day: String): String = LocalDate.parse(day).format(DAY)

/** One slot at a time (tabs, or swipe), the aligned photo, a scrubber over the dates. */
@Composable
fun TimelineScreen(
    container: AppContainer,
    onCapture: () -> Unit,
    onCompare: () -> Unit,
    onSettings: () -> Unit,
    onSignedOut: () -> Unit,
) {
    var slots by remember { mutableStateOf<List<TimelineSlot>>(emptyList()) }
    var slotIndex by remember { mutableIntStateOf(0) }
    var timeline by remember { mutableStateOf<Timeline?>(null) }
    var index by remember { mutableIntStateOf(0) }
    var ghost by remember { mutableStateOf(false) }
    var entries by remember { mutableStateOf<List<app.flex.mobile.data.api.Entry>>(emptyList()) }
    var imperial by remember { mutableStateOf(false) }
    var username by remember { mutableStateOf("") }
    var editing by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        runCatching { container.api.timelineSlots().filter { it.count > 0 } }
            .onSuccess { slots = it }
            .onFailure { error = "Cannot load: ${it.message}" }
    }
    // Health Connect sync on every launch (silent; only fills empty weight and body fat).
    val context = androidx.compose.ui.platform.LocalContext.current
    LaunchedEffect(Unit) {
        val sync = app.flex.mobile.data.HealthSync(context, container)
        val filled = runCatching {
            if (sync.available() && sync.granted()) sync.run() else null
        }.getOrNull()
        if (filled != null && (filled.weights > 0 || filled.bodyFat > 0)) reload++
    }
    LaunchedEffect(reload) {
        runCatching { container.api.entries() }.onSuccess { entries = it }
        runCatching { container.api.me() }.onSuccess {
            imperial = it.weight_unit == "lb"
            username = it.username
        }
    }
    val slot = slots.getOrNull(slotIndex)
    LaunchedEffect(slot) {
        if (slot == null) return@LaunchedEffect
        runCatching { container.api.timeline(slot.slot, slot.label) }
            .onSuccess { t ->
                timeline = t
                index = t.items.lastIndex.coerceAtLeast(0)
            }
            .onFailure { error = "Cannot load: ${it.message}" }
    }

    val t = timeline
    val item = t?.items?.getOrNull(index)
    val previous = t?.items?.getOrNull(index - 1)
    var bitmap by remember { mutableStateOf<Bitmap?>(null) }
    var ghostBitmap by remember { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(item?.photo_id) { bitmap = item?.let { container.bitmap(it.urls.display) } }
    LaunchedEffect(previous?.photo_id, ghost) {
        ghostBitmap = if (ghost) previous?.let { container.bitmap(it.urls.display) } else null
    }
    // Preload the neighbours so scrubbing feels instant.
    LaunchedEffect(index, t) {
        t?.items?.let { items ->
            for (i in listOf(index - 1, index + 1, index - 2, index + 2)) {
                items.getOrNull(i)?.let { container.bitmap(it.urls.display) }
            }
        }
    }

    Box(Modifier.fillMaxSize().safeDrawingPadding()) {
        // The bottom is kept for the camera button, so the slider and chips never sit under it.
        Column(Modifier.fillMaxSize().padding(bottom = FAB_ZONE)) {
            Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 4.dp, top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(item?.let { formatDay(it.taken_on) } ?: "Flex", style = MaterialTheme.typography.headlineMedium)
                    val entry = entries.firstOrNull { it.id == item?.entry_id }
                    if (entry != null) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                metricsLine(entry, imperial).ifEmpty { "No weight yet" },
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.weight(1f, fill = false),
                            )
                            androidx.compose.material3.TextButton(onClick = { editing = true }) {
                                Text(if (entry.weight_kg == null) "Add" else "Edit")
                            }
                        }
                        if (editing) {
                            MetricsDialog(
                                container,
                                entry,
                                imperial,
                                onDismiss = { editing = false },
                                onSaved = {
                                    editing = false
                                    reload++
                                },
                            )
                        }
                    }
                }
                UserMenu(username, onSettings) {
                    container.prefs.token = null
                    onSignedOut()
                }
            }
            if (slots.isNotEmpty()) {
                SecondaryTabRow(selectedTabIndex = slotIndex) {
                    slots.forEachIndexed { i, s ->
                        Tab(selected = i == slotIndex, onClick = { slotIndex = i }, text = {
                            Text(SLOT_NAMES[s.slot] ?: s.slot)
                        })
                    }
                }
            }
            error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(20.dp)) }
            if (t != null && item != null) {
                val frame = t.frame
                AlignedPhoto(
                    bitmap = bitmap,
                    matrix = item.matrix,
                    frame = frame,
                    ghost = ghostBitmap,
                    ghostMatrix = previous?.matrix,
                    modifier = Modifier
                        .padding(horizontal = 20.dp, vertical = 12.dp)
                        .weight(1f, fill = false)
                        .aspectRatio((frame[2] / frame[3]).toFloat())
                        .clip(RoundedCornerShape(14.dp))
                        .align(Alignment.CenterHorizontally)
                        .pointerInput(slots.size) {
                            var dx = 0f
                            detectHorizontalDragGestures(
                                onDragStart = { dx = 0f },
                                onDragEnd = {
                                    if (dx < -80 && slotIndex < slots.lastIndex) slotIndex++
                                    if (dx > 80 && slotIndex > 0) slotIndex--
                                },
                            ) { _, amount -> dx += amount }
                        },
                )
                if (item.framing.isNotEmpty()) {
                    Text(
                        "Framing: " + item.framing.joinToString(", ") { framingText(it.code, it.value) },
                        color = Warn,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(horizontal = 20.dp),
                    )
                }
                if (t.items.size > 1) {
                    Slider(
                        value = index.toFloat(),
                        onValueChange = { index = it.toInt() },
                        valueRange = 0f..t.items.lastIndex.toFloat(),
                        steps = (t.items.size - 2).coerceAtLeast(0),
                        modifier = Modifier.padding(horizontal = 20.dp),
                    )
                }
                Row(Modifier.padding(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = ghost, onClick = { ghost = !ghost }, label = { Text("Overlay previous session") })
                    FilterChip(selected = false, onClick = onCompare, label = { Text("Compare") })
                }
            }
        }
        FloatingActionButton(
            onClick = onCapture,
            modifier = Modifier.align(Alignment.BottomEnd).padding(20.dp),
        ) { Icon(Icons.Filled.PhotoCamera, contentDescription = "New photo session") }
    }
}

/** Camera button (56 dp) with its 20 dp margin, plus room to breathe above it. */
private val FAB_ZONE = 92.dp

fun framingText(code: String, value: Double?): String {
    val v = value?.let { if (it % 1.0 == 0.0) it.toInt().toString() else it.toString() } ?: ""
    return when (code) {
        "farther" -> "farther from the camera (body $v% smaller)"
        "closer" -> "closer to the camera (body $v% larger)"
        "tilted" -> "phone tilted $v°"
        "left" -> "$v% further left"
        "right" -> "$v% further right"
        "proportions" -> "camera height or angle differs"
        "head_edge" -> "head touches the top edge"
        "feet_edge" -> "feet touch the bottom edge"
        else -> code
    }
}

fun metricsLine(entry: app.flex.mobile.data.api.Entry, imperial: Boolean): String {
    val parts = mutableListOf<String>()
    entry.weight_kg?.let { parts += if (imperial) "%.1f lb".format(it * 2.20462262185) else "%.1f kg".format(it) }
    entry.body_fat_pct?.let { parts += "%.1f%% fat".format(it) }
    entry.waist_cm?.let { parts += if (imperial) "waist %.1f in".format(it / 2.54) else "waist %.1f cm".format(it) }
    return parts.joinToString(" · ")
}

/** Round avatar with the account's initial; its menu holds the account, Settings and Sign out. */
@Composable
fun UserMenu(username: String, onSettings: () -> Unit, onSignOut: () -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        androidx.compose.material3.Surface(
            onClick = { open = true },
            shape = androidx.compose.foundation.shape.CircleShape,
            color = MaterialTheme.colorScheme.surfaceVariant,
            modifier = Modifier.padding(end = 12.dp).size(40.dp),
        ) {
            Box(contentAlignment = Alignment.Center) {
                Text(
                    username.take(1).uppercase().ifEmpty { "?" },
                    style = MaterialTheme.typography.titleMedium,
                )
            }
        }
        androidx.compose.material3.DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            Text(
                username,
                style = MaterialTheme.typography.titleSmall,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
            )
            androidx.compose.material3.HorizontalDivider()
            androidx.compose.material3.DropdownMenuItem(
                text = { Text("Settings") },
                leadingIcon = { Icon(Icons.Filled.Settings, contentDescription = null) },
                onClick = {
                    open = false
                    onSettings()
                },
            )
            androidx.compose.material3.DropdownMenuItem(
                text = { Text("Sign out") },
                onClick = {
                    open = false
                    onSignOut()
                },
            )
        }
    }
}
