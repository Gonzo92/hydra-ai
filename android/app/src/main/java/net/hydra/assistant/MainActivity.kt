package net.hydra.assistant

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.Scaffold
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.viewmodel.compose.viewModel
import net.hydra.assistant.ui.ChatListScreen
import net.hydra.assistant.ui.AdminScreen
import net.hydra.assistant.ui.AutomationsScreen
import net.hydra.assistant.ui.ChatScreen
import net.hydra.assistant.ui.ConnectScreen
import net.hydra.assistant.ui.HomeScreen
import net.hydra.assistant.ui.HydraBottomBar
import net.hydra.assistant.ui.HydraTheme
import net.hydra.assistant.ui.Obsidian
import net.hydra.assistant.ui.SettingsScreen
import net.hydra.assistant.ui.VoiceModeScreen
import net.hydra.assistant.ui.SplashScreen
import net.hydra.assistant.vm.AppViewModel
import net.hydra.assistant.vm.Phase

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerForActivityResult(ActivityResultContracts.RequestPermission()) { }
                .launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        net.hydra.assistant.notify.NativeNotifications.ensureChannels(this)
        if (net.hydra.assistant.widget.WidgetUpdater.needsRefresh(this)) {
            net.hydra.assistant.widget.WidgetUpdater.refresh(this)
        }
        intent.getLongExtra("hydra_notification", 0L).takeIf { it > 0 }?.let { id ->
            net.hydra.assistant.notify.NativeNotifications.markAcknowledged(this, id)
        }
        setContent {
            HydraTheme {
                // A single source of truth for system insets: status bar, cutout,
                // navigation bar and IME. Screens below never add bar padding of
                // their own, which is what caused the toolbar to slide under the
                // clock and the back button to become untappable.
                Box(
                    Modifier
                        .fillMaxSize()
                        .background(Obsidian.Bg)
                        .windowInsetsPadding(WindowInsets.safeDrawing)
                ) {
                    HydraRoot(initialTab = if (intent.getStringExtra("hydra_open") == "automations") Tab.AUTOMATIONS else Tab.HOME)
                }
            }
        }
    }
}

enum class Tab { HOME, CHATS, AUTOMATIONS, SETTINGS }

@Composable
private fun HydraRoot(
    initialTab: Tab = Tab.HOME,
    vm: AppViewModel = viewModel(),
) {
    var tab by remember { mutableStateOf(initialTab) }
    var chatOpen by remember { mutableStateOf(false) }
    var adminOpen by remember { mutableStateOf(false) }
    var voiceOpen by remember { mutableStateOf(false) }

    // Native back gesture / system back: leave the chat first, then return to
    // Home, and only then let Android close the activity.
    BackHandler(enabled = voiceOpen) { voiceOpen = false }
    BackHandler(enabled = adminOpen) { adminOpen = false }
    BackHandler(enabled = chatOpen) { chatOpen = false }
    BackHandler(enabled = !chatOpen && tab != Tab.HOME) { tab = Tab.HOME }

    when (vm.phase) {
        Phase.BOOTING -> SplashScreen()
        Phase.NO_SERVER -> ConnectScreen(vm)
        Phase.ERROR -> if (vm.hasSession) SettingsScreen(vm) else ConnectScreen(vm)
        Phase.NEEDS_ONBOARDING -> ConnectScreen(vm)
        Phase.READY -> {
            if (adminOpen) {
                AdminScreen(vm = vm, onBack = { adminOpen = false })
            } else if (voiceOpen && vm.currentId != null) {
                VoiceModeScreen(vm = vm, onClose = { voiceOpen = false })
            } else if (chatOpen && vm.currentId != null) {
                ChatScreen(vm = vm, onBack = { chatOpen = false }, onOpenVoice = { voiceOpen = true })
            } else {
                Scaffold(
                    containerColor = Obsidian.Bg,
                    // Insets are already applied at the root; letting Scaffold
                    // add systemBars again would double the padding.
                    contentWindowInsets = WindowInsets(0, 0, 0, 0),
                    bottomBar = {
                        HydraBottomBar(
                            tab = tab,
                            onSelect = { tab = it },
                            onNewChat = {
                                vm.newConversation {
                                    chatOpen = true
                                }
                            },
                        )
                    },
                ) { pad ->
                    Box(Modifier.padding(pad)) {
                        when (tab) {
                            Tab.HOME -> HomeScreen(
                                vm = vm,
                                onOpenChat = { id ->
                                    vm.openConversation(id)
                                    chatOpen = true
                                },
                                onNewChat = { vm.newConversation { chatOpen = true } },
                                onOpenChats = { tab = Tab.CHATS },
                            )
                            Tab.CHATS -> ChatListScreen(
                                vm = vm,
                                onOpenChat = { id ->
                                    vm.openConversation(id)
                                    chatOpen = true
                                },
                            )
                            Tab.AUTOMATIONS -> AutomationsScreen(vm)
                            Tab.SETTINGS -> SettingsScreen(vm, onOpenAdmin = { adminOpen = true })
                        }
                    }
                }
            }
        }
    }
}
