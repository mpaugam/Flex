package app.flex.mobile.ui.share

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.IosShare
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.api.TimelapseRequest
import app.flex.mobile.data.api.Timeline
import app.flex.mobile.data.api.TimelineSlot
import app.flex.mobile.ui.common.BackBar
import app.flex.mobile.ui.common.PillSwitcher
import app.flex.mobile.ui.common.SectionCard
import app.flex.mobile.ui.common.SessionPicker
import app.flex.mobile.ui.common.SlotSwitcher
import app.flex.mobile.ui.common.SwitchRow
import app.flex.mobile.ui.common.TNUM
import java.io.File
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.Dispatchers

private enum class CardFormat(val key: String, val label: String, val ratio: Float) {
    Story("story", "Story 9:16", 9f / 16f),
    Post("post", "Post 4:5", 4f / 5f),
}

/**
 * A before/after card for Instagram, rendered by the server: still (`/api/export/social.png`)
 * or animated (an MP4 through every session in between, `/api/export/timelapse`). Pick the two
 * sessions of one slot, the format and the look, see the card, then share it through the
 * Android share sheet or save it (Pictures/Flex, or Movies/Flex for the video).
 */
@Composable
fun ShareScreen(container: AppContainer, slot: String, label: String?, photoId: Int, onBack: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }

    var slots by remember { mutableStateOf<List<TimelineSlot>>(emptyList()) }
    var slotIndex by remember { mutableIntStateOf(0) }
    var timeline by remember { mutableStateOf<Timeline?>(null) }
    var a by remember { mutableIntStateOf(0) }
    var b by remember { mutableIntStateOf(0) }
    var format by remember { mutableStateOf(CardFormat.Story) }
    var blurFace by remember { mutableStateOf(false) }
    var blurBackground by remember { mutableStateOf(false) }
    var evenColours by remember { mutableStateOf(false) }
    var card by remember { mutableStateOf<ByteArray?>(null) }
    var preview by remember { mutableStateOf<ImageBitmap?>(null) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var initial by remember { mutableStateOf(true) }
    // Animated mode: the rendered MP4 (in cache/video/), the format it was made for, the job.
    var animated by remember { mutableStateOf(false) }
    var video by remember { mutableStateOf<File?>(null) }
    var videoFormat by remember { mutableStateOf<CardFormat?>(null) }
    var rendering by remember { mutableStateOf(false) }
    var progress by remember { mutableFloatStateOf(0f) }
    var renderRun by remember { mutableIntStateOf(0) }
    val videoDir = remember { File(context.cacheDir, "video") }
    // Rendered videos stay only while this screen is open.
    DisposableEffect(Unit) { onDispose { videoDir.deleteRecursively() } }

    LaunchedEffect(Unit) {
        runCatching { container.api.timelineSlots().filter { it.count > 1 } }
            .onSuccess { list ->
                slots = list
                slotIndex = list.indexOfFirst { it.slot == slot && it.label == label }.coerceAtLeast(0)
            }
            .onFailure { if (it is CancellationException) throw it else error = "Cannot load: ${it.message}" }
    }
    val current = slots.getOrNull(slotIndex)
    LaunchedEffect(current) {
        if (current == null) return@LaunchedEffect
        runCatching { container.api.timeline(current.slot, current.label) }
            .onSuccess { t ->
                // Defaults: the first session, and the one on screen in the timeline.
                a = 0
                b = if (initial) t.items.indexOfFirst { it.photo_id == photoId }.takeIf { it > 0 } ?: t.items.lastIndex else t.items.lastIndex
                initial = false
                timeline = t
            }
            .onFailure { if (it is CancellationException) throw it else error = "Cannot load: ${it.message}" }
    }

    val t = timeline
    val photoA = t?.items?.getOrNull(a)
    val photoB = t?.items?.getOrNull(b)
    // The card follows every choice; a short pause lets several taps make one request.
    LaunchedEffect(animated, photoA?.photo_id, photoB?.photo_id, format, blurFace, blurBackground, evenColours) {
        if (animated || photoA == null || photoB == null) return@LaunchedEffect
        loading = true
        error = null
        delay(250)
        try {
            val bytes = container.fetch(
                "/api/export/social.png?a=${photoA.photo_id}&b=${photoB.photo_id}&format=${format.key}" +
                    "&blur_face=$blurFace&blur_background=$blurBackground&even_colours=$evenColours",
            )
            preview = withContext(Dispatchers.Default) { BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap() }
            card = bytes
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            card = null
            error = "Cannot make the card: ${e.message ?: e.javaClass.simpleName}"
        } finally {
            loading = false
        }
    }

    // Animated: every change starts a new job after a short pause; a newer change cancels the
    // wait for the older job, whose result is then ignored.
    LaunchedEffect(animated, current, photoA?.photo_id, photoB?.photo_id, format, blurFace, blurBackground, evenColours) {
        if (!animated || current == null || photoA == null || photoB == null) return@LaunchedEffect
        val run = ++renderRun
        rendering = true
        progress = 0f
        error = null
        delay(400)
        try {
            val (start, end) = listOf(photoA.taken_on, photoB.taken_on).sorted()
            var job = container.api.startTimelapse(
                TimelapseRequest(
                    slot = current.slot,
                    label = current.label,
                    start = start,
                    end = end,
                    card = format.key,
                    blur_face = blurFace,
                    blur_background = blurBackground,
                    even_colours = evenColours,
                ),
            )
            while (job.status != "done" && job.status != "failed") {
                delay(500)
                job = container.api.timelapseJob(job.id)
                progress = job.progress.toFloat()
            }
            if (job.status == "failed") throw IOException(job.error ?: "rendering failed")
            videoDir.mkdirs()
            val file = File(videoDir, "${job.id}.mp4")
            container.download(job.url ?: "/api/export/timelapse/${job.id}/file", file)
            videoDir.listFiles()?.filter { it != file }?.forEach { it.delete() }
            video = file
            videoFormat = format
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            error = "Cannot make the video: ${e.message ?: e.javaClass.simpleName}"
        } finally {
            if (run == renderRun) rendering = false
        }
    }

    fun fileName(): String {
        val days = listOfNotNull(photoA?.taken_on, photoB?.taken_on).sorted()
        return if (animated) {
            "flex-${format.key}-animated-${days.joinToString("-")}.mp4"
        } else {
            "flex-${format.key}-${days.joinToString("-")}.png"
        }
    }

    fun save() {
        if (animated) {
            val file = video ?: return
            val where = saveVideoToGallery(context, file, fileName())
            scope.launch { snackbar.showSnackbar(if (where != null) "Saved in Movies/Flex" else "Could not save the video") }
            return
        }
        val bytes = card ?: return
        val where = saveImageToGallery(context, bytes, fileName())
        scope.launch { snackbar.showSnackbar(if (where != null) "Saved in Pictures/Flex" else "Could not save the image") }
    }
    // Android 9 needs a permission to write in Pictures; 10+ does not.
    val askStorage = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok) save() else scope.launch { snackbar.showSnackbar("Storage permission is needed to save") }
    }

    Box(Modifier.fillMaxSize().safeDrawingPadding()) {
        Column(Modifier.fillMaxSize()) {
            BackBar("Before and after", onBack)
            Column(
                Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                if (animated) {
                    VideoPreview(
                        video.takeIf { videoFormat == format },
                        format.ratio,
                        rendering,
                        progress,
                        Modifier.fillMaxWidth().padding(top = 4.dp),
                    )
                } else {
                    CardPreview(preview, format.ratio, loading, Modifier.fillMaxWidth().padding(top = 4.dp))
                }
                PillSwitcher(listOf("Still", "Animated"), if (animated) 1 else 0, { animated = it == 1 })
                PillSwitcher(CardFormat.entries.map { it.label }, format.ordinal, { format = CardFormat.entries[it] })
                if (slots.size > 1) {
                    SlotSwitcher(slots.map { it.slot }, slotIndex, { slotIndex = it })
                }
                if (t != null) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        SessionPicker("Before", t.items, a, Modifier.weight(1f)) { a = it }
                        SessionPicker("After", t.items, b, Modifier.weight(1f), accent = true) { b = it }
                    }
                }
                SectionCard("Look") {
                    SwitchRow(
                        "Blur face",
                        "Hides the face only. Not anonymity: body, tattoos and the room can still tell who it is.",
                        blurFace,
                    ) { blurFace = it }
                    SwitchRow("Blur background", "Keeps only you sharp.", blurBackground) { blurBackground = it }
                    SwitchRow("Even colours", "Evens out light and white balance between the two photos.", evenColours) { evenColours = it }
                }
                error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium) }
                Spacer(Modifier.height(4.dp))
            }
            // Bottom actions in their own area: Save (tonal), Share (the one accent button).
            Row(
                Modifier.fillMaxWidth().padding(16.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                val ready = if (animated) video != null && videoFormat == format && !rendering else card != null && !loading
                FilledTonalButton(
                    enabled = ready,
                    onClick = {
                        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q &&
                            ContextCompat.checkSelfPermission(context, Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED
                        ) {
                            askStorage.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                        } else {
                            save()
                        }
                    },
                    modifier = Modifier.weight(1f).height(56.dp),
                ) {
                    Icon(Icons.Outlined.Download, contentDescription = null, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(8.dp))
                    Text("Save", style = MaterialTheme.typography.labelLarge)
                }
                Button(
                    enabled = ready,
                    onClick = {
                        if (animated) {
                            video?.let { shareVideo(context, it, fileName()) }
                        } else {
                            card?.let { shareImage(context, it, fileName()) }
                        }
                    },
                    modifier = Modifier.weight(1f).height(56.dp),
                ) {
                    Icon(Icons.Outlined.IosShare, contentDescription = null, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(8.dp))
                    Text("Share", style = MaterialTheme.typography.labelLarge)
                }
            }
        }
        SnackbarHost(snackbar, Modifier.align(Alignment.BottomCenter).padding(bottom = 88.dp))
    }
}

