"""Start EdgeBridge automatically when the user logs in.

Windows: a value under HKCU\\...\\Run (no admin rights needed).
Linux:   a .desktop file in ~/.config/autostart.
"""
import os
import sys
from pathlib import Path

APP_NAME = "EdgeBridge"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def supported() -> bool:
    return sys.platform == "win32" or sys.platform.startswith("linux")


def launch_command() -> str:
    """Command line that starts the app minimised to the tray."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    interpreter = pyw if pyw.exists() else exe
    script = Path(__file__).resolve().with_name("agent.py")
    return f'"{interpreter}" "{script}" --minimized'


def _desktop_file() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "autostart" / "edgebridge.desktop"


def is_enabled() -> bool:
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                winreg.QueryValueEx(key, APP_NAME)
                return True
        except OSError:
            return False
    if sys.platform.startswith("linux"):
        return _desktop_file().exists()
    return False


def set_enabled(enabled: bool):
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return
    if sys.platform.startswith("linux"):
        path = _desktop_file()
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "[Desktop Entry]\nType=Application\nName=EdgeBridge\n"
                f"Exec={launch_command()}\nX-GNOME-Autostart-enabled=true\n"
            )
        else:
            path.unlink(missing_ok=True)
        return
    raise RuntimeError("Start-at-login is not supported on this system")
