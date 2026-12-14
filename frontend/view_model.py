import spotify_manager
import weather
import marine
import settings
import system_info
from games import skyguard, subhunt, rebound, coastline, ridgerun, solitaire
import news
import youtube
import vinyl
import piercam
import gemini_search
import text_entry
import voice
import themes
import features
import local_music
import music_player
import wifi
import podcasts
import podcast_player
import bt_audio
import backlight
import re as re
from functools import lru_cache
import time
import tkinter as tk
import subprocess
import threading
from sys import platform
# from wifi import Cell
# if (platform != "darwin"):
#     import bluetooth

MENU_PAGE_SIZE = 6

# Screen render types
SPLASH_RENDER_TYPE = -1
MENU_RENDER_TYPE = 0
NOW_PLAYING_RENDER = 1
SEARCH_RENDER = 2
WEATHER_RENDER = 3
PIERCAM_RENDER = 4
SYSTEM_RENDER = 5
GAME_RENDER = 6
NEWS_RENDER = 7

# Menu line item types
LINE_NORMAL = 0
LINE_HIGHLIGHT = 1
LINE_TITLE = 2

# spotify_manager.refresh_devices()
def _online(timeout=3):
    import socket
    try:
        socket.create_connection(("api.spotify.com", 443), timeout=timeout).close()
        return True
    except OSError:
        return False

def start_refresh(queue):
    music_player.stop_all_players()
    if not features.SPOTIFY_ENABLED:
        try:
            local_music.load()
        except Exception as e:
            print(f"Music index failed: {type(e).__name__}: {e}")
        queue.put("done")
        return
    # Never let startup wait on the internet: go straight to the menu when
    # offline and load the Spotify library in the background once online.
    if not _online():
        print("Offline at startup: showing the menu, will load library when online")
        queue.put("done")
        def wait_then_load():
            import time, queue as queue_module
            while not _online():
                time.sleep(20)
            print("Online now: loading Spotify library")
            try:
                spotify_manager.refresh_data(queue_module.Queue())
            except Exception as e:
                print(f"Library load failed: {type(e).__name__}: {e}")
        threading.Thread(target=wait_then_load, daemon=True).start()
        return
    try:
        spotify_manager.refresh_data(queue)
    except Exception as e:
        print(f"Library load failed: {type(e).__name__}: {e}")
    finally:
        queue.put("done")

class LineItem():
    def __init__(self, title = "", line_type = LINE_NORMAL, show_arrow = False):
        self.title = title
        self.line_type = line_type
        self.show_arrow = show_arrow

class Rendering():
    def __init__(self, type):
        self.type = type

    def unsubscribe(self):
        pass

class MenuRendering(Rendering):
    def __init__(self, header = "", lines = [], page_start = 0, total_count = 0):
        super().__init__(MENU_RENDER_TYPE)
        self.lines = lines
        self.header = header
        self.page_start = page_start
        self.total_count = total_count
        self.now_playing = spotify_manager.DATASTORE.now_playing
        # top-bar icons: actual Wi-Fi link and Bluetooth audio connection
        self.has_internet = wifi.is_connected()
        self.has_bluetooth = bt_audio.bluetooth_connected()

class NowPlayingRendering(Rendering):
    def __init__(self):
        super().__init__(NOW_PLAYING_RENDER)
        self.callback = None
        self.after_id = None

    def subscribe(self, app, callback):
        if callback == self.callback:
            return
        new_callback = self.callback is None
        self.callback = callback
        self.app = app
        if new_callback:
            self.refresh()

    def refresh(self):
        if not self.callback:
            return
        if self.after_id:
            self.app.after_cancel(self.after_id)
        self.callback(spotify_manager.DATASTORE.now_playing)
        self.after_id = self.app.after(500, lambda: self.refresh())

    def unsubscribe(self):
        super().unsubscribe()
        self.callback = None
        self.app = None

def _is_playing_now(uri):
    """True when uri (a song's path or an episode's audio URL) is what's playing."""
    np = spotify_manager.DATASTORE.now_playing
    return bool(uri) and bool(np) and np.get("track_uri") == uri


class NowPlayingCommand():
    def __init__(self, runnable = lambda:()):
        self.has_run = False
        self.runnable = runnable
    
    def run(self):
        self.has_run = True
        self.runnable()

class SearchRendering(Rendering):
    def __init__(self, query, active_char):
        super().__init__(SEARCH_RENDER)
        self.query = query
        self.active_char = active_char
        self.loading = False
        self.callback = None
        self.results = None

    def get_active_char(self):
        return ' ' if self.active_char == 26 else chr(self.active_char + ord('a'))

    def subscribe(self, app, callback):
        if (callback == self.callback):
            return
        new_callback = self.callback is None
        self.callback = callback
        self.app = app
        if new_callback:
            self.refresh()

    def refresh(self):
        if not self.callback:
            return
        self.callback(self.query, self.get_active_char(), self.loading, self.results)
        self.results = None

    def unsubscribe(self):
        super().unsubscribe()
        self.callback = None
        self.app = None

class SearchPage():
    """Typing screen (text_entry.py): the wheel picks a character, select adds
    it, << deletes, >> adds a space, play submits."""
    CHARS = text_entry.LETTERS
    MAX_LEN = 40
    PLACEHOLDER = "Search..."
    SUBMIT = "search"
    VOICE = True               # with nothing typed, play listens (voice.py)

    def __init__(self, previous_page):
        self.header = "Search"
        self.has_sub_page = True
        self.previous_page = previous_page
        self.live_render = SearchRendering("", 0)
        self.is_title = False
        self.listening = False
        self.voice_status = ""

    # --- voice: play with nothing typed listens; play again searches what it heard
    def start_listening(self):
        err = voice.begin()
        self.listening, self.voice_status = not err, err
        self.live_render.refresh()

    def finish_listening(self, send=True):
        self.listening = False
        wav = voice.end()
        if not send:
            self.voice_status = ""
        elif not wav:
            self.voice_status = voice.error
        else:
            self.voice_status = "Understanding..."

            def work():
                try:
                    text = gemini_search.transcribe(wav)
                except Exception as e:
                    self.voice_status = str(e) if isinstance(e, RuntimeError) else "Couldn't understand that."
                    self.live_render.refresh()
                    return
                self.voice_status = ""
                self.live_render.query = text[:self.MAX_LEN]
                self.run_search(self.live_render.query)
            threading.Thread(target=work, daemon=True).start()
        self.live_render.refresh()

    def _add(self, c):
        if len(self.live_render.query) < self.MAX_LEN:
            self.live_render.query += c
        self.live_render.refresh()

    def nav_prev(self):
        if self.listening:
            return
        self.live_render.query = self.live_render.query[0:-1]
        self.voice_status = ""
        self.live_render.refresh()

    def nav_next(self):
        q = self.live_render.query
        if q and not q.endswith(" ") and not self.listening:
            self._add(" ")

    def nav_play(self):
        if self.listening:
            self.finish_listening()
        elif self.live_render.query.strip() and not self.live_render.loading:
            q = self.live_render.query
            spotify_manager.run_async(lambda: self.run_search(q))
        elif self.VOICE and not self.live_render.query and not self.live_render.loading:
            self.start_listening()

    def nav_up(self):
        if self.listening:
            return
        self.live_render.active_char = (self.live_render.active_char + 1) % len(self.CHARS)
        self.voice_status = ""
        self.live_render.refresh()

    def nav_down(self):
        if self.listening:
            return
        self.live_render.active_char = (self.live_render.active_char - 1) % len(self.CHARS)
        self.voice_status = ""
        self.live_render.refresh()

    def entry_hints(self):
        if self.listening:
            return ["Play: done   Menu: cancel"]
        speak = self.VOICE and not self.live_render.query
        return text_entry.hints("speak" if speak else self.SUBMIT)

    def entry_placeholder(self):
        if self.listening:
            return "Listening... speak now"
        return self.PLACEHOLDER + (" or press play to speak" if self.VOICE else "")

    def run_search(self, query):
        self.live_render.loading = True
        self.live_render.refresh()
        self.live_render.results = spotify_manager.search(query)
        self.live_render.loading = False
        self.live_render.refresh()

    def nav_select(self):
        if not self.listening:
            self.voice_status = ""
            self._add(self.CHARS[self.live_render.active_char % len(self.CHARS)])
        return self

    def nav_back(self):
        if self.listening:                 # cancel
            self.finish_listening(send=False)
            return self
        return self.previous_page

    def render(self):
        return self.live_render

