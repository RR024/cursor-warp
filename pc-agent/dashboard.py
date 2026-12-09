"""EdgeBridge dashboard window.

A dark, card-based control panel built with customtkinter. It never touches
the network or input capture itself: the Agent calls the `set_*` / `record_event`
methods below when something happens, and the dashboard calls back into the
Agent for user actions (send a file, revoke a device, change a setting...).
"""
import math
import os
import sys
import tempfile
import time
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFilter, ImageTk

import branding

# ---------------------------------------------------------------- palette
BG = "#090C11"
SIDEBAR = "#0C1017"
CARD = "#111722"
CARD_HI = "#182032"
SCREEN = "#0B1018"
LINE = "#1E2837"
LINE_HI = "#2C384D"
TEXT = "#E7EBF3"
MUTED = "#8B96A9"
DIM = "#586478"
MINT = "#5CF2C0"
MINT_DK = "#3FD3A2"
VIOLET = "#9B8CFF"
AMBER = "#FFB454"
CORAL = "#FF6B6B"
ON_MINT = "#04110C"

KIND_COLOURS = {"info": DIM, "ok": MINT, "warn": AMBER, "err": CORAL, "phone": VIOLET}

FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"


def font(size, weight="normal"):
    return ctk.CTkFont(family=FONT, size=size, weight=weight)


def mono(size):
    return ctk.CTkFont(family=MONO, size=size)


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgba(h, a=255):
    return _rgb(h) + (a,)


def mix(c1, c2, t):
    a, b = _rgb(c1), _rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shorten(text, n):
    text = str(text)
    return text if len(text) <= n else text[: n - 1] + "…"


def card(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=16,
                        border_width=1, border_color=LINE, **kw)


def dot(parent, colour, size=8):
    return ctk.CTkFrame(parent, width=size, height=size, corner_radius=size // 2,
                        fg_color=colour)


def caps(parent, text, colour=DIM):
    return ctk.CTkLabel(parent, text=text.upper(), font=font(11, "bold"),
                        text_color=colour, anchor="w")


# ------------------------------------------------------- link diagram
class LinkDiagram(ctk.CTkLabel):
    """PC <-> phone picture, drawn with Pillow so it is anti-aliased.

    The static scene is cached per state; only the travelling dots are drawn
    each frame (and only while the window is visible and connected).
    """
    W, H = 430, 168
    SHOWN = (380, 148)           # on-screen size; the scene is drawn larger and scaled down
    SS = 2                       # supersampling factor
    X0, X1, Y = 196, 318, 86     # span of the bridge

    def __init__(self, master):
        # one image is enough (the app is dark-only); two would have to be resized in lock-step
        self._img = ctk.CTkImage(light_image=Image.new("RGBA", (4, 4)), size=self.SHOWN)
        super().__init__(master, text="", image=self._img, fg_color="transparent")
        self.connected = False
        self.control = "pc"
        self._base_key = None
        self._base = None
        self.render(0.0)

    def set_state(self, connected, control):
        self.connected, self.control = connected, control
        self.render(0.0)

    # -- drawing --------------------------------------------------------
    def _build_base(self):
        key = (self.connected, self.control)
        if key == self._base_key:
            return self._base
        S = self.SS
        W, H = self.W * S, self.H * S

        def sc(*v):
            return tuple(int(x * S) for x in v)

        pc_on = self.connected and self.control == "pc"
        ph_on = self.connected and self.control == "phone"

        img = Image.new("RGBA", (W, H), _rgba(CARD))
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        if pc_on:
            gd.rounded_rectangle(sc(36, 44, 176, 126), radius=14 * S, fill=_rgba(MINT, 120))
        if ph_on:
            gd.rounded_rectangle(sc(330, 26, 384, 150), radius=16 * S, fill=_rgba(VIOLET, 130))
        glow = glow.filter(ImageFilter.GaussianBlur(13 * S))
        img = Image.alpha_composite(img, glow)
        d = ImageDraw.Draw(img)

        # monitor
        d.rounded_rectangle(sc(36, 44, 176, 126), radius=12 * S, fill=_rgba(SCREEN),
                            outline=_rgba(MINT if pc_on else LINE_HI), width=2 * S)
        for i in range(3):
            d.ellipse(sc(47 + i * 9, 54, 51 + i * 9, 58), fill=_rgba(LINE_HI))
        d.rounded_rectangle(sc(98, 126, 114, 139), radius=3 * S, fill=_rgba(LINE_HI))
        d.rounded_rectangle(sc(78, 137, 134, 145), radius=4 * S, fill=_rgba(LINE_HI))
        arrow = [(0, 0), (0, 17), (4.5, 13), (7.5, 20), (10.5, 18.7), (7.6, 12), (13, 12)]
        ox, oy = 128, 70
        d.polygon([sc(ox + x, oy + y) for x, y in arrow],
                  fill=_rgba(TEXT if (pc_on or not self.connected) else DIM),
                  outline=_rgba(SCREEN))

        # the "edge" hot-spot on the monitor's right side
        d.rounded_rectangle(sc(172, 52, 178, 118), radius=3 * S,
                            fill=_rgba(MINT if self.connected else LINE_HI))

        # dotted bridge
        track = MINT if self.connected else LINE
        for x in range(self.X0, self.X1 + 1, 10):
            d.ellipse(sc(x - 1.5, self.Y - 1.5, x + 1.5, self.Y + 1.5),
                      fill=_rgba(track, 70 if self.connected else 255))

        # phone
        d.rounded_rectangle(sc(330, 26, 384, 150), radius=14 * S, fill=_rgba(SCREEN),
                            outline=_rgba(VIOLET if ph_on else LINE_HI), width=2 * S)
        d.rounded_rectangle(sc(348, 34, 366, 37.5), radius=2 * S, fill=_rgba(LINE_HI))
        d.rounded_rectangle(sc(345, 141, 369, 143.5), radius=2 * S, fill=_rgba(LINE_HI))
        if ph_on:
            cx, cy = 346, 88
            d.ellipse(sc(cx - 7, cy - 7, cx + 7, cy + 7), outline=_rgba(VIOLET, 140), width=S)
            d.ellipse(sc(cx - 3, cy - 3, cx + 3, cy + 3), fill=_rgba(VIOLET))

        self._base_key, self._base = key, img
        return img

    def render(self, phase):
        S = self.SS
        frame = self._build_base()
        if self.connected:
            frame = frame.copy()
            d = ImageDraw.Draw(frame)
            accent = MINT if self.control == "pc" else VIOLET
            for i in range(4):
                p = (phase + i / 4) % 1.0
                if self.control != "pc":
                    p = 1 - p
                x = self.X0 + (self.X1 - self.X0) * p
                strength = 1 - abs(p - 0.5) * 2          # fade in / out at the ends
                r = 3.4 + 1.2 * strength
                d.ellipse(tuple(int(v * S) for v in (x - r, self.Y - r, x + r, self.Y + r)),
                          fill=_rgba(accent, int(70 + 185 * strength)))
        self._img.configure(light_image=frame)


