package app.flex.mobile.ui.login

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Dns
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import app.flex.mobile.R
import app.flex.mobile.data.AppContainer
import app.flex.mobile.data.Prefs
import app.flex.mobile.data.api.LoginRequest
import app.flex.mobile.ui.theme.Accent
import app.flex.mobile.ui.theme.Warn
import kotlinx.coroutines.launch
import retrofit2.HttpException

/** Server address (Tailscale) and account. The token is kept; the password is not. */
@Composable
fun LoginScreen(container: AppContainer, onSignedIn: () -> Unit) {
    var server by remember { mutableStateOf(container.prefs.serverUrl ?: "") }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var notice by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val field = RoundedCornerShape(16.dp)

    Column(
        Modifier
            .fillMaxSize()
            .safeDrawingPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 32.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
    ) {
        // Brand: the app icon's mark on the accent, a big name, one line of promise.
        Surface(shape = RoundedCornerShape(22.dp), color = Accent, modifier = Modifier.size(72.dp)) {
            Image(painterResource(R.drawable.ic_launcher_foreground), contentDescription = null, modifier = Modifier.fillMaxSize())
        }
        Spacer(Modifier.height(4.dp))
        Text("Flex", style = MaterialTheme.typography.displaySmall, fontWeight = FontWeight.Bold)
        Text(
            "Your progress photos, aligned. Sign in to your own server.",
            style = MaterialTheme.typography.bodyLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(12.dp))
        OutlinedTextField(
            value = server,
            onValueChange = { server = it.trim() },
            label = { Text("Server address") },
            leadingIcon = { Icon(Icons.Outlined.Dns, contentDescription = null) },
            supportingText = {
                Text("Its home address (through Tailscale when away), e.g. http://192.168.1.10:8080 or https://host.tailnet.ts.net")
            },
            singleLine = true,
            shape = field,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next),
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
            leadingIcon = { Icon(Icons.Outlined.Person, contentDescription = null) },
            singleLine = true,
            shape = field,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = password,
            onValueChange = { password = it },
            label = { Text("Password") },
            leadingIcon = { Icon(Icons.Outlined.Lock, contentDescription = null) },
            trailingIcon = {
                IconButton(onClick = { showPassword = !showPassword }) {
                    Icon(
                        if (showPassword) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                        contentDescription = if (showPassword) "Hide password" else "Show password",
                    )
                }
            },
            singleLine = true,
            shape = field,
            visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
            modifier = Modifier.fillMaxWidth(),
        )
        error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium) }
        notice?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        Spacer(Modifier.height(4.dp))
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
            modifier = Modifier.fillMaxWidth().height(56.dp),
        ) { Text(if (busy) "Signing in…" else "Sign in", style = MaterialTheme.typography.titleSmall) }
        TextButton(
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
            modifier = Modifier.align(Alignment.CenterHorizontally),
        ) { Text("Forgot your password?") }
    }
}