/** The card as the server renders it, at its own aspect, with a quiet spinner while a new one
 * is on its way (the previous card stays visible meanwhile). */
@Composable
private fun CardPreview(image: ImageBitmap?, ratio: Float, loading: Boolean, modifier: Modifier) {
    val colors = MaterialTheme.colorScheme
    Box(
        modifier
            .clip(RoundedCornerShape(28.dp))
            .background(colors.surfaceContainerLow)
            .padding(vertical = 16.dp)
            .animateContentSize(),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier
                .height(320.dp)
                .aspectRatio(ratio)
                .clip(RoundedCornerShape(16.dp))
                .background(colors.surfaceContainerHighest),
            contentAlignment = Alignment.Center,
        ) {
            if (image != null) {
                Image(image, contentDescription = "Card preview", contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize())
            }
            if (loading) {
                Box(
                    Modifier.fillMaxSize().background(colors.scrim.copy(alpha = if (image != null) 0.25f else 0f)),
                    contentAlignment = Alignment.Center,
                ) {
                    CircularProgressIndicator(Modifier.size(32.dp), strokeWidth = 3.dp)
                }
            } else if (image == null) {
                Text("No preview", color = colors.onSurfaceVariant, fontWeight = FontWeight.Medium)
            }
        }
    }
}

