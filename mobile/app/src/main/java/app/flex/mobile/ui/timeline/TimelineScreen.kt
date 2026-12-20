package app.flex.mobile.ui.timeline

import android.graphics.Bitmap
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.PhotoCamera
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.outlined.Compare
import androidx.compose.material.icons.outlined.Contrast
import androidx.compose.material.icons.outlined.IosShare
import androidx.compose.material.icons.outlined.Layers
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.OpenInFull
import androidx.compose.material.icons.outlined.SystemUpdate
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.FloatingActionButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.activity.compose.BackHandler
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import app.flex.mobile.BuildConfig
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.FramingResult
import app.flex.mobile.data.RELEASES_URL
import app.flex.mobile.data.checkFraming
import app.flex.mobile.data.compareVersions
import app.flex.mobile.data.api.Timeline
import app.flex.mobile.data.api.TimelineSlot
import app.flex.mobile.ui.common.GlassIconButton
import app.flex.mobile.ui.common.SlotSwitcher
import app.flex.mobile.ui.common.TNUM
import app.flex.mobile.ui.theme.AccentDark
import java.time.temporal.ChronoUnit
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt

private val DAY = DateTimeFormatter.ofPattern("d MMMM yyyy", Locale.ENGLISH)
private const val PILL_MS = 4_000L
private val WEEKDAY = DateTimeFormatter.ofPattern("EEEE", Locale.ENGLISH)

fun formatDay(day: String): String = LocalDate.parse(day).format(DAY)

/**
 * One slot at a time (the slot switcher), the aligned photo, a scrubber over the dates.
 * On the photo: pinch to zoom, one finger to pan while zoomed, tap left or right for the
 * previous or next session. The zoom is kept per slot while moving through time.
 */
