package app.flex.mobile.data

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import app.flex.mobile.data.api.RestoreJob
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.Request
import okhttp3.RequestBody
import okio.BufferedSink
import okio.source
import retrofit2.HttpException

/**
 * Backup and restore through Android's file picker: the backup ZIP (photos and data) is
 * written wherever the user picks, Google Drive and other cloud drives included, without
 * Flex talking to them. Restore sends such a ZIP back to the server.
 */
class Backup(private val context: Context, private val container: AppContainer) {

    /** Download the backup into [target]; [progress] gets the bytes written so far. */
    suspend fun save(target: Uri, progress: (Long) -> Unit): Long = withContext(Dispatchers.IO) {
        val base = container.prefs.serverUrl ?: error("No server configured")
        val request = Request.Builder().url("$base/api/export").build()
        container.http.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("Server error ${response.code}")
            val out = context.contentResolver.openOutputStream(target, "wt") ?: error("Cannot write the file")
            out.use { stream ->
                val input = response.body.byteStream()
                val buffer = ByteArray(256 * 1024)
                var total = 0L
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    stream.write(buffer, 0, n)
                    total += n
                    progress(total)
                }
                total
            }
        }
    }

    /** Upload the ZIP at [source], then follow the restore until it ends. */
    suspend fun restore(source: Uri, status: (String) -> Unit): RestoreJob {
        val size = withContext(Dispatchers.IO) {
            context.contentResolver.query(source, arrayOf(OpenableColumns.SIZE), null, null, null)?.use {
                if (it.moveToFirst() && !it.isNull(0)) it.getLong(0) else -1L
            } ?: -1L
        }
        val body = object : RequestBody() {
            override fun contentType() = "application/zip".toMediaType()
            override fun contentLength() = size
            override fun writeTo(sink: BufferedSink) {
                val input = context.contentResolver.openInputStream(source) ?: error("Cannot read the file")
                input.source().use { sink.writeAll(it) }
            }
        }
        status("Uploading the backup…")
        var job = try {
            container.api.startRestore(MultipartBody.Part.createFormData("file", "backup.zip", body))
        } catch (e: HttpException) {
            val detail = e.response()?.errorBody()?.string()
                ?.let { Regex("\"detail\"\\s*:\\s*\"([^\"]+)\"").find(it)?.groupValues?.get(1) }
            error(detail ?: "Server error ${e.code()}")
        }
        while (job.state == "running") {
            status("Restoring ${job.done} / ${job.total} photos…")
            delay(1000)
            job = container.api.restoreJob(job.id)
        }
        return job
    }
}
