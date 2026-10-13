package app.flex.mobile.data

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.BodyFatRecord
import androidx.health.connect.client.records.WeightRecord
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import app.flex.mobile.data.api.Entry
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import kotlin.math.abs

/**
 * Weight and body fat from Health Connect (where Google Health, smart scales and similar
 * apps write them) into the Flex sessions that have none. A session takes the reading of its
 * own day, else the closest one within MAX_DAYS. Values typed in Flex are never overwritten.
 */
class HealthSync(private val context: Context, private val container: AppContainer) {

    /** Needed to import anything. */
    val required = setOf(
        HealthPermission.getReadPermission(WeightRecord::class),
        HealthPermission.getReadPermission(BodyFatRecord::class),
    )

    /** Asked for too: readings older than 30 days. Without it the import still runs, on
     * the last 30 days only. */
    val permissions = required +
        HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY +
        HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND

    fun available(): Boolean =
        HealthConnectClient.getSdkStatus(context) == HealthConnectClient.SDK_AVAILABLE

    suspend fun granted(): Boolean =
        HealthConnectClient.getOrCreate(context).permissionController.getGrantedPermissions().containsAll(required)

    suspend fun grantedInBackground(): Boolean {
        val granted = HealthConnectClient.getOrCreate(context).permissionController.getGrantedPermissions()
        return granted.containsAll(required) && HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND in granted
    }

    data class Result(val weights: Int, val bodyFat: Int, val readings: Int)

    suspend fun run(): Result {
        val client = HealthConnectClient.getOrCreate(context)
        val entries = container.api.entries()
        if (entries.isEmpty()) return Result(0, 0, 0)
        val zone = ZoneId.systemDefault()
        val first = LocalDate.parse(entries.minOf { it.taken_on }).minusDays(MAX_DAYS)
        val range = TimeRangeFilter.between(first.atStartOfDay(zone).toInstant(), Instant.now())

        val weights = readAll(client, WeightRecord::class, range).map {
            Reading(it.time.atZone(zone).toLocalDate(), it.weight.inKilograms)
        }
        val fats = readAll(client, BodyFatRecord::class, range).map {
            Reading(it.time.atZone(zone).toLocalDate(), it.percentage.value)
        }

        var weightCount = 0
        var fatCount = 0
        for (entry in entries) {
            val day = LocalDate.parse(entry.taken_on)
            val patch = mutableMapOf<String, Any?>()
            if (entry.weight_kg == null) {
                closest(weights, day)?.takeIf { it in 20.0..400.0 }?.let {
                    patch["weight"] = Math.round(it * 10) / 10.0
                    patch["unit"] = "kg"
                    weightCount++
                }
            }
            if (entry.body_fat_pct == null) {
                closest(fats, day)?.takeIf { it in 1.0..75.0 }?.let {
                    patch["body_fat_pct"] = Math.round(it * 10) / 10.0
                    fatCount++
                }
            }
            if (patch.isNotEmpty() && runCatching { container.api.updateEntry(entry.id, patch) }.isFailure) {
                if (patch.containsKey("weight")) weightCount--
                if (patch.containsKey("body_fat_pct")) fatCount--
            }
        }
        return Result(weightCount, fatCount, weights.size + fats.size)
    }

    private data class Reading(val day: LocalDate, val value: Double)

    /** Mean of the readings of the closest day within MAX_DAYS (a scale often logs several). */
    private fun closest(readings: List<Reading>, day: LocalDate): Double? {
        val best = readings.minByOrNull { abs(ChronoUnit.DAYS.between(day, it.day)) } ?: return null
        val gap = abs(ChronoUnit.DAYS.between(day, best.day))
        if (gap > MAX_DAYS) return null
        return readings.filter { it.day == best.day }.map { it.value }.average()
    }

    private suspend fun <T : androidx.health.connect.client.records.Record> readAll(
        client: HealthConnectClient,
        type: kotlin.reflect.KClass<T>,
        range: TimeRangeFilter,
    ): List<T> {
        val out = mutableListOf<T>()
        var token: String? = null
        do {
            val response = client.readRecords(ReadRecordsRequest(type, range, pageToken = token))
            out += response.records
            token = response.pageToken
        } while (token != null)
        return out
    }

    companion object {
        const val MAX_DAYS = 2L

        /** Sessions whose weight could come from Health Connect. */
        fun missing(entries: List<Entry>) = entries.count { it.weight_kg == null || it.body_fat_pct == null }
    }
}
