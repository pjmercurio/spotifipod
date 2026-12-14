"""Plays local songs with mpv (through PulseAudio, so audio follows the
Bluetooth speaker). A whole queue (album, artist, or all songs) is handed to mpv
as a playlist, so next / previous step through it."""
import json
import os
import socket
import subprocess
import threading
import time

SOCKET_PATH = "/tmp/spotifypod-music.sock"
RESTART_THRESHOLD_S = 3  # "previous" restarts the song if we're past this point

_proc = None
_queue = []         # list of local_music.Track
_context = ""
_lock = threading.Lock()


def _env():
    env = dict(os.environ)
    env.setdefault("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid())
    return env


def _ipc(command, timeout=1.0):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(SOCKET_PATH)
        s.sendall((json.dumps({"command": command}) + "\n").encode())
        buf = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
            lines = buf.split(b"\n")
            for line in lines[:-1]:
                if line.strip():
                    msg = json.loads(line)
                    if "error" in msg and "event" not in msg:
                        s.close()
                        return msg.get("data") if msg["error"] == "success" else None
            buf = lines[-1]
    except (OSError, ValueError):
        return None
    return None


def _get(prop):
    return _ipc(["get_property", prop])


def stop_all_players():
    """Stop every music or podcast mpv on the system, including ones left behind
    by an earlier run of the app, so at most one thing ever plays."""
    pattern = "input-ipc-server=/tmp/spotifypod-"
    subprocess.run(["pkill", "-f", pattern], stderr=subprocess.DEVNULL)
    for _ in range(20):   # wait up to 2 s for them to exit
        if subprocess.run(["pgrep", "-f", pattern], stdout=subprocess.DEVNULL).returncode != 0:
            return
        time.sleep(0.1)
    subprocess.run(["pkill", "-9", "-f", pattern], stderr=subprocess.DEVNULL)


def is_active():
    return _proc is not None and _proc.poll() is None


_play_lock = threading.Lock()   # one start at a time, even if select is pressed twice fast


def play(queue, index=0, context=""):
    """Play queue (list of Tracks) starting at index. Replaces whatever was playing."""
    with _play_lock:
        _play(queue, index, context)


def _play(queue, index, context):
    global _proc, _queue, _context
    from playback import podcast_player
    podcast_player.stop()   # saves the podcast position first
    stop()
    stop_all_players()      # and anything else still playing
    try:
        os.unlink(SOCKET_PATH)
    except OSError:
        pass
    args = ["mpv", "--no-video", "--no-terminal", "--ao=pulse", "--idle=no",
            "--input-ipc-server=" + SOCKET_PATH, "--playlist-start=%d" % index, "--"]
    args += [t.path for t in queue]
    with _lock:
        _proc = subprocess.Popen(args, env=_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _queue = list(queue)
        _context = context
    for _ in range(50):
        if os.path.exists(SOCKET_PATH):
            break
        time.sleep(0.1)


def stop():
    global _proc, _queue
    with _lock:
        if _proc and _proc.poll() is None:
            _ipc(["quit"])
            try:
                _proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                _proc.kill()
        _proc = None
        _queue = []


def toggle_play():
    if is_active():
        _ipc(["cycle", "pause"])


def next_track():
    if is_active():
        _ipc(["playlist-next", "force"])


def previous_track():
    if not is_active():
        return
    pos = _get("time-pos") or 0
    if pos > RESTART_THRESHOLD_S or (_get("playlist-pos") or 0) == 0:
        _ipc(["seek", 0, "absolute"])
    else:
        _ipc(["playlist-prev", "force"])


def now_playing():
    """Same shape as spotify_manager's now_playing dict, for the Now Playing screen."""
    if not is_active() or not _queue:
        return None
    i = _get("playlist-pos")
    if i is None or not 0 <= i < len(_queue):
        i = 0
    t = _queue[i]
    pos = _get("time-pos")
    dur = _get("duration")
    paused = _get("pause")
    return {
        "name": t.title,
        "track_uri": t.path,
        "artist": t.artist,
        "album": t.album,
        "duration": max(1, int((dur or 1) * 1000)),
        "is_playing": bool(pos is not None and not paused),
        "progress": int((pos or 0) * 1000),
        "context_name": _context or t.album,
        "track_index": i + 1,
        "track_total": len(_queue),
        "timestamp": time.time(),
    }
