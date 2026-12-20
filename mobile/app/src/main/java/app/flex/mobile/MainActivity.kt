package app.flex.mobile

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import android.graphics.Color
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import app.flex.mobile.ui.capture.CaptureScreen
import app.flex.mobile.ui.capture.ImportScreen
import app.flex.mobile.ui.compare.CompareScreen
import app.flex.mobile.ui.login.LoginScreen
import app.flex.mobile.ui.settings.SettingsScreen
import app.flex.mobile.ui.share.ShareScreen
import app.flex.mobile.ui.theme.FlexTheme
import app.flex.mobile.ui.timeline.TimelineScreen

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val container = (application as FlexApp).container
        // Reminders are local notifications (Android 13+ asks once).
        if (android.os.Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 1)
        }
        setContent {
            val theme by container.theme.collectAsState()
            val systemDark = isSystemInDarkTheme()
            val dark = when (theme) {
                "light" -> false
                "dark" -> true
                else -> systemDark
            }
            // System bar icons follow the chosen theme, not only the phone's.
            LaunchedEffect(dark, theme) {
                val bars = when (theme) {
                    "light" -> SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                    "dark" -> SystemBarStyle.dark(Color.TRANSPARENT)
                    else -> SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT)
                }
                enableEdgeToEdge(statusBarStyle = bars, navigationBarStyle = bars)
            }
            FlexTheme(dark = dark) {
                Surface {
                    val nav = rememberNavController()
                    val start = if (container.prefs.serverUrl != null && container.prefs.token != null) {
                        "timeline"
                    } else {
                        "login"
                    }
                    val signedOut by container.signedOut.collectAsState()
                    LaunchedEffect(signedOut) {
                        if (signedOut) {
                            container.signedOut.value = false
                            nav.navigate("login") { popUpTo(0) }
                        }
                    }
                    NavHost(navController = nav, startDestination = start) {
                        composable("login") {
                            LoginScreen(container) { nav.navigate("timeline") { popUpTo(0) } }
                        }
                        composable("timeline") {
                            TimelineScreen(
                                container,
                                onCapture = { nav.navigate("capture") },
                                onImport = { nav.navigate("import") },
                                onRetake = { entry, slots, imported ->
                                    nav.navigate("${if (imported) "import" else "capture"}?entry=$entry&slots=${slots.joinToString(",")}")
                                },
                                onCompare = { nav.navigate("compare") },
                                onShare = { slot, label, photo ->
                                    nav.navigate("share?slot=$slot&label=${android.net.Uri.encode(label ?: "")}&photo=$photo")
                                },
                                onSettings = { nav.navigate("settings") },
                                onSignedOut = { nav.navigate("login") { popUpTo(0) } },
                            )
                        }
                        composable("compare") {
                            CompareScreen(container, onBack = { nav.popBackStack() })
                        }
                        composable(
                            "share?slot={slot}&label={label}&photo={photo}",
                            arguments = listOf(
                                navArgument("slot") { defaultValue = "front" },
                                navArgument("label") { defaultValue = "" },
                                navArgument("photo") {
                                    type = NavType.IntType
                                    defaultValue = 0
                                },
                            ),
                        ) { entry ->
                            val args = entry.arguments
                            ShareScreen(
                                container,
                                slot = args?.getString("slot") ?: "front",
                                label = args?.getString("label")?.ifEmpty { null },
                                photoId = args?.getInt("photo") ?: 0,
                                onBack = { nav.popBackStack() },
                            )
                        }
                        // With an entry: retake some photos of that session instead of a new one.
                        composable(
                            "capture?entry={entry}&slots={slots}",
                            arguments = listOf(
                                navArgument("entry") {
                                    type = NavType.IntType
                                    defaultValue = 0
                                },
                                navArgument("slots") { defaultValue = "" },
                            ),
                        ) { entry ->
                            val args = entry.arguments
                            CaptureScreen(
                                container,
                                retakeOf = args?.getInt("entry")?.takeIf { it > 0 },
                                only = args?.getString("slots").orEmpty().split(",").filter { it.isNotEmpty() },
                                onImport = { nav.navigate("import") { popUpTo("timeline") } },
                                onDone = { nav.popBackStack() },
                            )
                        }
                        // Photos already in the gallery; with an entry, replace some of its photos.
                        composable(
                            "import?entry={entry}&slots={slots}",
                            arguments = listOf(
                                navArgument("entry") {
                                    type = NavType.IntType
                                    defaultValue = 0
                                },
                                navArgument("slots") { defaultValue = "" },
                            ),
                        ) { entry ->
                            val args = entry.arguments
                            ImportScreen(
                                container,
                                replaceIn = args?.getInt("entry")?.takeIf { it > 0 },
                                only = args?.getString("slots").orEmpty().split(",").filter { it.isNotEmpty() },
                                onDone = { nav.popBackStack() },
                            )
                        }
                        composable("settings") {
                            SettingsScreen(
                                container,
                                onBack = { nav.popBackStack() },
                                onSignedOut = { nav.navigate("login") { popUpTo(0) } },
                            )
                        }
                    }
                }
            }
        }
    }
}
