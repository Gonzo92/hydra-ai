package net.hydra.assistant.voice

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.media.MediaRecorder
import android.os.Build
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.io.File
import java.util.Locale
import kotlin.math.abs

/**
 * On-device speech output. The server never synthesises audio: this runs on the
 * phone, prefers an installed offline voice and asks for audio focus so music
 * ducks instead of fighting with us.
 */
class SpeechPlayer(private val context: Context) {

    private var tts: TextToSpeech? = null
    private var ready = false
    private var pending = 0
    private var rate = 1.0f
    private var pitch = 1.0f
    private var voiceName: String? = null
    private var language = "pl"
    private var onDone: (() -> Unit)? = null
    private val audioManager = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
    private var focusRequest: AudioFocusRequest? = null

    fun init(onReady: (Boolean) -> Unit = {}) {
        if (tts != null) return
        var engine: TextToSpeech? = null
        engine = TextToSpeech(context) { status ->
            // Some vendors call this synchronously, before the constructor
            // returns, so `tts` can still be null here. Configure via `engine`.
            ready = status == TextToSpeech.SUCCESS
            if (ready) {
                engine?.setSpeechRate(rate)
                runCatching { engine?.setLanguage(localeFor(language)) }
                engine?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) {}
                    override fun onDone(utteranceId: String?) {
                        pending = (pending - 1).coerceAtLeast(0)
                        if (pending == 0) abandonFocus()
                        onDone?.invoke()
                    }
                    override fun onError(utteranceId: String?) {
                        pending = (pending - 1).coerceAtLeast(0)
                        if (pending == 0) abandonFocus()
                        onDone?.invoke()
                    }
                })
            }
            onReady(ready)
        }
        tts = engine
    }

    fun configure(languageCode: String, speed: Float, pitchValue: Float = 1.0f,
                  preferredVoice: String? = null) {
        language = if (languageCode.lowercase().startsWith("en")) "en" else "pl"
        rate = speed.coerceIn(0.5f, 2.0f)
        pitch = pitchValue.coerceIn(0.5f, 2.0f)
        voiceName = preferredVoice
        if (ready) {
            runCatching {
                tts?.setSpeechRate(rate)
                tts?.setPitch(pitch)
                tts?.setLanguage(localeFor(language))
                preferredVoice?.let { name ->
                    tts?.voices?.firstOrNull { it.name == name }?.let { tts?.voice = it }
                }
            }
        }
    }

    /** Installed voices for the current language. Never invents entries. */
    fun voices(): List<Pair<String, String>> = runCatching {
        val wanted = localeFor(language).language
        (tts?.voices ?: emptySet())
            .filter { it.locale.language == wanted && !it.isNetworkConnectionRequired }
            .map { it.name to (it.name.substringAfterLast('/').ifBlank { it.name }) }
            .distinctBy { it.first }
            .sortedBy { it.second }
    }.getOrDefault(emptyList())

    fun speakQueued(text: String) {
        if (!ready) return
        val clean = cleanForSpeech(text)
        if (clean.isBlank()) return
        pending += 1
        runCatching { tts?.speak(clean, TextToSpeech.QUEUE_ADD, null, "q-${System.nanoTime()}") }
    }

    /** Stops playback and drops everything still queued. */
    fun stopAll() {
        onDone = null
        pending = 0
        runCatching { tts?.stop() }
        abandonFocus()
    }

    /** True while something is queued or being spoken. */
    fun isSpeaking(): Boolean = runCatching {
        pending > 0 || (tts?.isSpeaking == true)
    }.getOrDefault(false)

    fun available(): Boolean = ready

    /** Reads text aloud. Metadata and tool payloads must already be stripped. */
    fun speak(text: String, done: (() -> Unit)? = null) {
        if (!ready) {
            done?.invoke()
            return
        }
        val clean = cleanForSpeech(text)
        if (clean.isBlank()) {
            done?.invoke()
            return
        }
        onDone = done
        pending = 1
        runCatching {
            requestFocus()
            val result = tts?.speak(clean, TextToSpeech.QUEUE_FLUSH, null,
                                     "hydra-${System.currentTimeMillis()}")
            if (result != TextToSpeech.SUCCESS) {
                abandonFocus()
                onDone = null
                done?.invoke()
            }
        }.onFailure {
            abandonFocus()
            onDone = null
            done?.invoke()
        }
    }

    fun stop() {
        onDone = null
        tts?.stop()
        abandonFocus()
    }

    fun shutdown() {
        stop()
        tts?.shutdown()
        tts = null
        ready = false
    }

    private fun localeFor(code: String): Locale =
        if (code == "en") Locale.UK else Locale("pl", "PL")

    private fun requestFocus() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                .setAudioAttributes(
                    AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ASSISTANT)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .build()
                )
                .build()
            focusRequest = request
            audioManager.requestAudioFocus(request)
        } else {
            @Suppress("DEPRECATION")
            audioManager.requestAudioFocus(
                null, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN_TRANSIENT
            )
        }
    }

    private fun abandonFocus() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            focusRequest?.let { audioManager.abandonAudioFocusRequest(it) }
            focusRequest = null
        } else {
            @Suppress("DEPRECATION")
            audioManager.abandonAudioFocus(null)
        }
    }

    companion object {
        // Android's ICU engine rejects an unmatched closing brace, which is what
        // crashed 0.1.5 right after speech recognition. Patterns are compiled
        // once and every brace is escaped.
        private val CODE_FENCE = Regex("```[\\s\\S]*?```")
        private val MARKUP = Regex("[`*_#>]")
        private val SPACES = Regex("\\s+")
        private val METADATA_LINE = Regex(
            "(?i)^\\s*(?:metadata|provider|model|alias|routing|zero_cost|tokens?)\\s*:.*$")
        private val BULLET = Regex("(?m)^\\s*[-*•]\\s+")

        /** True for a JSON object that is really an internal tool envelope. */
        private fun isToolJson(block: String): Boolean {
            val lower = block.lowercase()
            return lower.contains("\"tool\"") || lower.contains("\"arguments\"") ||
                lower.contains("\"tool_calls\"") || lower.contains("\"ok\"") ||
                lower.contains("\"provider\"") || lower.contains("\"model\"")
        }

        /** Removes balanced `{...}` blocks that carry internal data (nesting-safe). */
        private fun stripJsonBlocks(text: String): String {
            val out = StringBuilder()
            var i = 0
            while (i < text.length) {
                if (text[i] != '{') {
                    out.append(text[i]); i++; continue
                }
                var depth = 0
                var j = i
                while (j < text.length) {
                    if (text[j] == '{') depth++
                    if (text[j] == '}') { depth--; if (depth == 0) { j++; break } }
                    j++
                }
                val block = text.substring(i, minOf(j, text.length))
                if (depth == 0 && isToolJson(block)) out.append(' ') else out.append(block)
                i = j
            }
            return out.toString()
        }

        /** Never read metadata, tool payloads or markup aloud. */
        fun cleanForSpeech(text: String): String {
            if (text.isBlank()) return ""
            var out = CODE_FENCE.replace(text, " ")
            out = stripJsonBlocks(out)
            out = BULLET.replace(out, "")
            out = out.lines().filterNot { METADATA_LINE.matches(it) }.joinToString("\n")
            out = MARKUP.replace(out, " ")
            out = SPACES.replace(out, " ")
            return out.trim()
        }
    }
}

