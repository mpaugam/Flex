package app.flex.mobile

import app.flex.mobile.data.SlotTips
import app.flex.mobile.data.api.FramingHint
import app.flex.mobile.data.api.PhotoUrls
import app.flex.mobile.data.api.Timeline
import app.flex.mobile.data.api.TimelineItem
import app.flex.mobile.data.collectTips
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class FramingCheckTest {
    private fun item(
        id: Int,
        status: String = "good",
        reference: Boolean = false,
        framing: List<FramingHint> = emptyList(),
        reason: String? = null,
    ) = TimelineItem(
        entry_id = id, photo_id = id, taken_on = "2026-01-01", weight_kg = null, aspect = 0.75,
        matrix = listOf(1.0, 0.0, 0.0, 1.0, 0.0, 0.0), align_status = status, is_reference = reference,
        framing = framing, urls = PhotoUrls("", "", ""), align_reason = reason,
    )

    private fun timeline(slot: String, vararg items: TimelineItem, reference: Int? = 1) =
        Timeline(slot, 0.75, reference, listOf(0.0, 0.0, 0.6, 1.0), items.toList())

    @Test
    fun firstSessionHasNothingToCompare() {
        val done = collectTips(listOf(1 to timeline("front", item(1, reference = true))))
        assertEquals(0, done.compared)
        assertTrue(done.tips.isEmpty())
        // No pose model on the server, or nobody found yet in the whole slot.
        val unaligned = timeline("front", item(1, "poor", reason = "no landmarks"), reference = null)
        assertEquals(0, collectTips(listOf(1 to unaligned)).compared)
    }

    @Test
    fun onlyThePhotosToRetakeAreListed() {
        val old = item(1, reference = true)
        val hints = listOf(FramingHint("farther", 12.0), FramingHint("tilted", 3.4))
        val done = collectTips(
            listOf(
                2 to timeline("front", old, item(2, framing = hints)),
                3 to timeline("back", old, item(3)),
                4 to timeline("side", old, item(4, "poor", reason = "no landmarks")),
                5 to timeline("bonus", old, item(5, "poor")),
            ),
        )
        assertEquals(4, done.compared)
        assertEquals(listOf("front", "side", "bonus"), done.tips.map { it.slot })
        assertEquals(
            SlotTips("front", listOf("farther from the camera (body 12% smaller)", "phone tilted 3.4°")),
            done.tips[0],
        )
        assertTrue(done.tips[1].tips.single().startsWith("no body found"))
    }
}
