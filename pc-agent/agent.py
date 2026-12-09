
#!/usr/bin/env python3
"""EdgeBridge PC agent.

Push the cursor against the right edge of the screen and control passes to the
phone. Push the phone cursor against its left edge and control returns here.

How capture works (cross-platform, no low-level hooks):
  * While the PC has control, a global pynput listener only watches for the
    cursor touching the right screen edge.
  * On handoff, a transparent full-screen Tk window grabs mouse + keyboard.
    Mouse movement is measured as distance from the screen centre, then the
    cursor is warped back to the centre. Those deltas go to the phone.
  * Emergency exit: Ctrl+Shift+Esc inside the capture window.
"""
import argparse
import asyncio
import base64
import hmac
import json
import os
import queue
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from pathlib import Path

import customtkinter as ctk
import websockets
from pynput import mouse
from cryptography.exceptions import InvalidTag
from protocol import decrypt_message, derive_key, encrypt_message, handshake_proof
import branding
import startup
from dashboard import Dashboard

try:  # the tray icon is optional (and unavailable on some Linux setups)
    import pystray
except Exception:  # pragma: no cover - depends on the desktop environment
    pystray = None

try:
    from _version import VERSION  # written by the build scripts
except ImportError:
    VERSION = "dev"

CONFIG = Path.home() / ".edgebridge.json"
DOWNLOADS = Path.home() / "Downloads"
EDGE_COOLDOWN = 0.6  # seconds after a handoff before the edge can trigger again
DEFAULT_SETTINGS = {
    "autostart": False,
    "start_hidden": False,
    "reopen_on_disconnect": True,
    "mute_on_call": True,
}
_config_lock = threading.Lock()


def _read_config_unlocked() -> dict:
    if not CONFIG.exists():
        return {}
    try:
        text = CONFIG.read_text()
        if not text.strip(" \t\r\n\0\ufeff"):
            return {}
        data = json.loads(text)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read EdgeBridge configuration: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("EdgeBridge configuration must contain a JSON object")
    return data


def update_config(mutate) -> dict:
    """Read-modify-write the config file under a lock (GUI and network threads share it)."""
    with _config_lock:
        data = _read_config_unlocked()
        mutate(data)
        try:
            CONFIG.write_text(json.dumps(data))
        except OSError as exc:
            raise RuntimeError(f"Could not save EdgeBridge configuration: {exc}") from exc
        try:
            os.chmod(CONFIG, 0o600)
        except OSError:
            pass
        return data


def read_config() -> dict:
    with _config_lock:
        return _read_config_unlocked()


def new_token() -> str:
    return secrets.token_hex(32)


def load_token() -> str:
    token = read_config().get("token")
    if isinstance(token, str) and re.fullmatch(r"[0-9a-f]{64}", token):
        return token
    token = new_token()
    update_config(lambda data: data.__setitem__("token", token))
    return token