/**
 * Single-shot recorder with a cheap amplitude meter. Used by the composer and by
 * Voice Mode; the file is deleted as soon as it has been transcribed.
 */
class SpeechRecorder(private val context: Context) {

    private var recorder: MediaRecorder? = null
    private var file: File? = null
    private var startedAt = 0L

    var lastAmplitude: Int = 0
        private set

    /**
     * Starts recording. Returns null instead of throwing: the microphone is a
     * shared device and `start()` can legitimately fail (busy, permission
     * revoked, TTS still holding the audio path). An exception here used to
     * escape into a Compose coroutine and kill the process.
     */
    fun start(): File? {
        release()
        val target = try {
            File.createTempFile("hydra-voice-", ".m4a", context.cacheDir)
        } catch (e: Exception) {
            return null
        }
        val rec = try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S)
                MediaRecorder(context) else @Suppress("DEPRECATION") MediaRecorder()
        } catch (e: Exception) {
            return null
        }
        return try {
            rec.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
            rec.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            rec.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            rec.setAudioSamplingRate(16000)
            rec.setAudioChannels(1)
            rec.setAudioEncodingBitRate(64000)
            rec.setOutputFile(target.absolutePath)
            rec.prepare()
            rec.start()
            recorder = rec
            file = target
            startedAt = System.currentTimeMillis()
            target
        } catch (e: Exception) {
            runCatching { rec.release() }
            target.delete()
            null
        }
    }

    /** 0..100, used by the UI ring and the silence detector. */
    fun amplitude(): Int {
        val rec = recorder ?: return 0
        val value = try {
            rec.maxAmplitude
        } catch (_: Exception) {
            0
        }
        lastAmplitude = (abs(value) / 32767f * 100f).toInt().coerceIn(0, 100)
        return lastAmplitude
    }

    fun elapsedMs(): Long = if (startedAt == 0L) 0 else System.currentTimeMillis() - startedAt

    fun stop(): File? {
        val rec = recorder
        recorder = null
        startedAt = 0
        if (rec != null) {
            runCatching { rec.stop() }
            runCatching { rec.release() }
        }
        val result = file
        file = null
        return result
    }

    fun cancel() {
        val leftover = stop()
        runCatching { leftover?.delete() }
    }

    /** Releases without producing a file (used when leaving the screen). */
    fun release() {
        val rec = recorder
        recorder = null
        startedAt = 0
        if (rec != null) {
            runCatching { rec.stop() }
            runCatching { rec.release() }
        }
        runCatching { file?.delete() }
        file = null
    }
}
