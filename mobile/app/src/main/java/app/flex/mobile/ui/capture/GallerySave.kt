package app.flex.mobile.ui.capture

import android.content.ContentValues
import android.content.Context
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import java.io.File

/**
 * A copy of every shot in the phone's Pictures/Flex/<date>/ folder, written right after the
 * capture and before any upload: if the upload fails, nothing is lost. On Android 10+ through
 * MediaStore (no permission needed); on Android 9 directly, with WRITE_EXTERNAL_STORAGE.
 * Returns where it went, or null when it could not be saved.
 */
fun saveToGallery(context: Context, file: File, slot: String, day: String): String? {
    val name = "$day-$slot.jpg"
    val folder = "${Environment.DIRECTORY_PICTURES}/Flex/$day"
    return runCatching {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val values = ContentValues().apply {
                put(MediaStore.Images.Media.DISPLAY_NAME, name)
                put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg")
                put(MediaStore.Images.Media.RELATIVE_PATH, folder)
                put(MediaStore.Images.Media.IS_PENDING, 1)
            }
            val resolver = context.contentResolver
            val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
                ?: return null
            resolver.openOutputStream(uri)?.use { out -> file.inputStream().use { it.copyTo(out) } }
            values.clear()
            values.put(MediaStore.Images.Media.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
        } else {
            @Suppress("DEPRECATION")
            val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES), "Flex/$day")
            dir.mkdirs()
            file.copyTo(File(dir, name), overwrite = true)
        }
        "$folder/$name"
    }.getOrNull()
}
