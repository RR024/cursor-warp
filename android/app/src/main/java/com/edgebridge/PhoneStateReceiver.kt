package com.edgebridge

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.telephony.TelephonyManager
import org.json.JSONObject

class PhoneStateReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != TelephonyManager.ACTION_PHONE_STATE_CHANGED) return
        val service = InputAccessibilityService.instance ?: return
        val state = intent.getStringExtra(TelephonyManager.EXTRA_STATE) ?: return
        service.send(JSONObject().put("t", "call")
            .put("state", state)
            .put("number", intent.getStringExtra(TelephonyManager.EXTRA_INCOMING_NUMBER) ?: ""))
    }
}
