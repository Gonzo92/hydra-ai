package net.hydra.assistant.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.ArrowUpward
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.hydra.assistant.data.MessageDto
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.PhotoCamera
import androidx.compose.material.icons.outlined.VolumeUp
import androidx.compose.material.icons.outlined.GraphicEq
import androidx.core.content.FileProvider
import android.Manifest
import android.content.pm.PackageManager
import androidx.compose.ui.platform.LocalContext
import net.hydra.assistant.voice.SpeechPlayer
import net.hydra.assistant.voice.SpeechRecorder
import java.io.File
import net.hydra.assistant.data.MediaAttachmentDto
import net.hydra.assistant.data.TaskCardDto
import net.hydra.assistant.vm.AppViewModel

@Composable
fun ChatScreen(vm: AppViewModel, onBack: () -> Unit, onOpenVoice: () -> Unit = {}) {
    var draft by remember { mutableStateOf("") }
    var modelMenu by remember { mutableStateOf(false) }
    var viewer by remember { mutableStateOf<android.graphics.Bitmap?>(null) }
    val context = LocalContext.current
    val picker = rememberLauncherForActivityResult(
        ActivityResultContracts.PickVisualMedia()
    ) { uri -> if (uri != null) vm.attachImage(context, uri) }

    val recorder = remember { SpeechRecorder(context) }
    val speaker = remember { SpeechPlayer(context) }
    var recording by remember { mutableStateOf(false) }
    var cameraUri by remember { mutableStateOf<android.net.Uri?>(null) }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        val uri = cameraUri
        if (ok && uri != null) vm.attachImage(context, uri)
    }
    val micPermission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted -> if (granted) { recorder.start(); recording = true } }

    androidx.compose.runtime.DisposableEffect(Unit) {
        speaker.init()
        onDispose { speaker.shutdown(); recorder.cancel() }
    }

    // Automatic spoken replies in text chat (the Voice section switch).
    val exposureSpeaker = remember { SpeechPlayer(context) }
    var lastSpokenId by remember { mutableStateOf<Long?>(null) }
    androidx.compose.runtime.DisposableEffect(Unit) {
        exposureSpeaker.init()
        onDispose { exposureSpeaker.shutdown() }
    }
    androidx.compose.runtime.LaunchedEffect(vm.autoSpeak, vm.current?.messages?.size ?: 0, vm.streaming) {
        if (vm.autoSpeak && !vm.streaming) {
            val last = vm.current?.messages?.lastOrNull { it.role == "assistant" }
            if (last != null && last.id != lastSpokenId) {
                lastSpokenId = last.id
                exposureSpeaker.configure(vm.profileLanguage, vm.voiceSpeed, vm.voicePitch, vm.ttsVoice)
                exposureSpeaker.speak(last.content)
            }
        }
    }
    val listState = rememberLazyListState()
    val messages = vm.current?.messages.orEmpty()
    val total = messages.size + if (vm.streaming && vm.draftAssistant.isNotEmpty()) 1 else 0

    LaunchedEffect(total, vm.draftAssistant.length) {
        if (total > 0) listState.animateScrollToItem(total - 1)
    }

    Column(Modifier.fillMaxSize()) {
        // ---------------------------------------------------------- toolbar
        Row(
            Modifier
                .fillMaxWidth()
                .heightIn(min = 56.dp)
                .padding(start = 4.dp, end = 8.dp, top = 4.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack, modifier = Modifier.size(48.dp)) {
                Icon(
                    Icons.AutoMirrored.Outlined.ArrowBack,
                    contentDescription = "Wróć",
                    tint = Obsidian.Text,
                )
            }
            Column(Modifier.weight(1f).padding(horizontal = 4.dp)) {
                Text(
                    vm.current?.conversation?.title?.ifBlank { "Rozmowa" } ?: "Rozmowa",
                    style = MaterialTheme.typography.titleMedium,
                    color = Obsidian.Text,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    routeLine(vm.selectedModel, vm.lastProvider),
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Muted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            IconButton(onClick = onOpenVoice, modifier = Modifier.size(48.dp)) {
                Icon(Icons.Outlined.GraphicEq, contentDescription = "Tryb głosowy", tint = Obsidian.Muted)
            }
            Box {
                Box(
                    Modifier
                        .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
                        .clip(RoundedCornerShape(12.dp))
                        .clickable { modelMenu = true }
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        vm.selectedModel,
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                }
                DropdownMenu(
                    expanded = modelMenu,
                    onDismissRequest = { modelMenu = false },
                    containerColor = Obsidian.SurfaceHigh,
                ) {
                    val aliases = vm.bootstrap?.aliases.orEmpty()
                        .ifEmpty { listOf("hydra-auto") }
                    aliases.forEach { alias ->
                        DropdownMenuItem(
                            text = {
                                Text(
                                    alias,
                                    color = if (alias == vm.selectedModel) Obsidian.Text else Obsidian.Muted,
                                )
                            },
                            onClick = {
                                vm.setModel(alias)
                                modelMenu = false
                            },
                        )
                    }
                }
            }
        }
        DividerLine()

        if (vm.identityClaim) {
            IdentityNotice(lastProvider = vm.lastProvider)
        }

        // ---------------------------------------------------------- messages
        if (messages.isEmpty() && !vm.streaming) {
            Column(
                Modifier
                    .weight(1f)
                    .padding(24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                OrbGlyph()
                Spacer(Modifier.height(20.dp))
                Text(
                    "O czym rozmawiamy?",
                    style = MaterialTheme.typography.titleMedium,
                    color = Obsidian.Text,
                )
                Spacer(Modifier.height(8.dp))
                Text(
                    "Napisz pierwszą wiadomość. Rozmowa i pamięć zostają na Twoim hoście.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Dim,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                )
            }
        } else {
            LazyColumn(
                state = listState,
                modifier = Modifier.weight(1f),
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                items(messages, key = { it.id }) { msg ->
                    MessageBubble(msg, selectedRoute = vm.lastProvider)
                }
                if (false) {
                    item(key = "unused") { }
                }
                if (vm.streaming) {
                    item(key = "streaming") {
                        AssistantBubble(
                            text = vm.draftAssistant.ifBlank { "…" },
                            streaming = true,
                            meta = vm.stageText,
                        )
                    }
                }
                if (vm.proposals.isNotEmpty()) {
                    item(key = "proposals") {
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            vm.proposals.forEach { proposal ->
                                ProposalCard(
                                    name = proposal.name,
                                    trigger = proposal.trigger,
                                    onApprove = { vm.approveProposal(proposal.id) },
                                    onReject = { vm.rejectProposal(proposal.id) },
                                )
                            }
                        }
                    }
                }
                if (vm.taskCards.isNotEmpty()) {
                    item(key = "tasks") {
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            vm.taskCards.forEach { card ->
                                TaskCard(
                                    card = card,
                                    onRefresh = { vm.refreshTask(card.id) },
                                    onCancel = { vm.cancelTask(card.id) },
                                )
                            }
                        }
                    }
                }
            }
        }

        vm.message?.let { err ->
            Row(
                Modifier
                    .fillMaxWidth()
                    .background(Obsidian.SurfaceHigh)
                    .padding(horizontal = 16.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    err,
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Danger,
                    modifier = Modifier.weight(1f),
                )
                Box(
                    Modifier
                        .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
                        .clickable { vm.clearMessage() },
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        "OK",
                        style = MaterialTheme.typography.labelSmall,
                        color = Obsidian.Muted,
                    )
                }
            }
        }

        // ---------------------------------------------------------- composer
        if (vm.pendingAttachments.isNotEmpty()) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                vm.pendingAttachments.forEach { item ->
                    Box {
                        val bitmap = vm.imageCache[item.id]
                        if (bitmap != null) {
                            Image(
                                bitmap.asImageBitmap(),
                                contentDescription = "Załącznik",
                                contentScale = ContentScale.Crop,
                                modifier = Modifier
                                    .size(64.dp)
                                    .clip(RoundedCornerShape(10.dp)),
                            )
                        } else {
                            Box(Modifier.size(64.dp).clip(RoundedCornerShape(10.dp))
                                .background(Obsidian.SurfaceHigh))
                        }
                        Box(
                            Modifier
                                .align(Alignment.TopEnd)
                                .size(24.dp)
                                .clip(CircleShape)
                                .background(Obsidian.Text)
                                .clickable { vm.removeAttachment(item.id) },
                            contentAlignment = Alignment.Center,
                        ) { Text("×", color = Obsidian.Bg, style = MaterialTheme.typography.bodyMedium) }
                    }
                }
            }
        }
        DividerLine()
        Row(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier
                    .size(44.dp)
                    .clip(CircleShape)
                    .background(Obsidian.SurfaceHigh)
                    .clickable(enabled = !vm.uploading) { picker.launch(PickMediaRequest) },
                contentAlignment = Alignment.Center,
            ) {
                Icon(Icons.Outlined.Add, contentDescription = "Załącz zdjęcie", tint = Obsidian.Muted)
            }
            Spacer(Modifier.width(6.dp))
            Box(
                Modifier
                    .size(44.dp)
                    .clip(CircleShape)
                    .background(Obsidian.SurfaceHigh)
                    .clickable(enabled = !vm.uploading) {
                        val file = File.createTempFile("hydra-cam-", ".jpg", context.cacheDir)
                        val target = FileProvider.getUriForFile(
                            context, "${context.packageName}.fileprovider", file)
                        cameraUri = target
                        camera.launch(target)
                    },
                contentAlignment = Alignment.Center,
            ) {
                Icon(Icons.Outlined.PhotoCamera, contentDescription = "Zrób zdjęcie", tint = Obsidian.Muted)
            }
            Spacer(Modifier.width(6.dp))
            Box(
                Modifier
                    .size(44.dp)
                    .clip(CircleShape)
                    .background(if (recording) Obsidian.Danger else Obsidian.SurfaceHigh)
                    .clickable(enabled = !vm.transcribing) {
                        if (recording) {
                            recording = false
                            val file = recorder.stop()
                            if (file != null) vm.transcribeRecording(file, "pl") { draft = (draft + " " + it).trim() }
                        } else if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                                == PackageManager.PERMISSION_GRANTED) {
                            recorder.start(); recording = true
                        } else {
                            micPermission.launch(Manifest.permission.RECORD_AUDIO)
                        }
                    },
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    Icons.Outlined.Mic,
                    contentDescription = if (recording) "Zatrzymaj nagrywanie" else "Dyktuj",
                    tint = if (recording) Obsidian.Bg else Obsidian.Muted,
                )
            }
            Spacer(Modifier.width(8.dp))
            Box(Modifier.weight(1f)) {
                val inputInteraction = remember { MutableInteractionSource() }
                val inputFocused by inputInteraction.collectIsFocusedAsState()
                Box(
                    Modifier
                        .fillMaxWidth()
                        .height(44.dp)
                        .clip(RoundedCornerShape(16.dp))
                        .background(Obsidian.SurfaceHigh)
                        .border(
                            1.dp,
                            if (inputFocused) Obsidian.Muted else Obsidian.Border,
                            RoundedCornerShape(16.dp),
                        )
                        .padding(horizontal = 14.dp),
                    contentAlignment = Alignment.CenterStart,
                ) {
                    BasicTextField(
                        value = draft,
                        onValueChange = { draft = it },
                        singleLine = true,
                        textStyle = MaterialTheme.typography.bodyLarge.copy(color = Obsidian.Text),
                        cursorBrush = SolidColor(Obsidian.Text),
                        interactionSource = inputInteraction,
                        keyboardOptions = KeyboardOptions(
                            capitalization = KeyboardCapitalization.Sentences,
                            imeAction = ImeAction.Default,
                        ),
                        modifier = Modifier.fillMaxWidth(),
                        decorationBox = { inner ->
                            Box(contentAlignment = Alignment.CenterStart) {
                                if (draft.isEmpty()) {
                                    Text(
                                        "Wiadomość",
                                        color = Obsidian.Dim,
                                        style = MaterialTheme.typography.bodyLarge,
                                        maxLines = 1,
                                    )
                                }
                                inner()
                            }
                        },
                    )
                }
            }
            Spacer(Modifier.width(8.dp))
            Box(
                Modifier
                    .size(48.dp)
                    .clip(CircleShape)
                    .background(
                        if (draft.isBlank() && vm.pendingAttachments.isEmpty() && !vm.streaming)
                            Obsidian.SurfaceHigh else Obsidian.Text
                    )
                    .clickable(enabled = vm.streaming || draft.isNotBlank() || vm.pendingAttachments.isNotEmpty()) {
                        if (vm.streaming) {
                            vm.stopStreaming()
                        } else {
                            vm.send(draft)
                            draft = ""
                        }
                    },
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    if (vm.streaming) Icons.Outlined.Stop else Icons.Outlined.ArrowUpward,
                    contentDescription = if (vm.streaming) "Zatrzymaj" else "Wyślij",
                    tint = if (draft.isBlank() && vm.pendingAttachments.isEmpty() && !vm.streaming)
                        Obsidian.Muted else Obsidian.Bg,
                    modifier = Modifier.size(20.dp),
                )
            }
        }
    }
}

