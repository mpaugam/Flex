package app.flex.mobile.ui.capture

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import app.flex.mobile.data.AppContainer
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.File
import java.time.LocalDate
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.sqrt

private val SLOTS = listOf("front" to "Front", "back" to "Back", "side" to "Side", "bonus" to "Extra")
private const val LEVEL_TOLERANCE = 2f // degrees

/**
 * A photo session: Front, Back, Side, Extra in a row. The camera preview shows the slot's
 * reference photo as a ghost, so the body, distance and camera height can be matched, and a
 * level that turns green when the phone is upright and straight. Then one upload.
 */
@Composable
fun CaptureScreen(container: AppContainer, onDone: () -> Unit) {
    val context = LocalContext.current
    var granted by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    // Android 9 needs a permission for the gallery copy of each shot.
    val askStorage = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    LaunchedEffect(Unit) {
        if (!granted) ask.launch(Manifest.permission.CAMERA)
        if (android.os.Build.VERSION.SDK_INT < android.os.Build.VERSION_CODES.Q &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED
        ) {
            askStorage.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
        }
    }
    if (!granted) {
        Column(Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp)) {
            Text("Flex needs the camera to take your photos.")
            Button(onClick = { ask.launch(Manifest.permission.CAMERA) }) { Text("Allow camera") }
            OutlinedButton(onClick = onDone) { Text("Back") }
        }
        return
    }

    var slotIndex by remember { mutableIntStateOf(0) }
    val shots = remember { mutableStateMapOf<String, File>() }
    val references = remember { mutableStateMapOf<String, Bitmap>() }
    var ghostAlpha by remember { mutableFloatStateOf(0.35f) }
    var timer by remember { mutableIntStateOf(3) }
    var countdown by remember { mutableIntStateOf(0) }
    var useFront by remember { mutableStateOf(false) }
    var uploading by remember { mutableStateOf(false) }
    var attempted by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val imageCapture = remember { ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY).build() }
    val level = rememberLevel(context)

    // The reference photo of each slot, as the ghost.
    LaunchedEffect(Unit) {
        val slots = runCatching { container.api.timelineSlots() }.getOrDefault(emptyList())
        for (s in slots.filter { it.count > 0 }) {
            val t = runCatching { container.api.timeline(s.slot, s.label) }.getOrNull() ?: continue
            val ref = t.items.firstOrNull { it.is_reference } ?: continue
            container.bitmap(ref.urls.display)?.let { references[s.slot] = it }
        }
    }

    val (slot, slotName) = SLOTS[slotIndex]
    val day = remember { LocalDate.now().toString() }
    val levelOk = abs(level.roll) < LEVEL_TOLERANCE && abs(level.pitch) < LEVEL_TOLERANCE * 2

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        CameraPreview(imageCapture, useFront, Modifier.fillMaxSize()) { message = it }
        val reference = references[slot]
        if (reference != null) {
            Image(
                bitmap = reference.asImageBitmap(),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize().alpha(ghostAlpha),
            )
        } else {
            // No photo of this slot yet: a generic silhouette and framing lines.
            GenericGuide(slot, Modifier.fillMaxSize())
        }
        // Level: a bar that tilts with the phone, green when straight.
        Box(
            Modifier.align(Alignment.Center).width(160.dp).height(3.dp)
                .rotate(-level.roll)
                .background(if (levelOk) Color(0xFF22C55E) else Color(0xFFF59E0B)),
        )
        if (countdown > 0) {
            Text("$countdown", color = Color.White, style = MaterialTheme.typography.displayLarge, modifier = Modifier.align(Alignment.Center).padding(bottom = 120.dp))
        }
        Column(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth().safeDrawingPadding()
                .background(Color.Black.copy(alpha = 0.55f)).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                SLOTS.forEachIndexed { i, (key, name) ->
                    FilterChip(
                        selected = i == slotIndex,
                        onClick = { slotIndex = i },
                        label = { Text(if (shots.containsKey(key)) "$name ✓" else name) },
                    )
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Ghost", color = Color.White)
                Slider(value = ghostAlpha, onValueChange = { ghostAlpha = it }, valueRange = 0f..0.8f, modifier = Modifier.weight(1f))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf(0, 3, 10).forEach { s ->
                    FilterChip(selected = timer == s, onClick = { timer = s }, label = { Text(if (s == 0) "No timer" else "${s}s") })
                }
                FilterChip(selected = useFront, onClick = { useFront = !useFront }, label = { Text("Selfie cam") })
            }
            message?.let { Text(it, color = Color.White) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = onDone) { Text("Cancel") }
                Button(
                    enabled = countdown == 0 && !uploading,
                    onClick = {
                        scope.launch {
                            for (s in timer downTo 1) {
                                countdown = s
                                delay(1000)
                            }
                            countdown = 0
                            val file = File(context.cacheDir, "flex-$slot.jpg")
                            imageCapture.takePicture(
                                ImageCapture.OutputFileOptions.Builder(file).build(),
                                ContextCompat.getMainExecutor(context),
                                object : ImageCapture.OnImageSavedCallback {
                                    override fun onImageSaved(output: ImageCapture.OutputFileResults) {
                                        shots[slot] = file
                                        // A copy in the gallery first, so a failed upload loses nothing.
                                        val copy = if (container.prefs.galleryCopy) saveToGallery(context, file, slot, day) else null
                                        message = "$slotName saved" +
                                            (if (!container.prefs.galleryCopy) "" else if (copy != null) " · copy in Pictures/Flex/$day" else " · gallery copy failed") +
                                            if (!levelOk) " (phone was not level)" else ""
                                        if (slotIndex < SLOTS.lastIndex) slotIndex++
                                    }

                                    override fun onError(exception: ImageCaptureException) {
                                        message = "Capture failed: ${exception.message}"
                                    }
                                },
                            )
                        }
                    },
                ) { Text("Take $slotName") }
                Button(
                    enabled = shots.isNotEmpty() && !uploading,
                    onClick = {
                        uploading = true
                        scope.launch {
                            try {
                                val jpeg = "image/jpeg".toMediaType()
                                val parts = shots.map { (key, file) ->
                                    MultipartBody.Part.createFormData(key, "$key.jpg", file.asRequestBody(jpeg))
                                }
                                // The first attempt may have reached the server before failing: then the
                                // session exists, and each photo is put into it instead of a new one.
                                val existing = if (attempted) container.api.entries().firstOrNull { it.taken_on == day } else null
                                attempted = true
                                if (existing == null) {
                                    container.api.createEntry(day.toRequestBody(), parts)
                                } else {
                                    shots.forEach { (key, file) ->
                                        container.api.putPhoto(
                                            existing.id,
                                            key,
                                            MultipartBody.Part.createFormData("file", "$key.jpg", file.asRequestBody(jpeg)),
                                        )
                                    }
                                }
                                shots.values.forEach { it.delete() }
                                onDone()
                            } catch (e: Exception) {
                                message = "Upload failed: ${e.message}. Retry here; ${if (container.prefs.galleryCopy) "copies are in Pictures/Flex/$day" else "the photos stay in this screen"}."
                            } finally {
                                uploading = false
                            }
                        }
                    },
                ) { Text(if (uploading) "Uploading…" else "Upload ${shots.size}") }
            }
        }
    }
}

