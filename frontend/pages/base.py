"""Building blocks shared by every page: renderings, menu pages, search and Now Playing."""
import spotify_manager
from system import settings
from apps import news, gemini_search
import text_entry
from system import voice
from system import wifi
from system import bt_audio
import threading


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


class PlaceHolderPage(MenuPage):
    def __init__(self, header, previous_page, has_sub_page=True, is_title = False):
        super().__init__(header, previous_page, has_sub_page, is_title)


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
