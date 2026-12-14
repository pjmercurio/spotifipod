"""Feature switches for the iPod app.

SPOTIFY_ENABLED: Spotify playback is blocked for librespot-based players
(librespot-org/librespot#1649), so the Spotify menus are hidden for now and
Artists / Albums / Songs come from the local music folder instead. Set this to
True to bring the Spotify menus (and the startup library sync) back.
"""
SPOTIFY_ENABLED = False

# Local music lives here as  <Artist>/<Album>/<song files>
MUSIC_DIR = "/home/pi/Music/iPod Music"

# Music > Playlists: .m3u / .m3u8 files here (kept outside MUSIC_DIR so the folder
# isn't read as an artist). Each line is a song path, absolute or relative to the file.
PLAYLIST_DIR = "/home/pi/Music/Playlists"

# News: any RSS feed with media:thumbnail images works
NEWS_FEED = "https://feeds.bbci.co.uk/news/rss.xml"
NEWS_SOURCE = "BBC News"

# Weather > Tides / Surf. None = nearest to the iPod's location.
# e.g. TIDE_STATION = "9410230" (La Jolla, Scripps Pier); SURF_SPOT = (32.867, -117.257, "Scripps Pier")
TIDE_STATION = None
SURF_SPOT = None

# YouTube: channels whose latest videos show in the YouTube app (@handles or UC... IDs)
YOUTUBE_CHANNELS = ["@wsl", "@NASA"]

# Pier Cam: hourly daylight photos from the archive on the Pi 4 (backend/piercam).
# The API key goes in ~/.config/spotifypod/piercam_key on the iPod, not here.
PIERCAM_API = "https://piercam.paulmercur.io"
PIERCAM_COUNT = 48

# Google menu item: Gemini answers (key in ~/.config/spotifypod/gemini_key)
# gemini-flash-latest answered but took ~30 s; the lite model answers in about a second
GEMINI_MODEL = "gemini-3.5-flash-lite"
