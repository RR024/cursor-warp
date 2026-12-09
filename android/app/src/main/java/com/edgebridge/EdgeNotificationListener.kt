package com.edgebridge

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.app.PendingIntent
import android.app.RemoteInput
import android.content.Intent
import android.os.Bundle
import java.util.concurrent.ConcurrentHashMap

class EdgeNotificationListener : NotificationListenerService() {
    companion object {
        private val replies = ConcurrentHashMap<String, Pair<PendingIntent, RemoteInput>>()
        fun reply(key: String, text: String) {
            val action = replies[key] ?: return
            val intent = Intent().addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            RemoteInput.addResultsToIntent(arrayOf(action.second), intent, Bundle().apply {
                putCharSequence(action.second.resultKey, text)
            })
            try {
                action.first.send(null, 0, intent)
            } catch (_: PendingIntent.CanceledException) {
            }
        }
    }

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        val service = InputAccessibilityService.instance ?: return
        val extras = sbn.notification.extras
        sbn.notification.actions?.firstOrNull { action ->
            action.remoteInputs?.isNotEmpty() == true
        }?.let { action ->
            replies[sbn.key] = action.actionIntent to action.remoteInputs[0]
        }
        service.sendNotification(
            extras.getString(Notification.EXTRA_TITLE) ?: sbn.packageName,
            extras.getCharSequence(Notification.EXTRA_TEXT)?.toString() ?: "",
            sbn.key
        )
    }
}
