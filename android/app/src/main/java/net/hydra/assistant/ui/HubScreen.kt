package net.hydra.assistant.ui

import android.content.Context
import android.provider.Settings
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.animateIntAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import net.hydra.assistant.vm.AppViewModel
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private val Warn = Color(0xFFE8C77F)

/** True unless the user turned Android animations off (accessibility/battery). */
private fun animationsEnabled(context: Context): Boolean = runCatching {
    val cr = context.contentResolver
    Settings.Global.getFloat(cr, Settings.Global.ANIMATOR_DURATION_SCALE) != 0f &&
        Settings.Global.getFloat(cr, Settings.Global.TRANSITION_ANIMATION_SCALE) != 0f
}.getOrDefault(true)

/**
 * Hub = "centrum dowodzenia". Every value is a fact from the host snapshot or a
 * phone sensor; missing data renders as "—" and is never replaced by a zero.
 */
@Composable
fun HubScreen(vm: AppViewModel, onOpenChat: () -> Unit) {
    val context = LocalContext.current
    val animations = remember { animationsEnabled(context) }
    var visible by remember { mutableStateOf(true) }
    DisposableEffect(Unit) {
        visible = true
        onDispose { visible = false }
    }

    val host = vm.host
    val phone = vm.phone
    val offline = vm.hostError != null
    val overall = when {
        host == null && vm.hostLoading -> "Łączenie"
        host == null && offline -> "Offline"
        host == null -> "Brak danych"
        !host.health.database.ok || !host.health.gateway.ok -> "Degraded"
        else -> "OK"
    }
    val overallColor = when (overall) {
        "OK" -> Obsidian.Ok
        "Degraded" -> Warn
        "Łączenie" -> Obsidian.Muted
        else -> Obsidian.Danger
    }
    val coreState = when {
        host == null && offline -> HydraState.ERROR
        host == null -> HydraState.IDLE
        offline -> HydraState.ERROR
        host.queuedTasks + host.runningTasks > 0 -> HydraState.WORKING
        else -> HydraState.IDLE
    }
    val intro = !vm.hubIntroPlayed && animations

    LaunchedEffect(Unit) {
        // The polling loop performs the first read; a second call here caused
        // duplicate points in the sparkline history right after a restart.
        vm.startHostPolling()
        if (intro) {
            delay(700)
            vm.hubIntroPlayed = true
        }
    }

    Box(Modifier.fillMaxSize()) {
        HubBackdrop(active = visible && animations)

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
                    Text(
                        "Centrum dowodzenia",
                        style = MaterialTheme.typography.headlineSmall,
                        color = Obsidian.Text,
                    )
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
                        "v" + (host?.version ?: "—"),
                        style = MaterialTheme.typography.labelSmall,
                        color = Obsidian.Dim,
                    )
                }
            }

            Spacer(Modifier.height(8.dp))
            HydraCore(state = coreState, animations = animations)

            Text(
                "Odczyt: " + (vm.hostUpdatedAt?.let { clock(it) } ?: "—") +
                    " · uptime " + uptime(host?.uptimeSeconds),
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
                        Text(
                            "Brak połączenia",
                            style = MaterialTheme.typography.titleMedium,
                            color = Obsidian.Danger,
                        )
                        Spacer(Modifier.height(2.dp))
                        Text(
                            if (host != null && vm.hostUpdatedAt != null)
                                "Ostatni udany odczyt: ${clock(vm.hostUpdatedAt!!)}. Pokazuję dane z tego odczytu."
                            else "Nie udało się odczytać stanu hosta. Spróbuj odświeżyć.",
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
                        modifier = Modifier.size(18.dp),
                        color = Obsidian.Muted,
                        strokeWidth = 2.dp,
                    )
                    Spacer(Modifier.width(10.dp))
                    Text(
                        "Pobieram status hosta…",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Obsidian.Muted,
                    )
                }
            } else {
                Spacer(Modifier.height(16.dp))
                SectionLabel("Usługi")
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    ServiceTile(
                        title = "Baza",
                        detail = if (host.health.database.ok)
                            (host.health.database.version ?: "PostgreSQL") else "błąd",
                        ok = host.health.database.ok,
                        modifier = Modifier.weight(1f),
                    )
                    ServiceTile(
                        title = "API (nginx)",
                        detail = if (host.health.gateway.ok) "odpowiada" else "brak trasy",
                        ok = host.health.gateway.ok,
                        modifier = Modifier.weight(1f),
                    )
                }
                Spacer(Modifier.height(10.dp))
                ServiceTile(
                    title = "Modele gotowe do trasy",
                    detail = host.health.gateway.eligibleModels.toString(),
                    ok = host.health.gateway.ok,
                    modifier = Modifier.fillMaxWidth(),
                )

                Spacer(Modifier.height(16.dp))
                SectionLabel("Zużycie")
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    StatTile(
                        label = "Zapytania dziś",
                        value = host.requestsToday,
                        suffix = vm.bootstrap?.dailyRequestCap?.let { " / $it" } ?: "",
                        index = 3,
                        play = intro,
                        animations = animations,
                        modifier = Modifier.weight(1f),
                    )
                    StatTile(
                        label = "Błędy dziś",
                        value = host.failuresToday,
                        color = if (host.failuresToday > 0) Obsidian.Danger else Obsidian.Text,
                        index = 4,
                        play = intro,
                        animations = animations,
                        modifier = Modifier.weight(1f),
                    )
                }
                Spacer(Modifier.height(10.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    StatTile(
                        label = "Kolejka",
                        value = host.queuedTasks,
                        suffix = " czeka · ${host.runningTasks} trwa",
                        index = 5,
                        play = intro,
                        animations = animations,
                        modifier = Modifier.weight(1f),
                    )
                    StatTile(
                        label = "Urządzenia",
                        value = host.devicesTotal,
                        index = 6,
                        play = intro,
                        animations = animations,
                        modifier = Modifier.weight(1f),
                    )
                }
                Spacer(Modifier.height(10.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    SparkTile(
                        label = "Latencja (ms)",
                        values = vm.latencyHistory.map { it.toFloat() },
                        index = 7,
                        play = intro,
                        animations = animations,
                        modifier = Modifier.weight(1f),
                    )
                    SparkTile(
                        label = "Zapytania w odczytach",
                        values = vm.requestsHistory.map { it.toFloat() },
                        bars = true,
                        index = 8,
                        play = intro,
                        animations = animations,
                        modifier = Modifier.weight(1f),
                    )
                }
                Spacer(Modifier.height(10.dp))
                val deviceName = deviceLabel(host.thisDevice.label)
                Text(
                    (if (deviceName == "to urządzenie") "To urządzenie" else "To urządzenie: $deviceName") +
                        " · ostatnie połączenie " + isoTime(host.thisDevice.lastSeen),
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Dim,
                )
            }

            Spacer(Modifier.height(16.dp))
            SectionLabel("Telefon")
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                RingTile(
                    label = "Bateria",
                    fraction = phone?.batteryPercent?.let { it / 100f },
                    text = phone?.batteryPercent?.let { "$it%" } ?: "—",
                    danger = (phone?.batteryPercent ?: 100) < 20,
                    warn = (phone?.batteryPercent ?: 100) < 30,
                    index = 0,
                    play = intro,
                    animations = animations,
                    modifier = Modifier.weight(1f),
                )
                val freePercent = phone?.let { p ->
                    p.freeGb?.let { free -> p.totalGb?.takeIf { it > 0.0 }?.let { total -> free / total } }
                }
                RingTile(
                    label = "Wolne miejsce",
                    fraction = freePercent?.toFloat(),
                    text = freePercent?.let { "${Math.round(it * 100)}%" }
                        ?: phone?.freeGb?.let { fmt(it) + " GB" } ?: "—",
                    note = phone?.let { p ->
                        if (p.freeGb != null && p.totalGb != null) fmt(p.freeGb) + " z " + fmt(p.totalGb) + " GB"
                        else null
                    },
                    danger = (freePercent ?: 1.0) < 0.10,
                    warn = (freePercent ?: 1.0) < 0.18,
                    index = 1,
                    play = intro,
                    animations = animations,
                    modifier = Modifier.weight(1f),
                )
            }
            Spacer(Modifier.height(10.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                RingTile(
                    label = "Temperatura",
                    fraction = phone?.batteryTempC?.let { (it / 60.0).toFloat() },
                    text = phone?.batteryTempC?.let { fmt(it) + " °C" } ?: "—",
                    danger = (phone?.batteryTempC ?: 0.0) > 40.0,
                    warn = (phone?.batteryTempC ?: 0.0) > 36.0,
                    index = 2,
                    play = intro,
                    animations = animations,
                    modifier = Modifier.weight(1f),
                )
                InfoTile(
                    label = "Sieć",
                    value = phone?.network ?: "—",
                    note = "Odczyt: " + (phone?.updatedAt?.let { clock(it) } ?: "—"),
                    index = 9,
                    play = intro,
                    animations = animations,
                    modifier = Modifier.weight(1f),
                )
            }

            Spacer(Modifier.height(18.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                HubAction("Odśwież", Modifier.weight(1f)) { vm.refreshHub() }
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
                        "Błąd częściowy: " + problems.joinToString(", ") +
                            ". Pozostałe kafelki pokazują dane, które host zwrócił.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = Warn,
                    )
                }
            }

            if (offline) {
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
}

