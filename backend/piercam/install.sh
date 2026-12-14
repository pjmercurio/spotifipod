#!/bin/bash
# Install the Pier Cam capture job and archive API on the Pi 4 (run there as pi, needs sudo).
# Copies everything to ~/Documents/piercam (photos go to ~/Pictures/piercam), installs the systemd units and adds /piercam/ to the
# paulmercur.io nginx site (a backup of the site is saved next to it first).
set -euo pipefail
cd "$(dirname "$0")"
DEST=~/Documents/piercam
mkdir -p "$DEST" ~/Pictures/piercam
if [ "$(pwd -P)" != "$(cd "$DEST" && pwd -P)" ]; then
    cp capture.py piercam_server.py install.sh piercam.service piercam-capture.service piercam-capture.timer \
       nginx-piercam.conf nginx-piercam-subdomain.conf README.md "$DEST/" 2>/dev/null || true
fi
sudo cp piercam.service piercam-capture.service piercam-capture.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now piercam.service piercam-capture.timer

SITE=/etc/nginx/sites-available/paulmercur.io
if ! grep -q "location /piercam/" "$SITE"; then
    sudo cp "$SITE" "$SITE.before-piercam"
    # insert the route just before the catch-all "location / {"
    sudo python3 - "$SITE" nginx-piercam.conf <<'PY'
import sys
site, snippet = sys.argv[1], open(sys.argv[2]).read()
s = open(site).read()
marker = "    location / {"
assert s.count(marker) == 1, "couldn't find the catch-all location"
open(site, "w").write(s.replace(marker, snippet + marker))
PY
    if ! sudo nginx -t; then
        sudo cp "$SITE.before-piercam" "$SITE"
        echo "nginx config test failed; restored the original" >&2
        exit 1
    fi
    sudo systemctl reload nginx
fi
# piercam.paulmercur.io (needs a matching public hostname on the Cloudflare tunnel)
SUB=/etc/nginx/sites-available/piercam.paulmercur.io
sudo cp nginx-piercam-subdomain.conf "$SUB"
sudo ln -sf "$SUB" /etc/nginx/sites-enabled/piercam.paulmercur.io
if ! sudo nginx -t; then
    sudo rm /etc/nginx/sites-enabled/piercam.paulmercur.io
    echo "nginx config test failed; left the subdomain site disabled" >&2
    exit 1
fi
sudo systemctl reload nginx
echo "installed. key: ~/Documents/piercam/key, photos: ~/Pictures/piercam"
