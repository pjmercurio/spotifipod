"""News: top stories from an RSS feed (BBC News by default), with thumbnails.

Everything is cached in ~/.cache/spotifypod/news so the last stories still show
offline. Fetching happens in a background thread; `version` goes up whenever
something new is ready, so the screen knows to redraw.
The feed is set in features.py (NEWS_FEED, NEWS_SOURCE).
"""
import email.utils
import hashlib
import json
import os
import threading
import time
import xml.etree.ElementTree as ET

from PIL import Image

import features
from system import storage
import themes

CACHE = os.path.expanduser("~/.cache/spotifypod/news")
FEED_FILE = os.path.join(CACHE, "feed.json")
MAX_STORIES = 30
STALE_AFTER = 10 * 60           # refetch when the screen opens and the feed is older
MEDIA = "{http://search.yahoo.com/mrss/}"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux armv7l) iPod-News/1.0"}

FEED_URL = getattr(features, "NEWS_FEED", "https://feeds.bbci.co.uk/news/rss.xml")
SOURCE = getattr(features, "NEWS_SOURCE", "BBC News")

_lock = threading.Lock()
_stories = None                 # list of dicts: title, summary, link, published, thumb
_fetched_at = 0
_fetching = False
status = ""                     # shown when there's nothing (or only old news) to show
version = 0
_decoded = {}                   # (path, w, h) -> PIL image, small in-memory cache


def _bump():
    global version
    version += 1


# --- data -------------------------------------------------------------------------
def _load_cache():
    global _stories, _fetched_at
    if _stories is not None:
        return
    try:
        with open(FEED_FILE) as f:
            data = json.load(f)
        _stories, _fetched_at = data["stories"], data["fetched_at"]
    except (OSError, ValueError, KeyError):
        _stories, _fetched_at = [], 0


def stories():
    with _lock:
        _load_cache()
        return list(_stories)


def refresh(force=False):
    """Fetch in the background if the feed is old (or force). Returns immediately."""
    global _fetching, status
    with _lock:
        _load_cache()
        if _fetching or (not force and _stories and time.time() - _fetched_at < STALE_AFTER):
            return
        _fetching = True
        if not _stories:
            status = "Loading news..."
    threading.Thread(target=_fetch, daemon=True).start()


def _parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        if not title:
            continue
        thumb = None
        for tag in ("thumbnail", "content"):
            el = it.find(MEDIA + tag)
            if el is not None and el.get("url"):
                thumb = el.get("url")
                break
        published = 0
        try:
            published = email.utils.parsedate_to_datetime(it.findtext("pubDate")).timestamp()
        except (TypeError, ValueError):
            pass
        out.append({"title": title, "summary": (it.findtext("description") or "").strip(),
                    "link": it.findtext("link") or "", "published": published, "thumb": thumb})
        if len(out) >= MAX_STORIES:
            break
    return out


def _fetch():
    global _stories, _fetched_at, _fetching, status
    import requests
    try:
        r = requests.get(FEED_URL, headers=HEADERS, timeout=15)
        r.raise_for_status()
        fresh = _parse(r.content)
        if not fresh:
            raise ValueError("no stories in feed")
        with _lock:
            _stories, _fetched_at = fresh, time.time()
            status = ""
        storage.write_json(FEED_FILE, {"stories": fresh, "fetched_at": _fetched_at})
        _bump()
        for s in fresh:                       # thumbnails pop in as they arrive
            if s["thumb"] and _download(s["thumb"]):
                _bump()
        _prune(fresh)
    except Exception as e:
        print("news fetch failed:", e)
        with _lock:
            status = ("Offline - showing saved stories" if _stories else
                      "Couldn't load the news. Check Wi-Fi.")
        _bump()
    finally:
        with _lock:
            _fetching = False


def _path(url):
    return os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest()[:16] + ".jpg")


