"""Feature switches for the iPod app.

SPOTIFY_ENABLED: Spotify playback is blocked for librespot-based players
(librespot-org/librespot#1649), so the Spotify menus are hidden for now and
Artists / Albums / Songs come from the local music folder instead. Set this to
True to bring the Spotify menus (and the startup library sync) back.
"""
SPOTIFY_ENABLED = False

# Local music lives here as  <Artist>/<Album>/<song files>
MUSIC_DIR = "/home/pi/Music/iPod Music"

# News: any RSS feed with media:thumbnail images works
NEWS_FEED = "https://feeds.bbci.co.uk/news/rss.xml"
NEWS_SOURCE = "BBC News"

# Weather > Tides / Surf. None = nearest to the iPod's location.
# e.g. TIDE_STATION = "9410230" (La Jolla, Scripps Pier); SURF_SPOT = (32.867, -117.257, "Scripps Pier")
TIDE_STATION = None
SURF_SPOT = None

# YouTube: channels whose latest videos show in the YouTube app (@handles or UC... IDs)
YOUTUBE_CHANNELS = ["@wsl", "@NASA"]
