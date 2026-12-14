"""Solitaire (Klondike, draw one) for the iPod's wheel and buttons.

Wheel      move the highlight between piles
Select     on the deck: turn over a card (or recycle the waste when it's empty)
           on a pile:  pick up its cards; on another pile: put them there.
           The game works out how many cards can legally move.
           Select on the pile you picked from puts them back.
Play       send the highlighted card to the foundations.
           On the deck with nothing held: press twice for a new deal.

Scoring: +10 to a foundation, +5 waste to tableau, +5 turning a card face up,
-15 foundation back to tableau, +200 for a win. Same interface as skyguard.Game.
"""
import random

W, H = 640, 480
SUITS = "♠♥♦♣"          # spades hearts diamonds clubs
RANKS = ["", "A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
CARD_W, CARD_H = 76, 104
GAP = (W - 7 * CARD_W) / 8
TOP_Y = 40
TAB_Y = 164
HUD_H = 32

FELT_TOP, FELT_BOTTOM = "#1E7A46", "#0E4D2C"
CARD = "#FFFFFF"
RED, BLACK = "#D62828", "#1B1B1B"
BACK, BACK_LINE = "#2A5DB0", "#7FA8E8"
SLOT = "#3E9A66"
CURSOR = "#FFD166"
TEXT = "#FFFFFF"

STOCK, WASTE = 0, 1
FOUND = [2, 3, 4, 5]
TAB = [6, 7, 8, 9, 10, 11, 12]


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Card:
    __slots__ = ("rank", "suit", "up")

    def __init__(self, rank, suit):
        self.rank, self.suit, self.up = rank, suit, False

    @property
    def red(self):
        return self.suit in (1, 2)

    def __repr__(self):
        return RANKS[self.rank] + SUITS[self.suit] + ("" if self.up else "?")


def pile_x(i):
    """Left edge of pile i (stock, waste, foundations on the top row; tableau below)."""
    if i == STOCK:
        col = 0
    elif i == WASTE:
        col = 1
    elif i in FOUND:
        col = 3 + FOUND.index(i)
    else:
        col = TAB.index(i)
    return GAP + col * (CARD_W + GAP)


class Game:
    def __init__(self, best=0, seed=None):
        self.best = best
        self.state = "title"            # title | playing | over (won)
        self.new_best = False
        self.rng = random.Random(seed)
        self.version = 0                # bumped on every change: redraw only then
        self._drawn = None
        self.piles = [[] for _ in range(13)]
        self.cursor = STOCK
        self.held, self.held_from = [], None
        self.score = 0
        self.moves = 0
        self.message = ""
        self.confirm_new = False
        self.finish_timer = 0

    # --- setup ----------------------------------------------------------------
    def deal(self):
        deck = [Card(r, s) for s in range(4) for r in range(1, 14)]
        self.rng.shuffle(deck)
        self.piles = [[] for _ in range(13)]
        for n, t in enumerate(TAB):
            for k in range(n + 1):
                self.piles[t].append(deck.pop())
            self.piles[t][-1].up = True
        self.piles[STOCK] = deck
        self.cursor = STOCK
        self.held, self.held_from = [], None
        self.score = self.moves = 0
        self.message = ""
        self.confirm_new = False
        self.new_best = False
        self.state = "playing"
        self._changed()

    def _changed(self):
        self.version += 1

    # --- rules ------------------------------------------------------------------
    @staticmethod
    def fits_tableau(card, pile):
        if not pile:
            return card.rank == 13
        top = pile[-1]
        return top.up and top.red != card.red and top.rank == card.rank + 1

    @staticmethod
    def fits_foundation(card, pile, suit_slot):
        if not pile:
            return card.rank == 1
        top = pile[-1]
        return top.suit == card.suit and top.rank + 1 == card.rank

    def _flip_top(self, i):
        if i in TAB and self.piles[i] and not self.piles[i][-1].up:
            self.piles[i][-1].up = True
            self.score += 5

    def _move_points(self, src, dst):
        if dst in FOUND:
            return 10
        if src == WASTE and dst in TAB:
            return 5
        if src in FOUND and dst in TAB:
            return -15
        return 0

    def _check_win(self):
        if sum(len(self.piles[f]) for f in FOUND) == 52:
            self.score += 200
            self.state = "over"
            self.message = ""
            if self.score > self.best:
                self.best = self.score
                self.new_best = True

    # --- input ------------------------------------------------------------------
    def aim(self, steps):
        if self.state != "playing":
            return
        self.cursor = (self.cursor + steps) % 13
        self.confirm_new = False
        self.message = ""
        self._changed()

    def press_select(self):
        if self.state in ("title", "over"):
            self.deal()
            return
        self.message = ""
        self.confirm_new = False
        c = self.cursor
        if self.held:
            self._drop(c)
        elif c == STOCK:
            self._draw_from_stock()
        else:
            self._pick_up(c)
        self._changed()

    def press_play(self):
        """Send the highlighted card to a foundation (or start a new deal)."""
        if self.state != "playing":
            return
        if self.held:
            self._return_held()
        elif self.cursor == STOCK:
            if self.confirm_new:
                self.deal()
                return
            self.confirm_new = True
            self.message = "Press play again for a new deal"
        elif self.cursor in TAB or self.cursor == WASTE:
            if not self._send_to_foundation(self.cursor):
                self.message = "Can't go up yet"
        self._changed()

    def on_leave(self):
        """Leaving the game screen: put held cards back; the deal stays as it is."""
        if self.held:
            self._return_held()
            self._changed()

    # --- moves ------------------------------------------------------------------
    def _draw_from_stock(self):
        stock, waste = self.piles[STOCK], self.piles[WASTE]
        if stock:
            card = stock.pop()
            card.up = True
            waste.append(card)
        elif waste:
            while waste:
                card = waste.pop()
                card.up = False
                stock.append(card)
        else:
            self.message = "The deck is empty"
            return
        self.moves += 1

    def _pick_up(self, i):
        pile = self.piles[i]
        if not pile or not pile[-1].up:
            return
        if i in TAB:
            k = len(pile)
            while k > 0 and pile[k - 1].up:
                k -= 1
            self.held = pile[k:]
            del pile[k:]
        else:
            self.held = [pile.pop()]
        self.held_from = i

    def _return_held(self):
        self.piles[self.held_from].extend(self.held)
        self.held, self.held_from = [], None

    def _drop(self, i):
        src = self.held_from
        if i == src:
            self._return_held()
            return
        if i in FOUND:
            card = self.held[-1]
            if self.fits_foundation(card, self.piles[i], i):
                self.piles[i].append(self.held.pop())
                self._finish_move(src, i)
                return
        elif i in TAB:
            for k, card in enumerate(self.held):     # longest run that fits
                if self.fits_tableau(card, self.piles[i]):
                    self.piles[i].extend(self.held[k:])
                    del self.held[k:]
                    self._finish_move(src, i)
                    return
        self.message = "Can't go there"

    def _finish_move(self, src, dst):
        self.score = max(0, self.score + self._move_points(src, dst))
        self.moves += 1
        if self.held:                                  # leftovers go back
            self.piles[src].extend(self.held)
        self.held, self.held_from = [], None
        self._flip_top(src)
        self._check_win()

    def _send_to_foundation(self, i):
        pile = self.piles[i]
        if not pile or not pile[-1].up:
            return False
        card = pile[-1]
        for f in FOUND:
            if self.fits_foundation(card, self.piles[f], f):
                self.piles[f].append(pile.pop())
                self.score += 10
                self.moves += 1
                self._flip_top(i)
                self._check_win()
                return True
        return False

    def can_auto_finish(self):
        return (not self.piles[STOCK] and not self.piles[WASTE] and not self.held and
                all(c.up for t in TAB for c in self.piles[t]))

    def update(self):
        # once everything is face up and the deck is gone, finish it off one card at a time
        if self.state == "playing" and self.can_auto_finish():
            self.finish_timer += 1
            if self.finish_timer >= 4:
                self.finish_timer = 0
                best = min((t for t in TAB if self.piles[t]), key=lambda t: self.piles[t][-1].rank,
                           default=None)
                if best is not None and self._send_to_foundation(best):
                    self.message = "Finishing..."
                    self._changed()

    # --- drawing (tkinter Canvas) -----------------------------------------------
    def draw_static(self, c, w, h):
        c.delete("all")
        self._drawn = None
        bands = 24
        for i in range(bands):
            c.create_rectangle(0, h * i / bands, w, h * (i + 1) / bands + 1,
                               fill=_mix(FELT_TOP, FELT_BOTTOM, i / (bands - 1)), outline="", tags="static")

    def _tab_offsets(self, pile):
        down = sum(1 for card in pile if not card.up)
        up = len(pile) - down
        room = H - 8 - TAB_Y - CARD_H
        d = 10 if down * 10 + max(0, up - 1) * 26 <= room else 6
        u = 26 if up < 2 else min(26, (room - down * d) / (up - 1))
        return d, u

    def card_positions(self, i):
        """(x, y) of each card in pile i."""
        x = pile_x(i)
        pile = self.piles[i]
        if i not in TAB:
            return [(x, TOP_Y)] * len(pile)
        d, u = self._tab_offsets(pile)
        out, y = [], TAB_Y
        for card in pile:
            out.append((x, y))
            y += u if card.up else d
        return out

    def draw(self, c, w, h):
        if self._drawn == (self.version, self.state, w, h):
            return                                     # nothing changed: keep the frame
        self._drawn = (self.version, self.state, w, h)
        c.delete("dyn")
        sx, sy = w / W, h / H
        X = lambda x: x * sx
        Y = lambda y: y * sy
        font = lambda size, bold=True: ("DejaVu Sans", max(7, int(size * sy)), "bold" if bold else "normal")

        def card_face(x, y, card, top_only=False):
            c.create_rectangle(X(x), Y(y), X(x + CARD_W), Y(y + CARD_H), fill=CARD if card.up else BACK,
                               outline="#555555", tags="dyn")
            if not card.up:
                c.create_rectangle(X(x + 5), Y(y + 5), X(x + CARD_W - 5), Y(y + CARD_H - 5), outline=BACK_LINE,
                                   tags="dyn")
                return
            color = RED if card.red else BLACK
            c.create_text(X(x + 5), Y(y + 13), text=RANKS[card.rank] + SUITS[card.suit], anchor="w",
                          fill=color, font=font(17), tags="dyn")
            if not top_only:
                c.create_text(X(x + CARD_W / 2), Y(y + CARD_H / 2 + 10), text=SUITS[card.suit], fill=color,
                              font=font(34, False), tags="dyn")

        def slot(x, y, label=""):
            c.create_rectangle(X(x), Y(y), X(x + CARD_W), Y(y + CARD_H), outline=SLOT, width=2, tags="dyn")
            if label:
                c.create_text(X(x + CARD_W / 2), Y(y + CARD_H / 2), text=label, fill=SLOT, font=font(26),
                              tags="dyn")

        # top row
        slot(pile_x(STOCK), TOP_Y, "↺" if self.piles[WASTE] else "")
        if self.piles[STOCK]:
            card_face(pile_x(STOCK), TOP_Y, self.piles[STOCK][-1])
            c.create_text(X(pile_x(STOCK) + CARD_W / 2), Y(TOP_Y + CARD_H + 10),
                          text=str(len(self.piles[STOCK])), fill=TEXT, font=font(11, False), tags="dyn")
        slot(pile_x(WASTE), TOP_Y)
        if self.piles[WASTE]:
            card_face(pile_x(WASTE), TOP_Y, self.piles[WASTE][-1])
        for n, f in enumerate(FOUND):
            slot(pile_x(f), TOP_Y, "A")
            if self.piles[f]:
                card_face(pile_x(f), TOP_Y, self.piles[f][-1])

        # tableau
        for t in TAB:
            pile = self.piles[t]
            if not pile:
                slot(pile_x(t), TAB_Y, "K")
            pos = self.card_positions(t)
            for k, (card, (x, y)) in enumerate(zip(pile, pos)):
                card_face(x, y, card, top_only=k < len(pile) - 1)

        # highlight
        cx = pile_x(self.cursor)
        pos = self.card_positions(self.cursor)
        if self.cursor in TAB and pos:
            first_up = next((k for k, card in enumerate(self.piles[self.cursor]) if card.up), len(pos) - 1)
            y0, y1 = pos[first_up][1], pos[-1][1] + CARD_H
        else:
            y0 = TOP_Y if self.cursor not in TAB else TAB_Y
            y1 = y0 + CARD_H
        if self.state == "playing":
            c.create_rectangle(X(cx - 4), Y(y0 - 4), X(cx + CARD_W + 4), Y(y1 + 4), outline=CURSOR,
                               width=max(2, int(4 * sy)), tags="dyn")

        # held cards float next to the highlight
        if self.held:
            hx = min(cx + 18, W - CARD_W - 4)
            hy = (pos[-1][1] if pos else y0) + (34 if self.cursor in TAB and pos else 22)
            hy = min(hy, H - CARD_H - 4 - 22 * (len(self.held) - 1))
            for k, card in enumerate(self.held):
                c.create_rectangle(X(hx + 4), Y(hy + 22 * k + 4), X(hx + CARD_W + 4), Y(hy + 22 * k + CARD_H + 4),
                                   fill="#0A3320", outline="", tags="dyn")
                card_face(hx, hy + 22 * k, card, top_only=k < len(self.held) - 1)

        # HUD
        c.create_text(X(GAP), Y(18), text="Score %d" % self.score, anchor="w", fill=TEXT, font=font(15),
                      tags="dyn")
        c.create_text(X(W - GAP), Y(18), text="Moves %d" % self.moves, anchor="e", fill=TEXT,
                      font=font(15, False), tags="dyn")
        if self.message:
            c.create_rectangle(X(W / 2 - 200), Y(H - 40), X(W / 2 + 200), Y(H - 8), fill="#0A3320",
                               outline=CURSOR, tags="dyn")
            c.create_text(X(W / 2), Y(H - 24), text=self.message, fill=CURSOR, font=font(15), tags="dyn")

        if self.state in ("title", "over"):
            c.create_rectangle(X(90), Y(140), X(W - 90), Y(370), fill="#0A3320", outline=CURSOR, width=2,
                               stipple="gray75", tags="dyn")
            if self.state == "title":
                lines = [("Solitaire", 46, CURSOR), ("Wheel moves  •  Select picks up / puts down", 16, TEXT),
                         ("Play sends a card up", 16, TEXT), ("Best %d" % self.best, 20, TEXT),
                         ("Press select to deal", 22, CURSOR)]
            else:
                lines = [("You won!", 46, CURSOR),
                         ("Score %d" % self.score + ("  New best!" if self.new_best else ""), 24, TEXT),
                         ("%d moves" % self.moves, 18, TEXT), ("Select to deal again", 22, CURSOR)]
            y = 180
            for text, size, color in lines:
                c.create_text(X(W / 2), Y(y), text=text, fill=color, font=font(size), tags="dyn")
                y += size + 22


# ------------------------------------------------------------------------------
if __name__ == "__main__":
    # rules checks
    g = Game(seed=1)
    g.deal()
    assert sum(len(p) for p in g.piles) == 52
    assert [len(g.piles[t]) for t in TAB] == [1, 2, 3, 4, 5, 6, 7]
    assert all(g.piles[t][-1].up for t in TAB) and len(g.piles[STOCK]) == 24
    red7, black8, black7 = Card(7, 1), Card(8, 0), Card(7, 3)
    black8.up = True
    assert Game.fits_tableau(red7, [black8]) and not Game.fits_tableau(black7, [black8])
    assert Game.fits_tableau(Card(13, 2), []) and not Game.fits_tableau(red7, [])
    assert Game.fits_foundation(Card(1, 0), [], 2) and not Game.fits_foundation(Card(2, 0), [], 2)
    # cycling the deck returns every card
    for _ in range(30):
        g.cursor = STOCK
        g.press_select()
    assert len(g.piles[STOCK]) + len(g.piles[WASTE]) == 24
    # cancel: pick up and put back
    g.cursor = TAB[3]; before = list(g.piles[TAB[3]])
    g.press_select(); g.press_select()
    assert g.piles[TAB[3]] == before and not g.held

    # greedy auto-player over many deals: every move it makes must be legal, cards never lost
    wins = 0
    for seed in range(200):
        g = Game(seed=seed)
        g.deal()
        for step in range(3000):
            if g.state == "over":
                wins += 1
                break
            moved = False
            for src in [WASTE] + TAB:               # anything up?
                g.cursor = src
                if g.piles[src] and g.piles[src][-1].up and g._send_to_foundation(src):
                    moved = True
                    break
            if not moved:                           # tableau moves that reveal cards or use the waste
                for src in [WASTE] + TAB:
                    pile = g.piles[src]
                    if not pile or not pile[-1].up:
                        continue
                    for dst in TAB:
                        if dst == src:
                            continue
                        g.cursor = src; g.press_select()
                        if not g.held:
                            break
                        first = g.held[0]
                        k_src = len(g.piles[src])
                        g.cursor = dst; g.press_select()
                        if g.held:                  # didn't fit: put back
                            g.cursor = src; g.press_select()
                        elif not (src in TAB and k_src == 0 and first.rank == 13) and g.held_from is None:
                            if len(g.piles[src]) != k_src or src == WASTE:
                                moved = True
                                break
                    if moved:
                        break
            if not moved:
                if not g.piles[STOCK] and not g.piles[WASTE]:
                    g.update()
                    if not g.can_auto_finish():
                        break
                else:
                    g.cursor = STOCK; g.press_select()
            assert sum(len(p) for p in g.piles) + len(g.held) == 52, "lost a card"
            for f in FOUND:
                p = g.piles[f]
                assert all(p[k].rank == k + 1 and p[k].suit == p[0].suit for k in range(len(p)))
            for t in TAB:
                ups = [c for c in g.piles[t] if c.up]
                assert all(Game.fits_tableau(ups[k + 1], [ups[k]]) for k in range(len(ups) - 1))
            if step > 2500:
                break
        while g.state == "playing" and g.can_auto_finish():
            g.update()
        if g.state == "over" and step == 0:
            pass
    print("rules ok; greedy auto-player won %d of 200 deals" % wins)