@Composable
private fun IdentityNotice(lastProvider: String?) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(Obsidian.SurfaceHigh)
            .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        StatusDot(Obsidian.Muted, size = 6.dp)
        Spacer(Modifier.width(8.dp))
        Text(
            "Odpowiedź pochodzi z " + (lastProvider ?: "innego modelu") +
                ". Nazwa podana w treści jest niewiarygodna.",
            style = MaterialTheme.typography.bodyMedium,
            color = Obsidian.Muted,
        )
    }
}

@Composable
private fun MessageBubble(msg: MessageDto, selectedRoute: String?) {
    if (msg.role == "user") {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            Column(horizontalAlignment = Alignment.End) {
                msg.meta?.attachments.orEmpty().forEach { attachment ->
                    AttachmentImage(attachment)
                    Spacer(Modifier.height(6.dp))
                }
                Box(
                    Modifier
                        .clip(RoundedCornerShape(18.dp))
                        .background(Obsidian.SurfaceHigh)
                        .padding(horizontal = 16.dp, vertical = 12.dp)
                ) {
                    Text(msg.content, style = MaterialTheme.typography.bodyLarge, color = Obsidian.Text)
                }
            }
        }
    } else {
        AssistantBubble(
            text = msg.content,
            streaming = false,
            meta = routeLabel(msg.provider, msg.model),
        )
    }
}

