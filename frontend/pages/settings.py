"""Settings pages: Bluetooth, Wi-Fi, homepage, theme, backlight, system info and Shut Down."""
from system import settings
from system import system_info
from apps import youtube, vinyl
import themes
from playback import music_player
from system import wifi
from playback import podcast_player
from system import bt_audio
from system import backlight
import re as re
import time
import subprocess
import threading
from sys import platform
from pages.base import AsyncListPage, ChoicePage, LINE_NORMAL, LineItem, MenuPage, MenuRendering, NewsRendering, PlaceHolderPage, Rendering, SYSTEM_RENDER, SearchPage, SearchRendering


class BluetoothPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__("Bluetooth", previous_page, has_sub_page=True)
        self.is_title = False
        self.loaded = False
        self.devices = [("Scanning...", "")]

    def get_available_devices(self):
        if self.loaded:
            return

        def scan():
            if (platform == "darwin"):
                print("Scanning for bluetooth devices on Mac...")
                try:
                    result = subprocess.run(["blueutil", "--paired"], capture_output=True, text=True)
                    lines = result.stdout.strip().split("\n")
                    
                    devices = []
                    for line in lines:
                        mac_match = re.search(r"address: ([\w-]+)", line)
                        name_match = re.search(r'name: "(.*?)"', line)
                        
                        if mac_match and name_match:
                            mac_address = mac_match.group(1)
                            name = name_match.group(1)
                            devices.append((name, mac_address))

                except Exception as e:
                    print(f"Error scanning Bluetooth devices: {e}")
                    return []
            else:
                try:
                    found = bt_audio.scan(10)
                except Exception as e:
                    print(f"Error discovering Bluetooth devices on Raspberry Pi: {e}")
                    found = []
                labels = {"connected": " (connected)", "paired": " (paired)", "": ""}
                devices = [(name + labels[status], mac) for name, mac, status in found]
                if not devices:
                    devices = [("No devices found", "")]
                self.devices = devices
                self.loaded = True
                self.refresh_ui()
                return

            devices.sort()
            self.devices = devices
            self.loaded = True
            self.refresh_ui()

        # 🛠️ Run scanning in a separate thread so UI updates immediately
        threading.Thread(target=scan, daemon=True).start()
    
    def get_title(self):
        return "Bluetooth"

    def total_size(self):
        return len(self.devices)

    def page_at(self, index):
        """Returns a BluetoothDetailPage matching the styling of NetworkDetailPage."""
        name, mac_address = self.devices[index]
        return BluetoothDetailPage(self, name, mac_address)

    def nav_select(self):
        """Choosing a device opens its page and starts pairing/connecting immediately."""
        name, mac_address = self.devices[self.index]
        if not mac_address:  # "Scanning..." / "No devices found"
            return self
        detail = self.page_at(self.index)
        detail.nav_select()
        return detail
    
    def nav_back(self):
        self.loaded = False
        self.devices = [("Scanning...", "")]
        return super().nav_back()

    def render(self):
        self.get_available_devices()
        return super().render()
    
    def refresh_ui(self):
        """Forces UI update when device list is ready."""
        self.live_render = self.render()


class BluetoothDetailPage(MenuPage):
    def __init__(self, previous_page, device_name, mac_address=""):
        super().__init__(device_name, previous_page, has_sub_page=False)
        self.device_name = device_name
        self.mac_address = mac_address
        self.status_message = "Starting..." if mac_address else ""

    def update_status(self, message):
        self.status_message = message
        self.refresh_ui()

    def get_title(self):
        return f"{self.device_name} ({self.mac_address})"

    def total_size(self):
        return 0
    
    def pair_device(self):
        """Attempts to pair with the selected Bluetooth device."""
        if not self.mac_address:
            self.update_status("No valid MAC address.")
            print("No valid MAC address for pairing.")
            return

        self.update_status("Pairing...")
        
        print(f"Attempting to pair with {self.device_name} ({self.mac_address})...")
        
        # Open Bluetooth preferences (macOS doesn't allow direct pairing via command line)
        subprocess.run(["open", "x-apple.systempreferences:com.apple.preferences.Bluetooth"])
        self.update_status("Manually select in Bluetooth settings.")
        print(f"Manually select {self.device_name} in the macOS Bluetooth menu to complete pairing.")

    def pair_device_linux(self):
        """Pair, trust and connect the device, then send Spotify audio to it."""
        if not self.mac_address:
            self.update_status("Nothing to connect.")
            return
        if getattr(self, "busy", False):
            return
        self.busy = True

        def pair():
            try:
                bt_audio.pair_and_connect(self.mac_address, self.update_status)
            except Exception as e:
                print(f"Bluetooth connect error: {e}")
                self.update_status("Error. Try again.")
            finally:
                self.busy = False

        threading.Thread(target=pair, daemon=True).start()

    def nav_select(self):
        """Trigger pairing when the user presses select."""
        self.pair_device() if platform == "darwin" else self.pair_device_linux()
        return self  # Stay on the page while pairing happens

    def render(self):
        """Render the page with the status message."""
        lines = [LineItem(self.status_message, LINE_NORMAL)]
        return MenuRendering(header=self.get_title(), lines=lines)
    
    def refresh_ui(self):
        """Triggers UI update."""
        self.live_render = self.render()


