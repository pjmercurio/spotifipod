"""Bluetooth audio helpers for the iPod (Raspberry Pi, BlueZ + PulseAudio).

scan() lists nearby named devices; pair_and_connect() pairs, trusts and
connects one, then makes it PulseAudio's default output so Spotify
(librespot with the pulseaudio backend) plays through it.
"""
import os
import queue
import re
import subprocess
import threading
import time

MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$", re.I)
NAME_IS_MAC_RE = re.compile(r"^([0-9A-F]{2}[-:]){5}[0-9A-F]{2}$", re.I)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x01|\x02")

_PULSE_ENV = dict(os.environ, XDG_RUNTIME_DIR=os.environ.get("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid()))


def _ctl(*args, timeout=10):
    try:
        return subprocess.run(["bluetoothctl", *args], capture_output=True, text=True, timeout=timeout).stdout
    except Exception as e:
        print(f"bluetoothctl {' '.join(args)} failed: {e}")
        return ""


def _device_info(mac):
    out = _ctl("info", mac)
    return {
        "paired": "Paired: yes" in out,
        "connected": "Connected: yes" in out,
        "audio": "Audio Sink" in out or "0000110b" in out.lower(),
    }


def scan(duration=10):
    """Scan for `duration` seconds. Returns a list of (name, mac, status) where
    status is "connected", "paired" or "". Connected/paired devices come first."""
    _ctl("power", "on")
    _ctl("--timeout", str(duration), "scan", "on", timeout=duration + 5)
    devices = []
    for line in _ctl("devices").splitlines():
        m = re.match(r"Device (\S+) (.+)", line.strip())
        if not m:
            continue
        mac, name = m.groups()
        if NAME_IS_MAC_RE.match(name):
            continue  # unnamed devices are just noise in the menu
        info = _device_info(mac)
        status = "connected" if info["connected"] else "paired" if info["paired"] else ""
        devices.append((name, mac, status))
    order = {"connected": 0, "paired": 1, "": 2}
    devices.sort(key=lambda d: (order[d[2]], d[0].lower()))
    return devices


class _Session:
    """An interactive bluetoothctl session, so pairing has a registered agent."""

    def __init__(self):
        self.p = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1)
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.lines.put(ANSI_RE.sub("", line).strip())

    def send(self, cmd):
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.flush()

    def wait_for(self, ok, fail=(), timeout=20):
        """Wait until a line contains one of `ok` (True) or `fail` (False). None on timeout."""
        end = time.time() + timeout
        while time.time() < end:
            try:
                line = self.lines.get(timeout=max(0.1, end - time.time()))
            except queue.Empty:
                break
            if any(s in line for s in ok):
                return True
            if any(s in line for s in fail):
                print("bluetoothctl:", line)
                return False
        return None

    def close(self):
        try:
            self.send("scan off")
            self.send("quit")
            self.p.wait(timeout=3)
        except Exception:
            self.p.kill()


def _set_default_sink(mac, attempts=10):
    """Make the Bluetooth device PulseAudio's default output and move any playing streams to it."""
    sink = "bluez_sink.%s.a2dp_sink" % mac.replace(":", "_")
    for _ in range(attempts):
        sinks = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True, env=_PULSE_ENV).stdout
        if sink in sinks:
            subprocess.run(["pactl", "set-default-sink", sink], env=_PULSE_ENV)
            inputs = subprocess.run(["pactl", "list", "short", "sink-inputs"], capture_output=True, text=True, env=_PULSE_ENV).stdout
            for line in inputs.splitlines():
                subprocess.run(["pactl", "move-sink-input", line.split()[0], sink], env=_PULSE_ENV)
            _output["checked"] = 0  # refresh the Now Playing output line soon
            return True
        time.sleep(1)
    print(f"PulseAudio sink {sink} did not appear")
    return False