@Composable
private fun AssistantBubble(text: String, streaming: Boolean, meta: String?) {
    Column(Modifier.fillMaxWidth()) {
        Text(
            text.ifBlank { "…" },
            style = MaterialTheme.typography.bodyLarge,
            color = Obsidian.Text,
        )
        if (meta != null || streaming) {
            Spacer(Modifier.height(8.dp))
            Text(
                if (streaming) (meta ?: "generowanie…") else "odpowiedział: $meta",
                style = MaterialTheme.typography.labelSmall,
                color = Obsidian.Dim,
            )
        }
    }
}

@Composable
private fun TaskCard(card: TaskCardDto, onRefresh: () -> Unit, onCancel: () -> Unit) {
    ObsidianPanel(padding = PaddingValues(14.dp)) {
        Column {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                StatusDot(statusColor(card.status), size = 6.dp)
                Spacer(Modifier.width(8.dp))
                Text(
                    card.title.ifBlank { "Zadanie" },
                    style = MaterialTheme.typography.titleMedium,
                    color = Obsidian.Text,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    statusLabel(card.status),
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Muted,
                )
            }
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
                TaskAction("Odśwież", onRefresh)
                if (card.status in setOf("queued", "running", "waiting_quota", "paused")) {
                    Spacer(Modifier.width(4.dp))
                    TaskAction("Anuluj", onCancel)
                }
            }
        }
    }
}

