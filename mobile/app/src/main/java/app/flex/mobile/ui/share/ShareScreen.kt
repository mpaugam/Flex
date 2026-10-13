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
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.api.Timeline
import app.flex.mobile.data.api.TimelineSlot
import app.flex.mobile.ui.common.BackBar
import app.flex.mobile.ui.common.PillSwitcher
import app.flex.mobile.ui.common.SectionCard
import app.flex.mobile.ui.common.SessionPicker
import app.flex.mobile.ui.common.SlotSwitcher
import app.flex.mobile.ui.common.SwitchRow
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
 * A before/after card for Instagram, rendered by the server (`/api/export/social.png`):
 * pick the two sessions of one slot, the format and the look, see the card, then share it
 * through the Android share sheet or save it in Pictures/Flex.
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

    LaunchedEffect(Unit) {
        runCatching { container.api.timelineSlots().filter { it.count > 1 } }
            .onSuccess { list ->
                slots = list
                slotIndex = list.indexOfFirst { it.slot == slot && it.label == label }.coerceAtLeast(0)
            }
            .onFailure { error = "Cannot load: ${it.message}" }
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
            .onFailure { error = "Cannot load: ${it.message}" }
    }

    val t = timeline
    val photoA = t?.items?.getOrNull(a)
    val photoB = t?.items?.getOrNull(b)
    // The card follows every choice; a short pause lets several taps make one request.
    LaunchedEffect(photoA?.photo_id, photoB?.photo_id, format, blurFace, blurBackground, evenColours) {
        if (photoA == null || photoB == null) return@LaunchedEffect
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

    fun fileName(): String {
        val days = listOfNotNull(photoA?.taken_on, photoB?.taken_on).sorted()
        return "flex-${format.key}-${days.joinToString("-")}.png"
    }

    fun save() {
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
                CardPreview(preview, format.ratio, loading, Modifier.fillMaxWidth().padding(top = 4.dp))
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
                val ready = card != null && !loading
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
                    onClick = { card?.let { shareImage(context, it, fileName()) } },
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
