package net.hydra.assistant.ui

import android.Manifest
import android.content.pm.PackageManager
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
import kotlinx.coroutines.suspendCancellableCoroutine
import net.hydra.assistant.voice.SpeechPlayer
import net.hydra.assistant.voice.SpeechRecorder
import net.hydra.assistant.vm.AppViewModel
import kotlin.coroutines.resume

enum class VoicePhase { LISTENING, RECORDING, TRANSCRIBING, THINKING, SPEAKING, MUTED, ERROR }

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
        speaker.configure(vm.profileLanguage, 1.0f)
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED) {
            micPermission.launch(Manifest.permission.RECORD_AUDIO)
        }
        onDispose {
            recorder.cancel()
            speaker.shutdown()
        }
    }

    // Turn loop: listen -> transcribe -> send -> speak -> listen. Strictly
    // sequential, so the microphone never picks up our own speaker.
    LaunchedEffect(session, muted) {
        if (muted) {
            phase = VoicePhase.MUTED
            return@LaunchedEffect
        }
        while (true) {
          try {
            if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                != PackageManager.PERMISSION_GRANTED) {
                delay(300); continue
            }
            phase = VoicePhase.LISTENING
            notice = null
            runCatching { speaker.stop() }
            delay(250)
            if (recorder.start() == null) {
                notice = "Mikrofon jest zajęty. Spróbuję ponownie."
                phase = VoicePhase.ERROR
                delay(1200)
                continue
            }
            phase = VoicePhase.RECORDING
            val started = System.currentTimeMillis()
            var quietFor = 0L
            while (true) {
                delay(80)
                val amp = recorder.amplitude()
                level = amp
                val elapsed = System.currentTimeMillis() - started
                if (amp < 6 && elapsed > 1500) quietFor += 80 else quietFor = 0
                if (quietFor >= 1200 || elapsed > 20000) break
            }
            level = 0
            val file = recorder.stop() ?: break
            phase = VoicePhase.TRANSCRIBING
            val text = try {
                val bytes = file.readBytes()
                val result = vm.api.transcribe(bytes, "audio/mp4", "pl")
                result.text.trim()
            } catch (e: Exception) {
                notice = e.message ?: "Nie udało się rozpoznać mowy."
                ""
            } finally {
                file.delete()
            }
            if (text.isBlank()) {
                phase = VoicePhase.ERROR
                delay(1500)
                continue
            }
            heard = text
            phase = VoicePhase.THINKING
            vm.send(text, voice = true)
            var waited = 0
            while (vm.streaming && waited < 60000) { delay(100); waited += 100 }
            val reply = vm.current?.messages?.lastOrNull { it.role == "assistant" }?.content.orEmpty()
            answer = reply
            if (reply.isNotBlank() && speechReady) {
                phase = VoicePhase.SPEAKING
                // A vendor TTS engine may never call back; never hang the loop.
                withTimeoutOrNull(60_000) { awaitSpeak(speaker, reply) }
            }
            delay(200)
          } catch (cancel: kotlinx.coroutines.CancellationException) {
              throw cancel
          } catch (e: Throwable) {
              // Microphone, TTS, network and parse errors all land here: show a
              // message and keep the session alive instead of crashing.
              notice = e.message ?: e::class.java.simpleName
              phase = VoicePhase.ERROR
              runCatching { recorder.release() }
              runCatching { speaker.stop() }
              delay(1200)
          }
        }
    }

    Column(
        Modifier
            .fillMaxSize()
            .padding(horizontal = 24.dp),
    ) {
        Row(
            Modifier.fillMaxWidth().padding(top = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = { session++; onClose() }) {
                Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Zakończ", tint = Obsidian.Text)
            }
            Text("Tryb głosowy", style = MaterialTheme.typography.titleMedium, color = Obsidian.Text)
        }

        Box(Modifier.weight(1f), contentAlignment = Alignment.Center) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                VoiceOrb(phase = phase, level = level)
                Spacer(Modifier.height(24.dp))
                Text(
                    phaseLabel(phase),
                    style = MaterialTheme.typography.titleMedium,
                    color = Obsidian.Text,
                )
                Spacer(Modifier.height(12.dp))
                if (heard.isNotBlank()) {
                    Text(
                        "„$heard”",
                        modifier = Modifier.fillMaxWidth(),
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                        textAlign = TextAlign.Center,
                    )
                    Spacer(Modifier.height(10.dp))
                }
                if (answer.isNotBlank()) {
                    Text(
                        answer.take(320),
                        modifier = Modifier.fillMaxWidth(),
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Dim,
                        textAlign = TextAlign.Center,
                    )
                }
                notice?.let {
                    Spacer(Modifier.height(10.dp))
                    Text(it, style = MaterialTheme.typography.bodyMedium, color = Obsidian.Danger)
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
                speaker.stop()
                recorder.cancel()
                session++
            }

            CircleAction(
                icon = Icons.AutoMirrored.Outlined.ArrowBack,
                label = "Zakończ",
                danger = true,
            ) {
                speaker.stop()
                recorder.cancel()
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
    val pulse = if (active) level / 100f else 0f
    Canvas(Modifier.size(200.dp)) {
        val center = Offset(size.width / 2, size.height / 2)
        val base = size.minDimension / 2 * 0.55f
        drawCircle(color = Obsidian.Border, radius = base * 1.35f, style = Stroke(1.2f))
        drawCircle(
            color = if (active) Obsidian.Text else Obsidian.Dim,
            radius = base * (1f + pulse * 0.45f),
            style = Stroke(2f),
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

private suspend fun awaitSpeak(speaker: SpeechPlayer, text: String) =
    suspendCancellableCoroutine { cont ->
        speaker.speak(text) { if (cont.isActive) cont.resume(Unit) }
        cont.invokeOnCancellation { speaker.stop() }
    }
