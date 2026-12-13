# Rebuilding the iPod on a fresh SD card

This rebuilds the Pi exactly as it runs now: the app, themes, games, Pier Cam,
screen driver, clickwheel, Bluetooth reconnect, Wi-Fi networks and settings.
Your music is the one thing it doesn't include: copy that over separately (step 6).

## What's in `setup/`

| File | What it does |
|---|---|
| `capture_from_pi.sh` | Run on the Mac. Copies everything that matters from the Pi into `setup/kit/`. Rerun after any change to keep the kit current. It only reads from the Pi. |
| `install.sh` | Run on the new Pi. Installs packages and puts every file back. |
| `kit/` | Made by the capture. **Git-ignored**, because it holds Wi-Fi passwords, Bluetooth pairing keys and built programs. Back it up somewhere private (not GitHub). |

What the kit holds:

- `app.tgz`: the iPod app (`~/retro-ipod-spotify-client`): code, clickwheel source, images, sounds.
- `usr-local.tgz`: hand-built programs that are no longer downloadable as-is:
  - the **fbcp** screen driver, which mirrors HDMI to the little LCD
  - **pigpio**, which the clickwheel uses, plus WiringPi and bcm2835
- `system/`: boot screen settings (`/boot/config.txt`), auto-login, X/openbox startup, the clickwheel service, audio, Bluetooth, DNS and swap settings.
- `home/`: startup scripts, the boot splash, Pier Cam files, the Bluetooth-reconnect service, and your iPod settings:
  - theme, home page items, game best scores
  - podcast subscriptions and listening positions
  - last speaker
- `private/private.tgz`: saved Wi-Fi networks with passwords, Bluetooth pairings (the Bose), and the old Spotify app keys.

## Steps

1. **Refresh the kit** (on the Mac, with the old Pi still running):
   ```bash
   ./setup/capture_from_pi.sh
   ```
   If the old card is dead, use the last kit you captured.

2. **Flash the new card** with Raspberry Pi Imager:
   - OS: *Raspberry Pi OS (other) → Raspberry Pi OS (Legacy, 32-bit) Lite*, which is Debian **Bullseye**. The kit's programs were built for it; newer releases (Bookworm and later) won't run them.
   - In the Imager's settings (gear icon):
     - hostname `raspberrypi`
     - username `pi` with a password of your choice
     - your home Wi-Fi
     - **enable SSH**
3. **Boot the Pi** with the new card and wait about 2 minutes. The screen will just show a console for now.
4. **Copy the kit over** (on the Mac):
   ```bash
   rsync -a setup/kit/ pi@raspberrypi.local:kit/
   ```
   If `raspberrypi.local` isn't found, use the Pi's IP address from your router.
5. **Run the installer** (about 20–30 minutes on a Zero 2 W):
   ```bash
   ssh pi@raspberrypi.local
   ```
   ```bash
   cd ~/kit && bash install.sh
   ```
   It asks to reboot at the end. After the reboot you should see the splash, then the iPod menu.
6. **Copy your music** into `~/Music/iPod Music/<Artist>/<Album>/` as you did before. For example, from the Mac:
   ```bash
   rsync -a --progress ~/path/to/iPod\ Music/ "pi@raspberrypi.local:Music/iPod Music/"
   ```
   Restart the app or reboot, and the music index rebuilds on its own.

## Good to know

- **Same Pi board:** Wi-Fi networks and the Bose pairing come back as they were.
  **Different board:** the Bluetooth pairing won't carry over, because it's tied to the board's chip. Pair again in Settings → Bluetooth. Wi-Fi still works.
- **Rerunning `install.sh`** is safe. Files it replaces are kept next to the new ones with a `.before-ipod-<date>` suffix. An existing app folder is renamed to `retro-ipod-spotify-client.old-<date>`.
- **Spotify** stays off (`features.py`: `SPOTIFY_ENABLED = False`). The `spotifyd` program isn't in the kit.
- **The screen driver's original build settings were lost** when the setup downloads were cleared. The kit's copy of the built `fbcp` is what keeps the screen working, so keep the kit backed up.
- **Useful commands on the Pi:**
  - `~/restart_app.sh`: restart the app
  - `tail -f /tmp/spotifypod.log`: app log
  - `sudo systemctl restart clickwheel`: restart the wheel
