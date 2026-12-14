"""The Games menu and the page that runs a game."""
from system import settings
from games import skyguard, subhunt, rebound, coastline, ridgerun, solitaire
from pages.base import GAME_RENDER, MenuPage, Rendering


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
