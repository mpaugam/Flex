package app.flex.mobile.ui.timeline

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.rounded.ArrowDownward
import androidx.compose.material.icons.rounded.ArrowUpward
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.api.Entry
import app.flex.mobile.ui.common.TNUM
import kotlin.math.abs

private const val LB_PER_KG = 2.20462262185
private const val CM_PER_IN = 2.54

private class Metric(val label: String, val unit: String, val value: Double, val delta: Double?)

/** Each metric the session has, in the user's units, with its change since the previous
 * session that recorded it. */
private fun metricsOf(entry: Entry, entries: List<Entry>, imperial: Boolean): List<Metric> {
    val earlier = entries.filter { it.taken_on < entry.taken_on || (it.taken_on == entry.taken_on && it.id < entry.id) }
        .sortedWith(compareBy({ it.taken_on }, { it.id }))
    fun metric(label: String, unit: String, pick: (Entry) -> Double?, convert: (Double) -> Double): Metric? {
        val now = pick(entry) ?: return null
        val before = earlier.lastOrNull { pick(it) != null }?.let(pick)
        return Metric(label, unit, convert(now), before?.let { convert(now) - convert(it) })
    }
    val kg: (Double) -> Double = { if (imperial) it * LB_PER_KG else it }
    val cm: (Double) -> Double = { if (imperial) it / CM_PER_IN else it }
    val w = if (imperial) "lb" else "kg"
    val l = if (imperial) "in" else "cm"
    return listOfNotNull(
        metric("Weight", w, { it.weight_kg }, kg),
        metric("Body fat", "%", { it.body_fat_pct }, { it }),
        metric("Waist", l, { it.waist_cm }, cm),
        metric("Chest", l, { it.chest_cm }, cm),
        metric("Arm", l, { it.arm_cm }, cm),
        metric("Thigh", l, { it.thigh_cm }, cm),
    )
}

/**
 * The session's numbers as tiles: small label, big tabular value, and the change since the
 * previous measurement as a neutral pill (a change is information, not a grade). The last
 * tile edits them all.
 */
@Composable
fun MetricTiles(
    entry: Entry,
    entries: List<Entry>,
    imperial: Boolean,
    onEdit: () -> Unit,
    onDelete: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val metrics = metricsOf(entry, entries, imperial)
    val colors = MaterialTheme.colorScheme
    if (metrics.isEmpty()) {
        Row(modifier.fillMaxWidth().height(64.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Surface(
            onClick = onEdit,
            shape = RoundedCornerShape(20.dp),
            color = colors.surfaceContainerLow,
            modifier = Modifier.weight(1f).fillMaxHeight(),
        ) {
            Row(Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier.size(36.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Surface(shape = CircleShape, color = colors.primaryContainer, modifier = Modifier.size(36.dp)) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(Icons.Outlined.Add, contentDescription = null, tint = colors.onPrimaryContainer, modifier = Modifier.size(20.dp))
                        }
                    }
                }
                Spacer(Modifier.width(12.dp))
                Column {
                    Text("Add weight and measurements", style = MaterialTheme.typography.titleSmall)
                    Text("Body fat, waist, chest, arm, thigh", style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
                }
            }
        }
        Surface(
            onClick = onDelete,
            shape = RoundedCornerShape(20.dp),
            color = colors.surfaceContainerLow,
            contentColor = colors.onSurfaceVariant,
            modifier = Modifier.width(52.dp).fillMaxHeight(),
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(Icons.Outlined.Delete, contentDescription = "Delete the photo or the session", modifier = Modifier.size(20.dp))
            }
        }
        }
        return
    }
    // Up to three share the width; more scroll sideways.
    val scroll = metrics.size > 3
    Row(
        modifier
            .fillMaxWidth()
            .height(IntrinsicSize.Min)
            .then(if (scroll) Modifier.horizontalScroll(rememberScrollState()) else Modifier),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        metrics.forEach { m ->
            MetricTile(m, if (scroll) Modifier.widthIn(min = 104.dp).fillMaxHeight() else Modifier.weight(1f).fillMaxHeight())
        }
        EditDeletePill(onEdit, onDelete, Modifier.width(52.dp).fillMaxHeight())
    }
}

/** One pill split in two: edit on top, delete under it. The 2dp gap shows the background
 * between the halves; outer corners round, inner corners tight (a split button, stood up). */
@Composable
private fun EditDeletePill(onEdit: () -> Unit, onDelete: () -> Unit, modifier: Modifier) {
    val colors = MaterialTheme.colorScheme
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Surface(
            onClick = onEdit,
            shape = RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp, bottomStart = 4.dp, bottomEnd = 4.dp),
            color = colors.surfaceContainerLow,
            contentColor = colors.primary,
            modifier = Modifier.fillMaxWidth().weight(1f),
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(Icons.Outlined.Edit, contentDescription = "Edit weight and measurements", modifier = Modifier.size(20.dp))
            }
        }
        Surface(
            onClick = onDelete,
            shape = RoundedCornerShape(topStart = 4.dp, topEnd = 4.dp, bottomStart = 20.dp, bottomEnd = 20.dp),
            color = colors.surfaceContainerLow,
            contentColor = colors.onSurfaceVariant,
            modifier = Modifier.fillMaxWidth().weight(1f),
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(Icons.Outlined.Delete, contentDescription = "Delete the photo or the session", modifier = Modifier.size(20.dp))
            }
        }
    }
}

