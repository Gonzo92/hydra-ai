package net.hydra.assistant.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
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

@Composable
fun ConnectScreen(vm: AppViewModel) {
    var server by remember { mutableStateOf(vm.serverUrl) }
    var pin by remember { mutableStateOf(vm.pin) }
    var insecure by remember { mutableStateOf(vm.insecure) }
    var name by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    var advanced by remember { mutableStateOf(false) }

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .imePadding()
            .padding(horizontal = 22.dp, vertical = 32.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Spacer(Modifier.height(24.dp))
        OrbGlyph()
        Spacer(Modifier.height(22.dp))
        Text(
            "HYDRA",
            style = MaterialTheme.typography.displaySmall,
            color = Obsidian.Text,
        )
        Spacer(Modifier.height(8.dp))
        Text(
            "Prywatny asystent na Twoim Raspberry Pi",
            style = MaterialTheme.typography.bodyMedium,
            color = Obsidian.Muted,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(34.dp))

        ObsidianPanel {
            Column {
                SectionLabel("Serwer")
                HydraField(
                    value = server,
                    onValueChange = { server = it },
                    placeholder = "https://hydra.taild490a1.ts.net",
                    keyboardType = androidx.compose.ui.text.input.KeyboardType.Uri,
                )
                Spacer(Modifier.height(6.dp))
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
                Button(
                    onClick = { vm.saveServer(server, pin, insecure) },
                    modifier = Modifier.fillMaxWidth().height(50.dp),
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Obsidian.Text,
                        contentColor = Obsidian.Bg,
                    ),
                ) {
                    Text("Połącz", style = MaterialTheme.typography.titleMedium)
                }
                Spacer(Modifier.height(8.dp))
                Text(
                    "Sprawdza połączenie i stan sesji.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Dim,
                )
            }
        }

        Spacer(Modifier.height(16.dp))

        ObsidianPanel {
            Column {
                SectionLabel("Profil")
                Text(
                    if (vm.enrollmentAllowed)
                        "Sieć domowa: możesz utworzyć nowy profil bez kodu."
                    else "Zdalnie: potrzebny jednorazowy kod parowania z istniejącego profilu.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                )
                Spacer(Modifier.height(14.dp))
                HydraField(
                    value = name,
                    onValueChange = { name = it },
                    placeholder = "Nazwa wyświetlana",
                    capitalization = KeyboardCapitalization.Words,
                )
                Spacer(Modifier.height(10.dp))
                HydraField(
                    value = code,
                    onValueChange = { code = it.uppercase() },
                    placeholder = "Kod parowania (8 znaków)",
                    capitalization = KeyboardCapitalization.Characters,
                )
                Spacer(Modifier.height(16.dp))
                Button(
                    onClick = { vm.onboard(name, code) },
                    enabled = !vm.busy && name.isNotBlank() && (code.isNotBlank() || vm.enrollmentAllowed),
                    modifier = Modifier.fillMaxWidth().height(50.dp),
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Obsidian.SurfaceHigh,
                        contentColor = Obsidian.Text,
                    ),
                ) {
                    Text(
                        if (code.isNotBlank()) "Połącz kodem" else "Utwórz profil",
                        style = MaterialTheme.typography.titleMedium,
                    )
                }
            }
        }

        if (vm.busy) {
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
            "Zero kosztów · dane zostają na urządzeniu",
            style = MaterialTheme.typography.labelSmall,
            color = Obsidian.Dim,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(24.dp))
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
        drawCircle(color = Obsidian.Border, radius = r * 0.92f, style = androidx.compose.ui.graphics.drawscope.Stroke(1.5f))
        drawCircle(color = Obsidian.Dim, radius = r * 0.62f, style = androidx.compose.ui.graphics.drawscope.Stroke(1f))
        drawCircle(color = Obsidian.Text, radius = r * 0.16f)
    }
}
