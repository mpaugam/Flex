package app.flex.mobile.ui.timeline

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.layout.padding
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

private const val LB_PER_KG = 2.20462262185
private const val CM_PER_IN = 2.54

/** Weight, body fat and tape measurements of one session, in the user's units (kg and cm,
 * or lb and in). The API always stores kg and cm. */
@Composable
fun MetricsDialog(
    container: AppContainer,
    entry: Entry,
    imperial: Boolean,
    onDismiss: () -> Unit,
    onSaved: () -> Unit,
    onDeleted: () -> Unit,
) {
    val weightUnit = if (imperial) "lb" else "kg"
    val lengthUnit = if (imperial) "in" else "cm"
    fun fmt(v: Double?) = v?.let { "%.1f".format(java.util.Locale.ROOT, it) } ?: ""
    fun len(cm: Double?) = cm?.let { if (imperial) it / CM_PER_IN else it }

    var weight by remember { mutableStateOf(fmt(entry.weight_kg?.let { if (imperial) it * LB_PER_KG else it })) }
    var fat by remember { mutableStateOf(fmt(entry.body_fat_pct)) }
    var waist by remember { mutableStateOf(fmt(len(entry.waist_cm))) }
    var chest by remember { mutableStateOf(fmt(len(entry.chest_cm))) }
    var arm by remember { mutableStateOf(fmt(len(entry.arm_cm))) }
    var thigh by remember { mutableStateOf(fmt(len(entry.thigh_cm))) }
    var error by remember { mutableStateOf<String?>(null) }
    var confirmDelete by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    // As first shown: a field left alone is not sent (no rounding drift between units).
    val initial = remember { Initial(weight, fat, waist, chest, arm, thigh) }
    val scope = rememberCoroutineScope()

    fun toCm(text: String): Double? = text.replace(',', '.').toDoubleOrNull()?.let { if (imperial) it * CM_PER_IN else it }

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
                heading("Tape")
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    field("Waist", lengthUnit, waist, Modifier.weight(1f)) { waist = it }
                    field("Chest", lengthUnit, chest, Modifier.weight(1f)) { chest = it }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    field("Arm", lengthUnit, arm, Modifier.weight(1f)) { arm = it }
                    field("Thigh", lengthUnit, thigh, Modifier.weight(1f)) { thigh = it }
                }
                error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                TextButton(onClick = { confirmDelete = true }) {
                    Icon(Icons.Outlined.Delete, contentDescription = null, tint = MaterialTheme.colorScheme.error)
                    Text("Delete session", color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(start = 8.dp))
                }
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
                        if (waist != initial.waist) patch["waist_cm"] = toCm(waist)
                        if (chest != initial.chest) patch["chest_cm"] = toCm(chest)
                        if (arm != initial.arm) patch["arm_cm"] = toCm(arm)
                        if (thigh != initial.thigh) patch["thigh_cm"] = toCm(thigh)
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

    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { if (!deleting) confirmDelete = false },
            icon = { Icon(Icons.Outlined.Delete, contentDescription = null, tint = MaterialTheme.colorScheme.error) },
            title = { Text("Delete this session?") },
            text = {
                Text(
                    "The session of ${formatDay(entry.taken_on)}, its photos and its measurements are " +
                        "deleted from the server for good. Share links that show it stop working.",
                )
            },
            confirmButton = {
                TextButton(enabled = !deleting, onClick = {
                    deleting = true
                    scope.launch {
                        val response = runCatching { container.api.deleteEntry(entry.id) }.getOrNull()
                        if (response?.isSuccessful == true) {
                            onDeleted()
                        } else {
                            error = "Not deleted: ${response?.code() ?: "server unreachable"}"
                            confirmDelete = false
                            deleting = false
                        }
                    }
                }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(enabled = !deleting, onClick = { confirmDelete = false }) { Text("Cancel") } },
        )
    }
}

private data class Initial(
    val weight: String,
    val fat: String,
    val waist: String,
    val chest: String,
    val arm: String,
    val thigh: String,
)