// ------------------------------------------------------------------ backdrop

@Composable
private fun HubBackdrop(active: Boolean) {
    // One scan sweep every 8 s, stepped at 15 fps. The dot grid is drawn once
    // (it reads no state); the moving hairline is only translated on the
    // graphics layer, so no canvas is redrawn per frame.
    var phase by remember { mutableStateOf(0.35f) }
    LaunchedEffect(active) {
        if (!active) {
            phase = 0.35f
            return@LaunchedEffect
        }
        val start = withFrameNanos { it }
        while (isActive) {
            withFrameNanos { now ->
                val raw = ((now - start) % 8_000_000_000L) / 8_000_000_000f
                val stepped = kotlin.math.floor(raw * 15f) / 15f
                if (stepped != phase) phase = stepped
            }
        }
    }
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val heightPx = constraints.maxHeight.toFloat()
        Canvas(Modifier.fillMaxSize()) {
            val step = 26.dp.toPx()
            val dot = 1.2.dp.toPx()
            var y = step / 2
            while (y < size.height) {
                var x = step / 2
                while (x < size.width) {
                    drawCircle(color = Obsidian.Muted.copy(alpha = 0.07f), radius = dot, center = Offset(x, y))
                    x += step
                }
                y += step
            }
        }
        Box(
            Modifier
                .fillMaxWidth()
                .height(1.dp)
                .graphicsLayer { translationY = heightPx * phase }
                .background(Obsidian.Muted.copy(alpha = 0.11f))
        )
    }
}

