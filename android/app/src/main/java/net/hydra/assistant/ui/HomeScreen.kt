package net.hydra.assistant.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.hydra.assistant.data.ConversationDto
import net.hydra.assistant.data.DepartureDto
import net.hydra.assistant.vm.AppViewModel
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

@Composable
fun HomeScreen(
    vm: AppViewModel,
    onOpenChat: (String) -> Unit,
    onNewChat: () -> Unit,
    onOpenChats: () -> Unit,
) {
    val bootstrap = vm.bootstrap
    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 18.dp),
    ) {
        Spacer(Modifier.height(24.dp))
        Text("HYDRA", style = MaterialTheme.typography.labelSmall, color = Obsidian.Dim)
        Spacer(Modifier.height(6.dp))
        Text(
            greeting(bootstrap?.user?.displayName),
            style = MaterialTheme.typography.headlineSmall,
            color = Obsidian.Text,
        )
        Spacer(Modifier.height(14.dp))
        StatusRow(
            label = "Połączono",
            detail = vm.serverUrl.removePrefix("https://").removePrefix("http://"),
            color = Obsidian.Ok,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            vm.api.describeTls(),
            style = MaterialTheme.typography.bodyMedium,
            color = Obsidian.Dim,
        )

        Spacer(Modifier.height(20.dp))
        RailwayCard(vm)

        Spacer(Modifier.height(20.dp))
        Button(
            onClick = onNewChat,
            modifier = Modifier.fillMaxWidth().height(54.dp),
            shape = RoundedCornerShape(16.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = Obsidian.Text,
                contentColor = Obsidian.Bg,
            ),
        ) {
            Text("Nowa rozmowa", style = MaterialTheme.typography.titleMedium)
        }

        Spacer(Modifier.height(24.dp))
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            SectionLabel("Ostatnie")
            Box(
                Modifier
                    .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
                    .clickable { onOpenChats() },
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    "Wszystkie",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                )
            }
        }
        val recent = vm.conversations.take(4)
        if (recent.isEmpty()) {
            Text(
                "Brak rozmów. Zacznij od nowej.",
                style = MaterialTheme.typography.bodyMedium,
                color = Obsidian.Dim,
            )
        } else {
            recent.forEach { conv ->
                ConversationRow(conv) { onOpenChat(conv.id) }
                Spacer(Modifier.height(8.dp))
            }
        }

        Spacer(Modifier.height(20.dp))
        SectionLabel("Dziś")
        ObsidianPanel {
            Column {
                KeyValueRow("Zapytania", "${bootstrap?.requestsToday ?: 0}" +
                    (bootstrap?.dailyRequestCap?.let { " / $it" } ?: ""))
                Spacer(Modifier.height(8.dp))
                KeyValueRow("Aktywne rozmowy", "${bootstrap?.conversations ?: 0}")
                Spacer(Modifier.height(8.dp))
                KeyValueRow("Model", vm.selectedModel)
            }
        }
        Spacer(Modifier.height(28.dp))
    }
}

@Composable
private fun ConversationRow(conv: ConversationDto, onClick: () -> Unit) {
    ObsidianPanel(padding = androidx.compose.foundation.layout.PaddingValues(14.dp)) {
        Row(Modifier.fillMaxWidth().clickable { onClick() }, verticalAlignment = Alignment.CenterVertically) {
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
                    "${conv.messageCount} wiad. · ${shortDate(conv.updatedAt)}",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Dim,
                )
            }
            Spacer(Modifier.width(8.dp))
        }
    }
}

@Composable
private fun RailwayCard(vm: AppViewModel) {
    val railway = vm.railway
    SectionLabel("Kolej")
    ObsidianPanel {
        Column {
            if (railway == null) {
                Text(
                    "Brak danych. Skonfiguruj trasę w panelu HYDRA.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Dim,
                )
                return@Column
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(
                    railway.route ?: "Trasa",
                    style = MaterialTheme.typography.titleMedium,
                    color = Obsidian.Text,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    when (railway.source) {
                        "live" -> "na żywo"
                        "fixture" -> "dane testowe"
                        else -> railway.reason ?: "niedostępne"
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = if (railway.source == "live") Obsidian.Ok else Obsidian.Dim,
                )
            }
            Spacer(Modifier.height(12.dp))
            if (!railway.available || railway.departures.isEmpty()) {
                Text(
                    when (railway.reason) {
                        "key_pending" -> "Klucz PKP PLK oczekuje na aktywację."
                        "no_route_configured" -> "Nie ustawiono trasy."
                        null -> "Brak nadchodzących pociągów."
                        else -> railway.reason ?: "Brak danych."
                    },
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                )
            } else {
                railway.departures.take(2).forEachIndexed { index, dep ->
                    DepartureRow(dep)
                    if (index == 0) DividerLine(Modifier.padding(vertical = 10.dp))
                }
            }
        }
    }
}

@Composable
private fun DepartureRow(dep: DepartureDto) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.Bottom) {
                Text(
                    timeOf(dep.expectedDeparture ?: dep.plannedDeparture),
                    style = MaterialTheme.typography.headlineSmall,
                    color = Obsidian.Text,
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    dep.minutesUntil?.let { "za $it min" } ?: "—",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                    modifier = Modifier.padding(bottom = 4.dp),
                )
            }
            Text(
                listOfNotNull(
                    dep.carrier,
                    dep.train?.let { "pociąg $it" },
                    dep.platform?.let { "peron $it" },
                ).joinToString(" · ").ifBlank { "—" },
                style = MaterialTheme.typography.bodyMedium,
                color = Obsidian.Dim,
            )
        }
        Column(horizontalAlignment = Alignment.End) {
            val delay = dep.delayMinutes ?: 0
            Text(
                if (delay > 0) "+$delay min" else "punktualnie",
                style = MaterialTheme.typography.bodyMedium,
                color = if (delay > 0) Obsidian.Danger else Obsidian.Ok,
            )
            if (dep.realtime) {
                Text("czas rzeczywisty", style = MaterialTheme.typography.labelSmall, color = Obsidian.Dim)
            }
        }
    }
}

private fun greeting(name: String?): String {
    val hour = java.time.LocalTime.now().hour
    val base = when (hour) {
        in 5..11 -> "Dzień dobry"
        in 12..17 -> "Dobry dzień"
        in 18..22 -> "Dobry wieczór"
        else -> "Dobra noc"
    }
    val who = name?.substringBefore(' ')?.takeIf { it.isNotBlank() }
    return if (who != null) "$base, $who" else base
}

private fun timeOf(iso: String?): String {
    if (iso.isNullOrBlank()) return "--:--"
    return runCatching {
        OffsetDateTime.parse(iso)
            .atZoneSameInstant(ZoneId.systemDefault())
            .format(DateTimeFormatter.ofPattern("HH:mm"))
    }.getOrElse {
        runCatching { iso.substring(11, 16) }.getOrDefault("--:--")
    }
}

private fun shortDate(iso: String?): String {
    if (iso.isNullOrBlank()) return "—"
    return runCatching {
        OffsetDateTime.parse(iso)
            .atZoneSameInstant(ZoneId.systemDefault())
            .format(DateTimeFormatter.ofPattern("dd.MM HH:mm"))
    }.getOrElse { iso.take(16).replace('T', ' ') }
}
