"""Cover art for local songs and podcasts, for the Now Playing screen.

Podcast episodes pass their feed's artwork URL; it is downloaded once and cached.

Art embedded in the file (MP3/AIFF ID3 APIC, M4A covr, FLAC/Ogg pictures) is
used first, through mutagen (apt install python3-mutagen). Without mutagen, or
when a file has no embedded art, an image in the song's folder is used instead
(cover.jpg, folder.jpg, front.png, or the folder's only image).

Reading tags from the SD card is slow on a Pi Zero, so art is fetched in a
background thread and resized copies are cached on disk. Call request(path, size)
every screen update: it returns a PIL image once ready, else None.
"""
import hashlib
import io
import os
import threading

from PIL import Image

try:
    import mutagen
except ImportError:          # folder images still work without it
    mutagen = None

CACHE_DIR = os.path.expanduser("~/.cache/spotifypod/cover_art")
FOLDER_NAMES = ("cover", "folder", "front", "album", "albumart")
IMAGE_EXTS = (".jpg", ".jpeg", ".png")

_results = {}       # (path, size) -> PIL image, or False when there is no art
_pending = set()
_lock = threading.Lock()


def request(path, size):
    """The cover for the song at path as a size x size PIL image; None while it's
    still being fetched or if the song has no art."""
    if not path or not (path.startswith("/") or path.startswith("http")):
        return None          # Spotify URIs: no art
    key = (path, size)
    with _lock:
        if key in _results:
            return _results[key] or None
        if key in _pending:
            return None
        _pending.add(key)
        if len(_results) > 40:          # keep memory small on the Pi Zero
            _results.clear()
    threading.Thread(target=_fetch, args=(path, size), daemon=True).start()
    return None


def _fetch(path, size):
    img = None
    try:
        img = _load(path, size)
    except Exception as e:
        print("cover art failed for %s: %s" % (path, e))
    with _lock:
        _results[(path, size)] = img if img is not None else False
        _pending.discard((path, size))


def _cache_file(path, size):
    if path.startswith("http"):          # podcast artwork: the URL names the image
        key = "%s|%d" % (path, size)
        return os.path.join(CACHE_DIR, hashlib.sha1(key.encode("utf-8")).hexdigest() + ".png")
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = "%s|%d|%d|%d" % (path, st.st_size, st.st_mtime_ns, size)
    return os.path.join(CACHE_DIR, hashlib.sha1(key.encode("utf-8", "surrogateescape")).hexdigest() + ".png")


def _load(path, size):
    cached = _cache_file(path, size)
    if cached and os.path.exists(cached):
        if os.path.getsize(cached) == 0:      # remembered "no art"
            return None
        return Image.open(cached).convert("RGB")
    data = _download(path) if path.startswith("http") else (_embedded(path) or _folder_image(path))
    img = None
    if data:
        img = Image.open(io.BytesIO(data))
        img.draft("RGB", (size, size))        # big JPEGs decode at a fraction of full size
        img = img.convert("RGB")
        img.thumbnail((size, size), Image.LANCZOS)
        if img.size != (size, size):          # letterbox non-square art
            square = Image.new("RGB", (size, size), (0, 0, 0))
            square.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
            img = square
    if cached:
        os.makedirs(CACHE_DIR, exist_ok=True)
        if img is not None:
            img.save(cached)
        else:
            open(cached, "wb").close()
    return img


def _download(url):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "spotifypod"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(20 * 1024 * 1024)  # podcast art can be a 3000px PNG: cap it


def _embedded(path):
    """Raw image bytes of the file's embedded cover, or None."""
    if mutagen is None:
        return None
    f = mutagen.File(path)
    if f is None:
        return None
    pictures = getattr(f, "pictures", None)           # FLAC
    if pictures:
        return _best(pictures, lambda p: p.type).data
    tags = f.tags
    if tags is None:
        return None
    if hasattr(tags, "getall"):                       # ID3: MP3, AIFF
        apics = tags.getall("APIC")
        if apics:
            return _best(apics, lambda p: p.type).data
    covr = tags.get("covr") if hasattr(tags, "get") else None   # MP4: M4A
    if covr:
        return bytes(covr[0])
    if hasattr(tags, "get"):                          # Ogg / Opus
        blocks = tags.get("metadata_block_picture")
        if blocks:
            import base64
            from mutagen.flac import Picture
            pics = [Picture(base64.b64decode(b)) for b in blocks]
            return _best(pics, lambda p: p.type).data
    return None


def _best(pictures, kind):
    """Prefer the front cover (picture type 3)."""
    for p in pictures:
        if kind(p) == 3:
            return p
    return pictures[0]


def _folder_image(path):
    folder = os.path.dirname(path)
    try:
        images = [n for n in os.listdir(folder)
                  if n.lower().endswith(IMAGE_EXTS) and not n.startswith(".")]
    except OSError:
        return None
    for want in FOLDER_NAMES:
        for n in images:
            if os.path.splitext(n)[0].lower() == want:
                return _read(os.path.join(folder, n))
    if len(images) == 1:
        return _read(os.path.join(folder, images[0]))
    return None


def _read(p):
    with open(p, "rb") as f:
        return f.read()


if __name__ == "__main__":
    import sys, time
    for p in sys.argv[1:]:
        t0 = time.time()
        img = _load(p, 200)
        print("%-60s %s (%.2fs)" % (os.path.basename(p)[:60], img.size if img else "no art", time.time() - t0))