def _download(url):
    """Save url into the cache. True if newly downloaded."""
    path = _path(url)
    if os.path.exists(path):
        return False
    import requests
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        os.makedirs(CACHE, exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(r.content)
        os.replace(path + ".tmp", path)
        return True
    except Exception as e:
        print("news image failed:", e)
        return False


# --- full articles ---------------------------------------------------------------------
_article_busy = set()
MAX_PARAGRAPHS = 60
JUNK = ("This video can not be played", "To play this video", "enable JavaScript",
        "Sign up for our", "Follow BBC", "Get in touch")


def _article_path(link):
    return os.path.join(CACHE, "a-" + hashlib.sha1(link.encode()).hexdigest()[:16] + ".json")


class _ArticleText(object):
    """Collects the text of <p> tags inside the page's <article> element."""
    def __init__(self):
        from html.parser import HTMLParser
        outer = self

        class P(HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag == "article":
                    outer.depth += 1
                elif tag in ("figure", "figcaption"):
                    outer.skip += 1           # video/picture captions aren't story text
                elif tag == "p" and outer.depth and not outer.skip:
                    outer.cur, outer.in_p = "", True

            def handle_endtag(self, tag):
                if tag == "article" and outer.depth:
                    outer.depth -= 1
                elif tag in ("figure", "figcaption") and outer.skip:
                    outer.skip -= 1
                elif tag == "p" and outer.in_p:
                    outer.in_p = False
                    text = " ".join(outer.cur.split())
                    if len(text) >= 25 and not any(j in text for j in JUNK):
                        outer.paragraphs.append(text)

            def handle_data(self, data):
                if outer.in_p:
                    outer.cur += data

        self.depth, self.skip, self.in_p, self.cur, self.paragraphs = 0, 0, False, "", []
        self.parser = P()

    def feed(self, html):
        self.parser.feed(html)
        return self.paragraphs


def article(story):
    """Paragraphs of the full story: a list, None while loading, [] if unavailable."""
    link = story.get("link")
    if not link:
        return []
    path = _article_path(link)
    try:
        with open(path) as f:
            return json.load(f)["paragraphs"]
    except (OSError, ValueError, KeyError):
        pass
    if link in _article_busy:
        return None
    _article_busy.add(link)

    def go():
        import requests
        paras = []
        try:
            r = requests.get(link, headers=HEADERS, timeout=20)
            r.raise_for_status()
            html = r.content.decode("utf-8", "replace")      # the page is UTF-8; don't guess
            seen = {story.get("title", "").strip()}
            for p in _ArticleText().feed(html):
                if p not in seen:
                    seen.add(p)
                    paras.append(p)
            paras = paras[:MAX_PARAGRAPHS]
            storage.write_json(path, {"paragraphs": paras})
        except Exception as e:
            print("news article failed:", e)
            paras = None                      # try again next time the story is opened
        finally:
            _article_busy.discard(link)
            _failed[link] = paras is None
            _bump()
    threading.Thread(target=go, daemon=True).start()
    return None


_failed = {}


def article_failed(story):
    return _failed.get(story.get("link"), False)


def large_url(url):
    """BBC image URLs carry their width; ask for a bigger copy for the story page."""
    return url.replace("/standard/240/", "/standard/624/") if url else None


def fetch_large(story):
    url = large_url(story.get("thumb"))
    if url and not os.path.exists(_path(url)):
        def go():
            if _download(url):
                _bump()
        threading.Thread(target=go, daemon=True).start()


def _prune(current):
    keep = {os.path.basename(FEED_FILE)}
    try:                                   # YouTube thumbnails live here too
        from apps import youtube
        keep.update(os.path.basename(_path(v["thumb"])) for v in youtube.videos() if v.get("thumb"))
    except Exception:
        pass
    for s in current:
        if s.get("link"):
            keep.add(os.path.basename(_article_path(s["link"])))
        if s["thumb"]:
            keep.add(os.path.basename(_path(s["thumb"])))
            keep.add(os.path.basename(_path(large_url(s["thumb"]))))
    for name in os.listdir(CACHE):
        if name not in keep:
            try:
                os.remove(os.path.join(CACHE, name))
            except OSError:
                pass


def _image(url, w, h):
    """Cached image cropped to fill w x h, or None if not downloaded yet."""
    if not url:
        return None
    path = _path(url)
    key = (path, w, h)
    if key in _decoded:
        return _decoded[key]
    if not os.path.exists(path):
        return None
    try:
        im = Image.open(path).convert("RGB")
    except OSError:
        return None
    scale = max(w / im.width, h / im.height)
    im = im.resize((max(w, int(im.width * scale + 0.5)), max(h, int(im.height * scale + 0.5))), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((left, top, left + w, top + h))
    if len(_decoded) > 40:
        _decoded.clear()
    _decoded[key] = im
    return im


def ago(ts):
    if not ts:
        return ""
    s = max(0, time.time() - ts)
    if s < 3600:
        return "%d min ago" % max(1, s // 60)
    if s < 86400:
        return "%d hr ago" % (s // 3600)
    return "%d day%s ago" % (s // 86400, "" if s // 86400 == 1 else "s")


# --- drawing --------------------------------------------------------------------------
ROWS = 3


def _placeholder(img, box, theme):
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    d.rectangle(box, fill=themes.STYLE[theme]["placeholder"])


def render_list(theme, size, items, index, start, header_info, title="News", meta=None, note=None):
    """Three items per screen: thumbnail, title, a caption line (default: age).
    header_info: (playing, wifi, bt). Also used by the YouTube list."""
    from PIL import ImageDraw
    st = themes.STYLE[theme]
    note = status if note is None else note
    meta = meta or (lambda s: ago(s.get("published")))
    img = themes.render_frame(theme, size, title, *header_info)
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = themes.content_box(theme, size)
    if not items:
        f = themes.font("bold", 22)
        msg = note or "Loading..."
        d.text(((x0 + x1 - themes._text_width(f, msg)) / 2, (y0 + y1) / 2 - 12), msg, font=f, fill=st["muted"])
        return img
    row_h = (y1 - y0) / ROWS
    pad = 10
    th = int(row_h - 2 * pad)
    tw = int(th * 16 / 9)
    title_f = themes.font("bold", max(14, int(row_h * 0.15)))
    meta_f = themes.font("regular", max(11, int(row_h * 0.115)))
    for k in range(ROWS):
        i = start + k
        if i >= len(items):
            break
        s = items[i]
        ry = y0 + k * row_h
        hi = i == index
        if hi:
            themes.draw_highlight(img, theme, (x0, ry, x1, ry + row_h))
        elif k:
            d.line((x0 + pad, ry, x1 - pad, ry), fill=st["rule"])
        tx, ty = int(x0 + pad), int(ry + pad)
        thumb = _image(s.get("thumb"), tw, th)
        if thumb:
            img.paste(thumb, (tx, ty))
        else:
            _placeholder(img, (tx, ty, tx + tw, ty + th), theme)
        text_x = tx + tw + 14
        max_w = x1 - pad - text_x
        lines = themes.wrap(title_f, s["title"], max_w, 3)
        ly = ty
        for line in lines:
            d.text((text_x, ly), line, font=title_f, fill=st["text_hi"] if hi else st["text"])
            ly += title_f.size + 4
        caption = themes._fit(meta_f, meta(s), max_w)
        d.text((text_x, ty + th - meta_f.size - 2), caption, font=meta_f,
               fill=st["muted_hi"] if hi else st["muted"])
    # position: "4 of 30" at the bottom right of the last row
    if len(items) > ROWS:
        f = themes.font("regular", 13)
        label = "%d of %d" % (index + 1, len(items))
        d.text((x1 - pad - themes._text_width(f, label), y1 - 18), label, font=f,
               fill=st["muted_hi"] if index == min(start + ROWS, len(items)) - 1 else st["muted"])
    if note and note.startswith("Offline"):
        f = themes.font("regular", 13)
        d.text((x0 + pad, y1 - 18), note, font=f, fill=st["muted"])
    return img


def story_layout(theme, size, s):
    """Full story as one tall image (banner, headline, summary, source); the page scrolls it."""
    from PIL import ImageDraw
    st = themes.STYLE[theme]
    x0, y0, x1, y1 = themes.content_box(theme, size)
    w = int(x1 - x0)
    pad = 16
    banner_h = int((y1 - y0) * 0.46)
    head_f = themes.font("bold", 24)
    body_f = themes.font("regular", 20)
    meta_f = themes.font("regular", 15)
    head = themes.wrap(head_f, s["title"], w - 2 * pad, 6)
    paras = article(s)
    note = None
    if paras is None:
        note = "Couldn't load the full story." if article_failed(s) else "Loading the full story..."
        paras = [s.get("summary") or ""]
    elif not paras:
        paras = [s.get("summary") or ""]
    # one list of lines; None marks the gap between paragraphs
    body = []
    for p in paras:
        if body:
            body.append(None)
        body += themes.wrap(body_f, p, w - 2 * pad, 200)
    line_h, gap = body_f.size + 7, 12
    height = (banner_h + pad + len(head) * (head_f.size + 6) + 14 +
              sum(gap if l is None else line_h for l in body) + (40 if note else 0) + 60)
    # transparent so the theme background (glass blobs etc.) shows through
    layer = Image.new("RGBA", (w, max(height, int(y1 - y0))), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    banner = _image(large_url(s.get("thumb")), w, banner_h) or _image(s.get("thumb"), w, banner_h)
    if banner:
        layer.paste(banner, (0, 0))
    else:
        d.rectangle((0, 0, w, banner_h), fill=st["placeholder"])
    y = banner_h + pad
    for line in head:
        d.text((pad, y), line, font=head_f, fill=st["text"])
        y += head_f.size + 6
    y += 14
    for line in body:
        if line is None:
            y += gap
            continue
        d.text((pad, y), line, font=body_f, fill=st["text"])
        y += line_h
    if note:
        y += 12
        d.text((pad, y), note, font=meta_f, fill=st["muted"])
        y += 28
    y += 14
    d.text((pad, y), SOURCE + "  •  " + ago(s.get("published")), font=meta_f, fill=st["muted"])
    return layer


def render_story(theme, size, layer, offset, header_info):
    img = themes.render_frame(theme, size, "News", *header_info)
    x0, y0, x1, y1 = [int(v) for v in themes.content_box(theme, size)]
    view = layer.crop((0, offset, layer.width, offset + (y1 - y0)))
    img.paste(view, (x0, y0), view)
    if layer.height > y1 - y0:                       # thin scroll indicator
        from PIL import ImageDraw
        d = ImageDraw.Draw(img)
        track = y1 - y0
        bar = max(30, track * track / layer.height)
        by = y0 + (track - bar) * offset / max(1, layer.height - track)
        d.rectangle((x1 - 5, by, x1 - 1, by + bar), fill=themes.STYLE[theme]["muted"])
    return img


if __name__ == "__main__":
    import sys
    refresh(force=True)
    for _ in range(60):
        time.sleep(1)
        if not _fetching:
            break
    items = stories()
    print(len(items), "stories;", status or "ok")
    for s in items[:3]:
        print("-", s["title"], "|", ago(s["published"]), "|", bool(_image(s["thumb"], 64, 36)))
    if "--preview" in sys.argv:
        out = sys.argv[-1]
        sheet = Image.new("RGB", (640 * 3 + 20, 960 + 10), "white")
        for n, th in enumerate(("ipod", "glass", "spotify")):
            sheet.paste(render_list(th, (640, 480), items, 1, 0, (True, True, True)), (n * 650, 0))
            fetch_large(items[1]); time.sleep(3)
            layer = story_layout(th, (640, 480), items[1])
            sheet.paste(render_story(th, (640, 480), layer, 0, (True, True, True)), (n * 650, 490))
        sheet.save(out)
        print("preview", out)