@Composable
private fun TaskAction(label: String, onClick: () -> Unit) {
    Box(
        Modifier
            .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
            .clip(RoundedCornerShape(12.dp))
            .clickable { onClick() }
            .padding(horizontal = 12.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(label, style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted)
    }
}

private fun statusLabel(status: String): String = when (status) {
    "queued" -> "w kolejce"
    "running" -> "w toku"
    "waiting_quota" -> "czeka na limit"
    "paused" -> "wstrzymane"
    "completed", "succeeded", "done" -> "gotowe"
    "failed" -> "błąd"
    "cancelled" -> "anulowane"
    else -> status
}

private fun statusColor(status: String) = when (status) {
    "failed" -> Obsidian.Danger
    "completed", "succeeded", "done" -> Obsidian.Ok
    "cancelled" -> Obsidian.Dim
    else -> Obsidian.Muted
}

private fun routeLabel(provider: String?, model: String?): String =
    listOfNotNull(provider?.takeIf { it.isNotBlank() }, model?.takeIf { it.isNotBlank() })
        .joinToString(" · ")
        .ifBlank { "brak metadanych" }

private fun routeLine(selected: String, actual: String?): String =
    if (actual.isNullOrBlank()) "$selected → ustalanie modelu…" else "$selected → $actual"

@Composable
private fun ProposalCard(name: String, trigger: String?, onApprove: () -> Unit, onReject: () -> Unit) {
    ObsidianPanel(padding = PaddingValues(14.dp)) {
        Column {
            Row(verticalAlignment = Alignment.CenterVertically) {
                StatusDot(Obsidian.Muted, size = 6.dp)
                Spacer(Modifier.width(8.dp))
                Text(
                    "Propozycja automatyzacji",
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Dim,
                )
            }
            Spacer(Modifier.height(8.dp))
            Text(name, style = MaterialTheme.typography.titleMedium, color = Obsidian.Text)
            Text(
                trigger ?: "",
                style = MaterialTheme.typography.bodyMedium,
                color = Obsidian.Muted,
            )
            Spacer(Modifier.height(4.dp))
            Text(
                "Nie uruchomi się, dopóki nie zatwierdzisz.",
                style = MaterialTheme.typography.labelSmall,
                color = Obsidian.Dim,
            )
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
                Box(
                    Modifier
                        .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
                        .clip(RoundedCornerShape(12.dp))
                        .clickable { onReject() }
                        .padding(horizontal = 12.dp),
                    contentAlignment = Alignment.Center,
                ) { Text("Odrzuć", style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted) }
                Spacer(Modifier.width(4.dp))
                Box(
                    Modifier
                        .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
                        .clip(RoundedCornerShape(12.dp))
                        .clickable { onApprove() }
                        .padding(horizontal = 14.dp),
                    contentAlignment = Alignment.Center,
                ) { Text("Zatwierdź", style = MaterialTheme.typography.bodyMedium, color = Obsidian.Text) }
            }
        }
    }
}

