# This code is a mess.
# This is me learning Python as I go.
# This is not how I write code for my day job.

import tkinter as tk
import tkinter.font as tkfont
import socket
import threading
import queue
# import json
import time
# import subprocess
# import re
from datetime import timedelta
from select import select
# from tkinter import ttk, simpledialog
from pages.app import PIER_CAM_STATUS
from pages.base import GAME_RENDER, LINE_HIGHLIGHT, LINE_NORMAL, MENU_PAGE_SIZE, MENU_RENDER_TYPE, NEWS_RENDER, NOW_PLAYING_RENDER, NowPlayingPage, PIERCAM_RENDER, SEARCH_RENDER, SYSTEM_RENDER, WEATHER_RENDER, _header_info
from pages.home import RootPage, start_refresh
from pages.music import SearchResultsPage
from system import backlight
from system import bt_audio
from playback import cover_art
import spotify_manager
from PIL import ImageTk, Image, ImageDraw
from sys import platform
# from wifi import Cell
import os
from system import wifi
from system import settings
import themes
  
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

def asset(name):
    """Path of an image in frontend/assets (absolute paths pass through)."""
    return os.path.join(ASSETS, name)

LARGEFONT =("ChicagoFLF", 90)
MED_FONT =("ChicagoFLF", 70)
SCALE = 1
SPOT_GREEN = "#1DB954"
SPOT_BLACK = "#191414"
SPOT_WHITE = "#FFFFFF"

UDP_IP = "127.0.0.1"
UDP_PORT = 9090

DIVIDER_HEIGHT = 3

UP_KEY_CODE = 'Down' if platform == "darwin" else 111
DOWN_KEY_CODE = 'Up' if platform == "darwin" else 116
LEFT_KEY_CODE = 'Left' if platform == "darwin" else 113
RIGHT_KEY_CODE = 'Right' if platform == "darwin" else 114
PREV_KEY_CODE = 2818092 if platform == "darwin" else 0
NEXT_KEY_CODE = 3080238 if platform == "darwin" else 0
PLAY_KEY_CODE = 3211296 if platform == "darwin" else 0


wheel_position = -1
last_button = -1

last_interaction = time.time()
screen_on = True

# def calculate_menu_size():
#     """Determine number of visible menu items dynamically based on screen height."""
#     base_screen_height = 240  # Raspberry Pi screen height
#     item_height = 40 * SCALE  # Approximate height of each list item
#     menu_size = int((base_screen_height - 50) / item_height)  # Leave room for headers
    
#     return max(4, min(menu_size, 8))  # Minimum 4, Maximum 8

# MENU_PAGE_SIZE = calculate_menu_size()

swallow_until_release = False   # the press that woke the screen does nothing else

def screen_sleep():
    global screen_on
    screen_on = False
    backlight.off()

def screen_wake():
    global screen_on
    screen_on = True
    backlight.on()
    render(app, page.render())    # redraws were paused while dark: catch up now

def flattenAlpha(img):
    global SCALE
    [img_w, img_h] = img.size
    img = img.resize((int(img_w * SCALE), int(img_h * SCALE)), Image.LANCZOS)
    alpha = img.split()[-1]  # Pull off the alpha layer
    ab = alpha.tobytes()  # Original 8-bit alpha

    checked = []  # Create a new array to store the cleaned up alpha layer bytes

    # Walk through all pixels and set them either to 0 for transparent or 255 for opaque fancy pants
    transparent = 50  # change to suit your tolerance for what is and is not transparent

    p = 0
    for pixel in range(0, len(ab)):
        if ab[pixel] < transparent:
            checked.append(0)  # Transparent
        else:
            checked.append(255)  # Opaque
        p += 1

    mask = Image.frombytes('L', img.size, bytes(checked))

    img.putalpha(mask)

    return img

# def scan_wifi():
#     networks = Cell.all('wlan0') # You might need to change 'wlan0' depending on your system
#     return networks

# def scan_bluetooth_devices():
#     result = subprocess.run(["blueutil", "--paired"], capture_output=True, text=True)
#     devices = result.stdout.strip().split("\n")
    
#     paired_devices = []
#     for device in devices:
#         match = re.search(r"(\S+) (.*)", device)
#         if match:
#             mac_address, name = match.groups()
#             paired_devices.append({"name": name, "mac_address": mac_address})
    
#     return paired_devices

# print("BLUETOOTH DEVICES: ", scan_bluetooth_devices())
   
class tkinterApp(tk.Tk): 
      
    # __init__ function for class tkinterApp  
    def __init__(self, *args, **kwargs):  
        global LARGEFONT, MED_FONT, SCALE
        # __init__ function for class Tk 
        tk.Tk.__init__(self, *args, **kwargs)

        if (platform == 'darwin'):
            self.geometry("320x240")
            SCALE = 0.3
            LARGEFONT =("ChicagoFLF", int(50 * SCALE))
        else:
            self.attributes('-fullscreen', True)
            SCALE = self.winfo_screenheight() / 930
            LARGEFONT =("ChicagoFLF", int(72 * SCALE))

        MED_FONT =("ChicagoFLF", int(52 * SCALE))
        # creating a container 
        container = tk.Frame(self)   
        container.pack(side = "top", fill = "both", expand = True)  
   
        container.grid_rowconfigure(0, weight = 1) 
        container.grid_columnconfigure(0, weight = 1) 
   
        # initializing frames to an empty array 
        self.frames = {}   
   
        # iterating through a tuple consisting 
        # of the different page layouts 
        for F in (SplashFrame, StartPage, NowPlayingFrame, SearchFrame, WeatherFrame, PierCamFrame, ThemedMenuFrame, SystemFrame, GameFrame, NewsFrame): 
   
            frame = F(container, self) 
   
            # initializing frame of that object from 
            # startpage, page1, page2 respectively with  
            # for loop 
            self.frames[F] = frame  
   
            frame.grid(row = 0, column = 0, sticky ="nsew") 
   
        self.show_frame(SplashFrame) 
   
    # to display the current frame passed as 
    # parameter 
    def show_frame(self, cont): 
        if cont is not PierCamFrame and PierCamFrame in self.frames:
            self.frames[PierCamFrame].stop()
        frame = self.frames[cont] 
        frame.tkraise() 

    def set_splash_image(self, image_path):
        splash_frame = self.frames[SplashFrame]
        splash_frame.update_image(image_path)

class Marquee(tk.Canvas):
    """One line of text that scrolls sideways when it's too long to fit.

    align: "center" or "left" (where the text sits when it fits, and where a
    scroll starts). Only scrolls while active, so lines on a hidden pane cost
    no CPU."""
    def __init__(self, parent, text, margin=2, borderwidth=0, relief='flat', fps=24,
                 font=None, align="center", pad=20):
        tk.Canvas.__init__(self, parent, highlightthickness=0, borderwidth=borderwidth, relief=relief, background=SPOT_BLACK)
        # the default is looked up now, not when the class is defined: the app scales
        # LARGEFONT to the screen at startup, after this module has loaded
        font = font or LARGEFONT
        self.fps = fps
        self.margin = margin
        self.borderwidth = borderwidth
        self.align = align
        self.pad = pad              # left inset of the text when scrolling or left-aligned
        self.active = True
        # start by drawing the text off screen, then asking the canvas
        # how much space we need. Use that to compute the initial size
        # of the canvas.
        self.saved_text = text
        self.text = self.create_text(0, -1000, text=text, font=font, fill=SPOT_GREEN, anchor="w", tags=("text",))
        self._measure()
        self.reset = True
        self.pause_ctr = 100
        self.after_id = None
        self.last_win_width = 0
        self.bind("<Configure>", lambda e: self._restart() if e.width != self.last_win_width else None)
        self.redraw()

    def _measure(self):
        (x0, y0, x1, y1) = self.bbox("text")
        self.width = (x1 - x0) + (2*self.margin) + (2*self.borderwidth)
        self.height = (y1 - y0) + (2*self.margin) + (2*self.borderwidth)
        # ask only for our height: width comes from the layout we sit in
        self.configure(width=1, height=self.height)

    def _fits(self, win_width):
        return self.width <= win_width - (self.pad if self.align == "left" else 0)

    def _home_x(self, win_width):
        if not self._fits(win_width):
            return self.pad                      # too long: rests at the scroll start
        if self.align == "center":
            return (win_width / 2) - (self.width / 2)
        return self.pad

    def _restart(self):
        self.pause_ctr = 100
        self.reset = True
        self.redraw()

    def set_text(self, text):
        if (self.saved_text == text):
            return
        self.saved_text = text
        self.itemconfig(self.text, text=text)
        self._measure()
        self._restart()

    def set_align(self, align):
        if align != self.align:
            self.align = align
            self._restart()

    def set_active(self, active):
        if active != self.active:
            self.active = active
            self._restart()

    def redraw(self):
        if self.after_id:
            self.after_cancel(self.after_id)
            self.after_id = None
        (x0, y0, x1, y1) = self.bbox("text")
        win_width = self.winfo_width()
        self.last_win_width = win_width
        y = int(self.winfo_height()/2)
        if win_width < 2:
            pass                                  # not laid out yet: try again shortly
        elif self._fits(win_width) or not self.active:
            self.coords("text", self._home_x(win_width), y)   # fits (or hidden): stand still
            return
        elif x1 < 0 or self.reset:
            self.reset = False
            self.pause_ctr = 100
            self.coords("text", self.pad, y)
        elif self.pause_ctr > 0:
            self.pause_ctr = self.pause_ctr - 1
        else:
            self.move("text", -2, 0)
        self.after_id = self.after(int(1000/self.fps), self.redraw)


class SplashFrame(tk.Frame):
    # Show a splash screen while we wait for the app to start
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent)
        self.configure(bg=SPOT_BLACK)

        # Image
        original_image = Image.open(asset("splash_screen_1.png"))
        
        # Force resize to 320x240
        if platform == 'darwin':
            original_image = original_image.resize((320, 240), Image.LANCZOS)

        self.photo_image = ImageTk.PhotoImage(original_image)  # Keep a reference

        self.image_label = tk.Label(self, image=self.photo_image)
        self.image_label.pack(fill=tk.BOTH, expand=True)

    def update_image(self, image_path="splash_screen_1.png"):
        original_image = Image.open(asset(image_path))
        if platform == 'darwin':
            original_image = original_image.resize((320, 240), Image.LANCZOS)
        self.photo_image = ImageTk.PhotoImage(original_image)
        self.image_label.config(image=self.photo_image)

   
