"""Tests for the dashboard-facing parts of the agent (no phone or network needed)."""
import json
import os
import re
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import agent
import branding
import startup


def bare_agent(config: Path, **attrs):
    """An Agent without a Tk window, for testing its bookkeeping methods."""
    a = agent.Agent.__new__(agent.Agent)
    a.token = "a" * 64
    a.ws = None
    a.loop = None
    a.device_id = ""
    a.dash = None
    a.events = []
    a.trusted_devices = {}
    a.revoked_devices = {}
    a.settings = dict(agent.DEFAULT_SETTINGS)
    a.mute_on_call = True
    for key, value in attrs.items():
        setattr(a, key, value)
    return a


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.config = Path(self.dir.name) / "edgebridge.json"
        patcher = patch.object(agent, "CONFIG", self.config)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    def saved(self):
        return json.loads(self.config.read_text())

    def test_new_token_is_created_once_and_reused(self):
        first = agent.load_token()
        self.assertRegex(first, r"^[0-9a-f]{64}$")
        self.assertEqual(agent.load_token(), first)

    def test_blank_or_zero_filled_config_is_initialized_with_a_token(self):
        for contents in (" \n\t", "\0" * 8):
            with self.subTest(contents=repr(contents)):
                self.config.write_text(contents)
                token = agent.load_token()
                self.assertRegex(token, r"^[0-9a-f]{64}$")
                self.assertEqual(self.saved()["token"], token)

    def test_invalid_nonempty_config_still_fails_explicitly(self):
        self.config.write_text("not json")
        with self.assertRaisesRegex(RuntimeError, "Could not read EdgeBridge configuration"):
            agent.load_token()

    def test_settings_are_saved_and_other_keys_survive(self):
        self.config.write_text(json.dumps({"token": "t", "trusted_devices": {"p": {"last_seen": 1}}}))
        a = bare_agent(self.config)
        self.assertEqual(a.set_setting("mute_on_call", False), (True, ""))
        self.assertFalse(a.mute_on_call)
        self.assertEqual(self.saved()["settings"]["mute_on_call"], False)
        self.assertEqual(self.saved()["trusted_devices"], {"p": {"last_seen": 1}})

    def test_settings_load_with_defaults_and_ignore_unknown_keys(self):
        self.config.write_text(json.dumps({"settings": {"start_hidden": True, "bogus": True}}))
        with patch.object(startup, "supported", return_value=False):
            settings = bare_agent(self.config)._load_settings()
        self.assertTrue(settings["start_hidden"])
        self.assertTrue(settings["reopen_on_disconnect"])
        self.assertNotIn("bogus", settings)

    def test_revoke_and_restore_a_phone(self):
        a = bare_agent(self.config, trusted_devices={"pixel": {"last_seen": 100}})
        a.revoke_device("pixel")
        self.assertIn("pixel", a.revoked_devices)
        self.assertIn("pixel", self.saved()["revoked_devices"])
        row = a.device_rows()[0]
        self.assertTrue(row["revoked"])
        self.assertFalse(row["connected"])
        a.restore_device("pixel")
        self.assertNotIn("pixel", self.saved().get("revoked_devices", {}))
        self.assertFalse(a.device_rows()[0]["revoked"])

    def test_reset_token_replaces_it_everywhere(self):
        a = bare_agent(self.config)
        old = a.token
        self.config.write_text(json.dumps({"token": old}))
        a.reset_token()
        self.assertNotEqual(a.token, old)
        self.assertRegex(a.token, r"^[0-9a-f]{64}$")
        self.assertEqual(self.saved()["token"], a.token)

    def test_pairing_link_carries_host_and_token(self):
        a = bare_agent(self.config, pairing_host="192.168.1.20:8765")
        self.assertEqual(a.pairing_uri, f"edgebridge://pair?host=192.168.1.20:8765&token={'a' * 64}")

    def test_port_free_detects_a_listener(self):
        import socket
        s = socket.socket()
        s.bind(("0.0.0.0", 0))
        s.listen()
        try:
            self.assertFalse(agent.port_free(s.getsockname()[1]))
        finally:
            s.close()


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux autostart file")
class StartupTests(unittest.TestCase):
    def test_autostart_file_round_trip(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.dict(os.environ, {"XDG_CONFIG_HOME": directory}):
            self.assertFalse(startup.is_enabled())
            startup.set_enabled(True)
            self.assertTrue(startup.is_enabled())
            text = (Path(directory) / "autostart" / "edgebridge.desktop").read_text()
            self.assertIn("--minimized", text)
            startup.set_enabled(False)
            self.assertFalse(startup.is_enabled())
            startup.set_enabled(False)  # disabling twice is harmless


class BrandingTests(unittest.TestCase):
    def test_logo_and_qr_render(self):
        self.assertEqual(branding.make_logo(64).size, (64, 64))
        qr = branding.make_qr_image("edgebridge://pair?host=1.2.3.4:8765&token=" + "f" * 64)
        self.assertEqual(qr.mode, "RGB")
        self.assertGreater(qr.size[0], 100)

    def test_ico_is_written(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x.ico"
            branding.write_ico(str(path))
            self.assertEqual(path.read_bytes()[:4], b"\x00\x00\x01\x00")


class FakeAgent:
    """Just enough of the Agent for the dashboard to run against."""

    def __init__(self, root):
        self.root = root
        self.version = "1.2.3"
        self.token = "b" * 64
        self.pairing_host = "192.168.1.20:8765"
        self.pairing_uri = f"edgebridge://pair?host={self.pairing_host}&token={self.token}"
        self.config_path = Path("/tmp/x.json")
        self.downloads = Path("/tmp")
        self.prefs = {}
        self.calls = []
        self.devices = [{"id": "pixel", "last_seen": "01 Dec 10:00", "revoked": False,
                         "connected": True}]

    def setting(self, key):
        return self.prefs.get(key, False)

    def set_setting(self, key, value):
        self.prefs[key] = value
        return True, ""

    def device_rows(self):
        return self.devices

    def on_dashboard_close(self):
        self.calls.append("close")

    def __getattr__(self, name):  # every other action is just recorded
        return lambda *a, **k: self.calls.append(name)


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import customtkinter as ctk
            cls.root = ctk.CTk()
        except tk.TclError as exc:  # no display (e.g. a headless CI box)
            raise unittest.SkipTest(f"no display: {exc}")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def make(self):
        from dashboard import Dashboard
        fake = FakeAgent(self.root)
        dash = Dashboard(fake, [("10:00:00", "EdgeBridge started", "ok")])
        self.addCleanup(dash.destroy)
        return fake, dash

    def test_starts_in_waiting_state(self):
        _, dash = self.make()
        self.assertFalse(dash.connected)
        self.assertEqual(dash.hero_title.cget("text"), "Waiting for your phone")
        self.assertEqual(len(dash.rows), 1)

    def test_connect_status_control_and_transfers(self):
        _, dash = self.make()
        dash.set_connection(True, "pixel")
        dash.set_phone_status({"battery": 15, "wifi": True, "model": "Pixel 8"})
        self.assertEqual(dash.t_battery["value"].cget("text"), "15%")
        dash.set_control(True)
        self.assertEqual(dash.hero_title.cget("text"), "Controlling your phone")
        self.assertEqual(dash.handoffs, 1)
        dash.set_control(False)
        dash.add_transfer("in")
        dash.add_transfer("out")
        self.assertEqual(dash.t_files["value"].cget("text"), "2")
        dash.set_connection(False)
        self.assertEqual(dash.hero_title.cget("text"), "Waiting for your phone")
        self.assertEqual(dash.control, "pc")

    def test_activity_feed_is_capped_and_clearable(self):
        _, dash = self.make()
        for i in range(120):
            dash.record_event(f"event {i}")
        self.assertEqual(len(dash.rows), 80)
        dash._clear_feed()
        self.assertEqual(len(dash.rows), 0)

    def test_every_page_can_be_shown(self):
        _, dash = self.make()
        for page in ("pair", "shortcuts", "settings", "overview"):
            dash.show_page(page)

    def test_switch_failure_reverts_the_switch(self):
        fake, dash = self.make()
        fake.set_setting = lambda k, v: (False, "nope")
        with patch("dashboard.messagebox.showerror") as shown:
            dash.switches["autostart"].select()
            dash._toggle_setting("autostart", dash.switches["autostart"])
        shown.assert_called_once()
        self.assertEqual(dash.switches["autostart"].get(), 0)

    def test_pairing_refresh_picks_up_a_new_token(self):
        fake, dash = self.make()
        fake.token = "c" * 64
        fake.pairing_uri = "edgebridge://pair?host=x&token=" + fake.token
        dash.refresh_pairing()
        self.assertTrue(dash.token_value.cget("text").startswith("cccccc"))


if __name__ == "__main__":
    unittest.main()
