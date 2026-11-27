package net.hydra.assistant.ui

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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import net.hydra.assistant.vm.AppViewModel

private enum class Step { SERVER, CHOOSE, NEW_PROFILE, PAIR }

@Composable
fun ConnectScreen(vm: AppViewModel) {
    var step by remember { mutableStateOf(Step.SERVER) }
    var server by remember { mutableStateOf(vm.serverUrl) }
    var pin by remember { mutableStateOf(vm.pin) }
    var insecure by remember { mutableStateOf(vm.insecure) }
    var advanced by remember { mutableStateOf(false) }
    var name by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }

    val status = vm.status

    // A successful check moves the user to the decision step.
    androidx.compose.runtime.LaunchedEffect(status, step) {
        if (step == Step.SERVER && status != null) step = Step.CHOOSE
    }

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 22.dp, vertical = 24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        if (step == Step.SERVER) {
            Spacer(Modifier.height(20.dp))
            OrbGlyph()
            Spacer(Modifier.height(20.dp))
            Text("HYDRA", style = MaterialTheme.typography.displaySmall, color = Obsidian.Text)
            Spacer(Modifier.height(8.dp))
            Text(
                "Połącz się z własną instalacją HYDRA",
                style = MaterialTheme.typography.bodyMedium,
                color = Obsidian.Muted,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(28.dp))

            ObsidianPanel {
                Column {
                    SectionLabel("Adres serwera")
                    HydraField(
                        value = server,
                        onValueChange = { server = it },
                        placeholder = "https://adres-twojego-serwera",
                        keyboardType = androidx.compose.ui.text.input.KeyboardType.Uri,
                    )
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "Adres LAN (http://192.168.x.x:8080) albo nazwa tailnet (https://…ts.net).",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Dim,
                    )
                    Spacer(Modifier.height(4.dp))
                    TextButton(onClick = { advanced = !advanced }) {
                        Text(
                            if (advanced) "Ukryj ustawienia TLS" else "Ustawienia TLS",
                            color = Obsidian.Muted,
                            style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                    if (advanced) {
                        HydraField(
                            value = pin,
                            onValueChange = { pin = it },
                            placeholder = "Odcisk SHA-256 certyfikatu (opcjonalnie)",
                        )
                        Spacer(Modifier.height(10.dp))
                        Row(
                            Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(
                                "Akceptuj certyfikat LAN bez weryfikacji",
                                style = MaterialTheme.typography.bodyMedium,
                                color = Obsidian.Muted,
                                modifier = Modifier.padding(end = 12.dp),
                            )
                            Switch(
                                checked = insecure,
                                onCheckedChange = { insecure = it },
                                colors = SwitchDefaults.colors(
                                    checkedThumbColor = Obsidian.Bg,
                                    checkedTrackColor = Obsidian.Text,
                                    uncheckedThumbColor = Obsidian.Muted,
                                    uncheckedTrackColor = Obsidian.SurfaceHigh,
                                ),
                            )
                        }
                        if (insecure) {
                            Text(
                                "Tryb bez weryfikacji jest przeznaczony wyłącznie do sieci domowej.",
                                style = MaterialTheme.typography.bodyMedium,
                                color = Obsidian.Danger,
                            )
                        }
                    }
                    Spacer(Modifier.height(14.dp))
                    PrimaryButton(
                        label = if (vm.checking) "Sprawdzam…" else "Sprawdź połączenie",
                        enabled = !vm.checking && server.isNotBlank(),
                    ) { vm.checkServer(server, pin, insecure) }
                }
            }
        }

        if (step != Step.SERVER) {
            Spacer(Modifier.height(26.dp))
            Text(
                "Połączono",
                style = MaterialTheme.typography.labelSmall,
                color = Obsidian.Dim,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                vm.serverUrl.removePrefix("https://").removePrefix("http://"),
                style = MaterialTheme.typography.titleMedium,
                color = Obsidian.Text,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(4.dp))
            Text(
                statusLine(vm),
                style = MaterialTheme.typography.bodyMedium,
                color = if (status?.compatible == true) Obsidian.Ok else Obsidian.Danger,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                vm.api.describeTls(),
                style = MaterialTheme.typography.labelSmall,
                color = Obsidian.Dim,
            )
        }

        if (step == Step.CHOOSE) {
            Spacer(Modifier.height(26.dp))
            SectionLabel("Jak chcesz zacząć?")
            ChoiceCard(
                title = "Nowy profil",
                subtitle = if (status?.registrationOpen != true)
                    "Administrator wyłączył tworzenie profili."
                else if (status?.enrollmentAllowed == true)
                    "Utwórz osobny profil na tym urządzeniu. Bez e-maila i hasła."
                else
                    "Wymaga jednorazowego kodu zaproszenia od administratora.",
                enabled = vm.canCreateProfile,
            ) {
                code = ""
                step = Step.NEW_PROFILE
            }
            Spacer(Modifier.height(10.dp))
            ChoiceCard(
                title = "Mam już profil",
                subtitle = "Podłącz to urządzenie kodem parowania. Historia i pamięć zostają wspólne.",
                enabled = true,
            ) {
                code = ""
                step = Step.PAIR
            }
            Spacer(Modifier.height(16.dp))
            TextButton(onClick = {
                vm.resetServer()
                step = Step.SERVER
            }) {
                Text("Zmień serwer", color = Obsidian.Muted, style = MaterialTheme.typography.bodyMedium)
            }
        }

        if (step == Step.NEW_PROFILE) {
            Spacer(Modifier.height(24.dp))
            ObsidianPanel {
                Column {
                    SectionLabel("Nowy profil")
                    Text(
                        "Bez e-maila, hasła i odcisku urządzenia. Profil dostaje własny " +
                            "identyfikator, rozmowy, pamięć i zadania.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                    Spacer(Modifier.height(14.dp))
                    HydraField(
                        value = name,
                        onValueChange = { name = it },
                        placeholder = "Twoja nazwa (np. Mateusz)",
                        capitalization = KeyboardCapitalization.Words,
                    )
                    Spacer(Modifier.height(10.dp))
                    HydraField(
                        value = code,
                        onValueChange = { code = it.uppercase() },
                        placeholder = if (status?.enrollmentAllowed == true)
                            "Kod zaproszenia (opcjonalny w sieci domowej)"
                        else "Kod zaproszenia od administratora",
                        capitalization = KeyboardCapitalization.Characters,
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        enrollmentHint(vm),
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Dim,
                    )
                    Spacer(Modifier.height(16.dp))
                    PrimaryButton(
                        label = "Utwórz profil",
                        enabled = !vm.busy && name.isNotBlank() &&
                            (vm.canCreateProfile && (status?.enrollmentAllowed == true || code.isNotBlank())),
                    ) { vm.onboard(name, code) }
                    Spacer(Modifier.height(6.dp))
                    TextButton(onClick = { step = Step.CHOOSE }) {
                        Text("Wróć", color = Obsidian.Muted, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
        }

        if (step == Step.PAIR) {
            Spacer(Modifier.height(24.dp))
            ObsidianPanel {
                Column {
                    SectionLabel("Istniejący profil")
                    Text(
                        "Wygeneruj kod w HYDRA na urządzeniu, które ma już Twój profil " +
                            "(Ustawienia → Kod parowania). Kod jest jednorazowy i ważny 10 minut.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                    Spacer(Modifier.height(14.dp))
                    HydraField(
                        value = code,
                        onValueChange = { code = it.uppercase() },
                        placeholder = "Kod parowania (8 znaków)",
                        capitalization = KeyboardCapitalization.Characters,
                    )
                    Spacer(Modifier.height(10.dp))
                    HydraField(
                        value = name,
                        onValueChange = { name = it },
                        placeholder = "Nazwa (opcjonalnie, dla nowego profilu)",
                        capitalization = KeyboardCapitalization.Words,
                    )
                    Spacer(Modifier.height(16.dp))
                    PrimaryButton(
                        label = "Połącz z profilem",
                        enabled = !vm.busy && code.isNotBlank(),
                    ) { vm.onboard(name, code) }
                    Spacer(Modifier.height(6.dp))
                    TextButton(onClick = { step = Step.CHOOSE }) {
                        Text("Wróć", color = Obsidian.Muted, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
        }

        if (vm.busy || vm.checking) {
            Spacer(Modifier.height(20.dp))
            CircularProgressIndicator(
                color = Obsidian.Text,
                strokeWidth = 2.dp,
                modifier = Modifier.size(22.dp),
            )
        }

        vm.message?.let { text ->
            Spacer(Modifier.height(18.dp))
            Text(
                text,
                style = MaterialTheme.typography.bodyMedium,
                color = Obsidian.Danger,
                textAlign = TextAlign.Center,
            )
        }

        Spacer(Modifier.height(28.dp))
        Text(
            "Zero kosztów · dane zostają na Twoim serwerze",
            style = MaterialTheme.typography.labelSmall,
            color = Obsidian.Dim,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun PrimaryButton(label: String, enabled: Boolean, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier
            .fillMaxWidth()
            .height(50.dp),
        shape = RoundedCornerShape(14.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = Obsidian.Text,
            contentColor = Obsidian.Bg,
            disabledContainerColor = Obsidian.SurfaceHigh,
            disabledContentColor = Obsidian.Dim,
        ),
    ) {
        Text(label, style = MaterialTheme.typography.titleMedium)
    }
}

@Composable
private fun ChoiceCard(title: String, subtitle: String, enabled: Boolean, onClick: () -> Unit) {
    ObsidianPanel(padding = androidx.compose.foundation.layout.PaddingValues(16.dp)) {
        Column(
            Modifier
                .fillMaxWidth()
                .defaultMinSize(minHeight = 64.dp)
                .clickable(enabled = enabled) { onClick() }
        ) {
            Text(
                title,
                style = MaterialTheme.typography.titleMedium,
                color = if (enabled) Obsidian.Text else Obsidian.Dim,
            )
            Spacer(Modifier.height(4.dp))
            Text(
                subtitle,
                style = MaterialTheme.typography.bodyMedium,
                color = if (enabled) Obsidian.Muted else Obsidian.Dim,
            )
        }
    }
}

private fun statusLine(vm: AppViewModel): String {
    val status = vm.status ?: return "brak danych o serwerze"
    val api = status.api
    if (api == null) return "starszy serwer HYDRA (brak informacji o API)"
    if (!status.compatible) return "niekompatybilna wersja API ${api.version}"
    return "HYDRA API v${api.version} · ${api.name}"
}

private fun enrollmentHint(vm: AppViewModel): String {
    val status = vm.status ?: return ""
    return when {
        status.enrollmentAllowed -> "Jesteś w sieci domowej – kod nie jest wymagany."
        status.registrationOpen -> "Zdalnie: poproś administratora o kod zaproszenia (INV-…)."
        else -> "Administrator wyłączył tworzenie nowych profili."
    }
}

@Composable
fun HydraField(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    keyboardType: androidx.compose.ui.text.input.KeyboardType =
        androidx.compose.ui.text.input.KeyboardType.Text,
    capitalization: KeyboardCapitalization = KeyboardCapitalization.None,
    singleLine: Boolean = true,
    minLines: Int = 1,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        placeholder = { Text(placeholder, color = Obsidian.Dim) },
        singleLine = singleLine,
        minLines = minLines,
        shape = RoundedCornerShape(14.dp),
        textStyle = MaterialTheme.typography.bodyLarge,
        keyboardOptions = KeyboardOptions(
            keyboardType = keyboardType,
            capitalization = capitalization,
            imeAction = ImeAction.Next,
        ),
        colors = OutlinedTextFieldDefaults.colors(
            focusedBorderColor = Obsidian.Muted,
            unfocusedBorderColor = Obsidian.Border,
            cursorColor = Obsidian.Text,
            focusedContainerColor = Obsidian.SurfaceHigh,
            unfocusedContainerColor = Obsidian.SurfaceHigh,
            focusedTextColor = Obsidian.Text,
            unfocusedTextColor = Obsidian.Text,
        ),
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
fun OrbGlyph() {
    androidx.compose.foundation.Canvas(Modifier.size(78.dp)) {
        val r = size.minDimension / 2f
        drawCircle(
            color = Obsidian.Border,
            radius = r * 0.92f,
            style = androidx.compose.ui.graphics.drawscope.Stroke(1.5f)
        )
        drawCircle(
            color = Obsidian.Dim,
            radius = r * 0.62f,
            style = androidx.compose.ui.graphics.drawscope.Stroke(1f)
        )
        drawCircle(color = Obsidian.Text, radius = r * 0.16f)
    }
}
