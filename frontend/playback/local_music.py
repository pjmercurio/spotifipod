"""Index of the local music folder:  MUSIC_DIR/<Artist>/<Album>/<songs>.

The index is saved as JSON. At startup we take a cheap fingerprint of the folder
(every file's path, size and modified time; no file contents are read) and only
rebuild the index when the fingerprint changed, so normal boots are fast.

Songs sitting directly in an artist folder go in an album called "Singles".
Track order comes from a leading number in the file name ("01 Song.mp3",
"1-02 - Song.m4a"); titles are the file name without that number.
"""
import hashlib
import json
import os
import re
import threading
import time

from features import MUSIC_DIR, PLAYLIST_DIR

INDEX_PATH = os.path.expanduser("~/.cache/spotifypod/music_index.json")
AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".flac", ".ogg", ".oga", ".opus", ".wav", ".aiff", ".aif", ".wma"}
LOOSE_ALBUM = "Singles"

_index = None          # {"fingerprint", "built", "artists": [...]}; None until loaded
_lock = threading.Lock()
_loading = False


class Track:
    __slots__ = ("title", "artist", "album", "path", "number")

    def __init__(self, title, artist, album, path, number):
        self.title, self.artist, self.album, self.path, self.number = title, artist, album, path, number


class Album:
    __slots__ = ("name", "artist", "tracks")

    def __init__(self, name, artist, tracks):
        self.name, self.artist, self.tracks = name, artist, tracks


class Artist:
    __slots__ = ("name", "albums")

    def __init__(self, name, albums):
        self.name, self.albums = name, albums

    @property
    def tracks(self):
        return [t for a in self.albums for t in a.tracks]


# ---------------------------------------------------------------------------
# Scanning
# ---------------------------------------------------------------------------
def _is_audio(name):
    return not name.startswith(".") and os.path.splitext(name)[1].lower() in AUDIO_EXTENSIONS


def _sort_key(s):
    s = s.lower()
    return s[4:] if s.startswith("the ") else s


_NUMBER = re.compile(r"^\s*(?:(\d{1,2})[-.])?(\d{1,3})\s*(?:[-._)]\s*)?(?=\S)")


def _parse_filename(filename):
    """'03 - Song.mp3' -> (3, 'Song'); '1-02 Song.m4a' -> (102, 'Song')."""
    stem = os.path.splitext(filename)[0]
    m = _NUMBER.match(stem)
    if m and len(stem) > m.end():
        disc = int(m.group(1)) if m.group(1) else 0
        return disc * 100 + int(m.group(2)), stem[m.end():].strip()
    return 9999, stem.strip()


def fingerprint(root=MUSIC_DIR):
    """Hash of every file's relative path, size and mtime. Fast: stat only."""
    h = hashlib.sha1()
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if not _is_audio(name):
                continue
            full = os.path.join(dirpath, name)
            try:
                st = os.stat(full)
            except OSError:
                continue
            h.update(("%s\0%d\0%d\n" % (os.path.relpath(full, root), st.st_size, st.st_mtime_ns)).encode("utf-8", "surrogateescape"))
            count += 1
    return "%d-%s" % (count, h.hexdigest())


def _tracks_in(folder, artist, album):
    tracks = []
    for name in os.listdir(folder):
        full = os.path.join(folder, name)
        if _is_audio(name) and os.path.isfile(full):
            number, title = _parse_filename(name)
            tracks.append({"title": title, "path": full, "number": number})
    tracks.sort(key=lambda t: (t["number"], _sort_key(t["title"])))
    return tracks


def build_index(root=MUSIC_DIR):
    artists = []
    if os.path.isdir(root):
        for artist_name in sorted(os.listdir(root), key=_sort_key):
            artist_dir = os.path.join(root, artist_name)
            if artist_name.startswith(".") or not os.path.isdir(artist_dir):
                continue
            albums = []
            for album_name in sorted(os.listdir(artist_dir), key=_sort_key):
                album_dir = os.path.join(artist_dir, album_name)
                if album_name.startswith(".") or not os.path.isdir(album_dir):
                    continue
                # also pick up songs one level deeper (e.g. "Disc 1" folders)
                tracks = _tracks_in(album_dir, artist_name, album_name)
                for sub in sorted(os.listdir(album_dir)):
                    sub_dir = os.path.join(album_dir, sub)
                    if not sub.startswith(".") and os.path.isdir(sub_dir):
                        tracks += _tracks_in(sub_dir, artist_name, album_name)
                if tracks:
                    albums.append({"name": album_name, "tracks": tracks})
            loose = _tracks_in(artist_dir, artist_name, LOOSE_ALBUM)
            if loose:
                albums.append({"name": LOOSE_ALBUM, "tracks": loose})
            if albums:
                artists.append({"name": artist_name, "albums": albums})
    return {"fingerprint": fingerprint(root), "built": time.time(), "artists": artists}


