package com.edgebridge

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.os.Build
import android.os.Bundle
import android.telecom.TelecomManager
import android.telephony.SmsManager
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.util.DisplayMetrics
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.media.ImageReader
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.graphics.Bitmap
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.pm.ServiceInfo
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import android.util.Base64
import android.webkit.MimeTypeMap
import android.os.BatteryManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import java.util.concurrent.TimeUnit
import kotlin.math.abs

/**
 * Receives input events from the PC agent and replays them on this phone:
 * a drawn cursor overlay, taps/drags/scrolls via gestures, and typing via
 * ACTION_SET_TEXT on the focused field.
 */
class InputAccessibilityService : AccessibilityService() {

    companion object {
        @Volatile var instance: InputAccessibilityService? = null
        @Volatile var status: String = "Idle"
        private const val SENSITIVITY = 1.6f
        private const val CURSOR_SIZE = 56
    }

    private val ui = Handler(Looper.getMainLooper())
    private val http = OkHttpClient.Builder()
        .pingInterval(10, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .build()

    @Volatile private var socket: WebSocket? = null
    @Volatile private var host = ""
    @Volatile private var token = ""
    @Volatile private var wantConnected = false
    @Volatile private var connectionGeneration = 0
    @Volatile private var sessionKey: ByteArray? = null
    @Volatile private var clientNonce = ""
    private var pendingServerNonce = ""
    private var pendingServerProof = ""
    private var pendingSessionKey: ByteArray? = null
    private val deviceId = Build.MANUFACTURER + "-" + Build.MODEL

    private lateinit var wm: WindowManager
    private var cursor: View? = null
    private lateinit var cursorParams: WindowManager.LayoutParams
    private var screenW = 0
    private var screenH = 0

    private var active = false
    private var cx = 0f
    private var cy = 0f

    // drag / click tracking
    private var pressStartX = 0f
    private var pressStartY = 0f
    private var pressStartTime = 0L
    private var dragPath: Path? = null
    private var pressing = false
    private var projection: MediaProjection? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var imageReader: ImageReader? = null
    private var mirrorEnabled = false

    override fun onServiceConnected() {
        instance = this
        wm = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val dm = DisplayMetrics()
        @Suppress("DEPRECATION")
        wm.defaultDisplay.getRealMetrics(dm)
        screenW = dm.widthPixels
        screenH = dm.heightPixels
        buildCursor()
        val prefs = getSharedPreferences("edgebridge", MODE_PRIVATE)
        val h = prefs.getString("host", "") ?: ""
        val t = prefs.getString("token", "") ?: ""
        if (h.isNotEmpty() && t.isNotEmpty()) connect(h, t)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}
    override fun onInterrupt() {}

    override fun onDestroy() {
        disconnect()
        removeCursor()
        instance = null
        super.onDestroy()
    }

    // ---------------- connection ----------------

    fun connect(host: String, token: String) {
        val generation = ++connectionGeneration
        this.host = host
        this.token = token
        wantConnected = true
        socket?.cancel()
        socket = null
        sessionKey = null
        clientNonce = ""
        clearPendingSession()
        ui.post { deactivate() }
        status = "Connecting to $host..."
        val req = try {
            Request.Builder().url("ws://$host").build()
        } catch (_: IllegalArgumentException) {
            wantConnected = false
            status = "Invalid PC address"
            return
        }
        socket = http.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                if (!isCurrent(webSocket, generation)) {
                    webSocket.cancel()
                    return
                }
                val nonce = ByteArray(16).also { SecureRandom().nextBytes(it) }
                clientNonce = nonce.joinToString("") { "%02x".format(it.toInt() and 0xff) }
                val hello = JSONObject()
                    .put("t", "hello")
                    .put("nonce", clientNonce)
                    .put("device_id", deviceId)
                    .put("w", screenW).put("h", screenH)
                if (!webSocket.send(hello.toString())) {
                    lost(webSocket, generation, "Could not start secure session")
                }
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                if (!isCurrent(webSocket, generation)) return
                ui.post {
                    if (!isCurrent(webSocket, generation)) return@post
                    val packet = try {
                        JSONObject(text)
                    } catch (_: org.json.JSONException) {
                        status = "Invalid server message"
                        webSocket.close(1002, "invalid message")
                        return@post
                    }
                    when (packet.optString("t")) {
                        "challenge" -> {
                            if (!respondToChallenge(webSocket, packet.optString("server_nonce"))) {
                                webSocket.close(1008, "invalid challenge")
                            }
                        }
                        "session" -> {
                            if (!establishSession(
                                    packet.optString("server_nonce"),
                                    packet.optString("proof")
                                )) {
                                webSocket.close(1008, "invalid session")
                            }
                        }
                        "secure" -> {
                            val message = decrypt(packet)
                            if (message == null) {
                                webSocket.close(1008, "invalid secure message")
                            } else {
                                handle(message)
                            }
                        }
                        else -> {
                            status = "Unexpected unencrypted server message"
                            webSocket.close(1008, "unexpected message")
                        }
                    }
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                lost(webSocket, generation, "Closed: $reason")
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                lost(webSocket, generation, "Failed: ${t.message}")
            }
        })
    }

    fun disconnect() {
        connectionGeneration++
        wantConnected = false
        val currentSocket = socket
        socket = null
        sessionKey = null
        clientNonce = ""
        clearPendingSession()
        currentSocket?.close(1000, "bye")
        status = "Disconnected"
        ui.post { deactivate() }
    }

    private fun isCurrent(ws: WebSocket, generation: Int): Boolean =
        wantConnected && generation == connectionGeneration && ws === socket

    private fun lost(ws: WebSocket, generation: Int, why: String) {
        if (!isCurrent(ws, generation)) return
        socket = null
        sessionKey = null
        clientNonce = ""
        clearPendingSession()
        status = why
        ui.post { deactivate() }
        ui.postDelayed({
            if (wantConnected && connectionGeneration == generation) connect(host, token)
        }, 2500)
    }

    fun send(obj: JSONObject) {
        val key = sessionKey
        if (key == null) return
        try {
            val iv = ByteArray(12).also { SecureRandom().nextBytes(it) }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, iv))
            val encrypted = cipher.doFinal(obj.toString().toByteArray())
            val currentSocket = socket ?: return
            if (!currentSocket.send(JSONObject().put("t", "secure")
                .put("iv", Base64.encodeToString(iv, Base64.NO_WRAP))
                .put("data", Base64.encodeToString(encrypted, Base64.NO_WRAP)).toString())) {
                status = "Connection is closing"
            }
        } catch (_: Exception) {
            status = "Encrypted transport failure"
        }
    }

    fun startScreenMirror(resultCode: Int, data: Intent) {
            if (Build.VERSION.SDK_INT < 21) return
            try {
                val manager = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
                projection?.stop()
                projection = manager.getMediaProjection(resultCode, data)
                createMirrorForeground()
                imageReader = ImageReader.newInstance(
                    screenW.coerceAtMost(1280), screenH.coerceAtMost(1280),
                    android.graphics.PixelFormat.RGBA_8888, 2
                )
                imageReader?.setOnImageAvailableListener({ reader ->
                    val image = reader.acquireLatestImage() ?: return@setOnImageAvailableListener
                    try {
                        if (!mirrorEnabled) return@setOnImageAvailableListener
                        val plane = image.planes[0]
                        val bitmap = Bitmap.createBitmap(
                            image.width, image.height, Bitmap.Config.ARGB_8888
                        )
                        bitmap.copyPixelsFromBuffer(plane.buffer)
                        val output = java.io.ByteArrayOutputStream()
                        bitmap.compress(Bitmap.CompressFormat.JPEG, 55, output)
                        send(JSONObject().put("t", "screen_frame")
                            .put("data", Base64.encodeToString(output.toByteArray(), Base64.NO_WRAP)))
                        bitmap.recycle()
                    } finally {
                        image.close()
                    }
                }, ui)
                virtualDisplay = projection?.createVirtualDisplay(
                    "EdgeBridgeMirror", imageReader!!.width, imageReader!!.height,
                    resources.displayMetrics.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                    imageReader!!.surface, null, ui
                )
                mirrorEnabled = true
                status = "Screen mirroring enabled"
            } catch (_: Exception) {
                status = "Screen mirroring failed"
            }
    }

    fun stopScreenMirror() {
            mirrorEnabled = false
            virtualDisplay?.release()
            virtualDisplay = null
            imageReader?.close()
            imageReader = null
            projection?.stop()
            projection = null
            status = "Screen mirroring stopped"
    }

    private fun createMirrorForeground() {
            val channelId = "edgebridge-mirror"
            val notifications = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= 26) {
                notifications.createNotificationChannel(NotificationChannel(
                    channelId, "Screen mirroring", NotificationManager.IMPORTANCE_LOW
                ))
            }
            val notification = Notification.Builder(this, channelId)
                .setContentTitle("EdgeBridge screen mirroring")
                .setContentText("The phone screen is visible on the paired PC")
                .setSmallIcon(android.R.drawable.ic_menu_view)
                .build()
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(9, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
            } else {
                startForeground(9, notification)
        }
    }

    // ---------------- message handling ----------------

    private fun handle(m: JSONObject) {
        when (m.optString("t")) {
            "ok" -> status = "Connected to $host"
            "enter" -> activate(m.optDouble("y", 0.5).toFloat())
            "move" -> if (active) moveBy(m.optDouble("dx").toFloat(), m.optDouble("dy").toFloat())
            "down" -> if (active) onDown(m.optString("b"))
            "up" -> if (active) onUp(m.optString("b"))
            "scroll" -> if (active) scroll(m.optInt("dy"))
            "key" -> if (active) key(m.optString("k"), m.optString("ch"))
            "clip" -> setClipboard(m.optString("s"))
            "clip_image" -> setClipboardImage(m.optString("data"))
            "file" -> receiveFile(m.optString("name"), m.optString("data"))
            "sms_send" -> sendTextMessage(m.optString("number"), m.optString("body"))
            "notification_reply" -> EdgeNotificationListener.reply(m.optString("key"), m.optString("text"))
            "call_answer" -> answerCall()
            "call_reject" -> rejectCall()
            "phone_status" -> sendStatus()
            "phone_ring" -> ring()
            "phone_search" -> search(m.optString("query"))
            "leave_ack" -> deactivate()
        }
    }

    private fun respondToChallenge(webSocket: WebSocket, serverNonce: String): Boolean {
        try {
            if (sessionKey != null || pendingSessionKey != null || clientNonce.isEmpty() ||
                !serverNonce.matches(Regex("[0-9a-f]{32}"))) {
                status = "Invalid session challenge"
                return false
            }
            pendingServerNonce = serverNonce
            pendingServerProof = handshakeProof("server", serverNonce)
            pendingSessionKey = deriveSessionKey(serverNonce)
            val auth = JSONObject()
                .put("t", "auth")
                .put("proof", handshakeProof("client", serverNonce))
            return webSocket.send(auth.toString())
        } catch (_: Exception) {
            clearPendingSession()
            status = "Pairing challenge failed"
            return false
        }
    }

    private fun establishSession(serverNonce: String, proof: String): Boolean {
        if (serverNonce != pendingServerNonce ||
            !proof.matches(Regex("[0-9a-f]{64}")) ||
            !MessageDigest.isEqual(
                pendingServerProof.toByteArray(Charsets.US_ASCII),
                proof.toByteArray(Charsets.US_ASCII)
            )
        ) {
            clearPendingSession()
            status = "PC authentication failed"
            return false
        }
        sessionKey = pendingSessionKey
        clearPendingSession()
        status = "Connected with encrypted session to $host"
        return true
    }

    private fun handshakeProof(role: String, serverNonce: String): String =
        hmac("edgebridge-v2:$role:$clientNonce:$serverNonce:$deviceId")
            .joinToString("") { "%02x".format(it.toInt() and 0xff) }

    private fun deriveSessionKey(serverNonce: String): ByteArray =
        hmac("edgebridge-v2:session:$clientNonce:$serverNonce")

    private fun hmac(message: String): ByteArray {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(token.toByteArray(Charsets.UTF_8), "HmacSHA256"))
        return mac.doFinal(message.toByteArray(Charsets.UTF_8))
    }

    private fun clearPendingSession() {
        pendingServerNonce = ""
        pendingServerProof = ""
        pendingSessionKey = null
    }

    private fun decrypt(packet: JSONObject): JSONObject? {
        return try {
            val key = sessionKey ?: return null
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            val iv = Base64.decode(packet.getString("iv"), Base64.DEFAULT)
            cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, iv))
            JSONObject(String(cipher.doFinal(Base64.decode(packet.getString("data"), Base64.DEFAULT))))
        } catch (_: Exception) {
            status = "Encrypted message rejected"
            null
        }
    }

    fun sendNotification(title: String, text: String, key: String) {
        send(JSONObject().put("t", "notification").put("title", title).put("text", text).put("key", key))
    }

    fun sendSms(from: String, body: String) {
        send(JSONObject().put("t", "sms").put("from", from).put("body", body))
    }

    fun sendStatus() {
        val battery = getSystemService(Context.BATTERY_SERVICE) as BatteryManager
        val percent = battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        val cm = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = cm.activeNetwork
        val wifi = network != null && cm.getNetworkCapabilities(network)
            ?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true
        send(JSONObject().put("t", "phone_status").put("battery", percent)
            .put("wifi", wifi).put("model", deviceId))
    }

    private fun ring() {
        val vibrator = getSystemService(Context.VIBRATOR_SERVICE) as android.os.Vibrator
        vibrator.vibrate(android.os.VibrationEffect.createWaveform(
            longArrayOf(0, 500, 300, 500, 300, 900), -1))
        send(JSONObject().put("t", "ringing"))
    }

    private fun search(query: String) {
        val results = org.json.JSONArray()
        val pattern = "%${query.replace("%", "")}%"
        contentResolver.query(
            android.provider.MediaStore.Files.getContentUri("external"),
            arrayOf(android.provider.MediaStore.Files.FileColumns.DISPLAY_NAME,
                android.provider.MediaStore.Files.FileColumns.DATA),
            "${android.provider.MediaStore.Files.FileColumns.DISPLAY_NAME} LIKE ?",
            arrayOf(pattern), null
        )?.use { cursor ->
            while (cursor.moveToNext() && results.length() < 30) {
                results.put(JSONObject().put("type", "file")
                    .put("name", cursor.getString(0)).put("path", cursor.getString(1)))
            }
        }
        for (app in packageManager.getInstalledApplications(0)) {
            val label = packageManager.getApplicationLabel(app).toString()
            if (label.contains(query, true) || app.packageName.contains(query, true)) {
                results.put(JSONObject().put("type", "app").put("name", label)
                    .put("package", app.packageName))
            }
        }
        send(JSONObject().put("t", "search_results").put("query", query).put("results", results))
    }

    fun sendSharedIntent(intent: Intent) {
        val streams = if (intent.action == Intent.ACTION_SEND_MULTIPLE) {
            intent.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM) ?: arrayListOf()
        } else {
            listOfNotNull(intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM))
        }
        for (uri in streams) {
            try {
                val bytes = contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: continue
                val name = uri.lastPathSegment?.substringAfterLast('/') ?: "shared-file"
                send(JSONObject().put("t", "file").put("name", name)
                    .put("data", Base64.encodeToString(bytes, Base64.NO_WRAP)))
            } catch (_: Exception) {
                status = "Could not read shared file"
            }
        }
        intent.getStringExtra(Intent.EXTRA_TEXT)?.takeIf { it.isNotEmpty() }?.let {
            send(JSONObject().put("t", "clip").put("s", it))
        }
    }

    private fun activate(yFrac: Float) {
        active = true
        cx = (screenW - 1).toFloat()
        cy = (yFrac * screenH).coerceIn(0f, screenH - 1f)
        pressing = false
        showCursor()
        placeCursor()
    }

    private fun deactivate() {
        active = false
        pressing = false
        dragPath = null
        hideCursor()
    }

    private fun moveBy(dx: Float, dy: Float) {
        val nx = cx + dx * SENSITIVITY
        if (nx < 0f && dx < 0f) {
            // pushed past the left edge -> hand control back to the PC
            val y = cy / screenH
            send(JSONObject().put("t", "leave").put("y", y.toDouble()))
            sendClipboardToPc()
            deactivate()
            return
        }
        cx = nx.coerceIn(0f, screenW - 1f)
        cy = (cy + dy * SENSITIVITY).coerceIn(0f, screenH - 1f)
        if (pressing) dragPath?.lineTo(cx, cy)
        placeCursor()
    }

    // ---------------- clicks, drags, scroll ----------------

    private fun onDown(button: String) {
        when (button) {
            "right" -> performGlobalAction(GLOBAL_ACTION_BACK)
            "middle" -> performGlobalAction(GLOBAL_ACTION_HOME)
            else -> {
                pressing = true
                pressStartX = cx
                pressStartY = cy
                pressStartTime = System.currentTimeMillis()
                dragPath = Path().apply { moveTo(cx, cy) }
            }
        }
    }

    private fun onUp(button: String) {
        if (button != "left" || !pressing) return
        pressing = false
        val held = System.currentTimeMillis() - pressStartTime
        val moved = abs(cx - pressStartX) + abs(cy - pressStartY)
        val path = dragPath ?: return
        dragPath = null
        when {
            moved < 24f && held < 450 -> gesture(Path().apply { moveTo(cx, cy) }, 50)
            moved < 24f -> gesture(Path().apply { moveTo(cx, cy) }, 700) // long press
            else -> gesture(path, held.coerceIn(120, 1500))
        }
    }

    private fun scroll(steps: Int) {
        if (steps == 0) return
        // wheel down (positive) -> content moves up -> finger swipes up
        val dist = (steps * 260f).coerceIn(-900f, 900f)
        val endY = (cy - dist).coerceIn(0f, screenH - 1f)
        val p = Path().apply { moveTo(cx, cy); lineTo(cx, endY) }
        gesture(p, 140)
    }

    private fun gesture(path: Path, durationMs: Long) {
        val stroke = GestureDescription.StrokeDescription(path, 0, durationMs.coerceAtLeast(1))
        dispatchGesture(GestureDescription.Builder().addStroke(stroke).build(), null, null)
    }

    // ---------------- typing ----------------

    private fun key(k: String, ch: String) {
        when (k) {
            "esc" -> performGlobalAction(GLOBAL_ACTION_BACK)
            "char" -> if (ch.isNotEmpty()) editText("insert", ch)
            "backspace" -> editText("backspace")
            "delete" -> editText("delete")
            "enter" -> {
                val node = findFocus(AccessibilityNodeInfo.FOCUS_INPUT)
                if (node != null && !node.isMultiLine && Build.VERSION.SDK_INT >= 30) {
                    node.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id)
                } else {
                    editText("insert", "\n")
                }
            }
        }
    }

    /**
     * Edits the focused field around the caret.
     * op: "insert" (replaces any selection), "backspace", "delete".
     */
    private fun editText(op: String, ch: String = "") {
        val node = findFocus(AccessibilityNodeInfo.FOCUS_INPUT) ?: return
        if (!node.isEditable) return
        val current = if (node.isShowingHintText) "" else node.text?.toString() ?: ""
        var start = node.textSelectionStart
        var end = node.textSelectionEnd
        if (start < 0 || end < 0) { start = current.length; end = current.length }
        if (start > end) { val t = start; start = end; end = t }
        start = start.coerceIn(0, current.length)
        end = end.coerceIn(0, current.length)

        var before = current.substring(0, start)
        var after = current.substring(end)
        val hadSelection = end > start
        when (op) {
            "insert" -> before += ch
            "backspace" -> if (!hadSelection) before = before.dropLast(1)
            "delete" -> if (!hadSelection) after = after.drop(1)
        }
        val newText = before + after
        val caret = before.length.coerceIn(0, newText.length)

        val args = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, newText)
        }
        node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
        val sel = Bundle().apply {
            putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, caret)
            putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, caret)
        }
        node.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, sel)
    }

    // ---------------- clipboard ----------------

    private fun setClipboard(s: String) {
        if (s.isEmpty()) return
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        cm.setPrimaryClip(ClipData.newPlainText("pc", s))
    }

    private fun setClipboardImage(encoded: String) {
        try {
            val bitmap = android.graphics.BitmapFactory.decodeByteArray(
                Base64.decode(encoded, Base64.DEFAULT), 0,
                Base64.decode(encoded, Base64.DEFAULT).size
            )
            if (bitmap != null) {
                val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newUri(contentResolver, "pc-image", saveClipboardImage(bitmap)))
            }
        } catch (_: Exception) {
            status = "Could not copy image"
        }
    }

    private fun saveClipboardImage(bitmap: android.graphics.Bitmap): Uri {
        val values = android.content.ContentValues().apply {
            put(android.provider.MediaStore.Images.Media.DISPLAY_NAME, "edgebridge-clipboard.png")
            put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/png")
            put(android.provider.MediaStore.Images.Media.RELATIVE_PATH, "Pictures/EdgeBridge")
        }
        val uri = contentResolver.insert(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
            ?: throw IllegalStateException("Could not create image")
        contentResolver.openOutputStream(uri)?.use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        return uri
    }

    private fun receiveFile(name: String, encoded: String) {
        if (name.isEmpty() || encoded.isEmpty()) return
        val safeName = name.substringAfterLast('/').substringAfterLast('\\')
        val values = android.content.ContentValues().apply {
            put(android.provider.MediaStore.Downloads.DISPLAY_NAME, safeName)
            put(android.provider.MediaStore.Downloads.MIME_TYPE,
                MimeTypeMap.getSingleton().getMimeTypeFromExtension(safeName.substringAfterLast('.', "")) ?: "application/octet-stream")
            put(android.provider.MediaStore.Downloads.IS_PENDING, 1)
        }
        try {
            val resolver = contentResolver
            val uri = resolver.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return
            resolver.openOutputStream(uri)?.use { it.write(Base64.decode(encoded, Base64.DEFAULT)) }
            values.clear()
            values.put(android.provider.MediaStore.Downloads.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
        } catch (_: Exception) {
            status = "File transfer failed"
        }
    }

    private fun sendTextMessage(number: String, body: String) {
        if (number.isEmpty() || body.isEmpty()) return
        try {
            SmsManager.getDefault().sendTextMessage(number, null, body, null, null)
            send(JSONObject().put("t", "sms").put("state", "sent").put("number", number))
        } catch (_: Exception) {
            status = "SMS send failed; grant SMS permission"
        }
    }

    private fun answerCall() {
        if (Build.VERSION.SDK_INT >= 26) {
            (getSystemService(TELECOM_SERVICE) as TelecomManager).acceptRingingCall()
        }
    }

    private fun rejectCall() {
        if (Build.VERSION.SDK_INT >= 28) {
            (getSystemService(TELECOM_SERVICE) as TelecomManager).endCall()
        }
    }

    /** Android 10+ only lets the foreground app read the clipboard, so this may be empty. */
    private fun readClipboard(): String = try {
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        cm.primaryClip?.getItemAt(0)?.text?.toString() ?: ""
    } catch (e: Exception) { "" }

    private fun sendClipboardToPc() {
        try {
            val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            val item = cm.primaryClip?.getItemAt(0) ?: return
            val uri = item.uri
            if (uri != null) {
                val bytes = contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: return
                send(JSONObject().put("t", "clip_image")
                    .put("data", Base64.encodeToString(bytes, Base64.NO_WRAP)))
            } else {
                val text = item.coerceToText(this).toString()
                if (text.isNotEmpty()) send(JSONObject().put("t", "clip").put("s", text))
            }
        } catch (_: Exception) {
            val text = readClipboard()
            if (text.isNotEmpty()) send(JSONObject().put("t", "clip").put("s", text))
        }
    }

    // ---------------- cursor overlay ----------------

    private fun buildCursor() {
        val v = object : View(this) {
            private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE }
            private val ring = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                color = Color.parseColor("#1A1A1A"); style = Paint.Style.STROKE; strokeWidth = 4f
            }
            override fun onDraw(canvas: android.graphics.Canvas) {
                val r = width / 2f - 6f
                canvas.drawCircle(width / 2f, height / 2f, r, fill)
                canvas.drawCircle(width / 2f, height / 2f, r, ring)
            }
        }
        v.visibility = View.GONE
        cursor = v
        cursorParams = WindowManager.LayoutParams(
            CURSOR_SIZE, CURSOR_SIZE,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        ).apply { gravity = Gravity.TOP or Gravity.START }
        wm.addView(v, cursorParams)
    }

    private fun showCursor() { cursor?.visibility = View.VISIBLE }
    private fun hideCursor() { cursor?.visibility = View.GONE }

    private fun placeCursor() {
        val v = cursor ?: return
        cursorParams.x = (cx - CURSOR_SIZE / 2f).toInt()
        cursorParams.y = (cy - CURSOR_SIZE / 2f).toInt()
        wm.updateViewLayout(v, cursorParams)
    }

    private fun removeCursor() {
        cursor?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        cursor = null
    }
}
