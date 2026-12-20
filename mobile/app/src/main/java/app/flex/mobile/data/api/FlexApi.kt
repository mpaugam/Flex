package app.flex.mobile.data.api

import okhttp3.MultipartBody
import okhttp3.RequestBody
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Part
import retrofit2.http.Path
import retrofit2.http.Query

/** The subset of the Flex API the app uses. Same endpoints as the web app. */
interface FlexApi {
    @GET("api/health")
    suspend fun health(): Health

    @POST("api/auth/login")
    suspend fun login(@Body body: LoginRequest): Session

    @GET("api/auth/me")
    suspend fun me(): User

    @GET("api/auth/config")
    suspend fun authConfig(): AuthConfig

    /** Emails a reset link when the account has an email and the server can send mail. */
    @POST("api/auth/forgot")
    suspend fun forgotPassword(@Body body: Map<String, String>): Any

    /** Deletes the account; {"password": ...}. */
    @POST("api/auth/me/delete")
    suspend fun deleteMe(@Body body: Map<String, String>): retrofit2.Response<Unit>

    /** Restore a backup ZIP (the data export); runs in the background on the server. */
    @Multipart
    @POST("api/imports/restore")
    suspend fun startRestore(@Part file: MultipartBody.Part): RestoreJob

    @GET("api/imports/restore/{id}")
    suspend fun restoreJob(@Path("id") id: String): RestoreJob

    @GET("api/timeline/slots")
    suspend fun timelineSlots(): List<TimelineSlot>

    @GET("api/timeline")
    suspend fun timeline(@Query("slot") slot: String, @Query("label") label: String? = null): Timeline

    @GET("api/entries")
    suspend fun entries(): List<Entry>

    @GET("api/entries/{id}")
    suspend fun entry(@Path("id") id: Int): Entry

    @PATCH("api/entries/{id}")
    suspend fun updateEntry(@Path("id") id: Int, @Body patch: Map<String, @JvmSuppressWildcards Any?>): Entry

    /** Deletes a session, its photos and their files; the server realigns what is left. */
    @retrofit2.http.DELETE("api/entries/{id}")
    suspend fun deleteEntry(@Path("id") id: Int): retrofit2.Response<Unit>

    /** One session: date (YYYY-MM-DD) and any of front, back, side, bonus as JPEG parts. */
    @Multipart
    @POST("api/entries")
    suspend fun createEntry(
        @Part("taken_on") takenOn: RequestBody,
        @Part photos: List<MultipartBody.Part>,
    ): Entry

    /** Delete one photo; the rest of its session stays. The server realigns the slot. */
    @retrofit2.http.DELETE("api/photos/{id}")
    suspend fun deletePhoto(@Path("id") id: Int): retrofit2.Response<Unit>

    /** Add or replace the photo of one slot of an existing session. */
    @Multipart
    @retrofit2.http.PUT("api/entries/{id}/photos/{slot}")
    suspend fun putPhoto(
        @Path("id") id: Int,
        @Path("slot") slot: String,
        @Part file: MultipartBody.Part,
    ): Any

    @GET("api/reminders/status")
    suspend fun reminder(): ReminderStatus

    /** Starts rendering a timelapse (here: the animated Instagram card); poll the job. */
    @POST("api/export/timelapse")
    suspend fun startTimelapse(@Body body: TimelapseRequest): TimelapseJob

    @GET("api/export/timelapse/{id}")
    suspend fun timelapseJob(@Path("id") id: String): TimelapseJob
}

data class TimelapseRequest(
    val slot: String,
    val label: String?,
    /** YYYY-MM-DD, inclusive. */
    val start: String,
    val end: String,
    val format: String = "mp4",
    val seconds: Double = 0.5,
    /** "story" or "post": the animated card. */
    val card: String,
    val blur_face: Boolean,
    val blur_background: Boolean,
    val even_colours: Boolean,
)

/** status: queued, running, done or failed; progress 0..1; url once done. */
data class TimelapseJob(val id: String, val status: String, val progress: Double, val error: String?, val url: String?)

data class Health(val status: String, val version: String)

data class AuthConfig(val registration_open: Boolean, val password_reset_email: Boolean = false)

data class RestoreJob(
    val id: String,
    val state: String,
    val total: Int,
    val done: Int,
    val created_entries: Int,
    val updated_entries: Int,
    val photos: Int,
    val skipped: List<String>,
    val error: String?,
)

data class LoginRequest(val username: String, val password: String, val return_token: Boolean = true)

data class Session(val user: User, val access_token: String?)

data class User(
    val id: Int,
    val username: String,
    val weight_unit: String,
    val show_bonus: Boolean,
    val has_password: Boolean = true,
)

data class TimelineSlot(val slot: String, val label: String?, val count: Int)

data class PhotoUrls(val thumb: String, val display: String, val full: String)

data class FramingHint(val code: String, val value: Double?)

data class TimelineItem(
    val entry_id: Int,
    val photo_id: Int,
    val taken_on: String,
    val weight_kg: Double?,
    val aspect: Double,
    /** SVG order (a, b, c, d, e, f): photo canonical frame -> reference canonical frame. */
    val matrix: List<Double>,
    /** pending until detection has run, then good, review, poor or manual. */
    val align_status: String,
    val is_reference: Boolean,
    val framing: List<FramingHint> = emptyList(),
    val urls: PhotoUrls,
    /** Even colours: per-channel gains (r, g, b) towards the common background colour. */
    val colour_gain: List<Double>? = null,
    val align_reason: String? = null,
)

data class Timeline(
    val slot: String,
    val ref_aspect: Double,
    val reference_id: Int?,
    /** Display frame [x, y, width, height] in the reference canonical frame. */
    val frame: List<Double>,
    val items: List<TimelineItem>,
)

data class Entry(
    val id: Int,
    val taken_on: String,
    val weight_kg: Double?,
    val body_fat_pct: Double?,
    val waist_cm: Double?,
    val chest_cm: Double?,
    val arm_cm: Double?,
    val thigh_cm: Double?,
    val neck_cm: Double? = null,
    val shoulders_cm: Double? = null,
    val hips_cm: Double? = null,
    val abdomen_cm: Double? = null,
    val arm_left_cm: Double? = null,
    val arm_right_cm: Double? = null,
    val forearm_left_cm: Double? = null,
    val forearm_right_cm: Double? = null,
    val thigh_left_cm: Double? = null,
    val thigh_right_cm: Double? = null,
    val calf_left_cm: Double? = null,
    val calf_right_cm: Double? = null,
    val skinfold_abdominal_mm: Double? = null,
    val skinfold_suprailiac_mm: Double? = null,
    val skinfold_thigh_mm: Double? = null,
    /** morning_fasted, post_workout or other. */
    val conditions: String? = null,
    val phase: String?,
    val photos: List<EntryPhoto> = emptyList(),
)

data class EntryPhoto(val id: Int, val slot: String, val bonus_label: String?, val align_status: String)

data class ReminderStatus(
    val interval: String,
    val due: Boolean,
    val last_entry_on: String?,
    val next_due_on: String?,
    val usual_hour: Int?,
)
