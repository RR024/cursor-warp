package com.edgebridge

import android.app.Activity
import android.os.Bundle

class ShareReceiverActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        InputAccessibilityService.instance?.sendSharedIntent(intent)
        finish()
    }
}
