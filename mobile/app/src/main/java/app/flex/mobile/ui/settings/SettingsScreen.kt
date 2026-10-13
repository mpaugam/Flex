package app.flex.mobile.ui.settings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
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
import app.flex.mobile.data.Prefs
import app.flex.mobile.ui.theme.Warn

@Composable
fun SettingsScreen(container: AppContainer, onBack: () -> Unit, onSignedOut: () -> Unit) {
    var server by remember { mutableStateOf("…") }
    var user by remember { mutableStateOf("…") }
    LaunchedEffect(Unit) {
        server = runCatching { "Flex ${container.api.health().version}" }.getOrElse { "unreachable" }
        user = runCatching { container.api.me().username }.getOrElse { "?" }
    }
    val url = container.prefs.serverUrl ?: ""
    Column(
        Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Settings", style = MaterialTheme.typography.headlineMedium)
        Text("Server: $url", style = MaterialTheme.typography.bodyLarge)
        Text(server, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (!Prefs.isSafeUrl(url)) {
            Text("Plain HTTP outside Tailscale: photos travel unencrypted.", color = Warn)
        }
        Text("Signed in as $user", style = MaterialTheme.typography.bodyLarge)
        Text("App ${BuildConfig.VERSION_NAME}", color = MaterialTheme.colorScheme.onSurfaceVariant)
        OutlinedButton(onClick = {
            container.prefs.token = null
            onSignedOut()
        }) { Text("Sign out") }
        Button(onClick = onBack) { Text("Back") }
    }
}
