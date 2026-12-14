#!/bin/bash
# Run on the Mac. Copies everything that makes the iPod work from the Pi into
# setup/kit/, so install.sh can rebuild it on a fresh SD card.
# Safe to rerun any time; it only reads from the Pi.
#
#   ./setup/capture_from_pi.sh [pi@192.168.68.67]
#
# setup/kit/private/ gets Wi-Fi passwords, Bluetooth pairing keys and old
# Spotify app keys. It is git-ignored (the whole kit is): keep it private.
set -euo pipefail

PI="${1:-pi@192.168.68.67}"
HERE="$(cd "$(dirname "$0")" && pwd)"
KIT="$HERE/kit"
SSH=(ssh -o BatchMode=yes "$PI")

echo "Capturing from $PI into $KIT"
rm -rf "$KIT.new"
mkdir -p "$KIT.new/system" "$KIT.new/home" "$KIT.new/private"

# 1. The app (code, clickwheel source, images, sounds). No caches, tokens or backups.
"${SSH[@]}" 'cd ~ && tar czf - \
    --exclude="__pycache__" --exclude="*.pyc" --exclude="*.bak*" --exclude=".cache*" \
    --exclude="frontend/backup" --exclude="clickwheel/click" --exclude="dump.rdb" \
    retro-ipod-spotify-client' > "$KIT.new/app.tgz"

# 2. Programs and libraries built by hand: screen driver (fbcp), pigpio (clickwheel),
#    WiringPi, bcm2835, their Python modules. spotifyd is left out (Spotify is off).
"${SSH[@]}" 'sudo tar czf - -C /usr/local --exclude=bin/spotifyd bin lib include sbin' > "$KIT.new/usr-local.tgz"

# 3. System config (paths kept as on the Pi).
SYSTEM_FILES="
/boot/config.txt
/etc/rc.local
/etc/xdg/openbox/autostart
/etc/systemd/system/clickwheel.service
/etc/systemd/system/getty@tty1.service.d/autologin.conf
/etc/systemd/system/getty@tty1.service.d/noclear.conf
/etc/systemd/system/rc-local.service.d/ttyoutput.conf
/etc/pulse/default.pa
/etc/bluetooth/main.conf
/etc/dhcpcd.conf
/etc/dphys-swapfile
/etc/asound.conf
/etc/timezone
/etc/default/locale
"
"${SSH[@]}" "sudo tar czf - $(echo $SYSTEM_FILES)" | tar xzf - -C "$KIT.new/system"

# 4. Files in /home/pi.
"${SSH[@]}" 'cd ~ && tar czf - .bash_profile .xinitrc restart_app.sh pictures \
    .surf/piercam.html .surf/script.js .surf/styles \
    .config/systemd/user/bt-reconnect.service \
    .config/spotifypod/settings.json .config/spotifypod/podcasts.json .config/spotifypod/last_bt_device \
    2>/dev/null' | tar xzf - -C "$KIT.new/home"

# 5. Private: Wi-Fi networks and passwords, Bluetooth pairings, old Spotify keys.
"${SSH[@]}" 'sudo tar czf - /etc/wpa_supplicant/wpa_supplicant.conf /var/lib/bluetooth \
    /etc/xdg/openbox/environment /home/pi/.config/autostart /home/pi/.config/spotifypod/piercam_key /home/pi/.config/spotifypod/gemini_key /home/pi/.config/spotifypod/youtube_key 2>/dev/null' > "$KIT.new/private/private.tgz"
chmod 700 "$KIT.new/private"; chmod 600 "$KIT.new/private/private.tgz"

# 6. Record what was captured.
"${SSH[@]}" 'echo "captured: $(date)"; grep PRETTY_NAME /etc/os-release; uname -m;
    echo "pip: $(pip3 list --user 2>/dev/null | tail -n +3 | tr -s " " | tr "\n" ";")"' > "$KIT.new/CAPTURED.txt"

rm -rf "$KIT"; mv "$KIT.new" "$KIT"
cp "$HERE/install.sh" "$KIT/install.sh"

# Keep the Mac repo's code in step with the Pi (the Pi is where it runs).
tar xzf "$KIT/app.tgz" -C "$HERE/.." --strip-components=1 \
    retro-ipod-spotify-client/frontend retro-ipod-spotify-client/clickwheel/click.c

du -sh "$KIT"
echo "Done. Kit is in $KIT"
