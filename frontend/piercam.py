"""Pier Cam photos from the archive on the Pi 4 (backend/piercam in this repo).

The Pi 4 takes one photo of the Scripps Pier underwater cam every daylight hour.
This fetches the list of recent photos and downloads them (854 px wide) into a
local cache, in a background thread, so the UI never waits on the network.

The API key lives in ~/.config/spotifypod/piercam_key (not in git).
"""
import datetime as dt
import json
import os
import threading
import urllib.request

import features

API = getattr(features, "PIERCAM_API", "https://piercam.paulmercur.io")
COUNT = getattr(features, "PIERCAM_COUNT", 48)       # how many recent photos to offer
KEY_FILE = os.path.expanduser("~/.config/spotifypod/piercam_key")
CACHE = os.path.expanduser("~/.cache/spotifypod/piercam")
WIDTH = 854         # fills the 480 px tall screen (16:9), cropped at the sides

photos = []          # newest first: {"name", "time", "url"}; grows as older pages load
more = False         # the archive has photos older than the last one in `photos`
error = ""
loading = False      # fetching the first page (newest photos)
loading_more = False # fetching an older page
version = 0          # bumps whenever photos or images change, so pages redraw
_lock = threading.Lock()
_queue = []          # names of images still to download, most wanted first
_downloading = False


def _key():
    try:
        with open(KEY_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def _get(path):
    req = urllib.request.Request(API + path, headers={"X-Piercam-Key": _key(), "User-Agent": "spotifypod"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def image_path(name):
    return os.path.join(CACHE, "%s-%d.jpg" % (name, WIDTH))


def has_image(name):
    return os.path.exists(image_path(name))


def _bump():
    global version
    version += 1


# --- images: one background downloader works through a queue ------------------
def want_images(names, first=False):
    """Queue images to download (at the front if `first`), skipping cached ones."""
    global _downloading
    names = [n for n in names if not has_image(n)]
    with _lock:
        for n in names:
            if n in _queue:
                _queue.remove(n)
        _queue[:0] = names if first else []
        if not first:
            _queue.extend(names)
        if _downloading or not _queue:
            return
        _downloading = True
    threading.Thread(target=_download_all, daemon=True).start()


def _download_all():
    global _downloading
    os.makedirs(CACHE, exist_ok=True)
    while True:
        with _lock:
            if not _queue:
                _downloading = False
                return
            name = _queue.pop(0)
        if has_image(name):
            continue
        try:
            jpg = _get("/image/%s/%s.jpg?w=%d" % (name[:7], name, WIDTH))
            tmp = image_path(name) + ".part"
            with open(tmp, "wb") as f:
                f.write(jpg)
            os.replace(tmp, image_path(name))
            _bump()
        except Exception as e:
            print("Pier Cam image %s: %s" % (name, e))


# --- the photo list -------------------------------------------------------------
def refresh():
    """Start over with the newest page of photos, then download their images."""
    global loading
    with _lock:
        if loading:
            return
        loading = True
    threading.Thread(target=_refresh, daemon=True).start()


def _refresh():
    global photos, more, error, loading
    try:
        if not _key():
            error = "No Pier Cam key on this iPod"
            return
        data = json.loads(_get("/latest?count=%d" % COUNT))
        photos = data.get("images", [])
        more = bool(data.get("more"))
        error = "" if photos else "No photos yet"
        _bump()
        names = [p["name"] for p in photos]
        # forget cached photos that are no longer on the list
        os.makedirs(CACHE, exist_ok=True)
        keep = set(os.path.basename(image_path(n)) for n in names)
        for f in os.listdir(CACHE):
            if f.endswith(".jpg") and f not in keep:
                os.remove(os.path.join(CACHE, f))
        want_images(names)
    except Exception as e:
        print("Pier Cam:", e)
        error = "Can't reach the Pier Cam archive" if not photos else ""
    finally:
        loading = False
        _bump()


def load_more():
    """Fetch the next page of older photos in the background (if there is one)."""
    global loading_more
    with _lock:
        if loading or loading_more or not more or not photos:
            return
        loading_more = True
    threading.Thread(target=_load_more, args=(photos[-1]["name"],), daemon=True).start()


def _load_more(before):
    global photos, more, loading_more
    try:
        data = json.loads(_get("/latest?count=%d&before=%s" % (COUNT, before)))
        page = data.get("images", [])
        if photos and photos[-1]["name"] == before:      # still the same list (no refresh meanwhile)
            photos = photos + page
            more = bool(data.get("more")) and bool(page)
            _bump()
            want_images([p["name"] for p in page])
    except Exception as e:
        print("Pier Cam older photos:", e)
    finally:
        loading_more = False
        _bump()


def label(photo, now=None):
    """'Today, 2 PM' / 'Yesterday, 9 AM' / 'Thu Dec 11, 3 PM'."""
    t = dt.datetime.strptime(photo["time"], "%Y-%m-%dT%H:%M")     # pier (Pacific) time
    if now is None:
        try:
            from zoneinfo import ZoneInfo
            now = dt.datetime.now(ZoneInfo("America/Los_Angeles")).replace(tzinfo=None)
        except Exception:
            now = dt.datetime.now()
    hour = t.strftime("%I %p").lstrip("0")
    days = (now.date() - t.date()).days
    if days == 0:
        return "Today, " + hour
    if days == 1:
        return "Yesterday, " + hour
    return t.strftime("%a %b ") + str(t.day) + ", " + hour
