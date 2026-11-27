package net.hydra.assistant.ui

import android.Manifest
import android.content.pm.PackageManager
import android.util.Log
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.MicOff
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.withTimeoutOrNull
import net.hydra.assistant.voice.SpeechPlayer
import net.hydra.assistant.voice.SpeechRecorder
import net.hydra.assistant.vm.AppViewModel
import kotlin.math.max

enum class VoicePhase { LISTENING, RECORDING, TRANSCRIBING, THINKING, SPEAKING, MUTED, ERROR }

private const val TAG = "HYDRA_VOICE"

@Composable
fun VoiceModeScreen(vm: AppViewModel, onClose: () -> Unit) {
    val context = LocalContext.current
    val recorder = remember { SpeechRecorder(context) }
    val speaker = remember { SpeechPlayer(context) }

    var phase by remember { mutableStateOf(VoicePhase.LISTENING) }
    var level by remember { mutableStateOf(0) }
    var heard by remember { mutableStateOf("") }
    var answer by remember { mutableStateOf("") }
    var notice by remember { mutableStateOf<String?>(null) }
    var muted by remember { mutableStateOf(false) }
    var session by remember { mutableStateOf(0) }
    var speechReady by remember { mutableStateOf(false) }

    val micPermission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted -> if (!granted) { notice = "Brak dostępu do mikrofonu."; phase = VoicePhase.ERROR } }

    DisposableEffect(Unit) {
        speaker.init { speechReady = it }
        speaker.configure(vm.profileLanguage, vm.voiceSpeed, vm.voicePitch, vm.ttsVoice)
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED) {
            micPermission.launch(Manifest.permission.RECORD_AUDIO)
        }
        onDispose {
            recorder.release()
            speaker.shutdown()
        }
    }

    LaunchedEffect(session, muted, vm.vadSilenceMs) {
        if (muted) { phase = VoicePhase.MUTED; return@LaunchedEffect }
        while (true) {
            try {
                // ---------------- LISTEN
                phase = VoicePhase.LISTENING
                notice = null
                runCatching { speaker.stopAll() }
                delay(250)
                if (recorder.start() == null) {
                    notice = "Mikrofon jest zajęty. Spróbuję ponownie."
                    phase = VoicePhase.ERROR
                    delay(1200)
                    continue
                }
                phase = VoicePhase.RECORDING

                // Adaptive noise floor from the first 400 ms, so a fan or a TV
                // does not count as speech. Pre-roll is inherent: we record
                // before the detector decides anything.
                val calibration = mutableListOf<Int>()
                var noiseFloor = -1
                var peak = 0
                var quietFor = 0L
                val started = System.currentTimeMillis()
                while (true) {
                    delay(80)
                    val amp = recorder.amplitude()
                    level = amp
                    val elapsed = System.currentTimeMillis() - started
                    if (elapsed < 420) {
                        calibration.add(amp)
                        if (calibration.size == 5) {
                            noiseFloor = calibration.sorted()[calibration.size / 2]
                        }
                    }
                    val floor = if (noiseFloor >= 0) noiseFloor else 4
                    val threshold = max(7, (floor * 2.5f).toInt())
                    if (amp > peak) peak = amp
                    if (amp > threshold) quietFor = 0 else if (elapsed > 1200) quietFor += 80
                    if (quietFor >= vm.vadSilenceMs || elapsed > 20000) break
                }
                level = 0
                val file = recorder.stop() ?: break
                val spokenEnough = peak >= max(9, (if (noiseFloor >= 0) noiseFloor else 4) * 2)
                if (!spokenEnough) {
                    file.delete()
                    notice = "Nie słyszę Cię — sprawdź mikrofon i spróbuj jeszcze raz."
                    phase = VoicePhase.ERROR
                    delay(1000)
                    continue
                }

                // ---------------- TRANSCRIBE
                phase = VoicePhase.TRANSCRIBING
                val tStt = System.currentTimeMillis()
                val text = try {
                    val bytes = file.readBytes()
                    vm.api.transcribe(bytes, "audio/mp4", vm.profileLanguage).text.trim()
                } catch (e: Exception) {
                    notice = e.message ?: "Nie udało się rozpoznać mowy."
                    ""
                } finally {
                    file.delete()
                }
                if (text.isBlank()) {
                    phase = VoicePhase.ERROR
                    delay(1200)
                    continue
                }
                heard = text
                Log.i(TAG, "stt_ms=${System.currentTimeMillis() - tStt} chars=${text.length}")

                // ---------------- THINK + stream speech sentence by sentence
                phase = VoicePhase.THINKING
                val tSend = System.currentTimeMillis()
                vm.send(text, voice = true)
                var spoken = 0
                var firstTokenAt = 0L
                var spokenFirstAt = 0L
                var draftSeen = ""
                while (vm.streaming) {
                    val draft = vm.draftAssistant
                    if (draft.isNotEmpty() && firstTokenAt == 0L) {
                        firstTokenAt = System.currentTimeMillis()
                        Log.i(TAG, "ttft_ms=${firstTokenAt - tSend}")
                    }
                    draftSeen = draft
                    val cut = sentenceBoundary(draft, spoken)
                    if (cut > spoken && speechReady) {
                        val chunk = draft.substring(spoken, cut)
                        if (chunk.isNotBlank()) {
                            speaker.speakQueued(chunk)
                            if (spokenFirstAt == 0L) {
                                spokenFirstAt = System.currentTimeMillis()
                                Log.i(TAG, "tts_first_ms=${spokenFirstAt - tSend}")
                            }
                        }
                        spoken = cut
                    }
                    delay(120)
                }
                val reply = vm.current?.messages?.lastOrNull { it.role == "assistant" }?.content.orEmpty()
                answer = reply
                if (speechReady) {
                    val tail = when {
                        reply.isEmpty() -> ""
                        reply.startsWith(draftSeen) -> reply.substring(draftSeen.length)
                        spoken == 0 -> reply
                        else -> ""      // never repeat what was already spoken
                    }
                    if (tail.isNotBlank()) {
                        speaker.speakQueued(tail)
                        if (spokenFirstAt == 0L) {
                            spokenFirstAt = System.currentTimeMillis()
                            Log.i(TAG, "tts_first_ms=${spokenFirstAt - tSend}")
                        }
                    }
                    phase = VoicePhase.SPEAKING
                    val deadline = System.currentTimeMillis() + 60_000
                    while (speaker.isSpeaking() && System.currentTimeMillis() < deadline) delay(150)
                }
                Log.i(TAG, "turn_ms=${System.currentTimeMillis() - tSend} spoken_chars=$spoken")
                delay(200)
            } catch (cancel: kotlinx.coroutines.CancellationException) {
                throw cancel
            } catch (e: Throwable) {
                notice = e.message ?: e::class.java.simpleName
                phase = VoicePhase.ERROR
                runCatching { recorder.release() }
                runCatching { speaker.stopAll() }
                delay(1200)
            }
        }
    }

    Column(
        Modifier.fillMaxSize().padding(horizontal = 24.dp),
    ) {
        Row(
            Modifier.fillMaxWidth().padding(top = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            IconButton(onClick = { session++; onClose() }) {
                Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Zakończ", tint = Obsidian.Text)
            }
            Text("Tryb głosowy", style = MaterialTheme.typography.titleMedium, color = Obsidian.Text)
            Box(Modifier.size(48.dp))
        }

        Box(Modifier.weight(1f), contentAlignment = Alignment.Center) {
            Column(
                Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                VoiceOrb(phase = phase, level = level)
                Spacer(Modifier.height(24.dp))
                Text(
                    phaseLabel(phase),
                    style = MaterialTheme.typography.titleMedium,
                    color = Obsidian.Text,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth(),
                )
                Spacer(Modifier.height(14.dp))
                if (heard.isNotBlank()) {
                    Text(
                        "„$heard”",
                        modifier = Modifier.fillMaxWidth(),
                        style = MaterialTheme.typography.bodyLarge,
                        color = Obsidian.Text,
                        textAlign = TextAlign.Center,
                    )
                    Spacer(Modifier.height(10.dp))
                }
                if (answer.isNotBlank()) {
                    Text(
                        answer.take(320),
                        modifier = Modifier.fillMaxWidth(),
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                        textAlign = TextAlign.Center,
                    )
                }
                notice?.let {
                    Spacer(Modifier.height(10.dp))
                    Text(
                        it,
                        modifier = Modifier.fillMaxWidth(),
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Danger,
                        textAlign = TextAlign.Center,
                    )
                }
            }
        }

        Row(
            Modifier.fillMaxWidth().padding(bottom = 28.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            CircleAction(
                icon = if (muted) Icons.Outlined.MicOff else Icons.Outlined.Mic,
                label = if (muted) "Włącz mikrofon" else "Wycisz",
            ) { muted = !muted }

            CircleAction(icon = Icons.Outlined.Close, label = "Przerwij") {
                speaker.stopAll()
                vm.stopStreaming()
                recorder.release()
                session++
            }

            CircleAction(
                icon = Icons.AutoMirrored.Outlined.ArrowBack,
                label = "Zakończ",
                danger = true,
            ) {
                speaker.stopAll()
                vm.stopStreaming()
                recorder.release()
                onClose()
            }
        }
    }
}

@Composable
private fun CircleAction(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    label: String,
    danger: Boolean = false,
    onClick: () -> Unit,
) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Box(
            Modifier
                .size(56.dp)
                .clip(CircleShape)
                .background(Obsidian.SurfaceHigh)
                .clickable { onClick() },
            contentAlignment = Alignment.Center,
        ) {
            Icon(icon, contentDescription = label, tint = if (danger) Obsidian.Danger else Obsidian.Text)
        }
        Spacer(Modifier.height(6.dp))
        Text(label, style = MaterialTheme.typography.labelSmall, color = Obsidian.Dim)
    }
}

