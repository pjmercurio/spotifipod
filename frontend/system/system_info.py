"""System stats for Settings > System: CPU, temperature, memory, storage,
power, battery (if a sensor exists), Wi-Fi, uptime and music library size.
Everything comes from /proc, /sys and vcgencmd; nothing here is slow."""
import glob
import os
import shutil
import subprocess
import time

_last_cpu = None


def _cpu_percent():
    """CPU busy % since the previous call (first call: since boot)."""
    global _last_cpu
    with open("/proc/stat") as f:
        parts = [int(x) for x in f.readline().split()[1:]]
    idle, total = parts[3] + parts[4], sum(parts)
    prev = _last_cpu or (0, 0)
    _last_cpu = (idle, total)
    d_total = total - prev[1]
    return 0.0 if d_total <= 0 else 100.0 * (1 - (idle - prev[0]) / d_total)


def _read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def _meminfo():
    info = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":", 1)
            info[k] = int(v.split()[0]) // 1024   # MB
    return info


def _vcgencmd(*args):
    try:
        return subprocess.run(["vcgencmd"] + list(args), capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _power():
    """Under-voltage flags from the firmware: the battery/cable health check."""
    out = _vcgencmd("get_throttled")
    try:
        flags = int(out.split("=")[1], 16)
    except (IndexError, ValueError):
        return "Unknown", False
    if flags & 0x1:
        return "Low voltage now!", True
    if flags & 0x10000:
        return "Low voltage earlier", True
    return "OK", False


def _battery():
    """Percent from a battery driver if one exists (e.g. a UPS HAT), else None."""
    for d in glob.glob("/sys/class/power_supply/*"):
        if _read(os.path.join(d, "type")) == "Battery":
            cap = _read(os.path.join(d, "capacity"))
            if cap and cap.isdigit():
                return int(cap), _read(os.path.join(d, "status"), "")
    return None


def _wifi():
    ssid, ip = None, None
    try:
        out = subprocess.run(["/sbin/wpa_cli", "-i", "wlan0", "status"], capture_output=True, text=True, timeout=2).stdout
        for line in out.splitlines():
            if line.startswith("ssid="):
                ssid = line[5:]
            elif line.startswith("ip_address="):
                ip = line[11:]
    except (OSError, subprocess.SubprocessError):
        pass
    signal = None
    for line in (_read("/proc/net/wireless", "") or "").splitlines()[2:]:
        if line.strip().startswith("wlan0:"):
            try:
                signal = int(float(line.split()[3]))
            except (IndexError, ValueError):
                pass
    return ssid, ip, signal


def _signal_word(dbm):
    if dbm is None:
        return ""
    return "Great" if dbm >= -55 else "Good" if dbm >= -67 else "Fair" if dbm >= -75 else "Weak"


def _duration(seconds):
    m = int(seconds // 60)
    d, h, m = m // 1440, (m // 60) % 24, m % 60
    return "%dd %dh" % (d, h) if d else "%dh %dm" % (h, m) if h else "%dm" % m


def stats():
    """List of rows: {label, value, fraction (0-1 or None), warn}."""
    rows = []
    temp = _read("/sys/class/thermal/thermal_zone0/temp")
    temp_c = int(temp) / 1000 if temp and temp.lstrip("-").isdigit() else None
    cpu = _cpu_percent()
    clock = _vcgencmd("measure_clock", "arm")
    mhz = int(clock.split("=")[1]) // 1_000_000 if "=" in clock else None
    cpu_value = "%d%%" % round(cpu)
    if temp_c is not None:
        cpu_value += "  %d\N{DEGREE SIGN}C" % round(temp_c)
    if mhz:
        cpu_value += "  %d MHz" % mhz
    rows.append({"label": "CPU", "value": cpu_value, "fraction": cpu / 100, "warn": bool(temp_c and temp_c >= 75)})

    mem = _meminfo()
    used = mem["MemTotal"] - mem["MemAvailable"]
    rows.append({"label": "Memory", "value": "%d / %d MB" % (used, mem["MemTotal"]),
                 "fraction": used / mem["MemTotal"], "warn": mem["MemAvailable"] < 60})

    disk = shutil.disk_usage("/")
    gb = 1024 ** 3
    rows.append({"label": "Storage", "value": "%.1f / %.0f GB" % (disk.used / gb, disk.total / gb),
                 "fraction": disk.used / disk.total, "warn": disk.free < 1 * gb})

    power, power_warn = _power()
    battery = _battery()
    if battery:
        pct, status = battery
        rows.append({"label": "Battery", "value": "%d%%  %s" % (pct, status), "fraction": pct / 100,
                     "warn": pct <= 15 or power_warn})
    else:
        rows.append({"label": "Power", "value": power + "  (no battery sensor)" if not power_warn else power,
                     "fraction": None, "warn": power_warn})

    ssid, ip, signal = _wifi()
    if ssid:
        wifi = "%s  %s" % (ssid, _signal_word(signal))
        frac = None if signal is None else max(0.0, min(1.0, (signal + 90) / 60))
    else:
        wifi, frac = "Not connected", None
    rows.append({"label": "Wi-Fi", "value": wifi, "fraction": frac, "warn": not ssid})

    uptime = float((_read("/proc/uptime", "0") or "0").split()[0])
    try:
        from playback import local_music
        songs = sum(len(a.tracks) for a in local_music.artists())
        extra = "  %d songs" % songs
    except Exception:
        extra = ""
    rows.append({"label": "Up", "value": _duration(uptime) + ("  " + ip if ip else "") + extra,
                 "fraction": None, "warn": False})
    return rows


if __name__ == "__main__":
    _cpu_percent()
    time.sleep(0.5)
    for r in stats():
        print("%-8s %-40s %s" % (r["label"], r["value"], "" if r["fraction"] is None else "%.0f%%" % (100 * r["fraction"])))
