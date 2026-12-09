<div align="center">

<img src="docs/banner.svg" alt="EdgeBridge: one mouse, one keyboard, two screens" width="100%">

<br><br>

<a href="https://github.com/RR024/cursor-warp/releases/latest"><img alt="Download for Windows" src="https://img.shields.io/badge/Download-Windows_.exe-5CF2C0?style=for-the-badge&logo=windows11&logoColor=0A0E14&labelColor=0A0E14"></a>
&nbsp;
<a href="https://github.com/RR024/cursor-warp/releases/latest"><img alt="Download for Android" src="https://img.shields.io/badge/Download-Android_.apk-9B8CFF?style=for-the-badge&logo=android&logoColor=0A0E14&labelColor=0A0E14"></a>

<img alt="Android 7.0+" src="https://img.shields.io/badge/Android-7.0%2B-9B8CFF?style=flat-square&labelColor=0A0E14">
<img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-5CF2C0?style=flat-square&labelColor=0A0E14">
<img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-7DD3E0?style=flat-square&logo=python&logoColor=white&labelColor=0A0E14">
<img alt="Kotlin" src="https://img.shields.io/badge/Kotlin-Android-9B8CFF?style=flat-square&logo=kotlin&logoColor=white&labelColor=0A0E14">
<img alt="Encrypted sessions" src="https://img.shields.io/badge/Sessions-AES--GCM-5CF2C0?style=flat-square&labelColor=0A0E14">
<a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-FFB454?style=flat-square&labelColor=0A0E14"></a>

<br>

