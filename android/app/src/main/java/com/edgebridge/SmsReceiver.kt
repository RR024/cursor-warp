package com.edgebridge

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony

class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val service = InputAccessibilityService.instance ?: return
        for (message in Telephony.Sms.Intents.getMessagesFromIntent(intent)) {
            service.sendSms(message.originatingAddress ?: "unknown", message.messageBody ?: "")
        }
    }
}
