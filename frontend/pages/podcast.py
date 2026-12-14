"""Podcast pages: subscriptions, top charts, search, shows and episodes."""
import spotify_manager
from playback import podcasts
from playback import podcast_player
from pages.base import AsyncListPage, MenuPage, NowPlayingCommand, NowPlayingPage, SearchPage, SearchRendering, _is_playing_now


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
