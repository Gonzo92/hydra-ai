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
    private var rate = 1.0f
    private var language = "pl"
    private var onDone: (() -> Unit)? = null
    private val audioManager = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
    private var focusRequest: AudioFocusRequest? = null

    fun init(onReady: (Boolean) -> Unit = {}) {
        if (tts != null) return
        tts = TextToSpeech(context) { status ->
            ready = status == TextToSpeech.SUCCESS
            if (ready) {
                tts?.setSpeechRate(rate)
                tts?.setLanguage(localeFor(language))
                tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) {}
                    override fun onDone(utteranceId: String?) {
                        abandonFocus()
                        onDone?.invoke()
                    }
                    override fun onError(utteranceId: String?) {
                        abandonFocus()
                        onDone?.invoke()
                    }
                })
            }
            onReady(ready)
        }
    }

    fun configure(languageCode: String, speed: Float) {
        language = if (languageCode.lowercase().startsWith("en")) "en" else "pl"
        rate = speed.coerceIn(0.5f, 2.0f)
        if (ready) {
            tts?.setSpeechRate(rate)
            tts?.setLanguage(localeFor(language))
        }
    }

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
        requestFocus()
        tts?.speak(clean, TextToSpeech.QUEUE_FLUSH, null, "hydra-${System.currentTimeMillis()}")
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
        /** Never read metadata, tool payloads or markup aloud. */
        fun cleanForSpeech(text: String): String = text
            .replace(Regex("```[\\s\\S]*?```"), " ")
            .replace(Regex("\\{[^{}]*\"(tool|arguments|ok)\"[^{}]*}"), " ")
            .replace(Regex("[`*_#>]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()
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

    fun start(): File {
        val target = File.createTempFile("hydra-voice-", ".m4a", context.cacheDir)
        val rec = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S)
            MediaRecorder(context) else @Suppress("DEPRECATION") MediaRecorder()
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
        return target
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
        val rec = recorder ?: return null
        recorder = null
        try {
            rec.stop()
        } catch (_: Exception) {
            // too short to contain a frame
        }
        try {
            rec.release()
        } catch (_: Exception) {
        }
        startedAt = 0
        return file
    }

    fun cancel() {
        stop()
        file?.delete()
        file = null
    }
}
