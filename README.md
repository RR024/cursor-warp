# EdgeBridge

**EdgeBridge** lets you control an Android phone from a Windows PC using your PC's mouse and keyboard over a local Wi-Fi connection.

Move the mouse to the right edge of the PC screen to control the phone. Move past the phone's left edge to return control to the PC.

## Requirements

- A Windows PC
- An Android phone running Android 7.0 (API 24) or newer
- Both devices connected to the same Wi-Fi network
- EdgeBridge installed on both devices

## Installation

### 1. Download EdgeBridge

Go to the repository's **Releases** page and download:

| Device | File |
|---|---|
| Windows PC | `EdgeBridge-Windows-<version>.exe` |
| Android phone | `EdgeBridge-Android-<version>.apk` |

You can verify the downloaded files by comparing their SHA-256 hashes with `SHA256SUMS.txt`.

### 2. Install EdgeBridge on Windows

1. Download the Windows `.exe` file.
2. Double-click it to open EdgeBridge.
3. If Windows SmartScreen appears, select **More info**, then **Run anyway**.
4. When Windows Firewall asks for network access, allow EdgeBridge on **Private networks**.

The Windows app is portable and does not require a traditional installer.

### 3. Install EdgeBridge on Android

1. Copy the APK to your phone or download it directly in the phone's browser.
2. Open the APK.
3. If Android blocks it, allow installation from that browser or file manager.
4. Open EdgeBridge after installation.

> APK installation may depend on your Android version and device settings. EdgeBridge is currently distributed as a sideloaded app and is not available through Google Play.

## Pair Your Phone

You only need to pair once. EdgeBridge will remember the paired phone and reconnect automatically when possible.

### Using QR pairing

1. Make sure the PC and phone are on the same Wi-Fi network.
2. Open EdgeBridge on the Windows PC.
3. Open **Pair a phone**.
4. Open EdgeBridge on the Android phone.
5. Tap **Scan QR code**.
6. Scan the QR code shown on the PC.

If the QR scanner reports an invalid code, restart the EdgeBridge app on both devices and try again.

### Using a pairing link

If the phone cannot scan the QR code:

1. In the PC app, open **Pair a phone**.
2. Select **Copy pairing link**.
3. Send the link to the phone through a notes app or chat.
4. Open the link on the phone, or copy it and use **Paste pairing link** in the Android app.

Treat the pairing link like a password. Anyone who receives it may be able to pair with the PC.

## Enable Android Accessibility

For mouse and keyboard control, EdgeBridge needs Android accessibility access.

1. Open EdgeBridge on the phone.
2. Tap **Open accessibility settings**.
3. Find EdgeBridge in the Accessibility or Downloaded Apps list.
4. Turn on EdgeBridge.

If Android disables the setting or shows it as greyed out:

1. Open the phone's App info for EdgeBridge.
2. Open the menu with the three-dot button.
3. Select **Allow restricted settings**.
4. Return to Accessibility settings and enable EdgeBridge.

## Use EdgeBridge

### Transfer Control

| Action | Result |
|---|---|
| Move the PC cursor to the right edge | Control moves to the phone |
| Move/click/drag on the phone | Acts like a touch gesture |
| Move beyond the phone's left edge | Control returns to the PC |
| Press `Ctrl+Shift+Esc` on the PC | Immediately return control to the PC |

The phone acts like a touchscreen rather than presenting a real mouse pointer. Cursor sensitivity can be adjusted by rebuilding the app and changing `SENSITIVITY` in `InputAccessibilityService.kt`.

### Mouse and Keyboard Controls

| PC action | Phone result |
|---|---|
| Mouse move | Move the phone cursor/position |
| Left click | Tap |
| Hold left click without moving | Long press |
| Drag | Swipe or drag |
| Mouse wheel | Scroll |
| Right click | Android back |
| Middle click | Android home |
| Type with the PC keyboard | Enter text into a focused Android text field |

Typing works in standard text fields. Secure fields, banking apps, and some games may block accessibility text entry.

### PC Dashboard

The Windows dashboard provides:

- Live PC and phone connection status
- Phone battery and network status
- Files transferred and session time
- File transfer, phone ring, and status refresh actions
- Pairing QR code and trusted-phone controls
- Keyboard shortcut information
- Windows startup and tray settings

Closing the dashboard window keeps EdgeBridge running in the system tray. Use the tray menu or **Settings > Quit EdgeBridge** to close it completely.

## Optional Phone Features

Open **EdgeBridge > Optional features** on Android to choose additional capabilities:

