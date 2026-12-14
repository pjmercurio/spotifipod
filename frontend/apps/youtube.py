"""YouTube: latest videos from your channels, played in YouTube's official embedded player.

Videos come from each channel's public feed (no account or API key needed); set the
channels in features.YOUTUBE_CHANNELS as @handles or channel IDs. Shorts are skipped.

Playback opens the surf browser full-screen on a small page served here at
http://127.0.0.1:8765 (YouTube's player needs a real web page, not a file). The iPod
sends play/pause/seek through /cmd and the page reports progress to /status.
YouTube picks the stream quality itself; on this screen that's 480p.
"""
import email.utils
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import features
from apps import news
from system import storage

CACHE = os.path.expanduser("~/.cache/spotifypod/youtube")
FEED_FILE = os.path.join(CACHE, "feed.json")
IDS_FILE = os.path.join(CACHE, "channel_ids.json")
STALE_AFTER = 15 * 60
MAX_VIDEOS = 40
PORT = 8765
HERE = os.path.dirname(os.path.abspath(__file__))
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}
MIN_FREE_MB = 60

CHANNELS = getattr(features, "YOUTUBE_CHANNELS", [])

_lock = threading.Lock()
_videos = None
_fetched_at = 0
_fetching = False
status = ""
version = 0


def _bump():
    global version
    version += 1
    news._bump()            # thumbnails share news's image cache; redraw either screen


# --- channel feeds ----------------------------------------------------------------
def _get(url, timeout=20):
    import requests
    # a plain browser name: with "armv7l" in it YouTube sends its mobile site instead
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
    r.raise_for_status()
    return r.content


def _channel_id(ch):
    """'@handle' or 'UC...' -> channel ID (handles looked up once, then remembered)."""
    if ch.startswith("UC") and len(ch) == 24:
        return ch
    try:
        with open(IDS_FILE) as f:
            ids = json.load(f)
    except (OSError, ValueError):
        ids = {}
    if ch in ids:
        return ids[ch]
    page = _get("https://www.youtube.com/" + urllib.parse.quote(ch)).decode("utf-8", "replace")
    m = re.search(r'"externalId":"(UC[\w-]{22})"', page) or re.search(r'"channelId":"(UC[\w-]{22})"', page)
    if not m:
        raise RuntimeError("channel not found: " + ch)
    ids[ch] = m.group(1)
    storage.write_json(IDS_FILE, ids)
    return ids[ch]


