package net.hydra.assistant.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.hydra.assistant.data.HostDto
import net.hydra.assistant.vm.AppViewModel
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/**
 * Hub = "centrum dowodzenia". Everything on this screen is a read-only fact from
 * the host snapshot or from the phone's own sensors; nothing here is invented.
 */
@Composable
fun HubScreen(vm: AppViewModel, onOpenChat: () -> Unit) {
    val host = vm.host
    val phone = vm.phone
    val offline = vm.hostError != null
    val overall = when {
        host == null && vm.hostLoading -> "ĹÄ…czenie"
        host == null && offline -> "Offline"
        host == null -> "Brak danych"
        !host.health.database.ok || !host.health.gateway.ok -> "Degraded"
        else -> "OK"
    }
    val overallColor = when (overall) {
        "OK" -> Obsidian.Ok
        "Degraded" -> Color(0xFFE8C77F)
        "ĹÄ…czenie" -> Obsidian.Muted
        else -> Obsidian.Danger
    }

    LaunchedEffect(Unit) {
        vm.startHostPolling()
        if (vm.host == null) vm.loadHost()
    }

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 18.dp),
    ) {
        Spacer(Modifier.height(20.dp))
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("HUB", style = MaterialTheme.typography.labelSmall, color = Obsidian.Dim)
                Spacer(Modifier.height(4.dp))
                Text("Centrum dowodzenia", style = MaterialTheme.typography.headlineSmall, color = Obsidian.Text)
                Spacer(Modifier.height(2.dp))
                Text(
                    vm.serverUrl.removePrefix("https://").removePrefix("http://"),
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Dim,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Spacer(Modifier.width(10.dp))
            Column(horizontalAlignment = Alignment.End) {
                Text(overall, style = MaterialTheme.typography.titleMedium, color = overallColor)
                Text(
                    "v" + (host?.version ?: "â€”"),
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Dim,
                )
            }
        }

        Spacer(Modifier.height(10.dp))
        Text(
            "Odczyt: " + (vm.hostUpdatedAt?.let { clock(it) } ?: "brak") +
                " Â· uptime " + uptime(host?.uptimeSeconds),
            style = MaterialTheme.typography.bodyMedium,
            color = Obsidian.Dim,
        )

        if (offline) {
            Spacer(Modifier.height(12.dp))
            Box(
                Modifier
                    .fillMaxWidth()
                    .background(Color(0xFF2A1618), RoundedCornerShape(14.dp))
                    .padding(horizontal = 14.dp, vertical = 12.dp),
            ) {
                Column {
                    Text("Brak poĹ‚Ä…czenia", style = MaterialTheme.typography.titleMedium, color = Obsidian.Danger)
                    Spacer(Modifier.height(2.dp))
                    Text(
                        if (host != null && vm.hostUpdatedAt != null)
                            "Ostatni udany odczyt: ${clock(vm.hostUpdatedAt!!)}. PokazujÄ™ dane z tego odczytu."
                        else "Nie udaĹ‚o siÄ™ odczytaÄ‡ stanu hosta. SprĂłbuj odĹ›wieĹĽyÄ‡.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                }
            }
        }

        if (host == null) {
            Spacer(Modifier.height(24.dp))
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(
                    modifier = Modifier.width(18.dp).height(18.dp),
                    color = Obsidian.Muted,
                    strokeWidth = 2.dp,
                )
                Spacer(Modifier.width(10.dp))
                Text("Pobieram status hostaâ€¦", style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted)
            }
        } else {
            Spacer(Modifier.height(18.dp))
            SectionLabel("UsĹ‚ugi")
            ObsidianPanel {
                Column {
                    KeyValueRow(
                        "Baza",
                        if (host.health.database.ok) "OK Â· " + (host.health.database.version ?: "PostgreSQL")
                        else "BĹ‚Ä…d: " + (host.health.database.message ?: "brak odpowiedzi"),
                    )
                    Spacer(Modifier.height(8.dp))
                    KeyValueRow(
                        "API (nginx)",
                        if (host.health.gateway.ok) "odpowiada" else "brak trasy",
                    )
                    Spacer(Modifier.height(8.dp))
                    KeyValueRow("Modele gotowe do trasy", "${host.health.gateway.eligibleModels}")
                }
            }

            Spacer(Modifier.height(18.dp))
            SectionLabel("ZuĹĽycie")
            ObsidianPanel {
                Column {
                    KeyValueRow("Zapytania dziĹ›", "${host.requestsToday}${cap(vm)}")
                    Spacer(Modifier.height(8.dp))
                    KeyValueRow("BĹ‚Ä™dy dziĹ›", "${host.failuresToday}")
                    Spacer(Modifier.height(8.dp))
                    KeyValueRow(
                        "Ĺšrednia latencja",
                        host.avgLatencyMs?.let { "${it.toInt()} ms" } ?: "â€”",
                    )
                    Spacer(Modifier.height(8.dp))
                    KeyValueRow("Koszt", "0 zĹ‚")
                    Spacer(Modifier.height(8.dp))
                    KeyValueRow("Kolejka", "${host.queuedTasks} czeka Â· ${host.runningTasks} trwa")
                }
            }

            Spacer(Modifier.height(18.dp))
            SectionLabel("UrzÄ…dzenia")
            ObsidianPanel {
                Column {
                    KeyValueRow("Sparowane", "${host.devicesTotal}")
                    Spacer(Modifier.height(8.dp))
                    KeyValueRow("To urzÄ…dzenie", host.thisDevice.label ?: "to urzÄ…dzenie")
                    Spacer(Modifier.height(8.dp))
                    KeyValueRow("Ostatnie poĹ‚Ä…czenie", isoTime(host.thisDevice.lastSeen))
                }
            }
        }

        Spacer(Modifier.height(18.dp))
        SectionLabel("Telefon")
        ObsidianPanel {
            Column {
                KeyValueRow("Bateria", phone?.batteryPercent?.let { "$it%" } ?: "â€”")
                Spacer(Modifier.height(8.dp))
                KeyValueRow("Temperatura baterii", phone?.batteryTempC?.let { fmt(it) + " Â°C" } ?: "â€”")
                Spacer(Modifier.height(8.dp))
                KeyValueRow("SieÄ‡", phone?.network ?: "â€”")
                Spacer(Modifier.height(8.dp))
                KeyValueRow("Wolne miejsce", phone?.freeGb?.let { fmt(it) + " GB" } ?: "â€”")
                Spacer(Modifier.height(8.dp))
                Text(
                    "Odczyt telefonu: " + (phone?.updatedAt?.let { clock(it) } ?: "brak"),
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Dim,
                )
            }
        }

        Spacer(Modifier.height(16.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            HubAction("OdĹ›wieĹĽ", Modifier.weight(1f)) { vm.refreshHub() }
            HubAction("Czat", Modifier.weight(1f)) { onOpenChat() }
        }

        host?.let { h ->
            val problems = buildList {
                if (!h.health.database.ok) add("baza")
                if (!h.health.gateway.ok) add("API/trasy")
            }
            if (problems.isNotEmpty()) {
                Spacer(Modifier.height(12.dp))
                Text(
                    "BĹ‚Ä…d czÄ™Ĺ›ciowy: " + problems.joinToString(", ") +
                        ". PozostaĹ‚e bloki pokazujÄ… dane, ktĂłre host zwrĂłciĹ‚.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Color(0xFFE8C77F),
                )
            }
        }

        offline.takeIf { it }?.let {
            Spacer(Modifier.height(8.dp))
            Text(
                vm.hostError ?: "",
                style = MaterialTheme.typography.labelSmall,
                color = Obsidian.Dim,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Spacer(Modifier.height(28.dp))
    }
}

@Composable
private fun HubAction(label: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Box(
        modifier
            .defaultMinSize(minHeight = 48.dp)
            .background(Obsidian.SurfaceHigh, RoundedCornerShape(14.dp))
            .clickable { onClick() }
            .padding(vertical = 12.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(label, style = MaterialTheme.typography.titleMedium, color = Obsidian.Text)
    }
}

private fun clock(epochMs: Long): String =
    java.time.Instant.ofEpochMilli(epochMs)
        .atZone(ZoneId.systemDefault())
        .format(DateTimeFormatter.ofPattern("HH:mm:ss"))

private fun uptime(seconds: Long?): String {
    if (seconds == null || seconds <= 0) return "â€”"
    val days = seconds / 86400
    val hours = (seconds % 86400) / 3600
    val minutes = (seconds % 3600) / 60
    return when {
        days > 0 -> "${days}d ${hours}h ${minutes}m"
        hours > 0 -> "${hours}h ${minutes}m"
        else -> "${minutes}m"
    }
}

private fun isoTime(iso: String?): String {
    if (iso.isNullOrBlank()) return "â€”"
    return runCatching {
        OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault())
            .format(DateTimeFormatter.ofPattern("dd.MM HH:mm"))
    }.getOrElse { iso.take(16).replace('T', ' ') }
}

private fun fmt(value: Double): String = String.format(java.util.Locale.US, "%.1f", value)

private fun cap(vm: AppViewModel): String =
    vm.bootstrap?.dailyRequestCap?.let { " / $it" } ?: ""
