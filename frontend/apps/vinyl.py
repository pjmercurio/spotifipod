"""Vinyl Stream: Paul's live vinyl stream page (paulmercur.io/vinyl-streamer), full-screen.

Play/pause makes a real mouse drag on the page's tonearm (X11 XTest, in a separate
process), so the arm swings and the record spins exactly as if dragged by hand, and
mpv plays the stream's audio (the same player as the music). The page's own player
stays silent: WebKit on the Pi never gets a live stream past its initial buffering.
surf also injects ~/.surf/script.js (setup/surf-vinyl.js) to tidy the page, but only
once a page finishes loading, which a live stream page may never do.
"""
import os
import subprocess
import sys
import threading
import time

from apps import youtube

URL = "https://paulmercur.io/vinyl-streamer/"
MIN_FREE_MB = 50

_proc = None
error = ""


def open_page():
    global _proc, error
    close()
    from playback import music_player
    from playback import podcast_player
    podcast_player.stop()
    music_player.stop()
    music_player.stop_all_players()
    youtube.stop()
    error = ""
    env = dict(os.environ, DISPLAY=":0")
    _proc = subprocess.Popen(["surf", "-F", "-K", "-S", "-b", URL], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env=env, start_new_session=True)
    threading.Thread(target=_guard, args=(_proc,), daemon=True).start()


def _guard(proc):
    global error
    while proc.poll() is None and _proc is proc:
        for name in ("surf", "WebKitWebProces", "WebKitNetworkPr"):
            for pid in subprocess.run(["pgrep", "-x", name], capture_output=True, text=True).stdout.split():
                try:
                    with open("/proc/%s/oom_score_adj" % pid, "w") as f:
                        f.write("1000")
                except OSError:
                    pass
        _mute_page()
        if youtube._mem_available_mb() < MIN_FREE_MB:
            error = "Not enough memory"
            close()
            return
        time.sleep(2)


def close():
    global _proc, down
    down = False
    _stop_audio()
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
        subprocess.run(["pkill", "-x", "WebKitWebProces"], stderr=subprocess.DEVNULL)
        subprocess.run(["pkill", "-x", "WebKitNetworkPr"], stderr=subprocess.DEVNULL)


def is_open():
    return _proc is not None and _proc.poll() is None


_x = None
down = False

# Where the tonearm's pivot sits on the 640x480 screen. Grabbing it there works with
# the arm up or down, since the arm turns around this point.
PIVOT = (490, 72)
DRAG_PX = 140          # the page turns the arm 1 degree per 7 px dragged: 140 px = 20 degrees


def _xlib():
    global _x
    import ctypes
    if _x is None:
        x11 = ctypes.CDLL("libX11.so.6")
        xtst = ctypes.CDLL("libXtst.so.6")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XFlush.argtypes = [ctypes.c_void_p]
        xtst.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
        xtst.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        dpy = x11.XOpenDisplay(b":0")
        if not dpy:
            raise RuntimeError("no X display")
        _x = (x11, xtst, dpy)
    return _x


def _drag(dx):
    """A real mouse drag from the tonearm's pivot, dx pixels sideways, then the pointer
    is parked in the corner. Real input counts as a user action, so audio may start."""
    x11, xtst, dpy = _xlib()
    x, y = PIVOT

    def move(px):
        xtst.XTestFakeMotionEvent(dpy, -1, int(px), y, 0)
        x11.XFlush(dpy)

    move(x)
    time.sleep(0.05)
    xtst.XTestFakeButtonEvent(dpy, 1, 1, 0)
    x11.XFlush(dpy)
    steps = 14
    for i in range(1, steps + 1):
        time.sleep(0.03)
        move(x + dx * i / steps)
    time.sleep(0.05)
    xtst.XTestFakeButtonEvent(dpy, 1, 0, 0)
    xtst.XTestFakeMotionEvent(dpy, -1, 639, 479, 0)
    x11.XFlush(dpy)


STREAM_URL = "https://paulmercur.io/stream/stream"
_audio = None


def _start_audio():
    """The stream's sound comes from mpv (like the music), not the page: WebKit on the Pi
    never gets a live stream past its initial buffering, so the page's own player stays
    silent. mpv's socket name lets music_player.stop_all_players() stop it too."""
    global _audio
    _stop_audio()
    from playback import music_player
    _audio = subprocess.Popen(["mpv", "--no-video", "--no-terminal", "--ao=pulse", "--idle=no",
                               "--cache=yes", "--demuxer-max-bytes=2MiB",
                               "--input-ipc-server=/tmp/spotifypod-vinyl", STREAM_URL],
                              env=music_player._env(), stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, start_new_session=True)


def _stop_audio():
    global _audio
    a, _audio = _audio, None
    if a is not None and a.poll() is None:
        a.terminate()
        try:
            a.wait(timeout=3)
        except Exception:
            a.kill()


def audio_playing():
    return _audio is not None and _audio.poll() is None


def _mute_page():
    """If the page's own player ever does start, keep it silent so it can't double up."""
    out = subprocess.run(["pactl", "list", "sink-inputs"], capture_output=True, text=True).stdout
    for block in out.split("Sink Input #")[1:]:
        if 'application.name = "surf"' in block:
            subprocess.run(["pactl", "set-sink-input-mute", block.split()[0], "1"],
                           stderr=subprocess.DEVNULL)


def toggle_arm():
    """Drop the stylus on the record (the stream plays) or lift it off."""
    global down
    if not is_open():
        return
    down = not down
    if down:
        _start_audio()
    else:
        _stop_audio()
    # in its own process: X calls from inside the app once deadlocked tkinter
    # run as "python3 -m apps.vinyl" from frontend/ so its imports resolve
    subprocess.Popen([sys.executable, "-m", "apps.vinyl", "drag", str(-DRAG_PX if down else DRAG_PX)],
                     cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, DISPLAY=":0"))


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "drag":
    _drag(int(sys.argv[2]))