WIFI_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 !@#$%&*-_.?+=/:;,'\"()[]~^<>{}|\\`"


class WifiPasswordRendering(SearchRendering):
    def __init__(self, network_name):
        super().__init__("", 0)
        self.title = "Password"
        self.status = "for " + network_name[:18]

    def get_active_char(self):
        c = WIFI_CHARS[self.active_char]
        return "spc" if c == " " else c

    def refresh(self):
        if not self.callback:
            return
        # show the end of long passwords so the newest letters stay visible
        self.callback(self.query[-14:], self.get_active_char(), self.loading, None)


class WifiPasswordPage(SearchPage):
    """Wheel picks a character, select adds it, << deletes, >> adds a space,
    play joins."""
    CHARS = WIFI_CHARS
    MAX_LEN = 63
    PLACEHOLDER = "Password"
    SUBMIT = "join"
    VOICE = False              # never speak a password out loud

    def __init__(self, previous_page, network):
        super().__init__(previous_page)
        self.network = network
        self.header = "Password"
        self.live_render = WifiPasswordRendering(network["ssid"])

    def nav_next(self):
        self._add(" ")                 # passwords can have several spaces in a row

    def nav_play(self):
        """Returns the page that joins the network (spotifypod switches to it)."""
        if self.listening:
            return None
        if not self.live_render.query:
            return None
        page = WifiConnectPage(self.previous_page, self.network)
        page.start(self.live_render.query)
        return page


class WifiConnectPage(MenuPage):
    def __init__(self, previous_page, network):
        super().__init__(network["ssid"], previous_page, has_sub_page=True)
        self.network = network
        self.status_message = "Connected" if network.get("connected") else ""
        self.busy = False
        self.failed = False

    def update_status(self, message):
        self.status_message = message

    def start(self, password=None):
        if self.busy:
            return
        self.busy = True
        self.failed = False

        def run():
            ok = False
            try:
                ok = wifi.connect(self.network["ssid"], password, self.network.get("secure", True),
                                  self.update_status)
            except Exception as e:
                print(f"Wi-Fi connect error: {type(e).__name__}: {e}")
                self.update_status("Error. Try again.")
            self.failed = not ok
            self.busy = False

        threading.Thread(target=run, daemon=True).start()

    def total_size(self):
        return 0

    def nav_select(self):
        if not self.busy and self.failed and self.network.get("secure", True):
            return WifiPasswordPage(self.previous_page, self.network)
        return self

    def render(self):
        lines = [LineItem(self.status_message, LINE_NORMAL)]
        if not self.busy and self.failed and self.network.get("secure", True):
            lines.append(LineItem("Select to type password", LINE_NORMAL))
        return MenuRendering(header=self.header, lines=lines)


class WifiPage(AsyncListPage):
    """Networks in range. Select one to join; asks for a password if needed."""
    def __init__(self, previous_page):
        super().__init__("Wi-Fi", previous_page)
        self.message = "Scanning..."

    def reload(self):
        super().reload()
        self.message = "Scanning..."

    def load_items(self):
        nets = wifi.scan()
        return [None] + nets if nets else []

    def item_page(self, index):
        n = self.items[index]
        if n is None:
            return PlaceHolderPage("Scan again", self, has_sub_page=False)
        label = n["ssid"] + (" (connected)" if n["connected"] else " (saved)" if n["saved"] else "")
        return PlaceHolderPage(label, self)

    def nav_select(self):
        if not self.items:
            if not self.loading:
                self.reload()
            return self
        n = self.items[self.index]
        if n is None:
            self.reload()
            return self
        if n["connected"]:
            return WifiConnectPage(self, n)
        if n["saved"] or not n["secure"]:
            page = WifiConnectPage(self, n)
            page.start()
            return page
        return WifiPasswordPage(self, n)


class HomepageSettingsPage(ChoicePage):
    def __init__(self, previous_page, root):
        super().__init__("Homepage", previous_page, has_sub_page=True)
        self.root = root

    def options(self):
        return [(label, not settings.is_hidden(label)) for label, _ in self.root.home_items]

    def choose(self, index):
        settings.toggle_hidden(self.root.home_items[index][0])


class ThemeSettingsPage(ChoicePage):
    def __init__(self, previous_page):
        super().__init__("Theme", previous_page, has_sub_page=True)

    def options(self):
        current = settings.theme()
        return [(label, key == current) for key, label in settings.THEMES]

    def choose(self, index):
        settings.set("theme", settings.THEMES[index][0])


