"""Podcast pages: subscriptions, top charts, search, shows and episodes."""
import threading

import spotify_manager
import themes
from PIL import ImageDraw
from playback import cover_art
from playback import podcasts
from playback import podcast_player
from pages.base import (AsyncListPage, MenuPage, NewsRendering, NowPlayingCommand, NowPlayingPage, SearchPage,
                        SearchRendering, _is_playing_now)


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
    """The top chart: #1 and #2 as big artwork tiles side by side, then the rest as a
    list below them. The wheel goes tile, tile, then down the list; the tiles scroll
    away like the rows do."""
    ROWS = 6          # screen height in rows, as in the menus
    TILE_ROWS = 3     # the two tiles take the top half
    TILES = 2

    def __init__(self, previous_page):
        super().__init__("Top Podcasts", previous_page)
        self.top = 0                  # first visible row unit
        self.live_render = NewsRendering(self)

    def load_items(self):
        return podcasts.top_shows(50)

    def reload(self):
        super().reload()
        self.top = 0

    def render(self):
        if self.items is None and not self.loading:
            self.loading = True
            threading.Thread(target=self._load, daemon=True).start()
        return self.live_render

    # row units: the tiles fill units 0-2; show k (k >= 2) is unit k + 1
    def _units(self):
        n = len(self.items or [])
        return self.TILE_ROWS + max(0, n - self.TILES)

    def _clamp(self):
        n = len(self.items or [])
        self.index = max(0, min(self.index, n - 1)) if n else 0
        if self.index < self.TILES:
            self.top = 0
            return
        u = self.index + 1
        if u < self.top:
            self.top = u
        elif u >= self.top + self.ROWS:
            self.top = u - self.ROWS + 1
        self.top = max(0, min(self.top, self._units() - self.ROWS))

    def nav_up(self):             # clockwise: next show
        self.index += 1
        self._clamp()

    def nav_down(self):
        self.index -= 1
        self._clamp()

    def _art(self, show, size):
        return cover_art.request(getattr(show, "artwork", None), size)

    def state_key(self):
        items = self.items or []
        size = getattr(self, "_art_size", 0)
        arts = tuple(bool(self._art(s, size)) for s in items[:self.TILES]) if size else ()
        return (self.index, self.top, len(items), self.message, arts)

    def compose(self, theme, size, info):
        img = themes.render_frame(theme, size, self.header, *info)
        st = themes.STYLE[theme]
        x0, y0, x1, y1 = [int(v) for v in themes.content_box(theme, size)]
        items = self.items or []
        if not items:
            f = themes.font("bold", 22)
            msg = self.message or "Loading..."
            ImageDraw.Draw(img).text(((x0 + x1 - themes._text_width(f, msg)) / 2, (y0 + y1) / 2 - 12),
                                     msg, font=f, fill=st["muted"])
            return img
        self._clamp()
        body = img.copy()               # drawn here, then clipped to the content box
        d = ImageDraw.Draw(body)
        row_h = (y1 - y0) / self.ROWS
        scroll = self._units() > self.ROWS
        right = x1 - (26 if scroll else 0)
        pad = 10

        # the two tiles
        by = y0 - self.top * row_h
        block_h = self.TILE_ROWS * row_h
        if by + block_h > y0:
            name_f = themes.font("bold", max(14, int(row_h * 0.27)))
            pub_f = themes.font("regular", max(11, int(row_h * 0.2)))
            art = int(block_h - 2 * pad - name_f.size - pub_f.size - 14)
            self._art_size = art
            col_w = (right - x0) / self.TILES
            for k, show in enumerate(items[:self.TILES]):
                tx0 = x0 + k * col_w
                hi = self.index == k
                if hi:
                    themes.draw_highlight(body, theme, (tx0, by, tx0 + col_w, by + block_h))
                ax, ay = int(tx0 + (col_w - art) / 2), int(by + pad)
                pic = self._art(show, art)
                if pic:
                    body.paste(pic, (ax, ay))
                else:
                    d.rectangle((ax, ay, ax + art, ay + art), fill=st["placeholder"])
                ty = ay + art + 6
                for text, f, color in ((show.name, name_f, st["text_hi"] if hi else st["text"]),
                                       (show.publisher, pub_f, st["muted_hi"] if hi else st["muted"])):
                    t = themes._fit(f, text or "", col_w - 2 * pad)
                    d.text((tx0 + (col_w - themes._text_width(f, t)) / 2, ty), t, font=f, fill=color)
                    ty += f.size + 4
            d.line((x0 + pad, by + block_h, right - pad, by + block_h), fill=st["rule"])

        # the rest of the chart as menu rows
        row_f = themes.font("bold", int(row_h * 0.42))
        for i in range(self.TILES, len(items)):
            ry = y0 + (i + 1 - self.top) * row_h
            if ry + row_h <= y0:
                continue
            if ry >= y1:
                break
            hi = self.index == i
            if hi:
                themes.draw_highlight(body, theme, (x0, ry, right, ry + row_h))
            elif i > self.TILES:
                d.line((x0 + pad, ry, right - pad, ry), fill=st["rule"])
            color = st["text_hi"] if hi else st["text"]
            label = themes._fit(row_f, items[i].name, right - x0 - 70)
            d.text((x0 + 16, ry + (row_h - row_f.size) / 2 - 3), label, font=row_f, fill=color)
            themes._chevron(d, right - 24, ry + row_h / 2, row_h * 0.16, color, max(3, int(row_h / 16)))

        # scroll bar
        if scroll:
            units = self._units()
            sx0, sx1, sy0, sy1 = x1 - 18, x1 - 8, y0 + 8, y1 - 8
            d.rectangle((sx0, sy0, sx1, sy1), outline=st["rule"], width=2)
            th = max(24, (sy1 - sy0) * self.ROWS / units)
            ty = sy0 + (sy1 - sy0 - th) * self.top / max(1, units - self.ROWS)
            themes.draw_highlight(body, theme, (sx0 + 3, ty + 2, sx1 - 2, ty + th - 2))

        img.paste(body.crop((x0, y0, x1, y1)), (x0, y0))
        return img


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