class NowPlayingPage():
    def __init__(self, previous_page, header, command):
        self.has_sub_page = False
        self.previous_page = previous_page
        self.command = command
        self.header = header
        self.live_render = NowPlayingRendering()
        self.is_title = False

    def play_previous(self):
        spotify_manager.play_previous()
        self.live_render.refresh()

    def play_next(self):
        spotify_manager.play_next()
        self.live_render.refresh()

    def toggle_play(self):
        spotify_manager.toggle_play()
        self.live_render.refresh()

    def nav_prev(self):
        spotify_manager.run_async(lambda: self.play_previous()) 

    def nav_next(self):
        spotify_manager.run_async(lambda: self.play_next()) 

    def nav_play(self):
        spotify_manager.run_async(lambda: self.toggle_play()) 

    def nav_up(self):
        bt_audio.change_volume(+1)   # wheel clockwise: louder

    def nav_down(self):
        bt_audio.change_volume(-1)   # wheel counter-clockwise: quieter

    def nav_select(self):
        return self

    def nav_back(self):
        return self.previous_page

    def render(self):
        if (not self.command.has_run):
            self.command.run()
        return self.live_render

EMPTY_LINE_ITEM = LineItem()
class MenuPage():
    def __init__(self, header, previous_page, has_sub_page, is_title = False):
        self.index = 0
        self.page_start = 0
        self.header = header
        self.has_sub_page = has_sub_page
        self.previous_page = previous_page
        self.is_title = is_title

    def total_size(self):
        return 0

    def page_at(self, index):
        return None

    def nav_prev(self):
        spotify_manager.run_async(lambda: spotify_manager.play_previous()) 

    def nav_next(self):
        spotify_manager.run_async(lambda: spotify_manager.play_next()) 

    def nav_play(self):
        spotify_manager.run_async(lambda: spotify_manager.toggle_play()) 
    
    def get_index_jump_up(self):
        return 1

    def get_index_jump_down(self):
        return 1

    def nav_up(self):
        jump = self.get_index_jump_up()
        if(self.index >= self.total_size() - jump):
            return
        if (self.index >= self.page_start + MENU_PAGE_SIZE - jump):
            self.page_start = self.page_start + jump
        self.index = self.index + jump

    def nav_down(self):
        jump = self.get_index_jump_down()
        if(self.index <= (jump - 1)):
            return
        if (self.index <= self.page_start + (jump - 1)):
            self.page_start = self.page_start - jump
            if (self.page_start == 1):
                self.page_start = 0
        self.index = self.index - jump

    # def nav_up(self):
    #     """ Scroll up in the menu. """
    #     max_visible_items = 8 if isinstance(self, RootPage) else 6  # 🔥 Different limits for StartPage
    #     jump = self.get_index_jump_up()

    #     if self.index >= self.total_size() - jump:
    #         return  # Prevent going past last item

    #     if self.index >= self.page_start + max_visible_items - jump:
    #         self.page_start += jump  # 🔥 Enable scrolling down

    #     self.index += jump  # Move selection up

    # def nav_down(self):
    #     """ Scroll down in the menu. """
    #     max_visible_items = 8 if isinstance(self, RootPage) else 6  # 🔥 Different limits for StartPage
    #     jump = self.get_index_jump_down()

    #     if self.index <= (jump - 1):
    #         return  # Prevent going past first item

    #     if self.index <= self.page_start + (jump - 1):
    #         self.page_start -= jump  # 🔥 Enable scrolling up
    #         if self.page_start == 1:
    #             self.page_start = 0

    #     self.index -= jump  # Move selection down


    def nav_select(self):
        return self.page_at(self.index)

    def nav_back(self):
        return self.previous_page

    def render(self):
        lines = []
        total_size = self.total_size()
        for i in range(self.page_start, self.page_start + MENU_PAGE_SIZE):
            if (i < total_size):
                page = self.page_at(i)
                if (page is None) :
                    lines.append(EMPTY_LINE_ITEM)
                else:
                    line_type = LINE_TITLE if page.is_title else \
                        LINE_HIGHLIGHT if i == self.index else LINE_NORMAL
                    lines.append(LineItem(page.header, line_type, page.has_sub_page))
            else:
                lines.append(EMPTY_LINE_ITEM)
        return MenuRendering(lines=lines, header=self.header, page_start=self.index, total_count=total_size)

class ShowsPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__(self.get_title(), previous_page, has_sub_page=True)
        self.shows = self.get_content()
        self.num_shows = len(self.shows)

    def get_title(self):
        return "Podcasts"
    
    def get_content(self):
        return spotify_manager.DATASTORE.getAllSavedShows()

    def total_size(self):
        return self.num_shows

    @lru_cache(maxsize=15)
    def page_at(self, index):
        return SingleShowPage(self.shows[index], self)

class PlaylistsPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__(self.get_title(), previous_page, has_sub_page=True)
        self.playlists = self.get_content()
        self.num_playlists = len(self.playlists)
                
        self.playlists.sort(key=self.get_idx) # sort playlists to keep order as arranged in Spotify library

    def get_title(self):
        return "Playlists"

    def get_content(self):
        return spotify_manager.DATASTORE.getAllSavedPlaylists()

    def get_idx(self, e): # function to get idx from UserPlaylist for sorting
        if type(e) == spotify_manager.UserPlaylist: # self.playlists also contains albums as it seems and they don't have the idx value
            return e.idx
        else:
            return 0

    def total_size(self):
        return self.num_playlists

    @lru_cache(maxsize=15)
    def page_at(self, index):
        return SinglePlaylistPage(self.playlists[index], self)

class AlbumsPage(PlaylistsPage):
    def __init__(self, previous_page):
        super().__init__(previous_page)

    def get_title(self):
        return "Albums"

    def get_content(self):
        return spotify_manager.DATASTORE.getAllSavedAlbums()

class SearchResultsPage(MenuPage):
    def __init__(self, previous_page, results):
        super().__init__("Search Results", previous_page, has_sub_page=True)
        self.results = results
        tracks, albums, artists = len(results.tracks), len(results.albums), len(results.artists)
        # Add 1 to each count (if > 0) to make room for section header line items 
        self.tracks = tracks + 1 if tracks > 0 else 0
        self.artists = artists + 1 if artists > 0 else 0
        self.albums = albums + 1 if albums > 0 else 0
        self.total_count = self.tracks + self.albums + self.artists
        self.index = 1
        # indices of the section header line items
        self.header_indices = [0, self.tracks, self.artists + self.tracks]

    def total_size(self):
        return self.total_count

    def page_at(self, index):
        if self.tracks > 0 and index == 0:
            return PlaceHolderPage("TRACKS", self, has_sub_page=False, is_title=True)
        elif self.artists > 0 and index == self.header_indices[1]:
            return PlaceHolderPage("ARTISTS", self, has_sub_page=False, is_title=True)
        elif self.albums > 0 and index == self.header_indices[2]:
            return PlaceHolderPage("ALBUMS", self, has_sub_page=False, is_title=True)
        elif self.tracks > 0 and  index < self.header_indices[1]:
            track = self.results.tracks[index - 1]
            command = NowPlayingCommand(lambda: spotify_manager.play_track(track.uri))
            return NowPlayingPage(self, track.title, command)
        elif self.albums > 0 and  index < self.header_indices[2]:
            artist = self.results.artists[index - (self.tracks + 1)]
            command = NowPlayingCommand(lambda: spotify_manager.play_artist(artist.uri))
            return NowPlayingPage(self, artist.name, command)
        else:
            album = self.results.albums[index - (self.artists + self.tracks + 1)]
            tracks = self.results.album_track_map[album.uri]
            return InMemoryPlaylistPage(album, tracks, self)

    def get_index_jump_up(self):
        if self.index + 1 in self.header_indices:
            return 2
        return 1

    def get_index_jump_down(self):
        if self.index - 1 in self.header_indices:
            return 2
        return 1

class NewReleasesPage(PlaylistsPage):
    def __init__(self, previous_page):
        super().__init__(previous_page)

    def get_title(self):
        return "New Releases"

    def get_content(self):
        return spotify_manager.DATASTORE.getAllNewReleases()

class ArtistsPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__("Artists", previous_page, has_sub_page=True)

    def total_size(self):
        return spotify_manager.DATASTORE.getArtistCount()

    def page_at(self, index):
        # play track
        artist = spotify_manager.DATASTORE.getArtist(index)
        command = NowPlayingCommand(lambda: spotify_manager.play_artist(artist.uri))
        return NowPlayingPage(self, artist.name, command)
    
class SingleArtistPage(MenuPage):
    def __init__(self, artistName, previous_page):
        super().__init__(artistName, previous_page, has_sub_page=True)