# ---------------------------------------------------------------------------
# Loading (cached index, rebuilt only when the folder changed)
# ---------------------------------------------------------------------------
def _to_objects(raw):
    artists = []
    for a in raw.get("artists", []):
        albums = []
        for al in a["albums"]:
            tracks = [Track(t["title"], a["name"], al["name"], t["path"], t["number"]) for t in al["tracks"]]
            albums.append(Album(al["name"], a["name"], tracks))
        artists.append(Artist(a["name"], albums))
    return artists


def load(force_rebuild=False):
    """Load the index, rebuilding it first if the music folder changed.
    Returns the list of Artist objects."""
    global _index, _loading
    with _lock:
        _loading = True
        try:
            os.makedirs(MUSIC_DIR, exist_ok=True)
            raw = None
            if not force_rebuild and os.path.exists(INDEX_PATH):
                try:
                    with open(INDEX_PATH) as f:
                        raw = json.load(f)
                except (OSError, ValueError):
                    raw = None
            t0 = time.time()
            current = fingerprint()
            if raw is None or raw.get("fingerprint") != current:
                raw = build_index()
                from system import storage
                storage.write_json(INDEX_PATH, raw)
                print("Music index rebuilt in %.1fs (%s)" % (time.time() - t0, raw["fingerprint"].split("-")[0] + " songs"))
            else:
                print("Music index up to date (checked in %.2fs)" % (time.time() - t0))
            _index = _to_objects(raw)
            return _index
        finally:
            _loading = False


def load_async():
    threading.Thread(target=load, daemon=True).start()


def artists():
    """All artists (loads the index on first use)."""
    return _index if _index is not None else load()


def albums():
    return sorted((al for a in artists() for al in a.albums), key=lambda al: _sort_key(al.name))


def songs():
    return sorted((t for a in artists() for al in a.albums for t in al.tracks), key=lambda t: _sort_key(t.title))


# ---------------------------------------------------------------------------
# Playlists: .m3u / .m3u8 files in PLAYLIST_DIR
# ---------------------------------------------------------------------------
PLAYLIST_EXTENSIONS = (".m3u", ".m3u8")


def playlists():
    """(name, file path) for each playlist file, sorted by name."""
    try:
        names = os.listdir(PLAYLIST_DIR)
    except OSError:
        return []
    found = [(os.path.splitext(n)[0], os.path.join(PLAYLIST_DIR, n)) for n in names
             if not n.startswith(".") and n.lower().endswith(PLAYLIST_EXTENSIONS)]
    return sorted(found, key=lambda p: _sort_key(p[0]))


def playlist_tracks(path):
    """The playlist's songs, in order. Songs from the library keep their title, artist
    and album; entries that point elsewhere use the file name. A song that can't be
    found at its path is matched to a library song with the same file name (handy
    for playlists exported on another computer), or else skipped."""
    by_path, by_name = {}, {}
    for a in artists():
        for al in a.albums:
            for t in al.tracks:
                by_path[t.path] = t
                by_name.setdefault(os.path.basename(t.path).lower(), t)
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    base = os.path.dirname(path)
    tracks = []
    for line in lines:
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        entry = entry.replace("\\", "/")
        full = os.path.normpath(entry if os.path.isabs(entry) else os.path.join(base, entry))
        if full in by_path:
            tracks.append(by_path[full])
        elif os.path.isfile(full) and _is_audio(os.path.basename(full)):
            number, title = _parse_filename(os.path.basename(full))
            tracks.append(Track(title, "", "", full, number))
        elif os.path.basename(full).lower() in by_name:
            tracks.append(by_name[os.path.basename(full).lower()])
    return tracks


if __name__ == "__main__":
    import sys
    arts = load(force_rebuild="--rebuild" in sys.argv)
    print("%d artists, %d albums, %d songs in %s" % (len(arts), sum(len(a.albums) for a in arts),
                                                      sum(len(a.tracks) for a in arts), MUSIC_DIR))
    for a in arts[:10]:
        print(" ", a.name, "-", ", ".join("%s (%d)" % (al.name, len(al.tracks)) for al in a.albums))
