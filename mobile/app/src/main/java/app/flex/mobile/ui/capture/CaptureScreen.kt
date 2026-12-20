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
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.outlined.Cameraswitch
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.Layers
import androidx.compose.material.icons.outlined.PhotoCamera
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.Timer
import androidx.compose.material.icons.outlined.TimerOff
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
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
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.UploadedPhotos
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
 *
 * [retakeOf]: an existing session whose photos are taken again, only the slots in [only]; each
 * new photo replaces the old one.
 */
@Composable
fun CaptureScreen(
    container: AppContainer,
    retakeOf: Int? = null,
    only: List<String> = emptyList(),
    onImport: () -> Unit = {},
    onDone: () -> Unit,
) {
    val slots = remember { SLOTS.filter { only.isEmpty() || it.first in only }.ifEmpty { SLOTS } }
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
        Column(
            Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Icon(Icons.Outlined.PhotoCamera, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(48.dp))
            Text("Camera access", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
            Text(
                "Flex needs the camera to take your photos.",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.bodyLarge,
            )
            Button(onClick = { ask.launch(Manifest.permission.CAMERA) }, modifier = Modifier.fillMaxWidth().height(56.dp)) { Text("Allow camera") }
            if (retakeOf == null) {
                OutlinedButton(onClick = onImport, modifier = Modifier.fillMaxWidth().height(56.dp)) { Text("Choose from the gallery") }
            }
            OutlinedButton(onClick = onDone, modifier = Modifier.fillMaxWidth().height(56.dp)) { Text("Back") }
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
        val timelines = runCatching { container.api.timelineSlots() }.getOrDefault(emptyList())
        for (s in timelines.filter { it.count > 0 }) {
            val t = runCatching { container.api.timeline(s.slot, s.label) }.getOrNull() ?: continue
            val ref = t.items.firstOrNull { it.is_reference } ?: continue
            container.bitmap(ref.urls.display)?.let { references[s.slot] = it }
        }
    }

    val (slot, slotName) = slots[slotIndex]
    val day = remember { LocalDate.now().toString() }
    val levelOk = abs(level.roll) < LEVEL_TOLERANCE && abs(level.pitch) < LEVEL_TOLERANCE * 2

    // The viewfinder is dark in either theme: light system bar icons while it is shown.
    val view = LocalView.current
    DisposableEffect(Unit) {
        val window = (view.context as? android.app.Activity)?.window
        val bars = window?.let { WindowCompat.getInsetsController(it, view) }
        val light = bars?.isAppearanceLightStatusBars
        bars?.isAppearanceLightStatusBars = false
        bars?.isAppearanceLightNavigationBars = false
        onDispose {
            if (light != null) {
                bars.isAppearanceLightStatusBars = light
                bars.isAppearanceLightNavigationBars = light
            }
        }
    }

    fun shoot() {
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
                        if (slotIndex < slots.lastIndex) slotIndex++
                    }

                    override fun onError(exception: ImageCaptureException) {
                        message = "Capture failed: ${exception.message}"
                    }
                },
            )
        }
    }

    fun upload() {
        uploading = true
        scope.launch {
            try {
                val jpeg = "image/jpeg".toMediaType()
                val parts = shots.map { (key, file) ->
                    MultipartBody.Part.createFormData(key, "$key.jpg", file.asRequestBody(jpeg))
                }
                // The first attempt may have reached the server before failing: then the
                // session exists, and each photo is put into it instead of a new one.
                val existing = retakeOf
                    ?: if (attempted) container.api.entries().firstOrNull { it.taken_on == day }?.id else null
                attempted = true
                val entryId = existing ?: container.api.createEntry(day.toRequestBody(), parts).id
                if (existing != null) {
                    shots.forEach { (key, file) ->
                        container.api.putPhoto(
                            existing,
                            key,
                            MultipartBody.Part.createFormData("file", "$key.jpg", file.asRequestBody(jpeg)),
                        )
                    }
                }
                container.uploaded.value = UploadedPhotos(entryId, shots.keys.toSet())
                shots.values.forEach { it.delete() }
                onDone()
            } catch (e: Exception) {
                message = "Upload failed: ${e.message}. Retry here; ${if (container.prefs.galleryCopy) "copies are in Pictures/Flex/$day" else "the photos stay in this screen"}."
            } finally {
                uploading = false
            }
        }
    }

    // Full-bleed viewfinder; controls float on soft scrims at the top and the bottom.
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
                .background(if (levelOk) Color(0xFF22C55E) else Color(0xFFF59E0B), CircleShape),
        )
        if (countdown > 0) {
            Text(
                "$countdown",
                color = Color.White,
                style = MaterialTheme.typography.displayLarge,
                fontWeight = FontWeight.Bold,
                modifier = Modifier.align(Alignment.Center).padding(bottom = 120.dp),
            )
        }

        // Top: close, the slots, timer and camera switch.
        Column(
            Modifier
                .align(Alignment.TopCenter)
                .fillMaxWidth()
                .background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.55f), Color.Transparent)))
                .statusBarsPadding()
                .padding(start = 8.dp, end = 8.dp, top = 4.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                GlassIconButton(Icons.Filled.Close, "Cancel", onClick = onDone)
                Spacer(Modifier.weight(1f))
                GlassPill(
                    onClick = { timer = TIMERS[(TIMERS.indexOf(timer) + 1) % TIMERS.size] },
                    description = "Timer",
                ) {
                    Icon(if (timer == 0) Icons.Outlined.TimerOff else Icons.Outlined.Timer, contentDescription = null, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(if (timer == 0) "Off" else "${timer}s", style = MaterialTheme.typography.labelLarge)
                }
                Spacer(Modifier.width(8.dp))
                GlassIconButton(Icons.Outlined.Cameraswitch, if (useFront) "Use the back camera" else "Use the front camera") {
                    useFront = !useFront
                }
            }
            Surface(shape = CircleShape, color = Color.Black.copy(alpha = 0.45f), modifier = Modifier.padding(horizontal = 8.dp)) {
                Row(Modifier.fillMaxWidth().height(44.dp).padding(4.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    slots.forEachIndexed { i, (key, name) ->
                        val on = i == slotIndex
                        val done = shots.containsKey(key)
                        Surface(
                            onClick = { slotIndex = i },
                            shape = CircleShape,
                            color = if (on) Color.White else Color.Transparent,
                            contentColor = if (on) Color(0xFF0D1117) else Color.White,
                            modifier = Modifier.weight(1f).fillMaxHeight(),
                        ) {
                            Row(horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                                if (done) {
                                    Icon(Icons.Filled.CheckCircle, contentDescription = "taken", tint = if (on) MaterialTheme.colorScheme.primary else Color(0xFF22C55E), modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(4.dp))
                                }
                                Text(name, style = MaterialTheme.typography.labelLarge, fontWeight = if (on) FontWeight.SemiBold else FontWeight.Medium)
                            }
                        }
                    }
                }
            }
        }

        // Bottom: message, ghost opacity, then upload, shutter, and the shots count.
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = 0.7f))))
                .navigationBarsPadding()
                .padding(start = 16.dp, end = 16.dp, top = 32.dp, bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            message?.let {
                Surface(shape = RoundedCornerShape(16.dp), color = Color.Black.copy(alpha = 0.6f), contentColor = Color.White) {
                    Text(it, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp))
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth().padding(horizontal = 8.dp)) {
                Icon(Icons.Outlined.Layers, contentDescription = null, tint = Color.White, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text("Ghost", color = Color.White, style = MaterialTheme.typography.labelLarge)
                Spacer(Modifier.width(12.dp))
                Slider(
                    value = ghostAlpha,
                    onValueChange = { ghostAlpha = it },
                    valueRange = 0f..0.8f,
                    colors = SliderDefaults.colors(
                        thumbColor = Color.White,
                        activeTrackColor = Color.White,
                        inactiveTrackColor = Color.White.copy(alpha = 0.3f),
                    ),
                    modifier = Modifier.weight(1f),
                )
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Row(Modifier.weight(1f), verticalAlignment = Alignment.CenterVertically) {
                    // Photos already taken: the gallery, where every camera app has it.
                    if (retakeOf == null && shots.isEmpty()) {
                        GlassIconButton(Icons.Outlined.PhotoLibrary, "Choose from the gallery", onClick = onImport)
                        Spacer(Modifier.width(8.dp))
                    }
                    Text(
                        "${shots.size} of ${slots.size}",
                        color = Color.White.copy(alpha = 0.8f),
                        style = MaterialTheme.typography.labelLarge,
                        modifier = Modifier.padding(start = 8.dp),
                    )
                }
                Shutter(enabled = countdown == 0 && !uploading, label = "Take $slotName", onClick = ::shoot)
                Box(Modifier.weight(1f), contentAlignment = Alignment.CenterEnd) {
                    Button(
                        enabled = shots.isNotEmpty() && !uploading,
                        onClick = ::upload,
                        colors = ButtonDefaults.buttonColors(
                            disabledContainerColor = Color.White.copy(alpha = 0.15f),
                            disabledContentColor = Color.White.copy(alpha = 0.5f),
                        ),
                        modifier = Modifier.height(48.dp),
                    ) {
                        Icon(Icons.Outlined.CloudUpload, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(6.dp))
                        Text(if (uploading) "Uploading…" else "Upload")
                    }
                }
            }
        }
    }
}

