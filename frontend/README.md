# Frontend

To run: `python3 spotifypod.py`

- `spotifypod.py`: the tkinter UI and wheel input
- `view_model.py`: menus and pages
- `games/`: the wheel games
- `assets/`: images and the YouTube player page
- `fake_wheel.py`: sends wheel presses to the running app, for testing

## Dependencies

First, you'll need to install the dependencies via `pip3`:

```sh
pip3 install -r requirements.txt
```

For local development on macOS, you need to install redis:

```sh
brew install redis
```

## Authentication

You'll need to authenticate with Spotify to get an access token, which will sit in a file called `.cache`.

The app reads its Spotify keys from the environment variables `SPOTIPY_CLIENT_ID` and `SPOTIPY_CLIENT_SECRET` (and `SPOTIPY_REDIRECT_URI`, default `http://127.0.0.1:8888/callback`). Never put them in the code. Without them the app still starts, with Spotify off.

To log in and create `.cache` on the iPod:

```sh
set -a; . /etc/xdg/openbox/environment; set +a
python3 spotify_login.py
```
More information regarding the authentication flow can be found in **spotipy**'s instructions [here](https://spotipy.readthedocs.io/en/2.16.1/#authorization-code-flow).

And to more information how to get a Spotify `CLIENT_ID`, `CLIENT_SECRET` and to set a `REDIRECT_URI` visit the Spotify Docs section *Register Your App* [here](https://developer.spotify.com/documentation/general/guides/app-settings/).