- Notification mirroring
- SMS controls
- Phone call controls
- Screen mirroring

Only grant the permissions you want to use. Cursor and keyboard control do not require the optional features.

### Send Files

- To send a file from Windows to the phone, use **Send file** in the dashboard or the PC `--send-file` option.
- Files received on the phone are saved to **Downloads**.
- To send a file or text from the phone to the PC, use Android's Share menu and select EdgeBridge.
- Files received on the PC are saved to the Windows Downloads folder.

### Keyboard Shortcuts on the Phone

These shortcuts are available while EdgeBridge has control on the phone:

| Shortcut | Action |
|---|---|
| `Ctrl+Shift+Esc` | Return control to the PC |
| `Ctrl+Shift+O` | Choose and send a PC file to the phone |
| `Ctrl+Shift+M` | Send an SMS from the PC |
| `Ctrl+Shift+R` | Reply to the latest mirrored notification |
| `Ctrl+Shift+A` | Answer the current call |
| `Ctrl+Shift+H` | Reject the current call |
| `Ctrl+Shift+I` | Request phone battery, Wi-Fi, and model information |
| `Ctrl+Shift+P` | Ring the phone |
| `Ctrl+Shift+F` | Search phone files and installed apps |

### Phone Screen Mirroring

1. Open **Optional features** in the Android app.
2. Tap **Start phone screen mirroring**.
3. Approve the Android screen-capture prompt.
4. A view-only **EdgeBridge - Phone screen** window opens on the PC.

Screen mirroring is a lightweight JPEG prototype. It does not provide mouse control, touch control, or scrcpy-level performance.

## Unpair or Remove Access

- To remove a phone from the PC, open **Pair a phone** and select **Revoke** beside that device.
- To invalidate every existing pairing, select **Reset pairing token** on the PC.
- To remove EdgeBridge from Android, use Android **Settings > Apps > EdgeBridge > Uninstall**.
- To disable EdgeBridge at Windows login, open **Settings** in the PC dashboard and turn off **Start with Windows**.

## Troubleshooting

### The phone cannot connect

- Confirm that both devices are on the same Wi-Fi network.
- Allow EdgeBridge through Windows Firewall on private networks.
- Restart EdgeBridge on the PC and phone.
- Open **Pair a phone** and confirm the trusted-device list.
- If needed, reset the pairing token and pair again.

### Windows SmartScreen appears

The Windows executable is not code-signed. Select **More info**, then **Run anyway** only if you downloaded the file from this repository's official Releases page.

### Android blocks the APK

Allow installation from the browser or file manager that opened the APK. This is an Android security check for apps installed outside Google Play.

### The cursor or keyboard does not work

- Confirm that accessibility access is enabled for EdgeBridge on Android.
- Keep EdgeBridge running in the foreground where needed.
- Reopen the accessibility setting if Android disabled it.
- Confirm that control is currently on the phone.
- Verify that the PC app and Android app are both running.

### The phone does not appear in the dashboard

- Check Wi-Fi on both devices.
- Avoid guest or isolated Wi-Fi networks that block local device communication.
- Check Windows Firewall settings.
- Try a pairing link instead of QR pairing.

### Screen mirroring or notification features do not work

Open the Android app's **Optional features** page and grant the requested permissions. Android may remove permissions or stop services when the app is restricted by battery-saving settings.

## Security Notes

EdgeBridge is designed for a trusted local network. Pairing uses a nonce and HMAC-SHA256 proof, and application messages are encrypted with AES-GCM after pairing.

The WebSocket connection is not TLS-encrypted. Network addresses, packet sizes, and timing may remain visible. Use EdgeBridge only on a trusted network.

## Build from Source

### Windows

1. Install Python 3.11 or newer.
2. Add Python to `PATH` during installation.
3. Double-click `build-windows.bat`.
4. The executable will be created at `dist\EdgeBridge.exe`.

Run the PC app from source:

```powershell
cd pc-agent
pip install -r requirements.txt
python agent.py
```

Useful options:

```text
--minimized
--no-tray
--port N
--send-file PATH
--revoke-device ID
--restore-device ID
```

Run PC tests:

```powershell
python -m unittest discover -s pc-agent -p "test_*.py"
```

### Android

Open the `android/` folder in Android Studio, sync the Gradle project, and run it on a phone.

To build an APK from the command line:

```powershell
cd android
.\gradlew.bat :app:assembleDebug
```

## License

EdgeBridge is released under the [MIT License](LICENSE).

## Credits

Created by **RR**.