class SinglePlaylistPage(MenuPage):
    def __init__(self, playlist, previous_page):
        # Credit for code to remove emoticons from string: https://stackoverflow.com/a/49986645
        regex_pattern = re.compile(pattern = "["
            u"\U0001F600-\U0001F64F"  # emoticons
            u"\U0001F300-\U0001F5FF"  # symbols & pictographs
            u"\U0001F680-\U0001F6FF"  # transport & map symbols
            u"\U0001F1E0-\U0001F1FF"  # flags (iOS)
                            "]+", flags = re.UNICODE)

        super().__init__(regex_pattern.sub(r'',playlist.name), previous_page, has_sub_page=True)
        self.playlist = playlist
        self.tracks = None

    def get_tracks(self):
        if self.tracks is None:
            self.tracks = spotify_manager.DATASTORE.getPlaylistTracks(self.playlist.uri)
        return self.tracks

    def total_size(self):
        return self.playlist.track_count

    def page_at(self, index):
        track = self.get_tracks()[index]
        command = NowPlayingCommand(lambda: spotify_manager.play_from_playlist(self.playlist.uri, track.uri, None))
        return NowPlayingPage(self, track.title, command)

class SingleShowPage(MenuPage):
    def __init__(self, show, previous_page):
        super().__init__(show.name, previous_page, has_sub_page=True)
        self.show = show
        self.episodes = None

    def get_episodes(self):
        if self.episodes is None:
            self.episodes = spotify_manager.DATASTORE.getShowEpisodes(self.show.uri)
        return self.episodes

    def total_size(self):
        return self.show.episode_count

    def page_at(self, index):
        episode = self.get_episodes()[index]
        command = NowPlayingCommand(lambda: spotify_manager.play_from_show(self.show.uri, episode.uri, None))
        return NowPlayingPage(self, episode.name, command)

class InMemoryPlaylistPage(SinglePlaylistPage):
    def __init__(self, playlist, tracks, previous_page):
        super().__init__(playlist, previous_page)
        self.tracks = tracks

class SingleTrackPage(MenuPage):
    def __init__(self, track, previous_page, playlist = None, album = None):
        super().__init__(track.title, previous_page, has_sub_page=False)
        self.track = track
        self.playlist = playlist
        self.album = album

    def render(self):
        r = super().render()
        print("render track")
        context_uri = self.playlist.uri if self.playlist else self.album.uri
        spotify_manager.play_from_playlist(context_uri, self.track.uri, None)
        return r

class SingleEpisodePage(MenuPage):
    def __init__(self, episode, previous_page, show = None):
        super().__init__(episode.name, previous_page, has_sub_page=False)
        self.episode = episode
        self.show = show

    def render(self):
        r = super().render()
        print("render episode")
        context_uri = self.show.uri
        spotify_manager.play_from_show(context_uri, self.episode.uri, None)
        return r

class SavedTracksPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__("Saved Tracks", previous_page, has_sub_page=True)

    def total_size(self):
        return spotify_manager.DATASTORE.getSavedTrackCount()

    def page_at(self, index):
        # play track
        return SingleTrackPage(spotify_manager.DATASTORE.getSavedTrack(index), self)

class PlaceHolderPage(MenuPage):
    def __init__(self, header, previous_page, has_sub_page=True, is_title = False):
        super().__init__(header, previous_page, has_sub_page, is_title)

class BluetoothPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__("Bluetooth", previous_page, has_sub_page=True)
        self.is_title = False
        self.loaded = False
        self.devices = [("Scanning...", "")]

    def get_available_devices(self):
        if self.loaded:
            return

        def scan():
            if (platform == "darwin"):
                print("Scanning for bluetooth devices on Mac...")
                try:
                    result = subprocess.run(["blueutil", "--paired"], capture_output=True, text=True)
                    lines = result.stdout.strip().split("\n")
                    
                    devices = []
                    for line in lines:
                        mac_match = re.search(r"address: ([\w-]+)", line)
                        name_match = re.search(r'name: "(.*?)"', line)
                        
                        if mac_match and name_match:
                            mac_address = mac_match.group(1)
                            name = name_match.group(1)
                            devices.append((name, mac_address))

                except Exception as e:
                    print(f"Error scanning Bluetooth devices: {e}")
                    return []
            else:
                try:
                    found = bt_audio.scan(10)
                except Exception as e:
                    print(f"Error discovering Bluetooth devices on Raspberry Pi: {e}")
                    found = []
                labels = {"connected": " (connected)", "paired": " (paired)", "": ""}
                devices = [(name + labels[status], mac) for name, mac, status in found]
                if not devices:
                    devices = [("No devices found", "")]
                self.devices = devices
                self.loaded = True
                self.refresh_ui()
                return

            devices.sort()
            self.devices = devices
            self.loaded = True
            self.refresh_ui()

        # 🛠️ Run scanning in a separate thread so UI updates immediately
        threading.Thread(target=scan, daemon=True).start()
    
    def get_title(self):
        return "Bluetooth"

    def total_size(self):
        return len(self.devices)

    def page_at(self, index):
        """Returns a BluetoothDetailPage matching the styling of NetworkDetailPage."""
        name, mac_address = self.devices[index]
        return BluetoothDetailPage(self, name, mac_address)

    def nav_select(self):
        """Choosing a device opens its page and starts pairing/connecting immediately."""
        name, mac_address = self.devices[self.index]
        if not mac_address:  # "Scanning..." / "No devices found"
            return self
        detail = self.page_at(self.index)
        detail.nav_select()
        return detail
    
    def nav_back(self):
        self.loaded = False
        self.devices = [("Scanning...", "")]
        return super().nav_back()

    def render(self):
        self.get_available_devices()
        return super().render()
    
    def refresh_ui(self):
        """Forces UI update when device list is ready."""
        self.live_render = self.render()
    
class BluetoothDetailPage(MenuPage):
    def __init__(self, previous_page, device_name, mac_address=""):
        super().__init__(device_name, previous_page, has_sub_page=False)
        self.device_name = device_name
        self.mac_address = mac_address
        self.status_message = "Starting..." if mac_address else ""

    def update_status(self, message):
        self.status_message = message
        self.refresh_ui()

    def get_title(self):
        return f"{self.device_name} ({self.mac_address})"

    def total_size(self):
        return 0
    
    def pair_device(self):
        """Attempts to pair with the selected Bluetooth device."""
        if not self.mac_address:
            self.update_status("No valid MAC address.")
            print("No valid MAC address for pairing.")
            return

        self.update_status("Pairing...")
        
        print(f"Attempting to pair with {self.device_name} ({self.mac_address})...")
        
        # Open Bluetooth preferences (macOS doesn't allow direct pairing via command line)
        subprocess.run(["open", "x-apple.systempreferences:com.apple.preferences.Bluetooth"])
        self.update_status("Manually select in Bluetooth settings.")
        print(f"Manually select {self.device_name} in the macOS Bluetooth menu to complete pairing.")

    def pair_device_linux(self):
        """Pair, trust and connect the device, then send Spotify audio to it."""
        if not self.mac_address:
            self.update_status("Nothing to connect.")
            return
        if getattr(self, "busy", False):
            return
        self.busy = True

        def pair():
            try:
                bt_audio.pair_and_connect(self.mac_address, self.update_status)
            except Exception as e:
                print(f"Bluetooth connect error: {e}")
                self.update_status("Error. Try again.")
            finally:
                self.busy = False

        threading.Thread(target=pair, daemon=True).start()

    def nav_select(self):
        """Trigger pairing when the user presses select."""
        self.pair_device() if platform == "darwin" else self.pair_device_linux()
        return self  # Stay on the page while pairing happens

    def render(self):
        """Render the page with the status message."""
        lines = [LineItem(self.status_message, LINE_NORMAL)]
        return MenuRendering(header=self.get_title(), lines=lines)
    
    def refresh_ui(self):
        """Triggers UI update."""
        self.live_render = self.render()

    # def render(self):
    #     print(f"Selected: {self.device_name} ({self.mac_address})")
    #     self.pair_device() if platform == "darwin" else self.pair_device_linux()
    #     return super().render()