private val TIMERS = listOf(0, 3, 10)

/** The shutter: a white ring around a white disc, 76 dp, the one big control. */
@Composable
private fun Shutter(enabled: Boolean, label: String, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        enabled = enabled,
        shape = CircleShape,
        color = Color.Transparent,
        border = BorderStroke(4.dp, Color.White),
        modifier = Modifier.size(76.dp).alpha(if (enabled) 1f else 0.5f),
    ) {
        Box(Modifier.padding(8.dp).background(Color.White, CircleShape).semantics { contentDescription = label })
    }
}

@Composable
private fun GlassIconButton(icon: ImageVector, description: String, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        shape = CircleShape,
        color = Color.Black.copy(alpha = 0.45f),
        contentColor = Color.White,
        modifier = Modifier.size(48.dp),
    ) {
        Box(contentAlignment = Alignment.Center) { Icon(icon, contentDescription = description, modifier = Modifier.size(22.dp)) }
    }
}

@Composable
private fun GlassPill(onClick: () -> Unit, description: String, content: @Composable () -> Unit) {
    Surface(
        onClick = onClick,
        shape = CircleShape,
        color = Color.Black.copy(alpha = 0.45f),
        contentColor = Color.White,
        modifier = Modifier.height(48.dp).semantics { contentDescription = description },
    ) {
        Row(Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) { content() }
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
