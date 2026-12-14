# One-time Spotify login for the iPod. Run: python3 spotify_login.py
# Prints a link: open it on any computer, log in, then paste back the
# address the browser ends up on (that page will fail to load; that is expected).
# Needs SPOTIPY_CLIENT_ID and SPOTIPY_CLIENT_SECRET in the environment
# (on the iPod: source /etc/xdg/openbox/environment first).
# Reads the scope from spotify_manager.py as text, so the app's background
# polling thread does not start.
import ast
import os
import sys
import spotipy
from spotipy.oauth2 import SpotifyOAuth

tree = ast.parse(open("spotify_manager.py").read())
vals = {}
for node in tree.body:
    if (isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "scope"):
        vals["scope"] = ast.literal_eval(node.value)

client_id = os.environ.get("SPOTIPY_CLIENT_ID")
client_secret = os.environ.get("SPOTIPY_CLIENT_SECRET")
if not (client_id and client_secret):
    sys.exit("Set SPOTIPY_CLIENT_ID and SPOTIPY_CLIENT_SECRET first, e.g.\n"
             "  set -a; . /etc/xdg/openbox/environment; set +a")
redirect_url = os.environ.get("SPOTIPY_REDIRECT_URI", "http://127.0.0.1:8888/callback")

am = SpotifyOAuth(client_id=client_id, client_secret=client_secret,
                  redirect_uri=redirect_url, scope=vals["scope"],
                  open_browser=False, cache_path=".cache")
am.get_access_token(am.get_auth_response(), check_cache=False)
me = spotipy.Spotify(auth_manager=am).current_user()
print("\nLogged in to Spotify as:", me.get("display_name") or me.get("id"))
print("Saved token to .cache. Now reboot the iPod: sudo reboot")