# ---------------------------------------------------------------------------
# Internet podcasts (Apple directory + RSS feeds, played with mpv)
# ---------------------------------------------------------------------------
class AsyncListPage(MenuPage):
    """A menu whose items load in the background, showing "Loading..." meanwhile."""
    def __init__(self, header, previous_page):
        super().__init__(header, previous_page, has_sub_page=True)
        self.items = None
        self.message = "Loading..."
        self.loading = False

    def load_items(self):
        return []

    def item_page(self, index):
        return None

    def _load(self):
        try:
            items = self.load_items()
            self.message = getattr(self, "empty_message", "Nothing here yet") if not items else ""
            self.items = items
        except Exception as e:
            print(f"{self.header}: loading failed: {type(e).__name__}: {e}")
            self.message = "Couldn't load. Try again."
            self.items = []
        self.loading = False

    def reload(self):
        self.items = None
        self.message = "Loading..."
        self.index = 0
        self.page_start = 0

    def total_size(self):
        return len(self.items) if self.items else 1

    def page_at(self, index):
        if not self.items:
            return PlaceHolderPage(self.message, self, has_sub_page=False)
        return self.item_page(index)

    def nav_select(self):
        if not self.items:
            if self.message.startswith("Couldn"):
                self.reload()  # select retries after an error
            return self
        return self.item_page(self.index)

    def render(self):
        if self.items is None and not self.loading:
            self.loading = True
            threading.Thread(target=self._load, daemon=True).start()
        return super().render()


WIFI_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 !@#$%&*-_.?+=/:;,'\"()[]~^<>{}|\\`"


class WifiPasswordRendering(SearchRendering):
    def __init__(self, network_name):
        super().__init__("", 0)
        self.title = "Password"
        self.status = "for " + network_name[:18]

    def get_active_char(self):
        c = WIFI_CHARS[self.active_char]
        return "spc" if c == " " else c

    def refresh(self):
        if not self.callback:
            return
        # show the end of long passwords so the newest letters stay visible
        self.callback(self.query[-14:], self.get_active_char(), self.loading, None)


class WifiPasswordPage(SearchPage):
    """Wheel picks a character, select adds it, << deletes, >> adds a space,
    play joins."""
    CHARS = WIFI_CHARS
    MAX_LEN = 63
    PLACEHOLDER = "Password"
    SUBMIT = "join"
    VOICE = False              # never speak a password out loud

    def __init__(self, previous_page, network):
        super().__init__(previous_page)
        self.network = network
        self.header = "Password"
        self.live_render = WifiPasswordRendering(network["ssid"])

    def nav_next(self):
        self._add(" ")                 # passwords can have several spaces in a row

    def nav_play(self):
        """Returns the page that joins the network (spotifypod switches to it)."""
        if self.listening:
            return None
        if not self.live_render.query:
            return None
        page = WifiConnectPage(self.previous_page, self.network)
        page.start(self.live_render.query)
        return page


class WifiConnectPage(MenuPage):
    def __init__(self, previous_page, network):
        super().__init__(network["ssid"], previous_page, has_sub_page=True)
        self.network = network
        self.status_message = "Connected" if network.get("connected") else ""
        self.busy = False
        self.failed = False

    def update_status(self, message):
        self.status_message = message

    def start(self, password=None):
        if self.busy:
            return
        self.busy = True
        self.failed = False

        def run():
            ok = False
            try:
                ok = wifi.connect(self.network["ssid"], password, self.network.get("secure", True),
                                  self.update_status)
            except Exception as e:
                print(f"Wi-Fi connect error: {type(e).__name__}: {e}")
                self.update_status("Error. Try again.")
            self.failed = not ok
            self.busy = False

        threading.Thread(target=run, daemon=True).start()

    def total_size(self):
        return 0

    def nav_select(self):
        if not self.busy and self.failed and self.network.get("secure", True):
            return WifiPasswordPage(self.previous_page, self.network)
        return self

    def render(self):
        lines = [LineItem(self.status_message, LINE_NORMAL)]
        if not self.busy and self.failed and self.network.get("secure", True):
            lines.append(LineItem("Select to type password", LINE_NORMAL))
        return MenuRendering(header=self.header, lines=lines)


class WifiPage(AsyncListPage):
    """Networks in range. Select one to join; asks for a password if needed."""
    def __init__(self, previous_page):
        super().__init__("Wi-Fi", previous_page)
        self.message = "Scanning..."

    def reload(self):
        super().reload()
        self.message = "Scanning..."

    def load_items(self):
        nets = wifi.scan()
        return [None] + nets if nets else []

    def item_page(self, index):
        n = self.items[index]
        if n is None:
            return PlaceHolderPage("Scan again", self, has_sub_page=False)
        label = n["ssid"] + (" (connected)" if n["connected"] else " (saved)" if n["saved"] else "")
        return PlaceHolderPage(label, self)

    def nav_select(self):
        if not self.items:
            if not self.loading:
                self.reload()
            return self
        n = self.items[self.index]
        if n is None:
            self.reload()
            return self
        if n["connected"]:
            return WifiConnectPage(self, n)
        if n["saved"] or not n["secure"]:
            page = WifiConnectPage(self, n)
            page.start()
            return page
        return WifiPasswordPage(self, n)


# ---------------------------------------------------------------------------
# Local music library (MUSIC_DIR/<Artist>/<Album>/<songs>, see local_music.py)
# ---------------------------------------------------------------------------
class LocalTrackListPage(AsyncListPage):
    """Songs; selecting one plays the whole list from there."""
    empty_message = "No songs"

    def __init__(self, header, previous_page, tracks_fn, context="", show_artist=False):
        super().__init__(header, previous_page)
        self.tracks_fn = tracks_fn
        self.context = context or header
        self.show_artist = show_artist

    def load_items(self):
        return self.tracks_fn()

    def item_page(self, index):
        track = self.items[index]
        queue = self.items
        context = self.context

        def start():
            music_player.play(queue, index, context)
            spotify_manager.playback_started()
        if _is_playing_now(track.path) and music_player.is_active():
            command = NowPlayingCommand()      # already playing: just show it
        else:
            command = NowPlayingCommand(lambda: spotify_manager.run_async(start))
        title = "%s - %s" % (track.title, track.artist) if self.show_artist else track.title
        return NowPlayingPage(self, title, command)


class LocalArtistPage(AsyncListPage):
    """One artist: All Songs, then each album."""
    def __init__(self, artist, previous_page):
        super().__init__(artist.name, previous_page)
        self.artist = artist

    def load_items(self):
        return [None] + self.artist.albums

    def item_page(self, index):
        item = self.items[index]
        if item is None:
            return LocalTrackListPage("All Songs", self, lambda: self.artist.tracks, self.artist.name)
        return LocalTrackListPage(item.name, self, lambda: item.tracks)


class LocalArtistsPage(AsyncListPage):
    empty_message = "Add music to ~/Music/iPod Music"

    def __init__(self, previous_page):
        super().__init__("Artists", previous_page)

    def load_items(self):
        return local_music.artists()

    def item_page(self, index):
        return LocalArtistPage(self.items[index], self)


class LocalAlbumsPage(AsyncListPage):
    empty_message = "Add music to ~/Music/iPod Music"

    def __init__(self, previous_page):
        super().__init__("Albums", previous_page)

    def load_items(self):
        return local_music.albums()

    def item_page(self, index):
        album = self.items[index]
        return LocalTrackListPage(album.name, self, lambda: album.tracks)


class LocalSongsPage(LocalTrackListPage):
    empty_message = "Add music to ~/Music/iPod Music"

    def __init__(self, previous_page):
        super().__init__("Songs", previous_page, local_music.songs, "All Songs", show_artist=True)

class PodcastsHomePage(MenuPage):
    def __init__(self, previous_page):
        super().__init__("Podcasts", previous_page, has_sub_page=True)
        self.pages = [MyPodcastsPage(self), TopPodcastsPage(self), PodcastSearchPage(self)]

    def total_size(self):
        return len(self.pages)

    def page_at(self, index):
        return self.pages[index]

    def nav_select(self):
        page = self.pages[self.index]
        if isinstance(page, AsyncListPage):
            page.reload()  # fresh list each time it is opened
        return page


class PodcastShowListPage(AsyncListPage):
    def __init__(self, header, previous_page, shows=None):
        super().__init__(header, previous_page)
        self.fixed_shows = shows
        if shows is not None:
            self.items = shows
            self.message = "No podcasts found" if not shows else ""

    def reload(self):
        if self.fixed_shows is None:
            super().reload()

    def item_page(self, index):
        return PodcastShowPage(self.items[index], self)


class MyPodcastsPage(PodcastShowListPage):
    def __init__(self, previous_page):
        super().__init__("My Podcasts", previous_page)

    def load_items(self):
        shows = podcasts.my_shows()
        if not shows:
            self.message = "Play a show to add it"
        return shows


class TopPodcastsPage(PodcastShowListPage):
    def __init__(self, previous_page):
        super().__init__("Top Podcasts", previous_page)

    def load_items(self):
        return podcasts.top_shows(50)


