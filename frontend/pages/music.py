"""Music library pages: local Artists/Albums/Songs and the (disabled) Spotify library."""
import spotify_manager
from playback import local_music
from playback import music_player
import re as re
from functools import lru_cache
from pages.base import AsyncListPage, MenuPage, NowPlayingCommand, NowPlayingPage, PlaceHolderPage, _is_playing_now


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


class LocalPlaylistsPage(AsyncListPage):
    empty_message = "Add .m3u playlists to ~/Music/Playlists"

    def __init__(self, previous_page):
        super().__init__("Playlists", previous_page)

    def load_items(self):
        return local_music.playlists()

    def item_page(self, index):
        name, path = self.items[index]
        return LocalTrackListPage(name, self, lambda: local_music.playlist_tracks(path), name, show_artist=True)


class MusicPage(MenuPage):
    """Music on the home menu: Artists, Albums, Songs and Playlists."""
    def __init__(self, previous_page):
        super().__init__("Music", previous_page, has_sub_page=True)
        self.pages = [LocalArtistsPage(self), LocalAlbumsPage(self), LocalSongsPage(self), LocalPlaylistsPage(self)]

    def total_size(self):
        return len(self.pages)

    def page_at(self, index):
        return self.pages[index]

    def nav_select(self):
        page = self.pages[self.index]
        if isinstance(page, LocalPlaylistsPage):
            page.reload()  # pick up playlist files added since last time
        return page