@Composable
private fun MetricTile(m: Metric, modifier: Modifier) {
    val colors = MaterialTheme.colorScheme
    Surface(shape = RoundedCornerShape(20.dp), color = colors.surfaceContainerLow, modifier = modifier) {
        Column(Modifier.padding(start = 14.dp, end = 10.dp, top = 10.dp, bottom = 10.dp)) {
            Text(m.label, style = MaterialTheme.typography.labelMedium, color = colors.onSurfaceVariant, maxLines = 1)
            Text(
                buildAnnotatedString {
                    append("%.1f".format(m.value))
                    withStyle(SpanStyle(fontSize = MaterialTheme.typography.labelLarge.fontSize, fontWeight = FontWeight.Medium, color = colors.onSurfaceVariant)) {
                        append(if (m.unit == "%") "%" else " ${m.unit}")
                    }
                },
                style = MaterialTheme.typography.titleLarge.copy(fontFeatureSettings = TNUM),
                fontWeight = FontWeight.SemiBold,
                maxLines = 1,
            )
            Spacer(Modifier.height(4.dp))
            DeltaPill(m.delta, if (m.unit == "%") " pt" else "")
        }
    }
}

@Composable
private fun DeltaPill(delta: Double?, suffix: String) {
    val colors = MaterialTheme.colorScheme
    val flat = delta == null || abs(delta) < 0.05
    val text = when {
        delta == null -> "First"
        flat -> "Same"
        else -> "%.1f%s".format(abs(delta), suffix)
    }
    val fg = if (delta == null) colors.onSurfaceVariant else colors.onSecondaryContainer
    Surface(shape = CircleShape, color = if (delta == null) colors.surfaceContainerHighest else colors.secondaryContainer) {
        Row(Modifier.padding(start = if (flat) 8.dp else 4.dp, end = 8.dp, top = 2.dp, bottom = 2.dp), verticalAlignment = Alignment.CenterVertically) {
            if (!flat) {
                Icon(
                    if (delta!! > 0) Icons.Rounded.ArrowUpward else Icons.Rounded.ArrowDownward,
                    contentDescription = if (delta > 0) "up" else "down",
                    tint = fg,
                    modifier = Modifier.size(14.dp),
                )
                Spacer(Modifier.width(2.dp))
            }
            Text(
                text,
                style = MaterialTheme.typography.labelSmall.copy(fontFeatureSettings = TNUM),
                fontWeight = FontWeight.SemiBold,
                color = fg,
                maxLines = 1,
            )
        }
    }
}

/**
 * Weight and body fat for the full screen photo: glass chips (dark translucent, white text) that
 * stay legible on any photo. Value, then the change as a small arrow and number.
 */
@Composable
fun MetricOverlay(entry: Entry, entries: List<Entry>, imperial: Boolean, modifier: Modifier = Modifier) {
    val metrics = metricsOf(entry, entries, imperial).filter { it.label == "Weight" || it.label == "Body fat" }
    if (metrics.isEmpty()) return
    Row(modifier, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        metrics.forEach { m -> MetricChip(m) }
    }
}

@Composable
private fun MetricChip(m: Metric) {
    val dim = Color.White.copy(alpha = 0.72f)
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = Color.Black.copy(alpha = 0.5f),
        contentColor = Color.White,
        border = BorderStroke(1.dp, Color.White.copy(alpha = 0.14f)),
    ) {
        Column(Modifier.padding(start = 12.dp, end = 12.dp, top = 6.dp, bottom = 8.dp)) {
            Text(m.label, style = MaterialTheme.typography.labelSmall, color = dim, maxLines = 1)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    buildAnnotatedString {
                        append("%.1f".format(m.value))
                        withStyle(SpanStyle(fontSize = MaterialTheme.typography.labelMedium.fontSize, fontWeight = FontWeight.Medium, color = dim)) {
                            append(if (m.unit == "%") "%" else " ${m.unit}")
                        }
                    },
                    style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = TNUM),
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                )
                val d = m.delta
                if (d != null && abs(d) >= 0.05) {
                    Spacer(Modifier.width(8.dp))
                    Icon(
                        if (d > 0) Icons.Rounded.ArrowUpward else Icons.Rounded.ArrowDownward,
                        contentDescription = if (d > 0) "up" else "down",
                        tint = dim,
                        modifier = Modifier.size(12.dp),
                    )
                    Text(
                        "%.1f%s".format(abs(d), if (m.unit == "%") " pt" else ""),
                        style = MaterialTheme.typography.labelMedium.copy(fontFeatureSettings = TNUM),
                        color = dim,
                        maxLines = 1,
                    )
                }
            }
        }
    }
}
