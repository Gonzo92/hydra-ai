package net.hydra.assistant.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Small encrypted key/value store backed by a hardware-backed AES key in the
 * Android Keystore. The device credential cookie lives here, never in plain
 * SharedPreferences.
 */
class SecureStore(context: Context) {

    private val file = File(context.filesDir, "hydra.secure")
    private val values = linkedMapOf<String, String>()

    init {
        load()
    }

    fun get(key: String): String? = values[key]

    fun put(key: String, value: String) {
        values[key] = value
        save()
    }

    fun remove(key: String) {
        if (values.remove(key) != null) save()
    }

    fun clear() {
        values.clear()
        if (file.exists()) file.delete()
    }

    private fun load() {
        if (!file.exists()) return
        try {
            val raw = Base64.decode(file.readText(), Base64.NO_WRAP)
            val iv = raw.copyOfRange(0, 12)
            val data = raw.copyOfRange(12, raw.size)
            val cipher = Cipher.getInstance(TRANSFORM)
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
            val plain = cipher.doFinal(data).decodeToString()
            plain.lineSequence().forEach { line ->
                val i = line.indexOf('=')
                if (i > 0) values[line.substring(0, i)] = line.substring(i + 1)
            }
        } catch (_: Exception) {
            // A rotated or invalidated key must not brick the app: start clean.
            values.clear()
            if (file.exists()) file.delete()
        }
    }

    private fun save() {
        try {
            val plain = values.entries.joinToString("\n") { "${it.key}=${it.value}" }
            val cipher = Cipher.getInstance(TRANSFORM)
            cipher.init(Cipher.ENCRYPT_MODE, key())
            val out = cipher.iv + cipher.doFinal(plain.encodeToByteArray())
            file.writeText(Base64.encodeToString(out, Base64.NO_WRAP))
        } catch (_: Exception) {
            // Storage failures must not crash the UI thread.
        }
    }

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        return generator.generateKey()
    }

    private companion object {
        const val ALIAS = "hydra.secure.store"
        const val TRANSFORM = "AES/GCM/NoPadding"
    }
}
