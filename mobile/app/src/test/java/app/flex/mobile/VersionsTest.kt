package app.flex.mobile

import app.flex.mobile.data.compareVersions
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class VersionsTest {
    @Test
    fun comparesNumbersNotText() {
        assertTrue(compareVersions("0.9.9", "0.9.10")!! < 0)
        assertTrue(compareVersions("1.0.0", "0.9.10")!! > 0)
        assertEquals(0, compareVersions("0.9.7", "0.9.7"))
    }

    @Test
    fun anythingElseIsNotAnUpdate() {
        for (odd in listOf("", "dev", "0.9", "0.9.7-rc1", "1.2.3.4")) assertNull(compareVersions("0.9.7", odd))
    }
}
