package net.hydra.assistant.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json
import net.hydra.assistant.MainActivity
import net.hydra.assistant.R
import net.hydra.assistant.data.Api
import net.hydra.assistant.data.SecureStore
import net.hydra.assistant.data.WidgetSnapshotDto
import net.hydra.assistant.data.WidgetTrainDto
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter

/**
 * Home-screen briefing widget.
 *
 * The widget never polls: it renders the snapshot the server froze during the
 * morning briefing and refreshes only when the morning notification arrives,
 * when the app is opened, or when the user taps it. The endpoint it calls
 * returns cached data and makes no PLK request (`plk_calls` is always 0).
 */
object WidgetUpdater {

    const val ACTION_REFRESH = "net.hydra.assistant.WIDGET_REFRESH"

    private const val PREFS = "hydra_widget"
    private const val KEY_SNAPSHOT = "snapshot"

    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }
    private val clock: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")

    fun hasWidget(context: Context): Boolean {
        val manager = AppWidgetManager.getInstance(context)
        return manager.getAppWidgetIds(ComponentName(context, BriefingWidgetProvider::class.java)).isNotEmpty()
    }

    /** True when there is no snapshot for today, so a tap or app start may fetch. */
    fun needsRefresh(context: Context): Boolean {
        val snapshot = load(context) ?: return true
        val today = LocalDate.now().toString()
        return snapshot.date != today
    }

    fun refresh(context: Context) {
        val app = context.applicationContext
        if (!hasWidget(app)) return
        val store = SecureStore(app)
        val url = store.get("server_url")?.takeIf { it.isNotBlank() } ?: return
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            val snapshot = runCatching {
                Api(store).apply {
                    configure(url, store.get("cert_pin"), store.get("tls_insecure") == "1")
                }.briefingWidget()
            }.getOrNull() ?: return@launch
            if (!snapshot.available) return@launch
            app.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .putString(KEY_SNAPSHOT, json.encodeToString(WidgetSnapshotDto.serializer(), snapshot))
                .apply()
            render(app)
        }
    }

    fun render(context: Context) {
        val manager = AppWidgetManager.getInstance(context)
        val ids = manager.getAppWidgetIds(ComponentName(context, BriefingWidgetProvider::class.java))
        if (ids.isEmpty()) return
        val views = buildViews(context, load(context))
        for (id in ids) manager.updateAppWidget(id, views)
    }

    private fun load(context: Context): WidgetSnapshotDto? {
        val raw = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_SNAPSHOT, null) ?: return null
        return runCatching {
            json.decodeFromString(WidgetSnapshotDto.serializer(), raw)
        }.getOrNull()
    }

    private fun buildViews(context: Context, snapshot: WidgetSnapshotDto?): RemoteViews {
        val views = RemoteViews(context.packageName, R.layout.widget_briefing)
        val window = snapshot?.window

        views.setTextViewText(
            R.id.widget_title,
            if (window != null && window.start.isNotBlank())
                "HYDRA · ${window.start}–${window.end}" else "HYDRA · poranek")

        val trains = snapshot?.trains.orEmpty()
        val first = trains.getOrNull(0)
        val second = trains.getOrNull(1)

        views.setTextViewText(R.id.widget_line1, lineFor(first))
        views.setTextViewText(R.id.widget_line2, lineFor(second))
        views.setTextViewText(R.id.widget_footer, footerFor(snapshot, context))

        val refresh = Intent(context, BriefingWidgetProvider::class.java).setAction(ACTION_REFRESH)
        val pendingRefresh = PendingIntent.getBroadcast(
            context, 0, refresh,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        views.setOnClickPendingIntent(R.id.widget_root, pendingRefresh)

        val open = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pendingOpen = PendingIntent.getActivity(
            context, 1, open,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        views.setOnClickPendingIntent(R.id.widget_title, pendingOpen)

        return views
    }

    private fun lineFor(train: WidgetTrainDto?): String {
        if (train == null) return "—"
        val where = train.destination ?: train.route ?: "pociąg"
        val platform = train.platform?.takeIf { it.isNotBlank() }?.let { " · peron $it" } ?: ""
        val delay = if (train.delayMinutes > 0) " · +${train.delayMinutes} min" else ""
        return "${train.time}  $where$platform$delay"
    }

    private fun footerFor(snapshot: WidgetSnapshotDto?, context: Context): String {
        val tap = context.getString(R.string.widget_tap_hint)
        if (snapshot == null) return "Brak danych · $tap"
        val stamp = snapshot.generatedAt?.let { hhmm(it) }
        val day = snapshot.date ?: ""
        return when {
            snapshot.trains.isEmpty() -> "Brak pociągów w oknie · $day $tap"
            else -> "Dane z $day${if (stamp != null) " $stamp" else ""} · $tap"
        }
    }

    private fun hhmm(iso: String): String? = runCatching {
        OffsetDateTime.parse(iso).format(clock)
    }.getOrNull()
}
