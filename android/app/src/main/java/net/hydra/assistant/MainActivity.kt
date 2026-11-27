package net.hydra.assistant

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.viewmodel.compose.viewModel
import net.hydra.assistant.ui.ChatListScreen
import net.hydra.assistant.ui.ChatScreen
import net.hydra.assistant.ui.ConnectScreen
import net.hydra.assistant.ui.HomeScreen
import net.hydra.assistant.ui.HydraBottomBar
import net.hydra.assistant.ui.HydraTheme
import net.hydra.assistant.ui.Obsidian
import net.hydra.assistant.ui.SettingsScreen
import net.hydra.assistant.ui.SplashScreen
import net.hydra.assistant.vm.AppViewModel
import net.hydra.assistant.vm.Phase

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            HydraTheme {
                Box(Modifier.fillMaxSize()) {
                    HydraRoot()
                }
            }
        }
    }
}

enum class Tab { HOME, CHATS, SETTINGS }

@Composable
private fun HydraRoot(vm: AppViewModel = viewModel()) {
    var tab by remember { mutableStateOf(Tab.HOME) }
    var chatOpen by remember { mutableStateOf(false) }

    when (vm.phase) {
        Phase.BOOTING -> SplashScreen()
        Phase.NO_SERVER -> ConnectScreen(vm)
        Phase.ERROR -> if (vm.hasSession) SettingsScreen(vm) else ConnectScreen(vm)
        Phase.NEEDS_ONBOARDING -> ConnectScreen(vm)
        Phase.READY -> {
            if (chatOpen && vm.currentId != null) {
                ChatScreen(vm = vm, onBack = { chatOpen = false })
            } else {
                Scaffold(
                    containerColor = Obsidian.Bg,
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
                            Tab.SETTINGS -> SettingsScreen(vm)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ChatShellFallback(vm: AppViewModel) {
    SettingsScreen(vm)
}