@Composable
private fun VoiceOrb(phase: VoicePhase, level: Int) {
    val active = phase == VoicePhase.RECORDING || phase == VoicePhase.SPEAKING
    val thinking = phase == VoicePhase.THINKING || phase == VoicePhase.TRANSCRIBING
    val pulse = if (active) level / 100f else 0f
    Canvas(Modifier.size(200.dp)) {
        val center = Offset(size.width / 2, size.height / 2)
        val base = size.minDimension / 2 * 0.55f
        drawCircle(color = Obsidian.Border, radius = base * 1.35f, style = Stroke(1.2f))
        drawCircle(
            color = if (active) Obsidian.Text else Obsidian.Dim,
            radius = base * (1f + pulse * 0.45f),
            style = Stroke(if (thinking) 1.2f else 2f),
        )
        drawCircle(color = Obsidian.Text, radius = base * 0.18f)
    }
}

private fun phaseLabel(phase: VoicePhase): String = when (phase) {
    VoicePhase.LISTENING -> "Słucham…"
    VoicePhase.RECORDING -> "Mówię"
    VoicePhase.TRANSCRIBING -> "Rozpoznaję mowę"
    VoicePhase.THINKING -> "Myślę"
    VoicePhase.SPEAKING -> "Odpowiadam"
    VoicePhase.MUTED -> "Mikrofon wyciszony"
    VoicePhase.ERROR -> "Spróbuj jeszcze raz"
}

/** Last sentence terminator in `text` after `from`, or `from` when none is ready. */
private fun sentenceBoundary(text: String, from: Int): Int {
    if (text.length - from < 25) return from
    var index = from
    while (index < text.length) {
        val ch = text[index]
        if (ch == '.' || ch == '!' || ch == '?' || ch == '…' || ch == '\n') {
            val next = text.getOrNull(index + 1)
            if (next == null || next == ' ' || next == '\n') {
                val end = index + 1
                if (end - from >= 25) return end
            }
        }
        index++
    }
    return from
}