@Composable
fun TimelineScreen(
    container: AppContainer,
    onCapture: () -> Unit,
    onImport: () -> Unit,
    onRetake: (entryId: Int, slots: List<String>, imported: Boolean) -> Unit,
    onCompare: () -> Unit,
    onShare: (slot: String, label: String?, photoId: Int) -> Unit,
    onSettings: () -> Unit,
    onSignedOut: () -> Unit,
) {
    var slots by remember { mutableStateOf<List<TimelineSlot>>(emptyList()) }
    var slotIndex by remember { mutableIntStateOf(0) }
    var timeline by remember { mutableStateOf<Timeline?>(null) }
    var index by remember { mutableIntStateOf(0) }
    var ghost by remember { mutableStateOf(false) }
    var evenColours by remember { mutableStateOf(container.prefs.evenColours) }
    val toggleColours = {
        evenColours = !evenColours
        container.prefs.evenColours = evenColours
    }
    var entries by remember { mutableStateOf<List<app.flex.mobile.data.api.Entry>>(emptyList()) }
    var imperial by remember { mutableStateOf(false) }
    var username by remember { mutableStateOf("") }
    var editing by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    // Bumped when a session is deleted or newly aligned: the slots and the timeline have to be
    // fetched again.
    var sessionsChanged by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf<String?>(null) }
    // Per slot: a zoom on the abs of the front says nothing about the back.
    val zooms = remember { mutableStateMapOf<String, PhotoZoom>() }

    LaunchedEffect(sessionsChanged) {
        runCatching { container.api.timelineSlots().filter { it.count > 0 } }
            .onSuccess {
                slots = it
                slotIndex = slotIndex.coerceAtMost((it.size - 1).coerceAtLeast(0))
            }
            .onFailure { if (it is CancellationException) throw it else error = "Cannot load: ${it.message}" }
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
    LaunchedEffect(slot, sessionsChanged) {
        if (slot == null) {
            timeline = null
            return@LaunchedEffect
        }
        runCatching { container.api.timeline(slot.slot, slot.label) }
            .onSuccess { t ->
                error = null
                // A refresh stays on the photo being looked at; once that photo is deleted, on
                // the session before it; in another slot, on the latest session.
                val shown = timeline?.items?.getOrNull(index)?.photo_id
                val sameSlot = timeline?.slot == t.slot
                timeline = t
                index = t.items.indexOfFirst { it.photo_id == shown }.takeIf { it >= 0 }
                    ?: if (sameSlot) (index - 1).coerceIn(0, t.items.lastIndex.coerceAtLeast(0))
                    else t.items.lastIndex.coerceAtLeast(0)
            }
            .onFailure { if (it is CancellationException) throw it else error = "Cannot load: ${it.message}" }
    }

    // The server and the app share one version number: a newer server means a newer APK exists.
    var update by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) {
        runCatching { container.api.health().version }.onSuccess {
            update = it.takeIf { (compareVersions(BuildConfig.VERSION_NAME, it) ?: 0) < 0 }
        }
    }

    // After an upload: wait for the detection, then say what to change while a retake is easy.
    val uploaded by container.uploaded.collectAsState()
    var framing by remember { mutableStateOf<FramingResult?>(null) }
    LaunchedEffect(uploaded) {
        framing = null
        val result = checkFraming(container.api, uploaded ?: return@LaunchedEffect)
        framing = result
        if (result is FramingResult.Done) {
            sessionsChanged++ // the photos are aligned now
            if (result.tips.isNotEmpty()) return@LaunchedEffect // closing the sheet clears it
            if (result.compared > 0) delay(PILL_MS)
        } else if (result is FramingResult.Unfinished) {
            delay(PILL_MS)
        }
        container.uploaded.value = null
    }
    val tips = (framing as? FramingResult.Done)?.tips.orEmpty()
    uploaded?.takeIf { tips.isNotEmpty() }?.let { photos ->
        FramingTipsSheet(
            tips,
            imported = photos.imported,
            onRetake = {
                container.uploaded.value = null
                onRetake(photos.entryId, tips.map { it.slot }, photos.imported)
            },
            onKeep = { container.uploaded.value = null },
        )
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

    // One zoom and one step for both views, so switching to full screen keeps the same framing.
    val zoomKey = slot?.let { "${it.slot}|${it.label}" }
    val zoom = zoomKey?.let { zooms[it] } ?: PhotoZoom()
    val setZoom: (PhotoZoom) -> Unit = { z -> zoomKey?.let { zooms[it] = z } }
    val step: (Int) -> Boolean = { dir ->
        val next = index + dir
        if (t != null && next in t.items.indices) {
            index = next
            true
        } else {
            false
        }
    }
    var immersive by rememberSaveable { mutableStateOf(false) }

    if (immersive && t != null && item != null && slot != null) {
        BackHandler { immersive = false }
        ImmersivePhoto(
            timeline = t,
            index = index,
            onIndex = { index = it },
            bitmap = bitmap,
            ghostBitmap = ghostBitmap,
            ghost = ghost,
            onGhost = { ghost = !ghost },
            evenColours = evenColours,
            onEvenColours = toggleColours,
            zoom = zoom,
            onZoom = setZoom,
            onStep = step,
            dayLine = dayLine(t, index),
            entry = entries.firstOrNull { it.id == item.entry_id },
            entries = entries,
            imperial = imperial,
            slots = slots.map { it.slot },
            slotIndex = slotIndex,
            onSlot = { slotIndex = it },
            onExit = { immersive = false },
        )
        return
    }

    Box(Modifier.fillMaxSize().safeDrawingPadding()) {
        Column(Modifier.fillMaxSize()) {
            // Header: weekday and day count over a big date, the avatar at the end.
            Row(
                Modifier.fillMaxWidth().padding(start = 20.dp, end = 4.dp, top = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    if (item != null) {
                        Text(
                            dayLine(t, index),
                            style = MaterialTheme.typography.labelLarge,
                            color = MaterialTheme.colorScheme.primary,
                            fontWeight = FontWeight.SemiBold,
                        )
                    }
                    Text(
                        item?.let { formatDay(it.taken_on) } ?: "Flex",
                        style = MaterialTheme.typography.headlineMedium.copy(fontFeatureSettings = TNUM),
                        fontWeight = FontWeight.SemiBold,
                    )
                }
                UserMenu(username, update, onImport, onSettings) {
                    container.prefs.token = null
                    onSignedOut()
                }
            }
            val entry = entries.firstOrNull { it.id == item?.entry_id }
            if (entry != null) {
                MetricTiles(
                    entry,
                    entries,
                    imperial,
                    onEdit = { editing = true },
                    onDelete = { deleting = true },
                    modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp),
                )
                if (editing) {
                    MetricsDialog(
                        container,
                        entry,
                        entries,
                        imperial,
                        onDismiss = { editing = false },
                        onSaved = {
                            editing = false
                            reload++
                        },
                    )
                }
                if (deleting) {
                    DeleteSessionDialog(
                        container,
                        entry,
                        photoId = item?.photo_id,
                        slot = slot?.slot,
                        onDismiss = { deleting = false },
                        onDeleted = {
                            deleting = false
                            reload++
                            sessionsChanged++
                        },
                    )
                }
            }
            if (slots.size > 1) {
                SlotSwitcher(
                    slots.map { it.slot },
                    slotIndex,
                    { slotIndex = it },
                    Modifier.padding(start = 16.dp, end = 16.dp, top = 16.dp),
                )
            }
            error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(16.dp)) }
            // The photo and its time control share the space above the action bar.
            Column(Modifier.weight(1f).fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                if (t != null && item != null && slot != null) {
                    val frame = t.frame
                    Box(
                        Modifier
                            .padding(start = 16.dp, end = 16.dp, top = 16.dp)
                            .weight(1f, fill = false)
                            .aspectRatio((frame[2] / frame[3]).toFloat())
                            .clip(RoundedCornerShape(24.dp)),
                    ) {
                        ZoomStage(
                            zoom = zoom,
                            onZoom = setZoom,
                            onStep = step,
                            // The expand button takes the top right corner.
                            badgeAlignment = Alignment.TopStart,
                            modifier = Modifier.fillMaxSize(),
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
                        GlassIconButton(
                            Icons.Outlined.OpenInFull,
                            "Full screen",
                            onClick = { immersive = true },
                            modifier = Modifier.align(Alignment.TopEnd).padding(8.dp),
                        )
                        // Over the photo, never under it: the frame keeps its size either way.
                        FramingChip(item.framing, item.photo_id, Modifier.align(Alignment.BottomStart).padding(10.dp))
                        // The check's progress, then its outcome when there is nothing to fix.
                        val done = framing as? FramingResult.Done
                        if (uploaded != null && (done == null || (done.compared > 0 && tips.isEmpty()))) {
                            FramingCheckPill(framing, Modifier.align(Alignment.BottomCenter).padding(10.dp))
                        }
                    }
                    if (t.items.size > 1) {
                        TimeControl(
                            index = index,
                            count = t.items.size,
                            first = t.items.first().taken_on,
                            last = t.items.last().taken_on,
                            onIndex = { index = it },
                            modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp),
                        )
                    }
                }
            }
            ActionBar(
                showViews = t != null && item != null,
                canPair = (t?.items?.size ?: 0) > 1,
                ghost = ghost,
                onGhost = { ghost = !ghost },
                evenColours = evenColours,
                onEvenColours = toggleColours,
                onCompare = onCompare,
                onShare = { if (slot != null && item != null) onShare(slot.slot, slot.label, item.photo_id) },
                onCapture = onCapture,
            )
        }
    }
}

