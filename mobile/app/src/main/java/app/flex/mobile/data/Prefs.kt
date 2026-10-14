package app.flex.mobile.data

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Server address, session token and app options, in private app storage (excluded from
 * backups and device transfers, see res/xml/data_extraction_rules.xml). The token is
 * encrypted with a key that never leaves the Android Keystore.
 */
class Prefs(context: Context) {
    private val prefs = context.getSharedPreferences("flex", Context.MODE_PRIVATE)

    var serverUrl: String?
        get() = prefs.getString(KEY_SERVER, null)
        set(value) = prefs.edit().putString(KEY_SERVER, value?.trimEnd('/')).apply()

    var token: String?
        get() = prefs.getString(KEY_TOKEN, null)?.let { runCatching { decrypt(it) }.getOrNull() }
        set(value) = prefs.edit().putString(KEY_TOKEN, value?.let { encrypt(it) }).apply()

    /** Copy every shot to Pictures/Flex/<date>/ before uploading it (on by default). */
    var galleryCopy: Boolean
        get() = prefs.getBoolean(KEY_GALLERY, true)
        set(value) = prefs.edit().putBoolean(KEY_GALLERY, value).apply()

    /** "system", "light" or "dark", like the web app's theme choice. */
    var theme: String
        get() = prefs.getString(KEY_THEME, "system") ?: "system"
        set(value) = prefs.edit().putString(KEY_THEME, value).apply()

    /** Even colours in the viewer (display only), remembered like the web app's toggle. */
    var evenColours: Boolean
        get() = prefs.getBoolean(KEY_EVEN_COLOURS, false)
        set(value) = prefs.edit().putBoolean(KEY_EVEN_COLOURS, value).apply()

    private fun key(): SecretKey {
        val store = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        (store.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE)
        generator.init(
            KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build(),
        )
        return generator.generateKey()
    }

    private fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION).apply { init(Cipher.ENCRYPT_MODE, key()) }
        val data = cipher.iv + cipher.doFinal(plain.toByteArray())
        return Base64.encodeToString(data, Base64.NO_WRAP)
    }

    private fun decrypt(stored: String): String {
        val data = Base64.decode(stored, Base64.NO_WRAP)
        val cipher = Cipher.getInstance(TRANSFORMATION).apply {
            init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, data, 0, IV_SIZE))
        }
        return String(cipher.doFinal(data, IV_SIZE, data.size - IV_SIZE))
    }

    companion object {
        private const val KEY_SERVER = "server_url"
        private const val KEY_TOKEN = "token_v2"
        private const val KEY_GALLERY = "gallery_copy"
        private const val KEY_THEME = "theme"
        private const val KEY_EVEN_COLOURS = "even_colours"
        private const val KEYSTORE = "AndroidKeyStore"
        private const val KEY_ALIAS = "flex-token"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val IV_SIZE = 12

        /** HTTPS, or a Tailscale address: encrypted whatever the network. */
        fun isEncrypted(url: String): Boolean {
            val lower = url.lowercase()
            if (lower.startsWith("https://")) return true
            val host = lower.removePrefix("http://").substringBefore('/').substringBefore(':')
            if (host.endsWith(".ts.net")) return true
            val p = host.split('.').mapNotNull { it.toIntOrNull() }
            return p.size == 4 && p[0] == 100 && p[1] in 64..127
        }

        /** Plain HTTP to a home-network address: fine at home or through Tailscale, not on
         * someone else's network that happens to use the same address range. */
        fun isPrivateHttp(url: String): Boolean {
            if (isEncrypted(url)) return false
            val host = url.lowercase().removePrefix("http://").substringBefore('/').substringBefore(':')
            val p = host.split('.').mapNotNull { it.toIntOrNull() }
            if (p.size != 4) return false
            return p[0] == 10 || (p[0] == 192 && p[1] == 168) || (p[0] == 172 && p[1] in 16..31)
        }

        /** Tailscale (or any VPN) is on: a home address is reached through the tunnel. */
        fun vpnActive(context: Context): Boolean {
            val manager = context.getSystemService(ConnectivityManager::class.java)
            val caps = manager.getNetworkCapabilities(manager.activeNetwork) ?: return false
            return caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
        }

        /**
         * Background work (Health Connect sync, reminders) sends the token without anyone
         * looking: only over an encrypted address, or a home address while the VPN is on.
         */
        fun backgroundAllowed(context: Context, url: String): Boolean =
            isEncrypted(url) || (isPrivateHttp(url) && vpnActive(context))
    }
}