class SearchFrame(tk.Frame):
    """The typing screen (Search, Podcast search, Wi-Fi password), drawn by
    text_entry.py like the Google page."""
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent, bg="#000000")
        self.canvas = tk.Canvas(self, bg="#000000", highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.photo = None
        self.title = "Search"
        self.poll_after = None

    def draw(self, typing_page, loading, status):
        import text_entry
        r = typing_page.live_render
        W, H = max(self.winfo_width(), 320), max(self.winfo_height(), 240)
        chars = getattr(typing_page, "CHARS", text_entry.LETTERS)
        status = "Searching..." if loading else (getattr(typing_page, "voice_status", "") or status or "")
        img = text_entry.render(settings.theme(), (W, H), self.title,
                                "" if getattr(typing_page, "listening", False) else r.query, chars,
                                r.active_char % len(chars), _header_info(),
                                typing_page.entry_hints(), typing_page.entry_placeholder(), status)
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        if getattr(typing_page, "listening", False) and not self.poll_after:
            self.poll_after = self.after(400, lambda: self._poll(typing_page))

    def _poll(self, typing_page):
        """While listening: stop at the recording's time limit."""
        from system import voice
        self.poll_after = None
        if typing_page is not page or not typing_page.listening:
            return
        if not voice.recording():
            typing_page.finish_listening()
        else:
            self.poll_after = self.after(400, lambda: self._poll(typing_page))


# ---------------------------------------------------------------------------
# Weather screen: one colorful canvas, redrawn only when the data changes
# ---------------------------------------------------------------------------
WEATHER_PALETTES = {
    # kind: (day top, day bottom, night top, night bottom)
    "clear":  ("#FF6A3D", "#FFC94B", "#0B1640", "#3A2C7A"),
    "partly": ("#2F8CFF", "#FFB36B", "#13214F", "#4B3C86"),
    "cloudy": ("#5E6E8C", "#A3B3CC", "#2A3245", "#56627A"),
    "fog":    ("#76859A", "#C4CDD8", "#3A4250", "#6B7584"),
    "rain":   ("#1F3F86", "#4C8DD6", "#0F1C3D", "#2C4E86"),
    "snow":   ("#5D93D6", "#BFD9F5", "#24375C", "#5A78A8"),
    "storm":  ("#2A1A4E", "#6A42A8", "#140C2B", "#3D2766"),
}


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class WeatherFrame(tk.Frame):
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent)
        self.configure(bg=SPOT_BLACK)
        self.canvas = tk.Canvas(self, bg=SPOT_BLACK, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.drawn_key = None

    def update_weather(self, data):
        w, loc = data.get("weather"), data.get("location")
        page = data.get("page", 0)
        size = (self.winfo_width(), self.winfo_height())
        if page == 0:
            key = (0, repr(w and {k: v for k, v in w.items() if k != "updated"}), repr(loc),
                   data.get("error"), size)
        else:
            # tides move with the clock: redraw once a minute (or when new data arrives)
            key = (page, data.get("marine_version"), int(time.time() // 60), size)
        if key == self.drawn_key:
            return
        self.drawn_key = key
        if page == 1:
            self.draw_weekly(w, loc, data.get("error"))
        elif page == 2:
            self.draw_tides(data.get("tides") or {})
        elif page == 3:
            self.draw_surf(data.get("surf") or {})
        else:
            self.draw(w, loc, data.get("error"))
        self.draw_footer(page)

    def draw_weekly(self, w, loc, error):
        """7 days: day, icon, rain chance, low - high bar on a shared scale."""
        c = self.canvas
        c.delete("all")
        kind = w["kind"] if w else "cloudy"
        day = w["is_day"] if w else True
        pal = WEATHER_PALETTES.get(kind, WEATHER_PALETTES["cloudy"])
        top, bottom = (pal[0], pal[1]) if day else (pal[2], pal[3])
        W, H = self._gradient(top, bottom)
        self._text(W / 2, H * 0.065, "This Week", 52)
        if loc:
            place = ", ".join(p for p in (loc.get("city"), loc.get("region")) if p)
            self._text(W / 2, H * 0.135, place, 30, "#EEF3FF")
        week = (w or {}).get("week")
        if not week:
            self._text(W / 2, H * 0.5, error or "Loading forecast...", 44)
            return
        u = "\N{DEGREE SIGN}"
        lo = min(d["low"] for d in week)
        hi = max(d["high"] for d in week)
        span = max(1, hi - lo)
        bx0, bx1 = W * 0.50, W * 0.80
        bar_x = lambda t: bx0 + (bx1 - bx0) * (t - lo) / span
        row_h = H * 0.70 / len(week)
        for i, d in enumerate(week):
            y = H * 0.20 + row_h * (i + 0.5)
            if i:
                c.create_line(W * 0.04, y - row_h / 2, W * 0.96, y - row_h / 2, fill=_mix(top, "#FFFFFF", 0.25))
            self._text(W * 0.05, y, d["label"], 36, anchor="w")
            self.draw_icon(d["kind"], True, W * 0.27, y - row_h * 0.08, row_h / 200, _mix(top, bottom, 0.5))
            if d.get("rain") is not None and d["rain"] >= 10:
                self._text(W * 0.355, y, "%d%%" % d["rain"], 26, "#B8E4FF", anchor="w")
            self._text(W * 0.475, y, "%d%s" % (d["low"], u), 32, "#DCE8FF", anchor="e")
            self._text(W * 0.825, y, "%d%s" % (d["high"], u), 32, anchor="w")
            bw = max(6, int(row_h * 0.22))
            c.create_line(bx0, y, bx1, y, fill=_mix(top, "#FFFFFF", 0.3), width=bw, capstyle="round")
            steps = 8                           # cool blue at the week's low, warm orange at its high
            for k in range(steps):
                t0 = d["low"] + (d["high"] - d["low"]) * k / steps
                t1 = d["low"] + (d["high"] - d["low"]) * (k + 1) / steps
                color = _mix("#7CC8FF", "#FFB347", ((t0 + t1) / 2 - lo) / span)
                c.create_line(bar_x(t0), y, bar_x(t1), y, fill=color, width=bw,
                              capstyle="round" if k in (0, steps - 1) else "butt")
            if i == 0 and w.get("temp") is not None:
                nx = bar_x(max(lo, min(hi, w["temp"])))
                c.create_oval(nx - bw * 0.8, y - bw * 0.8, nx + bw * 0.8, y + bw * 0.8,
                              fill="#FFFFFF", outline=_mix(top, bottom, 0.5), width=2)

    # --- pages 2 and 3: tides and surf ---------------------------------------------
    def _gradient(self, top, bottom):
        c = self.canvas
        W, H = max(self.winfo_width(), 320), max(self.winfo_height(), 240)
        bands = 48
        for i in range(bands):
            c.create_rectangle(0, H * i / bands, W, H * (i + 1) / bands + 1,
                               fill=_mix(top, bottom, i / (bands - 1)), outline="")
        return W, H

    def draw_footer(self, page):
        """'Now  Weekly  Tides  Surf' along the bottom; the current page is bright."""
        W, H = max(self.winfo_width(), 320), max(self.winfo_height(), 240)
        labels = ["Now", "Weekly", "Tides", "Surf"]
        y = H * 0.955
        for i, label in enumerate(labels):
            x = W / 2 + (i - 1.5) * W * 0.17
            on = i == page
            self._text(x, y, label, 30 if on else 26, "#FFFFFF" if on else "#C8D6E8", shadow=on)
            if on:
                self.canvas.create_line(x - 26, y + 14, x + 26, y + 14, fill="#FFFFFF", width=3)
        self._text(W * 0.06, y, "◀", 24, "#C8D6E8", shadow=False)
        self._text(W * 0.94, y, "▶", 24, "#C8D6E8", shadow=False)

    def draw_tides(self, t):
        c = self.canvas
        c.delete("all")
        W, H = self._gradient("#062B4F", "#1478A8")
        self._text(W / 2, H * 0.065, "Tides", 52)
        if "error" in t:
            self._text(W / 2, H * 0.5, t["error"], 44)
            return
        self._text(W / 2, H * 0.135, t["station"] + ("  (offline)" if t.get("stale") else ""), 30, "#CFEFFF")
        unit = t["unit"]
        self._text(W * 0.26, H * 0.27, "%.1f %s" % (t["now_h"], unit), 110)
        self._text(W * 0.70, H * 0.235, ("Rising ↑" if t["rising"] else "Falling ↓"), 50,
                   "#9FF3FF" if t["rising"] else "#FFD08A")
        nxt = t.get("next")
        if nxt:
            word = "High" if nxt["kind"] == "H" else "Low"
            self._text(W * 0.70, H * 0.31, "%s %.1f %s at %s" % (word, nxt["h"], unit, nxt["time"]), 32, "#E6F7FF")

        # chart: today midnight to midnight
        x0, x1, y0, y1 = 0, W, H * 0.42, H * 0.83      # edge to edge
        hs = [v for _, v in t["curve"]] + [e["h"] for e in t["events"]]
        lo, hi = min(hs), max(hs)
        pad = (hi - lo) * 0.18 or 0.5
        lo, hi = lo - pad, hi + pad
        X = lambda m: x0 + (x1 - x0) * m / 1440
        Y = lambda v: y1 - (y1 - y0) * (v - lo) / (hi - lo)
        for frac, label in ((0, "12a"), (0.25, "6a"), (0.5, "12p"), (0.75, "6p"), (1, "12a")):
            x = x0 + (x1 - x0) * frac
            if 0 < frac < 1:
                c.create_line(x, y0, x, y1, fill="#2C6E96", dash=(2, 4))
            anchor = "w" if frac == 0 else "e" if frac == 1 else "center"
            self._text(x + (8 if frac == 0 else -8 if frac == 1 else 0), y1 + 18, label, 24, "#BFE6FF",
                       anchor=anchor, shadow=False)
        if lo < 0 < hi:                       # mean lower low water (0) line
            c.create_line(x0, Y(0), x1, Y(0), fill="#4D8DB3", dash=(6, 4))
        pts = []
        for m, v in t["curve"]:
            pts += [X(m), Y(v)]
        c.create_polygon([x0, y1] + pts + [x1, y1], fill="#2FA7D6", outline="")
        c.create_line(pts, fill="#E6FBFF", width=3, smooth=True)
        for e in t["events"]:
            ex, ey = X(e["m"]), Y(e["h"])
            c.create_oval(ex - 5, ey - 5, ex + 5, ey + 5, fill="#FFFFFF", outline="")
            # highs labeled above; lows below unless that would hit the time axis
            ly = ey - 30 if e["kind"] == "H" or ey + 30 > y1 - 16 else ey + 30
            self._text(max(W * 0.13, min(W * 0.87, ex)), ly, "%s  %.1f" % (e["time"], e["h"]), 22, "#FFFFFF")
        nx, ny = X(t["now_m"]), Y(t["now_h"])
        c.create_line(nx, y0 - 4, nx, y1, fill="#FFE066", width=2, dash=(4, 3))
        c.create_oval(nx - 8, ny - 8, nx + 8, ny + 8, fill="#FFE066", outline="#062B4F", width=2)

    def draw_surf(self, s):
        c = self.canvas
        c.delete("all")
        W, H = self._gradient("#0D2F5E", "#E2725B")
        self._text(W / 2, H * 0.065, "Surf", 52)
        if "error" in s:
            self._text(W / 2, H * 0.5, s["error"], 44)
            return
        self._text(W / 2, H * 0.135, s["spot"] + ("  (offline)" if s.get("stale") else ""), 30, "#DDEBFF")
        n, u = s["now"], s["unit"]
        if n.get("wave") is not None:
            self._text(W * 0.25, H * 0.27, "%.1f %s" % (n["wave"], u), 110)
            self._text(W * 0.25, H * 0.355, "waves", 28, "#DDEBFF", shadow=False)
        lines = []
        if n.get("swell") is not None:
            lines.append("Swell %.1f %s @ %ds %s" % (n["swell"], u, round(n["swell_period"] or 0), n["swell_dir"]))
        if n.get("wind") is not None:
            gust = "  (gusts %d)" % round(n["gust"]) if n.get("gust") else ""
            lines.append("Wind %d %s %s%s" % (round(n["wind"]), s["wind_unit"], n["wind_dir"], gust))
        if n.get("water") is not None:
            lines.append("Water %d\N{DEGREE SIGN}%s" % (round(n["water"]), s["temp_unit"]))
        for k, line in enumerate(lines):
            self._text(W * 0.50, H * (0.205 + k * 0.07), line, 32, anchor="w")

        # 5-day outlook: bar = daytime wave range, color = swell period (longer is better)
        days = s["days"]
        if not days:
            return
        top = max(d["wave_max"] for d in days) * 1.25 or 1
        x0, x1, y0, y1 = W * 0.06, W * 0.94, H * 0.47, H * 0.80
        col = (x1 - x0) / len(days)
        for k, d in enumerate(days):
            cx = x0 + col * (k + 0.5)
            bw = col * 0.42
            p = d["period"] or 0
            color = "#FFD166" if p >= 12 else "#6EE7F9" if p >= 9 else "#BFD3E6"
            ytop = y1 - (y1 - y0) * d["wave_max"] / top
            ybot = y1 - (y1 - y0) * d["wave_min"] / top
            c.create_rectangle(cx - bw / 2, ytop, cx + bw / 2, y1, fill=_mix(color, "#0D2F5E", 0.45), outline="")
            c.create_rectangle(cx - bw / 2, ytop, cx + bw / 2, ybot, fill=color, outline="")
            rng = ("%d" % round(d["wave_max"])) if round(d["wave_min"]) == round(d["wave_max"]) else \
                "%d-%d" % (round(d["wave_min"]), round(d["wave_max"]))
            self._text(cx, ytop - 18, rng, 28)
            self._text(cx, y1 + 18, d["label"], 26)
            if d["period"]:
                self._text(cx, y1 + 42, "%ds" % round(d["period"]), 22, "#E8F1FF", shadow=False)
        c.create_line(x0, y1, x1, y1, fill="#DDEBFF", width=2)

    def _text(self, x, y, text, size, color="#FFFFFF", anchor="center", shadow=True):
        font = ("ChicagoFLF", max(8, int(size * SCALE)))
        if shadow:
            self.canvas.create_text(x + 3, y + 3, text=text, font=font, fill="#000000", anchor=anchor, stipple="gray50")
        self.canvas.create_text(x, y, text=text, font=font, fill=color, anchor=anchor)

    def _cloud(self, cx, cy, s, color="#FFFFFF"):
        c = self.canvas
        c.create_oval(cx - 70 * s, cy - 10 * s, cx - 10 * s, cy + 40 * s, fill=color, outline="")
        c.create_oval(cx - 40 * s, cy - 45 * s, cx + 30 * s, cy + 25 * s, fill=color, outline="")
        c.create_oval(cx + 5 * s, cy - 20 * s, cx + 70 * s, cy + 40 * s, fill=color, outline="")
        c.create_rectangle(cx - 45 * s, cy + 10 * s, cx + 45 * s, cy + 40 * s, fill=color, outline="")

    def _sun(self, cx, cy, r):
        import math
        c = self.canvas
        for i in range(12):
            a = i * math.pi / 6
            c.create_line(cx + math.cos(a) * r * 1.25, cy + math.sin(a) * r * 1.25,
                          cx + math.cos(a) * r * 1.6, cy + math.sin(a) * r * 1.6,
                          fill="#FFF3A0", width=max(2, int(r / 9)), capstyle="round")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#FFE14D", outline="#FFF3A0", width=3)

    def _moon(self, cx, cy, r, bg):
        c = self.canvas
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#F7F1C8", outline="")
        c.create_oval(cx - r * 0.35, cy - r * 1.05, cx + r * 1.3, cy + r * 0.6, fill=bg, outline="")
        for (dx, dy) in ((-1.9, -0.9), (1.5, 1.1), (-1.4, 1.4)):
            c.create_oval(cx + dx * r - 3, cy + dy * r - 3, cx + dx * r + 3, cy + dy * r + 3, fill="#FFFFFF", outline="")

    def draw_icon(self, kind, is_day, cx, cy, s, bg):
        c = self.canvas
        if kind == "clear":
            self._sun(cx, cy, 55 * s) if is_day else self._moon(cx, cy, 55 * s, bg)
        elif kind == "partly":
            (self._sun(cx + 25 * s, cy - 30 * s, 42 * s) if is_day else self._moon(cx + 25 * s, cy - 30 * s, 42 * s, bg))
            self._cloud(cx - 5 * s, cy + 20 * s, 0.95 * s)
        elif kind in ("cloudy", "fog"):
            self._cloud(cx + 20 * s, cy - 20 * s, 0.7 * s, "#DCE3EE")
            self._cloud(cx - 10 * s, cy + 10 * s, 1.0 * s)
            if kind == "fog":
                for i in range(3):
                    y = cy + (60 + i * 16) * s
                    c.create_line(cx - 70 * s, y, cx + 70 * s, y, fill="#EEF2F7", width=max(2, int(6 * s)), capstyle="round")
        elif kind in ("rain", "storm", "snow"):
            self._cloud(cx, cy - 15 * s, 1.0 * s, "#E8EDF5" if kind != "storm" else "#B9B2D6")
            for i in range(4):
                x = cx + (-45 + i * 30) * s
                if kind == "snow":
                    for j in range(2):
                        y = cy + (45 + j * 28 + (i % 2) * 12) * s
                        c.create_oval(x - 6 * s, y - 6 * s, x + 6 * s, y + 6 * s, fill="#FFFFFF", outline="")
                elif kind == "rain":
                    y = cy + (40 + (i % 2) * 14) * s
                    c.create_line(x, y, x - 10 * s, y + 30 * s, fill="#7FD3FF", width=max(2, int(6 * s)), capstyle="round")
            if kind == "storm":
                c.create_polygon(cx + 5 * s, cy + 25 * s, cx - 25 * s, cy + 75 * s, cx - 2 * s, cy + 75 * s,
                                 cx - 15 * s, cy + 115 * s, cx + 30 * s, cy + 55 * s, cx + 5 * s, cy + 55 * s,
                                 cx + 20 * s, cy + 25 * s, fill="#FFD43B", outline="")

    def draw(self, w, loc, error):
        c = self.canvas
        c.delete("all")
        W, H = max(self.winfo_width(), 320), max(self.winfo_height(), 240)
        kind = w["kind"] if w else "cloudy"
        day = w["is_day"] if w else True
        pal = WEATHER_PALETTES.get(kind, WEATHER_PALETTES["cloudy"])
        top, bottom = (pal[0], pal[1]) if day else (pal[2], pal[3])
        bands = 48
        for i in range(bands):
            c.create_rectangle(0, H * i / bands, W, H * (i + 1) / bands + 1,
                               fill=_mix(top, bottom, i / (bands - 1)), outline="")
        place = "Weather"
        if loc:
            place = ", ".join(p for p in (loc.get("city"), loc.get("region")) if p) or "Weather"
        self._text(W / 2, H * 0.08, place, 52)
        if not w:
            self._text(W / 2, H * 0.5, error or "Loading weather...", 60)
            return
        u = "\N{DEGREE SIGN}"
        bg_mid = _mix(top, bottom, 0.35)
        self.draw_icon(kind, day, W * 0.27, H * 0.40, H / 480, bg_mid)
        self._text(W * 0.70, H * 0.38, "%d%s" % (w["temp"], u), 190)
        self._text(W / 2, H * 0.63, w["description"], 70)
        line1 = "H %d%s   L %d%s   Feels %d%s" % (w["high"], u, w["low"], u, w["feels"], u)
        rain = "   Rain %d%%" % w["rain_chance"] if w.get("rain_chance") is not None else ""
        line2 = "Wind %d %s   Humidity %d%%%s" % (w["wind"], w["wind_unit"], w["humidity"], rain)
        self._text(W / 2, H * 0.765, line1, 46)
        self._text(W / 2, H * 0.855, line2, 40)


class PierCamFrame(tk.Frame):
    """Blue 'Loading Pier Cam' screen with a spinner, shown the moment Pier Cam
    is picked. The surf window (same look) covers it once it opens."""
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent)
        self.canvas = tk.Canvas(self, bg="#1e6fd9", highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.active = False
        self.angle = 0
        self.drawn_size = None

    def start(self):
        if self.active:
            return
        self.active = True
        self.tick()

    def stop(self):
        self.active = False

    def draw_background(self, W, H):
        c = self.canvas
        c.delete("bg")
        bands = 40
        for i in range(bands):
            c.create_rectangle(0, H * i / bands, W, H * (i + 1) / bands + 1,
                               fill=_mix("#1e6fd9", "#0a3a78", i / (bands - 1)), outline="", tags="bg")

    def tick(self):
        if not self.active:
            return
        c = self.canvas
        W, H = max(self.winfo_width(), 320), max(self.winfo_height(), 240)
        if self.drawn_size != (W, H):
            self.drawn_size = (W, H)
            self.draw_background(W, H)
            self.drawn_status = None
        status = PIER_CAM_STATUS
        if getattr(self, "drawn_status", None) != status:
            self.drawn_status = status
            c.delete("msg")
            lines = [status, "Press select to retry"] if status else ["Loading Pier Cam"]
            for i, text in enumerate(lines):
                c.create_text(W / 2, H / 2 + (0 if status else 70) + i * 50, text=text, fill="#FFFFFF",
                              font=("ChicagoFLF", max(10, int((58 if i == 0 else 44) * SCALE))), tags="msg")
        c.delete("spin")
        if status:
            self.after(250, self.tick)
            return
        r, cx, cy = 34, W / 2, H / 2 - 30
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#7aa6e6", width=8, tags="spin")
        c.create_arc(cx - r, cy - r, cx + r, cy + r, start=self.angle, extent=90,
                     style="arc", outline="#FFFFFF", width=8, tags="spin")
        self.angle = (self.angle - 30) % 360
        self.after(80, self.tick)


# ---------------------------------------------------------------------------
# Themes (see themes.py / settings.py): iPod and Glass menus are drawn as one
# image; other screens are recolored from the theme palette.
# ---------------------------------------------------------------------------
class ThemedMenuFrame(tk.Frame):
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent, bg="#000000")
        self.canvas = tk.Canvas(self, bg="#000000", highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.photo = None
        self.drawn_key = None

    def show(self, menu_render, theme):
        W, H = max(self.winfo_width(), 320), max(self.winfo_height(), 240)
        lines = [(l.title, l.line_type, l.show_arrow) for l in menu_render.lines]
        np = menu_render.now_playing
        playing = None if np is None else bool(np.get("is_playing"))
        has_bt = getattr(menu_render, "has_bluetooth", False)
        key = (theme, W, H, menu_render.header, tuple(lines), playing, menu_render.has_internet,
               menu_render.total_count, menu_render.page_start, has_bt)
        if key == self.drawn_key:
            return
        self.drawn_key = key
        img = themes.render_menu(theme, (W, H), menu_render.header, lines, playing,
                                 menu_render.has_internet, menu_render.total_count,
                                 menu_render.page_start, MENU_PAGE_SIZE, has_bt)
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")


_THEME_KEYS = {SPOT_BLACK.lower(): "bg", SPOT_GREEN.lower(): "fg", SPOT_WHITE.lower(): "fg2"}
_original_colors = {}


def recolor(widget, palette):
    """Swap the Spotify colors in widget (and its children) for palette's."""
    for opt in ("background", "foreground", "highlightbackground"):
        try:
            current = widget.cget(opt)
        except tk.TclError:
            continue
        orig = _original_colors.setdefault((str(widget), opt), str(current).lower())
        role = _THEME_KEYS.get(orig)
        if role and str(current).lower() != palette[role].lower():
            widget.configure(**{opt: palette[role]})
    if isinstance(widget, tk.Canvas):
        for item in widget.find_all():
            for opt in ("fill", "outline"):
                try:
                    current = widget.itemcget(item, opt)
                except tk.TclError:
                    continue
                orig = _original_colors.setdefault((str(widget), item, opt), str(current).lower())
                role = _THEME_KEYS.get(orig)
                if role and str(current).lower() != palette[role].lower():
                    widget.itemconfigure(item, **{opt: palette[role]})
    for child in widget.winfo_children():
        recolor(child, palette)


_applied_theme = None


def apply_theme(app):
    global _applied_theme
    theme = settings.theme()
    if theme == _applied_theme:
        return
    _applied_theme = theme
    for F in (NowPlayingFrame, SearchFrame):
        recolor(app.frames[F], themes.PALETTES[theme])
    # the progress bar outline is an image: recolor its pixels too
    np_frame = app.frames[NowPlayingFrame]
    np_frame.frame_img = ImageTk.PhotoImage(themed_progress_frame(theme))
    for item in np_frame.progress_frame.find_all():
        if np_frame.progress_frame.type(item) == "image":
            np_frame.progress_frame.itemconfigure(item, image=np_frame.frame_img)


def themed_progress_frame(theme):
    """prog_frame.png with Spotify green -> theme fg and near-black -> theme bg."""
    pal = themes.PALETTES[theme]
    img = flattenAlpha(Image.open(asset("prog_frame.png"))).convert("RGB")
    if theme == "spotify":
        return img
    fg = tuple(int(pal["fg"][i:i + 2], 16) for i in (1, 3, 5))
    bg = tuple(int(pal["bg"][i:i + 2], 16) for i in (1, 3, 5))
    def swap(p):
        r, g, b = p
        if g > 120 and g > r + 40 and g > b + 20:     # green outline
            return fg
        if r < 60 and g < 60 and b < 60:              # dark background
            return bg
        return p
    img.putdata([swap(p) for p in img.getdata()])
    return img


class SystemFrame(tk.Frame):
    """Settings > System: label, value and a usage bar per row, theme colored."""
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

    def update_stats(self, rows):
        theme = settings.theme()
        pal = themes.PALETTES[theme]
        c = self.canvas
        W, H = max(self.winfo_width(), 320), max(self.winfo_height(), 240)
        c.delete("all")
        c.configure(bg=pal["bg"])
        header_h = int(H * 0.12)
        if theme == "ipod":
            for i in range(header_h):
                c.create_line(0, i, W, i, fill=_mix("#FDFDFD", "#C9CBCF", i / max(1, header_h - 1)))
            c.create_line(0, header_h, W, header_h, fill="#7E8086", width=2)
            head_fg, bar, track, warn = "#111111", "#2C6FD1", "#DDE3EC", "#D93025"
        elif theme == "glass":
            for i in range(0, H, 4):
                c.create_rectangle(0, i, W, i + 4, outline="", fill=_mix("#24135F", "#5B2C8F", i / H))
            head_fg, bar, track, warn = "#FFFFFF", "#FF9BDE", "#4A3A86", "#FFB347"
        else:
            c.create_line(10, header_h, W - 30, header_h, fill=pal["fg"], width=3)
            head_fg, bar, track, warn = pal["fg"], pal["fg"], "#2E2A2A", "#FF5A5A"
        c.create_text(W / 2, header_h / 2, text="System", fill=head_fg,
                      font=("DejaVu Sans", int(header_h * 0.42), "bold"))
        text = "#000000" if theme == "ipod" else "#FFFFFF"
        label_fg = "#555555" if theme == "ipod" else ("#D9D0FF" if theme == "glass" else pal["fg"])
        row_h = (H - header_h - 8) / max(1, len(rows))
        size = int(row_h * 0.30)
        for i, r in enumerate(rows):
            y = header_h + 8 + i * row_h
            color = warn if r.get("warn") else text
            c.create_text(18, y + row_h * 0.30, text=r["label"], anchor="w", fill=label_fg,
                          font=("DejaVu Sans", size, "bold"))
            value = r["value"] if len(r["value"]) <= 30 else r["value"][:29] + "..."
            c.create_text(W - 18, y + row_h * 0.30, text=value, anchor="e", fill=color,
                          font=("DejaVu Sans", size))
            if r.get("fraction") is not None:
                f = max(0.0, min(1.0, r["fraction"]))
                by0, by1 = y + row_h * 0.62, y + row_h * 0.62 + max(6, row_h * 0.14)
                c.create_rectangle(18, by0, W - 18, by1, fill=track, outline="")
                c.create_rectangle(18, by0, 18 + (W - 36) * f, by1, fill=warn if r.get("warn") else bar, outline="")



class NewsFrame(tk.Frame):
    """Shows a news page drawn as one image (news.py does the drawing)."""
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent, bg="#000000")
        self.canvas = tk.Canvas(self, bg="#000000", highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.photo = None

    def size(self):
        top = self.winfo_toplevel()
        return (max(top.winfo_width(), 320), max(top.winfo_height(), 240))

    def show(self, img):
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")

class GameFrame(tk.Frame):
    """Canvas for games: static background once, moving things every frame."""
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent, bg="#000000")
        self.canvas = tk.Canvas(self, bg="#000000", highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.static_key = None

    def prepare(self):
        self.static_key = None

    def draw(self, game):
        W, H = max(self.winfo_width(), 320), max(self.winfo_height(), 240)
        if self.static_key != (id(game), W, H):
            self.static_key = (id(game), W, H)
            game.draw_static(self.canvas, W, H)
        game.draw(self.canvas, W, H)

class NowPlayingFrame(tk.Frame): 
    def __init__(self, parent, controller):  
        tk.Frame.__init__(self, parent) 
        self.inflated = False
        self.active = False
        self.update_time = False
        self.configure(bg=SPOT_BLACK)
        # same top bar as the menus (title, play state, Wi-Fi and Bluetooth icons),
        # drawn by themes.py. header_label only holds the title text now.
        self.header_label = tk.Label(self, text ="Now Playing", font = LARGEFONT, background=SPOT_BLACK, foreground=SPOT_GREEN)
        self.header_canvas = tk.Canvas(self, bg=SPOT_BLACK, highlightthickness=0, bd=0, height=int(60 * SCALE))
        self.header_canvas.grid(row=0, column=0, sticky='we', pady=(0, 8))
        self.header_photo = None
        self.header_key = None
        self.grid_columnconfigure(0, weight=1)
        contentFrame = tk.Canvas(self, bg=SPOT_BLACK, highlightthickness=0, relief='ridge')
        contentFrame.grid(row = 2, column = 0, sticky ="nswe")
        contentFrame.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.context_label = tk.Label(contentFrame, text ="", font = MED_FONT, background=SPOT_BLACK, foreground=SPOT_GREEN) 
        self.context_label.grid(row=0, column=0,sticky ="w", padx=int(50 * SCALE))
        # Body: cover art on the left (only when the song has some) and a text
        # area that slides between song info and device info (center button).
        self.body = tk.Frame(contentFrame, bg=SPOT_BLACK)
        self.body.grid(row=1, column=0, rowspan=3, sticky="we", padx=(10, 30))
        self.body.grid_columnconfigure(1, weight=1)
        self.art_label = tk.Label(self.body, bg=SPOT_BLACK, bd=0, highlightthickness=0)
        self.art_photo = None
        self.art_path = None
        self.art_size = 0
        self.viewport = tk.Frame(self.body, bg=SPOT_BLACK, height=1)
        self.viewport.grid(row=0, column=1, sticky="we")
        self.large_font = tkfont.Font(font=LARGEFONT)
        self.med_font = tkfont.Font(font=MED_FONT)
        # song lines and times: a little smaller than the header
        self.song_font_spec = ("ChicagoFLF", int(60 * SCALE))

        self.song_pane = tk.Frame(self.viewport, bg=SPOT_BLACK)
        self.song_pane.grid_columnconfigure(0, weight=1)
        # every line scrolls sideways when it's too long to fit
        line_pad = 8
        self.track_label = Marquee(self.song_pane, text="", font=self.song_font_spec, pad=line_pad)
        self.track_label.grid(row=0, column=0, sticky="we")
        self.artist_label = Marquee(self.song_pane, text="", font=self.song_font_spec, pad=line_pad)
        self.artist_label.grid(row=1, column=0, sticky="we")
        self.album_label = Marquee(self.song_pane, text="", font=self.song_font_spec, pad=line_pad)
        self.album_label.grid(row=2, column=0, sticky="we")
        self.song_lines = (self.track_label, self.artist_label, self.album_label)

        self.device_pane = tk.Frame(self.viewport, bg=SPOT_BLACK)
        self.device_pane.grid_columnconfigure(0, weight=1)
        self.device_name_label = Marquee(self.device_pane, text="", font=self.song_font_spec, pad=line_pad)
        self.device_name_label.grid(row=0, column=0, sticky="we")
        self.volume_canvas = tk.Canvas(self.device_pane, height=self.large_font.metrics("linespace"),
                                       bg=SPOT_BLACK, highlightthickness=0, bd=0)
        self.volume_canvas.grid(row=1, column=0, sticky="we", padx=(line_pad, line_pad))
        self.source_label = Marquee(self.device_pane, text="", font=MED_FONT, pad=line_pad)
        self.source_label.grid(row=2, column=0, sticky="we")
        self.device_lines = (self.device_name_label, self.source_label)
        for line in self.device_lines:
            line.set_active(False)          # hidden until the center button shows them

        self.show_device = False   # which pane the center button has selected
        self.slide = 0.0           # 0 = song info showing, 1 = device info showing
        self.slide_after = None
        self.cached_volume_draw = None
        self._place_panes()
        self.progress_frame = tk.Canvas(contentFrame, height=int(72 * SCALE), bg=SPOT_BLACK, highlightthickness=0)
        self.progress_frame.grid(row=4, column=0,sticky ="we", padx=(30, 50))
        self.frame_img = ImageTk.PhotoImage(flattenAlpha(Image.open(asset('prog_frame.png'))))
        # volume bar: slides in over the progress bar while the wheel changes the volume
        self.vol_canvas = tk.Canvas(contentFrame, bg=SPOT_BLACK, highlightthickness=0, bd=0)
        self.vol_photo = None
        self.vol_key = None
        self.vol_slide = 0.0
        self.vol_slide_after = None
        self.after(80, self._watch_volume)
        self.time_frame = tk.Canvas(contentFrame, bg=SPOT_BLACK, highlightthickness=0)
        self.time_frame.grid(row=5, column=0,sticky ="we", padx=0)
        self.time_frame.grid_columnconfigure(0, weight=1)
        self.elapsed_time = tk.Label(self.time_frame, text ="00:00", font = self.song_font_spec, background=SPOT_BLACK, foreground=SPOT_GREEN)
        self.elapsed_time.grid(row=0, column=0, sticky ="nw", padx = int(40 * SCALE))
        self.remaining_time = tk.Label(self.time_frame, text ="-00:00", font = self.song_font_spec, background=SPOT_BLACK, foreground=SPOT_GREEN)
        self.remaining_time.grid(row=0, column=1, sticky ="ne", padx = int(60 * SCALE))
        self.cached_album = None
        self.cached_artist = None
        self.output_label = tk.Label(contentFrame, text ="", font = MED_FONT, background=SPOT_BLACK, foreground=SPOT_GREEN)
        self.output_label.grid(row=0, column=0, sticky ="e", padx=(10, 30))
        self.cached_output = None
        # share the spare height between the rows (each sits centered in its share),
        # so the gaps are even instead of all of it piling up at the bottom
        for row, weight in ((0, 2), (1, 3), (4, 3), (5, 3), (6, 1)):
            contentFrame.grid_rowconfigure(row, weight=weight)
        tk.Frame(contentFrame, bg=SPOT_BLACK, height=1).grid(row=6, column=0)

    # --- iPod theme: classic Mac (Aqua) progress bar --------------------------------
    AQUA_TRACK = [(0.0, "#FBFBFB"), (0.5, "#E4E4E4"), (1.0, "#F4F4F4")]
    AQUA_FILL = [(0.0, "#D6EBFF"), (0.45, "#7DB9F2"), (0.5, "#4C97E6"), (1.0, "#8CC8FA")]

    def _aqua_color(self, stops, t):
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t <= t1:
                k = (t - t0) / (t1 - t0) if t1 > t0 else 0
                a = [int(c0[i:i + 2], 16) for i in (1, 3, 5)]
                b = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
                return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))
        return stops[-1][1]

    def _build_aqua_bar(self):
        c = self.progress_frame
        w = c.winfo_width()
        if w < 50:
            return False
        bh = max(16, int(46 * SCALE))
        cy = (self.frame_img.height() - 1) / 2
        x0, x1 = 6, w - 6
        y0 = int(cy - bh / 2)
        self.aqua_geom = (x0, x1, y0, bh)
        self.aqua_items = []
        for row in range(bh):            # one rectangle per pixel row: smooth gradient
            t = row / max(1, bh - 1)
            c.create_rectangle(x0, y0 + row, x1, y0 + row + 1, outline="",
                               fill=self._aqua_color(self.AQUA_TRACK, t), tags="aqua")
        self.aqua_fill = []
        for row in range(bh):
            t = row / max(1, bh - 1)
            self.aqua_fill.append(c.create_rectangle(x0, y0 + row, x0, y0 + row + 1, outline="",
                                  fill=self._aqua_color(self.AQUA_FILL, t), tags="aqua"))
        # overlay: rounded corners in the page color plus a thin gray border
        bg = themes.PALETTES["ipod"]["bg"]
        k = 4                                    # draw 4x, then scale down: smooth edges
        ow, oh = (x1 - x0 + 2) * k, (bh + 2) * k
        lw = int(1.5 * k)                        # border width

        def pill(inset):
            m = Image.new("L", (ow, oh), 0)
            d = ImageDraw.Draw(m)
            h = oh - 2 * inset
            d.ellipse((inset, inset, inset + h, inset + h), fill=255)
            d.ellipse((ow - inset - h, inset, ow - inset, inset + h), fill=255)
            d.rectangle((inset + h / 2, inset, ow - inset - h / 2, inset + h), fill=255)
            return m

        outer, inner = pill(0), pill(lw)
        over = Image.new("RGBA", (ow, oh), bg)                     # page color outside
        over.paste(Image.new("RGBA", (ow, oh), "#9A9A9A"), (0, 0), outer)  # gray border
        over.putalpha(Image.eval(inner, lambda v: 255 - v))       # see-through inside
        over = over.resize((ow // k, oh // k), Image.LANCZOS)
        self.aqua_overlay = ImageTk.PhotoImage(over)
        c.create_image(x0 - 1, y0 - 1, image=self.aqua_overlay, anchor="nw", tags="aqua")
        return True

    def update_aqua_bar(self, pct):
        """Show the Aqua bar on the iPod theme, the original bar otherwise."""
        aqua = settings.theme() == "ipod"
        c = self.progress_frame
        if aqua and not getattr(self, "aqua_geom", None) and not self._build_aqua_bar():
            aqua = False
        if aqua != getattr(self, "aqua_on", None):
            self.aqua_on = aqua
            c.itemconfigure("aqua", state="normal" if aqua else "hidden")
            for item in c.find_all():
                if "aqua" not in c.gettags(item):
                    c.itemconfigure(item, state="hidden" if aqua else "normal")
        if aqua:
            x0, x1, y0, bh = self.aqua_geom
            right = x0 + (x1 - x0) * max(0.0, min(1.0, pct))
            for row, item in enumerate(self.aqua_fill):
                c.coords(item, x0, y0 + row, right, y0 + row + 1)

    def update_output(self):
        # Top-right corner: only short-lived messages. The output device lives on
        # the device info pane now (center button).
        text = spotify_manager.player_status
        text = text if len(text) <= 22 else text[0:19] + "..."
        if text != self.cached_output:
            self.output_label.configure(text=text)
            self.cached_output = text

    # --- Song info / device info panes ------------------------------------------
    def toggle_info(self):
        """Center button: slide between song info and device info."""
        self.show_device = not self.show_device
        self.update_device_pane()
        self.update_output()
        self._animate_slide()

    def _place_panes(self):
        w = max(1, self.viewport.winfo_width())
        e = self.slide * self.slide * (3 - 2 * self.slide)   # ease in and out
        self.song_pane.place(x=int(-w * e), y=0, relwidth=1, relheight=1)
        self.device_pane.place(x=int(w * (1 - e)), y=0, relwidth=1, relheight=1)

    def _animate_slide(self):
        if self.slide_after:
            self.after_cancel(self.slide_after)
            self.slide_after = None
        target = 1.0 if self.show_device else 0.0
        step = 0.125
        if abs(target - self.slide) <= step:
            self.slide = target
        else:
            self.slide += step if target > self.slide else -step
        self._place_panes()
        if self.slide != target:
            self.slide_after = self.after(20, self._animate_slide)
        else:
            # slide finished: only the visible pane's long lines scroll
            for line in self.song_lines:
                line.set_active(not self.show_device)
            for line in self.device_lines:
                line.set_active(self.show_device)

    def update_device_pane(self, now_playing=None):
        now_playing = now_playing or spotify_manager.DATASTORE.now_playing
        # the Pi has no speaker of its own: only a Bluetooth device counts as an output
        name = bt_audio.output_name() if bt_audio.bluetooth_connected() else ""
        self.device_name_label.set_text(name or "No Bluetooth device")
        uri = (now_playing or {}).get("track_uri") or ""
        from playback import podcast_player, music_player
        if podcast_player.is_active():
            source = "Podcast"
        elif music_player.is_active() and uri.startswith("/"):
            source = "iPod Music"
        elif now_playing:
            source = "Spotify"
        else:
            source = ""
        self.source_label.set_text(source)
        self._draw_volume(bt_audio.volume_percent())

    def _draw_volume(self, pct):
        c = self.volume_canvas
        w, h = c.winfo_width(), c.winfo_height()
        pal = themes.PALETTES[settings.theme()]
        key = (pct, w, h, settings.theme())
        if w < 20 or key == self.cached_volume_draw:
            return
        self.cached_volume_draw = key
        c.delete("all")
        label = "--" if pct is None else "%d%%" % pct
        text_w = self.med_font.measure("150%") + 12
        bar_h = max(8, int(h * 0.42))
        x0, x1 = 4, max(10, w - text_w)
        y0 = (h - bar_h) // 2
        c.create_rectangle(x0, y0, x1, y0 + bar_h, outline=pal["fg"], width=max(2, int(4 * SCALE)))
        if pct:
            fill_to = x0 + (x1 - x0) * min(pct, 100) / 100.0
            c.create_rectangle(x0, y0, fill_to, y0 + bar_h, outline="", fill=pal["fg"])
            if pct > 100:       # boost: mark the part above 100% in the accent color
                c.create_rectangle(x1 - 6, y0, x1, y0 + bar_h, outline="", fill=pal["fg2"])
        c.create_text(w - 2, h // 2, text=label, anchor="e", font=MED_FONT, fill=pal["fg"])

    def update_art(self, now_playing):
        size = self.viewport.winfo_height()
        size = size - size % 8                      # stable sizes keep the cache useful
        np = now_playing or {}
        path = np.get("art_url") or np.get("track_uri") or ""   # podcasts: the feed's artwork URL
        img = cover_art.request(path, size) if size >= 32 else None
        if img is None:
            if path != self.art_path:        # new song: drop the old cover (new one may still be loading)
                self.art_label.grid_remove()
                self.art_photo = None
                self.art_path = path
                self._align_lines("center")
            return
        if path == self.art_path and size == self.art_size and self.art_photo is not None:
            return
        self.art_photo = ImageTk.PhotoImage(img)
        self.art_label.configure(image=self.art_photo)
        # small gap: the lines' own 8 px inset sits right after this
        self.art_label.grid(row=0, column=0, sticky="nw", padx=(10, 4))
        self.art_path, self.art_size = path, size
        self._align_lines("left")

    def _align_lines(self, align):
        """Text sits just right of the cover art, or centered when there's none."""
        for line in self.song_lines + self.device_lines:
            line.set_align(align)

    def update_header(self, title, now_playing):
        W, H = self.winfo_width(), self.winfo_height()
        if W < 50 or H < 50:
            return
        theme = settings.theme()
        playing = None if not now_playing else bool(now_playing.get("is_playing"))
        key = (theme, W, H, title, playing, wifi.is_connected(), bt_audio.bluetooth_connected())
        if key == self.header_key:
            return
        self.header_key = key
        top = themes.content_box(theme, (W, H))[1]
        img = themes.render_frame(theme, (W, H), title, playing, key[5], key[6]).crop((0, 0, W, top))
        self.header_photo = ImageTk.PhotoImage(img)
        c = self.header_canvas
        c.configure(height=top)
        c.delete("all")
        c.create_image(0, 0, image=self.header_photo, anchor="nw")

    # --- Volume bar over the progress bar ----------------------------------------
    def _watch_volume(self):
        """Slide the volume bar in while the wheel changes the volume, out after."""
        showing = bool(bt_audio.volume_message())
        target = 1.0 if showing else 0.0
        if showing:
            self._draw_volume_bar(bt_audio.volume_percent())
        if self.vol_slide != target:
            step = 0.2
            if abs(target - self.vol_slide) <= step:
                self.vol_slide = target
            else:
                self.vol_slide += step if target > self.vol_slide else -step
            if self.vol_slide <= 0:
                self.vol_canvas.place_forget()
            else:
                e = self.vol_slide * self.vol_slide * (3 - 2 * self.vol_slide)
                self.vol_canvas.place(in_=self.progress_frame, x=int(self.progress_frame.winfo_width() * (1 - e)),
                                      y=0, relwidth=1, relheight=1)
            delay = 20
        else:
            delay = 80
        self.after(delay, self._watch_volume)

    def _draw_volume_bar(self, pct):
        c = self.progress_frame
        w, h = c.winfo_width(), c.winfo_height()
        theme = settings.theme()
        key = (pct, w, h, theme)
        if w < 50 or h < 8 or key == self.vol_key:
            return
        self.vol_key = key
        pal = themes.PALETTES[theme]
        k = 3                                         # draw 3x, then scale down: smooth edges
        img = Image.new("RGB", (w * k, h * k), pal["bg"])
        d = ImageDraw.Draw(img)
        geom = getattr(self, "aqua_geom", None)
        bh = (geom[3] if geom else max(16, int(46 * SCALE))) * k
        cy = (self.frame_img.height() - 1) / 2 * k
        y0, y1 = cy - bh / 2, cy + bh / 2
        ink = "#4A4A4A" if theme == "ipod" else pal["fg"]

        def speaker(x, waves):
            s = bh * 0.5
            d.rectangle((x, cy - s * 0.32, x + s * 0.42, cy + s * 0.32), fill=ink)
            d.polygon([(x + s * 0.3, cy - s * 0.32), (x + s * 0.85, cy - s * 0.8),
                       (x + s * 0.85, cy + s * 0.8), (x + s * 0.3, cy + s * 0.32)], fill=ink)
            for i in range(waves):
                r = s * (0.55 + 0.38 * i)
                d.arc((x + s * 0.7 - r, cy - r, x + s * 0.7 + r, cy + r), -45, 45, fill=ink, width=max(2, k * 2))
            return s * (0.85 + 0.4 * waves)

        left_w = speaker(6 * k, 0)
        right_icon = bh * 0.5 * (0.85 + 0.4 * 3)
        x0, x1 = 6 * k + left_w + 10 * k, w * k - 6 * k - right_icon - 10 * k
        speaker(x1 + 10 * k, 3)
        fill_to = x0 + (x1 - x0) * max(0, min(100, pct or 0)) / 100.0
        r = bh / 2
        def pill(box, color):
            m = Image.new("L", img.size, 0)
            md = ImageDraw.Draw(m)
            bx0, by0, bx1, by1 = box
            if bx1 - bx0 < by1 - by0:
                md.ellipse(box, fill=255)
            else:
                md.ellipse((bx0, by0, bx0 + (by1 - by0), by1), fill=255)
                md.ellipse((bx1 - (by1 - by0), by0, bx1, by1), fill=255)
                md.rectangle((bx0 + (by1 - by0) / 2, by0, bx1 - (by1 - by0) / 2, by1), fill=255)
            if isinstance(color, Image.Image):
                img.paste(color, (0, 0), m)
            else:
                img.paste(color, (0, 0, img.width, img.height), m)
        if theme == "ipod":
            def grad(stops):
                g = Image.new("RGB", img.size, pal["bg"])
                gd = ImageDraw.Draw(g)
                for row in range(int(y0), int(y1) + 1):
                    gd.line((0, row, img.width, row), fill=self._aqua_color(stops, (row - y0) / max(1, bh)))
                return g
            pill((x0 - k * 1.5, y0 - k * 1.5, x1 + k * 1.5, y1 + k * 1.5), "#9A9A9A")
            pill((x0, y0, x1, y1), grad(self.AQUA_TRACK))
            if fill_to > x0 + 2:
                pill((x0, y0, max(fill_to, x0 + bh), y1), grad(self.AQUA_FILL))
        else:
            pill((x0, y0, x1, y1), pal["fg"])
            pill((x0 + 2 * k, y0 + 2 * k, x1 - 2 * k, y1 - 2 * k), pal["bg"])
            if fill_to > x0 + 2:
                pill((x0, y0, max(fill_to, x0 + bh), y1), pal["fg"])
        self.vol_photo = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))
        self.vol_canvas.delete("all")
        self.vol_canvas.create_image(0, 0, image=self.vol_photo, anchor="nw")

    def update_now_playing(self, now_playing):
        self.update_output()
        if not self.inflated:
            parent_width = self.winfo_width()
            if parent_width > 2:
                self.midpoint = (parent_width / 2) - 40
                self.progress_width = self.frame_img.width()
                self.progress_start_x = self.midpoint - self.progress_width / 2
                self.progress = self.progress_frame.create_rectangle(self.progress_start_x, 0, self.midpoint, int(72 * SCALE) , fill=SPOT_GREEN)
                self.progress_frame.create_image(self.midpoint, (self.frame_img.height() - 1)/2, image=self.frame_img)
                self.inflated = True
        # the sliding panes are placed, so size the viewport to the song info's height
        pane_h = self.song_pane.winfo_reqheight()
        if pane_h > 1 and pane_h != self.viewport.winfo_reqheight():
            self.viewport.configure(height=pane_h)
        if self.slide_after is None:
            self._place_panes()          # keep pane positions right as the width settles
        if self.show_device or self.slide_after:
            self.update_device_pane(now_playing)
        self.update_art(now_playing)
        if not now_playing:
            return
        self.track_label.set_text(now_playing['name'])
        self.artist_label.set_text(now_playing['artist'])
        self.album_label.set_text(now_playing['album'])
        context_name = now_playing['context_name']
        truncd_context = context_name if context_name else "Now Playing"
        truncd_context = truncd_context if len(truncd_context) < 20 else truncd_context[0:17] + "..."
        self.header_label.configure(text=truncd_context)
        self.update_header(truncd_context, now_playing)
        update_delta = 0 if not now_playing['is_playing'] else (time.time() - now_playing["timestamp"]) * 1000.0
        adjusted_progress_ms = now_playing['progress'] + update_delta
        adjusted_remaining_ms = max(0, now_playing['duration'] - adjusted_progress_ms)
        if self.update_time:
            progress_txt = ":".join(str(timedelta(milliseconds=adjusted_progress_ms)).split('.')[0].split(':')[1:3])
            remaining_txt = "-" + ":".join(str(timedelta(milliseconds=adjusted_remaining_ms)).split('.')[0].split(':')[1:3])
            self.elapsed_time.configure(text=progress_txt)
            self.remaining_time.configure(text=remaining_txt)
        self.update_time = not self.update_time
        if self.inflated:
            adjusted_progress_pct = min(1.0, adjusted_progress_ms / now_playing['duration'])
            self.progress_frame.coords(self.progress, self.progress_start_x, 0, self.progress_width * adjusted_progress_pct + self.progress_start_x, int(72 * SCALE))
            self.update_aqua_bar(adjusted_progress_pct)
        if(now_playing['track_index'] < 0):
            self.context_label.configure(text="")
            return
        context_str = str(now_playing['track_index']) + " of " + str(now_playing['track_total'])
        self.context_label.configure(text=context_str)

   
class StartPage(tk.Frame): 
    def __init__(self, parent, controller):
        tk.Frame.__init__(self, parent) 
        self.green_arrow_image = ImageTk.PhotoImage(flattenAlpha(Image.open(asset('pod_arrow_grn.png'))))
        self.black_arrow_image = ImageTk.PhotoImage(flattenAlpha(Image.open(asset('pod_arrow_blk.png'))))
        self.empty_arrow_image = ImageTk.PhotoImage(flattenAlpha(Image.open(asset('pod_arrow_empty.png'))))
        self.play_image = ImageTk.PhotoImage(flattenAlpha(Image.open(asset('pod_play.png'))))
        self.pause_image = ImageTk.PhotoImage(flattenAlpha(Image.open(asset('pod_pause.png'))))
        self.space_image = ImageTk.PhotoImage(flattenAlpha(Image.open(asset('pod_space.png'))))
        self.wifi_image = ImageTk.PhotoImage(flattenAlpha(Image.open(asset('pod_wifi.png'))))
        self.configure(bg=SPOT_BLACK)
        header_container = tk.Canvas(self, bg=SPOT_BLACK, highlightthickness=0, relief='ridge')
        header_container.grid(sticky='we')
        self.header_label = tk.Label(header_container, text ="Paul's Spotify", font = LARGEFONT, background=SPOT_BLACK, foreground=SPOT_GREEN) 
        self.header_label.grid(sticky='we', column=1, row=0, padx=(0, 10))
        self.play_indicator = tk.Label(header_container, image=self.space_image, background=SPOT_BLACK)
        self.play_indicator.grid(sticky='w', column=0, row=0, padx=(70 * SCALE,0))
        self.wifi_indicator = tk.Label(header_container, image=self.space_image, background=SPOT_BLACK)
        self.wifi_indicator.grid(sticky='w', column=3, row=0, padx=(0,90 * SCALE))
        icon_h = max(16, self.wifi_image.height())
        self.bt_image = ImageTk.PhotoImage(themes.bluetooth_icon_image(icon_h, SPOT_GREEN, SPOT_BLACK))
        # solid one-color Wi-Fi icon to match (replaces pod_wifi.png)
        self.wifi_image = ImageTk.PhotoImage(themes.wifi_icon_image(icon_h, SPOT_GREEN, SPOT_BLACK))
        self.bt_indicator = tk.Label(header_container, image=self.space_image, background=SPOT_BLACK)
        self.bt_indicator.grid(sticky='w', column=2, row=0, padx=(0, 8))
        header_container.grid_columnconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)
        divider = tk.Canvas(self)
        divider.configure(bg=SPOT_GREEN, height=DIVIDER_HEIGHT, bd=0, highlightthickness=0, relief='ridge')
        divider.grid(row = 1, column = 0, sticky ="we", pady=10, padx=(10, 30))
        contentFrame = tk.Canvas(self, bg=SPOT_BLACK, highlightthickness=0, relief='ridge')
        contentFrame.grid(row = 2, column = 0, sticky ="nswe")
        self.grid_rowconfigure(2, weight=1)
        listFrame = tk.Canvas(contentFrame)
        listFrame.configure(bg=SPOT_BLACK, bd=0, highlightthickness=0)
        listFrame.grid(row=0, column=0, sticky="nsew")
        contentFrame.grid_rowconfigure(0, weight=1)
        contentFrame.grid_columnconfigure(0, weight=1)

        # scrollbar 
        self.scrollFrame = tk.Canvas(contentFrame)
        self.scrollFrame.configure(bg=SPOT_BLACK, width=int(50 * SCALE), bd=0, highlightthickness=4, highlightbackground=SPOT_GREEN)
        self.scrollBar = tk.Canvas(self.scrollFrame, bg=SPOT_GREEN, highlightthickness=0, width=int(20 * SCALE))
        self.scrollBar.place(in_=self.scrollFrame, relx=.5,  y=int(10 * SCALE), anchor="n", relwidth=.6, relheight=.9)
        self.scrollFrame.grid(row=0, column=1, sticky="ns", padx=(0, 30), pady=(0, 10))
        
        self.listItems = []
        self.arrows=[]
        for x in range(6):
            item = tk.Label(listFrame, text =" " + str(x), justify=tk.LEFT, anchor="w", font = LARGEFONT, background=SPOT_BLACK, foreground=SPOT_GREEN, padx=(30 * SCALE))
            imgLabel = tk.Label(listFrame, image=self.green_arrow_image, background=SPOT_BLACK)
            imgLabel.image = self.green_arrow_image
            imgLabel.grid(row=x, column=1, sticky="nsw", padx = (0, 30))
            item.grid(row = x, column = 0, sticky="ew",padx = (10, 0))
            self.listItems.append(item)
            self.arrows.append(imgLabel)
        listFrame.grid_columnconfigure(0, weight=1)
    

    def show_scroll(self, index, total_count):
        scroll_bar_y_rel_size = max(0.9 - (total_count - MENU_PAGE_SIZE) * 0.06, 0.03)
        scroll_bar_y_raw_size = scroll_bar_y_rel_size * self.scrollFrame.winfo_height()
        percentage = index / (total_count - 1)
        offset = ((1 - percentage) * (scroll_bar_y_raw_size + int(20 * SCALE))) - (scroll_bar_y_raw_size + int(10 * SCALE))
        self.scrollBar.place(in_=self.scrollFrame, relx=.5, rely=percentage, y=offset, anchor="n", relwidth=.66, relheight=scroll_bar_y_rel_size)
        self.scrollFrame.grid(row=0, column=1, sticky="ns", padx=(0, 30), pady=(0, 10))

    def hide_scroll(self):
        self.scrollFrame.grid_forget()

    def set_header(self, header, now_playing = None, has_wifi = False, has_bt = False):
        bt_image = self.bt_image if has_bt else self.space_image
        self.bt_indicator.configure(image = bt_image)
        self.bt_indicator.image = bt_image
        truncd_header = header if len(header) < 20 else header[0:17] + "..."
        self.header_label.configure(text=truncd_header)
        play_image = self.space_image
        if now_playing is not None:
            play_image = self.play_image if now_playing['is_playing'] else self.pause_image
        self.play_indicator.configure(image = play_image)
        self.play_indicator.image = play_image
        wifi_image = self.wifi_image if has_wifi else self.space_image
        self.wifi_indicator.configure(image = wifi_image)
        self.wifi_indicator.image = wifi_image
    
    def set_list_item(self, index, text, line_type = LINE_NORMAL, show_arrow = False):
        bgColor = SPOT_GREEN if line_type == LINE_HIGHLIGHT else SPOT_BLACK
        txtColor = SPOT_BLACK if line_type == LINE_HIGHLIGHT else \
            (SPOT_GREEN if line_type == LINE_NORMAL else SPOT_WHITE)
        truncd_text = text if len(text) < 17 else text[0:15] + "..."
        self.listItems[index].configure(background=bgColor, foreground=txtColor, text=truncd_text)
        arrow = self.arrows[index]
        arrow.grid(row=index, column=1, sticky="nsw", padx = (0, 30))
        arrowImg = self.empty_arrow_image if not show_arrow else \
            (self.black_arrow_image if line_type == LINE_HIGHLIGHT else self.green_arrow_image)
        arrow.configure(background=bgColor, image=arrowImg)
        arrow.image = arrowImg

def processInput(app, input):
    global wheel_position, last_button, last_interaction, swallow_until_release
    position = input[2]
    button = input[0]
    button_state = input[1]
    # Screen dark (timer or Settings > Backlight > Turn Off Now): a press or
    # wheel touch only wakes it, so nothing changes without you seeing it.
    if not backlight.is_on():
        if button_state != 0:
            screen_wake()
            swallow_until_release = True
            last_interaction = time.time()
        return
    if swallow_until_release:
        if button_state == 0:
            swallow_until_release = False
            wheel_position = -1
            last_button = -1
        last_interaction = time.time()
        return
    if button == 29 and button_state == 0:
        wheel_position = -1
    elif wheel_position == -1:
        wheel_position = position
    elif position % 2 != 0:
        pass
    elif wheel_position <=1 and position > 44:
        onDownPressed()
        wheel_position = position
    elif wheel_position >=44 and position < 1:
        onUpPressed()
        wheel_position = position
    elif abs(wheel_position - position) > 6:
        wheel_position = -1
    elif wheel_position > position:
        onDownPressed()
        wheel_position = position
    elif wheel_position < position:
        onUpPressed()
        wheel_position = position
    
    if button_state == 0:
        last_button = -1
    elif button == last_button:
        pass
    elif button == 7:
        onSelectPressed()
        last_button = button
    elif button == 11:
        onBackPressed()
        last_button = button
    elif button == 10:
        onPlayPressed()
        last_button = button
    elif button == 8:
        onNextPressed()
        last_button = button
    elif button == 9:
        onPrevPressed()
        last_button = button
    
    last_interaction = time.time()

def onKeyPress(event):
    c = event.keysym if platform == 'darwin' else event.keycode
    if (c == UP_KEY_CODE):
        onUpPressed()
    elif (c == DOWN_KEY_CODE):
        onDownPressed()
    elif (c == RIGHT_KEY_CODE):
        onSelectPressed()
    elif (c == LEFT_KEY_CODE):
        onBackPressed()
    elif (c == NEXT_KEY_CODE):
        onNextPressed()
    elif (c == PREV_KEY_CODE):
        onPrevPressed()
    elif (c == PLAY_KEY_CODE):
        onPlayPressed()
    else:
        print("unrecognized key: ", c)

def update_search(q, ch, loading, results):
    global app, page
    search_page = app.frames[SearchFrame]
    if (results is not None):
        page.render().unsubscribe()
        page = page.results_page(results) if hasattr(page, "results_page") \
            else SearchResultsPage(page, results)
        render(app, page.render())
    elif hasattr(page, "entry_hints"):
        search_page.draw(page, loading, getattr(page.render(), "status", None))

def render_search(app, search_render):
    app.frames[SearchFrame].title = getattr(search_render, "title", None) or getattr(page, "header", "Search")
    app.show_frame(SearchFrame)
    search_render.subscribe(app, update_search)

def render_menu(app, menu_render):
    theme = settings.theme()
    if theme != "spotify":
        app.show_frame(ThemedMenuFrame)
        app.frames[ThemedMenuFrame].show(menu_render, theme)
        return
    app.show_frame(StartPage)
    page = app.frames[StartPage]
    if(menu_render.total_count > MENU_PAGE_SIZE):
        page.show_scroll(menu_render.page_start, menu_render.total_count)
    else:
        page.hide_scroll()
    for (i, line) in enumerate(menu_render.lines):
        page.set_list_item(i, text=line.title, line_type = line.line_type, show_arrow = line.show_arrow) 
    page.set_header(menu_render.header, menu_render.now_playing, menu_render.has_internet,
                    getattr(menu_render, "has_bluetooth", False))

# def render_menu(app, menu_render):
#     app.show_frame(StartPage)
#     page = app.frames[StartPage]

#     # Set correct header
#     page.set_header(menu_render.header, menu_render.now_playing, menu_render.has_internet)

#     # 🔥 StartPage has 8 items, others scroll after 6 items
#     max_visible_items = 8 if isinstance(page, StartPage) else 6

#     # 🔥 Enable scrolling only when more than `max_visible_items`
#     if menu_render.total_count > max_visible_items:
#         page.show_scroll(menu_render.page_start, menu_render.total_count)
#     else:
#         page.hide_scroll()

#     # 🔥 Show only visible items
#     visible_items = menu_render.lines[menu_render.page_start : menu_render.page_start + max_visible_items]
#     for i, line in enumerate(visible_items):
#         page.set_list_item(i, text=line.title, line_type=line.line_type, show_arrow=line.show_arrow)

#     # 🔥 Hide extra UI elements left from previous menus
#     for i in range(len(visible_items), max_visible_items):
#         page.set_list_item(i, text="", line_type=LINE_NORMAL, show_arrow=False)  # Hide extra elements


def update_now_playing(now_playing):
    frame = app.frames[NowPlayingFrame]
    frame.update_now_playing(now_playing)
    recolor(app.frames[NowPlayingFrame].progress_frame, themes.PALETTES[settings.theme()])

def render_now_playing(app, now_playing_render):
    app.show_frame(NowPlayingFrame)
    now_playing_render.subscribe(app, update_now_playing)

def update_weather(data):
    app.frames[WeatherFrame].update_weather(data)

def render_weather(app, weather_render):
    app.show_frame(WeatherFrame)
    weather_render.subscribe(app, update_weather)

# While a batch of wheel/button packets is being handled, screens are drawn only
# once at the end (the latest state), instead of once per wheel click. A fast spin
# used to queue up dozens of ~0.1 s redraws, so the screen lagged behind the wheel.
_defer_render = False
_pending_render = None


def render(app, render):
    global _pending_render
    if _defer_render:
        _pending_render = render
        return
    _render_now(app, render)


def _render_now(app, render):
    apply_theme(app)
    if (render.type == MENU_RENDER_TYPE):
        render_menu(app, render)
    elif (render.type == NOW_PLAYING_RENDER):
        render_now_playing(app, render)
    elif (render.type == SEARCH_RENDER):
        render_search(app, render)
    elif (render.type == WEATHER_RENDER):
        render_weather(app, render)
    elif (render.type == NEWS_RENDER):
        app.show_frame(NewsFrame)
        render.subscribe(app, app.frames[NewsFrame])
    elif (render.type == GAME_RENDER):
        app.show_frame(GameFrame)
        render.subscribe(app, app.frames[GameFrame])
    elif (render.type == SYSTEM_RENDER):
        app.show_frame(SystemFrame)
        render.subscribe(app, app.frames[SystemFrame].update_stats)
    elif (render.type == PIERCAM_RENDER):
        app.show_frame(PierCamFrame)
        app.frames[PierCamFrame].start()

def onPlayPressed():
    global page, app
    new_page = page.nav_play()
    # a typing screen can submit with play and hand back the next page
    if new_page is not None and new_page is not page and hasattr(new_page, "render") \
            and hasattr(new_page, "nav_back"):
        page.render().unsubscribe()
        page = new_page
    render(app, page.render())
    
def onSelectPressed():
    global page, app
    if isinstance(page, NowPlayingPage):
        # center button on Now Playing: slide between song info and device info
        app.frames[NowPlayingFrame].toggle_info()
        return
    if (not page.has_sub_page):
        return
    page.render().unsubscribe()
    page = page.nav_select()
    render(app, page.render())

def onBackPressed():
    global page, app
    previous_page = page.nav_back()
    if (previous_page):
        page.render().unsubscribe()
        page = previous_page
        render(app, page.render())
    
def onNextPressed():
    global page, app
    page.nav_next()
    render(app, page.render())

def onPrevPressed():
    global page, app
    page.nav_prev()
    render(app, page.render())

def onUpPressed():
    global page, app
    page.nav_up()
    render(app, page.render())

def onDownPressed():
    global page, app
    page.nav_down()
    render(app, page.render())

# Create the queue to hold progress messages
progress_queue = queue.Queue()

# Show Splash Screen
app = tkinterApp()
backlight.on()   # known state: the pin floats until something drives it
app.set_splash_image("splash_screen_1.png")

# Driver Code 
page = RootPage(None)
app.overrideredirect(True)
app.overrideredirect(False)
sock = socket.socket(socket.AF_INET, # Internet
                     socket.SOCK_DGRAM) # UDP
sock.bind((UDP_IP, UDP_PORT))
sock.setblocking(0)
socket_list = [sock]
LOOP_MS_ON = 10        # click wheel polling while the screen is lit
LOOP_MS_OFF = 500      # ... and while it's dark
PAGE_REFRESH_S = 0.6   # same as the old "every 300 passes of 2 ms"
next_page_refresh = 0.0
isStartingUp = True
STARTUP_DEADLINE = time.time() + 45

# Refresh Data
refresh_thread = threading.Thread(target=start_refresh, args=(progress_queue,))
app.after(1000, refresh_thread.start)

next_sleep_check = 0.0

def check_screen_sleep():
    """Darken the screen after Settings > Backlight's timer. Checked 4 times a
    second, so even the 2-second timer is on time."""
    global next_sleep_check
    now = time.time()
    if now < next_sleep_check:
        return
    next_sleep_check = now + 0.25
    timeout = backlight.timeout_seconds()      # 0 = never
    if (timeout and now - last_interaction > timeout and backlight.is_on()
            and not getattr(page, "keeps_screen_on", False)):
        screen_sleep()

def app_main_loop():
    global app, page, next_page_refresh, last_interaction, screen_on, isStartingUp
    if (isStartingUp and time.time() > STARTUP_DEADLINE):
        print("Startup is taking too long; showing the menu anyway")
        isStartingUp = False
    if (isStartingUp):
        try:
            message = progress_queue.get_nowait()
            if message:
                if (message == "done"):
                    isStartingUp = False
                else:
                    app.set_splash_image(message)
        except queue.Empty:
            pass

        app.after(100, app_main_loop)
        return

    global _defer_render, _pending_render
    try:
        # handle every packet that has arrived, then draw once
        _defer_render, _pending_render = True, None
        try:
            for _ in range(500):
                try:
                    data = sock.recv(128)
                except (BlockingIOError, InterruptedError):
                    break
                processInput(app, data)
        finally:
            _defer_render = False
        if _pending_render is not None:
            pending, _pending_render = _pending_render, None
            _render_now(app, pending)
        check_screen_sleep()
        # periodic redraw of the current page; skipped while the screen is dark
        if backlight.is_on() and time.time() >= next_page_refresh:
            next_page_refresh = time.time() + PAGE_REFRESH_S
            render(app, page.render())
    except:
        pass
    finally:
        # Every pass handles all queued wheel packets, then draws once. 10 ms is
        # under one display frame, so the wheel feels the same as the old 2 ms;
        # while the screen is dark a touch only wakes it, so 500 ms is plenty.
        app.after(LOOP_MS_ON if backlight.is_on() else LOOP_MS_OFF, app_main_loop)

app.bind('<KeyPress>', onKeyPress)
app.after(5, app_main_loop)
app.mainloop()