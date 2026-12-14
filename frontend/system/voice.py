"""Record a spoken question from the Bluetooth speaker's or headset's microphone.

The microphone is reached through the hands-free profile (HFP), which bluez-alsa
handles (PulseAudio 14 can't): bluealsa runs as `bluealsa -p hfp-ag` and its ALSA
plugin records from bluealsa:DEV=<mac>,PROFILE=sco. Call audio is 8 kHz mono,
plenty for speech. Music is paused while recording, since the speaker drops to
call quality while the mic is open.
"""
import os
import re
import shutil
import signal
import subprocess
import time

from system import bt_audio

WAV = "/tmp/spotifypod-voice.wav"
MAX_SECONDS = 10

_proc = None
_started = 0.0
error = ""


def device():
    """MAC address of the connected Bluetooth audio device, or None."""
    try:
        sink = bt_audio._default_sink() or ""
    except Exception:
        return None
    m = re.match(r"bluez_sink\.([0-9A-F_]{17})\.", sink)
    return m.group(1).replace("_", ":") if m else None


def available():
    """'' when voice input can work, else the reason it can't."""
    if not shutil.which("arecord"):
        return "Recording isn't installed."
    if subprocess.run(["systemctl", "is-active", "--quiet", "bluealsa"]).returncode != 0:
        return "Bluetooth mic support (bluealsa) isn't running."
    if not device():
        return "Connect Bluetooth headphones or a speaker with a mic."
    return ""


def recording():
    return _proc is not None and _proc.poll() is None


def seconds():
    return time.time() - _started if recording() else 0.0


def start():
    """Start recording; returns '' or an error message."""
    global _proc, _started, error
    stop()
    error = available()
    if error:
        return error
    try:
        os.remove(WAV)
    except OSError:
        pass
    pcm = "bluealsa:DEV=%s,PROFILE=sco" % device()
    _proc = subprocess.Popen(["arecord", "-q", "-D", pcm, "-f", "S16_LE", "-c", "1", "-r", "8000",
                              "-d", str(MAX_SECONDS), WAV],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    _started = time.time()
    return ""


_resume_music = False


def begin():
    """Pause the music and start recording; returns '' or an error message."""
    global _resume_music
    import spotify_manager
    np = spotify_manager.DATASTORE.now_playing
    _resume_music = bool(np and np.get("is_playing"))
    if _resume_music:
        spotify_manager.toggle_play()     # the speaker drops to call quality while the mic is open
    err = start()
    if err:
        end()
    return err


def end():
    """Stop recording, resume the music, and return the WAV bytes or None."""
    global _resume_music
    wav = stop()
    if _resume_music:
        _resume_music = False
        import spotify_manager
        spotify_manager.run_async(spotify_manager.toggle_play)
    return wav


def stop():
    """Stop recording (if it is) and return the WAV bytes, or None."""
    global _proc, error
    p, _proc = _proc, None
    if p is None:
        return None
    if p.poll() is None:
        p.send_signal(signal.SIGINT)        # arecord finishes the WAV header on SIGINT
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
    err = (p.stderr.read() or b"").decode(errors="replace").strip() if p.stderr else ""
    try:
        with open(WAV, "rb") as f:
            data = f.read()
    except OSError:
        data = b""
    if len(data) < 8000:                     # under half a second of sound
        error = "Didn't hear anything." if not err else "The mic didn't start: " + err.splitlines()[-1][:80]
        return None
    return data
