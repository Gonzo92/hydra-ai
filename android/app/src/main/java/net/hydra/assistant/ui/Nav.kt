package net.hydra.assistant.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Bolt
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import net.hydra.assistant.Tab
import net.hydra.assistant.ui.Obsidian

@Composable
fun HydraBottomBar(tab: Tab, onSelect: (Tab) -> Unit, onNewChat: () -> Unit) {
    Column {
        DividerLine()
        Row(
            Modifier
                .fillMaxWidth()
                .background(Obsidian.Bg)
                .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            BarItem("Start", Icons.Outlined.Home, tab == Tab.HOME) { onSelect(Tab.HOME) }
            BarItem("Czaty", Icons.Outlined.ChatBubbleOutline, tab == Tab.CHATS) { onSelect(Tab.CHATS) }
            Box(
                Modifier
                    .size(48.dp)
                    .clip(CircleShape)
                    .background(Obsidian.Text)
                    .clickable { onNewChat() },
                contentAlignment = Alignment.Center,
            ) {
                Icon(Icons.Outlined.Add, contentDescription = "Nowa rozmowa", tint = Obsidian.Bg)
            }
            BarItem("Auto", Icons.Outlined.Bolt, tab == Tab.AUTOMATIONS) { onSelect(Tab.AUTOMATIONS) }
            BarItem("Ustaw.", Icons.Outlined.Settings, tab == Tab.SETTINGS) { onSelect(Tab.SETTINGS) }
        }
    }
}

@Composable
private fun BarItem(label: String, icon: ImageVector, active: Boolean, onClick: () -> Unit) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
        modifier = Modifier
            .defaultMinSize(minWidth = 48.dp, minHeight = 48.dp)
            .clip(RoundedCornerShape(12.dp))
            .clickable { onClick() }
            .padding(horizontal = 6.dp, vertical = 6.dp),
    ) {
        Icon(
            icon,
            contentDescription = label,
            tint = if (active) Obsidian.Text else Obsidian.Muted,
            modifier = Modifier.size(22.dp),
        )
        Spacer(Modifier.height(3.dp))
        Text(
            label,
            style = MaterialTheme.typography.labelSmall,
            color = if (active) Obsidian.Text else Obsidian.Muted,
        )
    }
}

@Composable
fun SplashScreen() {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            OrbGlyph()
            Spacer(Modifier.height(20.dp))
            Text("HYDRA", style = MaterialTheme.typography.displaySmall, color = Obsidian.Text)
        }
    }
}
