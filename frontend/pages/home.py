"""The home menu (RootPage) and the startup library load. spotifypod.py shows RootPage
first; every other page is reached from it."""
import spotify_manager
from system import settings
import features
from playback import local_music
from playback import music_player
import time
import threading
from pages.app import GooglePage, NewsPage, PierCamPage, VinylPage, WeatherPage, YouTubeHomePage
from pages.base import MENU_PAGE_SIZE, MenuPage, NowPlayingCommand, NowPlayingPage, SearchPage, _online
from pages.game import GamesPage
from pages.music import AlbumsPage, ArtistsPage, LocalAlbumsPage, LocalArtistsPage, LocalSongsPage, NewReleasesPage, PlaylistsPage
from pages.podcast import PodcastsHomePage
from pages.settings import SettingsPage, ShutDownPage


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
