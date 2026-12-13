package app.flex.mobile.ui.settings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Logout
import androidx.compose.material3.Surface
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import app.flex.mobile.ui.common.BackBar
import app.flex.mobile.ui.common.SectionCard
import app.flex.mobile.ui.common.SettingRow
import app.flex.mobile.ui.common.SwitchRow
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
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
import app.flex.mobile.data.RELEASES_URL
import app.flex.mobile.data.compareVersions
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.material.icons.automirrored.outlined.OpenInNew
import androidx.health.connect.client.PermissionController
import kotlinx.coroutines.launch
import app.flex.mobile.ui.theme.Warn

@Composable
fun SettingsScreen(container: AppContainer, onBack: () -> Unit, onSignedOut: () -> Unit) {
    var server by remember { mutableStateOf("…") }
    // The app against the server: negative when the app is the older one.
    var behind by remember { mutableIntStateOf(0) }
    val browser = LocalUriHandler.current
    var user by remember { mutableStateOf("…") }
    LaunchedEffect(Unit) {
        val version = runCatching { container.api.health().version }.getOrNull()
        server = version?.let { "Flex $it" } ?: "unreachable"
        behind = version?.let { compareVersions(BuildConfig.VERSION_NAME, it) } ?: 0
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
    var gallery by remember { mutableStateOf(container.prefs.galleryCopy) }
    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        BackBar("Settings", onBack)
        Column(
            Modifier
                .verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(24.dp),
        ) {
            // Who and where: the account on top, like every app's settings.
            Surface(shape = RoundedCornerShape(24.dp), color = MaterialTheme.colorScheme.surfaceContainerLow) {
                Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Surface(
                        shape = CircleShape,
                        color = MaterialTheme.colorScheme.primaryContainer,
                        contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                        modifier = Modifier.size(56.dp),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Text(user.take(1).uppercase(), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
                        }
                    }
                    Spacer(Modifier.width(16.dp))
                    Column(Modifier.weight(1f)) {
                        Text(user, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                        Text("Signed in", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
            SectionCard("Server") {
                SettingRow("Address", url)
                SettingRow("Version", server)
                if (behind < 0) {
                    Surface(onClick = { runCatching { browser.openUri(RELEASES_URL) } }, color = Color.Transparent) {
                        SettingRow(
                            "App update available",
                            "This app is ${BuildConfig.VERSION_NAME}, older than the server. Get the matching APK from the releases page.",
                            titleColor = MaterialTheme.colorScheme.primary,
                        ) {
                            Icon(
                                Icons.AutoMirrored.Outlined.OpenInNew,
                                contentDescription = "Opens the browser",
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                } else if (behind > 0) {
                    SettingRow("Server update needed", "This app is ${BuildConfig.VERSION_NAME}, newer than the server.")
                }
                if (url.startsWith("http") && !Prefs.isEncrypted(url) && !Prefs.isPrivateHttp(url)) {
                    SettingRow("Not encrypted", "Plain HTTP outside Tailscale: photos travel unencrypted.", supportingColor = Warn)
                }
            }
            SectionCard("Health Connect") {
                SettingRow(
                    "Weight and body fat",
                    "Fills the weight and body fat of your sessions from Health Connect (scales, Google Health): the reading of the same day, else the closest within 2 days. Values typed in Flex are kept. Automatic: every time the app opens, and twice a day in the background once allowed.",
                )
                FilledTonalButton(
                    enabled = health.available(),
                    onClick = {
                        scope.launch {
                            if (health.granted()) importHealth() else askHealth.launch(health.permissions)
                        }
                    },
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                ) { Text(if (health.available()) "Import from Health Connect" else "Health Connect not installed") }
                healthMessage?.let {
                    Text(
                        it,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
                    )
                }
            }
            SectionCard("Appearance") {
                val themes = listOf("system", "light", "dark")
                val theme by container.theme.collectAsState()
                app.flex.mobile.ui.common.PillSwitcher(
                    labels = listOf("System", "Light", "Dark"),
                    selected = themes.indexOf(theme).coerceAtLeast(0),
                    onSelect = {
                        container.prefs.theme = themes[it]
                        container.theme.value = themes[it]
                    },
                )
            }
            SectionCard("Photos") {
                SwitchRow(
                    "Copy shots to the gallery",
                    "Each photo is also saved in Pictures/Flex/<date> before the upload, so nothing is lost if it fails. A cloud photo backup (Google Photos) would upload that folder too: exclude it there, or turn this off.",
                    gallery,
                ) {
                    gallery = it
                    container.prefs.galleryCopy = it
                }
            }
            BackupSection(container)
            SectionCard("Account") {
                Surface(
                    onClick = {
                        container.prefs.token = null
                        onSignedOut()
                    },
                    color = Color.Transparent,
                ) {
                    SettingRow("Sign out") {
                        Icon(Icons.AutoMirrored.Outlined.Logout, contentDescription = null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                DeleteAccount(container, onSignedOut)
            }
            Text(
                "Flex for Android ${BuildConfig.VERSION_NAME}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.align(Alignment.CenterHorizontally),
            )
        }
    }
}