// ------------------------------------------------------------------ hydra core

enum class HydraState { IDLE, WORKING, ERROR }

@Composable
private fun HydraCore(state: HydraState, animations: Boolean) {
    var t by remember { mutableStateOf(0f) }
    LaunchedEffect(state, animations) {
        if (!animations || state != HydraState.WORKING) return@LaunchedEffect
        val start = withFrameNanos { it }
        while (isActive) {
            withFrameNanos { now ->
                val raw = ((now - start) % 600_000_000L) / 600_000_000f
                val stepped = kotlin.math.floor(raw * 20f) / 20f
                if (stepped != t) t = stepped
            }
        }
    }
    Canvas(
        Modifier
            .fillMaxWidth()
            .height(48.dp)
    ) {
        val baseY = size.height * 0.92f
        val headR = 4.5.dp.toPx()
        val neckW = 1.6.dp.toPx()
        val xs = listOf(
            size.width * 0.5f - 64.dp.toPx(),
            size.width * 0.5f,
            size.width * 0.5f + 64.dp.toPx(),
        )
        val color = when (state) {
            HydraState.ERROR -> Obsidian.Danger
            HydraState.WORKING -> Obsidian.Text
            HydraState.IDLE -> Obsidian.Muted
        }
        xs.forEachIndexed { i, x ->
            val offset = when (state) {
                HydraState.IDLE -> 0f
                HydraState.ERROR -> 10.dp.toPx()
                HydraState.WORKING -> {
                    val local = (t + i * (200f / 600f)) % 1f
                    (-8.dp.toPx()) * kotlin.math.sin(local * Math.PI.toFloat() * 2f)
                }
            }
            val headY = baseY - 30.dp.toPx() + offset
            drawLine(
                color = color.copy(alpha = 0.55f),
                start = Offset(x, baseY),
                end = Offset(x, headY + headR),
                strokeWidth = neckW,
                cap = StrokeCap.Round,
            )
            drawCircle(color = color, radius = headR, center = Offset(x, headY))
        }
    }
}

