import spotipy
import datastore
from spotipy.oauth2 import SpotifyOAuth
from spotipy.oauth2 import SpotifyClientCredentials
import threading
from playback import podcast_player
from playback import music_player
import features
import time
import concurrent.futures
import requests
import os

# Spotify app keys come from the environment, never from this file.
# On the iPod they are set in /etc/xdg/openbox/environment.
client_id = os.environ.get("SPOTIPY_CLIENT_ID")
client_secret = os.environ.get("SPOTIPY_CLIENT_SECRET")
redirect_url = os.environ.get("SPOTIPY_REDIRECT_URI", "http://127.0.0.1:8888/callback")

class UserDevice():
    __slots__ = ['id', 'name', 'is_active']
    def __init__(self, id, name, is_active):
        self.id = id
        self.name = name
        self.is_active = is_active

class UserTrack():
    __slots__ = ['title', 'artist', 'album', 'uri']
    def __init__(self, title, artist, album, uri):
        self.title = title
        self.artist = artist
        self.album = album
        self.uri = uri

    def __str__(self):
        return self.title + " - " + self.artist + " - " + self.album

class UserAlbum():
    __slots__ = ['name', 'artist', 'track_count', 'uri']
    def __init__(self, name, artist, track_count, uri):
        self.name = name
        self.artist = artist
        self.uri = uri
        self.track_count = track_count

    def __str__(self):
        return self.name + " - " + self.artist

class UserEpisode():
    __slots__ = ['name', 'publisher', 'show', 'uri']
    def __init__(self, name, publisher, show, uri):
        self.name = name
        self.publisher = publisher
        self.show = show
        self.uri = uri

    def __str__(self):
        return self.name + " - " + self.publisher

class UserShow():
    __slots__ = ['name', 'publisher', 'episode_count', 'uri']
    def __init__(self, name, publisher, episode_count, uri):
        self.name = name
        self.publisher = publisher
        self.episode_count = episode_count
        self.uri = uri

    def __str__(self):
        return self.name + " - " + self.publisher

class UserArtist():
    __slots__ = ['name', 'uri']
    def __init__(self, name, uri):
        self.name = name
        self.uri = uri

    def __str__(self):
        return self.name

class UserPlaylist(): 
    __slots__ = ['name', 'idx', 'uri', 'track_count']
    def __init__(self, name, idx, uri, track_count):
        self.name = name
        self.idx = idx
        self.uri = uri
        self.track_count = track_count

    def __str__(self):
        return self.name

class SearchResults():
    __slots__ = ['tracks', 'artists', 'albums', 'album_track_map']
    def __init__(self, tracks, artists, albums, album_track_map):
        self.tracks = tracks
        self.artists = artists
        self.albums = albums
        self.album_track_map = album_track_map

scope = "user-follow-read," \
        "user-library-read," \
        "user-library-modify," \
        "user-modify-playback-state," \
        "user-read-playback-state," \
        "user-read-currently-playing," \
        "app-remote-control," \
        "playlist-read-private," \
        "playlist-read-collaborative," \
        "playlist-modify-public," \
        "playlist-modify-private," \
        "streaming"

DATASTORE = datastore.Datastore()

class _NoSpotify:
    """Stands in for the Spotify client when no keys are set, so the app still starts."""
    def __getattr__(self, name):
        raise RuntimeError("Spotify keys not set: export SPOTIPY_CLIENT_ID and SPOTIPY_CLIENT_SECRET")

if client_id and client_secret:
    sp = spotipy.Spotify(auth_manager=SpotifyOAuth(client_id=client_id, client_secret=client_secret, redirect_uri=redirect_url, scope=scope))
else:
    print("Spotify keys not set (SPOTIPY_CLIENT_ID / SPOTIPY_CLIENT_SECRET); Spotify is off")
    sp = _NoSpotify()

pageSize = 50
has_internet = False

def check_internet(request):
    global has_internet
    try:
        result = request()
        has_internet = True
    except spotipy.oauth2.SpotifyOauthError as e:
        print(f"Spotify auth error (check redirect URI / re-login): {e}")
        result = None
        has_internet = False
    except spotipy.SpotifyException as e:
        print(f"Spotify API error {e.http_status}: {e.msg}")
        result = None
        has_internet = False
    except Exception as e:
        print(f"No internet! ({type(e).__name__}: {e})")
        result = None
        has_internet = False
    return result