def pair_and_connect(mac, status=print):
    """Pair (if needed), trust and connect `mac`, then route audio to it.
    `status` is called with short progress messages for the screen. Returns True on success."""
    if not MAC_RE.match(mac or ""):
        status("No valid address.")
        return False
    info = _device_info(mac)
    s = _Session()
    try:
        s.send("power on")
        s.send("agent NoInputNoOutput")
        s.send("default-agent")
        s.send("pairable on")
        if not info["paired"]:
            status("Pairing...")
            s.send("scan on")  # the device must be visible for pairing
            s.wait_for([mac.upper()], timeout=8)
            s.send(f"pair {mac}")
            ok = s.wait_for(["Pairing successful", "AlreadyExists"], ["Failed to pair", "not available"], timeout=25)
            if not ok:
                status("Pairing failed. Is it in pairing mode?")
                return False
        s.send(f"trust {mac}")
        s.wait_for(["trust succeeded"], ["Failed"], timeout=5)
        if not info["connected"]:
            status("Connecting...")
            s.send(f"connect {mac}")
            ok = s.wait_for(["Connection successful"], ["Failed to connect"], timeout=20)
            if not ok:
                status("Connect failed. Try again.")
                return False
    finally:
        s.close()
    status("Setting audio output...")
    if not _set_default_sink(mac, attempts=6):
        # Connected, but PulseAudio never got the audio link (happens when the device
        # connected before PulseAudio was ready). Reconnecting hands it to PulseAudio.
        status("Reconnecting audio...")
        _ctl("disconnect", mac)
        time.sleep(3)
        _ctl("connect", mac, timeout=20)
        if not _set_default_sink(mac):
            status("Connected, but no audio. Retry.")
            return False
    status("Connected! Audio plays here.")
    remember_last_device(mac)
    return True


# --- Reconnect the last speaker at boot -------------------------------------
LAST_DEVICE_FILE = os.path.expanduser("~/.config/spotifypod/last_bt_device")


def remember_last_device(mac):
    try:
        from system import storage
        storage.write_text(LAST_DEVICE_FILE, mac.upper() + "\n")
    except OSError as e:
        print(f"could not save last device: {e}")


def last_device():
    try:
        with open(LAST_DEVICE_FILE) as f:
            mac = f.read().strip()
        return mac if MAC_RE.match(mac) else None
    except OSError:
        return None


def reconnect_last(attempts=12, wait_s=15):
    """Try to reconnect the last speaker for a few minutes (it may still be off)."""
    mac = last_device()
    if not mac:
        print("No last Bluetooth device saved.")
        return False
    for i in range(attempts):
        print(f"Reconnecting {mac} (attempt {i + 1}/{attempts})")
        if pair_and_connect(mac, status=print):
            return True
        time.sleep(wait_s)
    return False


def disconnect(mac):
    return "Successful" in _ctl("disconnect", mac)


def forget(mac):
    return "removed" in _ctl("remove", mac)


# --- Current audio output, for the Now Playing screen -----------------------
_output = {"name": "", "checked": 0.0, "busy": False, "bluetooth": False}


def _refresh_output():
    try:
        _output["bluetooth"] = False
        info = subprocess.run(["pactl", "info"], capture_output=True, text=True, env=_PULSE_ENV, timeout=3).stdout
        m = re.search(r"Default Sink: (\S+)", info)
        sink = m.group(1) if m else ""
        m = re.match(r"bluez_sink\.([0-9A-F_]{17})", sink, re.I)
        if m:
            mac = m.group(1).replace("_", ":")
            alias = re.search(r"Alias: (.+)", _ctl("info", mac))
            _output["name"] = alias.group(1).strip() if alias else "Bluetooth"
            _output["bluetooth"] = True
        else:
            _output["name"] = ""     # the Pi has no speaker: only Bluetooth counts as an output
    except Exception as e:
        print(f"output check failed: {e}")
        _output["name"] = ""
    finally:
        _output["checked"] = time.time()
        _output["busy"] = False


def output_name(max_age=5):
    """Name of the current audio output ("AirPods Pro"), or "" without a Bluetooth device. Never blocks:
    returns the last known value and refreshes it in the background."""
    if not _output["busy"] and time.time() - _output["checked"] > max_age:
        _output["busy"] = True
        threading.Thread(target=_refresh_output, daemon=True).start()
    return _output["name"]


def bluetooth_connected(max_age=5):
    """True while audio goes to a Bluetooth device (for the top-bar icon). Never blocks."""
    output_name(max_age)
    return _output["bluetooth"]


# --- Volume, for the click wheel on the Now Playing screen ------------------
VOLUME_STEP = 5
VOLUME_MAX = 100  # no digital boost above 100%: it distorts
_vol = {"sink": None, "pct": None, "shown_until": 0.0}
_vol_q = queue.Queue()


def _default_sink():
    info = subprocess.run(["pactl", "info"], capture_output=True, text=True, env=_PULSE_ENV, timeout=3).stdout
    m = re.search(r"Default Sink: (\S+)", info)
    return m.group(1) if m else None


