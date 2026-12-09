package com.edgebridge

import android.Manifest
import android.app.Activity
import android.content.ClipboardManager
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning

class MainActivity : Activity() {
    private val projectionRequest = 7001
    private val ui = Handler(Looper.getMainLooper())

    private lateinit var connectionStateView: TextView
    private lateinit var connectionDetailView: TextView
    private lateinit var serviceView: TextView
    private lateinit var notificationView: TextView
    private lateinit var phoneView: TextView
    private lateinit var hostInput: EditText
    private lateinit var tokenInput: EditText

    private val refresh = object : Runnable {
        override fun run() {
            updateDashboard()
            ui.postDelayed(this, 1000)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("edgebridge", MODE_PRIVATE)
        intent.data?.let { uri ->
            if (uri.scheme == "edgebridge" && uri.host == "pair") {
                uri.getQueryParameter("host")?.let { prefs.edit().putString("host", it).apply() }
                uri.getQueryParameter("token")?.let { prefs.edit().putString("token", it).apply() }
            }
        }

        val pad = (20 * resources.displayMetrics.density).toInt()
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
            setBackgroundColor(Color.rgb(247, 249, 252))
        }
        val scroll = ScrollView(this).apply {
            isFillViewport = true
            addView(root)
        }

        fun label(text: String, size: Float = 14f, bold: Boolean = false) =
            TextView(this).apply {
                this.text = text
                textSize = size
                setTextColor(Color.rgb(39, 49, 63))
                if (bold) setTypeface(null, Typeface.BOLD)
                setPadding(0, pad / 3, 0, pad / 5)
            }

        fun section(title: String, description: String? = null): LinearLayout {
            val content = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(pad, pad / 2, pad, pad)
                background = GradientDrawable().apply {
                    setColor(Color.WHITE)
                    cornerRadius = pad.toFloat() / 2
                    setStroke((resources.displayMetrics.density).toInt().coerceAtLeast(1), Color.rgb(226, 231, 238))
                }
            }
            content.addView(label(title, 18f, true))
            if (description != null) {
                content.addView(label(description, 14f))
            }
            root.addView(content, LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                bottomMargin = pad
            })
            return content
        }

        fun actionButton(text: String, onClick: () -> Unit) =
            Button(this).apply {
                this.text = text
                isAllCaps = false
                setOnClickListener { onClick() }
            }

        fun addSpace(parent: LinearLayout, height: Int = pad / 2) {
            parent.addView(View(this), LinearLayout.LayoutParams(1, height))
        }

        root.addView(label("EdgeBridge", 28f, true))
        root.addView(label("Use your PC keyboard and mouse with this phone.", 16f))
        addSpace(root, pad / 2)

        val connection = section("Connection", "Connect your PC and phone to the same Wi-Fi network.")
        connectionStateView = label("Checking connection…", 20f, true)
        connectionDetailView = label("")
        connection.addView(connectionStateView)
        connection.addView(connectionDetailView)

        val setup = section("Connect to your PC", "Complete these steps once. EdgeBridge remembers your pairing details.")
        serviceView = label("")
        setup.addView(label("1. Enable the accessibility service", 16f, true))
        setup.addView(label("This is required to send cursor, touch, scroll, and typing actions to the phone."))
        setup.addView(serviceView)
        setup.addView(actionButton("Open accessibility settings") {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        })
        addSpace(setup)

        setup.addView(label("2. Pair with your PC", 16f, true))
        setup.addView(label("On your PC open EdgeBridge, choose Pair a phone, then scan the QR code shown there."))
        setup.addView(actionButton("Scan QR code") { scanPairingCode() })
        setup.addView(actionButton("Paste pairing link") { pastePairingLink() })
        addSpace(setup)

        setup.addView(label("Or enter the details by hand", 16f, true))
        setup.addView(label("PC address, for example 192.168.1.20:8765."))
        hostInput = EditText(this).apply {
            setText(prefs.getString("host", ""))
            hint = "192.168.1.20:8765"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setSingleLine()
        }
        setup.addView(hostInput)

        setup.addView(label("Pairing token", 16f, true))
        tokenInput = EditText(this).apply {
            setText(prefs.getString("token", ""))
            hint = "Pairing token from the PC"
            inputType = InputType.TYPE_CLASS_TEXT
            setSingleLine()
        }
        setup.addView(tokenInput)

        val controls = LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            orientation = LinearLayout.HORIZONTAL
        }
        controls.addView(actionButton("Connect") {
            val host = hostInput.text.toString().trim()
            val token = tokenInput.text.toString().trim()
            if (host.isEmpty() || token.isEmpty()) {
                InputAccessibilityService.status = "Enter the PC address and pairing token"
            } else {
                prefs.edit().putString("host", host).putString("token", token).apply()
                val service = InputAccessibilityService.instance
                if (service == null) {
                    InputAccessibilityService.status = "Enable the accessibility service first"
                } else {
                    service.connect(host, token)
                }
            }
            updateDashboard()
        })
        controls.addView(actionButton("Disconnect") {
            InputAccessibilityService.instance?.disconnect()
            updateDashboard()
        })
        setup.addView(controls)

        val optional = section("Optional features", "Grant only the access needed for the features you want to use.")
        notificationView = label("")
        optional.addView(label("Notification mirroring", 16f, true))
        optional.addView(notificationView)
        optional.addView(actionButton("Open notification access settings") {
            startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        })
        addSpace(optional)

        phoneView = label("")
        optional.addView(label("SMS and call controls", 16f, true))
        optional.addView(phoneView)
        optional.addView(actionButton("Grant SMS and phone permissions") {
            requestPermissions(
                arrayOf(
                    Manifest.permission.READ_SMS,
                    Manifest.permission.RECEIVE_SMS,
                    Manifest.permission.SEND_SMS,
                    Manifest.permission.READ_PHONE_STATE,
                    Manifest.permission.ANSWER_PHONE_CALLS
                ),
                42
            )
        })
        addSpace(optional)

        optional.addView(label("Screen mirroring", 16f, true))
        optional.addView(label("Start a view-only phone screen stream to the paired PC. Android will ask for screen-capture approval."))
        optional.addView(actionButton("Start phone screen mirroring") {
            val service = InputAccessibilityService.instance
            if (service == null) {
                InputAccessibilityService.status = "Enable the accessibility service first"
                updateDashboard()
            } else {
                val manager = getSystemService(MEDIA_PROJECTION_SERVICE) as android.media.projection.MediaProjectionManager
                startActivityForResult(manager.createScreenCaptureIntent(), projectionRequest)
            }
        })

        root.addView(label("Move the PC cursor past the phone's left edge to return. Emergency exit: Ctrl+Shift+Esc on the PC."))
        setContentView(scroll)
        updateDashboard()
    }

    /** Accepts an edgebridge://pair?host=...&token=... link. Returns false if it is not one. */
    private fun applyPairingLink(raw: String?): Boolean {
        val text = raw?.trim().orEmpty()
        if (text.isEmpty()) return false
        val uri = try { Uri.parse(text) } catch (e: Exception) { return false }
        if (uri.scheme != "edgebridge" || uri.host != "pair") return false
        val host = uri.getQueryParameter("host")?.trim().orEmpty()
        val token = uri.getQueryParameter("token")?.trim().orEmpty()
        if (host.isEmpty() || token.isEmpty()) return false

        getSharedPreferences("edgebridge", MODE_PRIVATE).edit()
            .putString("host", host).putString("token", token).apply()
        hostInput.setText(host)
        tokenInput.setText(token)
        val service = InputAccessibilityService.instance
        if (service != null) {
            service.connect(host, token)
        } else {
            InputAccessibilityService.status = "Paired. Enable the accessibility service to connect."
        }
        updateDashboard()
        return true
    }

    private fun scanPairingCode() {
        val options = GmsBarcodeScannerOptions.Builder()
            .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
            .build()
        GmsBarcodeScanning.getClient(this, options)
            .startScan()
            .addOnSuccessListener { barcode ->
                if (!applyPairingLink(barcode.rawValue)) {
                    Toast.makeText(this, "That QR code is not an EdgeBridge pairing code.", Toast.LENGTH_LONG).show()
                }
            }
            .addOnFailureListener {
                Toast.makeText(
                    this,
                    "Could not open the scanner. Use Paste pairing link instead.",
                    Toast.LENGTH_LONG
                ).show()
            }
    }

    private fun pastePairingLink() {
        val clipboard = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
        val clip = clipboard.primaryClip
        val text = if (clip != null && clip.itemCount > 0) clip.getItemAt(0).coerceToText(this).toString() else null
        if (!applyPairingLink(text)) {
            Toast.makeText(this, "Copy the pairing link from EdgeBridge on your PC first.", Toast.LENGTH_LONG).show()
        }
    }

    private fun updateDashboard() {
        if (!::connectionStateView.isInitialized) return

        val service = InputAccessibilityService.instance
        val status = InputAccessibilityService.status
        val isConnected = status.startsWith("Connected", ignoreCase = true)
        val isConnecting = status.startsWith("Connecting", ignoreCase = true)

        connectionStateView.text = when {
            isConnected -> "Connected"
            isConnecting -> "Connecting"
            else -> "Not connected"
        }
        connectionStateView.setTextColor(
            when {
                isConnected -> Color.rgb(30, 125, 75)
                isConnecting -> Color.rgb(168, 105, 0)
                else -> Color.rgb(153, 55, 55)
            }
        )
        connectionDetailView.text = when {
            isConnected -> status
            isConnecting -> status
            service == null -> "Enable the accessibility service below to connect."
            status == "Idle" || status == "Disconnected" -> "Enter your PC address and pairing token to connect."
            else -> "$status\nCheck that the PC agent is running and both devices can reach each other."
        }

        val accessibilityEnabled = service != null
        serviceView.text = if (accessibilityEnabled) {
            "Ready — accessibility service is enabled."
        } else {
            "Needed to connect and control the phone."
        }
        serviceView.setTextColor(if (accessibilityEnabled) Color.rgb(30, 125, 75) else Color.rgb(153, 55, 55))

        val notificationComponent = ComponentName(this, EdgeNotificationListener::class.java)
        val notificationEnabled = Settings.Secure.getString(
            contentResolver,
            "enabled_notification_listeners"
        )?.split(':')?.any {
            ComponentName.unflattenFromString(it) == notificationComponent
        } == true
        notificationView.text = if (notificationEnabled) {
            "Ready — notification access is enabled."
        } else {
            "Optional — enable access to mirror notifications and reply to supported messages."
        }
        notificationView.setTextColor(if (notificationEnabled) Color.rgb(30, 125, 75) else Color.rgb(90, 99, 112))

        val phonePermissions = arrayOf(
            Manifest.permission.READ_SMS,
            Manifest.permission.RECEIVE_SMS,
            Manifest.permission.SEND_SMS,
            Manifest.permission.READ_PHONE_STATE,
            Manifest.permission.ANSWER_PHONE_CALLS
        )
        val missingPhonePermissions = phonePermissions.count {
            checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED
        }
        phoneView.text = if (missingPhonePermissions == 0) {
            "Ready — SMS and phone permissions are granted."
        } else {
            "Optional — $missingPhonePermissions permission(s) needed for SMS and call controls."
        }
        phoneView.setTextColor(if (missingPhonePermissions == 0) Color.rgb(30, 125, 75) else Color.rgb(90, 99, 112))
    }

    override fun onResume() {
        super.onResume()
        ui.post(refresh)
    }

    override fun onPause() {
        super.onPause()
        ui.removeCallbacks(refresh)
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 42) updateDashboard()
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == projectionRequest && resultCode == RESULT_OK && data != null) {
            InputAccessibilityService.instance?.startScreenMirror(resultCode, data)
                ?: run { InputAccessibilityService.status = "Enable the accessibility service first" }
            updateDashboard()
        }
    }
}