def get_playlist(id):
    # TODO optimize query
    results = sp.playlist(id)
    tracks = []
    for _, item in enumerate(results['tracks']['items']):
        track = item['track']
        tracks.append(UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
    return (UserPlaylist(results['name'], 0, results['uri'], len(tracks)), tracks) # return playlist index as 0 because it won't have a idx parameter when fetching directly from Spotify (and we don't need it here anyway)

def get_show(id):
    results = sp.show(id)
    show = results['name']
    publisher = results['publisher']
    episodes = []
    for _, item in enumerate(results['episodes']['items']):
        episodes.append(UserEpisode(item['name'], publisher, show, item['uri']))
    return (UserShow(results['name'], publisher, len(episodes), results['uri']), episodes)

def get_album(id):
    # TODO optimize query
    results = sp.album(id)
    album = results['name']
    artist = results['artists'][0]['name']
    tracks = []
    for _, item in enumerate(results['tracks']['items']):
        tracks.append(UserTrack(item['name'], artist, album, item['uri']))
    return (UserAlbum(results['name'], artist, len(tracks), results['uri']), tracks)

def get_playlist_tracks(id):
    tracks = []
    results = sp.playlist_tracks(id, limit=pageSize)
    while(results['next']):
        for _, item in enumerate(results['items']):
            track = item['track']
            tracks.append(UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
        results = sp.next(results)
    for _, item in enumerate(results['items']):
        track = item['track']
        tracks.append(UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
    return tracks

def get_album_tracks(id):
    tracks = []
    results = sp.playlist_tracks(id, limit=pageSize)
    while(results['next']):
        for _, item in enumerate(results['items']):
            track = item['track']
            tracks.append(UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
        results = sp.next(results)
    for _, item in enumerate(results['items']):
        track = item['track']
        tracks.append(UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
    return tracks

DEVICE_NAME_MATCH = 'raspotify'
player_status = ""  # shown on Now Playing when the iPod's Spotify player can't be found

def get_device_id():
    """ID of the iPod's Spotify player; looks it up again if none is saved yet."""
    global player_status
    devices = DATASTORE.getAllSavedDevices()
    if len(devices) == 0:
        try:
            refresh_devices()
        except Exception as e:
            print(f"refresh_devices failed: {type(e).__name__}: {e}")
        devices = DATASTORE.getAllSavedDevices()
    if len(devices) == 0:
        player_status = "Pick raspotify on phone"
        print("error! no devices")
        return None
    player_status = ""
    return devices[0].id


def refresh_devices():
    results = sp.devices()
    DATASTORE.clearDevices()
    # Find the Raspotify (librespot) device on this Pi by name; device IDs can change.
    for item in results['devices']:
        print("spotify device:", item['name'])
        if DEVICE_NAME_MATCH in item['name'].lower():
            DATASTORE.setUserDevice(UserDevice(item['id'], item['name'], item['is_active']))
            return
    print(f"No Spotify device matching '{DEVICE_NAME_MATCH}' found; open Spotify on your phone and pick it once.")

def parse_album(album):
    artist = album['artists'][0]['name']
    tracks = []
    if 'tracks' not in album :
        return get_album(album['id'])
    for _, track in enumerate(album['tracks']['items']):
        tracks.append(UserTrack(track['name'], artist, album['name'], track['uri']))
    return (UserAlbum(album['name'], artist, len(tracks), album['uri']), tracks)

def parse_show(show):
    publisher = show['publisher']
    episodes = []
    if 'episodes' not in show :
        return get_show(show['id'])
    for _, episode in enumerate(show['episodes']['items']):
        episodes.append(UserEpisode(episode['name'], publisher, show['name'], episode['uri']))
    return (UserShow(show['name'], publisher, len(episodes), show['uri']), episodes)
    
def safe_spotify_request(func, *args, **kwargs):
    """ Wraps Spotify API calls to prevent hangs. """
    try:
        return func(*args, **kwargs)
    except requests.exceptions.Timeout:
        print(f"Spotify API Timeout: {func.__name__}")
        return None
    except requests.exceptions.RequestException as e:
        print(f"Spotify API Error: {func.__name__}: {e}")
        return None
    
def refresh_data(queue):
    # spotipy refreshes expired tokens automatically on each request.
    try:
        refresh_devices()
    except Exception as e:
        print(f"refresh_devices failed: {type(e).__name__}: {e}")

    splash_images = ["splash_screen_2.png", "splash_screen_3.png", "splash_screen_4.png", "splash_screen_5.png", "splash_screen_6.png", "splash_screen_7.png"]
    DATASTORE.clear()
    print("Starting refresh_data()")

    def fetch_tracks():
        print("Fetching tracks...")
        results = safe_spotify_request(sp.current_user_saved_tracks, limit=pageSize, offset=0)
        if results:
            while results.get('next'):
                offset = results['offset']
                for idx, item in enumerate(results['items']):
                    track = item['track']
                    DATASTORE.setSavedTrack(idx + offset, UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
                results = safe_spotify_request(sp.next, results)
        queue.put(splash_images.pop(0))
        print("Finished fetching tracks.")

    def fetch_artists():
        print("Fetching artists...")
        results = safe_spotify_request(sp.current_user_followed_artists, limit=pageSize)
        offset = 0
        if results:
            while results['artists']['next']:
                for idx, item in enumerate(results['artists']['items']):
                    DATASTORE.setArtist(idx + offset, UserArtist(item['name'], item['uri']))
                results = safe_spotify_request(sp.next, results['artists'])
                offset += pageSize
        queue.put(splash_images.pop(0))
        print("Finished fetching artists.")

    def fetch_playlists():
        print("Fetching playlists...")
        results = safe_spotify_request(sp.current_user_playlists, limit=pageSize)
        totalindex = 0
        if results:
            while results.get('next'):
                offset = results['offset']
                for idx, item in enumerate(results['items']):
                    tracks = get_playlist_tracks(item['id'])
                    DATASTORE.setPlaylist(UserPlaylist(item['name'], totalindex, item['uri'], len(tracks)), tracks, index=idx + offset)
                    totalindex += 1
                results = safe_spotify_request(sp.next, results)
        queue.put(splash_images.pop(0))
        print("Finished fetching playlists.")

    def fetch_albums():
        print("Fetching albums...")
        results = safe_spotify_request(sp.current_user_saved_albums, limit=pageSize)
        if results:
            while results.get('next'):
                offset = results['offset']
                for idx, item in enumerate(results['items']):
                    album, tracks = parse_album(item['album'])
                    DATASTORE.setAlbum(album, tracks, index=idx + offset)
                results = safe_spotify_request(sp.next, results)
        queue.put(splash_images.pop(0))
        print("Finished fetching albums.")

    def fetch_new_releases():
        print("Fetching new releases...")
        results = safe_spotify_request(sp.new_releases, limit=pageSize)
        if results:
            for idx, item in enumerate(results['albums']['items']):
                album, tracks = parse_album(item)
                DATASTORE.setNewRelease(album, tracks, index=idx)
        queue.put(splash_images.pop(0))
        print("Finished fetching new releases.")

    def fetch_shows():
        print("Fetching shows...")
        results = safe_spotify_request(sp.current_user_saved_shows, limit=pageSize)
        if results and len(results['items']) > 0:
            offset = results['offset']
            for idx, item in enumerate(results['items']):
                show, episodes = parse_show(item['show'])
                DATASTORE.setShow(show, episodes, index=idx)
        queue.put(splash_images.pop(0))
        print("Finished fetching shows.")

    # 🌟 **Run all fetch functions in parallel using `ThreadPoolExecutor`**
    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [
            executor.submit(fetch_tracks),
            executor.submit(fetch_artists),
            executor.submit(fetch_playlists),
            executor.submit(fetch_albums),
            executor.submit(fetch_new_releases),
            executor.submit(fetch_shows),
        ]
        # ✅ Ensure all tasks finish before proceeding
        concurrent.futures.wait(futures)

    queue.put("done")
    print("✅ Finished refreshing all data.")


# def refresh_data(queue):
#     # Ensure the token is still valid before proceeding
#     if sp.auth_manager.is_token_expired(sp.auth_manager.get_cached_token()):
#         print("Token expired, refreshing...")
#         sp.auth_manager.refresh_access_token(sp.auth_manager.get_cached_token()['refresh_token'])

#     # GET TRACKS
#     saved_tracks_start = time.time()
#     DATASTORE.clear()
#     results = safe_spotify_request(sp.current_user_saved_tracks, limit=pageSize)
#     # results = sp.current_user_saved_tracks(limit=pageSize, offset=0)
#     # while results:  # Keep looping as long as we have results
#     #     offset = results['offset']
#     #     for idx, item in enumerate(results['items']):
#     #         track = item['track']
#     #         DATASTORE.setSavedTrack(idx + offset, UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
#     #     results = sp.next(results) if results['next'] else None  # Avoid extra loop
#     # print(f"Saved tracks fetched in {time.time() - saved_tracks_start:.2f} seconds")

#     # while(results['next']):
#     #     offset = results['offset']
#     #     for idx, item in enumerate(results['items']):
#     #         track = item['track']
#     #         DATASTORE.setSavedTrack(idx + offset, UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
#     #     results = sp.next(results)

#     # offset = results['offset']
#     # for idx, item in enumerate(results['items']):
#     #     track = item['track']
#     #     DATASTORE.setSavedTrack(idx + offset, UserTrack(track['name'], track['artists'][0]['name'], track['album']['name'], track['uri']))
#     # print("Spotify tracks fetched")
#     queue.put("splash_screen_2.png")

#     # GET ARTISTS
#     get_artists_start = time.time()
#     offset = 0
#     results = sp.current_user_followed_artists(limit=pageSize)
#     while(results['artists']['next']):
#         for idx, item in enumerate(results['artists']['items']):
#             DATASTORE.setArtist(idx + offset, UserArtist(item['name'], item['uri']))
#         results = sp.next(results['artists'])
#         offset = offset + pageSize

#     for idx, item in enumerate(results['artists']['items']):
#         DATASTORE.setArtist(idx + offset, UserArtist(item['name'], item['uri']))

#     print(f"Spotify artists fetched in {time.time() - get_artists_start:.2f} seconds")
#     # print("Spotify artists fetched: " + str(DATASTORE.getArtistCount()))
#     queue.put("splash_screen_3.png")

#     # GET PLAYLISTS
#     get_playlists_start = time.time()
#     results = sp.current_user_playlists(limit=pageSize)
#     print(f"Spotify playlists fetched in {time.time() - get_playlists_start:.2f} seconds")
#     totalindex = 0 # variable to preserve playlist sort index when calling offset loop down below

#     # loop_1_start = time.time()
#     # while results:
#     #     offset = results['offset']
#     #     for idx, item in enumerate(results['items']):
#     #         tracks = get_playlist_tracks(item['id'])
#     #         DATASTORE.setPlaylist(UserPlaylist(item['name'], totalindex, item['uri'], len(tracks)), tracks, index=idx + offset)
#     #         totalindex += 1
#     #     results = sp.next(results) if results['next'] else None  # Ensures last page is processed
#     # print(f"First playlist loops done in {time.time() - loop_1_start:.2f} seconds")

#     # loop_1_start = time.time()
#     # while(results['next']):
#     #     offset = results['offset']
#     #     for idx, item in enumerate(results['items']):
#     #         tracks = get_playlist_tracks(item['id'])
#     #         DATASTORE.setPlaylist(UserPlaylist(item['name'], totalindex, item['uri'], len(tracks)), tracks, index=idx + offset)
#     #         totalindex = totalindex + 1
#     #     results = sp.next(results)
#     # print(f"First playlist loops done in {time.time() - loop_1_start:.2f} seconds")

#     # loop_2_start = time.time()
#     # offset = results['offset']
#     # for idx, item in enumerate(results['items']):
#     #     tracks = get_playlist_tracks(item['id'])
#     #     DATASTORE.setPlaylist(UserPlaylist(item['name'], totalindex, item['uri'], len(tracks)), tracks, index=idx + offset)
#     #     totalindex = totalindex + 1

#     # print(f"Second playlist loop done in {time.time() - loop_2_start:.2f} seconds")
#     # print("Spotify playlists fetched: " + str(DATASTORE.getPlaylistCount()))
#     queue.put("splash_screen_4.png")

#     # GET ALBUMS
#     get_albums_start = time.time()
#     results = sp.current_user_saved_albums(limit=pageSize)
#     # while(results['next']):
#     #     offset = results['offset']
#     #     for idx, item in enumerate(results['items']):
#     #         album, tracks = parse_album(item['album'])
#     #         DATASTORE.setAlbum(album, tracks, index=idx + offset)
#     #     results = sp.next(results)

#     # offset = results['offset']
#     # for idx, item in enumerate(results['items']):
#     #     album, tracks = parse_album(item['album'])
#     #     DATASTORE.setAlbum(album, tracks, index=idx + offset)

#     print(f"Spotify albums fetched in {time.time() - get_albums_start:.2f} seconds")
#     # print("Refreshed user albums")
#     queue.put("splash_screen_5.png")

#     # GET NEW RELEASES
#     get_new_releases_start = time.time()
#     results = sp.new_releases(limit=pageSize)
#     # for idx, item in enumerate(results['albums']['items']):
#     #     album, tracks = parse_album(item)
#     #     DATASTORE.setNewRelease(album, tracks, index=idx)

#     print(f"Spotify new releases fetched in {time.time() - get_new_releases_start:.2f} seconds")
#     # print("Refreshed new releases")
#     queue.put("splash_screen_6.png")

#     # GET SHOWS
#     get_shows_start = time.time()
#     results = sp.current_user_saved_shows(limit=pageSize)
#     # if(len(results['items']) > 0):
#     #     offset = results['offset']
#     #     for idx, item in enumerate(results['items']):
#     #         show, episodes = parse_show(item['show'])
#     #         DATASTORE.setShow(show, episodes, index=idx)

#     print(f"Spotify shows fetched in {time.time() - get_shows_start:.2f} seconds")
#     # print("Spotify Shows fetched")
#     queue.put("splash_screen_7.png")

#     refresh_devices()
#     # print("Refreshed devices")
#     queue.put("done")

def play_artist(artist_uri, device_id = None):
    if (not device_id):
        device_id = get_device_id()
        if not device_id:
            return
    response = sp.start_playback(device_id=device_id, context_uri=artist_uri)
    refresh_now_playing()
    print(response)

def play_track(track_uri, device_id = None):
    if (not device_id):
        device_id = get_device_id()
        if not device_id:
            return
    sp.start_playback(device_id=device_id, uris=[track_uri])

def play_episode(episode_uri, device_id = None):
    if(not device_id):
        device_id = get_device_id()
        if not device_id:
            return
    sp.start_playback(device_id=device_id, uris=[episode_uri])

def play_from_playlist(playist_uri, track_uri, device_id = None):
    print("playing ", playist_uri, track_uri)
    if (not device_id):
        device_id = get_device_id()
        if not device_id:
            return
    sp.start_playback(device_id=device_id, context_uri=playist_uri, offset={"uri": track_uri})
    refresh_now_playing()

def play_from_show(show_uri, episode_uri, device_id = None):
    print("playing ", show_uri, episode_uri)
    if(not device_id):
        device_id = get_device_id()
        if not device_id:
            return
    sp.start_playback(device_id=device_id, context_uri=show_uri, offset={"uri": episode_uri})
    refresh_now_playing()

def get_now_playing():
    response = check_internet(lambda: sp.current_playback(additional_types='episode'))
    if (not response):
        return None

    if (response['currently_playing_type'] == 'episode'):
        return get_now_playing_episode(response = response)
    else:
        return get_now_playing_track(response = response)

def get_now_playing_track(response = None):
    if(not response or not response['item']):
        return None

    context = response['context']
    track = response['item']
    track_uri = track['uri']
    artist = track['artists'][0]['name']
    now_playing = {
        'name': track['name'],
        'track_uri': track_uri,
        'artist': artist,
        'album': track['album']['name'],
        'duration': track['duration_ms'],
        'is_playing': response['is_playing'],
        'progress': response['progress_ms'],
        'context_name': artist,
        'track_index': -1,
        'timestamp': time.time()
    }
    if not context:
        return now_playing
    if (context['type'] == 'playlist'):
        uri = context['uri']
        playlist = DATASTORE.getPlaylistUri(uri)
        tracks = DATASTORE.getPlaylistTracks(uri)
        if (not playlist):
            playlist, tracks = get_playlist(uri.split(":")[-1])
            DATASTORE.setPlaylist(playlist, tracks)
        now_playing['track_index'] = next(x for x, val in enumerate(tracks) 
                                  if val.uri == track_uri) + 1
        now_playing['track_total'] = len(tracks)
        now_playing['context_name'] = playlist.name
    elif (context['type'] == 'album'):
        uri = context['uri']
        album = DATASTORE.getAlbumUri(uri)
        tracks = DATASTORE.getPlaylistTracks(uri)
        if (not album):
            album, tracks = get_album(uri.split(":")[-1])
            DATASTORE.setAlbum(album, tracks)
        now_playing['track_index'] = next(x for x, val in enumerate(tracks) 
                                  if val.uri == track_uri) + 1
        now_playing['track_total'] = len(tracks)
        now_playing['context_name'] = album.name
    return now_playing

def get_now_playing_episode(response = None):
    if(not response or not response['item']):
        return None

    episode = response['item']
    episode_uri = episode['uri']
    publisher = episode['show']['publisher']
    now_playing = {
        'name': episode['name'],
        'track_uri': episode_uri,
        'artist': publisher,
        'album': episode['show']['name'],
        'duration': episode['duration_ms'],
        'is_playing': response['is_playing'],
        'progress': response['progress_ms'],
        'context_name': publisher,
        'track_index': -1,
        'timestamp': time.time()
    }
    
    return now_playing

def search(query):
    track_results = sp.search(query, limit=5, type='track')
    tracks = []
    for _, item in enumerate(track_results['tracks']['items']):
        tracks.append(UserTrack(item['name'], item['artists'][0]['name'], item['album']['name'], item['uri']))
    artist_results = sp.search(query, limit=5, type='artist')
    artists = []
    for _, item in enumerate(artist_results['artists']['items']):
        artists.append(UserArtist(item['name'], item['uri']))
    album_results = sp.search(query, limit=5, type='album')
    albums = []
    album_track_map = {}
    for _, item in enumerate(album_results['albums']['items']):
        album, album_tracks = parse_album(item)
        albums.append(album)
        album_track_map[album.uri] = album_tracks
    return SearchResults(tracks, artists, albums, album_track_map)

def refresh_now_playing():
    if podcast_player.is_active():
        DATASTORE.now_playing = podcast_player.now_playing()
        return
    if music_player.is_active():
        DATASTORE.now_playing = music_player.now_playing()
        return
    if not features.SPOTIFY_ENABLED:
        DATASTORE.now_playing = None
        return
    DATASTORE.now_playing = get_now_playing()

def podcast_started():
    """Called after a podcast episode starts, so Now Playing picks it up quickly."""
    global sleep_time
    sleep_time = 0.3
    refresh_now_playing()

playback_started = podcast_started  # same for local songs

def play_next():
    global sleep_time
    if podcast_player.is_active():
        podcast_player.skip_forward()
        refresh_now_playing()
        return
    if music_player.is_active():
        music_player.next_track()
        refresh_now_playing()
        return
    sp.next_track()
    sleep_time = 0.4
    refresh_now_playing()

def play_previous():
    global sleep_time
    if podcast_player.is_active():
        podcast_player.skip_back()
        refresh_now_playing()
        return
    if music_player.is_active():
        music_player.previous_track()
        refresh_now_playing()
        return
    sp.previous_track()
    sleep_time = 0.4
    refresh_now_playing()

def pause():
    global sleep_time
    sp.pause_playback()
    sleep_time = 0.4
    refresh_now_playing()

def resume():
    global sleep_time
    sp.start_playback()
    sleep_time = 0.4
    refresh_now_playing()

def toggle_play():
    if podcast_player.is_active():
        podcast_player.toggle_play()
        refresh_now_playing()
        return
    if music_player.is_active():
        music_player.toggle_play()
        refresh_now_playing()
        return
    now_playing = DATASTORE.now_playing
    if not now_playing:
        return
    if now_playing['is_playing']:
        pause()
    else:
        resume()

def bg_loop():
    global sleep_time
    while True:
        refresh_now_playing()
        time.sleep(sleep_time)
        sleep_time = min(4, sleep_time * 2)

sleep_time = 0.3
thread = threading.Thread(target=bg_loop, args=())
thread.daemon = True                            # Daemonize thread
thread.start()

def run_async(fun):
    threading.Thread(target=fun, args=()).start()
