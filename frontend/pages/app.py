"""Pages for the home-menu apps: Weather, Pier Cam, News, Google, YouTube and Vinyl Stream."""
from apps import news, youtube, vinyl, piercam, gemini_search, weather, marine
from system import voice
import themes
from system import bt_audio
from pages.base import MenuPage, NewsRendering, PIERCAM_RENDER, Rendering, SearchPage, SearchRendering, WEATHER_RENDER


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
