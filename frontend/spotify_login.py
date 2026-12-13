# One-time Spotify login for the iPod. Run: python3 spotify_login.py
# Prints a link: open it on any computer, log in, then paste back the
# address the browser ends up on (that page will fail to load; that is expected).
# Reads settings from spotify_manager.py as text, so the app's background
# polling thread does not start.
import ast
import spotipy
from spotipy.oauth2 import SpotifyOAuth

tree = ast.parse(open("spotify_manager.py").read())
vals = {}
for node in tree.body:
    if (isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in ("client_id", "client_secret", "redirect_url", "scope")):
        vals[node.targets[0].id] = ast.literal_eval(node.value)

am = SpotifyOAuth(client_id=vals["client_id"], client_secret=vals["client_secret"],
                  redirect_uri=vals["redirect_url"], scope=vals["scope"],
                  open_browser=False, cache_path=".cache")
am.get_access_token(am.get_auth_response(), check_cache=False)
me = spotipy.Spotify(auth_manager=am).current_user()
print("\nLogged in to Spotify as:", me.get("display_name") or me.get("id"))
print("Saved token to .cache. Now reboot the iPod: sudo reboot")
