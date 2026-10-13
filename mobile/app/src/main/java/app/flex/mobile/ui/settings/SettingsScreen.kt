package app.flex.mobile.ui.settings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.flex.mobile.BuildConfig
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.HealthSync
import app.flex.mobile.data.Prefs
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.platform.LocalContext
import androidx.health.connect.client.PermissionController
import kotlinx.coroutines.launch
import app.flex.mobile.ui.theme.Warn

@Composable
fun SettingsScreen(container: AppContainer, onBack: () -> Unit, onSignedOut: () -> Unit) {
    var server by remember { mutableStateOf("…") }
    var user by remember { mutableStateOf("…") }
    LaunchedEffect(Unit) {
        server = runCatching { "Flex ${container.api.health().version}" }.getOrElse { "unreachable" }
        user = runCatching { container.api.me().username }.getOrElse { "?" }
    }
    val context = LocalContext.current
    val health = remember { HealthSync(context, container) }
    var healthMessage by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    fun importHealth() {
        healthMessage = "Reading Health Connect…"
        scope.launch {
            healthMessage = runCatching { health.run() }.fold(
                onSuccess = {
                    "${it.readings} readings found: weight added to ${it.weights} sessions, body fat to ${it.bodyFat}."
                },
                onFailure = { "Import failed: ${it.message}" },
            )
        }
    }
    val askHealth = rememberLauncherForActivityResult(PermissionController.createRequestPermissionResultContract()) { granted ->
        if (granted.containsAll(health.required)) importHealth() else healthMessage = "Permission not granted."
    }
    val url = container.prefs.serverUrl ?: ""
    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
    app.flex.mobile.ui.compare.BackBar("Settings", onBack)
    Column(
        Modifier
            .verticalScroll(androidx.compose.foundation.rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Server: $url", style = MaterialTheme.typography.bodyLarge)
        Text(server, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (url.startsWith("http") && !Prefs.isEncrypted(url) && !Prefs.isPrivateHttp(url)) {
            Text("Plain HTTP outside Tailscale: photos travel unencrypted.", color = Warn)
        }
        Text("Signed in as $user", style = MaterialTheme.typography.bodyLarge)
        Text("App ${BuildConfig.VERSION_NAME}", color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text("Health Connect", style = MaterialTheme.typography.titleMedium)
        Text(
            "Fills the weight and body fat of your sessions from Health Connect (scales, Google Health): the reading of the same day, else the closest within 2 days. Values typed in Flex are kept. Automatic: every time the app opens, and twice a day in the background once allowed.",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.bodySmall,
        )
        OutlinedButton(
            enabled = health.available(),
            onClick = {
                scope.launch {
                    if (health.granted()) importHealth() else askHealth.launch(health.permissions)
                }
            },
        ) { Text(if (health.available()) "Import from Health Connect" else "Health Connect not installed") }
        healthMessage?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
        var gallery by remember { mutableStateOf(container.prefs.galleryCopy) }
        androidx.compose.foundation.layout.Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Copy shots to the gallery", style = MaterialTheme.typography.titleMedium)
                Text(
                    "Each photo is also saved in Pictures/Flex/<date> before the upload, so nothing is lost if it fails. A cloud photo backup (Google Photos) would upload that folder too: exclude it there, or turn this off.",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            androidx.compose.material3.Switch(checked = gallery, onCheckedChange = {
                gallery = it
                container.prefs.galleryCopy = it
            })
        }
        BackupSection(container)
        OutlinedButton(onClick = {
            container.prefs.token = null
            onSignedOut()
        }) { Text("Sign out") }
        DeleteAccount(container, onSignedOut)
    }
}
}
