package net.hydra.assistant.notify

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import net.hydra.assistant.MainActivity
import net.hydra.assistant.R
import net.hydra.assistant.data.Api
import net.hydra.assistant.data.PushNotificationDto
import net.hydra.assistant.data.SecureStore
import java.time.OffsetDateTime
import kotlin.math.min
import kotlin.math.pow

/**
 * Native delivery without a cloud dependency.
 *
 * Three alarms, no polling loop:
 *  - exact alarm at the next scheduled run (primary),
 *  - 15-minute sweep as the safety net, so a reminder created from another
 *    device is delivered even when this phone never scheduled it,
 *  - retry alarm with exponential backoff when a sync fails (offline, Doze).
 *
 * The server stays authoritative; the phone only mirrors delivery state.
 */
object NativeNotifications {

    private const val CHANNEL_REMINDERS = "hydra_reminders"
    private const val CHANNEL_TASKS = "hydra_tasks"
    private const val CHANNEL_ALERTS = "hydra_alerts"

    private const val REQUEST_PRIMARY = 4102
    private const val REQUEST_SWEEP = 4103
    private const val REQUEST_RETRY = 4104

    private const val SWEEP_INTERVAL_MS = 15 * 60 * 1000L
    private const val MAX_BACKOFF_S = 900.0
    private const val KEY_RETRY = "notify_retry_count"

    fun ensureChannels(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = context.getSystemService(NotificationManager::class.java) ?: return
        fun channel(id: String, name: String, importance: Int) {
            if (manager.getNotificationChannel(id) == null) {
                manager.createNotificationChannel(
                    NotificationChannel(id, name, importance).apply {
                        enableVibration(true)
                        lockscreenVisibility = NotificationCompat.VISIBILITY_PRIVATE
                    })
            }
        }
        channel(CHANNEL_REMINDERS, "Przypomnienia", NotificationManager.IMPORTANCE_HIGH)
        channel(CHANNEL_TASKS, "Zadania i automatyzacje", NotificationManager.IMPORTANCE_DEFAULT)
        channel(CHANNEL_ALERTS, "Ważne alerty", NotificationManager.IMPORTANCE_HIGH)
    }

    private fun channelFor(kind: String): String = when {
        kind.contains("remind") -> CHANNEL_REMINDERS
        kind.contains("alert") -> CHANNEL_ALERTS
        else -> CHANNEL_TASKS
    }

    fun canPost(context: Context): Boolean =
        NotificationManagerCompat.from(context).areNotificationsEnabled()

    fun exactAllowed(context: Context): Boolean = runCatching {
        Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
            (context.getSystemService(AlarmManager::class.java)?.canScheduleExactAlarms() == true)
    }.getOrDefault(false)

    fun post(context: Context, item: PushNotificationDto) {
        if (!canPost(context)) return
        ensureChannels(context)
        val open = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra("hydra_open", "automations")
            putExtra("hydra_notification", item.id)
        }
        val pending = PendingIntent.getActivity(
            context, item.id.toInt(), open,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

        val builder = NotificationCompat.Builder(context, channelFor(item.kind))
            .setSmallIcon(R.drawable.ic_launcher)
            .setContentTitle(item.title.ifBlank { "HYDRA" })
            .setContentText(item.body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(item.body))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(pending)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)

