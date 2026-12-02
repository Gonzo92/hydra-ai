package net.hydra.assistant.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.hydra.assistant.vm.AppViewModel

@Composable
fun ChatListScreen(vm: AppViewModel, onOpenChat: (String) -> Unit) {
    var query by remember { mutableStateOf("") }
    var toDelete by remember { mutableStateOf<String?>(null) }

    Column(
        Modifier
            .fillMaxSize()
            .padding(horizontal = 18.dp),
    ) {
        Spacer(Modifier.height(24.dp))
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(
                "Rozmowy",
                style = MaterialTheme.typography.headlineSmall,
                color = Obsidian.Text,
                modifier = Modifier.weight(1f),
            )
            IconButton(onClick = { vm.newConversation { onOpenChat(it) } }) {
                Icon(
                    Icons.Outlined.Add,
                    contentDescription = "Nowa rozmowa",
                    tint = Obsidian.Muted,
                )
            }
        }
        Spacer(Modifier.height(10.dp))
        HydraField(
            value = query,
            onValueChange = {
                query = it
                vm.loadConversations(it)
            },
            placeholder = "Szukaj w rozmowach",
        )
        Spacer(Modifier.height(14.dp))

        if (vm.conversations.isEmpty()) {
            EmptyState("Brak rozmĂłw", "Nowa rozmowa pojawi siÄ™ tutaj.")
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(vm.conversations, key = { it.id }) { conv ->
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clickable { onOpenChat(conv.id) }
                            .padding(vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(
                                conv.title.ifBlank { "Rozmowa" },
                                style = MaterialTheme.typography.bodyLarge,
                                color = Obsidian.Text,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Spacer(Modifier.height(2.dp))
                            Text(
                                buildString {
                                    conv.model?.let { append(it).append(" Â· ") }
                                    append("${conv.messageCount} wiad.")
                                },
                                style = MaterialTheme.typography.bodyMedium,
                                color = Obsidian.Dim,
                            )
                        }
                        Spacer(Modifier.width(8.dp))
                        IconButton(onClick = { toDelete = conv.id }) {
                            Icon(
                                Icons.Outlined.DeleteOutline,
                                contentDescription = "UsuĹ„",
                                tint = Obsidian.Dim,
                            )
                        }
                    }
                    DividerLine()
                }
            }
        }
    }

    if (toDelete != null) {
        AlertDialog(
            onDismissRequest = { toDelete = null },
            title = { Text("UsunÄ…Ä‡ rozmowÄ™?", color = Obsidian.Text) },
            text = {
                Text(
                    "WiadomoĹ›ci zniknÄ… trwale. PamiÄ™Ä‡ profilu pozostanie bez zmian.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    toDelete?.let { vm.deleteConversation(it) }
                    toDelete = null
                }) { Text("UsuĹ„", color = Obsidian.Danger) }
            },
            dismissButton = {
                TextButton(onClick = { toDelete = null }) { Text("Anuluj", color = Obsidian.Muted) }
            },
            containerColor = Obsidian.Surface,
        )
    }
}