**[Install](#-install)** &nbsp;Â·&nbsp; **[Pair](#-pair-your-phone)** &nbsp;Â·&nbsp; **[Dashboard](#-the-pc-dashboard)** &nbsp;Â·&nbsp; **[Use it](#-use-edgebridge)** &nbsp;Â·&nbsp; **[Troubleshooting](#-troubleshooting)** &nbsp;Â·&nbsp; **[Build](#-build-from-source)**

<br>

<img src="docs/screenshots/hero.png" alt="The EdgeBridge PC dashboard showing a connected phone" width="920">

</div>

<br>

**EdgeBridge** lets you control an Android phone from a Windows PC using your PC's mouse and keyboard over your local Wi-Fi. Move the mouse to the right edge of the PC screen and keep going: the cursor continues on the phone. Move past the phone's left edge and you are back on the PC.

---

## âœ¨ Why EdgeBridge

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>ðŸ–±ï¸ Cross the edge</h3>
      Push the cursor off your screen and it carries on at the same height on the phone. Clicks become taps, drags become swipes, the wheel scrolls.
    </td>
    <td width="33%" valign="top">
      <h3>âŒ¨ï¸ Type with your keyboard</h3>
      Whatever you type on the PC goes straight into the focused text field on the phone. No more thumb typing.
    </td>
    <td width="33%" valign="top">
      <h3>ðŸ“Š A live dashboard</h3>
      See who has control, the phone's battery and network, files moved, session time and a running activity log.
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <h3>ðŸ“ Files and clipboard</h3>
      Send files both ways, share from any Android app, and copy text or images across when control changes hands.
    </td>
    <td width="33%" valign="top">
      <h3>ðŸ” Private by design</h3>
      Pair once with a QR code. Sessions use HMAC-SHA256 proofs and AES-GCM encryption, and you can revoke any phone.
    </td>
    <td width="33%" valign="top">
      <h3>ðŸ“¦ Nothing to install</h3>
      The Windows app is a single portable <code>.exe</code>. Optional extras (notifications, SMS, calls, screen mirroring) stay off until you grant them.
    </td>
  </tr>
</table>

---

## ðŸ§­ How it works

<div align="center">
<img src="docs/how-it-works.svg" alt="Push the cursor to the right edge, control crosses to the phone, push past the phone's left edge to return" width="100%">
</div>

<br>

> [!TIP]
> Stuck on the phone? Press **`Ctrl`+`Shift`+`Esc`** on the PC at any time to return control immediately.

### Requirements

| | |
|---|---|
| ðŸ–¥ï¸ **PC** | A Windows PC |
| ðŸ“± **Phone** | An Android phone running Android 7.0 (API 24) or newer |
| ðŸ“¶ **Network** | Both devices on the same Wi-Fi network |
| ðŸ“² **Apps** | EdgeBridge installed on both devices |

---

## ðŸ“¥ Install

### 1. Download EdgeBridge

Open the repository's **[Releases](https://github.com/RR024/cursor-warp/releases/latest)** page and download one file per device:

| Device | File |
|---|---|
| ðŸ–¥ï¸ Windows PC | `EdgeBridge-Windows-<version>.exe` |
| ðŸ“± Android phone | `EdgeBridge-Android-<version>.apk` |

You can verify the downloads by comparing their SHA-256 hashes with `SHA256SUMS.txt`.

### 2. Install on Windows

1. Download the Windows `.exe` file.
2. Double-click it to open EdgeBridge.
3. If Windows SmartScreen appears, select **More info**, then **Run anyway**.
4. When Windows Firewall asks for network access, allow EdgeBridge on **Private networks**.

The Windows app is portable and does not need a traditional installer.

### 3. Install on Android

1. Copy the APK to your phone, or download it directly in the phone's browser.
2. Open the APK.
3. If Android blocks it, allow installation from that browser or file manager.
4. Open EdgeBridge after installation.

> [!NOTE]
> APK installation depends on your Android version and device settings. EdgeBridge is distributed as a sideloaded app and is not available through Google Play.

---

## ðŸ”— Pair your phone

You only pair once. EdgeBridge remembers the phone and reconnects automatically when it can.

<table>
<tr>
<td width="58%" valign="top">

### Using QR pairing

1. Make sure the PC and phone are on the same Wi-Fi network.
2. Open EdgeBridge on the Windows PC.
3. Open **Pair a phone**.
4. Open EdgeBridge on the Android phone.
5. Tap **Scan QR code**.
6. Scan the QR code shown on the PC.

If the scanner reports an invalid code, restart EdgeBridge on both devices and try again.

### Using a pairing link

If the phone cannot scan the QR code:

1. In the PC app, open **Pair a phone**.
2. Select **Copy pairing link**.
3. Send the link to the phone through a notes app or chat.
4. Open the link on the phone, or copy it and use **Paste pairing link** in the Android app.

</td>
<td width="42%" valign="top">

<img src="docs/screenshots/pair.png" alt="The Pair a phone page with a QR code, address and token" width="100%">

</td>
</tr>
</table>

> [!WARNING]
> Treat the pairing link and QR code like a password. Anyone who gets them may be able to pair with your PC. If one leaks, use **Reset pairing token** on the PC.

### Enable Android accessibility

For mouse and keyboard control, EdgeBridge needs Android accessibility access.

1. Open EdgeBridge on the phone.
2. Tap **Open accessibility settings**.
3. Find EdgeBridge in the Accessibility or Downloaded Apps list.
4. Turn on EdgeBridge.

<details>
<summary><b>The setting is greyed out?</b></summary>

<br>

1. Open the phone's App info for EdgeBridge.
2. Open the menu with the three-dot button.
3. Select **Allow restricted settings**.
4. Return to Accessibility settings and enable EdgeBridge.

</details>

---

## ðŸ“Š The PC dashboard

The Windows app opens a dashboard with live status and everything you need to manage your phones.

<table>
<tr>
<td width="50%" align="center" valign="top">
<img src="docs/screenshots/phone-control.png" alt="Dashboard while the phone has control" width="100%">
<br><sub><b>Overview</b>: the diagram lights up violet while the phone has control.</sub>
</td>
<td width="50%" align="center" valign="top">
<img src="docs/screenshots/waiting.png" alt="Dashboard waiting for a phone" width="100%">
<br><sub><b>Waiting</b>: nothing connected yet, with a shortcut to pairing.</sub>
</td>
</tr>
<tr>
<td width="50%" align="center" valign="top">
<img src="docs/screenshots/shortcuts.png" alt="Keyboard shortcuts page" width="100%">
<br><sub><b>Shortcuts</b>: every keyboard shortcut in one place.</sub>
</td>
<td width="50%" align="center" valign="top">
<img src="docs/screenshots/settings.png" alt="Settings page" width="100%">
<br><sub><b>Settings</b>: start with Windows, tray behaviour and more.</sub>
</td>
</tr>
</table>

<div align="center"><sub>Screenshots show the PC app connected to a simulated test phone.</sub></div>

<br>

- Live PC and phone connection status
- Phone battery and network status
- Files transferred and session time
- File transfer, phone ring and status refresh actions
- Pairing QR code and trusted-phone controls
- Keyboard shortcut information
- Windows startup and tray settings

Closing the dashboard window keeps EdgeBridge running in the system tray. Use the tray menu or **Settings > Quit EdgeBridge** to close it completely.

---

## ðŸŽ® Use EdgeBridge

### Transfer control

| Action | Result |
|---|---|
| Move the PC cursor to the right edge | Control moves to the phone |
| Move, click or drag on the phone | Acts like a touch gesture |
| Move beyond the phone's left edge | Control returns to the PC |
| Press `Ctrl+Shift+Esc` on the PC | Immediately return control to the PC |

The phone acts like a touchscreen rather than showing a real mouse pointer. You can adjust cursor sensitivity by changing `SENSITIVITY` in `InputAccessibilityService.kt` and rebuilding the app.

### Mouse and keyboard

| PC action | Phone result |
|---|---|
| Mouse move | Move the phone cursor |
| Left click | Tap |
| Hold left click without moving | Long press |
| Drag | Swipe or drag |
| Mouse wheel | Scroll |
| Right click | Android Back |
| Middle click | Android Home |
| Type on the PC keyboard | Enter text into the focused Android text field |

Typing works in standard text fields. Secure fields, banking apps and some games may block accessibility text entry.

### Keyboard shortcuts

These work while EdgeBridge has control on the phone:

| Shortcut | Action |
|---|---|
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>Esc</kbd> | Return control to the PC |
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>O</kbd> | Choose and send a PC file to the phone |
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>M</kbd> | Send an SMS from the PC |
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>R</kbd> | Reply to the latest mirrored notification |
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>A</kbd> | Answer the current call |
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>H</kbd> | Reject the current call |
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>I</kbd> | Request phone battery, Wi-Fi and model information |
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>P</kbd> | Ring the phone |
| <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>F</kbd> | Search phone files and installed apps |

### Send files

- **PC to phone:** use **Send file** in the dashboard, or the PC `--send-file` option. Files land in the phone's **Downloads**.
- **Phone to PC:** use Android's Share menu and choose EdgeBridge to send a file or text. Files arrive in the Windows Downloads folder.

---

## ðŸ§© Optional phone features

Open **EdgeBridge > Optional features** on Android to switch on extras:

| | Feature |
|---|---|
| ðŸ”” | Notification mirroring |
| ðŸ’¬ | SMS controls |
| ðŸ“ž | Phone call controls |
| ðŸ“º | Screen mirroring |

Only grant the permissions you want. Cursor and keyboard control do not need any of them.

<details>
<summary><b>Phone screen mirroring</b></summary>

<br>

1. Open **Optional features** in the Android app.
2. Tap **Start phone screen mirroring**.
3. Approve the Android screen-capture prompt.
4. A view-only **EdgeBridge - Phone screen** window opens on the PC.

Screen mirroring is a lightweight JPEG prototype. It has no mouse or touch control and does not match scrcpy's performance.

</details>

---

## ðŸ§¹ Unpair or remove access

- **Remove one phone:** open **Pair a phone** on the PC and select **Revoke** beside that device.
- **Remove every phone:** select **Reset pairing token** on the PC.
- **Uninstall from Android:** Settings > Apps > EdgeBridge > Uninstall.
- **Stop it starting with Windows:** open **Settings** in the PC dashboard and turn off **Start with Windows**.

---

## ðŸ§° Troubleshooting

<details>
<summary><b>The phone cannot connect</b></summary>

<br>

- Confirm that both devices are on the same Wi-Fi network.
- Allow EdgeBridge through Windows Firewall on private networks.
- Restart EdgeBridge on the PC and the phone.
- Open **Pair a phone** and check the trusted-device list.
- If needed, reset the pairing token and pair again.

</details>

<details>
<summary><b>Windows SmartScreen appears</b></summary>

<br>

The Windows executable is not code-signed. Select **More info**, then **Run anyway**, but only if you downloaded the file from this repository's official Releases page.

</details>

<details>
<summary><b>Android blocks the APK</b></summary>

<br>

Allow installation from the browser or file manager that opened the APK. This is Android's security check for apps installed outside Google Play.

</details>

<details>
<summary><b>The cursor or keyboard does not work</b></summary>

<br>

- Confirm that accessibility access is enabled for EdgeBridge on Android.
- Keep EdgeBridge running in the foreground where needed.
- Reopen the accessibility setting if Android turned it off.
- Confirm that control is currently on the phone.
- Verify that the PC app and the Android app are both running.

</details>

<details>
<summary><b>The phone does not appear in the dashboard</b></summary>

<br>

- Check Wi-Fi on both devices.
- Avoid guest or isolated Wi-Fi networks that block local device communication.
- Check Windows Firewall settings.
- Try a pairing link instead of QR pairing.

</details>

<details>
<summary><b>Screen mirroring or notification features do not work</b></summary>

<br>

Open the Android app's **Optional features** page and grant the requested permissions. Android may remove permissions or stop services when the app is restricted by battery-saving settings.

</details>

---

## ðŸ”’ Security notes

EdgeBridge is designed for a trusted local network. Pairing uses a nonce and an HMAC-SHA256 proof, and application messages are encrypted with AES-GCM after pairing.

> [!IMPORTANT]
> The WebSocket connection is **not** TLS-encrypted. Network addresses, packet sizes and timing may stay visible. Use EdgeBridge only on a network you trust.

---

## ðŸ§± Build from source

### Windows

1. Install Python 3.11 or newer.
2. Add Python to `PATH` during installation.
3. Double-click `build-windows.bat`.
4. The executable is created at `dist\EdgeBridge.exe`.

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

Run the PC tests:

```powershell
python -m unittest discover -s pc-agent -p "test_*.py"
```

### Android

Open the `android/` folder in Android Studio, sync the Gradle project and run it on a phone.

To build an APK from the command line:

```powershell
cd android
.\gradlew.bat :app:assembleDebug
```

---

## ðŸ“„ License

EdgeBridge is released under the [MIT License](LICENSE).

---

<div align="center">

Created by **[RR](https://github.com/RR024)**

<sub>If EdgeBridge saves you from reaching for your phone, a â­ helps other people find it.</sub>

</div>