@Composable
private fun AttachmentImage(attachment: MediaAttachmentDto) {
    val vm: net.hydra.assistant.vm.AppViewModel = androidx.lifecycle.viewmodel.compose.viewModel()
    var expanded by remember { mutableStateOf(false) }
    val bitmap = vm.imageCache[attachment.id]
    if (bitmap == null) {
        Box(
            Modifier
                .widthIn(max = 220.dp)
                .height(140.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(Obsidian.SurfaceHigh)
        )
        return
    }
    Image(
        bitmap.asImageBitmap(),
        contentDescription = "Obraz w wiadomości",
        contentScale = ContentScale.Fit,
        modifier = Modifier
            .widthIn(max = 240.dp)
            .aspectRatio(bitmap.width.toFloat() / bitmap.height.coerceAtLeast(1))
            .clip(RoundedCornerShape(16.dp))
            .clickable { expanded = true },
    )
    if (expanded) {
        Dialog(onDismissRequest = { expanded = false }) {
            Box(
                Modifier
                    .fillMaxWidth()
                    .background(Obsidian.Bg)
                    .clickable { expanded = false },
                contentAlignment = Alignment.Center,
            ) {
                Image(
                    bitmap.asImageBitmap(),
                    contentDescription = "Podgląd obrazu",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        }
    }
}

private val PickMediaRequest = PickVisualMediaRequest(
    ActivityResultContracts.PickVisualMedia.ImageOnly
)
