#!/usr/bin/env python3
"""Take one Pier Cam photo, if it's daylight at the pier. Run hourly (systemd timer).

The Scripps Pier underwater cam's own embed player is opened in Firefox on a
virtual screen (Xvfb). Once the video is playing, one frame is captured with
ffmpeg and saved as

    ~/Pictures/piercam/YYYY-MM/YYYY-MM-DD_HH.jpg

Only the video is captured: the player's logos and controls are hidden with a
user stylesheet. Firefox runs only for the capture (about a minute), so the Pi isn't decoding the
1080p stream the rest of the time.

    capture.py            capture if the sun is up at the pier
    capture.py --force    capture now regardless of daylight
"""
import argparse
import datetime as dt
import math
import os
import shutil
import signal
import subprocess
import sys
import time

CAM_URL = "https://portal.hdontap.com/s/embed/?stream=scripps_pier-underwater-CUST&ratio=16:9&fluid=true"
LAT, LON = 32.8665, -117.2570         # Scripps Pier
MIN_SUN_ELEVATION = 5.0               # degrees; below this the water is too dark to see
DISPLAY = ":88"
WIDTH, HEIGHT = 1280, 720
MAX_WAIT = 150                        # seconds to wait for the video to play
SETTLE = 8                            # extra seconds once it plays, so the player's overlays fade
MIN_BYTES = 40000                     # a frame smaller than this is blank, black or loading
HOME = os.path.expanduser("~/Documents/piercam")        # scripts, key, Firefox's scratch profile
SNAPSHOTS = os.path.expanduser("~/Pictures/piercam")      # the photos, one folder per month
PROFILE = os.path.join(HOME, "capture-profile")

PREFS = """\
user_pref("media.autoplay.default", 0);
user_pref("media.autoplay.blocking_policy", 0);
user_pref("media.volume_scale", "0.0");
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);
user_pref("app.update.enabled", false);
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
"""

# Only the video itself: hide the player's logos, sponsor strip and controls,
# which are page elements drawn over the video.
USER_CONTENT_CSS = """\
@-moz-document domain(portal.hdontap.com) {
  body * { visibility: hidden !important; }
  video { visibility: visible !important; }
  html, body { background: #000 !important; }
}
"""


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def sun_elevation(when_utc, lat=LAT, lon=LON):
    """Solar elevation in degrees (NOAA approximation, good to a fraction of a degree)."""
    doy = when_utc.timetuple().tm_yday
    hour = when_utc.hour + when_utc.minute / 60 + when_utc.second / 3600
    g = 2 * math.pi / 365 * (doy - 1 + (hour - 12) / 24)
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                       - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    solar_min = hour * 60 + eqtime + 4 * lon
    ha = math.radians(solar_min / 4 - 180)
    la = math.radians(lat)
    cos_zen = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    return 90 - math.degrees(math.acos(max(-1.0, min(1.0, cos_zen))))


def spawn(args, env=None):
    return subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)


def kill(proc):
    if proc is None or proc.poll() is not None:
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
            proc.wait(5)
            return
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            continue


def grab(path):
    """One frame of the virtual screen as a JPEG; returns its bytes (b'' on failure)."""
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0",
                    "-video_size", "%dx%d" % (WIDTH, HEIGHT), "-i", DISPLAY, "-frames:v", "1",
                    "-q:v", "3", path], stdin=subprocess.DEVNULL, timeout=30)
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return b""


def capture(out_path):
    xvfb = firefox = None
    tmp = out_path + ".part.jpg"
    try:
        shutil.rmtree(PROFILE, ignore_errors=True)
        os.makedirs(PROFILE)
        with open(os.path.join(PROFILE, "user.js"), "w") as f:
            f.write(PREFS)
        os.makedirs(os.path.join(PROFILE, "chrome"))
        with open(os.path.join(PROFILE, "chrome", "userContent.css"), "w") as f:
            f.write(USER_CONTENT_CSS)
        xvfb = spawn(["Xvfb", DISPLAY, "-screen", "0", "%dx%dx24" % (WIDTH, HEIGHT), "-nolisten", "tcp"])
        time.sleep(1.5)
        env = dict(os.environ, DISPLAY=DISPLAY, GDK_BACKEND="x11", MOZ_ENABLE_WAYLAND="0")
        env.pop("WAYLAND_DISPLAY", None)              # never open on the Pi's own desktop
        firefox = spawn(["nice", "-n", "15", "firefox", "--profile", PROFILE, "--no-remote", "--kiosk",
                         "--width", str(WIDTH), "--height", str(HEIGHT), CAM_URL], env=env)
        log("waiting for the video")
        start, prev, playing_at = time.time(), b"", None
        while time.time() - start < MAX_WAIT:
            time.sleep(4)
            if firefox.poll() is not None:
                raise RuntimeError("firefox exited")
            frame = grab(tmp)
            # playing = a real picture that changes between grabs
            if len(frame) >= MIN_BYTES and prev and frame != prev:
                playing_at = playing_at or time.time()
                if time.time() - playing_at >= SETTLE:
                    break
            prev = frame
        else:
            raise RuntimeError("the video didn't start within %ds" % MAX_WAIT)
        frame = grab(tmp)
        if len(frame) < MIN_BYTES:
            raise RuntimeError("final frame looks blank (%d bytes)" % len(frame))
        os.replace(tmp, out_path)
        log("saved", out_path, "(%d KB, %ds)" % (len(frame) // 1024, time.time() - start))
    finally:
        kill(firefox)
        kill(xvfb)
        shutil.rmtree(PROFILE, ignore_errors=True)
        if os.path.exists(tmp):
            os.remove(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="capture even if it's dark at the pier")
    args = ap.parse_args()
    now = dt.datetime.now()
    elev = sun_elevation(dt.datetime.now(dt.timezone.utc))
    if elev < MIN_SUN_ELEVATION and not args.force:
        log("sun at %.1f degrees, too dark; skipping" % elev)
        return 0
    folder = os.path.join(SNAPSHOTS, now.strftime("%Y-%m"))
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, now.strftime("%Y-%m-%d_%H.jpg"))
    for attempt in (1, 2):
        try:
            capture(out)
            return 0
        except Exception as e:
            log("attempt %d failed: %s" % (attempt, e))
    return 1


if __name__ == "__main__":
    sys.exit(main())
