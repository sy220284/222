package cn.alphastock.mobile

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CredentialStoreTest {
    @Test fun encryptedRoundTripAndDelete() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val store = ApiCredentialStore(context)
        store.clear()
        try {
            assertFalse(store.hasCredential())
            val fixture = "fixture-key-not-real"
            store.save(fixture)
            assertTrue(store.hasCredential())
            assertEquals(fixture, ApiCredentialStore(context).load())
            val ciphertext = context.getSharedPreferences("cloud_credentials", 0).getString("deepseek", null)!!
            assertFalse(ciphertext.contains(fixture))
            store.save(fixture)
            val second = context.getSharedPreferences("cloud_credentials", 0).getString("deepseek", null)!!
            assertNotEquals(ciphertext, second)
        } finally { store.clear() }
        assertNull(store.load())
    }
}
