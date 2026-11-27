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

/**
 * Native delivery without a cloud dependency.
 *
 * The server stays authoritative. The phone sets one exact alarm for the next
 * scheduled automation, wakes briefly when it fires, pulls only the pending
 * notifications, posts them and marks them delivered. No polling loop, no FCM.
 *
 * Limits that are real on Android and are not hidden here:
 *  - exact alarms need SCHEDULE_EXACT_ALARM on 12+; without it the alarm is
 *    inexact and Doze may delay it;
 *  - a reboot while offline schedules nothing until the app opens or the next
 *    alarm fires;
 *  - Doze can delay background network by minutes.
 */
object NativeNotifications {

    private const val CHANNEL_REMINDERS = "hydra_reminders"
    private const val CHANNEL_TASKS = "hydra_tasks"
    private const val CHANNEL_ALERTS = "hydra_alerts"
    private const val ALARM_REQUEST = 4102
    private const val REPOST_WINDOW_MS = 24 * 3600 * 1000L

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

    fun exactAllowed(context: Context): Boolean = runCatching {
        android.os.Build.VERSION.SDK_INT < android.os.Build.VERSION_CODES.S ||
            (context.getSystemService(AlarmManager::class.java)?.canScheduleExactAlarms() == true)
    }.getOrDefault(false)

    fun canPost(context: Context): Boolean =
        NotificationManagerCompat.from(context).areNotificationsEnabled()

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

        // Same id from the server means the same event: replacing the tag keeps
        // a retry from producing a second alert.
        NotificationManagerCompat.from(context)
            .notify(TAG_PREFIX + item.id, item.id.toInt(), builder.build())
    }

    private const val TAG_PREFIX = "hydra-"

    /** Fetches pending notifications and schedules the next alarm. */
    suspend fun syncNow(context: Context) {
        val store = SecureStore(context)
        val url = store.get("server_url") ?: return
        if (url.isBlank()) return
        val api = Api(store).apply {
            configure(url, store.get("cert_pin"), store.get("tls_insecure") == "1")
        }
        runCatching {
            val pending = api.pendingNotifications()
            for (item in pending) {
                post(context, item)
                api.markDelivered(item.id)
            }
        }
        runCatching { scheduleNext(context, api.nextAutomation()?.at) }
    }

    /** One exact alarm for the soonest scheduled run (plus a small margin). */
    fun scheduleNext(context: Context, iso: String?) {
        val manager = context.getSystemService(AlarmManager::class.java) ?: return
        val pending = alarmIntent(context)
        if (iso.isNullOrBlank()) {
            manager.cancel(pending)
            return
        }
        val at = runCatching { OffsetDateTime.parse(iso).toInstant().toEpochMilli() }
            .getOrNull() ?: return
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

    private fun alarmIntent(context: Context): PendingIntent {
        val intent = Intent(context, NotificationAlarmReceiver::class.java)
        return PendingIntent.getBroadcast(
            context, ALARM_REQUEST, intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    }
}

/** Wakes for one sync when the scheduled time arrives. */
class NotificationAlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        android.util.Log.i("HYDRA_NOTIFY", "alarm fired")
        val pending = goAsync()
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            try {
                NativeNotifications.syncNow(context)
                android.util.Log.i("HYDRA_NOTIFY", "alarm sync done")
            } catch (e: Throwable) {
                android.util.Log.w("HYDRA_NOTIFY", "alarm sync failed: ${e.javaClass.simpleName}")
            } finally {
                pending.finish()
            }
        }
    }
}

/** Re-arms the alarm after a reboot; the alarm itself does not survive it. */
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
