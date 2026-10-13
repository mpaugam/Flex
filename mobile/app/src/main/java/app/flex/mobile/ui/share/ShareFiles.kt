package app.flex.mobile.ui.share

import android.content.ClipData
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.core.content.FileProvider
import java.io.File

/** Cache subfolder shared through the FileProvider (res/xml/file_paths.xml): nothing else is. */
private const val SHARED_DIR = "shared"

/**
 * Hands the card to the Android share sheet (Instagram, messages, …). The file lives in the
 * app's cache under shared/, readable only through a one-off URI grant; the previous card is
 * removed first, so at most one waits there.
 */
fun shareImage(context: Context, bytes: ByteArray, name: String) =
    share(context, sharedFile(context, name).apply { writeBytes(bytes) }, "image/png")

/** The same for the animated card (an MP4 rendered by the server). */
fun shareVideo(context: Context, video: File, name: String) =
    share(context, video.copyTo(sharedFile(context, name), overwrite = true), "video/mp4")

private fun sharedFile(context: Context, name: String): File {
    val dir = File(context.cacheDir, SHARED_DIR).apply { mkdirs() }
    dir.listFiles()?.forEach { it.delete() }
    return File(dir, name)
}

private fun share(context: Context, file: File, mime: String) {
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.files", file)
    val send = Intent(Intent.ACTION_SEND).apply {
        type = mime
        putExtra(Intent.EXTRA_STREAM, uri)
        clipData = ClipData.newUri(context.contentResolver, null, uri) // lets the share sheet show a preview
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    context.startActivity(Intent.createChooser(send, "Share before and after"))
}

/**
 * Saves the animated card in Movies/Flex, where gallery apps list videos. MediaStore on
 * Android 10+ (no permission); on Android 9 directly, with WRITE_EXTERNAL_STORAGE.
 */
fun saveVideoToGallery(context: Context, video: File, name: String): String? {
    val folder = "${Environment.DIRECTORY_MOVIES}/Flex"
    return runCatching {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val values = ContentValues().apply {
                put(MediaStore.Video.Media.DISPLAY_NAME, name)
                put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
                put(MediaStore.Video.Media.RELATIVE_PATH, folder)
                put(MediaStore.Video.Media.IS_PENDING, 1)
            }
            val resolver = context.contentResolver
            val uri = resolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values) ?: return null
            resolver.openOutputStream(uri)?.use { out -> video.inputStream().use { it.copyTo(out) } } ?: return null
            values.clear()
            values.put(MediaStore.Video.Media.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
        } else {
            @Suppress("DEPRECATION")
            val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES), "Flex")
            dir.mkdirs()
            video.copyTo(File(dir, name), overwrite = true)
        }
        "$folder/$name"
    }.getOrNull()
}

/**
 * Saves the card in Pictures/Flex. On Android 10+ through MediaStore (no permission); on
 * Android 9 directly, with WRITE_EXTERNAL_STORAGE. Returns where it went, or null.
 */
fun saveImageToGallery(context: Context, bytes: ByteArray, name: String): String? {
    val folder = "${Environment.DIRECTORY_PICTURES}/Flex"
    return runCatching {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val values = ContentValues().apply {
                put(MediaStore.Images.Media.DISPLAY_NAME, name)
                put(MediaStore.Images.Media.MIME_TYPE, "image/png")
                put(MediaStore.Images.Media.RELATIVE_PATH, folder)
                put(MediaStore.Images.Media.IS_PENDING, 1)
            }
            val resolver = context.contentResolver
            val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values) ?: return null
            resolver.openOutputStream(uri)?.use { it.write(bytes) } ?: return null
            values.clear()
            values.put(MediaStore.Images.Media.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
        } else {
            @Suppress("DEPRECATION")
            val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES), "Flex")
            dir.mkdirs()
            File(dir, name).writeBytes(bytes)
        }
        "$folder/$name"
    }.getOrNull()
}
