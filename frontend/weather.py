"""Current weather for the iPod's location (found from its public IP address).

Location: ipapi.co (cached for a day). Weather: Open-Meteo (no account needed).
"""
import json
import threading
import time
import urllib.parse
import urllib.request

USER_AGENT = "spotifypod-weather/1.0"
WEATHER_MAX_AGE = 10 * 60      # refresh weather every 10 minutes
LOCATION_MAX_AGE = 24 * 3600   # look up the location once a day

_state = {"location": None, "location_time": 0, "weather": None, "weather_time": 0,
          "error": "", "busy": False}
_lock = threading.Lock()

# WMO weather codes -> (description, kind). kind picks the icon and colors.
CODES = {
    0: ("Clear", "clear"), 1: ("Mostly Clear", "clear"), 2: ("Partly Cloudy", "partly"),
    3: ("Overcast", "cloudy"), 45: ("Fog", "fog"), 48: ("Icy Fog", "fog"),
    51: ("Light Drizzle", "rain"), 53: ("Drizzle", "rain"), 55: ("Heavy Drizzle", "rain"),
    56: ("Freezing Drizzle", "rain"), 57: ("Freezing Drizzle", "rain"),
    61: ("Light Rain", "rain"), 63: ("Rain", "rain"), 65: ("Heavy Rain", "rain"),
    66: ("Freezing Rain", "rain"), 67: ("Freezing Rain", "rain"),
    71: ("Light Snow", "snow"), 73: ("Snow", "snow"), 75: ("Heavy Snow", "snow"),
    77: ("Snow Grains", "snow"), 80: ("Showers", "rain"), 81: ("Showers", "rain"),
    82: ("Heavy Showers", "rain"), 85: ("Snow Showers", "snow"), 86: ("Snow Showers", "snow"),
    95: ("Thunderstorm", "storm"), 96: ("Thunderstorm", "storm"), 99: ("Thunderstorm", "storm"),
}
FAHRENHEIT_COUNTRIES = {"US", "LR", "MM", "BS", "BZ", "KY", "PW", "FM", "MH"}


def _get_json(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _locate():
    d = _get_json("https://ipapi.co/json/")
    if d.get("error") or d.get("latitude") is None:
        raise RuntimeError(d.get("reason") or "location lookup failed")
    return {"lat": d["latitude"], "lon": d["longitude"], "city": d.get("city") or "",
            "region": d.get("region_code") or d.get("region") or "",
            "country": d.get("country_code") or "", "timezone": d.get("timezone") or "auto"}


def _fetch_weather(loc):
    fahrenheit = loc["country"] in FAHRENHEIT_COUNTRIES
    q = urllib.parse.urlencode({
        "latitude": loc["lat"], "longitude": loc["lon"], "timezone": loc["timezone"] or "auto",
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,"
                   "wind_speed_10m,is_day",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                 "weather_code,wind_speed_10m_max",
        "forecast_days": 7,
        "temperature_unit": "fahrenheit" if fahrenheit else "celsius",
        "wind_speed_unit": "mph" if fahrenheit else "kmh",
    })
    d = _get_json("https://api.open-meteo.com/v1/forecast?" + q)
    cur, day = d["current"], d["daily"]
    desc, kind = CODES.get(cur["weather_code"], ("Unknown", "cloudy"))
    return {
        "temp": round(cur["temperature_2m"]),
        "feels": round(cur["apparent_temperature"]),
        "humidity": round(cur["relative_humidity_2m"]),
        "wind": round(cur["wind_speed_10m"]),
        "wind_unit": "mph" if fahrenheit else "km/h",
        "unit": "F" if fahrenheit else "C",
        "high": round(day["temperature_2m_max"][0]),
        "low": round(day["temperature_2m_min"][0]),
        "rain_chance": day.get("precipitation_probability_max", [None])[0],
        "description": desc,
        "kind": kind,
        "is_day": bool(cur.get("is_day", 1)),
        "week": _week(day),
        "updated": time.time(),
    }


def _week(day):
    """Seven days: label, high, low, rain chance, description, icon kind, max wind."""
    import datetime
    out = []
    for i, date in enumerate(day.get("time", [])):
        code = day["weather_code"][i]
        desc, kind = CODES.get(code, ("Unknown", "cloudy"))
        label = "Today" if i == 0 else datetime.date.fromisoformat(date).strftime("%a")
        rain = day.get("precipitation_probability_max", [None] * 7)[i]
        out.append({"label": label, "high": round(day["temperature_2m_max"][i]),
                    "low": round(day["temperature_2m_min"][i]), "rain": rain,
                    "description": desc, "kind": kind,
                    "wind": round(day["wind_speed_10m_max"][i] or 0)})
    return out


def _refresh():
    try:
        now = time.time()
        if not _state["location"] or now - _state["location_time"] > LOCATION_MAX_AGE:
            _state["location"] = _locate()
            _state["location_time"] = now
        _state["weather"] = _fetch_weather(_state["location"])
        _state["weather_time"] = time.time()
        _state["error"] = ""
    except Exception as e:
        print(f"weather refresh failed: {type(e).__name__}: {e}")
        _state["error"] = "No weather right now"
        _state["weather_time"] = time.time() - WEATHER_MAX_AGE + 60  # retry in a minute
    finally:
        _state["busy"] = False


def current():
    """Latest weather + location (never blocks; refreshes in the background).
    Returns dict with keys location, weather (or None), error."""
    with _lock:
        stale = time.time() - _state["weather_time"] > WEATHER_MAX_AGE
        if stale and not _state["busy"]:
            _state["busy"] = True
            threading.Thread(target=_refresh, daemon=True).start()
    return {"location": _state["location"], "weather": _state["weather"],
            "error": _state["error"], "loading": _state["busy"] and not _state["weather"]}


if __name__ == "__main__":
    _refresh()
    print(_state["location"] and {k: _state["location"][k] for k in ("city", "region", "country")})
    print(_state["weather"], _state["error"])
