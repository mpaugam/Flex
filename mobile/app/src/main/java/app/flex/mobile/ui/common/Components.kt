package app.flex.mobile.ui.common

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.api.TimelineItem
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

/** The UI calls the bonus slot "Extra"; the API keeps `bonus`. */
val SLOT_NAMES = mapOf("front" to "Front", "back" to "Back", "side" to "Side", "bonus" to "Extra")

fun slotName(slot: String): String = SLOT_NAMES[slot] ?: slot

private val MEDIUM_DAY = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH)

fun shortDay(day: String): String = LocalDate.parse(day).format(MEDIUM_DAY)

/** Tabular figures, so numbers that change (weights, counts) do not jiggle. */
const val TNUM = "tnum"

/** Top bar with a back arrow and the screen title, on the screen's own surface. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BackBar(title: String, onBack: () -> Unit, actions: @Composable () -> Unit = {}) {
    TopAppBar(
        title = { Text(title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold) },
        navigationIcon = {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
            }
        },
        actions = { actions() },
        colors = TopAppBarDefaults.topAppBarColors(containerColor = Color.Transparent),
        windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
    )
}

/**
 * The slot switcher: one pill with a segment per slot, the same shape as the timeline's
 * toolbar. Replaces the underlined tab row.
 */
@Composable
fun SlotSwitcher(slots: List<String>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) =
    PillSwitcher(slots.map(::slotName), selected, onSelect, modifier)

/** A single choice among a few options, as one pill with a raised segment for the choice. */
@Composable
fun PillSwitcher(labels: List<String>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    val colors = MaterialTheme.colorScheme
    Surface(shape = CircleShape, color = colors.surfaceContainerHigh, modifier = modifier.fillMaxWidth()) {
        Row(Modifier.height(48.dp).padding(4.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            labels.forEachIndexed { i, label ->
                val on = i == selected
                Surface(
                    onClick = { onSelect(i) },
                    shape = CircleShape,
                    color = if (on) colors.surfaceBright else Color.Transparent,
                    contentColor = if (on) colors.onSurface else colors.onSurfaceVariant,
                    shadowElevation = if (on) 1.dp else 0.dp,
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .semantics {
                            this.selected = on
                            role = Role.Tab
                        },
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Text(
                            label,
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = if (on) FontWeight.SemiBold else FontWeight.Medium,
                        )
                    }
                }
            }
        }
    }
}

/**
 * The slot switcher for use over a photo: a compact glass pill (dark translucent, white text)
 * sized to its labels, the chosen slot raised in white.
 */
@Composable
fun OverlaySlotSwitcher(slots: List<String>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    Surface(
        shape = CircleShape,
        color = Color.Black.copy(alpha = 0.5f),
        border = androidx.compose.foundation.BorderStroke(1.dp, Color.White.copy(alpha = 0.14f)),
        modifier = modifier,
    ) {
        Row(Modifier.height(48.dp).padding(4.dp), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
            slots.forEachIndexed { i, slot ->
                val on = i == selected
                Surface(
                    onClick = { onSelect(i) },
                    shape = CircleShape,
                    color = if (on) Color.White else Color.Transparent,
                    contentColor = if (on) Color.Black else Color.White.copy(alpha = 0.85f),
                    modifier = Modifier
                        .fillMaxHeight()
                        .semantics {
                            this.selected = on
                            role = Role.Tab
                        },
                ) {
                    Box(Modifier.padding(horizontal = 16.dp), contentAlignment = Alignment.Center) {
                        Text(
                            slotName(slot),
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = if (on) FontWeight.SemiBold else FontWeight.Medium,
                        )
                    }
                }
            }
        }
    }
}

/**
 * A round icon button for use over a photo: dark translucent glass, white icon, 40 dp drawn in
 * a 48 dp touch target. [selected] fills it white (a toggle that is on).
 */