# The speaker has its own amplifier volume (Bluetooth "absolute volume", AVRCP),
# separate from the level of the audio sent to it. PulseAudio 14 never sets it, so
# it can sit low while the wheel only changed the digital level. When BlueZ offers
# it (MediaTransport1.Volume, 0-127), the wheel sets the speaker's own volume and the
# audio goes out at full level (100%, never boosted).
def _transport(sink):
    """D-Bus path of the speaker's audio transport for a bluez sink, or None."""
    m = re.match(r"bluez_sink\.([0-9A-F_]{17})\.", sink or "")
    if not m:
        return None
    dev = "/org/bluez/hci0/dev_" + m.group(1) + "/"
    out = subprocess.run(["busctl", "--list", "tree", "org.bluez"], capture_output=True, text=True, timeout=3).stdout
    for line in out.split():
        if line.startswith(dev) and re.match(r"fd\d+$", line[len(dev):]):
            return line
    return None


def _transport_volume(path):
    out = subprocess.run(["busctl", "get-property", "org.bluez", path, "org.bluez.MediaTransport1", "Volume"],
                         capture_output=True, text=True, timeout=3).stdout.split()
    return int(out[1]) if len(out) == 2 and out[1].isdigit() else None


def _set_transport_volume(path, value):
    subprocess.run(["busctl", "set-property", "org.bluez", path, "org.bluez.MediaTransport1", "Volume", "q",
                    str(max(0, min(127, int(value))))], timeout=3)


def _read_volume(sink):
    """Wheel percent: the speaker's own volume, else the digital level."""
    path = _transport(sink)
    tv = _transport_volume(path) if path else None
    if tv is None:
        return min(VOLUME_MAX, _sink_volume(sink))
    return round(tv * 100 / 127)


def _apply_volume(sink, pct):
    path = _transport(sink)
    pct = min(pct, VOLUME_MAX)
    if path and _transport_volume(path) is not None:
        _set_transport_volume(path, round(pct * 127 / 100))
        digital = 100
    else:
        digital = pct
    subprocess.run(["pactl", "set-sink-volume", sink, "%d%%" % digital], env=_PULSE_ENV, timeout=3)


def _sink_volume(sink):
    out = subprocess.run(["pactl", "list", "sinks"], capture_output=True, text=True, env=_PULSE_ENV, timeout=3).stdout
    block = out.split("Name: " + sink, 1)
    if len(block) < 2:
        return 100
    m = re.search(r"^\s+Volume:.*?(\d+)%", block[1], re.M)
    return int(m.group(1)) if m else 100


def _volume_worker():
    while True:
        step = _vol_q.get()
        while True:  # merge fast wheel ticks into one change
            try:
                step += _vol_q.get_nowait()
            except queue.Empty:
                break
        try:
            sink = _default_sink()
            if not sink:
                continue
            if sink != _vol["sink"] or _vol["pct"] is None:
                _vol.update(sink=sink, pct=_read_volume(sink))
            pct = max(0, min(VOLUME_MAX, _vol["pct"] + step))
            _apply_volume(sink, pct)
            _vol["pct"] = pct
        except Exception as e:
            print(f"volume change failed: {e}")


threading.Thread(target=_volume_worker, daemon=True).start()


def change_volume(steps):
    """Raise (positive) or lower (negative) the speaker volume by `steps` wheel ticks."""
    _vol["shown_until"] = time.time() + 2.5
    _vol_q.put(steps * VOLUME_STEP)


def volume_percent(max_age=5):
    """Current output volume in percent, or None until first read. Never blocks:
    returns the last known value and re-reads it in the background."""
    recently_changed = time.time() < _vol["shown_until"]
    if not recently_changed and not _vol.get("busy") and time.time() - _vol.get("checked", 0) > max_age:
        _vol["busy"] = True

        def work():
            try:
                sink = _default_sink()
                if sink and time.time() >= _vol["shown_until"]:   # don't undo a wheel change
                    _vol.update(sink=sink, pct=_read_volume(sink))
            except Exception as e:
                print(f"volume read failed: {e}")
            finally:
                _vol["checked"] = time.time()
                _vol["busy"] = False

        threading.Thread(target=work, daemon=True).start()
    return _vol["pct"]


def volume_message():
    """ "Volume 85%" for a moment after the wheel moves, else ""."""
    if time.time() < _vol["shown_until"] and _vol["pct"] is not None:
        return "Volume %d%%" % _vol["pct"]
    return ""


if __name__ == "__main__":
    import sys
    if "--reconnect-last" in sys.argv:
        sys.exit(0 if reconnect_last() else 1)
    for name, mac, st in scan(8):
        print(f"{name:30} {mac} {st}")
