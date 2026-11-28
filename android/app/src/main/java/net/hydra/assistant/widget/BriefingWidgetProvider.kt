package net.hydra.assistant.widget

import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent

/**
 * No periodic update: `updatePeriodMillis` is 0 on purpose. A redraw happens on
 * the morning briefing notification, on app start and on tap — never a timer.
 */
class BriefingWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        WidgetUpdater.render(context)
        if (WidgetUpdater.needsRefresh(context)) WidgetUpdater.refresh(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == WidgetUpdater.ACTION_REFRESH) WidgetUpdater.refresh(context)
    }

    override fun onEnabled(context: Context) {
        WidgetUpdater.render(context)
        WidgetUpdater.refresh(context)
    }
}
