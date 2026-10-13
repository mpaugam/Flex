package app.flex.mobile.ui.settings

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.DeleteForever
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.Surface
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import app.flex.mobile.ui.common.SectionCard
import app.flex.mobile.ui.common.SettingRow
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.Backup
import kotlinx.coroutines.launch
import java.time.LocalDate

/** Save a backup ZIP anywhere the file picker reaches (Google Drive included), or
 * restore one. */
@Composable
fun BackupSection(container: AppContainer) {
    val context = LocalContext.current
    val backup = remember { Backup(context, container) }
    val scope = rememberCoroutineScope()
    var message by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }

    val saveTo = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        busy = true
        scope.launch {
            message = runCatching {
                backup.save(uri) { bytes -> message = "Saving… ${bytes / (1024 * 1024)} MB" }
            }.fold(
                onSuccess = { "Backup saved (${it / (1024 * 1024)} MB)." },
                onFailure = { "Backup failed: ${it.message}" },
            )
            busy = false
        }
    }
    val restoreFrom = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        busy = true
        scope.launch {
            message = runCatching { backup.restore(uri) { message = it } }.fold(
                onSuccess = { job ->
                    if (job.state == "done") {
                        "Restored: ${job.created_entries} new sessions, ${job.updated_entries} completed, ${job.photos} photos." +
                            if (job.skipped.isNotEmpty()) " ${job.skipped.size} not restored (already there or unreadable)." else ""
                    } else {
                        "Restore failed: ${job.error}"
                    }
                },
                onFailure = { "Restore failed: ${it.message}" },
            )
            busy = false
        }
    }

    SectionCard("Backup") {
        SettingRow(
            "Backup ZIP",
            "Every photo and all your data in one ZIP, saved where you choose: this phone, or a cloud drive such as Google Drive from the file picker. Restore puts it back, on this server or another one; existing sessions are kept.",
        )
        Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(enabled = !busy, onClick = { saveTo.launch("flex-backup-${LocalDate.now()}.zip") }) {
                Text("Save a backup…")
            }
            OutlinedButton(enabled = !busy, onClick = { restoreFrom.launch(arrayOf("application/zip")) }) {
                Text("Restore…")
            }
        }
        message?.let {
            Text(
                it,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
            )
        }
    }
}

/** Delete the account, confirmed with the password. */
@Composable
fun DeleteAccount(container: AppContainer, onSignedOut: () -> Unit) {
    var open by remember { mutableStateOf(false) }
    var password by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    Surface(onClick = { open = true }, color = Color.Transparent) {
        SettingRow("Delete account", "Removes every photo and session from the server.", titleColor = MaterialTheme.colorScheme.error) {
            Icon(Icons.Outlined.DeleteForever, contentDescription = null, tint = MaterialTheme.colorScheme.error)
        }
    }
    if (!open) return
    AlertDialog(
        onDismissRequest = { open = false },
        title = { Text("Delete your account?") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Your photos, sessions and settings are deleted from the server for good. Save a backup first.")
                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it },
                    label = { Text("Password") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                )
                error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        },
        confirmButton = {
            TextButton(enabled = password.isNotEmpty(), onClick = {
                scope.launch {
                    val response = runCatching { container.api.deleteMe(mapOf("password" to password)) }.getOrNull()
                    when {
                        response == null -> error = "Cannot reach the server."
                        response.isSuccessful -> {
                            container.prefs.token = null
                            open = false
                            onSignedOut()
                        }
                        response.code() == 400 -> error = "Wrong password."
                        else -> error = "Server error ${response.code()}."
                    }
                }
            }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
        },
        dismissButton = { TextButton(onClick = { open = false }) { Text("Cancel") } },
    )
}