@Composable
fun GlassIconButton(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    description: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    selected: Boolean? = null,
) {
    val on = selected == true
    Surface(
        onClick = onClick,
        shape = CircleShape,
        color = if (on) Color.White else Color.Black.copy(alpha = 0.5f),
        contentColor = if (on) Color.Black else Color.White,
        border = if (on) null else androidx.compose.foundation.BorderStroke(1.dp, Color.White.copy(alpha = 0.14f)),
        modifier = modifier
            .size(48.dp)
            .padding(4.dp)
            .semantics { if (selected != null) this.selected = on },
    ) {
        Box(contentAlignment = Alignment.Center) {
            Icon(icon, contentDescription = description, modifier = Modifier.size(20.dp))
        }
    }
}

/**
 * A session chooser as a tile: small label (Before, After), the date, the weight; tap for
 * the list of sessions.
 */
@Composable
fun SessionPicker(
    label: String,
    items: List<TimelineItem>,
    selected: Int,
    modifier: Modifier = Modifier,
    accent: Boolean = false,
    onPick: (Int) -> Unit,
) {
    var open by remember { mutableStateOf(false) }
    val colors = MaterialTheme.colorScheme
    val item = items.getOrNull(selected)
    Box(modifier) {
        Surface(
            onClick = { open = true },
            shape = RoundedCornerShape(16.dp),
            color = colors.surfaceContainerHigh,
            modifier = Modifier.fillMaxWidth().heightIn(min = 64.dp),
        ) {
            Row(Modifier.padding(start = 16.dp, end = 8.dp, top = 10.dp, bottom = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(
                        label.uppercase(Locale.ENGLISH),
                        style = MaterialTheme.typography.labelSmall,
                        color = if (accent) colors.primary else colors.onSurfaceVariant,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                        item?.let { shortDay(it.taken_on) } ?: "–",
                        style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = TNUM),
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                Icon(Icons.Outlined.ExpandMore, contentDescription = null, tint = colors.onSurfaceVariant)
            }
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            items.forEachIndexed { i, it ->
                DropdownMenuItem(
                    text = {
                        Text(
                            shortDay(it.taken_on) + (it.weight_kg?.let { w -> "  ·  %.1f kg".format(w) } ?: ""),
                            style = MaterialTheme.typography.bodyLarge.copy(fontFeatureSettings = TNUM),
                        )
                    },
                    trailingIcon = if (i == selected) {
                        { Icon(Icons.Filled.Check, contentDescription = null, tint = colors.primary) }
                    } else {
                        null
                    },
                    onClick = {
                        onPick(i)
                        open = false
                    },
                )
            }
        }
    }
}

/** A titled group of settings or options on a tonal card. */
@Composable
fun SectionCard(title: String?, modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth()) {
        if (title != null) {
            Text(
                title,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.padding(start = 16.dp, bottom = 8.dp),
            )
        }
        Surface(
            shape = RoundedCornerShape(24.dp),
            color = MaterialTheme.colorScheme.surfaceContainerLow,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(Modifier.padding(vertical = 8.dp), content = content)
        }
    }
}

/** One row of a section: title, optional supporting text, optional trailing content. */
@Composable
fun SettingRow(
    title: String,
    supporting: String? = null,
    supportingColor: Color = Color.Unspecified,
    titleColor: Color = Color.Unspecified,
    trailing: (@Composable () -> Unit)? = null,
) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(title, style = MaterialTheme.typography.bodyLarge, color = titleColor)
            if (supporting != null) {
                Text(
                    supporting,
                    style = MaterialTheme.typography.bodyMedium,
                    color = if (supportingColor == Color.Unspecified) MaterialTheme.colorScheme.onSurfaceVariant else supportingColor,
                )
            }
        }
        trailing?.invoke()
    }
}

/** A setting row whose whole surface toggles the switch (48 dp target or more). */
@Composable
fun SwitchRow(title: String, supporting: String?, checked: Boolean, onChange: (Boolean) -> Unit) {
    Surface(
        onClick = { onChange(!checked) },
        color = Color.Transparent,
        modifier = Modifier.fillMaxWidth().semantics { role = Role.Switch },
    ) {
        SettingRow(title, supporting) {
            Switch(checked = checked, onCheckedChange = null, modifier = Modifier.size(width = 52.dp, height = 32.dp))
        }
    }
}
