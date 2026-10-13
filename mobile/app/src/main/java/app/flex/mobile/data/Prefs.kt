package app.flex.mobile.data

import android.content.Context

/** Server address and session token. Private app storage, excluded from backups. */
class Prefs(context: Context) {
    private val prefs = context.getSharedPreferences("flex", Context.MODE_PRIVATE)

    var serverUrl: String?
        get() = prefs.getString(KEY_SERVER, null)
        set(value) = prefs.edit().putString(KEY_SERVER, value?.trimEnd('/')).apply()

    var token: String?
        get() = prefs.getString(KEY_TOKEN, null)
        set(value) = prefs.edit().putString(KEY_TOKEN, value).apply()

    companion object {
        private const val KEY_SERVER = "server_url"
        private const val KEY_TOKEN = "token"

        /** Plain HTTP is acceptable inside the tailnet (WireGuard encrypts it) and on the home
         * network, which Tailscale subnet routes also reach from outside. */
        fun isSafeUrl(url: String): Boolean {
            val lower = url.lowercase()
            if (lower.startsWith("https://")) return true
            val host = lower.removePrefix("http://").substringBefore('/').substringBefore(':')
            if (host.endsWith(".ts.net")) return true
            val p = host.split('.').mapNotNull { it.toIntOrNull() }
            if (p.size != 4) return false
            return (p[0] == 100 && p[1] in 64..127) || // Tailscale
                p[0] == 10 || (p[0] == 192 && p[1] == 168) || (p[0] == 172 && p[1] in 16..31) // private
        }
    }
}
