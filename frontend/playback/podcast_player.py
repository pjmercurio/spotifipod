"""Plays podcast episodes with mpv through PulseAudio (so audio follows the
Bluetooth speaker), controlled over mpv's JSON IPC socket."""
import json
import os
import socket
import subprocess
import threading
import time

from playback import podcasts

SOCKET_PATH = "/tmp/spotifypod-mpv.sock"
SKIP_FORWARD_S = 30
SKIP_BACK_S = 15

_proc = None
_current = None  # dict: episode, show_name, track_index, track_total
_lock = threading.Lock()
_last_saved = 0.0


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
            for line in buf.split(b"\n"):
                if line.strip():
                    msg = json.loads(line)
                    if "error" in msg and "event" not in msg:
                        s.close()
                        return msg.get("data") if msg["error"] == "success" else None
            buf = buf.split(b"\n")[-1]
    except (OSError, ValueError):
        return None
    return None


def _get(prop):
    return _ipc(["get_property", prop])


def is_active():
    """True while a podcast episode is loaded (playing or paused)."""
    return _proc is not None and _proc.poll() is None


def play(episode, track_index=-1, track_total=0):
    """Start an episode, resuming where it was left off. Replaces whatever was playing."""
    from playback import music_player
    with music_player._play_lock:   # shared with songs: one start at a time
        _play(episode, track_index, track_total)


def _play(episode, track_index, track_total):
    global _proc, _current
    from playback import music_player
    music_player.stop()
    stop()
    music_player.stop_all_players()   # only one thing ever plays
    start = podcasts.get_position(episode.audio_url)
    if episode.duration_ms and start * 1000 > episode.duration_ms - 30000:
        start = 0  # finished last time; start over
    try:
        os.unlink(SOCKET_PATH)
    except OSError:
        pass
    args = ["mpv", "--no-video", "--no-terminal", "--ao=pulse", "--idle=no",
            "--input-ipc-server=" + SOCKET_PATH, "--cache=yes", "--demuxer-max-bytes=8MiB",
            "--user-agent=" + podcasts.USER_AGENT, "--start=%d" % start, episode.audio_url]
    with _lock:
        _proc = subprocess.Popen(args, env=_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _current = {"episode": episode, "track_index": track_index, "track_total": track_total,
                    "started": time.time()}
    for _ in range(50):  # wait up to 5 s for mpv to come up
        if os.path.exists(SOCKET_PATH):
            break
        time.sleep(0.1)


def _remember_position():
    global _last_saved
    if not _current:
        return
    pos = _get("time-pos")
    if pos is not None:
        podcasts.save_position(_current["episode"].audio_url, pos)
        _last_saved = time.time()


def stop():
    global _proc, _current
    with _lock:
        if _proc and _proc.poll() is None:
            _remember_position()
            _ipc(["quit"])
            try:
                _proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                _proc.kill()
        _proc = None
        _current = None


def toggle_play():
    if is_active():
        _ipc(["cycle", "pause"])
        _remember_position()


def skip(seconds):
    if is_active():
        _ipc(["seek", seconds, "relative"])


def skip_forward():
    skip(SKIP_FORWARD_S)


def skip_back():
    skip(-SKIP_BACK_S)


def now_playing():
    """Same shape as spotify_manager's now_playing dict, for the Now Playing screen."""
    if not is_active() or not _current:
        return None
    ep = _current["episode"]
    pos = _get("time-pos")
    paused = _get("pause")
    dur = _get("duration")
    buffering = pos is None
    if time.time() - _last_saved > 15:
        threading.Thread(target=_remember_position, daemon=True).start()
    duration_ms = int(dur * 1000) if dur else (ep.duration_ms or 1)
    return {
        "name": ep.title if not buffering else "Loading... " + ep.title,
        "track_uri": ep.audio_url,
        "art_url": getattr(ep, "image", None),
        "artist": ep.publisher or ep.show_name,
        "album": ep.show_name,
        "duration": max(1, duration_ms),
        "is_playing": bool(not paused and not buffering),
        "progress": int((pos or 0) * 1000),
        "context_name": ep.show_name,
        "track_index": _current["track_index"],
        "track_total": _current["track_total"],
        "timestamp": time.time(),
    }
