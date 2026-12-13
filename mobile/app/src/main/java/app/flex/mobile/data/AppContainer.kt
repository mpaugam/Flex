package app.flex.mobile.data

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.LruCache
import app.flex.mobile.data.api.FlexApi
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runInterruptible
import kotlinx.coroutines.withContext
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Request
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.io.IOException
import java.util.concurrent.TimeUnit

/** Manual dependency injection: one instance, built by FlexApp. The API client is rebuilt
 * when the server address changes. */
class AppContainer(context: Context) {
    val prefs = Prefs(context.applicationContext)

    /** Set on any 401: the token is no longer valid (expired, password changed). The
     * activity watches it and goes back to the sign-in screen. */
    val signedOut = MutableStateFlow(false)

    /** The theme choice, applied live by the activity. */
    val theme = MutableStateFlow(prefs.theme)

    /** The last upload, until its framing has been checked and shown (TimelineScreen). */
    val uploaded = MutableStateFlow<UploadedPhotos?>(null)

    private val auth = Interceptor { chain ->
        val token = prefs.token
        val request = if (token != null) {
            chain.request().newBuilder().header("Authorization", "Bearer $token").build()
        } else {
            chain.request()
        }
        val response = chain.proceed(request)
        if (response.code == 401 && token != null) {
            prefs.token = null
            signedOut.value = true
        }
        // Sliding session: past half its lifetime, the server sends a fresh token with any
        // answer. Background syncs keep it fresh too, so a phone in use never signs out.
        response.header("X-Flex-Token")?.let { fresh ->
            if (token != null && prefs.token == token) prefs.token = fresh
        }
        response
    }

    val http: OkHttpClient = OkHttpClient.Builder()
        .addInterceptor(auth)
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS) // uploads of several full-size photos
        .writeTimeout(120, TimeUnit.SECONDS)
        .build()

    private val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()

    private var cachedUrl: String? = null
    private var cachedApi: FlexApi? = null

    val api: FlexApi
        get() {
            val url = prefs.serverUrl ?: error("No server configured")
            if (url != cachedUrl || cachedApi == null) {
                cachedApi = Retrofit.Builder()
                    .baseUrl("$url/")
                    .client(http)
                    .addConverterFactory(MoshiConverterFactory.create(moshi).withNullSerialization())
                    .build()
                    .create(FlexApi::class.java)
                cachedUrl = url
            }
            return cachedApi!!
        }

    /** Photos come from the API (ownership checked server side), with the same token. URLs
     * carry the file id, so a cached bitmap never goes stale. */
    private val bitmaps = object : LruCache<String, Bitmap>(48 * 1024 * 1024) {
        override fun sizeOf(key: String, value: Bitmap) = value.byteCount
    }

    suspend fun bitmap(path: String): Bitmap? {
        bitmaps.get(path)?.let { return it }
        val base = prefs.serverUrl ?: return null
        return withContext(Dispatchers.IO) {
            runCatching {
                http.newCall(Request.Builder().url(base + path).build()).execute().use { response ->
                    if (!response.isSuccessful) return@use null
                    response.body.byteStream().use { BitmapFactory.decodeStream(it) }
                }
            }.getOrNull()?.also { bitmaps.put(path, it) }
        }
    }

    /** The bytes of an API resource rendered on demand (an export image), with the same
     * token. Not cached; cancelling the coroutine abandons the request. */
    suspend fun fetch(path: String): ByteArray {
        val base = prefs.serverUrl ?: throw IOException("No server configured")
        return runInterruptible(Dispatchers.IO) {
            http.newCall(Request.Builder().url(base + path).build()).execute().use { response ->
                if (!response.isSuccessful) throw IOException("Server error ${response.code}")
                response.body.bytes()
            }
        }
    }

    /** Streams an API resource (a rendered video) into [dest], with the same token. */
    suspend fun download(path: String, dest: java.io.File) {
        val base = prefs.serverUrl ?: throw IOException("No server configured")
        runInterruptible(Dispatchers.IO) {
            http.newCall(Request.Builder().url(base + path).build()).execute().use { response ->
                if (!response.isSuccessful) throw IOException("Server error ${response.code}")
                dest.outputStream().use { out -> response.body.byteStream().use { it.copyTo(out) } }
            }
        }
    }
}