def _parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    out = []
    for e in root.findall("a:entry", NS):
        link = e.find("a:link", NS)
        href = link.get("href") if link is not None else ""
        if "/shorts/" in href:
            continue                       # vertical shorts don't suit this screen
        vid = e.findtext("yt:videoId", "", NS)
        thumb = e.find("m:group/m:thumbnail", NS)
        published = 0
        try:
            from datetime import datetime
            published = datetime.fromisoformat(e.findtext("a:published", "", NS)).timestamp()
        except ValueError:
            pass
        out.append({"id": vid, "title": e.findtext("a:title", "", NS).strip(),
                    "channel": e.findtext("a:author/a:name", "", NS),
                    "published": published,
                    "thumb": thumb.get("url") if thumb is not None else
                    "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid})
    return out


# --- search (YouTube Data API v3; needs a standard Google API key) ----------------------
KEY_FILE = os.path.expanduser("~/.config/spotifypod/youtube_key")
SEARCH_RESULTS = 15


def has_search_key():
    return os.path.exists(KEY_FILE)


def search(query):
    """Videos matching query, newest-format dicts like the channel feeds. Raises
    RuntimeError with a short message when search can't run."""
    import json as _json
    import urllib.error
    import urllib.request
    try:
        with open(KEY_FILE) as f:
            key = f.read().strip()
    except OSError:
        raise RuntimeError("YouTube search needs a key in ~/.config/spotifypod/youtube_key")
    q = urllib.parse.urlencode({"part": "snippet", "q": query, "type": "video", "maxResults": SEARCH_RESULTS,
                                "videoDuration": "any", "safeSearch": "moderate"})
    req = urllib.request.Request("https://www.googleapis.com/youtube/v3/search?" + q,
                                 headers={"x-goog-api-key": key, "User-Agent": "spotifypod"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = _json.load(r)
    except urllib.error.HTTPError as e:
        print("youtube search HTTP %d: %s" % (e.code, e.read()[:200]))
        raise RuntimeError({400: "YouTube didn't accept the search.", 401: "The YouTube key was refused.",
                            403: "The YouTube key was refused or is over its daily limit."}
                           .get(e.code, "YouTube error %d." % e.code))
    out = []
    for item in data.get("items", []):
        vid = (item.get("id") or {}).get("videoId")
        sn = item.get("snippet") or {}
        if not vid or sn.get("liveBroadcastContent") == "live":
            continue
        published = 0
        try:
            from datetime import datetime
            published = datetime.fromisoformat(sn.get("publishedAt", "").replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
        import html
        out.append({"id": vid, "title": html.unescape(sn.get("title", "")),
                    "channel": html.unescape(sn.get("channelTitle", "")), "published": published,
                    "thumb": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid})

    def thumbs():
        for v in out:
            if news._download(v["thumb"]):
                _bump()
    threading.Thread(target=thumbs, daemon=True).start()
    return out


def videos():
    with _lock:
        _load_cache()
        return list(_videos)


def _load_cache():
    global _videos, _fetched_at
    if _videos is None:
        try:
            with open(FEED_FILE) as f:
                d = json.load(f)
            _videos, _fetched_at = d["videos"], d["fetched_at"]
        except (OSError, ValueError, KeyError):
            _videos, _fetched_at = [], 0


def refresh(force=False):
    global _fetching, status
    with _lock:
        _load_cache()
        if _fetching or (not force and _videos and time.time() - _fetched_at < STALE_AFTER):
            return
        if not CHANNELS:
            status = "Add channels in features.py"
            return
        _fetching = True
        if not _videos:
            status = "Loading videos..."
    threading.Thread(target=_fetch, daemon=True).start()


def _fetch():
    global _videos, _fetched_at, _fetching, status
    try:
        found, failed = [], []
        for ch in CHANNELS:
            try:
                cid = _channel_id(ch)
                found += _parse(_get("https://www.youtube.com/feeds/videos.xml?channel_id=" + cid))
            except Exception as e:
                print("youtube channel %s failed: %s" % (ch, e))
                failed.append(ch)
        if not found:
            raise RuntimeError("no videos")
        found.sort(key=lambda v: v["published"], reverse=True)
        found = found[:MAX_VIDEOS]
        with _lock:
            _videos, _fetched_at = found, time.time()
            status = ""
        os.makedirs(CACHE, exist_ok=True)
        storage.write_json(FEED_FILE, {"videos": found, "fetched_at": _fetched_at})
        _bump()
        for v in found:
            if news._download(v["thumb"]):
                _bump()
    except Exception as e:
        print("youtube fetch failed:", e)
        with _lock:
            status = "Offline - showing saved videos" if _videos else "Couldn't load videos. Check Wi-Fi."
        _bump()
    finally:
        with _lock:
            _fetching = False


# --- local page server --------------------------------------------------------------
_server = None
_cmd = []
_status = {"state": "", "t": 0.0, "d": 0.0, "at": 0}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="text/plain"):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/player":
            with open(os.path.join(os.path.dirname(HERE), "assets", "youtube_player.html"), encoding="utf-8") as f:
                self._send(f.read(), "text/html")
        elif url.path == "/cmd":
            self._send(_cmd.pop(0) if _cmd else "")
        elif url.path == "/status":
            q = urllib.parse.parse_qs(url.query)
            _status.update(state=q.get("state", [""])[0], at=time.time(),
                           t=float(q.get("t", ["0"])[0] or 0), d=float(q.get("d", ["0"])[0] or 0))
            self._send("ok")
        else:
            self.send_response(404)
            self.end_headers()


def _ensure_server():
    global _server
    if _server is None:
        _server = ThreadingHTTPServer(("127.0.0.1", PORT), _Handler)
        threading.Thread(target=_server.serve_forever, daemon=True).start()


# --- playback -------------------------------------------------------------------------
_proc = None
error = ""


def _mem_available_mb():
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return 9999


def play(video):
    """Open the video full-screen. Stops music/podcasts first: one thing plays at a time."""
    global _proc, error
    stop()
    from playback import music_player
    from playback import podcast_player
    podcast_player.stop()
    music_player.stop()
    music_player.stop_all_players()
    _ensure_server()
    _cmd.clear()
    _status.update(state="", t=0.0, d=0.0, at=0)
    error = ""
    env = dict(os.environ, DISPLAY=":0")
    # software decoding: the Pi's hardware decoder crashes with this GPU memory split
    env["GST_PLUGIN_FEATURE_RANK"] = ",".join(
        d + ":NONE" for d in ("v4l2h264dec", "v4l2h265dec", "v4l2mpeg4dec", "v4l2mpeg2dec",
                              "v4l2vp8dec", "v4l2vp9dec", "v4l2jpegdec"))
    url = "http://127.0.0.1:%d/player?%s" % (PORT, urllib.parse.urlencode(
        {"v": video["id"], "title": video.get("title", "")}))
    _proc = subprocess.Popen(["surf", "-F", "-K", "-S", "-b", url], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env=env, start_new_session=True)
    threading.Thread(target=_guard, args=(_proc,), daemon=True).start()


def _guard(proc):
    """Close the video if memory runs low (keeps the iPod from freezing)."""
    global error
    while proc.poll() is None and _proc is proc:
        for name in ("surf", "WebKitWebProces", "WebKitNetworkPr"):
            for pid in subprocess.run(["pgrep", "-x", name], capture_output=True, text=True).stdout.split():
                try:
                    with open("/proc/%s/oom_score_adj" % pid, "w") as f:
                        f.write("1000")
                except OSError:
                    pass
        if _mem_available_mb() < MIN_FREE_MB:
            error = "Not enough memory for video"
            stop()
            return
        if _status["state"] == "0":           # finished: close and go back to the iPod screen
            time.sleep(1.5)
            stop()
            return
        time.sleep(1)


def stop():
    global _proc
    p, _proc = _proc, None
    if p is not None and p.poll() is None:
        try:
            os.killpg(p.pid, 15)
            p.wait(timeout=5)
        except Exception:
            try:
                os.killpg(p.pid, 9)
            except Exception:
                pass
    # WebKit helpers can outlive the browser
    subprocess.run(["pkill", "-x", "WebKitWebProces"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-x", "WebKitNetworkPr"], stderr=subprocess.DEVNULL)


def is_open():
    return _proc is not None and _proc.poll() is None


def toggle_pause():
    _cmd.append("toggle")


def seek(seconds):
    _cmd.append("seek:%d" % seconds)


def replay():
    _cmd.append("replay")


def playback():
    """{'state': ..., 't': s, 'd': s} as last reported by the page."""
    return dict(_status)


if __name__ == "__main__":
    refresh(force=True)
    for _ in range(90):
        time.sleep(1)
        if not _fetching:
            break
    vs = videos()
    print(len(vs), "videos;", status or "ok")
    for v in vs[:5]:
        print("-", v["channel"], "|", v["title"][:60], "|", news.ago(v["published"]), "|", v["id"])
