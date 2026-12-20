package app.flex.mobile.data

import app.flex.mobile.data.api.FlexApi
import app.flex.mobile.data.api.FramingHint
import app.flex.mobile.data.api.Timeline
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.withTimeoutOrNull
import retrofit2.HttpException

/** The photos just sent to the server, whose framing is not known yet. [imported]: they came
 * from the gallery, so a retake means picking other photos, not opening the camera. */
data class UploadedPhotos(val entryId: Int, val slots: Set<String>, val imported: Boolean = false)

/** What to change in one photo, as sentences without a capital. */
data class SlotTips(val slot: String, val tips: List<String>)

sealed interface FramingResult {
    /** [compared]: photos that had a reference to be compared with (none on a first session). */
    data class Done(val compared: Int, val tips: List<SlotTips>) : FramingResult

    /** The server has not finished in time (busy with an import, or unreachable). */
    data object Unfinished : FramingResult

    /** The session or its photos are gone. */
    data object Gone : FramingResult
}

private const val POLL_MS = 2_000L
private const val GIVE_UP_MS = 5 * 60_000L

/**
 * Waits until the server has detected and aligned the uploaded photos, then collects their
 * framing hints. A photo stays "pending" until its whole slot is realigned, so the hints are
 * complete once none is. Network errors are retried until the time is up.
 */
suspend fun checkFraming(api: FlexApi, uploaded: UploadedPhotos): FramingResult =
    withTimeoutOrNull(GIVE_UP_MS) {
        var result: FramingResult? = null
        while (result == null) {
            result = try {
                poll(api, uploaded)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (e is HttpException && e.code() in 400..499) FramingResult.Gone else null
            }
            if (result == null) delay(POLL_MS)
        }
        result
    } ?: FramingResult.Unfinished

/** Null while a photo is still waiting for its detection. */
private suspend fun poll(api: FlexApi, uploaded: UploadedPhotos): FramingResult? {
    val photos = api.entry(uploaded.entryId).photos.filter { it.slot in uploaded.slots }
    if (photos.isEmpty()) return FramingResult.Gone
    if (photos.any { it.align_status == "pending" }) return null
    return collectTips(photos.map { it.id to api.timeline(it.slot, it.bonus_label) })
}

/** [photos]: the id of each uploaded photo, with the timeline of its slot. */
fun collectTips(photos: List<Pair<Int, Timeline>>): FramingResult.Done {
    var compared = 0
    val tips = photos.mapNotNull { (id, timeline) ->
        val item = timeline.items.firstOrNull { it.photo_id == id }
        // Without a reference, or for the reference itself, there is nothing to compare.
        if (item == null || item.is_reference || timeline.reference_id == null) return@mapNotNull null
        compared++
        val lines = when {
            item.framing.isNotEmpty() -> item.framing.map(::framingText)
            item.align_reason == "no landmarks" -> listOf("no body found, check the light and that nothing hides you")
            item.align_status == "poor" -> listOf("hard to align, match the pose and distance of the reference")
            else -> emptyList()
        }
        if (lines.isEmpty()) null else SlotTips(timeline.slot, lines)
    }
    return FramingResult.Done(compared, tips)
}

fun framingText(hint: FramingHint): String {
    val v = hint.value?.let { if (it % 1.0 == 0.0) it.toInt().toString() else it.toString() } ?: ""
    return when (hint.code) {
        "farther" -> "farther from the camera (body $v% smaller)"
        "closer" -> "closer to the camera (body $v% larger)"
        "tilted" -> "phone tilted $v°"
        "left" -> "$v% further left"
        "right" -> "$v% further right"
        "proportions" -> "camera height or angle differs"
        "head_edge" -> "head touches the top edge"
        "feet_edge" -> "feet touch the bottom edge"
        else -> hint.code
    }
}
