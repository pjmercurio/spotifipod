"""Tides and surf for the Weather app's second and third pages.

Tides: NOAA CO-OPS predictions (US coasts, no account) from the station nearest
the iPod's location, or features.TIDE_STATION if set.
Surf: Open-Meteo Marine (waves, swell, water temperature) + Open-Meteo wind for
the tide station's spot, or features.SURF_SPOT = (lat, lon, "Name") if set.

Both refresh in the background (tides every 3 h, surf every hour) and are cached in
~/.cache/spotifypod so the pages still work offline. Nothing here ever blocks.
"""
import datetime
import json
import math
import os
import threading
import time
import urllib.parse
import urllib.request

import features
from system import storage
from apps import weather

CACHE = os.path.expanduser("~/.cache/spotifypod")
STATION_FILE = os.path.join(CACHE, "tide_station.json")
TIDES_FILE = os.path.join(CACHE, "tides.json")
SURF_FILE = os.path.join(CACHE, "surf.json")
TIDES_MAX_AGE = 3 * 3600
SURF_MAX_AGE = 3600
UA = {"User-Agent": "ipod-weather/1.0"}
NOAA = "https://api.tidesandcurrents.noaa.gov"

_lock = threading.Lock()
_state = {"tides": None, "surf": None, "tides_busy": False, "surf_busy": False,
          "tides_error": "", "surf_error": "", "tides_try": 0, "surf_try": 0}
version = 0


def _bump():
    global version
    version += 1


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _km(lat1, lon1, lat2, lon2):
    p = math.radians
    a = (math.sin(p(lat1)) * math.sin(p(lat2)) +
         math.cos(p(lat1)) * math.cos(p(lat2)) * math.cos(p(lon2 - lon1)))
    return 6371 * math.acos(max(-1.0, min(1.0, a)))


def _imperial(loc):
    return (loc or {}).get("country") in weather.FAHRENHEIT_COUNTRIES


def _location():
    weather.current()                      # starts the location lookup if needed
    return weather._state.get("location")


def _tz(loc):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo((loc or {}).get("timezone") or "UTC")
    except Exception:
        return None


def _local_now(loc):
    tz = _tz(loc)
    return datetime.datetime.now(tz).replace(tzinfo=None) if tz else datetime.datetime.now()


# --- tide station -------------------------------------------------------------------
def _station(loc):
    """Nearest NOAA tide station (looked up once per location, then remembered)."""
    override = getattr(features, "TIDE_STATION", None)
    key = override or "%.2f,%.2f" % (loc["lat"], loc["lon"])
    saved = _load(STATION_FILE)
    if saved and saved.get("key") == key:
        return saved
    if override:
        d = _get(NOAA + "/mdapi/prod/webapi/stations/%s.json" % override)["stations"][0]
        st = {"id": d["id"], "name": d["name"], "lat": d["lat"], "lon": d["lng"]}
    else:
        stations = _get(NOAA + "/mdapi/prod/webapi/stations.json?type=tidepredictions", 60)["stations"]
        best = min(stations, key=lambda s: _km(loc["lat"], loc["lon"], s["lat"], s["lng"]))
        km = _km(loc["lat"], loc["lon"], best["lat"], best["lng"])
        if km > 150:
            raise RuntimeError("No tide station nearby")
        st = {"id": best["id"], "name": best["name"], "lat": best["lat"], "lon": best["lng"]}
    st["key"] = key
    storage.write_json(STATION_FILE, st)
    return st


def _nice_name(name):
    """'SAN DIEGO (Broadway)' -> 'San Diego (Broadway)'; keeps 2-letter codes like CA."""
    return " ".join(w.capitalize() if w.isupper() and len(w.strip("(),.")) > 2 else w for w in name.split())


