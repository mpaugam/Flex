package app.flex.mobile.ui.timeline

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.Button
import androidx.compose.ui.text.font.FontWeight
import app.flex.mobile.ui.common.TNUM
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.api.Entry
import kotlinx.coroutines.launch
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import app.flex.mobile.data.CONDITIONS
import app.flex.mobile.data.MEASURES
import app.flex.mobile.data.Measure
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.material3.RadioButton
import androidx.compose.ui.Alignment
import androidx.compose.ui.semantics.Role
import app.flex.mobile.ui.common.slotName

private const val LB_PER_KG = 2.20462262185
private const val CM_PER_IN = 2.54

/** Weight, body fat, tape measurements and skinfolds of one session, in the user's units (kg
 * and cm, or lb and in; skinfolds always in mm). The API always stores kg and cm. Only the
 * measurements recorded in some session are shown, plus those added with "Add a measurement". */
@Composable
fun MetricsDialog(
    container: AppContainer,
    entry: Entry,
    entries: List<Entry>,
    imperial: Boolean,
    onDismiss: () -> Unit,
    onSaved: () -> Unit,
) {
    val weightUnit = if (imperial) "lb" else "kg"
    val lengthUnit = if (imperial) "in" else "cm"
    fun fmt(v: Double?) = v?.let { "%.1f".format(java.util.Locale.ROOT, it) } ?: ""
    fun len(cm: Double?) = cm?.let { if (imperial) it / CM_PER_IN else it }

    var weight by remember { mutableStateOf(fmt(entry.weight_kg?.let { if (imperial) it * LB_PER_KG else it })) }
    var fat by remember { mutableStateOf(fmt(entry.body_fat_pct)) }
    // Each measurement as typed, keyed by its API field; as first shown in [initialSizes], so a
    // field left alone is not sent (no rounding drift between units).
    val initialSizes = remember {
        MEASURES.associate { m -> m.key to fmt(m.of(entry)?.let { if (m.skinfold) it else len(it) }) }
    }
    val sizes = remember { mutableStateMapOf<String, String>().apply { putAll(initialSizes) } }
    val shown = remember {
        mutableStateListOf<Measure>().apply { addAll(MEASURES.filter { m -> entries.any { m.of(it) != null } }) }
    }
    var conditions by remember { mutableStateOf(entry.conditions) }
    var adding by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val initial = remember { Initial(weight, fat) }
    val scope = rememberCoroutineScope()

    fun toApi(m: Measure, text: String): Double? =
        text.replace(',', '.').toDoubleOrNull()?.let { if (m.skinfold || !imperial) it else it * CM_PER_IN }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Measurements") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                @Composable
                fun field(label: String, unit: String, value: String, modifier: Modifier, set: (String) -> Unit) = OutlinedTextField(
                    value = value,
                    onValueChange = set,
                    label = { Text(label) },
                    suffix = { Text(unit) },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp),
                    textStyle = MaterialTheme.typography.bodyLarge.copy(fontFeatureSettings = TNUM),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    modifier = modifier,
                )

                @Composable
                fun heading(text: String) = Text(
                    text,
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary,
                    fontWeight = FontWeight.SemiBold,
                )
                heading("Body")
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    field("Weight", weightUnit, weight, Modifier.weight(1f)) { weight = it }
                    field("Body fat", "%", fat, Modifier.weight(1f)) { fat = it }
                }
                heading("Conditions")
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    CONDITIONS.forEach { (value, label) ->
                        FilterChip(
                            selected = conditions == value,
                            onClick = { conditions = if (conditions == value) null else value },
                            label = { Text(label) },
                        )
                    }
                }
                for ((title, group) in listOf("Tape" to shown.filter { !it.skinfold }, "Skinfolds" to shown.filter { it.skinfold })) {
                    if (group.isEmpty()) continue
                    heading(title)
                    group.chunked(2).forEach { pair ->
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            pair.forEach { m ->
                                field(m.label, if (m.skinfold) "mm" else lengthUnit, sizes[m.key].orEmpty(), Modifier.weight(1f)) {
                                    sizes[m.key] = it
                                }
                            }
                            if (pair.size == 1) Spacer(Modifier.weight(1f))
                        }
                    }
                }
                val hidden = MEASURES.filter { it !in shown }
                if (hidden.isNotEmpty()) {
                    Box {
                        TextButton(onClick = { adding = true }) {
                            Icon(Icons.Outlined.Add, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(6.dp))
                            Text("Add a measurement")
                        }
                        DropdownMenu(expanded = adding, onDismissRequest = { adding = false }) {
                            hidden.forEach { m ->
                                DropdownMenuItem(text = { Text(m.label) }, onClick = {
                                    shown.add(m)
                                    shown.sortBy { MEASURES.indexOf(it) }
                                    adding = false
                                })
                            }
                        }
                    }
                }
                error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        },
        confirmButton = {
            Button(onClick = {
                scope.launch {
                    try {
                        val patch = mutableMapOf<String, Any?>()
                        if (weight != initial.weight) {
                            patch["weight"] = weight.replace(',', '.').toDoubleOrNull()
                            patch["unit"] = weightUnit
                        }
                        if (fat != initial.fat) patch["body_fat_pct"] = fat.replace(',', '.').toDoubleOrNull()
                        MEASURES.forEach { m ->
                            val text = sizes[m.key].orEmpty()
                            if (text != initialSizes[m.key]) patch[m.key] = toApi(m, text)
                        }
                        if (conditions != entry.conditions) patch["conditions"] = conditions
                        if (patch.isNotEmpty()) container.api.updateEntry(entry.id, patch)
                        onSaved()
                    } catch (e: Exception) {
                        error = "Not saved: ${e.message}"
                    }
                }
            }) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

/**
 * Confirms, then deletes either the photo on screen ([photoId], of [slot]) or the whole session
 * with its photos and measurements. The photo is the default choice when the session has
 * others; a session with one photo only offers the whole session.
 */
@Composable
fun DeleteSessionDialog(
    container: AppContainer,
    entry: Entry,
    photoId: Int?,
    slot: String?,
    onDismiss: () -> Unit,
    onDeleted: () -> Unit,
) {
    var deleting by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val canPickPhoto = photoId != null && slot != null && entry.photos.size > 1
    var onlyPhoto by remember { mutableStateOf(canPickPhoto) }
    val photoName = slot?.let { slotName(it) } ?: "photo"
    val day = formatDay(entry.taken_on)
    AlertDialog(
        onDismissRequest = { if (!deleting) onDismiss() },
        icon = { Icon(Icons.Outlined.Delete, contentDescription = null, tint = MaterialTheme.colorScheme.error) },
        title = { Text(if (canPickPhoto) "Delete what?" else "Delete this session?") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if (canPickPhoto) {
                    Column(Modifier.selectableGroup()) {
                        DeleteChoice(
                            selected = onlyPhoto,
                            title = "The $photoName photo",
                            supporting = "The session keeps its other photos and its measurements.",
                            onClick = { onlyPhoto = true },
                        )
                        DeleteChoice(
                            selected = !onlyPhoto,
                            title = "The whole session",
                            supporting = "${entry.photos.size} photos and the measurements of $day.",
                            onClick = { onlyPhoto = false },
                        )
                    }
                    Text(
                        "Deleted from the server for good. Share links that show it stop working.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                } else {
                    Text(
                        "The session of $day, its photos and its measurements are " +
                            "deleted from the server for good. Share links that show it stop working.",
                    )
                }
                error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        },
        confirmButton = {
            TextButton(enabled = !deleting, onClick = {
                deleting = true
                scope.launch {
                    val response = runCatching {
                        if (onlyPhoto && photoId != null) container.api.deletePhoto(photoId) else container.api.deleteEntry(entry.id)
                    }.getOrNull()
                    if (response?.isSuccessful == true) {
                        onDeleted()
                    } else {
                        error = "Not deleted: ${response?.code() ?: "server unreachable"}"
                        deleting = false
                    }
                }
            }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
        },
        dismissButton = { TextButton(enabled = !deleting, onClick = onDismiss) { Text("Cancel") } },
    )
}

@Composable
private fun DeleteChoice(selected: Boolean, title: String, supporting: String, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .selectable(selected = selected, onClick = onClick, role = Role.RadioButton)
            .padding(vertical = 8.dp),
        verticalAlignment = Alignment.Top,
    ) {
        RadioButton(selected = selected, onClick = null)
        Spacer(Modifier.width(12.dp))
        Column {
            Text(title, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold)
            Text(supporting, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

private data class Initial(val weight: String, val fat: String)