# ------------------------------------------------------------ dashboard
class Dashboard(ctk.CTkToplevel):
    def __init__(self, agent, history=()):
        super().__init__(agent.root)
        self.agent = agent
        self.title("EdgeBridge")
        self.geometry("1080x720")
        self.minsize(980, 680)
        self.configure(fg_color=BG)
        self.protocol("WM_DELETE_WINDOW", agent.on_dashboard_close)
        self._set_icon()

        self.connected = False
        self.control = "pc"
        self.device = ""
        self.phone = {}
        self.files_in = 0
        self.files_out = 0
        self.handoffs = 0
        self.connected_at = None
        self.rows = []
        self._phase = 0.0
        self._last_uptime = ""
        self._token_visible = False
        self._qr_image = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self.pages = {
            "overview": self._build_overview(),
            "pair": self._build_pair(),
            "shortcuts": self._build_shortcuts(),
            "settings": self._build_settings(),
        }
        for ts, text, kind in history:
            self._add_row(ts, text, kind)
        self.show_page("overview")
        self._apply_state()
        self.after(100, self._tick)

    # ------------------------------------------------------------ chrome
    def _set_icon(self):
        try:
            if sys.platform == "win32":
                path = os.path.join(tempfile.gettempdir(), "edgebridge-icon.ico")
                branding.write_ico(path)
                self.iconbitmap(path)
                self.after(300, lambda: self.iconbitmap(path))
            else:
                self._icon_ref = ImageTk.PhotoImage(branding.make_logo(64))
                self.iconphoto(False, self._icon_ref)
        except Exception:
            pass

    def _build_sidebar(self):
        bar = ctk.CTkFrame(self, width=224, fg_color=SIDEBAR, corner_radius=0)
        bar.grid(row=0, column=0, sticky="nsw")
        bar.grid_propagate(False)
        bar.grid_rowconfigure(10, weight=1)

        logo = ctk.CTkImage(branding.make_logo(120), size=(42, 42))
        brand = ctk.CTkFrame(bar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="w", padx=22, pady=(26, 24))
        ctk.CTkLabel(brand, text="", image=logo).pack(side="left")
        names = ctk.CTkFrame(brand, fg_color="transparent")
        names.pack(side="left", padx=(12, 0))
        ctk.CTkLabel(names, text="EdgeBridge", font=font(18, "bold"), text_color=TEXT,
                     anchor="w").pack(anchor="w")
        ver = f"v{self.agent.version}" if str(self.agent.version)[:1].isdigit() else "dev build"
        ctk.CTkLabel(names, text=ver, font=font(11),
                     text_color=DIM, anchor="w").pack(anchor="w")

        self.nav = {}
        for i, (key, label) in enumerate((("overview", "Overview"), ("pair", "Pair a phone"),
                                          ("shortcuts", "Shortcuts"), ("settings", "Settings"))):
            holder = ctk.CTkFrame(bar, fg_color="transparent", height=42)
            holder.grid(row=1 + i, column=0, sticky="ew", padx=(0, 14), pady=2)
            holder.grid_columnconfigure(1, weight=1)
            mark = ctk.CTkFrame(holder, width=3, height=22, corner_radius=2, fg_color=SIDEBAR)
            mark.grid(row=0, column=0, padx=(0, 12), sticky="w")
            btn = ctk.CTkButton(holder, text=label, anchor="w", height=40, corner_radius=10,
                                font=font(14, "bold"), fg_color="transparent",
                                hover_color=CARD_HI, text_color=MUTED,
                                command=lambda k=key: self.show_page(k))
            btn.grid(row=0, column=1, sticky="ew")
            self.nav[key] = (mark, btn)

        foot = ctk.CTkFrame(bar, fg_color="transparent")
        foot.grid(row=11, column=0, sticky="sew", padx=22, pady=(0, 22))
        pill = ctk.CTkFrame(foot, fg_color=CARD, corner_radius=12, border_width=1,
                            border_color=LINE)
        pill.pack(fill="x")
        inner = ctk.CTkFrame(pill, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=11)
        self.pill_dot = dot(inner, AMBER, 10)
        self.pill_dot.pack(side="left")
        self.pill_text = ctk.CTkLabel(inner, text="Waiting for phone", font=font(13, "bold"),
                                      text_color=TEXT, anchor="w")
        self.pill_text.pack(side="left", padx=(10, 0))

        ctk.CTkLabel(foot, text="EMERGENCY EXIT", font=font(10, "bold"), text_color=DIM,
                     anchor="w").pack(anchor="w", pady=(16, 6))
        keys = ctk.CTkFrame(foot, fg_color="transparent")
        keys.pack(anchor="w")
        for k in ("Ctrl", "Shift", "Esc"):
            self._keycap(keys, k).pack(side="left", padx=(0, 5))

    def _keycap(self, parent, text):
        return ctk.CTkLabel(parent, text=text, font=mono(12), text_color=TEXT,
                            fg_color=CARD_HI, corner_radius=6, width=40, height=26)

    def show_page(self, key):
        for name, frame in self.pages.items():
            frame.grid_remove()
            mark, btn = self.nav[name]
            mark.configure(fg_color=SIDEBAR)
            btn.configure(fg_color="transparent", text_color=MUTED)
        self.pages[key].grid(row=0, column=0, sticky="nsew", padx=30, pady=(26, 22))
        mark, btn = self.nav[key]
        mark.configure(fg_color=MINT)
        btn.configure(fg_color=CARD_HI, text_color=TEXT)

    def _header(self, parent, title, subtitle):
        f = ctk.CTkFrame(parent, fg_color="transparent")
        ctk.CTkLabel(f, text=title, font=font(28, "bold"), text_color=TEXT,
                     anchor="w").pack(anchor="w")
        ctk.CTkLabel(f, text=subtitle, font=font(13), text_color=MUTED,
                     anchor="w").pack(anchor="w", pady=(2, 0))
        return f

    def _scroll_page(self):
        page = ctk.CTkScrollableFrame(self.content, fg_color="transparent",
                                      scrollbar_button_color=LINE_HI,
                                      scrollbar_button_hover_color=DIM)
        page.grid_columnconfigure(0, weight=1)
        return page

    def _button(self, parent, text, command, kind="secondary", **kw):
        styles = {
            "primary": dict(fg_color=MINT, hover_color=MINT_DK, text_color=ON_MINT,
                            border_width=0),
            "secondary": dict(fg_color=CARD_HI, hover_color=LINE_HI, text_color=TEXT,
                              border_width=1, border_color=LINE_HI),
            "danger": dict(fg_color="transparent", hover_color="#2A1519", text_color=CORAL,
                           border_width=1, border_color="#5A2A30"),
        }[kind]
        kw.setdefault("height", 38)
        return ctk.CTkButton(parent, text=text, command=command, corner_radius=10,
                             font=font(13, "bold"), text_color_disabled=DIM,
                             **styles, **kw)

    # ----------------------------------------------------------- overview
    def _build_overview(self):
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(3, weight=1)
        self._header(page, "Overview", "Your PC and phone, one cursor.").grid(row=0, sticky="w")

        hero = card(page)
        hero.grid(row=1, sticky="ew", pady=(16, 12))
        hero.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(hero, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsw", padx=(28, 8), pady=20)
        self.hero_kicker = caps(left, "Waiting", AMBER)
        self.hero_kicker.pack(anchor="w")
        self.hero_title = ctk.CTkLabel(left, text="", font=font(25, "bold"), text_color=TEXT,
                                       anchor="w", justify="left", wraplength=250)
        self.hero_title.pack(anchor="w", pady=(6, 6))
        self.hero_sub = ctk.CTkLabel(left, text="", font=font(13), text_color=MUTED,
                                     anchor="w", justify="left", wraplength=250)
        self.hero_sub.pack(anchor="w")
        self.hero_btn = self._button(left, "Pair a phone", lambda: self.show_page("pair"),
                                     "primary", width=150)
        self.diagram = LinkDiagram(hero)
        self.diagram.grid(row=0, column=1, padx=(0, 20), pady=(12, 0))
        names = ctk.CTkFrame(hero, fg_color="transparent")
        names.grid(row=1, column=1, sticky="ew", padx=(0, 20), pady=(0, 10))
        names.grid_columnconfigure(0, weight=1)
        names.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(names, text="This PC", font=font(12), text_color=MUTED,
                     anchor="w").grid(row=0, column=0, sticky="w", padx=(46, 0))
        self.phone_caption = ctk.CTkLabel(names, text="Phone", font=font(12),
                                          text_color=MUTED, anchor="e")
        self.phone_caption.grid(row=0, column=1, sticky="e", padx=(0, 34))

        tiles = ctk.CTkFrame(page, fg_color="transparent")
        tiles.grid(row=2, sticky="ew")
        tiles.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="tile")
        self.t_battery = self._tile(tiles, 0, "Phone battery", bar=True)
        self.t_net = self._tile(tiles, 1, "Network")
        self.t_files = self._tile(tiles, 2, "Files")
        self.t_session = self._tile(tiles, 3, "Session")

        bottom = ctk.CTkFrame(page, fg_color="transparent")
        bottom.grid(row=3, sticky="nsew", pady=(12, 0))
        bottom.grid_columnconfigure(1, weight=1)
        bottom.grid_rowconfigure(0, weight=1)

        actions = card(bottom, width=288)
        actions.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        actions.grid_propagate(False)
        actions.grid_columnconfigure((0, 1), weight=1, uniform="act")
        caps(actions, "Quick actions").grid(row=0, column=0, columnspan=2, sticky="w",
                                            padx=18, pady=(16, 8))
        self.btn_send = self._button(actions, "Send file…", self.agent.pick_and_send_file,
                                     "primary", height=36)
        self.btn_ring = self._button(actions, "Ring phone", self.agent.ring_phone, height=36)
        self.btn_status = self._button(actions, "Status", self.agent.request_status, height=36)
        self.btn_dl = self._button(actions, "Downloads", self.agent.open_downloads, height=36)
        for i, b in enumerate((self.btn_send, self.btn_ring, self.btn_status, self.btn_dl)):
            b.grid(row=1 + i // 2, column=i % 2, sticky="ew",
                   padx=(18, 5) if i % 2 == 0 else (5, 18), pady=5)

        feed_card = card(bottom)
        feed_card.grid(row=0, column=1, sticky="nsew")
        head = ctk.CTkFrame(feed_card, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(14, 2))
        caps(head, "Activity").pack(side="left")
        ctk.CTkButton(head, text="Clear", width=52, height=24, corner_radius=8,
                      font=font(12), fg_color="transparent", hover_color=CARD_HI,
                      text_color=MUTED, command=self._clear_feed).pack(side="right")
        self.feed = ctk.CTkScrollableFrame(feed_card, fg_color="transparent", height=90,
                                           scrollbar_button_color=LINE_HI,
                                           scrollbar_button_hover_color=DIM)
        self.feed.pack(fill="both", expand=True, padx=(12, 6), pady=(0, 10))
        self.empty_feed = ctk.CTkLabel(self.feed, text="Nothing yet. Events from your phone appear here.",
                                       font=font(13), text_color=DIM)
        return page

    def _tile(self, parent, col, title, bar=False):
        c = card(parent)
        c.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 7, 0 if col == 3 else 7))
        caps(c, title).pack(anchor="w", padx=18, pady=(14, 0))
        value = ctk.CTkLabel(c, text="—", font=font(24, "bold"), text_color=TEXT, anchor="w")
        value.pack(anchor="w", padx=18, pady=(2, 0))
        progress = None
        if bar:
            progress = ctk.CTkProgressBar(c, height=6, corner_radius=3, fg_color=LINE,
                                          progress_color=MINT)
            progress.set(0)
            progress.pack(fill="x", padx=18, pady=(4, 0))
        sub = ctk.CTkLabel(c, text="", font=font(12), text_color=MUTED, anchor="w")
        sub.pack(anchor="w", padx=18, pady=(2, 14))
        return {"value": value, "sub": sub, "bar": progress}

    # ---------------------------------------------------------- activity
    def _add_row(self, ts, text, kind):
        self.empty_feed.pack_forget()
        row = ctk.CTkFrame(self.feed, fg_color="transparent")
        dot(row, KIND_COLOURS.get(kind, DIM)).pack(side="left", padx=(6, 10), pady=(6, 0),
                                                   anchor="n")
        ctk.CTkLabel(row, text=ts, font=mono(12), text_color=DIM, width=62,
                     anchor="nw").pack(side="left", anchor="n")
        ctk.CTkLabel(row, text=text, font=font(13), text_color=TEXT, anchor="w",
                     justify="left", wraplength=400).pack(side="left", anchor="n", fill="x",
                                                          expand=True)
        if self.rows:
            row.pack(fill="x", pady=3, before=self.rows[0])
        else:
            row.pack(fill="x", pady=3)
        self.rows.insert(0, row)
        while len(self.rows) > 80:
            self.rows.pop().destroy()

    def _clear_feed(self):
        for row in self.rows:
            row.destroy()
        self.rows.clear()
        self.empty_feed.pack(pady=30)

    def record_event(self, text, kind="info", ts=None):
        self._add_row(ts or time.strftime("%H:%M:%S"), text, kind)

    # ------------------------------------------------------------- state
    def set_connection(self, connected, device=""):
        self.connected = connected
        self.device = device
        if connected:
            self.connected_at = time.time()
        else:
            self.connected_at = None
            self.control = "pc"
            self.phone = {}
        self._apply_state()

    def set_control(self, captured):
        self.control = "phone" if captured else "pc"
        if captured:
            self.handoffs += 1
        self._apply_state()

    def set_phone_status(self, msg):
        self.phone = dict(msg or {})
        self._apply_state()

    def add_transfer(self, direction):
        if direction == "in":
            self.files_in += 1
        else:
            self.files_out += 1
        self._apply_state()

    def _phone_name(self):
        return shorten(self.phone.get("model") or self.device or "Phone", 16)

    def _apply_state(self):
        c, ctl = self.connected, self.control
        self.diagram.set_state(c, ctl)
        self.phone_caption.configure(text=self._phone_name() if c else "Phone")

        if not c:
            kicker, kc = "Waiting", AMBER
            title = "Waiting for your phone"
            sub = ("Open EdgeBridge on your phone, tap Scan QR code and point it at the "
                   "code on the Pair tab.")
            pill, pc = "Waiting for phone", AMBER
        elif ctl == "pc":
            kicker, kc = "Connected", MINT
            title = "Phone connected"
            sub = (self._phone_name() + " is ready. Push your cursor against the right edge "
                   "of the screen to cross over.")
            pill, pc = "Connected", MINT
        else:
            kicker, kc = "In control of phone", VIOLET
            title = "Controlling your phone"
            sub = ("Push the cursor past the phone's left edge to come back, or press "
                   "Ctrl+Shift+Esc.")
            pill, pc = "Phone in control", VIOLET
        self.hero_kicker.configure(text=kicker.upper(), text_color=kc)
        self.hero_title.configure(text=title)
        self.hero_sub.configure(text=sub)
        self.pill_text.configure(text=pill)
        self.pill_dot.configure(fg_color=pc)
        self._pill_colour = pc
        if c:
            self.hero_btn.pack_forget()
        else:
            self.hero_btn.pack(anchor="w", pady=(18, 0))

        for b in (self.btn_send, self.btn_ring, self.btn_status):
            b.configure(state="normal" if c else "disabled")

        battery = self.phone.get("battery")
        bt = self.t_battery
        if c and isinstance(battery, (int, float)) and battery >= 0:
            bt["value"].configure(text=f"{int(battery)}%")
            bt["bar"].set(max(0, min(1, battery / 100)))
            bt["bar"].configure(progress_color=MINT if battery > 40 else AMBER if battery > 20 else CORAL)
            bt["sub"].configure(text="Updated every 15 s")
        else:
            bt["value"].configure(text="—")
            bt["bar"].set(0)
            bt["sub"].configure(text="Not connected" if not c else "Waiting for status…")

        wifi = self.phone.get("wifi")
        self.t_net["value"].configure(
            text="Offline" if not c else ("Wi-Fi" if wifi in (True, None) else "Mobile data"),
            text_color=TEXT if c else DIM)
        self.t_net["sub"].configure(text=self.agent.pairing_host)

        self.t_files["value"].configure(text=str(self.files_in + self.files_out))
        self.t_files["sub"].configure(text=f"{self.files_in} received · {self.files_out} sent")
        self.t_session["sub"].configure(text=f"{self.handoffs} handoff{'s' if self.handoffs != 1 else ''}")
        self._update_uptime(force=True)

    def _update_uptime(self, force=False):
        if self.connected_at:
            s = int(time.time() - self.connected_at)
            text = f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
        else:
            text = "—"
        if force or text != self._last_uptime:
            self._last_uptime = text
            self.t_session["value"].configure(text=text, text_color=TEXT if self.connected_at else DIM)

    def _tick(self):
        try:
            visible = bool(self.winfo_viewable())
        except tk.TclError:
            return
        delay = 400
        if visible:
            delay = 70
            self._update_uptime()
            if self.connected:
                self._phase = (self._phase + 0.018) % 1.0
                self.diagram.render(self._phase)
            else:
                t = time.time() % 2.2 / 2.2
                glow = 0.5 - 0.5 * math.cos(t * 2 * math.pi)
                self.pill_dot.configure(fg_color=mix(AMBER, CARD, 0.55 * glow))
        self.after(delay, self._tick)

    # -------------------------------------------------------------- pair
    def _build_pair(self):
        page = self._scroll_page()
        page.grid_columnconfigure(1, weight=1)
        self._header(page, "Pair a phone", "Scan once. EdgeBridge remembers the pairing.").grid(
            row=0, column=0, columnspan=2, sticky="w")

        qr = card(page)
        qr.grid(row=1, column=0, sticky="n", padx=(0, 16), pady=(20, 0))
        plate = ctk.CTkFrame(qr, fg_color="white", corner_radius=14)
        plate.pack(padx=22, pady=(22, 12))
        self.qr_label = ctk.CTkLabel(plate, text="")
        self.qr_label.pack(padx=10, pady=10)
        ctk.CTkLabel(qr, text="Scan this with your phone", font=font(14, "bold"),
                     text_color=TEXT).pack(padx=22)
        ctk.CTkLabel(qr, text="In EdgeBridge on the phone, tap Scan QR code. Both devices "
                              "must be on the same Wi-Fi.", font=font(12), text_color=MUTED,
                     wraplength=250, justify="center").pack(padx=22, pady=(4, 20))

        right = ctk.CTkFrame(page, fg_color="transparent")
        right.grid(row=1, column=1, sticky="new", pady=(20, 0))
        right.grid_columnconfigure(0, weight=1)

        manual = card(right)
        manual.grid(row=0, sticky="ew")
        caps(manual, "Or enter it by hand").pack(anchor="w", padx=20, pady=(18, 8))
        self.addr_value = self._copy_row(manual, "PC address", self.agent.pairing_host,
                                         lambda: self.agent.pairing_host)
        self.token_value = self._copy_row(manual, "Pairing token", "", lambda: self.agent.token,
                                          reveal=True)
        row = ctk.CTkFrame(manual, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(6, 18))
        self.link_btn = self._button(row, "Copy pairing link",
                                     lambda: self._copy(self.link_btn, self.agent.pairing_uri,
                                                        "Copy pairing link"))
        self.link_btn.pack(anchor="w")
        ctk.CTkLabel(row, text="Send it to your phone, then tap Paste link in EdgeBridge.",
                     font=font(12), text_color=MUTED, wraplength=340, justify="left",
                     anchor="w").pack(anchor="w", pady=(6, 0))

        devices = card(right)
        devices.grid(row=1, sticky="ew", pady=(14, 0))
        caps(devices, "Trusted phones").pack(anchor="w", padx=20, pady=(18, 6))
        self.devices_box = ctk.CTkFrame(devices, fg_color="transparent")
        self.devices_box.pack(fill="x", padx=14, pady=(0, 14))

        sec = card(right)
        sec.grid(row=2, sticky="ew", pady=(14, 0))
        caps(sec, "Security").pack(anchor="w", padx=20, pady=(18, 4))
        ctk.CTkLabel(sec, text=("Resetting the token disconnects every phone. You will need to "
                                "scan the new QR code to pair again."),
                     font=font(13), text_color=MUTED, wraplength=350, justify="left",
                     anchor="w").pack(anchor="w", padx=20)
        self._button(sec, "Reset pairing token", self._confirm_reset, "danger",
                     width=190).pack(anchor="w", padx=20, pady=(12, 18))

        tip = card(right)
        tip.grid(row=3, sticky="ew", pady=(14, 8))
        caps(tip, "Can't connect?", AMBER).pack(anchor="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(tip, text=("Allow EdgeBridge through the firewall when Windows asks "
                                "(Private networks), and check that the phone and PC are on the "
                                "same Wi-Fi."),
                     font=font(13), text_color=MUTED, wraplength=350, justify="left",
                     anchor="w").pack(anchor="w", padx=20, pady=(0, 16))
        self.refresh_pairing()
        return page

    def _copy_row(self, parent, label, value, getter, reveal=False):
        wrap = ctk.CTkFrame(parent, fg_color=SCREEN, corner_radius=10, border_width=1,
                            border_color=LINE)
        wrap.pack(fill="x", padx=20, pady=4)
        wrap.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(wrap, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=14, pady=10)
        ctk.CTkLabel(left, text=label.upper(), font=font(10, "bold"), text_color=DIM,
                     anchor="w").pack(anchor="w")
        val = ctk.CTkLabel(left, text=value, font=mono(13), text_color=TEXT, anchor="w",
                           justify="left", wraplength=250)
        val.pack(anchor="w", pady=(2, 0))
        buttons = ctk.CTkFrame(wrap, fg_color="transparent")
        buttons.grid(row=0, column=1, padx=10)
        if reveal:
            rb = ctk.CTkButton(buttons, text="Show", width=56, height=30, corner_radius=8,
                               font=font(12, "bold"), fg_color="transparent",
                               hover_color=CARD_HI, text_color=MUTED,
                               command=self._toggle_token)
            rb.pack(side="left", padx=(0, 4))
            self._reveal_btn = rb
        cb = ctk.CTkButton(buttons, text="Copy", width=62, height=30, corner_radius=8,
                           font=font(12, "bold"), fg_color=CARD_HI, hover_color=LINE_HI,
                           text_color=TEXT)
        cb.configure(command=lambda: self._copy(cb, getter(), "Copy"))
        cb.pack(side="left")
        return val

    def _copy(self, button, text, original):
        self.clipboard_clear()
        self.clipboard_append(text)
        button.configure(text="Copied")
        self.after(1400, lambda: button.configure(text=original))

    def _toggle_token(self):
        self._token_visible = not self._token_visible
        self._reveal_btn.configure(text="Hide" if self._token_visible else "Show")
        self._paint_token()

    def _paint_token(self):
        token = self.agent.token
        text = token if self._token_visible else token[:6] + "•" * 20 + token[-4:]
        self.token_value.configure(text=text)

    def refresh_pairing(self):
        self.addr_value.configure(text=self.agent.pairing_host)
        self._paint_token()
        try:
            qr = branding.make_qr_image(self.agent.pairing_uri).resize((236, 236), Image.NEAREST)
            self._qr_image = ctk.CTkImage(qr, size=(236, 236))
            self.qr_label.configure(image=self._qr_image)
        except Exception as exc:  # qrcode missing or similar
            self.qr_label.configure(text=f"QR unavailable:\n{exc}", font=font(12),
                                    text_color=SCREEN)
        self.refresh_devices()
        if hasattr(self, "t_net"):
            self.t_net["sub"].configure(text=self.agent.pairing_host)

    def refresh_devices(self):
        for child in self.devices_box.winfo_children():
            child.destroy()
        rows = self.agent.device_rows()
        if not rows:
            ctk.CTkLabel(self.devices_box, text="No phones paired yet.", font=font(13),
                         text_color=DIM, anchor="w").pack(anchor="w", padx=8, pady=(2, 6))
            return
        for r in rows:
            line = ctk.CTkFrame(self.devices_box, fg_color="transparent")
            line.pack(fill="x", pady=3)
            colour = MINT if r["connected"] else (CORAL if r["revoked"] else DIM)
            dot(line, colour).pack(side="left", padx=(8, 12))
            info = ctk.CTkFrame(line, fg_color="transparent")
            info.pack(side="left")
            ctk.CTkLabel(info, text=shorten(r["id"], 26), font=mono(12), text_color=TEXT,
                         anchor="w").pack(anchor="w")
            status = "Connected now" if r["connected"] else ("Revoked" if r["revoked"] else
                                                             "Last seen " + r["last_seen"])
            ctk.CTkLabel(info, text=status, font=font(11), text_color=MUTED,
                         anchor="w").pack(anchor="w")
            if r["revoked"]:
                b = self._button(line, "Restore", lambda i=r["id"]: self._device_action(
                    self.agent.restore_device, i), width=80, height=30)
            else:
                b = self._button(line, "Revoke", lambda i=r["id"]: self._device_action(
                    self.agent.revoke_device, i), "danger", width=80, height=30)
            b.pack(side="right", padx=8)

    def _device_action(self, fn, device_id):
        fn(device_id)
        self.refresh_devices()

    def _confirm_reset(self):
        if messagebox.askyesno(
                "Reset pairing token",
                "This disconnects all phones. You will need to scan the new QR code to pair "
                "again.\n\nReset the token?", parent=self):
            self.agent.reset_token()
            self.refresh_pairing()

    # --------------------------------------------------------- shortcuts
    def _build_shortcuts(self):
        page = self._scroll_page()
        self._header(page, "Shortcuts", "These work while the phone has control.").grid(
            row=0, sticky="w")
        box = card(page)
        box.grid(row=1, sticky="ew", pady=(20, 8))
        entries = [
            (("Ctrl", "Shift", "Esc"), "Emergency return to the PC. Always works."),
            (("Ctrl", "Shift", "O"), "Send a file to the phone's Downloads folder."),
            (("Ctrl", "Shift", "M"), "Send an SMS from the PC."),
            (("Ctrl", "Shift", "R"), "Reply to the latest phone notification."),
            (("Ctrl", "Shift", "A"), "Answer the current call."),
            (("Ctrl", "Shift", "H"), "Reject the current call."),
            (("Ctrl", "Shift", "I"), "Ask the phone for battery, Wi-Fi and model."),
            (("Ctrl", "Shift", "P"), "Ring the phone."),
            (("Ctrl", "Shift", "F"), "Search phone files and installed apps."),
        ]
        for i, (keys, text) in enumerate(entries):
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=22, pady=(16 if i == 0 else 7, 16 if i == len(entries) - 1 else 7))
            kf = ctk.CTkFrame(row, fg_color="transparent", width=190)
            kf.pack(side="left")
            kf.pack_propagate(False)
            kf.configure(height=28)
            for k in keys:
                self._keycap(kf, k).pack(side="left", padx=(0, 5))
            ctk.CTkLabel(row, text=text, font=font(14), text_color=TEXT,
                         anchor="w").pack(side="left", padx=(10, 0))
        extra = card(page)
        extra.grid(row=2, sticky="ew", pady=(10, 8))
        caps(extra, "Crossing over").pack(anchor="w", padx=22, pady=(16, 4))
        ctk.CTkLabel(extra, text=("Push the cursor against the right edge of your screen to move "
                                  "to the phone. Push it past the phone's left edge to return. "
                                  "Right-click acts as Back, middle-click as Home, and the scroll "
                                  "wheel scrolls."),
                     font=font(13), text_color=MUTED, wraplength=640, justify="left",
                     anchor="w").pack(anchor="w", padx=22, pady=(0, 16))
        return page

    # ---------------------------------------------------------- settings
    def _build_settings(self):
        page = self._scroll_page()
        self._header(page, "Settings", "Changes are saved automatically.").grid(row=0, sticky="w")
        box = card(page)
        box.grid(row=1, sticky="ew", pady=(20, 8))
        login = "Windows" if sys.platform == "win32" else "your computer"
        self.switches = {}
        rows = [
            ("autostart", f"Start with {login}", "Launch EdgeBridge quietly in the tray at login."),
            ("start_hidden", "Start hidden in the tray",
             "Open without showing this window. Use the tray icon to bring it back."),
            ("reopen_on_disconnect", "Reopen this window when the phone disconnects",
             "Handy for spotting dropped connections."),
            ("mute_on_call", "Mute PC audio while the phone rings",
             "Windows only. Needs the optional audio helper."),
        ]
        for i, (key, title, desc) in enumerate(rows):
            self._switch_row(box, key, title, desc, last=i == len(rows) - 1)

        about = card(page)
        about.grid(row=2, sticky="ew", pady=(14, 8))
        caps(about, "About").pack(anchor="w", padx=22, pady=(16, 8))
        for label, value in (("Version", self.agent.version),
                             ("Settings file", str(self.agent.config_path)),
                             ("Received files", str(self.agent.downloads))):
            line = ctk.CTkFrame(about, fg_color="transparent")
            line.pack(fill="x", padx=22, pady=2)
            ctk.CTkLabel(line, text=label, font=font(13), text_color=MUTED, width=120,
                         anchor="w").pack(side="left")
            ctk.CTkLabel(line, text=value, font=mono(12), text_color=TEXT, anchor="w",
                         wraplength=500, justify="left").pack(side="left")
        buttons = ctk.CTkFrame(about, fg_color="transparent")
        buttons.pack(anchor="w", padx=22, pady=(14, 18))
        self._button(buttons, "Open Downloads folder", self.agent.open_downloads).pack(side="left")
        self._button(buttons, "Quit EdgeBridge", self.agent.quit, "danger").pack(side="left", padx=10)
        return page

    def _switch_row(self, parent, key, title, desc, last=False):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=22, pady=(16, 16 if last else 2))
        row.grid_columnconfigure(0, weight=1)
        text = ctk.CTkFrame(row, fg_color="transparent")
        text.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(text, text=title, font=font(14, "bold"), text_color=TEXT,
                     anchor="w").pack(anchor="w")
        ctk.CTkLabel(text, text=desc, font=font(12), text_color=MUTED, anchor="w",
                     justify="left", wraplength=560).pack(anchor="w", pady=(2, 0))
        sw = ctk.CTkSwitch(row, text="", width=48, switch_width=44, switch_height=22,
                           progress_color=MINT, button_color=TEXT, button_hover_color="white",
                           fg_color=LINE_HI)
        sw.grid(row=0, column=1, padx=(20, 0))
        if self.agent.setting(key):
            sw.select()
        sw.configure(command=lambda k=key, s=sw: self._toggle_setting(k, s))
        self.switches[key] = sw
        if not last:
            ctk.CTkFrame(parent, height=1, fg_color=LINE).pack(fill="x", padx=22, pady=(14, 0))

    def _toggle_setting(self, key, switch):
        wanted = bool(switch.get())
        ok, error = self.agent.set_setting(key, wanted)
        if not ok:
            messagebox.showerror("EdgeBridge", error or "Could not change this setting.",
                                 parent=self)
            switch.deselect() if wanted else switch.select()

    # --------------------------------------------------------- visibility
    def show(self, page=None):
        if page:
            self.show_page(page)
        self.deiconify()
        self.lift()
        self.focus_force()

    def hide(self):
        self.withdraw()