        // Same server id -> same event; the tag makes a retry replace, not duplicate.
        NotificationManagerCompat.from(context)
            .notify("hydra-${item.id}", item.id.toInt(), builder.build())
    }

    fun markAcknowledged(context: Context, id: Long) {
        val store = SecureStore(context)
        val url = store.get("server_url") ?: return
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            runCatching {
                Api(store).apply { configure(url, store.get("cert_pin"), store.get("tls_insecure") == "1") }
                    .markAcknowledged(id)
            }
        }
    }

    /** Fetches pending notifications; returns false when the network failed. */
    suspend fun syncNow(context: Context): Boolean {
        val store = SecureStore(context)
        val url = store.get("server_url") ?: return true
        if (url.isBlank()) return true
        val api = Api(store).apply {
            configure(url, store.get("cert_pin"), store.get("tls_insecure") == "1")
        }
        val ok = runCatching {
            val pending = api.pendingNotifications()
            for (item in pending) {
                post(context, item)
                api.markDelivered(item.id)
            }
            // The morning briefing is the only moment the widget's snapshot
            // changes; anything else must not trigger a fetch.
            if (pending.any { it.title.contains("briefing", ignoreCase = true) }) {
                net.hydra.assistant.widget.WidgetUpdater.refresh(context)
            }
        }.isSuccess

        if (!ok) {
            scheduleRetry(context, store)
            return false
        }
        store.remove(KEY_RETRY)
        runCatching { scheduleNext(context, api.nextAutomation()?.at) }
        scheduleSweep(context)
        return true
    }

    /** Bounded exponential backoff: 30 s, 60 s, 2 min, 4 min, then 15 min. */
    private fun scheduleRetry(context: Context, store: SecureStore) {
        val attempt = (store.get(KEY_RETRY) ?: "0").toIntOrNull() ?: 0
        store.put(KEY_RETRY, (attempt + 1).toString())
        val delaySeconds = min(30.0 * 2.0.pow(attempt.toDouble()), MAX_BACKOFF_S)
        val manager = context.getSystemService(AlarmManager::class.java) ?: return
        val at = System.currentTimeMillis() + (delaySeconds * 1000).toLong()
        runCatching {
            manager.setAndAllowWhileIdle(
                AlarmManager.RTC_WAKEUP, at, pending(context, REQUEST_RETRY))
        }
    }

    /** One exact alarm for the soonest scheduled run (plus a margin). */
    fun scheduleNext(context: Context, iso: String?) {
        val manager = context.getSystemService(AlarmManager::class.java) ?: return
        val pending = pending(context, REQUEST_PRIMARY)
        if (iso.isNullOrBlank()) {
            manager.cancel(pending)
            return
        }
        val at = runCatching { OffsetDateTime.parse(iso).toInstant().toEpochMilli() }
            .getOrNull() ?: return
        // The server scheduler ticks every 30 s, so the row may appear later.
        val trigger = (at + 45_000L).coerceAtLeast(System.currentTimeMillis() + 5_000L)
        val exact = Build.VERSION.SDK_INT < Build.VERSION_CODES.S || manager.canScheduleExactAlarms()
        android.util.Log.i("HYDRA_NOTIFY", "schedule at=$trigger exact=$exact")
        runCatching {
            if (exact) {
                manager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, trigger, pending)
            } else {
                manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, trigger, pending)
            }
        }
    }

    /** Self-rearming 15-minute sweep: the only way cross-device reminders arrive. */
    fun scheduleSweep(context: Context) {
        val manager = context.getSystemService(AlarmManager::class.java) ?: return
        val at = System.currentTimeMillis() + SWEEP_INTERVAL_MS
        runCatching {
            manager.setAndAllowWhileIdle(
                AlarmManager.RTC_WAKEUP, at, pending(context, REQUEST_SWEEP))
        }
    }

    private fun pending(context: Context, request: Int): PendingIntent {
        val intent = Intent(context, NotificationAlarmReceiver::class.java)
        return PendingIntent.getBroadcast(
            context, request, intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    }
}

/** One sync per alarm: primary, sweep or retry. Always re-arms the sweep. */
class NotificationAlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        android.util.Log.i("HYDRA_NOTIFY", "alarm fired")
        val pending = goAsync()
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            try {
                val ok = NativeNotifications.syncNow(context)
                android.util.Log.i("HYDRA_NOTIFY", if (ok) "alarm sync done" else "alarm sync retrying")
            } catch (e: Throwable) {
                android.util.Log.w("HYDRA_NOTIFY", "alarm sync failed: ${e.javaClass.simpleName}")
            } finally {
                pending.finish()
            }
        }
    }
}

/** Re-arms after reboot; alarms themselves do not survive it. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        val pending = goAsync()
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            try {
                NativeNotifications.syncNow(context)
            } finally {
                pending.finish()
            }
        }
    }
}