# --- tides --------------------------------------------------------------------------
def _fetch_tides():
    loc = _location()
    if not loc:
        raise RuntimeError("Finding your location...")
    st = _station(loc)
    imperial = _imperial(loc)
    today = _local_now(loc).strftime("%Y%m%d")
    common = ("product=predictions&application=ipod&datum=MLLW&time_zone=lst_ldt&format=json"
              "&units=%s&station=%s&begin_date=%s&range=48" % ("english" if imperial else "metric", st["id"], today))
    curve = _get(NOAA + "/api/prod/datagetter?interval=15&" + common)
    hilo = _get(NOAA + "/api/prod/datagetter?interval=hilo&" + common)
    if "predictions" not in curve:
        raise RuntimeError((curve.get("error") or {}).get("message", "No tide data"))
    data = {"station": _nice_name(st["name"]), "station_id": st["id"], "day": today,
            "unit": "ft" if imperial else "m", "fetched": time.time(),
            "curve": [[p["t"], float(p["v"])] for p in curve["predictions"]],
            "hilo": [[p["t"], float(p["v"]), p["type"]] for p in hilo.get("predictions", [])]}
    storage.write_json(TIDES_FILE, data)
    return data


def _minutes(t, day0):
    """'2026-12-12 09:56' -> minutes since day0's midnight."""
    dt = datetime.datetime.strptime(t, "%Y-%m-%d %H:%M")
    return (dt - day0).total_seconds() / 60


def clock(dt):
    h = dt.hour % 12 or 12
    return "%d:%02d %s" % (h, dt.minute, "AM" if dt.hour < 12 else "PM")


def tides():
    """Today's tide curve and events for drawing (never blocks)."""
    _maybe_refresh("tides", TIDES_FILE, TIDES_MAX_AGE, _fetch_tides)
    data, error = _state["tides"], _state["tides_error"]
    loc = weather._state.get("location")
    if not data:
        return {"error": error or "Loading tides..."}
    now = _local_now(loc)
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if data["day"] != day0.strftime("%Y%m%d"):
        _state["tides_try"] = 0              # new day: fetch again soon
    pts = [(_minutes(t, day0), v) for t, v in data["curve"]]
    today = [(m, v) for m, v in pts if 0 <= m <= 1440]
    if len(today) < 10:
        return {"error": error or "Loading tides..."}
    now_m = (now - day0).total_seconds() / 60
    after = next((k for k, (m, _) in enumerate(pts) if m >= now_m), len(pts) - 1)
    (m0, v0), (m1, v1) = pts[max(0, after - 1)], pts[after]
    now_h = v0 + (v1 - v0) * ((now_m - m0) / (m1 - m0) if m1 > m0 else 0)
    events = []
    for t, v, kind in data["hilo"]:
        m = _minutes(t, day0)
        events.append({"m": m, "h": v, "kind": kind,
                       "time": clock(datetime.datetime.strptime(t, "%Y-%m-%d %H:%M"))})
    upcoming = next((e for e in events if e["m"] > now_m), None)
    return {"station": _nice_name(data["station"]), "unit": data["unit"], "curve": today, "now_m": now_m,
            "now_h": now_h, "rising": v1 >= v0, "events": [e for e in events if 0 <= e["m"] <= 1440],
            "next": upcoming, "stale": error and "offline" or ""}


# --- surf --------------------------------------------------------------------------
COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def compass(deg):
    return COMPASS[int((deg % 360) / 22.5 + 0.5) % 16] if deg is not None else ""


def _spot(loc):
    spot = getattr(features, "SURF_SPOT", None)
    if spot:
        return spot[0], spot[1], spot[2]
    st = _station(loc)       # the forecast snaps to the nearest open-ocean point
    return st["lat"], st["lon"], loc.get("city") or _nice_name(st["name"])


def _fetch_surf():
    loc = _location()
    if not loc:
        raise RuntimeError("Finding your location...")
    lat, lon, name = _spot(loc)
    imperial = _imperial(loc)
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 5,
        "length_unit": "imperial" if imperial else "metric",
        "hourly": "wave_height,wave_period,wave_direction,swell_wave_height,swell_wave_period,"
                  "swell_wave_direction,sea_surface_temperature"})
    m = _get("https://marine-api.open-meteo.com/v1/marine?" + q)
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 5,
        "wind_speed_unit": "mph" if imperial else "kmh",
        "hourly": "wind_speed_10m,wind_direction_10m,wind_gusts_10m"})
    w = _get("https://api.open-meteo.com/v1/forecast?" + q)
    h = dict(m["hourly"])
    for k in ("wind_speed_10m", "wind_direction_10m", "wind_gusts_10m"):
        h[k] = w["hourly"][k]
    if not any(v is not None for v in h["wave_height"]):
        raise RuntimeError("No surf forecast for this spot")
    data = {"spot": name, "imperial": imperial, "fetched": time.time(), "hourly": h}
    storage.write_json(SURF_FILE, data)
    return data


