#!/usr/bin/env python3
"""Pier Cam archive API. Runs on the Pi 4, behind nginx at /piercam/.

capture.py saves one photo an hour in daylight to
~/Pictures/piercam/YYYY-MM/YYYY-MM-DD_HH.jpg; this serves them.

Every request needs the key, as ?key=KEY or an X-Piercam-Key header.
KEY is in ~/Documents/piercam/key (created on first run; keep it out of git).

    GET /piercam/latest?count=N        newest N photos, newest first (JSON; N 1-500, default 1)
        &before=YYYY-MM-DD_HH          ... taken before that photo (the next page when scrolling back)
                                       "more": true when there are older photos still
    GET /piercam/latest.jpg[?w=W]      the newest photo
    GET /piercam/image/YYYY-MM/YYYY-MM-DD_HH.jpg[?w=W]
                                       one photo; w scales it down to that width
    GET /piercam/months                months with photos and their counts (JSON)

Listens on 127.0.0.1 only.
"""
import hmac
import io
import json
import os
import re
import secrets
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = 8770
HOME = os.path.expanduser("~/Documents/piercam")
SNAPSHOTS = os.path.expanduser("~/Pictures/piercam")
KEY_FILE = os.path.join(HOME, "key")
NAME_RE = re.compile(r"^(\d{4}-\d{2})-(\d{2})_(\d{2})$")
IMAGE_RE = re.compile(r"^/piercam/image/(\d{4}-\d{2})/(\d{4}-\d{2}-\d{2}_\d{2})\.jpg$")


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def load_key():
    os.makedirs(HOME, exist_ok=True)
    if not os.path.exists(KEY_FILE):
        with open(os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(24) + "\n")
        log("created a new key in", KEY_FILE)
    with open(KEY_FILE) as f:
        return f.read().strip()


KEY = load_key()


def all_photos():
    """Every photo's name (YYYY-MM-DD_HH), newest first."""
    names = []
    if os.path.isdir(SNAPSHOTS):
        for month in os.listdir(SNAPSHOTS):
            folder = os.path.join(SNAPSHOTS, month)
            if not re.match(r"^\d{4}-\d{2}$", month) or not os.path.isdir(folder):
                continue
            names += [f[:-4] for f in os.listdir(folder) if f.endswith(".jpg") and NAME_RE.match(f[:-4])]
    return sorted(names, reverse=True)


def describe(name, prefix="/piercam"):
    m = NAME_RE.match(name)
    month = m.group(1)
    path = os.path.join(SNAPSHOTS, month, name + ".jpg")
    return {"name": name, "time": "%sT%s:00" % (name[:10], m.group(3)),
            "url": "%s/image/%s/%s.jpg" % (prefix, month, name),
            "bytes": os.path.getsize(path) if os.path.exists(path) else None}


_resized = OrderedDict()            # (path, mtime, width) -> jpeg bytes; a small cache
_resized_lock = threading.Lock()


def image_bytes(path, width):
    if not width:
        with open(path, "rb") as f:
            return f.read()
    key = (path, os.path.getmtime(path), width)
    with _resized_lock:
        if key in _resized:
            _resized.move_to_end(key)
            return _resized[key]
    from PIL import Image
    img = Image.open(path)
    if width < img.width:
        img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=80)
    data = out.getvalue()
    with _resized_lock:
        _resized[key] = data
        while len(_resized) > 64:
            _resized.popitem(last=False)
    return data


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="text/plain", cache="no-store"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj):
        self._send(200, json.dumps(obj), "application/json")

    def _image(self, name, width):
        month = name[:7]
        path = os.path.join(SNAPSHOTS, month, name + ".jpg")
        if not os.path.exists(path):
            return self._send(404, "no such photo\n")
        # a photo never changes once taken, but the key is in the URL: keep it out of shared caches
        self._send(200, image_bytes(path, width), "image/jpeg", "private, max-age=86400")

    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        key = q.get("key", [""])[0] or self.headers.get("X-Piercam-Key", "")
        if not hmac.compare_digest(key.encode(), KEY.encode()):
            return self._send(403, "forbidden\n")
        try:
            width = max(0, min(4000, int(q.get("w", ["0"])[0])))
        except ValueError:
            width = 0
        path = url.path.rstrip("/")
        try:
            if path == "/piercam/latest":
                try:
                    count = max(1, min(500, int(q.get("count", ["1"])[0])))
                except ValueError:
                    count = 1
                # nginx says where the API is mounted (piercam.paulmercur.io/ or paulmercur.io/piercam/)
                prefix = self.headers.get("X-Piercam-Prefix", "/piercam").rstrip("/")
                names = all_photos()
                before = q.get("before", [""])[0]
                if before:
                    names = [n for n in names if n < before]
                return self._json({"images": [describe(n, prefix) for n in names[:count]],
                                   "more": len(names) > count})
            if path == "/piercam/latest.jpg":
                photos = all_photos()
                return self._image(photos[0], width) if photos else self._send(404, "no photos yet\n")
            m = IMAGE_RE.match(path)
            if m and m.group(2).startswith(m.group(1)):
                return self._image(m.group(2), width)
            if path == "/piercam/months":
                counts = {}
                for n in all_photos():
                    counts[n[:7]] = counts.get(n[:7], 0) + 1
                return self._json({"months": [{"month": k, "count": v} for k, v in sorted(counts.items(), reverse=True)]})
        except Exception as e:
            log("error on", path, e)
            return self._send(500, "error\n")
        self._send(404, "not found\n")


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    log("listening on 127.0.0.1:%d" % PORT)
    server.serve_forever()


if __name__ == "__main__":
    main()
