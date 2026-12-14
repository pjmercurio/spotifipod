# Pier Cam backend

Runs on a Raspberry Pi 4 (the one that serves paulmercur.io). Once an hour, while
the sun is up at Scripps Pier, it opens the underwater cam's official embed player
in Firefox on a virtual screen (Xvfb), waits for the video to play, saves one frame
and closes Firefox again. The iPod's Pier Cam app downloads the recent photos.

Why not on the iPod: the cam only comes in 1080p, which the Pi Zero 2 W can't
decode. Even the Pi 4 can't keep it playing in software, so it only runs the
player for about a minute per photo.

## Files

| File | What it does |
|---|---|
| `capture.py` | Takes one photo if the sun is above 5° at the pier (`--force` to capture anyway). Saves `~/Pictures/piercam/YYYY-MM/YYYY-MM-DD_HH.jpg`. |
| `piercam_server.py` | The API, on 127.0.0.1:8770. |
| `piercam.service` | Runs the API. |
| `piercam-capture.service`, `piercam-capture.timer` | Run `capture.py` at 2 minutes past every hour. |
| `nginx-piercam.conf` | The `/piercam/` route added to the paulmercur.io nginx site. |
| `nginx-piercam-subdomain.conf` | The `piercam.paulmercur.io` site: the same API at the root. |
| `install.sh` | Copies everything to `~/Documents/piercam`, installs the units and adds the nginx route (backing up the site file first). |

Needs `firefox`, `Xvfb`, `ffmpeg` and Python 3 with Pillow (all in Raspberry Pi OS Bookworm).

## API

The API is at `https://piercam.paulmercur.io/` (for example `/latest`), and also at
`https://paulmercur.io/piercam/` (for example `/piercam/latest`). The subdomain needs a public
hostname on the Cloudflare tunnel: `piercam.paulmercur.io` → `http://localhost:80`.

Every request needs the key from `~/Documents/piercam/key` (created on first run), as
`?key=KEY` or an `X-Piercam-Key` header. Without it the answer is 403.

| Request | Returns |
|---|---|
| `GET /latest?count=N` | The newest N photos (1–500, default 1), newest first: `{"images": [{"name", "time", "url", "bytes"}], "more": true}` |
| `GET /latest?count=N&before=YYYY-MM-DD_HH` | The N photos just older than that one: the next page. `more` says whether there are older ones still. |
| `GET /latest.jpg` | The newest photo |
| `GET /image/YYYY-MM/YYYY-MM-DD_HH.jpg` | One photo |
| `GET /months` | Each month with photos, and how many |

Add `w=640` (any width) to an image request to get it scaled down.

## On the iPod

Put the key in `~/.config/spotifypod/piercam_key`. `PIERCAM_API` and
`PIERCAM_COUNT` in `frontend/features.py` set the address and how many recent
photos to offer.

## Useful commands (on the Pi 4)

```bash
python3 ~/Documents/piercam/capture.py --force
```

```bash
journalctl -u piercam-capture -n 20
```

```bash
systemctl list-timers piercam-capture.timer
```
