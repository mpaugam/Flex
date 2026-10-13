package app.flex.mobile.ui.login

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.Prefs
import app.flex.mobile.data.api.LoginRequest
import app.flex.mobile.ui.theme.Warn
import kotlinx.coroutines.launch
import retrofit2.HttpException

/** Server address (Tailscale) and account. The token is kept; the password is not. */
@Composable
fun LoginScreen(container: AppContainer, onSignedIn: () -> Unit) {
    var server by remember { mutableStateOf(container.prefs.serverUrl ?: "") }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var notice by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    Column(
        Modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp, androidx.compose.ui.Alignment.CenterVertically),
    ) {
        Text("Flex", style = MaterialTheme.typography.headlineLarge)
        Text(
            "Your server: its home address (reached through Tailscale when away), e.g. http://192.168.1.10:8080, or https://host.tailnet.ts.net",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        OutlinedTextField(
            value = server,
            onValueChange = { server = it.trim() },
            label = { Text("Server address") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
            modifier = Modifier.fillMaxWidth(),
        )
        if (server.startsWith("http") && !Prefs.isEncrypted(server) && !Prefs.isPrivateHttp(server)) {
            Text(
                "Plain HTTP outside Tailscale sends your photos unencrypted.",
                color = Warn,
                style = MaterialTheme.typography.bodySmall,
            )
        }
        OutlinedTextField(
            value = username,
            onValueChange = { username = it },
            label = { Text("Username") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = password,
            onValueChange = { password = it },
            label = { Text("Password") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            modifier = Modifier.fillMaxWidth(),
        )
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        notice?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
        Button(
            enabled = !busy && server.startsWith("http") && username.isNotBlank() && password.isNotEmpty(),
            onClick = {
                busy = true
                error = null
                scope.launch {
                    try {
                        container.prefs.serverUrl = server
                        container.prefs.token = null
                        container.api.health()
                        val session = container.api.login(LoginRequest(username.trim(), password))
                        container.prefs.token = session.access_token
                        onSignedIn()
                    } catch (e: HttpException) {
                        error = if (e.code() == 401) "Wrong username or password" else "Server error ${e.code()}"
                    } catch (e: Exception) {
                        error = "Cannot reach the server: ${e.message ?: e.javaClass.simpleName}"
                    } finally {
                        busy = false
                    }
                }
            },
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (busy) "Signing in…" else "Sign in") }
        androidx.compose.material3.TextButton(
            enabled = !busy && server.startsWith("http"),
            onClick = {
                error = null
                scope.launch {
                    notice = try {
                        container.prefs.serverUrl = server
                        if (!container.api.authConfig().password_reset_email) {
                            "This server cannot send email: ask your administrator for a reset link."
                        } else if (username.isBlank()) {
                            "Type your username or email above, then tap again."
                        } else {
                            container.api.forgotPassword(mapOf("login" to username.trim()))
                            "If the account has an email address, a reset link is on its way."
                        }
                    } catch (e: Exception) {
                        "Cannot reach the server: ${e.message ?: e.javaClass.simpleName}"
                    }
                }
            },
        ) { Text("Forgot your password?") }
    }
}
