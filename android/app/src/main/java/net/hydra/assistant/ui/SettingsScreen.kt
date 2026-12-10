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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.hydra.assistant.vm.AppViewModel
import net.hydra.assistant.voice.SpeechPlayer
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.platform.LocalContext

@Composable
fun SettingsScreen(
    vm: AppViewModel,
    onOpenAdmin: () -> Unit = {},
    onOpenAutomations: () -> Unit = {},
    onLanguageChange: (AppLang) -> Unit = {},
) {
    var server by remember { mutableStateOf(vm.serverUrl) }
    var pin by remember { mutableStateOf(vm.pin) }
    var insecure by remember { mutableStateOf(vm.insecure) }
    var pairCode by remember { mutableStateOf<String?>(null) }
    var confirmLogout by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) { vm.loadDevices() }

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 18.dp),
    ) {
        Spacer(Modifier.height(24.dp))
        Text("Ustawienia", style = MaterialTheme.typography.headlineSmall, color = Obsidian.Text)

        Spacer(Modifier.height(18.dp))
        SectionLabel("Język aplikacji")
        ObsidianPanel {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "Interfejs aplikacji",
                    style = MaterialTheme.typography.bodyLarge,
                    color = Obsidian.Text,
                )
                Spacer(Modifier.weight(1f))
                listOf(AppLang.EN to "English", AppLang.PL to "Polski").forEach { (lang, label) ->
                    Text(
                        label,
                        style = MaterialTheme.typography.bodyMedium,
                        color = if (Lang.current == lang) Obsidian.Text else Obsidian.Dim,
                        modifier = Modifier
                            .padding(start = 12.dp)
                            .clickable { onLanguageChange(lang) }
                            .padding(vertical = 8.dp),
                    )
                }
            }
        }

        Spacer(Modifier.height(20.dp))
        SectionLabel("Profil")
        ObsidianPanel {
            Column {
                KeyValueRow("Konto", vm.bootstrap?.user?.username ?: "—")
                Spacer(Modifier.height(8.dp))
                KeyValueRow("Nazwa", vm.bootstrap?.user?.displayName ?: "—")
                Spacer(Modifier.height(8.dp))
                KeyValueRow("Rola", vm.bootstrap?.user?.role ?: "—")
                Spacer(Modifier.height(8.dp))
                KeyValueRow(
                    "Zapytania dziś",
                    "${vm.bootstrap?.requestsToday ?: 0}" +
                        (vm.bootstrap?.dailyRequestCap?.let { " / $it" } ?: "")
                )
            }
        }

        if (vm.isAdmin) {
            Spacer(Modifier.height(18.dp))
            SectionLabel("Administracja")
            ObsidianPanel {
                Column(
                    Modifier
                        .fillMaxWidth()
                        .clickable { onOpenAdmin() }
                        .padding(vertical = 4.dp)
                ) {
                    Text("Panel administratora", style = MaterialTheme.typography.bodyLarge, color = Obsidian.Text)
                    Text(
                        "Użytkownicy, kody zaproszeń, urządzenia, rejestracja.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                }
            }
        }

        Spacer(Modifier.height(18.dp))
        SectionLabel("Automatyzacje")
        ObsidianPanel {
            Column(
                Modifier
                    .fillMaxWidth()
                    .clickable { onOpenAutomations() }
                    .padding(vertical = 4.dp)
            ) {
                Text("Zadania i harmonogramy", style = MaterialTheme.typography.bodyLarge, color = Obsidian.Text)
                Text(
                    "Automatyzacje hosta, kolejka i historia uruchomień.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                )
            }
        }

        Spacer(Modifier.height(18.dp))
        SectionLabel("Głos")
        val context = LocalContext.current
        val player = remember { SpeechPlayer(context) }
        var voiceList by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
        var playerReady by remember { mutableStateOf(false) }
        DisposableEffect(vm.profileLanguage) {
            player.init { ready ->
                playerReady = ready
                if (ready) {
                    player.configure(vm.profileLanguage, vm.voiceSpeed, vm.voicePitch, vm.ttsVoice)
                    voiceList = player.voices()
                }
            }
            onDispose { player.shutdown() }
        }
        ObsidianPanel {
            Column {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text("Język rozmowy", style = MaterialTheme.typography.bodyLarge, color = Obsidian.Text)
                    Spacer(Modifier.weight(1f))
                    listOf("pl" to "Polski", "en" to "English").forEach { (code, label) ->
                        Text(
                            label,
                            style = MaterialTheme.typography.bodyMedium,
                            color = if (vm.profileLanguage == code) Obsidian.Text else Obsidian.Dim,
                            modifier = Modifier
                                .padding(start = 12.dp)
                                .clickable { vm.updateProfileLanguage(code) }
                                .padding(vertical = 8.dp),
                        )
                    }
                }
                DividerLine(Modifier.padding(vertical = 8.dp))
                Text(
                    "Tempo mowy: ${Lang.decimal(vm.voiceSpeed)}×",
                    style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted,
                )
                Slider(
                    value = vm.voiceSpeed,
                    onValueChange = { vm.updateVoiceSpeed(it) },
                    valueRange = 0.5f..2.0f,
                    steps = 5,
                    colors = SliderDefaults.colors(
                        thumbColor = Obsidian.Text, activeTrackColor = Obsidian.Text,
                        inactiveTrackColor = Obsidian.SurfaceHigh,
                    ),
                )
                Text(
                    "Wysokość głosu: ${Lang.decimal(vm.voicePitch)}",
                    style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted,
                )
                Slider(
                    value = vm.voicePitch,
                    onValueChange = { vm.updateVoicePitch(it) },
                    valueRange = 0.6f..1.6f,
                    steps = 4,
                    colors = SliderDefaults.colors(
                        thumbColor = Obsidian.Text, activeTrackColor = Obsidian.Text,
                        inactiveTrackColor = Obsidian.SurfaceHigh,
                    ),
                )
                Text(
                    "Koniec mowy po ${vm.vadSilenceMs} ms ciszy",
                    style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted,
                )
                Slider(
                    value = vm.vadSilenceMs.toFloat(),
                    onValueChange = { vm.updateVadSilence(it.toInt()) },
                    valueRange = 600f..2500f,
                    steps = 8,
                    colors = SliderDefaults.colors(
                        thumbColor = Obsidian.Text, activeTrackColor = Obsidian.Text,
                        inactiveTrackColor = Obsidian.SurfaceHigh,
                    ),
                )
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "Czytaj odpowiedzi automatycznie",
                        style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted,
                        modifier = Modifier.weight(1f),
                    )
                    Switch(
                        checked = vm.autoSpeak,
                        onCheckedChange = { vm.updateAutoSpeak(it) },
                        colors = SwitchDefaults.colors(
                            checkedThumbColor = Obsidian.Bg, checkedTrackColor = Obsidian.Text,
                            uncheckedThumbColor = Obsidian.Muted,
                            uncheckedTrackColor = Obsidian.SurfaceHigh,
                        ),
                    )
                }
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            "Automatyczne przerywanie (niedostępne)",
                            style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted,
                        )
                        Text(
                            "Wymaga sprawnego AEC. Na tym telefonie mikrofon jest wyciszany " +
                                "podczas odtwarzania — używaj przycisku Przerwij.",
                            style = MaterialTheme.typography.labelSmall, color = Obsidian.Dim,
                        )
                    }
                    Switch(
                        checked = false,
                        enabled = false,
                        onCheckedChange = { },
                        colors = SwitchDefaults.colors(
                            checkedThumbColor = Obsidian.Bg, checkedTrackColor = Obsidian.Text,
                            uncheckedThumbColor = Obsidian.Muted,
                            uncheckedTrackColor = Obsidian.SurfaceHigh,
                        ),
                    )
                }
                if (vm.bargeInEnabled) {
                    Text(
                        "Czułość przerwania: ${Lang.decimal(vm.bargeSensitivity)}×",
                        style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted,
                    )
                    Slider(
                        value = vm.bargeSensitivity,
                        onValueChange = { vm.updateBargeSensitivity(it) },
                        valueRange = 0.6f..1.6f,
                        steps = 4,
                        colors = SliderDefaults.colors(
                            thumbColor = Obsidian.Text, activeTrackColor = Obsidian.Text,
                            inactiveTrackColor = Obsidian.SurfaceHigh,
                        ),
                    )
                }
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "Długość odpowiedzi",
                        style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted,
                        modifier = Modifier.weight(1f),
                    )
                    listOf("short" to "krótka", "normal" to "zwykła", "detailed" to "szersza")
                        .forEach { (key, label) ->
                            Text(
                                label,
                                style = MaterialTheme.typography.labelSmall,
                                color = if (vm.voiceLength == key) Obsidian.Text else Obsidian.Dim,
                                modifier = Modifier
                                    .padding(start = 10.dp)
                                    .clickable { vm.updateVoiceLength(key) }
                                    .padding(vertical = 8.dp),
                            )
                        }
                }
                if (voiceList.isNotEmpty()) {
                    DividerLine(Modifier.padding(vertical = 8.dp))
                    Text(
                        "Głosy zainstalowane (${voiceList.size})",
                        style = MaterialTheme.typography.labelSmall, color = Obsidian.Dim,
                    )
                    voiceList.take(6).forEach { (name, label) ->
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                label,
                                style = MaterialTheme.typography.bodyMedium,
                                color = if (vm.ttsVoice == name) Obsidian.Text else Obsidian.Muted,
                                modifier = Modifier.weight(1f),
                            )
                            Text(
                                "posłuchaj",
                                style = MaterialTheme.typography.labelSmall,
                                color = Obsidian.Dim,
                                modifier = Modifier
                                    .clickable {
                                        vm.updateTtsVoice(name)
                                        player.configure(vm.profileLanguage, vm.voiceSpeed,
                                                         vm.voicePitch, name)
                                        player.speak("Tak będzie brzmiała moja odpowiedź.")
                                    }
                                    .padding(8.dp),
                            )
                        }
                    }
                } else if (playerReady) {
                    Text(
                        "Brak dodatkowych głosów offline — używam domyślnego systemowego.",
                        style = MaterialTheme.typography.bodyMedium, color = Obsidian.Dim,
                    )
                }
            }
        }

        Spacer(Modifier.height(18.dp))
        SectionLabel("Pamięć")
        ObsidianPanel {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Pamięć trwała", style = MaterialTheme.typography.bodyLarge, color = Obsidian.Text)
                    Text(
                        "Asystent korzysta z zapisanych faktów i preferencji.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                }
                Spacer(Modifier.width(8.dp))
                Switch(
                    checked = vm.bootstrap?.memoryEnabled ?: false,
                    onCheckedChange = { vm.setMemoryEnabled(it) },
                    colors = SwitchDefaults.colors(
                        checkedThumbColor = Obsidian.Bg,
                        checkedTrackColor = Obsidian.Text,
                        uncheckedThumbColor = Obsidian.Muted,
                        uncheckedTrackColor = Obsidian.SurfaceHigh,
                    ),
                )
            }
        }

        Spacer(Modifier.height(18.dp))
        SectionLabel("Urządzenia")
        ObsidianPanel {
            Column {
                val devices = vm.devices?.devices.orEmpty()
                if (devices.isEmpty()) {
                    Text(
                        "Brak danych o urządzeniach.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Dim,
                    )
                } else {
                    devices.take(6).forEach { device ->
                        Row(
                            Modifier.fillMaxWidth().padding(vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    device.label?.ifBlank { "Urządzenie" } ?: "Urządzenie",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = if (device.revoked) Obsidian.Dim else Obsidian.Text,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    if (device.revoked) "unieważnione" else "aktywne · ${device.id.take(8)}",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = Obsidian.Dim,
                                )
                            }
                            if (!device.revoked) {
                                Text(
                                    "unieważnij",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = Obsidian.Muted,
                                    modifier = Modifier
                                        .clickable { vm.revokeDevice(device.id) }
                                        .padding(8.dp),
                                )
                            }
                        }
                    }
                }
                Spacer(Modifier.height(12.dp))
                Button(
                    onClick = { vm.createPairCode { pairCode = it } },
                    modifier = Modifier.fillMaxWidth().height(46.dp),
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Obsidian.SurfaceHigh,
                        contentColor = Obsidian.Text,
                    ),
                ) { Text("Kod parowania dla nowego urządzenia") }
            }
        }

        Spacer(Modifier.height(18.dp))
        SectionLabel("Połączenie")
        ObsidianPanel {
            Column {
                HydraField(
                    value = server,
                    onValueChange = { server = it },
                    placeholder = "https://hydra.taild490a1.ts.net",
                )
                Spacer(Modifier.height(10.dp))
                HydraField(
                    value = pin,
                    onValueChange = { pin = it },
                    placeholder = "Odcisk SHA-256 certyfikatu (opcjonalnie)",
                )
                Spacer(Modifier.height(10.dp))
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "Bez weryfikacji TLS (tylko LAN)",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                        modifier = Modifier.weight(1f),
                    )
                    Switch(
                        checked = insecure,
                        onCheckedChange = { insecure = it },
                        colors = SwitchDefaults.colors(
                            checkedThumbColor = Obsidian.Bg,
                            checkedTrackColor = Obsidian.Danger,
                            uncheckedThumbColor = Obsidian.Muted,
                            uncheckedTrackColor = Obsidian.SurfaceHigh,
                        ),
                    )
                }
                Spacer(Modifier.height(12.dp))
                Button(
                    onClick = { vm.saveServer(server, pin, insecure) },
                    modifier = Modifier.fillMaxWidth().height(46.dp),
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Obsidian.Text,
                        contentColor = Obsidian.Bg,
                    ),
                ) { Text("Zapisz i połącz ponownie") }
                Spacer(Modifier.height(6.dp))
                Text(vm.api.describeTls(), style = MaterialTheme.typography.labelSmall, color = Obsidian.Dim)
            }
        }

        Spacer(Modifier.height(18.dp))
        SectionLabel("Modele")
        ObsidianPanel {
            Column {
                val aliases = vm.bootstrap?.aliases.orEmpty()
                if (aliases.isEmpty()) {
                    Text("Brak danych.", style = MaterialTheme.typography.bodyMedium, color = Obsidian.Dim)
                } else {
                    aliases.forEach { alias ->
                        Row(
                            Modifier.fillMaxWidth().padding(vertical = 5.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(alias, style = MaterialTheme.typography.bodyMedium, color = Obsidian.Text)
                            if (alias == vm.selectedModel) {
                                Text("wybrany", style = MaterialTheme.typography.labelSmall, color = Obsidian.Muted)
                            }
                        }
                    }
                }
            }
        }

        Spacer(Modifier.height(20.dp))
        Text(
            "Wyloguj to urządzenie",
            style = MaterialTheme.typography.bodyMedium,
            color = Obsidian.Danger,
            modifier = Modifier
                .clickable { confirmLogout = true }
                .padding(vertical = 10.dp),
        )
        Spacer(Modifier.height(30.dp))
    }

    if (pairCode != null) {
        AlertDialog(
            onDismissRequest = { pairCode = null },
            title = { Text("Kod parowania", color = Obsidian.Text) },
            text = {
                Column {
                    Text(
                        pairCode ?: "",
                        style = MaterialTheme.typography.displaySmall,
                        color = Obsidian.Text,
                    )
                    Spacer(Modifier.height(10.dp))
                    Text(
                        "Wpisz ten kod na nowym urządzeniu w ciągu 10 minut. Jednorazowy.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = { pairCode = null }) { Text("Gotowe", color = Obsidian.Text) }
            },
            containerColor = Obsidian.Surface,
        )
    }

    if (confirmLogout) {
        AlertDialog(
            onDismissRequest = { confirmLogout = false },
            title = { Text("Wylogować urządzenie?", color = Obsidian.Text) },
            text = {
                Text(
                    "Usuwa lokalny token urządzenia. Profil i dane na serwerze pozostają nienaruszone.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    confirmLogout = false
                    vm.logoutLocal()
                }) { Text("Wyloguj", color = Obsidian.Danger) }
            },
            dismissButton = {
                TextButton(onClick = { confirmLogout = false }) { Text("Anuluj", color = Obsidian.Muted) }
            },
            containerColor = Obsidian.Surface,
        )
    }
}