// ------------------------------------------------------------------ tiles

@Composable
private fun tileModifier(index: Int, play: Boolean, animations: Boolean): Modifier {
    var shown by remember { mutableStateOf(!play) }
    LaunchedEffect(play) {
        if (play) {
            delay(index * 40L)
            shown = true
        }
    }
    val fade by animateFloatAsState(
        targetValue = if (shown) 1f else 0f,
        animationSpec = tween(220, easing = FastOutSlowInEasing),
        label = "tileAlpha",
    )
    val shift by animateFloatAsState(
        targetValue = if (shown) 0f else 8f,
        animationSpec = tween(220, easing = FastOutSlowInEasing),
        label = "tileShift",
    )
    return Modifier
        .alpha(if (animations) fade else 1f)
        .graphicsLayer { translationY = if (animations) shift.dp.toPx() else 0f }
}

@Composable
private fun ServiceTile(
    title: String,
    detail: String,
    ok: Boolean,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier
            .background(Obsidian.Surface, RoundedCornerShape(18.dp))
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Column {
            Row(verticalAlignment = Alignment.CenterVertically) {
                StatusDot(if (ok) Obsidian.Ok else Obsidian.Danger)
                Spacer(Modifier.width(8.dp))
                Text(
                    title,
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Muted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                detail,
                style = MaterialTheme.typography.titleMedium,
                color = if (ok) Obsidian.Text else Obsidian.Danger,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
private fun StatTile(
    label: String,
    value: Int,
    suffix: String = "",
    color: Color = Obsidian.Text,
    index: Int,
    play: Boolean,
    animations: Boolean,
    modifier: Modifier = Modifier,
) {
    val shown = if (animations) animateIntAsState(value, tween(400), label = "count").value else value
    Box(
        modifier
            .then(tileModifier(index, play, animations))
            .background(Obsidian.Surface, RoundedCornerShape(18.dp))
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Column {
            Text(label, style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted, maxLines = 1)
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.Bottom) {
                Text(shown.toString(), style = MaterialTheme.typography.headlineSmall, color = color)
                Text(
                    suffix,
                    style = MaterialTheme.typography.bodyMedium,
                    color = Obsidian.Dim,
                    modifier = Modifier.padding(bottom = 3.dp),
                )
            }
        }
    }
}

@Composable
private fun InfoTile(
    label: String,
    value: String,
    note: String,
    index: Int,
    play: Boolean,
    animations: Boolean,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier
            .then(tileModifier(index, play, animations))
            .background(Obsidian.Surface, RoundedCornerShape(18.dp))
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Column {
            Text(label, style = MaterialTheme.typography.bodyMedium, color = Obsidian.Muted, maxLines = 1)
            Spacer(Modifier.height(6.dp))
            Text(value, style = MaterialTheme.typography.titleMedium, color = Obsidian.Text, maxLines = 1)
            Spacer(Modifier.height(2.dp))
            Text(
                note,
                style = MaterialTheme.typography.labelSmall,
                color = Obsidian.Dim,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
private fun RingTile(
    label: String,
    fraction: Float?,
    text: String,
    danger: Boolean,
    warn: Boolean,
    index: Int,
    play: Boolean,
    animations: Boolean,
    note: String? = null,
    modifier: Modifier = Modifier,
) {
    val target = (fraction ?: 0f).coerceIn(0f, 1f)
    val animated = if (animations) {
        animateFloatAsState(target, tween(400, easing = FastOutSlowInEasing), label = "ring").value
    } else target
    val color = when {
        fraction == null -> Obsidian.Dim
        danger -> Obsidian.Danger
        warn -> Warn
        else -> Obsidian.Ok
    }
    Box(
        modifier
            .then(tileModifier(index, play, animations))
            .background(Obsidian.Surface, RoundedCornerShape(18.dp))
            .padding(horizontal = 12.dp, vertical = 12.dp),
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Box(Modifier.size(92.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.fillMaxSize()) {
                    val stroke = 7.dp.toPx()
                    val inset = stroke / 2 + 1.dp.toPx()
                    val arcSize = Size(size.width - inset * 2, size.height - inset * 2)
                    drawArc(
                        color = Obsidian.Border,
                        startAngle = 135f,
                        sweepAngle = 270f,
                        useCenter = false,
                        topLeft = Offset(inset, inset),
                        size = arcSize,
                        style = Stroke(width = stroke, cap = StrokeCap.Round),
                    )
                    if (fraction != null) {
                        drawArc(
                            color = color,
                            startAngle = 135f,
                            sweepAngle = 270f * animated.coerceIn(0f, 1f),
                            useCenter = false,
                            topLeft = Offset(inset, inset),
                            size = arcSize,
                            style = Stroke(width = stroke, cap = StrokeCap.Round),
                        )
                    }
                }
                Text(
                    text,
                    style = MaterialTheme.typography.titleMedium,
                    color = if (fraction == null) Obsidian.Dim else Obsidian.Text,
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                label,
                style = MaterialTheme.typography.bodyMedium,
                color = Obsidian.Muted,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            if (note != null) {
                Text(
                    note,
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Dim,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

@Composable
private fun SparkTile(
    label: String,
    values: List<Float>,
    index: Int,
    play: Boolean,
    animations: Boolean,
    bars: Boolean = false,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier
            .then(tileModifier(index, play, animations))
            .background(Obsidian.Surface, RoundedCornerShape(18.dp))
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Column {
            Text(
                label,
                style = MaterialTheme.typography.bodyMedium,
                color = Obsidian.Muted,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(8.dp))
            if (values.size < 2) {
                Text("—", style = MaterialTheme.typography.titleMedium, color = Obsidian.Dim)
                Text(
                    "zbieram odczyty",
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Dim,
                )
            } else {
                Canvas(
                    Modifier
                        .fillMaxWidth()
                        .height(46.dp)
                ) {
                    val max = (values.maxOrNull() ?: 1f).coerceAtLeast(1f)
                    val min = if (bars) 0f else values.minOrNull() ?: 0f
                    val span = (max - min).coerceAtLeast(0.0001f)
                    if (bars) {
                        val gap = 2.dp.toPx()
                        val w = (size.width - gap * (values.size - 1)) / values.size
                        values.forEachIndexed { i, v ->
                            val h = (size.height * (v / max)).coerceAtLeast(1.5.dp.toPx())
                            drawRoundRect(
                                color = Obsidian.Ok.copy(alpha = 0.75f),
                                topLeft = Offset(i * (w + gap), size.height - h),
                                size = Size(w.coerceAtLeast(1f), h),
                                cornerRadius = CornerRadius(1.5.dp.toPx()),
                            )
                        }
                    } else {
                        val path = Path()
                        values.forEachIndexed { i, v ->
                            val x = size.width * i / (values.size - 1).coerceAtLeast(1)
                            val y = size.height - size.height * ((v - min) / span)
                            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
                        }
                        drawPath(path, Obsidian.Ok, style = Stroke(width = 1.8.dp.toPx(), cap = StrokeCap.Round))
                    }
                }
                Text(
                    "${values.last().toInt()}" + if (bars) "" else " ms",
                    style = MaterialTheme.typography.labelSmall,
                    color = Obsidian.Dim,
                )
            }
        }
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

// ------------------------------------------------------------------ helpers

private fun clock(epochMs: Long): String =
    Instant.ofEpochMilli(epochMs)
        .atZone(ZoneId.systemDefault())
        .format(DateTimeFormatter.ofPattern("HH:mm:ss"))

private fun uptime(seconds: Long?): String {
    if (seconds == null || seconds <= 0) return "—"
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
    if (iso.isNullOrBlank()) return "—"
    return runCatching {
        OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault())
            .format(DateTimeFormatter.ofPattern("dd.MM HH:mm"))
    }.getOrElse { iso.take(16).replace('T', ' ') }
}

private fun fmt(value: Double): String = String.format(java.util.Locale.US, "%.1f", value)

/**
 * The host stores whatever the client sent as a label at pairing time; older
 * pairings sent the HTTP user agent ("okhttp/4.12.0"). Show a plain fallback
 * instead of pretending that string is a device name.
 */
private fun deviceLabel(label: String?): String {
    val clean = label?.trim().orEmpty()
    val looksLikeAgent = clean.contains("/") || clean.startsWith("okhttp")
    return if (clean.isBlank() || looksLikeAgent) "to urządzenie" else clean
}
