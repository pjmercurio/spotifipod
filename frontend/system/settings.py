"""User settings for the iPod app, saved in ~/.config/spotifypod/settings.json.

theme:            "spotify" | "ipod" | "glass"
homepage_hidden:  labels of main-menu items the user unticked in Settings > Homepage
"""
import json
import os
import threading

from system import storage

PATH = os.path.expanduser("~/.config/spotifypod/settings.json")
THEMES = [("spotify", "Spotify"), ("ipod", "iPod"), ("glass", "Glass")]
DEFAULTS = {"theme": "spotify", "homepage_hidden": []}

_lock = threading.Lock()
_data = None


def _load():
    global _data
    if _data is None:
        data = dict(DEFAULTS)
        try:
            with open(PATH) as f:
                data.update(json.load(f))
        except (OSError, ValueError):
            pass
        _data = data
    return _data


def _save():
    storage.write_json(PATH, _data, indent=2)   # on the SD card before returning


def get(key):
    with _lock:
        return _load().get(key, DEFAULTS.get(key))


def set(key, value):
    with _lock:
        _load()[key] = value
        _save()


def theme():
    t = get("theme")
    return t if t in dict(THEMES) else "spotify"


def is_hidden(label):
    return label in get("homepage_hidden")


def toggle_hidden(label):
    with _lock:
        hidden = list(_load().get("homepage_hidden", []))
        if label in hidden:
            hidden.remove(label)
        else:
            hidden.append(label)
        _data["homepage_hidden"] = hidden
        _save()
