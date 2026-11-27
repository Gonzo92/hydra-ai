package net.hydra.assistant.ui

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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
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
import net.hydra.assistant.data.AutomationDto
import net.hydra.assistant.vm.AppViewModel

@Composable
fun AutomationsScreen(vm: AppViewModel) {
    var expanded by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) { vm.loadAutomations() }

    Column(
        Modifier
            .fillMaxSize()
            .padding(horizontal = 18.dp),
    ) {
        Spacer(Modifier.height(24.dp))
        Text("Automatyzacje", style = MaterialTheme.typography.headlineSmall, color = Obsidian.Text)
        Spacer(Modifier.height(6.dp))
        Text(
            "Powstają w rozmowie. Napisz np. „Codziennie o 6:30 sprawdzaj moje pociągi”.",
            style = MaterialTheme.typography.bodyMedium,
            color = Obsidian.Dim,
        )
        Spacer(Modifier.height(16.dp))

        if (vm.automations.isEmpty()) {
            EmptyState(
                "Brak automatyzacji",
                "Asystent zaproponuje ją w czacie, a Ty ją zatwierdzisz.",
            )
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                items(vm.automations, key = { it.id }) { automation ->
                    AutomationCard(
                        automation = automation,
                        expanded = expanded == automation.id,
                        runs = vm.automationRuns[automation.id].orEmpty(),
                        busy = vm.adminBusy,
                        onToggleDetails = {
                            if (expanded == automation.id) {
                                expanded = null
                            } else {
                                expanded = automation.id
                                vm.loadRuns(automation.id)
                            }
                        },
                        onRun = { vm.automationAction(automation.id, "run") },
                        onToggle = {
                            val action = if (automation.status == "active") "pause" else "resume"
                            vm.automationAction(automation.id, action)
                        },
                        onDelete = { vm.deleteAutomation(automation.id) },
                    )
                }
            }
        }
    }
}

@Composable
private fun AutomationCard(
    automation: AutomationDto,
    expanded: Boolean,
    runs: List<net.hydra.assistant.data.AutomationRunDto>,
    busy: Boolean,
    onToggleDetails: () -> Unit,
    onRun: () -> Unit,
    onToggle: () -> Unit,
    onDelete: () -> Unit,
) {
    val paused = automation.status != "active"
    ObsidianPanel(padding = PaddingValues(14.dp)) {
        Column {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                StatusDot(if (paused) Obsidian.Dim else Obsidian.Ok, size = 6.dp)
                Spacer(Modifier.width(8.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        automation.name,
                        style = MaterialTheme.typography.titleMedium,
                        color = Obsidian.Text,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        automation.triggerText,
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                }
                Text(
                    if (paused) "wstrzymana" else "aktywna",
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Dim,
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                buildString {
                    automation.nextRunAt?.let { append("następne: ").append(shortDateTime(it)) }
                    automation.lastStatus?.let {
                        if (isNotEmpty()) append(" · ")
                        append("ostatnio: ").append(runStatusLabel(it))
                    }
                }.ifBlank { "brak harmonogramu" },
                style = MaterialTheme.typography.labelSmall,
                color = Obsidian.Dim,
            )
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
                ActionChip("Uruchom", !busy, onRun)
                Spacer(Modifier.width(4.dp))
                ActionChip(if (paused) "Wznów" else "Pauza", !busy, onToggle)
                Spacer(Modifier.width(4.dp))
                ActionChip("Historia", true, onToggleDetails)
                Spacer(Modifier.width(4.dp))
                ActionChip("Usuń", !busy, onDelete, danger = true)
            }
            if (expanded) {
                Spacer(Modifier.height(10.dp))
                DividerLine()
                Spacer(Modifier.height(10.dp))
                if (runs.isEmpty()) {
                    Text("Brak uruchomień.", style = MaterialTheme.typography.bodyMedium, color = Obsidian.Dim)
                } else {
                    runs.take(6).forEach { run ->
                        Row(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    runStatusLabel(run.status),
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = if (run.status == "success") Obsidian.Ok else Obsidian.Muted,
                                )
                                Text(
                                    run.summary ?: "—",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = Obsidian.Dim,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                            Text(
                                run.startedAt?.let { shortDateTime(it) } ?: "",
                                style = MaterialTheme.typography.labelSmall,
                                color = Obsidian.Dim,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ActionChip(label: String, enabled: Boolean, onClick: () -> Unit, danger: Boolean = false) {
    Box(
        Modifier
            .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
            .clip(RoundedCornerShape(12.dp))
            .clickable(enabled = enabled) { onClick() }
            .padding(horizontal = 8.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.bodyMedium,
            color = when {
                !enabled -> Obsidian.Dim
                danger -> Obsidian.Danger
                else -> Obsidian.Muted
            },
        )
    }
}

private fun runStatusLabel(status: String): String = when (status) {
    "success" -> "sukces"
    "failed" -> "błąd"
    "skipped" -> "pominięte"
    else -> status
}

internal fun shortDateTime(iso: String?): String {
    if (iso.isNullOrBlank()) return "—"
    return runCatching {
        java.time.OffsetDateTime.parse(iso)
            .atZoneSameInstant(java.time.ZoneId.systemDefault())
            .format(java.time.format.DateTimeFormatter.ofPattern("dd.MM HH:mm"))
    }.getOrElse { iso.take(16).replace('T', ' ') }
}
