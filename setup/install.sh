#!/bin/bash
# Run on a FRESH Raspberry Pi OS (Legacy, Bullseye, 32-bit, Lite) as user pi,
# from inside the copied kit folder:
#
#   cd ~/kit && bash install.sh
#
# Rebuilds the iPod exactly as captured by capture_from_pi.sh, then asks to reboot.
# Rerunnable: every step overwrites rather than appends.
set -euo pipefail

KIT="$(cd "$(dirname "$0")" && pwd)"
STAMP="$(date +%Y-%m-%d-%H%M)"
step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

# --- checks -----------------------------------------------------------------
[ "$(id -un)" = "pi" ] || { echo "Run this as user pi."; exit 1; }
grep -q 'VERSION_CODENAME=bullseye' /etc/os-release || {
    echo "This kit was made on Raspberry Pi OS Bullseye (Legacy). Found:"; grep PRETTY_NAME /etc/os-release
    read -rp "Continue anyway? [y/N] " a; [ "$a" = y ] || exit 1; }
[ "$(uname -m)" = "armv7l" ] || echo "Note: kit was made on 32-bit (armv7l); this is $(uname -m)."
for f in app.tgz usr-local.tgz system home; do
    [ -e "$KIT/$f" ] || { echo "Missing $KIT/$f - copy the whole kit folder."; exit 1; }
done

# --- 1. packages --------------------------------------------------------------
step "Installing packages (takes a while)"
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    xorg openbox x11-xserver-utils feh scrot \
    python3-tk python3-pil python3-pil.imagetk python3-numpy python3-requests python3-pip \
    mpv pulseaudio pulseaudio-module-bluetooth bluez bluez-tools pi-bluetooth \
    redis-server surf \
    gstreamer1.0-libav gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-gl \
    build-essential git rsync htop

step "Installing Python packages"
pip3 install --user spotipy==2.22.1 redis==4.4.2

# --- 2. hand-built programs (screen driver, clickwheel library) -----------------
step "Restoring /usr/local (fbcp screen driver, pigpio, WiringPi, bcm2835)"
sudo tar xzf "$KIT/usr-local.tgz" -C /usr/local
sudo ldconfig

# --- 3. the app ---------------------------------------------------------------
step "Installing the iPod app"
if [ -d ~/retro-ipod-spotify-client ]; then
    mv ~/retro-ipod-spotify-client ~/retro-ipod-spotify-client.old-$STAMP
fi
tar xzf "$KIT/app.tgz" -C ~
( cd ~/retro-ipod-spotify-client/clickwheel && gcc -Wall -pthread -o click click.c -lpigpio -lrt )

# --- 4. system config ---------------------------------------------------------
step "Copying system settings"
cd "$KIT/system"
find . -type f | while read -r f; do
    dest="/${f#./}"
    [ -f "$dest" ] && sudo cp -p "$dest" "$dest.before-ipod-$STAMP"
    sudo install -D -m 644 -o root -g root "$f" "$dest"
done
sudo chmod 755 /etc/rc.local
cd "$KIT"

# Boot to the console with pi logged in (startx comes from .bash_profile), not a desktop.
sudo systemctl set-default multi-user.target
# Don't hold up boot waiting for the network (startup works offline).
sudo rm -f /etc/systemd/system/dhcpcd.service.d/wait.conf
sudo systemctl enable clickwheel.service
sudo systemctl disable bluetooth-auto-connect.service pi-btaudio.service 2>/dev/null || true
sudo usermod -aG audio,video,input,bluetooth,netdev,gpio,spi,i2c pi
sudo timedatectl set-timezone "$(cat /etc/timezone)"
sudo dphys-swapfile setup && sudo dphys-swapfile swapon || true

# --- 5. files in /home/pi -------------------------------------------------------
step "Copying home folder files"
cp -a "$KIT/home/." ~/
chmod +x ~/restart_app.sh
mkdir -p ~/.config/systemd/user/default.target.wants ~/"Music/iPod Music"
ln -sf ../bt-reconnect.service ~/.config/systemd/user/default.target.wants/bt-reconnect.service
ln -sf /usr/lib/systemd/user/pulseaudio.service ~/.config/systemd/user/default.target.wants/pulseaudio.service

# --- 6. private (Wi-Fi passwords, Bluetooth pairings) -----------------------------
if [ -f "$KIT/private/private.tgz" ]; then
    step "Restoring Wi-Fi networks and Bluetooth pairings"
    sudo systemctl stop bluetooth || true
    [ -f /etc/wpa_supplicant/wpa_supplicant.conf ] && \
        sudo cp -p /etc/wpa_supplicant/wpa_supplicant.conf /etc/wpa_supplicant/wpa_supplicant.conf.before-ipod-$STAMP
    sudo tar xzpf "$KIT/private/private.tgz" -C /
    sudo chmod 600 /etc/wpa_supplicant/wpa_supplicant.conf
    sudo chown -R pi:pi /home/pi/.config
    sudo systemctl start bluetooth || true
    echo "Pairings only work on the same Pi board (they're tied to its Bluetooth chip)."
else
    echo "No private/private.tgz: add Wi-Fi in Settings > Wi-Fi and pair the speaker in Settings > Bluetooth."
fi

sudo chown -R pi:pi /home/pi
step "Done"
echo "Copy your music into ~/Music/iPod Music/<Artist>/<Album>/ (it's not in the kit)."
read -rp "Reboot now? [Y/n] " a
[ "$a" = n ] || sudo reboot