/** "Saturday · day 335" (or "· first session") for the session at [index]. */
private fun dayLine(t: Timeline, index: Int): String {
    val day = LocalDate.parse(t.items[index].taken_on)
    val since = ChronoUnit.DAYS.between(LocalDate.parse(t.items.first().taken_on), day)
    return day.format(WEEKDAY) + if (since > 0) " · day $since" else " · first session"
}

private val SHORT_DAY = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH)

/** The session scrubber, drawn as a timeline: thin track, a tick per session when few, end dates. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun TimeControl(
    index: Int,
    count: Int,
    first: String,
    last: String,
    onIndex: (Int) -> Unit,
    modifier: Modifier = Modifier,
    onImage: Boolean = false,
) {
    // Over a photo (full screen): white on the scrim, the lighter accent of the dark theme.
    val accent = if (onImage) AccentDark else MaterialTheme.colorScheme.primary
    val rail = if (onImage) Color.White.copy(alpha = 0.28f) else MaterialTheme.colorScheme.surfaceContainerHighest
    val tick = if (onImage) Color.White.copy(alpha = 0.6f) else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.6f)
    val ring = if (onImage) Color.White else MaterialTheme.colorScheme.surface
    val ends = if (onImage) Color.White.copy(alpha = 0.75f) else MaterialTheme.colorScheme.onSurfaceVariant
    val middle = if (onImage) Color.White else MaterialTheme.colorScheme.onSurface
    Column(modifier.fillMaxWidth()) {
        Slider(
            value = index.toFloat(),
            onValueChange = { onIndex(it.roundToInt()) },
            valueRange = 0f..(count - 1).toFloat(),
            steps = (count - 2).coerceAtLeast(0),
            modifier = Modifier.fillMaxWidth().height(40.dp),
            thumb = {
                Box(
                    Modifier
                        .size(24.dp)
                        .shadow(2.dp, CircleShape)
                        .background(ring, CircleShape)
                        .padding(4.dp)
                        .background(accent, CircleShape),
                )
            },
            track = { state ->
                Canvas(Modifier.fillMaxWidth().height(24.dp)) {
                    val y = size.height / 2
                    val h = 4.dp.toPx()
                    val span = state.valueRange.endInclusive - state.valueRange.start
                    val f = if (span > 0f) (state.value - state.valueRange.start) / span else 1f
                    drawLine(rail, Offset(0f, y), Offset(size.width, y), h, StrokeCap.Round)
                    drawLine(accent, Offset(0f, y), Offset(size.width * f, y), h, StrokeCap.Round)
                    if (count <= MAX_TICKS) {
                        val r = 1.5.dp.toPx()
                        for (i in 0 until count) {
                            val x = size.width * i / (count - 1)
                            if (x > size.width * f) drawCircle(tick, r, Offset(x, y))
                        }
                    }
                }
            },
        )
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(
                LocalDate.parse(first).format(SHORT_DAY),
                style = MaterialTheme.typography.labelMedium,
                color = ends,
                modifier = Modifier.weight(1f),
            )
            Text(
                "${index + 1} of $count",
                style = MaterialTheme.typography.labelMedium.copy(fontFeatureSettings = "tnum"),
                color = middle,
            )
            Text(
                LocalDate.parse(last).format(SHORT_DAY),
                style = MaterialTheme.typography.labelMedium,
                color = ends,
                textAlign = TextAlign.End,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

/** Above 40 sessions the ticks would crowd; the track alone reads better. */
private const val MAX_TICKS = 40