def surf():
    """Conditions now plus a 5-day outlook (never blocks)."""
    _maybe_refresh("surf", SURF_FILE, SURF_MAX_AGE, _fetch_surf)
    data, error = _state["surf"], _state["surf_error"]
    if not data:
        return {"error": error or "Loading surf..."}
    h = data["hourly"]
    times = h["time"]
    loc = weather._state.get("location")
    now_key = _local_now(loc).strftime("%Y-%m-%dT%H:00")
    i = times.index(now_key) if now_key in times else 0

    def at(k, j=i):
        v = h[k][j] if j < len(h[k]) else None
        return v

    imperial = data["imperial"]
    water = at("sea_surface_temperature")
    if water is not None and imperial:
        water = water * 9 / 5 + 32
    now = {"wave": at("wave_height"), "period": at("wave_period"), "dir": compass(at("wave_direction")),
           "swell": at("swell_wave_height"), "swell_period": at("swell_wave_period"),
           "swell_deg": at("swell_wave_direction"), "swell_dir": compass(at("swell_wave_direction")),
           "wind": at("wind_speed_10m"), "wind_dir": compass(at("wind_direction_10m")),
           "wind_deg": at("wind_direction_10m"), "gust": at("wind_gusts_10m"), "water": water}
    days = []
    for d in sorted({t[:10] for t in times}):
        idx = [j for j, t in enumerate(times) if t.startswith(d) and 6 <= int(t[11:13]) <= 18]
        waves = [h["wave_height"][j] for j in idx if h["wave_height"][j] is not None]
        periods = [h["swell_wave_period"][j] for j in idx if h["swell_wave_period"][j] is not None]
        winds = [h["wind_speed_10m"][j] for j in idx if h["wind_speed_10m"][j] is not None]
        if not waves:
            continue
        day = datetime.datetime.strptime(d, "%Y-%m-%d")
        days.append({"label": "Today" if d == now_key[:10] else day.strftime("%a"),
                     "wave_min": min(waves), "wave_max": max(waves),
                     "period": sum(periods) / len(periods) if periods else None,
                     "wind": sum(winds) / len(winds) if winds else None})
    return {"spot": _nice_name(data["spot"]), "unit": "ft" if imperial else "m", "wind_unit": "mph" if imperial else "km/h",
            "temp_unit": "F" if imperial else "C", "now": now, "days": days[:5],
            "stale": error and "offline" or ""}


# --- background refresh --------------------------------------------------------------
def _maybe_refresh(kind, path, max_age, fetch):
    with _lock:
        if _state[kind] is None:
            _state[kind] = _load(path)
        data = _state[kind]
        fresh = data and time.time() - data.get("fetched", 0) < max_age
        if fresh or _state[kind + "_busy"] or time.time() - _state[kind + "_try"] < 60:
            return
        _state[kind + "_busy"] = True
        _state[kind + "_try"] = time.time()

    def go():
        try:
            _state[kind] = fetch()
            _state[kind + "_error"] = ""
        except Exception as e:
            print("%s refresh failed: %s: %s" % (kind, type(e).__name__, e))
            msg = str(e) if isinstance(e, RuntimeError) else "No %s data right now" % kind
            _state[kind + "_error"] = msg
        finally:
            _state[kind + "_busy"] = False
            _bump()
    threading.Thread(target=go, daemon=True).start()


if __name__ == "__main__":
    weather._refresh()
    for _ in range(90):
        t, s = tides(), surf()
        if not _state["tides_busy"] and not _state["surf_busy"] and "error" not in t and "error" not in s:
            break
        time.sleep(1)
    t, s = tides(), surf()
    print("TIDES", {k: t[k] for k in t if k not in ("curve",)})
    print("SURF", s)
