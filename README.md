# Spotifipod

A Raspberry Pi inside a classic iPod: the real click wheel, a 640×480 screen, and an
iPod-style interface for local music, podcasts, news, weather, video and games.

Forked from the amazing work at [dupontgu/retro-ipod-spotify-client](https://github.com/dupontgu/retro-ipod-spotify-client).
The original Spotify client is still in the code but turned off (`SPOTIFY_ENABLED` in
[`frontend/features.py`](frontend/features.py)).

<p>
  <img src="docs/screenshots/framed/menu-ipod.png" width="230" alt="Home menu, iPod theme">
  <img src="docs/screenshots/framed/menu-glass.png" width="230" alt="Home menu, Glass theme">
  <img src="docs/screenshots/framed/menu-spotify.png" width="230" alt="Home menu, Spotify theme">
</p>

## Features

### Music and podcasts
- **Music**: Artists, Albums, Songs and Playlists, read from the music folder (`MUSIC_DIR`). Playlists are `.m3u` files in `PLAYLIST_DIR`; songs listed with another computer's paths are matched to the iPod's copies by file name.
- **Podcasts**: browse the top charts (the top two shows as big artwork tiles) or search Apple's podcast directory, subscribe, and stream episodes, resuming where you left off. No account needed.
- **One thing plays at a time**: starting a song, podcast, video or the vinyl stream stops whatever was playing. **Now Playing** sits at the top of the home menu while something plays.
- **Now Playing screen** with cover art (podcast artwork too) and a classic Mac "Aqua" progress bar in the iPod theme. Turning the wheel slides a volume bar over the progress bar. Selecting the song or episode that's already playing just opens Now Playing.
- **Bluetooth audio**: pair speakers or headphones from the app; the last device reconnects on boot, and all audio follows the connected device. The wheel sets the speaker's own volume, so it gets as loud as it does from a phone.

<p>
  <img src="docs/screenshots/framed/now-playing.png" width="230" alt="Now Playing: a song">
  <img src="docs/screenshots/framed/top-podcasts.png" width="230" alt="Top Podcasts">
  <img src="docs/screenshots/framed/now-playing-podcast.png" width="230" alt="Now Playing: a podcast episode">
</p>

### News
Top stories from BBC News, three per screen with thumbnails. Select a story to read the full
article, scrolled with the wheel. The feed is configurable (`NEWS_FEED`).

<p>
  <img src="docs/screenshots/framed/news.png" width="230" alt="News: top stories">
  <img src="docs/screenshots/framed/news-story.png" width="230" alt="News: a full story">
</p>

### Google
Ask a question and get a short answer from Gemini, with current events looked up on Google
News and Wikipedia first. Type with the wheel (select adds a letter, back deletes, forward
adds a space, play asks) or, with nothing typed, press play and ask out loud through a
Bluetooth speaker's or headset's microphone. The same typing screen and voice search work in
Podcast and YouTube search. Needs a Gemini API key in `~/.config/spotifypod/gemini_key`.

<p>
  <img src="docs/screenshots/framed/google-typing.png" width="230" alt="Typing a question">
  <img src="docs/screenshots/framed/google-answer.png" width="230" alt="Gemini's answer">
</p>

### YouTube
The latest videos from your channels (`YOUTUBE_CHANNELS`, as `@handles` or channel IDs),
played full screen in YouTube's official embedded player. Play/pause pauses, next/previous
skip 10 seconds, the wheel sets the volume and menu closes the video. Shorts are skipped. No
account or API key needed. **Search** finds any video; it needs a YouTube Data API key in
`~/.config/spotifypod/youtube_key`.

### Vinyl Stream
<img src="docs/screenshots/framed/vinyl-stream.png" width="230" align="right" alt="Vinyl Stream">

Opens [Paul's Live Vinyl Stream](https://paulmercur.io/vinyl-streamer/) full screen.
Play/pause swings the tonearm onto the record, which starts the stream, and lifts it off
again. The wheel sets the volume.
<br clear="right">

### Weather, tides and surf
Four pages, switched with next/previous: current conditions, the 7-day forecast, today's tide
chart from the nearest NOAA station, and a 5-day surf forecast. Location comes from the
network; the tide station and surf spot can be pinned in `features.py`.

<p>
  <img src="docs/screenshots/framed/weather-now.png" width="195" alt="Weather now">
  <img src="docs/screenshots/framed/weather-weekly.png" width="195" alt="Weekly forecast">
  <img src="docs/screenshots/framed/weather-tides.png" width="195" alt="Tide chart">
  <img src="docs/screenshots/framed/weather-surf.png" width="195" alt="Surf forecast">
</p>

### Pier Cam
Photos from the Scripps Pier underwater camera, one every daylight hour. The newest shows first; turn the wheel to step back through older ones. The photos come from a small backend on a separate Pi 4 (the Pi Zero can't decode the camera's 1080p stream itself); see [backend/piercam](backend/piercam/README.md).

### Games
Six original games, with best scores saved:

| | |
|:---:|:---:|
| **Sky Guard**: turn the turret with the wheel and stop the parachutists landing. | **Subhunt**: slide the destroyer along the surface and drop depth charges on the subs. |
| <img src="docs/screenshots/framed/skyguard.png" width="230" alt="Sky Guard"> | <img src="docs/screenshots/framed/subhunt.png" width="230" alt="Subhunt"> |
| **Rebound**: a brick-breaker; clear each wall with the paddle. | **Solitaire**: Klondike, draw one; select picks up and drops cards, play sends a card home. |
| <img src="docs/screenshots/framed/rebound.png" width="230" alt="Rebound"> | <img src="docs/screenshots/framed/solitaire.png" width="230" alt="Solitaire"> |
| **Coastline**: a sunset road racer; the car drives itself, the wheel steers. Reach checkpoints for more time. | **Ridge Run**: an endless runner; select jumps (press again for a double jump) over rocks, logs and gaps. Watch for owls. |
| <img src="docs/screenshots/framed/coastline.png" width="230" alt="Coastline"> | <img src="docs/screenshots/framed/ridgerun.png" width="230" alt="Ridge Run"> |

### Settings and system
- **Themes**: iPod (classic white and blue), Glass, and the original Spotify look.
- **Wi-Fi**: scan for and join networks from the app.
- **Bluetooth**: scan, pair, connect and forget devices.
- **Status bar** icons showing Bluetooth and Wi-Fi connections (the battery icon is decorative, as on the classic iPod).
- All settings, scores and podcast positions are saved crash-safely, so they survive a restart, reboot or power loss.

## Controls

| Button | Menus | Playing / video | Games |
|---|---|---|---|
| Wheel | Move up and down | Volume | Aim or move |
| Center | Select | | Fire, launch or pick up |
| Menu | Back | Close | Back |
| Play/pause | | Play or pause; drops or lifts the stylus in Vinyl Stream | Pause, or a game-specific action |
| Next / previous | | Skip; switch weather pages | |

## Repository layout

| Path | What's there |
|---|---|
| [`frontend/`](frontend/) | The iPod app. Start it with `python3 spotifypod.py`; `features.py` holds the settings below |
| `frontend/system/` | Hardware and saved state: Wi-Fi, Bluetooth audio, backlight, voice mic, user settings |
| `frontend/playback/` | The music and podcast players, the music library, the podcast directory, cover art |
| `frontend/pages/` | The screens behind each menu item, starting from the home menu (`home.py`) |
| `frontend/apps/` | Home-menu apps: News, Weather (with tides and surf), YouTube, Vinyl Stream, Pier Cam, Google |
| `frontend/games/` | The wheel games, one module each |
| `frontend/assets/` | Images and the YouTube player page the app loads |
| [`clickwheel/`](clickwheel/) | C program that reads the click wheel and sends button events to the app |
| [`setup/`](setup/) | Rebuilding the iPod on a fresh SD card, plus the backlight and voice-mic services |
| [`backend/piercam/`](backend/piercam/) | Pier Cam capture job and photo API, run on a separate Pi |
| [`docs/`](docs/) | README screenshots and the tool that frames them |

## Hardware
- Raspberry Pi Zero 2 W running Raspberry Pi OS (Bullseye)
- 640×480 LCD, driven by the `fbcp` framebuffer mirror
- The iPod's own click wheel, read by [`clickwheel/click.c`](clickwheel/click.c) through pigpio
- Bluetooth speaker or headphones for audio

## Setup
[`setup/README.md`](setup/README.md) explains how to rebuild the whole iPod on a fresh SD
card: `setup/capture_from_pi.sh` copies everything that matters off a running Pi into
`setup/kit/`, and `setup/install.sh` puts it back on a new one. The kit holds Wi-Fi passwords
and Bluetooth keys, so it is git-ignored. Keep it backed up somewhere private.

## Configuration
Edit [`frontend/features.py`](frontend/features.py):

| Setting | What it does |
|---|---|
| `MUSIC_DIR` | Folder the music library is read from |
| `PLAYLIST_DIR` | Folder of `.m3u` playlists for Music > Playlists |
| `NEWS_FEED`, `NEWS_SOURCE` | RSS feed and name for News |
| `YOUTUBE_CHANNELS` | Channels whose latest videos show in YouTube |
| `TIDE_STATION` | NOAA station ID, or `None` for the nearest |
| `SURF_SPOT` | `(lat, lon, name)`, or `None` for your location |
| `SPOTIFY_ENABLED` | Turns the original Spotify client back on |

Spotify's app keys are never stored in the repo. Set `SPOTIPY_CLIENT_ID` and
`SPOTIPY_CLIENT_SECRET` (and optionally `SPOTIPY_REDIRECT_URI`) in the environment; on the
iPod they go in `/etc/xdg/openbox/environment`. Other keys live in `~/.config/spotifypod/`
on the iPod (`gemini_key`, `youtube_key`, `piercam_key`).
