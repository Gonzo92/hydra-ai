package net.hydra.assistant.ui

import android.content.Intent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.hydra.assistant.vm.AppViewModel

@Composable
fun AdminScreen(vm: AppViewModel, onBack: () -> Unit) {
    var password by remember { mutableStateOf("") }
    var showCode by remember { mutableStateOf<String?>(null) }
    var confirmRevoke by remember { mutableStateOf<String?>(null) }
    val clipboard = LocalClipboardManager.current
    val context = LocalContext.current

    LaunchedEffect(Unit) { vm.loadAdmin() }

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 18.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 6.dp)) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Wróć", tint = Obsidian.Text)
            }
            Text("Administracja", style = MaterialTheme.typography.headlineSmall, color = Obsidian.Text)
        }

        if (!vm.adminUnlocked) {
            Spacer(Modifier.height(12.dp))
            ObsidianPanel {
                Column {
                    SectionLabel("Hasło administratora")
                    Text(
                        "Panel administracyjny wymaga hasła. Urządzenie sparowane z profilem " +
                            "administratora nie wystarcza — to celowe.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                    Spacer(Modifier.height(12.dp))
                    androidx.compose.material3.OutlinedTextField(
                        value = password,
                        onValueChange = { password = it },
                        placeholder = { Text("Hasło", color = Obsidian.Dim) },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        shape = RoundedCornerShape(14.dp),
                        colors = androidx.compose.material3.OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Obsidian.Muted,
                            unfocusedBorderColor = Obsidian.Border,
                            focusedContainerColor = Obsidian.SurfaceHigh,
                            unfocusedContainerColor = Obsidian.SurfaceHigh,
                            focusedTextColor = Obsidian.Text,
                            unfocusedTextColor = Obsidian.Text,
                            cursorColor = Obsidian.Text,
                        ),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(12.dp))
                    Button(
                        onClick = { vm.adminUnlock(password); password = "" },
                        enabled = !vm.adminBusy,
                        modifier = Modifier.fillMaxWidth().height(48.dp),
                        shape = RoundedCornerShape(14.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Obsidian.Text, contentColor = Obsidian.Bg,
                            disabledContainerColor = Obsidian.SurfaceHigh,
                            disabledContentColor = Obsidian.Dim,
                        ),
                    ) { Text("Odblokuj panel") }
                }
            }
        } else {
            Spacer(Modifier.height(14.dp))

            SectionLabel("Nowe profile")
            ObsidianPanel(padding = PaddingValues(14.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Rejestracja otwarta", style = MaterialTheme.typography.bodyLarge, color = Obsidian.Text)
                        Text(
                            "Gdy wyłączona, nowy profil powstanie tylko z kodu zaproszenia wydanego tutaj.",
                            style = MaterialTheme.typography.bodyMedium,
                            color = Obsidian.Muted,
                        )
                    }
                    Switch(
                        checked = vm.enrollment?.registrationOpen ?: true,
                        onCheckedChange = { vm.setRegistration(it) },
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
            SectionLabel("Kody zaproszeń")
            ObsidianPanel(padding = PaddingValues(14.dp)) {
                Column {
                    val invites = vm.enrollment?.invites.orEmpty().filter { it.usedAt == null }
                    if (invites.isEmpty()) {
                        Text(
                            "Brak aktywnych kodów.",
                            style = MaterialTheme.typography.bodyMedium,
                            color = Obsidian.Dim,
                        )
                    } else {
                        invites.forEach { invite ->
                            Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(
                                        invite.code,
                                        style = MaterialTheme.typography.titleMedium,
                                        color = if (invite.expired) Obsidian.Dim else Obsidian.Text,
                                    )
                                    Text(
                                        buildString {
                                            append("ważny do ").append(shortDateTime(invite.expiresAt))
                                            invite.label?.takeIf { it.isNotBlank() }?.let { append(" · ").append(it) }
                                        },
                                        style = MaterialTheme.typography.labelSmall,
                                        color = Obsidian.Dim,
                                    )
                                }
                                TextButton(onClick = { vm.revokeInvite(invite.code) }) {
                                    Text("Cofnij", color = Obsidian.Muted, style = MaterialTheme.typography.labelSmall)
                                }
                            }
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Button(
                        onClick = { vm.createInvite(24, "") { code -> showCode = code } },
                        enabled = !vm.adminBusy,
                        modifier = Modifier.fillMaxWidth().height(46.dp),
                        shape = RoundedCornerShape(14.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Obsidian.SurfaceHigh, contentColor = Obsidian.Text,
                        ),
                    ) { Text("Nowy kod (24 h)") }
                }
            }

            Spacer(Modifier.height(18.dp))
            SectionLabel("Użytkownicy")
            ObsidianPanel(padding = PaddingValues(14.dp)) {
                Column {
                    vm.adminUsersList.forEach { user ->
                        Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    user.displayName ?: user.username,
                                    style = MaterialTheme.typography.bodyLarge,
                                    color = if (user.enabled) Obsidian.Text else Obsidian.Dim,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    "${user.role} · ${user.username} · ${user.conversations} rozm.",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = Obsidian.Dim,
                                )
                            }
                            Switch(
                                checked = user.enabled,
                                onCheckedChange = { vm.setUserEnabled(user.id, it) },
                                colors = SwitchDefaults.colors(
                                    checkedThumbColor = Obsidian.Bg,
                                    checkedTrackColor = Obsidian.Text,
                                    uncheckedThumbColor = Obsidian.Muted,
                                    uncheckedTrackColor = Obsidian.SurfaceHigh,
                                ),
                            )
                        }
                    }
                }
            }

            Spacer(Modifier.height(18.dp))
            SectionLabel("Urządzenia")
            ObsidianPanel(padding = PaddingValues(14.dp)) {
                Column {
                    vm.adminDevicesList.filterNot { it.revoked }.forEach { device ->
                        Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    device.label?.take(48) ?: "Urządzenie",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = Obsidian.Text,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    "${device.username} · ${shortDateTime(device.lastSeen)}",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = Obsidian.Dim,
                                )
                            }
                            TextButton(onClick = { confirmRevoke = device.id }) {
                                Text("Unieważnij", color = Obsidian.Muted, style = MaterialTheme.typography.labelSmall)
                            }
                        }
                    }
                }
            }

            Spacer(Modifier.height(20.dp))
            Text(
                "Zablokuj panel",
                style = MaterialTheme.typography.bodyMedium,
                color = Obsidian.Danger,
                modifier = Modifier
                    .padding(vertical = 10.dp)
                    .fillMaxWidth()
                    .clickable { vm.adminLock() },
            )
            Spacer(Modifier.height(30.dp))
        }

        vm.message?.let { text ->
            Spacer(Modifier.height(12.dp))
            Text(text, style = MaterialTheme.typography.bodyMedium, color = Obsidian.Danger)
        }
    }

    if (showCode != null) {
        val code = showCode ?: ""
        AlertDialog(
            onDismissRequest = { showCode = null },
            title = { Text("Kod zaproszenia", color = Obsidian.Text) },
            text = {
                Column {
                    Text(code, style = MaterialTheme.typography.displaySmall, color = Obsidian.Text)
                    Spacer(Modifier.height(8.dp))
                    Text(
                        "Jednorazowy, ważny 24 h. Utworzy profil ze zwykłymi uprawnieniami.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = { clipboard.setText(AnnotatedString(code)) }) {
                    Text("Kopiuj", color = Obsidian.Text)
                }
            },
            dismissButton = {
                TextButton(onClick = {
                    val send = Intent(Intent.ACTION_SEND).apply {
                        type = "text/plain"
                        putExtra(Intent.EXTRA_TEXT, "Kod zaproszenia HYDRA: $code (ważny 24 h)")
                    }
                    context.startActivity(Intent.createChooser(send, "Udostępnij kod"))
                }) { Text("Udostępnij", color = Obsidian.Muted) }
            },
            containerColor = Obsidian.Surface,
        )
    }

    if (confirmRevoke != null) {
        AlertDialog(
            onDismissRequest = { confirmRevoke = null },
            title = { Text("Unieważnić urządzenie?", color = Obsidian.Text) },
            text = {
                Text(
                    "Urządzenie natychmiast straci dostęp. Można je ponownie podłączyć kodem parowania.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    confirmRevoke?.let { vm.revokeAnyDevice(it) }
                    confirmRevoke = null
                }) { Text("Unieważnij", color = Obsidian.Danger) }
            },
            dismissButton = {
                TextButton(onClick = { confirmRevoke = null }) { Text("Anuluj", color = Obsidian.Muted) }
            },
            containerColor = Obsidian.Surface,
        )
    }
}
