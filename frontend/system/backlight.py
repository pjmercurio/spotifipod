"""The LCD backlight: GPIO 18, the BL pin of the Waveshare 2" ST7789 screen.

Brightness uses the Pi's hardware PWM on that pin (channel 0), which needs
"dtoverlay=pwm,pin=18,func=2" in /boot/config.txt, and "dtparam=audio=off"
(the analog audio driver shares the PWM hardware). The duty cycle sets the
brightness; 0 is dark. The gpio group can write the PWM files, so no root.
setup/backlight/ipod-backlight-init lights it at full early in boot; the app
then applies the saved brightness.

Without the overlay (or on a computer) it falls back to plain on/off with
raspi-gpio, or does nothing if that's missing too. The click wheel (GPIO 23,
5, 26) and the display driver fbcp (DC 25, RST 27) don't touch this pin.
"""
import os
import subprocess
import threading
import time

PIN = 18
PWM_CHIP = "/sys/class/pwm/pwmchip0"
PWM = PWM_CHIP + "/pwm0"
PERIOD_NS = 100000          # 10 kHz: no visible flicker
TIMEOUTS = [(2, "2 sec"), (5, "5 sec"), (10, "10 sec"), (30, "30 sec"), (60, "1 min")]
DEFAULT_TIMEOUT = 60
LEVELS = [(10, "10%"), (25, "25%"), (50, "50%"), (75, "75%"), (100, "100%")]
DEFAULT_LEVEL = 100

_on = True
_lock = threading.Lock()
_claimed = False


def _reclaim():
    """Release and re-export the PWM channel once per app run. The click
    wheel's pigpio library puts the PWM block in "serialiser" mode when it
    starts, which ignores the duty cycle and makes the backlight flicker;
    exporting the channel again puts it back in normal PWM mode."""
    global _claimed
    _claimed = True
    try:
        if os.path.isdir(PWM):
            _write_file(PWM_CHIP + "/unexport", 0)
    except OSError as e:
        print(f"backlight PWM: {e}")


def _write_file(path, value):
    with open(path, "w") as f:
        f.write(str(value))


def _pwm_ready():
    """True once PWM channel 0 is exported, has its period and is enabled."""
    if not os.path.isdir(PWM_CHIP):
        return False
    if not _claimed:
        _reclaim()
    try:
        fresh = not os.path.isdir(PWM)
        if fresh:
            _write_file(PWM_CHIP + "/export", 0)
            # udev gives the gpio group write access a moment after export
            for _ in range(40):
                if os.access(PWM + "/period", os.W_OK) and os.access(PWM + "/enable", os.W_OK):
                    break
                time.sleep(0.05)
        with open(PWM + "/period") as f:
            if int(f.read().strip() or 0) != PERIOD_NS:
                _write_file(PWM + "/duty_cycle", 0)      # must stay <= period
                _write_file(PWM + "/period", PERIOD_NS)
        with open(PWM + "/enable") as f:
            enabled = f.read().strip() == "1"
        if fresh and enabled:
            # Linux remembers "on" across unexport, so a plain "on" would be
            # skipped and the hardware left off: switch off, then on.
            _write_file(PWM + "/enable", 0)
            enabled = False
        if not enabled:
            _write_file(PWM + "/enable", 1)
        return True
    except (OSError, ValueError) as e:
        print(f"backlight PWM: {e}")
        return False


def _apply():
    """Show the current state: saved brightness when on, dark when off."""
    pct = level() if _on else 0
    if _pwm_ready():
        try:
            _write_file(PWM + "/duty_cycle", PERIOD_NS * pct // 100)
            return
        except OSError as e:
            print(f"backlight PWM: {e}")
    if os.path.isdir(PWM_CHIP):
        return      # pin belongs to PWM: driving it with raspi-gpio would undo that
    try:
        subprocess.run(["raspi-gpio", "set", str(PIN), "op", "dh" if pct else "dl"],
                       timeout=2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"backlight: {e}")


def on():
    global _on
    with _lock:
        _on = True
        _apply()


def off():
    global _on
    with _lock:
        _on = False
        _apply()


def is_on():
    return _on


def has_brightness():
    """True when brightness can be set (PWM active), not just on/off."""
    return os.path.isdir(PWM_CHIP)


def level():
    """Saved brightness in percent."""
    from system import settings
    value = settings.get("backlight_level")
    return value if value in dict(LEVELS) else DEFAULT_LEVEL


def set_level(pct):
    from system import settings
    settings.set("backlight_level", pct)
    with _lock:
        if _on:
            _apply()


def timeout_seconds():
    """Seconds without input before the screen sleeps."""
    from system import settings
    value = settings.get("screen_timeout")
    return value if value in dict(TIMEOUTS) else DEFAULT_TIMEOUT
