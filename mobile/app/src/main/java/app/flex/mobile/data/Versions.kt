package app.flex.mobile.data

/** Where the signed APK of every version is. Only ever opened in the browser, on a tap. */
const val RELEASES_URL = "https://github.com/mpaugam/Flex/releases"

/**
 * Compares two release numbers ("0.9.10" is after "0.9.9"): negative when [a] is older, 0 when
 * equal, positive when newer. Null when either is not a plain x.y.z, so that a custom build
 * never triggers an update notice.
 */
fun compareVersions(a: String, b: String): Int? {
    val x = parseVersion(a) ?: return null
    val y = parseVersion(b) ?: return null
    return x.zip(y).map { (p, q) -> p.compareTo(q) }.firstOrNull { it != 0 } ?: 0
}

private fun parseVersion(version: String): List<Int>? =
    version.split('.').map { it.toIntOrNull() ?: return null }.takeIf { it.size == 3 }
