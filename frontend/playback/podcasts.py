"""Podcasts straight from the internet: Apple's public directory for search and
top charts, the shows' own RSS feeds for episodes. No account needed."""
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

USER_AGENT = "spotifypod-podcasts/1.0"
COUNTRY = "us"
DATA_FILE = os.path.expanduser("~/.config/spotifypod/podcasts.json")
ITUNES_NS = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


class Show:
    __slots__ = ["name", "publisher", "feed_url", "itunes_id", "artwork"]

    def __init__(self, name, publisher, feed_url, itunes_id=None, artwork=None):
        self.name = name
        self.publisher = publisher
        self.feed_url = feed_url
        self.itunes_id = itunes_id
        self.artwork = artwork      # artwork URL from Apple's directory, if known

    def to_dict(self):
        return {k: getattr(self, k) for k in self.__slots__}


class Episode:
    __slots__ = ["title", "audio_url", "duration_ms", "published", "show_name", "publisher", "image"]

    def __init__(self, title, audio_url, duration_ms, published, show_name, publisher, image=None):
        self.image = image          # artwork URL (the episode's own, else the show's)
        self.title = title
        self.audio_url = audio_url
        self.duration_ms = duration_ms
        self.published = published
        self.show_name = show_name
        self.publisher = publisher


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _get_json(url):
    return json.loads(_get(url).decode("utf-8"))


def _show_from_itunes(item):
    if not item.get("feedUrl"):
        return None
    return Show(item.get("collectionName") or item.get("trackName") or "Podcast",
                item.get("artistName") or "", item["feedUrl"], item.get("collectionId"),
                item.get("artworkUrl600") or item.get("artworkUrl100"))


def search(query, limit=25):
    """Search Apple's podcast directory."""
    q = urllib.parse.urlencode({"media": "podcast", "entity": "podcast", "term": query,
                                "limit": limit, "country": COUNTRY})
    results = _get_json("https://itunes.apple.com/search?" + q).get("results", [])
    return [s for s in (_show_from_itunes(r) for r in results) if s]


_top_cache = {"time": 0, "shows": []}


def top_shows(limit=50):
    """Apple Podcasts top chart, cached for a few hours."""
    if _top_cache["shows"] and time.time() - _top_cache["time"] < 6 * 3600:
        return _top_cache["shows"]
    chart = _get_json("https://itunes.apple.com/%s/rss/toppodcasts/limit=%d/json" % (COUNTRY, limit))
    entries = chart.get("feed", {}).get("entry", [])
    ids = [e["id"]["attributes"]["im:id"] for e in entries]
    shows = []
    # The chart has no feed URLs; look them up in batches.
    for i in range(0, len(ids), 50):
        batch = ids[i:i + 50]
        found = _get_json("https://itunes.apple.com/lookup?" + urllib.parse.urlencode(
            {"id": ",".join(batch), "entity": "podcast", "country": COUNTRY})).get("results", [])
        by_id = {str(r.get("collectionId")): r for r in found}
        for pid in batch:
            s = by_id.get(pid) and _show_from_itunes(by_id[pid])
            if s:
                shows.append(s)
    _top_cache.update(time=time.time(), shows=shows)
    return shows


def _parse_duration(text):
    if not text:
        return 0
    text = text.strip()
    try:
        if ":" in text:
            secs = 0
            for part in text.split(":"):
                secs = secs * 60 + float(part)
            return int(secs * 1000)
        return int(float(text) * 1000)
    except ValueError:
        return 0


_feed_cache = {}


def _image_url(el):
    """The itunes:image href of a channel or item, or None."""
    img = el.find(ITUNES_NS + "image")
    href = (img.get("href") or "").strip() if img is not None else ""
    return href if href.startswith("http") else None


def episodes(show, limit=50):
    """Newest episodes from the show's RSS feed (cached for 30 minutes)."""
    cached = _feed_cache.get(show.feed_url)
    if cached and time.time() - cached[0] < 1800:
        return cached[1]
    root = ET.fromstring(_get(show.feed_url, timeout=20))
    channel = root.find("channel")
    eps = []
    if channel is not None:
        show_image = _image_url(channel)
        if show_image is None:
            show_image = (channel.findtext("image/url") or "").strip() or None
        for item in channel.findall("item"):
            enc = item.find("enclosure")
            url = enc.get("url") if enc is not None else None
            if not url:
                continue
            title = (item.findtext("title") or "Episode").strip()
            dur = _parse_duration(item.findtext(ITUNES_NS + "duration"))
            eps.append(Episode(title, url, dur, (item.findtext("pubDate") or "").strip(),
                               show.name, show.publisher, _image_url(item) or show_image))
            if len(eps) >= limit:
                break
    _feed_cache[show.feed_url] = (time.time(), eps)
    return eps


# --- My Podcasts (shows you've played) and resume positions ----------------
_lock = threading.Lock()


def _load():
    try:
        with open(DATA_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"shows": [], "positions": {}}


def _save(data):
    from system import storage
    storage.write_json(DATA_FILE, data)


def my_shows():
    with _lock:
        return [Show(**s) for s in _load()["shows"]]


def remember_show(show):
    """Put the show at the top of My Podcasts."""
    with _lock:
        data = _load()
        data["shows"] = [s for s in data["shows"] if s["feed_url"] != show.feed_url]
        data["shows"].insert(0, show.to_dict())
        del data["shows"][50:]
        _save(data)


def forget_show(show):
    with _lock:
        data = _load()
        data["shows"] = [s for s in data["shows"] if s["feed_url"] != show.feed_url]
        _save(data)


def get_position(audio_url):
    with _lock:
        return _load()["positions"].get(audio_url, 0)


def save_position(audio_url, seconds):
    with _lock:
        data = _load()
        pos = data["positions"]
        if seconds is None or seconds < 5:
            pos.pop(audio_url, None)
        else:
            pos[audio_url] = int(seconds)
        # keep the file small
        if len(pos) > 200:
            for k in list(pos)[:-200]:
                del pos[k]
        _save(data)


if __name__ == "__main__":
    top = top_shows(10)
    print("top:", [s.name for s in top[:5]])
    found = search("radiolab", 3)
    print("search:", [(s.name, s.publisher) for s in found])
    if found:
        eps = episodes(found[0], 3)
        print("episodes:", [(e.title, e.duration_ms // 60000) for e in eps])
