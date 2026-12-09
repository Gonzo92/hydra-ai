package net.hydra.assistant

import net.hydra.assistant.voice.SpeechPlayer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Regression guard for the 0.1.5 crash: an invalid regex killed the process. */
class SpeechCleanTest {

    @Test
    fun `tool json is removed and never throws`() {
        val raw = "Gotowe. {\"tool\": \"create_task\", \"arguments\": {\"x\": 1}} Dalej."
        val clean = SpeechPlayer.cleanForSpeech(raw)
        assertFalse(clean.contains("arguments"))
        assertTrue(clean.contains("Gotowe"))
    }

    @Test
    fun `metadata dumps are dropped`() {
        val raw = "Oto odpowiedz.\nmetadata:\n- provider: unspecified\n- model: unspecified"
        val clean = SpeechPlayer.cleanForSpeech(raw)
        assertFalse(clean.lowercase().contains("unspecified"))
    }

    @Test
    fun `markdown markers are flattened`() {
        val raw = "## Naglowek\n**wazne** i `kod` oraz [link](https://x.y)"
        val clean = SpeechPlayer.cleanForSpeech(raw)
        assertFalse(clean.contains("**"))
        assertFalse(clean.contains("#"))
        assertFalse(clean.contains("`"))
    }

    @Test
    fun `plain polish text is untouched`() {
        val raw = "Najbliższy pociąg jest o 12:30 z peronu 2."
        assertEquals(raw, SpeechPlayer.cleanForSpeech(raw))
    }

    @Test
    fun `empty and whitespace only are safe`() {
        assertEquals("", SpeechPlayer.cleanForSpeech(""))
        assertEquals("", SpeechPlayer.cleanForSpeech("   \n  "))
    }
}