class PodcastShowPage(AsyncListPage):
    def __init__(self, show, previous_page):
        super().__init__(show.name, previous_page)
        self.show = show

    def load_items(self):
        return podcasts.episodes(self.show, 50)

    def item_page(self, index):
        episode = self.items[index]
        total = len(self.items)
        show = self.show

        def start():
            podcasts.remember_show(show)
            podcast_player.play(episode, index + 1, total)
            spotify_manager.podcast_started()

        if _is_playing_now(episode.audio_url) and podcast_player.is_active():
            command = NowPlayingCommand()      # already playing: just show it
        else:
            command = NowPlayingCommand(lambda: spotify_manager.run_async(start))
        return NowPlayingPage(self, episode.title, command)


class PodcastSearchPage(SearchPage):
    PLACEHOLDER = "Show name..."

    def __init__(self, previous_page):
        super().__init__(previous_page)
        self.header = "Search Podcasts"

    def run_search(self, query):
        self.live_render.loading = True
        self.live_render.refresh()
        try:
            results = podcasts.search(query.strip(), 25) if query.strip() else []
        except Exception as e:
            print(f"Podcast search failed: {type(e).__name__}: {e}")
            results = []
        self.live_render.results = results
        self.live_render.loading = False
        self.live_render.refresh()

    def results_page(self, results):
        page = PodcastShowListPage("Results", self, shows=results)
        # Start a fresh search next time this page is opened
        self.live_render = SearchRendering("", 0)
        return page

class WeatherRendering(Rendering):
    """Feeds the weather screen fresh data once a second while it is shown.
    page.page picks Now / Tides / Surf."""
    def __init__(self, page=None):
        super().__init__(WEATHER_RENDER)
        self.page = page
        self.callback = None
        self.after_id = None
        self.app = None

    def subscribe(self, app, callback):
        if callback == self.callback:
            self.refresh()        # e.g. next/previous page: redraw right away
            return
        new_callback = self.callback is None
        self.callback = callback
        self.app = app
        if new_callback:
            self.refresh()

    def refresh(self):
        if not self.callback:
            return
        if self.after_id:
            self.app.after_cancel(self.after_id)
        data = dict(weather.current())
        n = self.page.page if self.page else 0
        data["page"] = n
        data["marine_version"] = marine.version
        if n == 2:
            data["tides"] = marine.tides()
        elif n == 3:
            data["surf"] = marine.surf()
        self.callback(data)
        self.after_id = self.app.after(1000, lambda: self.refresh())

    def unsubscribe(self):
        if self.after_id and self.app:
            self.app.after_cancel(self.after_id)
        self.after_id = None
        self.callback = None
        self.app = None


class WeatherPage(MenuPage):
    """Now / Weekly / Tides / Surf. Next and previous buttons switch pages."""
    PAGES = 4

    def __init__(self, previous_page):
        super().__init__("Weather", previous_page, has_sub_page=True)
        self.page = 0
        self.live_render = WeatherRendering(self)

    def nav_next(self):
        self.page = (self.page + 1) % self.PAGES
        if self.page == 1:
            marine.tides()       # start loading the pages after this one early
        elif self.page == 2:
            marine.surf()

    def nav_prev(self):
        self.page = (self.page - 1) % self.PAGES

    def nav_back(self):
        self.page = 0            # open on "Now" next time
        return self.previous_page

    def nav_up(self):
        pass

    def nav_down(self):
        pass

    def nav_select(self):
        return self

    def render(self):
        return self.live_render


class PierCamRendering(Rendering):
    def __init__(self):
        super().__init__(PIERCAM_RENDER)

    def subscribe(self, app, callback):
        pass


PIER_CAM_RENDERING = PierCamRendering()
PIER_CAM_STATUS = ""          # shown on the blue screen when the cam had to close
PIER_CAM_MIN_FREE_MB = 60     # close the cam below this much available memory