@Composable
private fun CameraPreview(
    imageCapture: ImageCapture,
    useFront: Boolean,
    modifier: Modifier,
    onError: (String) -> Unit,
) {
    val lifecycle = LocalLifecycleOwner.current
    val context = LocalContext.current
    val view = remember { PreviewView(context).apply { scaleType = PreviewView.ScaleType.FILL_CENTER } }
    DisposableEffect(useFront) {
        val future = ProcessCameraProvider.getInstance(context)
        future.addListener({
            val provider = future.get()
            val preview = Preview.Builder().build().also { it.surfaceProvider = view.surfaceProvider }
            val selector = if (useFront) CameraSelector.DEFAULT_FRONT_CAMERA else CameraSelector.DEFAULT_BACK_CAMERA
            provider.unbindAll()
            runCatching { provider.bindToLifecycle(lifecycle, selector, preview, imageCapture) }
                .onFailure { onError("This camera is not available: ${it.message}") }
        }, ContextCompat.getMainExecutor(context))
        onDispose { }
    }
    AndroidView(factory = { view }, modifier = modifier)
}

class Level(val roll: Float, val pitch: Float)

/** Roll (rotation in the screen plane) and pitch (tilt forward or back) from gravity, in
 * degrees, for a phone held upright in portrait. Both near 0 when level. */
@Composable
private fun rememberLevel(context: Context): Level {
    var level by remember { mutableStateOf(Level(0f, 0f)) }
    DisposableEffect(Unit) {
        val manager = context.getSystemService(Context.SENSOR_SERVICE) as SensorManager
        val sensor = manager.getDefaultSensor(Sensor.TYPE_GRAVITY) ?: manager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        val listener = object : SensorEventListener {
            override fun onSensorChanged(event: SensorEvent) {
                val (x, y, z) = event.values
                val roll = Math.toDegrees(atan2(x.toDouble(), y.toDouble())).toFloat()
                val pitch = Math.toDegrees(atan2(z.toDouble(), sqrt((x * x + y * y).toDouble()))).toFloat()
                level = Level(roll, pitch)
            }

            override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
        }
        manager.registerListener(listener, sensor, SensorManager.SENSOR_DELAY_UI)
        onDispose { manager.unregisterListener(listener) }
    }
    return level
}
