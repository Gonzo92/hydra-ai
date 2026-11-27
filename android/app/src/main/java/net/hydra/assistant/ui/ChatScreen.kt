package net.hydra.assistant.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.ArrowUpward
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.hydra.assistant.data.MessageDto
import net.hydra.assistant.vm.AppViewModel

@Composable
fun ChatScreen(vm: AppViewModel, onBack: () -> Unit) {
    var draft by remember { mutableStateOf("") }
    var modelMenu by remember { mutableStateOf(false) }
    val listState = rememberLazyListState()
    val messages = vm.current?.messages.orEmpty()
    val total = messages.size + if (vm.streaming && vm.draftAssistant.isNotEmpty()) 1 else 0

    LaunchedEffect(total, vm.draftAssistant.length) {
        if (total > 0) listState.animateScrollToItem(total - 1)
    }

    Column(
        Modifier
            .fillMaxSize()
            .imePadding()
    ) {
        // ---- top bar
        Row(
            Modifier
                .fillMaxWidth()
                .padding(start = 4.dp, end = 12.dp, top = 6.dp, bottom = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Wróć", tint = Obsidian.Text)
            }
            Column(Modifier.weight(1f)) {
                Text(
                    vm.current?.conversation?.title?.ifBlank { "Rozmowa" } ?: "Rozmowa",
                    style = MaterialTheme.typography.titleMedium,
                    color = Obsidian.Text,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                vm.lastProvider?.let {
                    Text(it, style = MaterialTheme.typography.labelSmall, color = Obsidian.Dim)
                }
            }
            Box {
                Text(
                    vm.selectedModel,
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .clickable { modelMenu = true }
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                )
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

        // ---- messages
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
                    "Asystent działa na Twoim Raspberry Pi. Pamięć i historia zostają lokalnie.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Dim,
                )
            }
        } else {
            LazyColumn(
                state = listState,
                modifier = Modifier.weight(1f),
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                items(messages, key = { it.id }) { msg ->
                    MessageBubble(msg)
                }
                if (vm.streaming) {
                    item(key = "streaming") {
                        AssistantBubble(
                            text = vm.draftAssistant.ifBlank { "…" },
                            streaming = true,
                        )
                    }
                }
            }
        }

        vm.message?.let { err ->
            Row(
                Modifier
                    .fillMaxWidth()
                    .background(Obsidian.SurfaceHigh)
                    .padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    err,
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Danger,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    "OK",
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Muted,
                    modifier = Modifier.clickable { vm.clearMessage() },
                )
            }
        }

        // ---- composer
        DividerLine()
        Row(
            Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.Bottom,
        ) {
            Box(Modifier.weight(1f)) {
                HydraField(
                    value = draft,
                    onValueChange = { draft = it },
                    placeholder = "Napisz wiadomość",
                    singleLine = false,
                    minLines = 1,
                )
            }
            Spacer(Modifier.width(8.dp))
            Box(
                Modifier
                    .size(46.dp)
                    .clip(CircleShape)
                    .background(if (draft.isBlank() && !vm.streaming) Obsidian.SurfaceHigh else Obsidian.Text)
                    .clickable(enabled = vm.streaming || draft.isNotBlank()) {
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
                    tint = if (draft.isBlank() && !vm.streaming) Obsidian.Dim else Obsidian.Bg,
                    modifier = Modifier.size(20.dp),
                )
            }
        }
    }
}

@Composable
private fun MessageBubble(msg: MessageDto) {
    if (msg.role == "user") {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            Box(
                Modifier
                    .clip(RoundedCornerShape(18.dp))
                    .background(Obsidian.SurfaceHigh)
                    .padding(horizontal = 16.dp, vertical = 11.dp)
            ) {
                Text(msg.content, style = MaterialTheme.typography.bodyLarge, color = Obsidian.Text)
            }
        }
    } else {
        AssistantBubble(text = msg.content, streaming = false, meta = msg.model ?: msg.provider)
    }
}

@Composable
private fun AssistantBubble(text: String, streaming: Boolean, meta: String? = null) {
    Column(Modifier.fillMaxWidth()) {
        Text(
            text.ifBlank { "…" },
            style = MaterialTheme.typography.bodyLarge,
            color = Obsidian.Text,
        )
        if (meta != null || streaming) {
            Spacer(Modifier.height(6.dp))
            Text(
                meta ?: "generowanie…",
                style = MaterialTheme.typography.labelSmall,
                color = Obsidian.Dim,
            )
        }
    }
}