def _mem_available_mb():
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return 9999
class PierCamPage(MenuPage):
    """Scripps Pier underwater cam: hourly daylight photos from the archive on the
    Pi 4 (see piercam.py), full screen. Wheel steps through older/newer photos,
    select shows or hides the date overlay, play/pause jumps to the newest and
    checks for new ones, menu goes back."""

    def __init__(self, previous_page):
        super().__init__("Pier Cam", previous_page, has_sub_page=True)
        self.index = 0
        self.overlay = False
        self.live_render = NewsRendering(self)
        self.opened = False
        self._photo = (None, None)          # (path, resized image) of the last drawn photo

    def _current(self):
        if not piercam.photos:
            return None
        self.index = max(0, min(self.index, len(piercam.photos) - 1))
        return piercam.photos[self.index]

    def render(self):
        if not self.opened:
            self.opened = True
            self.index = 0
            self.overlay = False
            piercam.refresh()
        return self.live_render

    LOAD_MORE_WITHIN = 12             # start fetching the next page this close to the end

    def nav_up(self):                 # clockwise: older
        if self.index < len(piercam.photos) - 1:
            self.index += 1
            self._fetch_if_missing()
        if self.index >= len(piercam.photos) - self.LOAD_MORE_WITHIN:
            piercam.load_more()

    def nav_down(self):               # counter-clockwise: newer
        if self.index > 0:
            self.index -= 1
            self._fetch_if_missing()

    def _fetch_if_missing(self):
        p = self._current()
        if p and not piercam.has_image(p["name"]):
            piercam.want_images([p["name"]], first=True)

    def nav_select(self):
        self.overlay = not self.overlay
        return self

    def nav_play(self):
        self.index = 0
        piercam.refresh()

    def nav_back(self):
        self.opened = False
        return self.previous_page

    def state_key(self):
        p = self._current()
        return (piercam.version, piercam.loading, piercam.error, self.index, self.overlay, piercam.more,
                p and p["name"], p and piercam.has_image(p["name"]))

    def _fill(self, path, size):
        """The photo scaled to cover the whole screen, cropped at the sides."""
        from PIL import Image
        if self._photo[0] == (path, size):
            return self._photo[1]
        im = Image.open(path).convert("RGB")
        W, H = size
        scale = max(W / im.width, H / im.height)
        im = im.resize((max(W, round(im.width * scale)), max(H, round(im.height * scale))), Image.LANCZOS)
        left, top = (im.width - W) // 2, (im.height - H) // 2
        im = im.crop((left, top, left + W, top + H))
        self._photo = ((path, size), im)
        return im

    def compose(self, theme, size, info):
        from PIL import Image, ImageDraw
        W, H = size
        p = self._current()
        img = None
        if p and piercam.has_image(p["name"]):
            try:
                img = self._fill(piercam.image_path(p["name"]), size).copy()
            except OSError:
                img = None
        big, small = themes.font("bold", 26), themes.font("regular", 17)
        if img is None:
            img = Image.new("RGB", size, "#0B2A4A")
            d = ImageDraw.Draw(img)
            msg = piercam.error or "Loading Pier Cam..."
            d.text(((W - d.textlength(msg, font=big)) / 2, H / 2 - 16), msg, font=big, fill="#FFFFFF")
            sub = "Menu to go back"
            d.text(((W - d.textlength(sub, font=small)) / 2, H / 2 + 22), sub, font=small, fill="#B8CCE4")
            return img
        if not self.overlay:
            return img
        # date overlay: a dark band along the bottom
        band = 96
        shade = Image.new("RGBA", (W, band), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for y in range(band):
            sd.line([(0, y), (W, y)], fill=(0, 0, 0, int(190 * min(1.0, y / (band * 0.45)))))
        img = img.convert("RGBA")
        img.alpha_composite(shade, (0, H - band))
        img = img.convert("RGB")
        d = ImageDraw.Draw(img)
        d.text((20, H - 66), piercam.label(p), font=big, fill="#FFFFFF")
        count = "%d of %d%s" % (self.index + 1, len(piercam.photos), "+" if piercam.more else "")
        d.text((W - 20 - d.textlength(count, font=small), H - 60), count, font=small, fill="#D8E2EE")
        hint = "Wheel: older/newer  \u2022  Play: latest  \u2022  Select: hide"
        d.text((20, H - 30), hint, font=small, fill="#B8C6D6")
        return img


# ---------------------------------------------------------------------------
# Settings (Homepage ticks, Wi-Fi, Bluetooth, Theme); saved by settings.py
# ---------------------------------------------------------------------------
class ChoicePage(MenuPage):
    """A list of options; select acts on the highlighted one and stays here."""
    def options(self):
        return []          # [(label, checked)]

    def choose(self, index):
        pass

    def total_size(self):
        return len(self.options())

    def page_at(self, index):
        label, checked = self.options()[index]
        return PlaceHolderPage(("\u2611 " if checked else "\u2610 ") + label, self, has_sub_page=False)

    def nav_select(self):
        if self.total_size():
            self.choose(self.index)
        return self


class HomepageSettingsPage(ChoicePage):
    def __init__(self, previous_page, root):
        super().__init__("Homepage", previous_page, has_sub_page=True)
        self.root = root

    def options(self):
        return [(label, not settings.is_hidden(label)) for label, _ in self.root.home_items]

    def choose(self, index):
        settings.toggle_hidden(self.root.home_items[index][0])


class ThemeSettingsPage(ChoicePage):
    def __init__(self, previous_page):
        super().__init__("Theme", previous_page, has_sub_page=True)

    def options(self):
        current = settings.theme()
        return [(label, key == current) for key, label in settings.THEMES]

    def choose(self, index):
        settings.set("theme", settings.THEMES[index][0])


class BacklightSettingsPage(ChoicePage):
    """Settings > Backlight: turn the screen off now, brightness (when the PWM
    overlay is active), and the sleep timer. Brightness changes show at once."""
    def __init__(self, previous_page):
        super().__init__("Backlight", previous_page, has_sub_page=True)

    def _rows(self):
        """[(label, checked, action)] in display order."""
        rows = [("Turn Off Now", False, backlight.off)]   # any wheel touch or button wakes it
        if backlight.has_brightness():
            current = backlight.level()
            rows += [("Brightness " + label, pct == current, lambda p=pct: backlight.set_level(p))
                     for pct, label in backlight.LEVELS]
        current = backlight.timeout_seconds()
        rows += [("Sleep after " + label, secs == current,
                  lambda s=secs: settings.set("screen_timeout", s))
                 for secs, label in backlight.TIMEOUTS]
        return rows

    def options(self):
        return [(label, checked) for label, checked, _ in self._rows()]

    def page_at(self, index):
        if index == 0:     # an action, not an option: no checkbox
            return PlaceHolderPage("Turn Off Now", self, has_sub_page=False)
        return super().page_at(index)

    def choose(self, index):
        self._rows()[index][2]()


class SystemRendering(Rendering):
    """Pushes fresh system stats to the screen every 2 s while it is shown."""
    def __init__(self):
        super().__init__(SYSTEM_RENDER)
        self.callback = None
        self.after_id = None
        self.app = None

    def subscribe(self, app, callback):
        if callback == self.callback:
            return
        first = self.callback is None
        self.callback, self.app = callback, app
        if first:
            self.refresh()

    def refresh(self):
        if not self.callback:
            return
        try:
            rows = system_info.stats()
        except Exception as e:
            rows = [{"label": "Error", "value": str(e)[:30], "fraction": None, "warn": True}]
        self.callback(rows)
        self.after_id = self.app.after(2000, self.refresh)

    def unsubscribe(self):
        if self.after_id and self.app:
            self.app.after_cancel(self.after_id)
        self.callback = self.after_id = self.app = None


class SystemPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__("System", previous_page, has_sub_page=True)
        self.live_render = SystemRendering()

    def nav_up(self):
        pass

    def nav_down(self):
        pass

    def nav_select(self):
        return self

    def render(self):
        return self.live_render


# ---------------------------------------------------------------------------
# Games
# ---------------------------------------------------------------------------
class GameRendering(Rendering):
    """Runs the game loop (~30 fps) while the game screen is shown."""
    def __init__(self, page):
        super().__init__(GAME_RENDER)
        self.page = page
        self.app = self.frame = self.after_id = None

    def subscribe(self, app, frame):
        if self.frame is frame and self.after_id:
            return
        self.app, self.frame = app, frame
        frame.prepare()
        self.tick()

    def tick(self):
        game = self.page.game
        game.update()
        if game.best != self.page.saved_best:       # new high score: save it right away
            settings.set(self.page.best_key, game.best)
            self.page.saved_best = game.best
        self.frame.draw(game)
        self.after_id = self.app.after(33, self.tick)

    def unsubscribe(self):
        if self.after_id and self.app:
            self.app.after_cancel(self.after_id)
        self.app = self.frame = self.after_id = None


class GamePage(MenuPage):
    """Any game module's Game: wheel aims/moves, select acts, play/pause pauses,
    menu leaves (the game pauses). The best score is kept in settings[best_key]."""
    keeps_screen_on = True

    def __init__(self, title, game_class, best_key, previous_page):
        super().__init__(title, previous_page, has_sub_page=True)
        self.best_key = best_key
        self.saved_best = settings.get(best_key) or 0
        self.game = game_class(best=self.saved_best)
        self.live_render = GameRendering(self)

    def nav_up(self):
        self.game.aim(+1)      # clockwise: aim right

    def nav_down(self):
        self.game.aim(-1)

    def nav_select(self):
        self.game.press_select()
        return self

    def nav_play(self):
        self.game.press_play()

    def nav_back(self):
        if hasattr(self.game, "on_leave"):
            self.game.on_leave()     # the game decides (solitaire puts held cards back)
        elif self.game.state == "playing":
            self.game.press_play()   # pause while away
        return self.previous_page

    def render(self):
        return self.live_render


class GamesPage(MenuPage):
    def __init__(self, previous_page):
        super().__init__("Games", previous_page, has_sub_page=True)
        self.pages = [
            GamePage("Sky Guard", skyguard.Game, "skyguard_best", self),
            GamePage("Subhunt", subhunt.Game, "subhunt_best", self),
            GamePage("Rebound", rebound.Game, "rebound_best", self),
            GamePage("Solitaire", solitaire.Game, "solitaire_best", self),
            GamePage("Coastline", coastline.Game, "coastline_best", self),
            GamePage("Ridge Run", ridgerun.Game, "ridgerun_best", self),
        ]

    def total_size(self):
        return len(self.pages)

    def page_at(self, index):
        return self.pages[index]


# ---------------------------------------------------------------------------
# News
# ---------------------------------------------------------------------------
def _header_info():
    np = spotify_manager.DATASTORE.now_playing
    playing = None if not np else bool(np.get("is_playing"))
    return (playing, wifi.is_connected(), bt_audio.bluetooth_connected())


class NewsRendering(Rendering):
    """Draws a news page as one image; redraws when stories or thumbnails arrive."""
    def __init__(self, page):
        super().__init__(NEWS_RENDER)
        self.page = page
        self.app = self.frame = self.after_id = None
        self.key = None

    def subscribe(self, app, frame):
        self.app, self.frame = app, frame
        self.draw()
        if not self.after_id:
            self.poll()

    def poll(self):
        self.draw()
        self.after_id = self.app.after(700, self.poll)

    def draw(self):
        size = self.frame.size()
        theme = settings.theme()
        info = _header_info()
        key = (news.version, self.page.state_key(), theme, size, info)
        if key != self.key:
            self.key = key
            self.frame.show(self.page.compose(theme, size, info))

    def unsubscribe(self):
        if self.after_id and self.app:
            self.app.after_cancel(self.after_id)
        self.app = self.frame = self.after_id = None
        self.key = None


class NewsPage(MenuPage):
    """Top stories, 3 per screen with thumbnails. Select opens a story."""
    def __init__(self, previous_page):
        super().__init__("News", previous_page, has_sub_page=True)
        self.index = self.start = 0
        self.live_render = NewsRendering(self)

    def render(self):
        news.refresh()            # only fetches if the stories are older than 10 min
        return self.live_render

    def _clamp(self, count):
        self.index = max(0, min(self.index, count - 1))
        if self.index < self.start:
            self.start = self.index
        elif self.index >= self.start + news.ROWS:
            self.start = self.index - news.ROWS + 1

    def nav_up(self):             # clockwise: next story
        self.index += 1
        self._clamp(len(news.stories()))

    def nav_down(self):
        self.index -= 1
        self._clamp(len(news.stories()))

    def nav_select(self):
        items = news.stories()
        if not items:
            news.refresh(force=True)
            return self
        self._clamp(len(items))
        return NewsStoryPage(self, items[self.index])

    def nav_play(self):
        news.refresh(force=True)  # play/pause on the list: fetch fresh stories now

    def state_key(self):
        return (self.index, self.start)

    def compose(self, theme, size, info):
        items = news.stories()
        self._clamp(max(1, len(items)))
        return news.render_list(theme, size, items, self.index, self.start, info)


class NewsStoryPage(MenuPage):
    """One story: big picture, headline, summary. The wheel scrolls."""
    STEP = 81            # about 3 lines per wheel click

    def __init__(self, previous_page, story):
        super().__init__("News", previous_page, has_sub_page=False)
        self.story = story
        self.offset = 0
        self.layer = self.layer_key = None
        self.live_render = NewsRendering(self)
        news.fetch_large(story)

    def render(self):
        return self.live_render

    def nav_up(self):
        self.offset += self.STEP

    def nav_down(self):
        self.offset = max(0, self.offset - self.STEP)

    def nav_select(self):
        return self

    def state_key(self):
        return self.offset

    def compose(self, theme, size, info):
        key = (theme, size, news.version)
        if key != self.layer_key:
            self.layer = news.story_layout(theme, size, self.story)
            self.layer_key = key
        x0, y0, x1, y1 = themes.content_box(theme, size)
        self.offset = max(0, min(self.offset, self.layer.height - int(y1 - y0)))
        return news.render_story(theme, size, self.layer, self.offset, info)


# ---------------------------------------------------------------------------
# Google (Gemini answers)
# ---------------------------------------------------------------------------
class GooglePage(MenuPage):
    """Type a question with the wheel, then read Gemini's answer.

    Typing: wheel picks a letter, select adds it, prev deletes, next adds a
    space, play asks. With nothing typed, play listens to a spoken question
    from the Bluetooth mic (voice.py) and play again sends it. Answer: wheel
    scrolls, select starts a new question, menu goes back to edit the
    question, play asks again after an error."""
    STEP = 87             # about 3 lines per wheel click

    def __init__(self, previous_page):
        super().__init__("Google", previous_page, has_sub_page=True)
        self.query = ""
        self.char = 0
        self.asked = None          # the question whose answer is showing, or None while typing
        self.listening = False
        self.status = ""           # a note on the typing screen (e.g. the mic didn't start)
        self.offset = 0
        self.layer = self.layer_key = None
        self.live_render = NewsRendering(self)

    def render(self):
        return self.live_render

    def nav_up(self):
        if self.asked:
            self.offset += self.STEP
        elif not self.listening:
            self.char = (self.char + 1) % len(gemini_search.CHARS)
            self.status = ""

    def nav_down(self):
        if self.asked:
            self.offset = max(0, self.offset - self.STEP)
        elif not self.listening:
            self.char = (self.char - 1) % len(gemini_search.CHARS)
            self.status = ""

    # --- voice ---------------------------------------------------------------
    def _start_listening(self):
        err = voice.begin()
        self.listening, self.status = not err, err

    def _finish_listening(self, send=True):
        self.listening = False
        wav = voice.end()
        if not send:
            return
        if wav:
            self.asked = gemini_search.ask_audio(wav)
            self.offset = 0
        else:
            self.status = voice.error

    def nav_select(self):
        if self.listening:
            return self
        if self.asked:                 # new question
            self.asked = None
            self.query = ""
            self.char = 0
        elif len(self.query) < gemini_search.MAX_QUERY:
            self.query += gemini_search.CHARS[self.char]
        return self

    def nav_prev(self):
        if not self.asked and not self.listening:
            self.query = self.query[:-1]

    def nav_next(self):
        if not self.asked and not self.listening and self.query and not self.query.endswith(" ") \
                and len(self.query) < gemini_search.MAX_QUERY:
            self.query += " "

    def nav_play(self):
        if self.listening:
            self._finish_listening()
        elif self.asked:
            gemini_search.answer(self.asked, retry=True)   # asks again only if it failed
        elif not self.query.strip():
            self._start_listening()
        elif self.query.strip():
            self.asked = self.query.strip()
            self.offset = 0
            gemini_search.answer(self.asked, retry=True)

    def nav_back(self):
        if self.listening:             # cancel
            self._finish_listening(send=False)
            return self
        if self.asked:                 # back to editing the question
            self.asked = None
            return self
        return self.previous_page

    def state_key(self):
        if self.listening and not voice.recording():   # hit the time limit
            self._finish_listening()
        return (gemini_search.version, self.query, self.char, self.asked, self.offset,
                self.listening, self.status)

    def compose(self, theme, size, info):
        if not self.asked:
            return gemini_search.render_query(theme, size, self.query, self.char, info,
                                              self.status, self.listening)
        rec = gemini_search.answer(self.asked)
        key = (theme, size, self.asked, gemini_search.version)
        if key != self.layer_key:
            self.layer = gemini_search.answer_layout(theme, size, self.asked, rec)
            self.layer_key = key
        x0, y0, x1, y1 = themes.content_box(theme, size)
        self.offset = max(0, min(self.offset, self.layer.height - int(y1 - y0)))
        return gemini_search.render_answer(theme, size, self.layer, self.offset, info)


# ---------------------------------------------------------------------------
# YouTube
# ---------------------------------------------------------------------------
class YouTubeHomePage(MenuPage):
    """YouTube menu: Latest Videos (your channels) and Search."""
    def __init__(self, previous_page):
        super().__init__("YouTube", previous_page, has_sub_page=True)
        self.pages = [YouTubePage(self), YouTubeSearchPage(self)]

    def total_size(self):
        return len(self.pages)

    def page_at(self, index):
        return self.pages[index]

    def nav_select(self):
        return self.pages[self.index]


class YouTubeSearchPage(SearchPage):
    PLACEHOLDER = "Search YouTube..."

    def __init__(self, previous_page):
        super().__init__(previous_page)
        self.header = "Search YouTube"

    def run_search(self, query):
        self.live_render.loading = True
        self.live_render.refresh()
        try:
            results = youtube.search(query.strip())
            self.voice_status = "" if results else "No videos found."
        except Exception as e:
            print("youtube search failed: %s: %s" % (type(e).__name__, e))
            results = None
            self.voice_status = str(e)[:80] if isinstance(e, RuntimeError) else "Search failed. Check Wi-Fi."
        self.live_render.loading = False
        if results:
            self.live_render.results = results
        self.live_render.refresh()

    def results_page(self, results):
        page = YouTubeResultsPage(self, results, self.live_render.query)
        self.live_render = SearchRendering("", 0)    # a fresh search next time
        return page


class YouTubePage(NewsPage):
    """Latest videos from features.YOUTUBE_CHANNELS, 3 per screen. Select plays."""
    def __init__(self, previous_page):
        MenuPage.__init__(self, "Latest Videos", previous_page, has_sub_page=True)
        self.index = self.start = 0
        self.live_render = NewsRendering(self)

    def items(self):
        return youtube.videos()

    def render(self):
        youtube.refresh()
        return self.live_render

    def nav_up(self):
        self.index += 1
        self._clamp(len(self.items()))

    def nav_down(self):
        self.index -= 1
        self._clamp(len(self.items()))

    def nav_select(self):
        items = self.items()
        if not items:
            youtube.refresh(force=True)
            return self
        self._clamp(len(items))
        return YouTubeVideoPage(self, items[self.index])

    def nav_play(self):
        youtube.refresh(force=True)

    def state_key(self):
        return (self.index, self.start, youtube.version)

    def note(self, items):
        return youtube.status or ("" if items else "Loading videos...")

    def compose(self, theme, size, info):
        items = self.items()
        self._clamp(max(1, len(items)))
        return news.render_list(theme, size, items, self.index, self.start, info, title="YouTube",
                                meta=lambda v: "%s  \u2022  %s" % (v.get("channel", ""), news.ago(v.get("published"))),
                                note=self.note(items))


class YouTubeResultsPage(YouTubePage):
    """Search results, shown and played like Latest Videos."""
    def __init__(self, previous_page, results, query):
        super().__init__(previous_page)
        self.results = results
        self.header = query

    def items(self):
        return self.results

    def render(self):
        return self.live_render

    def nav_play(self):
        pass

    def note(self, items):
        return "" if items else "No videos found."


class YouTubeVideoPage(MenuPage):
    """Plays one video full-screen. Play/pause pauses, wheel = volume,
    next/previous skip 10 s, menu closes the video, select replays after it ends."""
    keeps_screen_on = True

    def __init__(self, previous_page, video):
        super().__init__("YouTube", previous_page, has_sub_page=True)
        self.video = video
        self.started = False
        self.live_render = NewsRendering(self)

    def render(self):
        if not self.started:
            self.started = True
            youtube.play(self.video)
        return self.live_render

    def nav_up(self):
        bt_audio.change_volume(+1)

    def nav_down(self):
        bt_audio.change_volume(-1)

    def nav_play(self):
        if youtube.is_open():
            youtube.toggle_pause()

    def nav_next(self):
        if youtube.is_open():
            youtube.seek(+10)

    def nav_prev(self):
        if youtube.is_open():
            youtube.seek(-10)

    def nav_select(self):
        if not youtube.is_open():
            youtube.play(self.video)       # play again after it finished or was closed
        return self

    def nav_back(self):
        youtube.stop()
        return self.previous_page

    def state_key(self):
        return (youtube.is_open(), youtube.error, bt_audio.volume_message())

    def compose(self, theme, size, info):
        """What shows on the iPod screen when the video isn't covering it."""
        from PIL import ImageDraw
        st = themes.STYLE[theme]
        img = themes.render_frame(theme, size, "YouTube", *info)
        x0, y0, x1, y1 = [int(v) for v in themes.content_box(theme, size)]
        w = x1 - x0
        th = int((y1 - y0) * 0.55)
        tw = min(w - 32, int(th * 16 / 9))
        thumb = news._image(self.video.get("thumb"), tw, th)
        tx = x0 + (w - tw) // 2
        if thumb:
            img.paste(thumb, (tx, y0 + 12))
        d = ImageDraw.Draw(img)
        f = themes.font("bold", 21)
        y = y0 + th + 24
        for line in themes.wrap(f, self.video.get("title", ""), w - 32, 2):
            d.text((x0 + 16, y), line, font=f, fill=st["text"])
            y += f.size + 5
        if youtube.error:
            msg = youtube.error + " - select to try again"
        elif youtube.is_open():
            msg = bt_audio.volume_message() or "Loading video..."
        else:
            msg = "Select to play again  \u2022  Menu to go back"
        f2 = themes.font("regular", 16)
        d.text((x0 + 16, y + 6), msg, font=f2, fill=st["muted"])
        return img


class VinylPage(MenuPage):
    """Paul's live vinyl stream (paulmercur.io), full-screen. Play/pause drops the
    stylus on the record (stream plays) or lifts it; wheel = volume; menu closes it."""
    keeps_screen_on = True

    def __init__(self, previous_page):
        super().__init__("Vinyl Stream", previous_page, has_sub_page=True)
        self.started = False
        self.live_render = NewsRendering(self)

    def render(self):
        if not self.started:
            self.started = True
            vinyl.open_page()
        return self.live_render

    def nav_up(self):
        bt_audio.change_volume(+1)

    def nav_down(self):
        bt_audio.change_volume(-1)

    def nav_play(self):
        vinyl.toggle_arm()

    def nav_select(self):
        if not vinyl.is_open():
            vinyl.open_page()
        return self

    def nav_back(self):
        vinyl.close()
        self.started = False
        return self.previous_page

    def state_key(self):
        return (vinyl.is_open(), vinyl.error, bt_audio.volume_message())

    def compose(self, theme, size, info):
        """Shown on the iPod screen while the page loads or after it closed."""
        from PIL import ImageDraw
        st = themes.STYLE[theme]
        img = themes.render_frame(theme, size, "Vinyl Stream", *info)
        x0, y0, x1, y1 = [int(v) for v in themes.content_box(theme, size)]
        d = ImageDraw.Draw(img)
        cx, cy, r = (x0 + x1) // 2, y0 + int((y1 - y0) * 0.38), int((y1 - y0) * 0.27)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#111111")
        for k in (0.85, 0.7, 0.55):
            rr = int(r * k)
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline="#2a2a2a", width=2)
        d.ellipse((cx - r // 3, cy - r // 3, cx + r // 3, cy + r // 3), fill="#C8962E")
        d.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill="#111111")
        if vinyl.error:
            msg = vinyl.error + " - select to try again"
        elif vinyl.is_open():
            msg = bt_audio.volume_message() or "Opening the turntable..."
        else:
            msg = "Select to open  \u2022  Menu to go back"
        f = themes.font("bold", 20)
        w = d.textlength(msg, font=f)
        d.text(((x0 + x1 - w) // 2, cy + r + 24), msg, font=f, fill=st["text"])
        f2 = themes.font("regular", 15)
        hint = "Play/pause moves the stylus"
        d.text(((x0 + x1 - d.textlength(hint, font=f2)) // 2, cy + r + 54), hint, font=f2, fill=st["muted"])
        return img


class ShutDownPage(MenuPage):
    """Last home-menu item. Asks first: select powers the iPod off, menu cancels."""
    def __init__(self, previous_page):
        super().__init__("Shut Down", previous_page, has_sub_page=True)
        self.live_render = NewsRendering(self)
        self.shutting_down = False

    def render(self):
        return self.live_render

    def nav_select(self):
        if not self.shutting_down:
            self.shutting_down = True
            threading.Thread(target=self._power_off, daemon=True).start()
        return self

    def _power_off(self):
        import os, time
        try:
            youtube.stop()
            vinyl.close()
            podcast_player.stop()      # saves the podcast position
            music_player.stop()
            music_player.stop_all_players()
        except Exception as e:
            print("shut down: stopping players failed:", e)
        os.sync()
        time.sleep(1.5)                # let "Shutting down..." show first
        subprocess.run(["sudo", "shutdown", "-h", "now"])

    def nav_back(self):
        if self.shutting_down:
            return self
        return self.previous_page

    def state_key(self):
        return (self.shutting_down,)

    def compose(self, theme, size, info):
        from PIL import ImageDraw
        st = themes.STYLE[theme]
        img = themes.render_frame(theme, size, "Shut Down", *info)
        x0, y0, x1, y1 = [int(v) for v in themes.content_box(theme, size)]
        d = ImageDraw.Draw(img)
        cx, cy, r = (x0 + x1) // 2, y0 + int((y1 - y0) * 0.33), int((y1 - y0) * 0.16)
        # power symbol
        w = max(6, r // 5)
        d.arc((cx - r, cy - r, cx + r, cy + r), start=-60, end=240, fill=st["text"], width=w)
        d.line((cx, cy - r - w // 2, cx, cy - r // 6), fill=st["text"], width=w)
        if self.shutting_down:
            lines = [("Shutting down...", "bold", 26, st["text"]),
                     ("Wait for the screen to go dark", "regular", 17, st["muted"]),
                     ("before switching off power.", "regular", 17, st["muted"])]
        else:
            lines = [("Shut down the iPod?", "bold", 26, st["text"]),
                     ("Select to shut down", "regular", 19, st["text"]),
                     ("Menu to cancel", "regular", 19, st["muted"])]
        y = cy + r + 34
        for text, kind, size_, col in lines:
            f = themes.font(kind, size_)
            d.text(((x0 + x1 - d.textlength(text, font=f)) // 2, y), text, font=f, fill=col)
            y += size_ + 14
        return img


class SettingsPage(MenuPage):
    def __init__(self, previous_page, root):
        super().__init__("Settings", previous_page, has_sub_page=True)
        self.pages = [HomepageSettingsPage(self, root), WifiPage(self), BluetoothPage(self), ThemeSettingsPage(self),
                      BacklightSettingsPage(self), SystemPage(self)]

    def total_size(self):
        return len(self.pages)

    def page_at(self, index):
        return self.pages[index]

class RootPage(MenuPage):
    def __init__(self, previous_page):
        if features.SPOTIFY_ENABLED:
            title = "Paul's Spotify"
            library = [("Artists", ArtistsPage(self)), ("Albums", AlbumsPage(self)),
                       ("New Releases", NewReleasesPage(self)), ("Playlists", PlaylistsPage(self)),
                       ("Search", SearchPage(self))]
        else:
            title = "Paul's iPod"
            library = [("Artists", LocalArtistsPage(self)), ("Albums", LocalAlbumsPage(self)),
                       ("Songs", LocalSongsPage(self))]
        super().__init__(title, previous_page, has_sub_page=True)
        # (label, page): the main menu items that Settings > Homepage can hide
        self.home_items = library + [
            ("Podcasts", PodcastsHomePage(self)),
            ("News", NewsPage(self)),
            ("Google", GooglePage(self)),
            ("YouTube", YouTubeHomePage(self)),
            ("Vinyl Stream", VinylPage(self)),
            ("Weather", WeatherPage(self)),
            ("Pier Cam", PierCamPage(self)),
            ("Games", GamesPage(self)),
        ]
        self.settings_page = SettingsPage(self, self)
        self.shut_down_page = ShutDownPage(self)
        self.now_playing_page = NowPlayingPage(self, "Now Playing", NowPlayingCommand())
        self.index = 0
        self.page_start = 0

    def get_pages(self):
        pages = [page for label, page in self.home_items if not settings.is_hidden(label)]
        pages.append(self.settings_page)    # always shown, so nothing gets locked out
        pages.append(self.shut_down_page)   # always last
        if spotify_manager.DATASTORE.now_playing:
            pages.insert(0, self.now_playing_page)   # top of the list while something plays
        return pages

    def render(self):
        # items can disappear (unticked, or nothing playing): keep the cursor in range
        last = self.total_size() - 1
        if self.index > last:
            self.index = last
        if self.page_start > self.index:
            self.page_start = self.index
        if self.page_start < self.index - MENU_PAGE_SIZE + 1:
            self.page_start = self.index - MENU_PAGE_SIZE + 1
        return super().render()

    def total_size(self):
        return len(self.get_pages())

    def page_at(self, index):
        return self.get_pages()[index]


    
