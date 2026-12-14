#!/bin/bash
# Voice search: record from a Bluetooth headset/speaker mic (hands-free profile).
# PulseAudio 14 can't open HFP mics, so bluez-alsa does (hfp-ag only; PulseAudio
# keeps A2DP music). Run on the iPod as pi; takes ~10 minutes on a Pi Zero 2.
set -e
sudo apt-get install -y --no-install-recommends git automake autoconf libtool pkg-config \
    libasound2-dev libbluetooth-dev libdbus-1-dev libglib2.0-dev libsbc-dev
mkdir -p ~/src && cd ~/src
[ -d bluez-alsa ] || git clone --depth 1 --branch v4.3.1 https://github.com/arkq/bluez-alsa.git
cd bluez-alsa && autoreconf --install && mkdir -p build && cd build
../configure --enable-systemd --with-systemdbluealsaargs="-p hfp-ag"
make -j2 && sudo make install
# the Pi's Broadcom chip sends call audio to its PCM pins unless told otherwise
sudo cp "$(dirname "$0")/bt-sco-over-hci.service" /etc/systemd/system/ 2>/dev/null || \
    sudo cp ~/retro-ipod-spotify-client/setup/voice/bt-sco-over-hci.service /etc/systemd/system/
sudo systemctl reload dbus
sudo systemctl daemon-reload
sudo systemctl enable --now bt-sco-over-hci.service bluealsa.service
echo "Done. Reconnect the Bluetooth device so it sets up its hands-free (mic) link."