/** The animated card playing in a loop, with the render progress over it while a new one is
 * made (the previous video keeps playing underneath when it has the same format). */
@Composable
private fun VideoPreview(video: File?, ratio: Float, rendering: Boolean, progress: Float, modifier: Modifier) {
    val colors = MaterialTheme.colorScheme
    Box(
        modifier
            .clip(RoundedCornerShape(28.dp))
            .background(colors.surfaceContainerLow)
            .padding(vertical = 16.dp),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier
                .height(320.dp)
                .aspectRatio(ratio)
                .clip(RoundedCornerShape(16.dp))
                .background(colors.surfaceContainerHighest),
            contentAlignment = Alignment.Center,
        ) {
            if (video != null) LoopingVideo(video, Modifier.fillMaxSize())
            if (rendering) {
                Box(
                    Modifier.fillMaxSize().background(colors.scrim.copy(alpha = if (video != null) 0.45f else 0f)),
                    contentAlignment = Alignment.Center,
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        if (progress > 0f) {
                            CircularProgressIndicator(progress = { progress }, modifier = Modifier.size(40.dp), strokeWidth = 4.dp)
                        } else {
                            CircularProgressIndicator(Modifier.size(40.dp), strokeWidth = 4.dp)
                        }
                        Text(
                            if (progress > 0f) "Rendering ${(progress * 100).toInt()}%" else "Rendering…",
                            style = MaterialTheme.typography.labelLarge.copy(fontFeatureSettings = TNUM),
                            color = if (video != null) Color.White else colors.onSurfaceVariant,
                        )
                    }
                }
            } else if (video == null) {
                Text("No preview", color = colors.onSurfaceVariant, fontWeight = FontWeight.Medium)
            }
        }
    }
}