/**
 * The bottom bar (Material 3 Expressive toolbar + FAB): the view tools share a pill that takes the
 * width, each an icon over its label; the camera is the one accent button at the end. 64 dp tall.
 */
@Composable
private fun ActionBar(
    showViews: Boolean,
    canPair: Boolean,
    ghost: Boolean,
    onGhost: () -> Unit,
    evenColours: Boolean,
    onEvenColours: () -> Unit,
    onCompare: () -> Unit,
    onShare: () -> Unit,
    onCapture: () -> Unit,
) {
    Row(
        Modifier.fillMaxWidth().padding(16.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (showViews) {
            Surface(
                shape = CircleShape,
                color = MaterialTheme.colorScheme.surfaceContainerHigh,
                modifier = Modifier.weight(1f),
            ) {
                Row(Modifier.height(64.dp).padding(4.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    ToolSegment(Icons.Outlined.Layers, "Overlay", ghost, onGhost, Modifier.weight(1f))
                    ToolSegment(Icons.Outlined.Contrast, "Colours", evenColours, onEvenColours, Modifier.weight(1f))
                    if (canPair) {
                        ToolSegment(Icons.Outlined.Compare, "Compare", false, onCompare, Modifier.weight(1f))
                        ToolSegment(Icons.Outlined.IosShare, "Share", false, onShare, Modifier.weight(1f))
                    }
                }
            }
        } else {
            Spacer(Modifier.weight(1f))
        }
        FloatingActionButton(
            onClick = onCapture,
            shape = RoundedCornerShape(20.dp),
            containerColor = MaterialTheme.colorScheme.primary,
            contentColor = MaterialTheme.colorScheme.onPrimary,
            elevation = FloatingActionButtonDefaults.elevation(2.dp, 2.dp, 2.dp, 4.dp),
            modifier = Modifier.size(64.dp),
        ) { Icon(Icons.Filled.PhotoCamera, contentDescription = "New photo session") }
    }
}

@Composable
private fun ToolSegment(
    icon: ImageVector,
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val colors = MaterialTheme.colorScheme
    Surface(
        onClick = onClick,
        shape = CircleShape,
        color = if (selected) colors.secondaryContainer else Color.Transparent,
        contentColor = if (selected) colors.primary else colors.onSurface,
        modifier = modifier.fillMaxHeight().semantics { this.selected = selected },
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(2.dp, Alignment.CenterVertically),
        ) {
            Icon(icon, contentDescription = null, modifier = Modifier.size(22.dp))
            Text(label, style = MaterialTheme.typography.labelMedium, maxLines = 1)
        }
    }
}

/** Round avatar with the account's initial; its menu holds the account, Import from gallery,
 * Settings and Sign out.
 * [update]: the newer version the server runs, shown as a dot and a menu item. */
@Composable
fun UserMenu(username: String, update: String?, onImport: () -> Unit, onSettings: () -> Unit, onSignOut: () -> Unit) {
    var open by remember { mutableStateOf(false) }
    val browser = androidx.compose.ui.platform.LocalUriHandler.current
    Box {
        androidx.compose.material3.Surface(
            onClick = { open = true },
            shape = androidx.compose.foundation.shape.CircleShape,
            color = MaterialTheme.colorScheme.primaryContainer,
            contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
            modifier = Modifier.padding(end = 12.dp).size(44.dp),
        ) {
            Box(contentAlignment = Alignment.Center) {
                Text(
                    username.take(1).uppercase().ifEmpty { "?" },
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                )
            }
        }
        if (update != null) {
            Box(
                Modifier
                    .align(Alignment.TopEnd)
                    .padding(end = 12.dp)
                    .size(14.dp)
                    .background(MaterialTheme.colorScheme.surface, CircleShape)
                    .padding(2.dp)
                    .background(MaterialTheme.colorScheme.primary, CircleShape)
                    .semantics { contentDescription = "App update available" },
            )
        }
        androidx.compose.material3.DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            Text(
                username,
                style = MaterialTheme.typography.titleSmall,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
            )
            androidx.compose.material3.HorizontalDivider()
            if (update != null) {
                androidx.compose.material3.DropdownMenuItem(
                    text = { Text("Update to $update") },
                    leadingIcon = {
                        Icon(Icons.Outlined.SystemUpdate, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                    },
                    onClick = {
                        open = false
                        runCatching { browser.openUri(RELEASES_URL) }
                    },
                )
            }
            androidx.compose.material3.DropdownMenuItem(
                text = { Text("Import from gallery") },
                leadingIcon = { Icon(Icons.Outlined.PhotoLibrary, contentDescription = null) },
                onClick = {
                    open = false
                    onImport()
                },
            )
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
