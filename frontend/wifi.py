"""Wi-Fi scanning and joining for the iPod, through wpa_supplicant (wpa_cli).

The pi user is in the netdev group, so no sudo is needed.
"""
import os
import subprocess
import threading
import time

WPA = ["/sbin/wpa_cli", "-i", "wlan0"]


def _cli(*args, timeout=10):
    out = subprocess.run(WPA + [str(a) for a in args], capture_output=True, text=True, timeout=timeout)
    return out.stdout.strip()


def status():
    d = {}
    for line in _cli("status").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            d[k] = v
    return d


def current_ssid():
    s = status()
    return s.get("ssid") if s.get("wpa_state") == "COMPLETED" else None


_link = {"up": False, "checked": 0.0, "busy": False}


def _refresh_link():
    try:
        _link["up"] = current_ssid() is not None
    except Exception:
        _link["up"] = False
    finally:
        _link["checked"] = time.time()
        _link["busy"] = False


def is_connected(max_age=5):
    """True while joined to a Wi-Fi network (for the top-bar icon). Never blocks:
    returns the last known state and re-checks in the background."""
    if not _link["busy"] and time.time() - _link["checked"] > max_age:
        _link["busy"] = True
        threading.Thread(target=_refresh_link, daemon=True).start()
    return _link["up"]


def _decode_ssid(raw):
    # wpa_cli prints non-ASCII bytes as \xNN escapes
    try:
        return raw.encode("latin-1").decode("unicode_escape").encode("latin-1").decode("utf-8")
    except Exception:
        return raw


def saved_networks():
    """{ssid: network id} of networks saved in wpa_supplicant.conf."""
    nets = {}
    for line in _cli("list_networks").splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) >= 2:
            nets[_decode_ssid(parts[1])] = parts[0]
    return nets


def scan(wait_s=4):
    """Networks in range, strongest first: [{ssid, secure, signal, saved, connected}]."""
    _cli("scan")
    time.sleep(wait_s)
    best = {}
    for line in _cli("scan_results").splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        _, _, signal, flags, raw = parts[:5]
        ssid = _decode_ssid(raw)
        if not ssid or "\\x00" in raw:
            continue  # hidden network
        signal = int(signal)
        if ssid not in best or signal > best[ssid]["signal"]:
            best[ssid] = {"ssid": ssid, "signal": signal,
                          "secure": any(k in flags for k in ("WPA", "WEP", "SAE"))}
    saved, here = saved_networks(), current_ssid()
    nets = sorted(best.values(), key=lambda n: (n["ssid"] != here, -n["signal"]))
    for n in nets:
        n["saved"] = n["ssid"] in saved
        n["connected"] = n["ssid"] == here
    return nets


def _wait_connected(ssid, report, timeout_s=30):
    end = time.time() + timeout_s
    shown = None
    while time.time() < end:
        s = status()
        state = s.get("wpa_state", "")
        if state == "COMPLETED" and s.get("ssid") == ssid:
            if s.get("ip_address"):
                return True
            msg = "Getting address..."
        elif state in ("4WAY_HANDSHAKE", "GROUP_HANDSHAKE"):
            msg = "Checking password..."
        else:
            msg = "Joining..."
        if msg != shown:
            report(msg)
            shown = msg
        time.sleep(1)
    return False


def connect(ssid, password=None, secure=True, report=print):
    """Join ssid. With no password, uses the saved one. Returns True on success.
    On failure the previous network is restored."""
    saved = saved_networks()
    previous = current_ssid()
    new_id = None
    if ssid in saved:
        net_id = saved[ssid]
    else:
        if secure and not password:
            report("Password needed")
            return False
        net_id = new_id = _cli("add_network")
        _cli("set_network", net_id, "ssid", ssid.encode("utf-8").hex())
        _cli("set_network", net_id, "priority", "10")  # above the phone hotspot (1)
    if password:
        if not 8 <= len(password) <= 63:
            report("Password must be 8-63 chars")
            if new_id:
                _cli("remove_network", new_id)
            return False
        _cli("set_network", net_id, "psk", '"%s"' % password)
    elif not secure and new_id:
        _cli("set_network", net_id, "key_mgmt", "NONE")

    report("Joining %s..." % ssid)
    _cli("select_network", net_id)  # disables the others while we try
    ok = _wait_connected(ssid, report)
    if ok:
        _cli("enable_network", "all")
        _cli("save_config")
        os.sync()   # wpa_supplicant doesn't fsync; make the new network survive a power cut
        report("Connected!")
        return True

    # Failed: undo and go back to what worked before.
    if new_id:
        _cli("remove_network", new_id)
    _cli("enable_network", "all")
    if previous and previous in saved:
        _cli("select_network", saved[previous])
        _cli("enable_network", "all")
    _cli("reassociate")
    report("Couldn't join. Wrong password?" if secure else "Couldn't join.")
    return False


if __name__ == "__main__":
    for n in scan():
        print(n)