class BacklightSettingsPage(ChoicePage):
    """Settings > Backlight: turn the screen off now, brightness (when the PWM
    overlay is active), and the sleep timer. Brightness changes show at once."""
    def __init__(self, previous_page):
        super().__init__("Backlight", previous_page, has_sub_page=True)

    def _rows(self):
        """[(label, checked, action)] in display order."""
        rows = [("Turn Off Now", False, backlight.off)]   # any wheel touch or button wakes it
        if backlight.has_brightness():
            current = backlight.level()
            rows += [("Brightness " + label, pct == current, lambda p=pct: backlight.set_level(p))
                     for pct, label in backlight.LEVELS]
        current = backlight.timeout_seconds()
        rows += [("Sleep after " + label, secs == current,
                  lambda s=secs: settings.set("screen_timeout", s))
                 for secs, label in backlight.TIMEOUTS]
        return rows

    def options(self):
        return [(label, checked) for label, checked, _ in self._rows()]

    def page_at(self, index):
        if index == 0:     # an action, not an option: no checkbox
            return PlaceHolderPage("Turn Off Now", self, has_sub_page=False)
        return super().page_at(index)

    def choose(self, index):
        self._rows()[index][2]()


class SystemRendering(Rendering):
    """Pushes fresh system stats to the screen every 2 s while it is shown."""
    def __init__(self):
        super().__init__(SYSTEM_RENDER)
        self.callback = None
        self.after_id = None
        self.app = None

    def subscribe(self, app, callback):
        if callback == self.callback:
            return
        first = self.callback is None
        self.callback, self.app = callback, app
        if first:
            self.refresh()

    def refresh(self):
        if not self.callback:
            return
        try:
            rows = system_info.stats()
        except Exception as e:
            rows = [{"label": "Error", "value": str(e)[:30], "fraction": None, "warn": True}]
        self.callback(rows)
        self.after_id = self.app.after(2000, self.refresh)

    def unsubscribe(self):
        if self.after_id and self.app:
            self.app.after_cancel(self.after_id)
        self.callback = self.after_id = self.app = None


class SystemPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__("System", previous_page, has_sub_page=True)
        self.live_render = SystemRendering()

    def nav_up(self):
        pass

    def nav_down(self):
        pass

    def nav_select(self):
        return self

    def render(self):
        return self.live_render


class ShutDownPage(MenuPage):
    """Last home-menu item. Asks first: select powers the iPod off, menu cancels."""
    def __init__(self, previous_page):
        super().__init__("Shut Down", previous_page, has_sub_page=True)
        self.live_render = NewsRendering(self)
        self.shutting_down = False

    def render(self):
        return self.live_render

    def nav_select(self):
        if not self.shutting_down:
            self.shutting_down = True
            threading.Thread(target=self._power_off, daemon=True).start()
        return self

    def _power_off(self):
        import os, time
        try:
            youtube.stop()
            vinyl.close()
            podcast_player.stop()      # saves the podcast position
            music_player.stop()
            music_player.stop_all_players()
        except Exception as e:
            print("shut down: stopping players failed:", e)
        os.sync()
        time.sleep(1.5)                # let "Shutting down..." show first
        subprocess.run(["sudo", "shutdown", "-h", "now"])

    def nav_back(self):
        if self.shutting_down:
            return self
        return self.previous_page

    def state_key(self):
        return (self.shutting_down,)

    def compose(self, theme, size, info):
        from PIL import ImageDraw
        st = themes.STYLE[theme]
        img = themes.render_frame(theme, size, "Shut Down", *info)
        x0, y0, x1, y1 = [int(v) for v in themes.content_box(theme, size)]
        d = ImageDraw.Draw(img)
        cx, cy, r = (x0 + x1) // 2, y0 + int((y1 - y0) * 0.33), int((y1 - y0) * 0.16)
        # power symbol
        w = max(6, r // 5)
        d.arc((cx - r, cy - r, cx + r, cy + r), start=-60, end=240, fill=st["text"], width=w)
        d.line((cx, cy - r - w // 2, cx, cy - r // 6), fill=st["text"], width=w)
        if self.shutting_down:
            lines = [("Shutting down...", "bold", 26, st["text"]),
                     ("Wait for the screen to go dark", "regular", 17, st["muted"]),
                     ("before switching off power.", "regular", 17, st["muted"])]
        else:
            lines = [("Shut down the iPod?", "bold", 26, st["text"]),
                     ("Select to shut down", "regular", 19, st["text"]),
                     ("Menu to cancel", "regular", 19, st["muted"])]
        y = cy + r + 34
        for text, kind, size_, col in lines:
            f = themes.font(kind, size_)
            d.text(((x0 + x1 - d.textlength(text, font=f)) // 2, y), text, font=f, fill=col)
            y += size_ + 14
        return img


class SettingsPage(MenuPage):
    def __init__(self, previous_page, root):
        super().__init__("Settings", previous_page, has_sub_page=True)
        self.pages = [HomepageSettingsPage(self, root), WifiPage(self), BluetoothPage(self), ThemeSettingsPage(self),
                      BacklightSettingsPage(self), SystemPage(self)]

    def total_size(self):
        return len(self.pages)

    def page_at(self, index):
        return self.pages[index]
