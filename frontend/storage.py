"""Crash-safe file writes for settings and caches.

The iPod sometimes loses power without a clean shutdown. Writing to a temp
file, fsync-ing it, renaming it over the old file and fsync-ing the folder
means a saved setting is really on the SD card before we move on: after a
power cut you get either the old file or the new one, never an empty one.
"""
import json
import os


def write_text(path, text):
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_json(path, data, **kwargs):
    write_text(path, json.dumps(data, **kwargs))