def local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def port_free(port: int) -> bool:
    """False when another EdgeBridge (or anything else) already listens on the port."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def clipboard_image():
    try:
        from PIL import ImageGrab
        image = ImageGrab.grabclipboard()
        if hasattr(image, "save"):
            import io
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        pass
    return ""


def set_clipboard_image(encoded: str):
    try:
        import io
        from PIL import Image
        import win32clipboard
        image = Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGB")
        output = io.BytesIO()
        image.save(output, "BMP")
        dib = output.getvalue()[14:]
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(8, dib)
        finally:
            win32clipboard.CloseClipboard()
    except Exception as exc:
        print(f"[clip] image clipboard unavailable: {exc}")


def mute_pc(muted: bool):
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        device = AudioUtilities.GetSpeakers()
        volume = device.EndpointVolume
        volume.SetMute(1 if muted else 0, None)
    except Exception as exc:
        print(f"[automation] PC audio control unavailable: {exc}")


def print_pairing_qr(payload: str):
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(payload)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except Exception:
        print("Install qrcode to render the QR; use the payload above meanwhile.")


class Agent:
    def __init__(self, port: int, token: str, initial_files=None,
                 use_tray: bool = True, start_hidden: bool = False):
        self.port = port
        self.token = token
        self.version = VERSION
        self.config_path = CONFIG
        self.ws = None  # connected, authenticated phone
        self.loop = None
        self.captured = False
        self.last_handoff = 0.0
        self.inbox: "queue.Queue[tuple]" = queue.Queue()  # network/listener -> Tk thread
        self.held: set[str] = set()
        self.mouse_ctl = mouse.Controller()
        self.downloads = DOWNLOADS
        self.downloads.mkdir(parents=True, exist_ok=True)
        self.last_notification_key = ""
        self.pending_files = [Path(p) for p in (initial_files or [])]
        self.session_key = None
        self.device_id = ""
        self.trusted_devices = self._load_trusted_devices()
        self.revoked_devices = self._load_revoked_devices()
        self._presence_timer = None
        self._last_rejection = 0.0
        self.phone_status = {}
        self.settings = self._load_settings()
        self.mute_on_call = self.settings["mute_on_call"]
        self.pairing_host = f"{local_ip()}:{port}"
        self.use_tray = use_tray and pystray is not None
        self.start_hidden = start_hidden
        self.tray_icon = None
        self.tray_thread = None
        self.events = []  # (time, text, kind), oldest first
        self.dash = None

        ctk.set_appearance_mode("dark")
        self.root = ctk.CTk()
        self.root.withdraw()
        self.sw = self.root.winfo_screenwidth()
        self.sh = self.root.winfo_screenheight()
        self.cx, self.cy = self.sw // 2, self.sh // 2
        self.overlay = None
        self.mirror_window = None
        self.mirror_label = None
        self.mirror_photo = None
        self.pending_move = [0, 0]
        self.move_flush_id = None

    # ---------------- pairing info ----------------
    @property
    def pairing_uri(self) -> str:
        return f"edgebridge://pair?host={self.pairing_host}&token={self.token}"

    @property
    def pairing_text(self) -> str:
        return (
            f"Phone address: {self.pairing_host}\n"
            f"Pairing token: {self.token}\n\n"
            "Push the cursor against the RIGHT edge once the phone is connected.\n"
            "Emergency exit: Ctrl+Shift+Esc"
        )

    # ---------------- activity log + dashboard ----------------
    def _record_event(self, message: str, kind: str = "info"):
        """Tk thread only. Other threads put ("event", (text, kind)) on the inbox."""
        ts = time.strftime("%H:%M:%S")
        self.events.append((ts, message, kind))
        del self.events[:-100]
        if self.dash is not None:
            self.dash.record_event(message, kind, ts)

    def _post_event(self, message: str, kind: str = "info"):
        self.inbox.put(("event", (message, kind)))

    def _open_dashboard(self, page=None):
        if self.dash is not None:
            self.dash.show(page)

    # pystray only accepts menu callbacks that take (icon, item) -- keep these two-argument
    def _show_dashboard(self, _icon=None, _item=None):
        self.root.after(0, self._open_dashboard)

    def on_dashboard_close(self):
        """The window's close button: hide to the tray, or quit if there is no tray."""
        if self.tray_icon is not None:
            self.dash.hide()
        else:
            self.quit()

    def _show_pairing_info(self, _icon=None, _item=None):
        self.root.after(0, lambda: self._open_dashboard("pair"))

    def _quit_from_tray(self, _icon, _item):
        self.root.after(0, self.quit)

    def quit(self):
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def start_tray(self):
        if not self.use_tray:
            return
        menu = pystray.Menu(
            pystray.MenuItem("Open dashboard", self._show_dashboard, default=True),
            pystray.MenuItem("Show pairing QR code", self._show_pairing_info),
            pystray.MenuItem("Exit EdgeBridge", self._quit_from_tray),
        )
        self.tray_icon = pystray.Icon(
            "edgebridge", branding.make_logo(64), "EdgeBridge", menu
        )
        self.tray_thread = threading.Thread(
            target=self.tray_icon.run, name="edgebridge-tray", daemon=True
        )
        self.tray_thread.start()

    # ---------------- settings ----------------
    def _load_settings(self):
        settings = dict(DEFAULT_SETTINGS)
        try:
            stored = read_config().get("settings", {})
        except RuntimeError:
            stored = {}
        if isinstance(stored, dict):
            settings.update({k: bool(v) for k, v in stored.items() if k in DEFAULT_SETTINGS})
        if startup.supported():
            settings["autostart"] = startup.is_enabled()  # the system is the source of truth
        return settings

    def setting(self, key) -> bool:
        return bool(self.settings.get(key, DEFAULT_SETTINGS.get(key, False)))

    def set_setting(self, key, value):
        """Returns (ok, error message)."""
        value = bool(value)
        try:
            if key == "autostart":
                if not startup.supported():
                    return False, "Starting at login is not supported on this system."
                startup.set_enabled(value)
            self.settings[key] = value
            if key == "mute_on_call":
                self.mute_on_call = value
            update_config(lambda d: d.setdefault("settings", {}).__setitem__(key, value))
        except Exception as exc:
            return False, str(exc)
        return True, ""

    # ---------------- trusted / revoked phones ----------------
    def _load_trusted_devices(self):
        try:
            return read_config().get("trusted_devices", {})
        except RuntimeError:
            return {}

    def _save_trusted_devices(self):
        update_config(lambda d: d.__setitem__("trusted_devices", dict(self.trusted_devices)))

    def _load_revoked_devices(self):
        try:
            return read_config().get("revoked_devices", {})
        except RuntimeError:
            return {}

    def device_rows(self):
        rows = []
        ids = list(dict.fromkeys(list(self.trusted_devices) + list(self.revoked_devices)))
        for device_id in ids:
            seen = self.trusted_devices.get(device_id, {}).get("last_seen")
            rows.append({
                "id": device_id,
                "last_seen": time.strftime("%d %b %H:%M", time.localtime(seen)) if seen else "never",
                "revoked": device_id in self.revoked_devices,
                "connected": bool(self.ws) and device_id == self.device_id,
            })
        return rows

    def _close_phone(self, code: int, reason: str):
        ws, loop = self.ws, self.loop
        if ws is not None and loop is not None:
            asyncio.run_coroutine_threadsafe(ws.close(code=code, reason=reason), loop)

    def revoke_device(self, device_id: str):
        entry = {"revoked_at": int(time.time())}
        self.revoked_devices[device_id] = entry
        update_config(lambda d: d.setdefault("revoked_devices", {}).__setitem__(device_id, entry))
        if self.ws is not None and device_id == self.device_id:
            self._close_phone(4003, "device revoked")
        self._record_event(f"Revoked phone {device_id[:12]}", "warn")

    def restore_device(self, device_id: str):
        self.revoked_devices.pop(device_id, None)
        update_config(lambda d: d.get("revoked_devices", {}).pop(device_id, None))
        self._record_event(f"Restored phone {device_id[:12]}", "ok")

    def reset_token(self):
        token = new_token()
        update_config(lambda d: d.__setitem__("token", token))
        self.token = token
        self._close_phone(4001, "pairing token reset")
        self._record_event("Pairing token reset. Pair your phone again.", "warn")

    # ---------------- dashboard actions ----------------
    def pick_and_send_file(self):
        if not self.ws:
            return
        path = filedialog.askopenfilename(
            parent=self.dash or self.root, title="Send a file to your phone"
        )
        if path:
            try:
                self.send_file(Path(path))
            except OSError as exc:
                messagebox.showerror("EdgeBridge", f"Could not send that file:\n{exc}",
                                     parent=self.dash or self.root)

    def ring_phone(self):
        if self.ws:
            self.send({"t": "phone_ring"})
            self._record_event("Asked the phone to ring", "phone")

    def request_status(self):
        if self.ws:
            self.send({"t": "phone_status"})

    def open_downloads(self):
        try:
            if sys.platform == "win32":
                os.startfile(self.downloads)  # noqa: S606 - opens a folder the user owns
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(self.downloads)])
            else:
                subprocess.Popen(["xdg-open", str(self.downloads)])
        except Exception as exc:
            messagebox.showerror("EdgeBridge", f"Could not open the folder:\n{exc}",
                                 parent=self.dash or self.root)

    # ---------------- networking (asyncio thread) ----------------
    def start_server(self):
        def run():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_until_complete(self._serve())

        threading.Thread(target=run, daemon=True).start()

    async def _serve(self):
        try:
            async with websockets.serve(self._handler, "0.0.0.0", self.port):
                await asyncio.Future()
        except OSError as exc:
            self._post_event(f"Could not listen on port {self.port}: {exc}", "err")

    def _note_rejection(self, text: str):
        """Log a refused connection, at most once every 30 s (phones retry every few seconds)."""
        now = time.time()
        if now - self._last_rejection > 30:
            self._last_rejection = now
            self._post_event(text, "warn")

    async def _handler(self, ws):
        try:
            hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
        except (asyncio.TimeoutError, json.JSONDecodeError, websockets.ConnectionClosed):
            return
        if not isinstance(hello, dict) or hello.get("t") != "hello":
            await ws.close(code=4001, reason="invalid hello")
            return
        client_nonce = hello.get("nonce", "")
        if not isinstance(client_nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", client_nonce):
            await ws.close(code=4002, reason="invalid nonce")
            return
        device_id = hello.get("device_id", "phone")
        if not isinstance(device_id, str) or not device_id:
            await ws.close(code=4002, reason="invalid device id")
            return
        if device_id in self.revoked_devices:
            self._note_rejection("A revoked phone tried to connect")
            await ws.close(code=4003, reason="device revoked")
            return
        server_nonce = secrets.token_hex(16)
        await ws.send(json.dumps({"t": "challenge", "server_nonce": server_nonce}))
        try:
            auth = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
        except (asyncio.TimeoutError, json.JSONDecodeError, websockets.ConnectionClosed):
            await ws.close(code=4002, reason="authentication timed out")
            return
        expected_proof = handshake_proof(
            self.token, "client", client_nonce, server_nonce, device_id
        )
        if (
            not isinstance(auth, dict)
            or auth.get("t") != "auth"
            or not isinstance(auth.get("proof"), str)
            or not hmac.compare_digest(auth["proof"], expected_proof)
        ):
            self._note_rejection("A connection with the wrong pairing token was refused")
            await ws.close(code=4001, reason="authentication failed")
            return

        session_key = derive_key(self.token, client_nonce, server_nonce)
        server_proof = handshake_proof(
            self.token, "server", client_nonce, server_nonce, device_id
        )
        previous_ws = self.ws
        self.ws = ws
        self.session_key = session_key
        self.device_id = device_id
        if previous_ws is not None and previous_ws is not ws:
            asyncio.create_task(
                previous_ws.close(code=4004, reason="replaced by a newer connection")
            )
        self.trusted_devices[device_id] = {"last_seen": int(time.time())}
        self._save_trusted_devices()
        await ws.send(json.dumps({
            "t": "session", "server_nonce": server_nonce, "proof": server_proof
        }))
        for path in self.pending_files:
            self.send_file(path)
        self.pending_files.clear()
        print(f"[+] phone connected ({hello.get('w')}x{hello.get('h')})")
        self.inbox.put(("connected", device_id))
        try:
            async for raw in ws:
                if self.ws is not ws:
                    break
                msg = json.loads(raw)
                if msg.get("t") != "secure":
                    continue
                try:
                    msg = decrypt_message(session_key, msg)
                except (InvalidTag, KeyError, TypeError, ValueError) as exc:
                    print(f"[-] rejected invalid secure message: {exc}")
                    await ws.close(code=4005, reason="invalid secure message")
                    break
                self.inbox.put(("net", (ws, msg)))
        except websockets.ConnectionClosed:
            pass
        finally:
            if self.ws is ws:
                print("[-] phone disconnected")
                self.ws = None
                self.session_key = None
                self.inbox.put(("disconnected", None))
                self.inbox.put(("net", (ws, {"t": "leave", "y": 0.5, "forced": True})))

    def send(self, msg: dict):
        ws = self.ws
        session_key = self.session_key
        if ws and self.loop and session_key:
            packet = encrypt_message(session_key, msg)
            asyncio.run_coroutine_threadsafe(ws.send(json.dumps(packet)), self.loop)

    def send_file(self, path: Path):
        """Send a local file to the phone; the phone stores it in Downloads."""
        if not path.is_file():
            raise FileNotFoundError(path)
        if not self.ws:
            self.pending_files.append(path)
            return
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        self.send({"t": "file", "name": path.name, "data": data})
        self.inbox.put(("transfer", ("out", path.name)))  # may run off the Tk thread

    def _receive_file(self, msg: dict):
        name = Path(msg.get("name", "received.bin")).name or "received.bin"
        target = self.downloads / name
        if target.exists():
            target = self.downloads / f"{target.stem}-{int(time.time())}{target.suffix}"
        try:
            target.write_bytes(base64.b64decode(msg["data"], validate=True))
            print(f"[file] received {target}")
            self._record_event(f"File received: {target.name}", "phone")
            self.dash.add_transfer("in")
        except (KeyError, ValueError):
            print("[file] rejected malformed transfer")
            self._record_event("Malformed file transfer rejected", "warn")

    def _show_notification(self, msg: dict):
        title = msg.get("title", "Phone notification")
        text = msg.get("text", "")
        self.last_notification_key = msg.get("key", "")
        print(f"[notification] {title}: {text}")
        self._record_event(f"Notification: {title}")

    def _show_status(self, msg: dict):
        self.phone_status = msg
        print(f"[phone] {msg.get('model', 'phone')} battery={msg.get('battery', '?')}% "
              f"wifi={'yes' if msg.get('wifi') else 'no'}")
        first = not self.dash.phone  # only log the first report; it repeats every 15 s
        self.dash.set_phone_status(msg)
        if first:
            self._record_event(
                f"Phone status: {msg.get('model', 'phone')}, "
                f"battery {msg.get('battery', '?')}%", "phone"
            )

    def _show_search(self, msg: dict):
        rows = msg.get("results", [])
        print(f"[search] {msg.get('query', '')}:")
        for row in rows:
            print(f"  {row.get('type')}: {row.get('name')} {row.get('path', row.get('package', ''))}")
        self._record_event(f"Search returned {len(rows)} result(s)")

    def _show_screen_frame(self, encoded: str):
        try:
            import io
            from PIL import Image, ImageTk
            image = Image.open(io.BytesIO(base64.b64decode(encoded)))
            image.thumbnail((600, 900))
            if self.mirror_window is None or not self.mirror_window.winfo_exists():
                self.mirror_window = tk.Toplevel(self.root)
                self.mirror_window.title("EdgeBridge - Phone screen")
                self.mirror_window.protocol("WM_DELETE_WINDOW", self._close_mirror)
                self.mirror_label = tk.Label(self.mirror_window, bg="black")
                self.mirror_label.pack()
            self.mirror_photo = ImageTk.PhotoImage(image)
            self.mirror_label.configure(image=self.mirror_photo)
        except Exception as exc:
            print(f"[mirror] frame unavailable: {exc}")

    def _close_mirror(self):
        if self.mirror_window is not None:
            self.mirror_window.destroy()
        self.mirror_window = None
        self.mirror_label = None
        self.mirror_photo = None

    def _send_sms_dialog(self):
        number = simpledialog.askstring("EdgeBridge SMS", "Phone number:", parent=self.overlay)
        body = simpledialog.askstring("EdgeBridge SMS", "Message:", parent=self.overlay)
        if number and body:
            self.send({"t": "sms_send", "number": number, "body": body})

    # ---------------- edge detection (pynput thread) ----------------
    def start_edge_watch(self):
        def on_move(x, y):
            if self.captured or not self.ws:
                return
            if time.time() - self.last_handoff < EDGE_COOLDOWN:
                return
            if x >= self.sw - 1:
                self.inbox.put(("enter", y / self.sh))

        mouse.Listener(on_move=on_move).start()

    # ---------------- capture overlay (Tk thread) ----------------
    def _enter(self, y_frac: float):
        if self.captured or not self.ws:
            return
        self._clear_pending_move()
        self.captured = True
        self.held.clear()
        self._record_event("Control handed to phone", "phone")
        self.dash.set_control(True)
        try:
            clip = self.root.clipboard_get()
        except tk.TclError:
            clip = ""
        self.send({"t": "enter", "y": max(0.0, min(1.0, y_frac))})
        image = clipboard_image()
        if image:
            self.send({"t": "clip_image", "data": image})
        elif clip:
            self.send({"t": "clip", "s": clip})

        ov = tk.Toplevel(self.root)
        self.overlay = ov
        ov.overrideredirect(True)
        ov.geometry(f"{self.sw}x{self.sh}+0+0")
        ov.attributes("-topmost", True)
        try:
            ov.attributes("-alpha", 0.01)
        except tk.TclError:
            pass
        ov.configure(bg="black", cursor="none")
        ov.bind("<Motion>", self._on_motion)
        for n in (1, 2, 3):
            ov.bind(f"<ButtonPress-{n}>", lambda e, n=n: self._button(n, True))
            ov.bind(f"<ButtonRelease-{n}>", lambda e, n=n: self._button(n, False))
        ov.bind("<MouseWheel>", self._on_wheel)
        ov.bind("<Button-4>", lambda e: self._send_scroll(-1))
        ov.bind("<Button-5>", lambda e: self._send_scroll(1))
        ov.bind("<KeyPress>", self._on_key_down)
        ov.bind("<KeyRelease>", self._on_key_up)
        ov.bind("<Control-Shift-o>", lambda e: self._choose_file())
        ov.update_idletasks()
        ov.focus_force()
        try:
            ov.grab_set_global()
        except tk.TclError:
            ov.grab_set()
        self.mouse_ctl.position = (self.cx, self.cy)
        print("[>] control -> phone")

    def _choose_file(self):
        path = filedialog.askopenfilename(parent=self.overlay)
        if path:
            self.send_file(Path(path))

    def _release(self, y_frac: float = 0.5):
        if not self.captured:
            return
        self._clear_pending_move()
        self.captured = False
        if self.overlay is not None:
            try:
                self.overlay.grab_release()
            except tk.TclError:
                pass
            self.overlay.destroy()
            self.overlay = None
        self.last_handoff = time.time()
        y = int(max(0.0, min(1.0, y_frac)) * (self.sh - 1))
        self.mouse_ctl.position = (self.sw - 40, y)
        print("[<] control -> PC")
        self._record_event("Control returned to PC", "ok")
        self.dash.set_control(False)

    def _on_motion(self, e):
        dx, dy = e.x_root - self.cx, e.y_root - self.cy
        if dx or dy:
            self.pending_move[0] += dx
            self.pending_move[1] += dy
            if self.move_flush_id is None:
                self.move_flush_id = self.root.after(8, self._flush_move)
            self.mouse_ctl.position = (self.cx, self.cy)

    def _flush_move(self):
        self.move_flush_id = None
        dx, dy = self.pending_move
        self.pending_move[:] = [0, 0]
        if self.captured and (dx or dy):
            self.send({"t": "move", "dx": dx, "dy": dy})

    def _flush_move_before_action(self):
        if self.move_flush_id is not None:
            try:
                self.root.after_cancel(self.move_flush_id)
            except tk.TclError:
                pass
        self._flush_move()

    def _clear_pending_move(self):
        if self.move_flush_id is not None:
            try:
                self.root.after_cancel(self.move_flush_id)
            except tk.TclError:
                pass
        self.move_flush_id = None
        self.pending_move[:] = [0, 0]

    def _button(self, n: int, down: bool):
        self._flush_move_before_action()
        name = {1: "left", 2: "middle", 3: "right"}[n]
        self.send({"t": "down" if down else "up", "b": name})

    def _send_scroll(self, steps: int):
        self._flush_move_before_action()
        self.send({"t": "scroll", "dy": steps})

    def _on_wheel(self, e):
        steps = -int(e.delta / 120) or (-1 if e.delta > 0 else 1)
        self._send_scroll(steps)

    def _on_key_down(self, e):
        self._flush_move_before_action()
        self.held.add(e.keysym)
        ctrl = any(k.startswith("Control") for k in self.held)
        shift = any(k.startswith("Shift") for k in self.held)
        if e.keysym == "Escape" and ctrl and shift:
            self.send({"t": "leave_ack"})
            self._release(0.5)
            return
        if ctrl and shift and e.keysym.lower() == "o":
            self._choose_file()
            return
        if ctrl and shift and e.keysym.lower() == "m":
            self._send_sms_dialog()
            return
        if ctrl and shift and e.keysym.lower() == "r" and self.last_notification_key:
            reply = simpledialog.askstring("EdgeBridge reply", "Reply:", parent=self.overlay)
            if reply:
                self.send({"t": "notification_reply", "key": self.last_notification_key, "text": reply})
            return
        if ctrl and shift and e.keysym.lower() == "a":
            self.send({"t": "call_answer"})
            return
        if ctrl and shift and e.keysym.lower() == "h":
            self.send({"t": "call_reject"})
            return
        if ctrl and shift and e.keysym.lower() == "i":
            self.send({"t": "phone_status"})
            return
        if ctrl and shift and e.keysym.lower() == "p":
            self.send({"t": "phone_ring"})
            return
        if ctrl and shift and e.keysym.lower() == "f":
            query = simpledialog.askstring("EdgeBridge search", "Search phone files/apps:", parent=self.overlay)
            if query:
                self.send({"t": "phone_search", "query": query})
            return
        special = {
            "BackSpace": "backspace", "Return": "enter", "Tab": "tab",
            "Escape": "esc", "Delete": "delete",
        }
        if e.keysym in special:
            self.send({"t": "key", "k": special[e.keysym]})
        elif e.char and len(e.char) == 1 and ord(e.char) >= 32 and not ctrl:
            self.send({"t": "key", "k": "char", "ch": e.char})

    def _on_key_up(self, e):
        self.held.discard(e.keysym)

    # ---------------- main loop ----------------
    def _pump(self):
        try:
            while True:
                kind, payload = self.inbox.get_nowait()
                if kind == "event":
                    text, event_kind = payload
                    self._record_event(text, event_kind)
                elif kind == "connected":
                    self._record_event(f"Phone connected: {payload}", "ok")
                    self.dash.set_connection(True, payload)
                    self.dash.refresh_devices()
                elif kind == "disconnected":
                    self._record_event("Phone disconnected", "warn")
                    self.dash.set_connection(False)
                    self.dash.refresh_devices()
                    if self.setting("reopen_on_disconnect"):
                        self._open_dashboard()
                elif kind == "transfer":
                    direction, name = payload
                    if direction == "out":
                        self._record_event(f"File sent: {name}", "ok")
                        self.dash.add_transfer("out")
                elif kind == "enter":
                    self._enter(payload)
                elif kind == "net":
                    source_ws, payload = payload
                    if source_ws is not self.ws and not (
                        self.ws is None and payload.get("forced")
                    ):
                        continue
                    t = payload.get("t")
                    if t == "leave":
                        self._release(payload.get("y", 0.5))
                    elif t == "clip" and payload.get("s"):
                        self.root.clipboard_clear()
                        self.root.clipboard_append(payload["s"])
                    elif t == "clip_image" and payload.get("data"):
                        set_clipboard_image(payload["data"])
                    elif t == "file":
                        self._receive_file(payload)
                    elif t == "notification":
                        self._show_notification(payload)
                    elif t == "sms":
                        print(f"[sms] {payload.get('from', 'unknown')}: {payload.get('body', '')}")
                        self._record_event("SMS received")
                    elif t == "call":
                        print(f"[call] {payload.get('state', 'unknown')}: {payload.get('number', '')}")
                        self._record_event(f"Call: {payload.get('state', 'unknown')}")
                        if self.mute_on_call:
                            mute_pc(payload.get("state") == "RINGING")
                    elif t == "phone_status":
                        self._show_status(payload)
                    elif t == "search_results":
                        self._show_search(payload)
                    elif t == "ringing":
                        print("[phone] ringing requested")
                        self._record_event("Phone ring requested")
                    elif t == "screen_frame" and payload.get("data"):
                        self._show_screen_frame(payload["data"])
        except queue.Empty:
            pass
        self.root.after(5, self._pump)

    def run(self):
        self.dash = Dashboard(self, self.events)
        self.start_tray()
        self._record_event("EdgeBridge started", "ok")
        if (self.start_hidden or self.setting("start_hidden")) and self.tray_icon is not None:
            self.dash.hide()
        else:
            self.dash.show("overview")
        self.start_server()
        self.start_edge_watch()
        self.root.after(5, self._pump)
        self.root.after(15000, self._status_poll)
        self.root.mainloop()

    def _status_poll(self):
        if self.ws:
            self.send({"t": "phone_status"})
        self.root.after(15000, self._status_poll)


def main():
    ap = argparse.ArgumentParser(description="EdgeBridge PC agent")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--send-file", action="append", default=[],
                    help="send a file to the phone after it connects (repeatable)")
    ap.add_argument("--revoke-device", help="revoke a trusted phone device id")
    ap.add_argument("--restore-device", help="restore a previously revoked device id")
    ap.add_argument("--no-tray", action="store_true",
                    help="run without creating a system-tray icon")
    ap.add_argument("--minimized", action="store_true",
                    help="start hidden in the system tray")
    args = ap.parse_args()
    token = load_token()
    if args.revoke_device or args.restore_device:
        try:
            data = json.loads(CONFIG.read_text())
            revoked = data.get("revoked_devices", {})
            device = args.revoke_device or args.restore_device
            if args.revoke_device:
                revoked[device] = {"revoked_at": int(time.time())}
                print(f"Revoked device: {device}")
            else:
                revoked.pop(device, None)
                print(f"Restored device: {device}")
            data["revoked_devices"] = revoked
            CONFIG.write_text(json.dumps(data))
        except (OSError, ValueError):
            print("No trusted-device record found")
        return
    if not port_free(args.port):
        print(f"EdgeBridge is already running (port {args.port} is in use).")
        notice = tk.Tk()
        notice.withdraw()
        messagebox.showinfo(
            "EdgeBridge",
            "EdgeBridge is already running. Look for its icon in the system tray "
            "(near the clock).\n\nTo send a file, use the \"Send a file\" button in its window.",
        )
        notice.destroy()
        return
    host = local_ip()
    print("EdgeBridge agent")
    print(f"  Phone address : {host}:{args.port}")
    print(f"  Pairing token : {token}")
    qr_payload = f"edgebridge://pair?host={host}:{args.port}&token={token}"
    print(f"  QR payload    : {qr_payload}")
    print_pairing_qr(qr_payload)
    print("  Push the cursor against the RIGHT edge once the phone is connected.")
    print("  Emergency exit while the phone has control: Ctrl+Shift+Esc")
    Agent(args.port, token, args.send_file, not args.no_tray, args.minimized).run()


if __name__ == "__main__":
    main()
