package app.flex.mobile.ui.capture

import android.content.Context
import android.graphics.ImageDecoder
import android.media.ExifInterface
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.outlined.AddPhotoAlternate
import androidx.compose.material.icons.outlined.CalendarToday
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material3.Button
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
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
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.UploadedPhotos
import app.flex.mobile.ui.common.BackBar
import app.flex.mobile.ui.common.SLOT_NAMES
import app.flex.mobile.ui.common.shortDay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.File
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

/** Where the session date came from: the first photo's EXIF date wins over today, and the
 * user's own choice over both. */
private enum class DaySource { TODAY, PHOTO, USER }

/**
 * A session from photos already on the phone. The user picks the photo of each slot with the
 * system photo picker (no storage permission; Flex never guesses the slot), checks the date,
 * then one upload, followed by the same framing check as the camera.
 *
 * The date starts as the EXIF date of the first photo picked, else today, and stays editable.
 * A photo whose EXIF date differs from the session's is pointed out.
 *
 * A date that already has a session: the photos go into its free slots, like the web import.
 * A slot that already has a photo there is refused, so nothing is replaced by surprise.
 *
 * [replaceIn]: an existing session whose photos of the slots in [only] are replaced (after the
 * framing check); its date does not change.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ImportScreen(
    container: AppContainer,
    replaceIn: Int? = null,
    only: List<String> = emptyList(),
    onDone: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val slots = remember { SLOT_NAMES.keys.filter { only.isEmpty() || it in only }.ifEmpty { SLOT_NAMES.keys.toList() } }
    val picked = remember { mutableStateMapOf<String, Uri>() }
    val thumbs = remember { mutableStateMapOf<String, ImageBitmap>() }
    val exifDays = remember { mutableStateMapOf<String, LocalDate>() }
    var day by remember { mutableStateOf(LocalDate.now()) }
    var daySource by remember { mutableStateOf(DaySource.TODAY) }
    var pickFor by remember { mutableStateOf<String?>(null) }
    var choosingDay by remember { mutableStateOf(false) }
    var uploading by remember { mutableStateOf(false) }
    var attempted by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        val slot = pickFor ?: return@rememberLauncherForActivityResult
        pickFor = null
        if (uri == null) return@rememberLauncherForActivityResult
        picked[slot] = uri
        thumbs.remove(slot)
        exifDays.remove(slot)
        message = null
        scope.launch {
            val (thumb, taken) = withContext(Dispatchers.IO) { thumbnail(context, uri) to exifDay(context, uri) }
            if (picked[slot] != uri) return@launch // replaced meanwhile
            if (thumb != null) thumbs[slot] = thumb
            if (taken != null) {
                exifDays[slot] = taken
                if (replaceIn == null && daySource == DaySource.TODAY) {
                    day = taken
                    daySource = DaySource.PHOTO
                }
            }
        }
    }

    fun pick(slot: String) {
        pickFor = slot
        picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
    }

    fun upload() {
        uploading = true
        message = null
        scope.launch {
            val files = mutableListOf<File>()
            try {
                // Copied first: the picker's grant ends with the activity, and the server
                // reads the format itself (JPEG, HEIC, PNG, WebP).
                val parts = withContext(Dispatchers.IO) {
                    picked.map { (slot, uri) ->
                        val file = File(context.cacheDir, "flex-import-$slot").also(files::add)
                        val input = context.contentResolver.openInputStream(uri) ?: error("cannot read the ${SLOT_NAMES[slot]} photo")
                        input.use { src -> file.outputStream().use { src.copyTo(it) } }
                        val type = (context.contentResolver.getType(uri) ?: "image/jpeg").toMediaType()
                        slot to file.asRequestBody(type)
                    }
                }
                val date = day.toString()
                val target = replaceIn ?: container.api.entries().firstOrNull { it.taken_on == date }?.let { entry ->
                    val taken = entry.photos.map { it.slot }.filter { it in picked.keys }
                    // A retry after a failure: the first attempt reached the server.
                    if (attempted && taken.size == picked.size) {
                        container.uploaded.value = UploadedPhotos(entry.id, picked.keys.toSet(), imported = true)
                        onDone()
                        return@launch
                    }
                    if (taken.isNotEmpty()) {
                        message = "The session of ${shortDay(date)} already has a " +
                            taken.joinToString(" and ") { SLOT_NAMES[it]!!.lowercase() } +
                            " photo. Pick another date, or replace it from the web app."
                        return@launch
                    }
                    entry.id
                }
                attempted = true
                val entryId = if (target == null) {
                    container.api.createEntry(
                        date.toRequestBody(),
                        parts.map { (slot, body) -> MultipartBody.Part.createFormData(slot, slot, body) },
                    ).id
                } else {
                    parts.forEach { (slot, body) ->
                        container.api.putPhoto(target, slot, MultipartBody.Part.createFormData("file", slot, body))
                    }
                    target
                }
                container.uploaded.value = UploadedPhotos(entryId, picked.keys.toSet(), imported = true)
                onDone()
            } catch (e: Exception) {
                message = "Upload failed: ${e.message}. Your photos stay on the phone; try again."
            } finally {
                files.forEach { it.delete() }
                uploading = false
            }
        }
    }

    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        BackBar(if (replaceIn == null) "Import photos" else "Choose other photos", onDone)
        Column(
            Modifier
                .weight(1f)
                .verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Text(
                "Pick the photo of each view from your gallery. Take them the same way every time: " +
                    "same place, distance and light.",
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (replaceIn == null) {
                Surface(
                    onClick = { choosingDay = true },
                    shape = RoundedCornerShape(20.dp),
                    color = MaterialTheme.colorScheme.surfaceContainerLow,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Outlined.CalendarToday, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                        Spacer(Modifier.width(16.dp))
                        Column(Modifier.weight(1f)) {
                            Text("Session date", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            Text(shortDay(day.toString()), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                        }
                        Text(
                            when (daySource) {
                                DaySource.TODAY -> "Today"
                                DaySource.PHOTO -> "From the photo"
                                DaySource.USER -> "Change"
                            },
                            style = MaterialTheme.typography.labelLarge,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                }
            }
            slots.chunked(2).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    row.forEach { slot ->
                        SlotTile(
                            name = SLOT_NAMES[slot]!!,
                            thumb = thumbs[slot],
                            picked = picked.containsKey(slot),
                            onPick = { pick(slot) },
                            onRemove = {
                                picked.remove(slot)
                                thumbs.remove(slot)
                                exifDays.remove(slot)
                            },
                            modifier = Modifier.weight(1f),
                        )
                    }
                    if (row.size == 1) Spacer(Modifier.weight(1f))
                }
            }
            val elsewhere = if (replaceIn == null) exifDays.filterValues { it != day } else emptyMap()
            if (elsewhere.isNotEmpty()) {
                Text(
                    elsewhere.entries.joinToString(" ") { (slot, taken) -> "${SLOT_NAMES[slot]} was taken on ${shortDay(taken.toString())}." } +
                        " The session is dated ${shortDay(day.toString())}.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.tertiary,
                )
            }
            message?.let {
                Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
            }
        }
        Button(
            enabled = picked.isNotEmpty() && !uploading,
            onClick = ::upload,
            modifier = Modifier.padding(16.dp).fillMaxWidth().height(56.dp),
        ) {
            Icon(Icons.Outlined.CloudUpload, contentDescription = null, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(8.dp))
            Text(
                when {
                    uploading -> "Uploading…"
                    picked.size <= 1 -> "Upload"
                    else -> "Upload ${picked.size} photos"
                },
            )
        }
    }

    if (choosingDay) {
        val today = LocalDate.now()
        val state = rememberDatePickerState(
            initialSelectedDateMillis = day.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli(),
            selectableDates = object : SelectableDates {
                override fun isSelectableDate(utcTimeMillis: Long) =
                    !Instant.ofEpochMilli(utcTimeMillis).atZone(ZoneOffset.UTC).toLocalDate().isAfter(today)

                override fun isSelectableYear(year: Int) = year <= today.year
            },
        )
        DatePickerDialog(
            onDismissRequest = { choosingDay = false },
            confirmButton = {
                TextButton(onClick = {
                    state.selectedDateMillis?.let {
                        day = Instant.ofEpochMilli(it).atZone(ZoneOffset.UTC).toLocalDate()
                        daySource = DaySource.USER
                    }
                    choosingDay = false
                }) { Text("OK") }
            },
            dismissButton = { TextButton(onClick = { choosingDay = false }) { Text("Cancel") } },
        ) { DatePicker(state) }
    }
}

/** One slot: an empty tile to tap, or the picked photo with a button to remove it. */
@Composable
private fun SlotTile(
    name: String,
    thumb: ImageBitmap?,
    picked: Boolean,
    onPick: () -> Unit,
    onRemove: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val colors = MaterialTheme.colorScheme
    Column(modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Surface(
            onClick = onPick,
            shape = RoundedCornerShape(20.dp),
            color = colors.surfaceContainerHigh,
            modifier = Modifier.fillMaxWidth().aspectRatio(3f / 4f),
        ) {
            Box(contentAlignment = Alignment.Center) {
                if (thumb != null) {
                    Image(
                        thumb,
                        contentDescription = "$name photo, tap to choose another",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.fillMaxSize().clip(RoundedCornerShape(20.dp)),
                    )
                } else if (!picked) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Outlined.AddPhotoAlternate, contentDescription = null, tint = colors.primary, modifier = Modifier.size(32.dp))
                        Text("Choose", style = MaterialTheme.typography.labelLarge, color = colors.primary)
                    }
                }
                if (picked) {
                    Surface(
                        onClick = onRemove,
                        shape = CircleShape,
                        color = colors.surface.copy(alpha = 0.85f),
                        modifier = Modifier.align(Alignment.TopEnd).padding(8.dp).size(36.dp),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(Icons.Filled.Close, contentDescription = "Remove the $name photo", modifier = Modifier.size(18.dp))
                        }
                    }
                }
            }
        }
        Text(name, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 4.dp))
    }
}

/** A small preview of a picked photo, upright. */
private fun thumbnail(context: Context, uri: Uri): ImageBitmap? = runCatching {
    val source = ImageDecoder.createSource(context.contentResolver, uri)
    ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
        val scale = 600f / maxOf(info.size.width, info.size.height)
        if (scale < 1f) decoder.setTargetSize((info.size.width * scale).toInt().coerceAtLeast(1), (info.size.height * scale).toInt().coerceAtLeast(1))
        decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
    }.asImageBitmap()
}.getOrNull()

private val EXIF_TIME = DateTimeFormatter.ofPattern("yyyy:MM:dd HH:mm:ss")

/** The day the photo was taken, from EXIF (DateTimeOriginal, else DateTime), like the server. */
private fun exifDay(context: Context, uri: Uri): LocalDate? = runCatching {
    context.contentResolver.openInputStream(uri)?.use { input ->
        val exif = ExifInterface(input)
        val raw = exif.getAttribute(ExifInterface.TAG_DATETIME_ORIGINAL) ?: exif.getAttribute(ExifInterface.TAG_DATETIME)
        raw?.trim()?.let { LocalDateTime.parse(it, EXIF_TIME).toLocalDate() }
    }
}.getOrNull()
