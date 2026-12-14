"""Ridge Run: an original endless runner for the iPod.

A fox runs along a ridge at dusk. Press select to jump; press it again in the
air for a second, smaller jump. Hop over rocks, logs and gaps in the ground;
owls swoop at head height, so don't jump into them. The pace keeps rising.
Score is distance. Play/pause pauses. Same interface as skyguard.Game.
"""
import math
import random

W, H = 640, 480
TOP = 56
GROUND = 392                 # ground surface y
FOX_X = 120
GRAVITY = 1.55
JUMP_V = -19.5
DOUBLE_V = -15.0
START_SPEED = 8.5
MAX_SPEED = 17.0

SKY_TOP, SKY_BOTTOM = "#1E2A5A", "#E9876B"
HILL_FAR, HILL_NEAR = "#5B4A7A", "#3E3560"
EARTH, EARTH_DARK, GRASS = "#4A3B3F", "#352A30", "#6FAE6A"
FOX, FOX_DARK, FOX_LIGHT = "#F08A3C", "#B85A22", "#FBEBD8"
ROCK, ROCK_LIGHT = "#8E8AA0", "#B5B1C6"
LOG, LOG_END = "#7A4E32", "#D9A877"
OWL, OWL_LIGHT = "#6E5A4A", "#E8D3A8"
HUD_BG = "#141A38"
TEXT = "#FFFFFF"
ACCENT = "#FFC46B"
GOOD = "#7CF2C8"
WARN = "#FF5D73"


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Thing:
    """An obstacle. kind: rock | log | stack | gap | owl. x is its left edge."""
    def __init__(self, kind, x):
        self.kind, self.x = kind, x
        if kind == "rock":
            self.w, self.h = random.randint(34, 48), random.randint(28, 40)
        elif kind == "log":
            self.w, self.h = random.randint(70, 110), 30
        elif kind == "stack":
            self.w, self.h = 40, random.randint(62, 74)
        elif kind == "gap":
            self.w, self.h = random.randint(70, 105), 0
        else:                                  # owl, at head height or just above
            self.w, self.h = 46, 30
            self.y = GROUND - random.choice((58, 72, 118))
            self.flap = random.randint(0, 9)

    def box(self):
        """Hit box (x0, y0, x1, y1), a little smaller than the drawing."""
        if self.kind == "owl":
            return self.x + 6, self.y + 4, self.x + self.w - 6, self.y + self.h - 4
        return self.x + 5, GROUND - self.h + 5, self.x + self.w - 5, GROUND + 1


class Game:
    def __init__(self, best=0):
        self.best = best
        self.state = "title"          # title | playing | paused | over
        self.reset()

    def reset(self):
        self.score = 0
        self.dist = 0.0
        self.speed = START_SPEED
        self.y = GROUND               # fox feet
        self.vy = 0.0
        self.jumps = 0                # jumps used since leaving the ground
        self.frame = 0
        self.new_best = False
        self.falling = False
        self.things = []
        self.next_at = W + 200
        self.dust = []
        self.stars = [(random.uniform(0, W), random.uniform(TOP + 8, 200), random.random()) for _ in range(28)]

    # --- input ----------------------------------------------------------------
    def aim(self, steps):
        pass                          # the wheel isn't used

    def press_select(self):
        if self.state in ("title", "over"):
            self.reset()
            self.state = "playing"
        elif self.state == "paused":
            self.state = "playing"
        elif not self.falling:
            if self.jumps == 0 and self.y >= GROUND:
                self.vy, self.jumps = JUMP_V, 1
                self._puff()
            elif self.jumps < 2:
                self.vy, self.jumps = DOUBLE_V, 2

    def press_play(self):
        if self.state == "playing":
            self.state = "paused"
        elif self.state == "paused":
            self.state = "playing"

    # --- simulation -------------------------------------------------------------
    def _puff(self):
        for _ in range(5):
            self.dust.append([FOX_X - 10, GROUND - 2, random.uniform(-3, -1), random.uniform(-1.5, 0), 12])

    def _spawn(self):
        """Pick the next obstacle; spacing grows with speed so every one is clearable."""
        level = min(1.0, self.dist / 30000)
        r = random.random()
        if r < 0.32:
            kind = "rock"
        elif r < 0.52:
            kind = "log"
        elif r < 0.68:
            kind = "gap"
        elif r < 0.68 + 0.14 * (0.4 + level):
            kind = "stack"
        else:
            kind = "owl" if self.dist > 2500 else "rock"
        t = Thing(kind, self.next_at)
        self.things.append(t)
        air = 2 * -JUMP_V / GRAVITY                  # frames in the air for one jump
        gap = self.speed * air * random.uniform(0.9, 1.9) + t.w
        if random.random() < 0.18 and kind in ("rock", "gap"):
            gap = self.speed * air * 0.55 + t.w      # a quick pair: double-jump territory
        self.next_at += max(gap, 150)

    def _on_ground_here(self):
        for t in self.things:
            if t.kind == "gap" and t.x + 8 < FOX_X < t.x + t.w - 8:
                return False
        return True

    def update(self):
        if self.state != "playing":
            return
        self.frame += 1
        self.speed = min(MAX_SPEED, START_SPEED + self.dist / 2600)
        self.dist += self.speed
        self.score = int(self.dist / 10)

        for t in self.things:
            t.x -= self.speed
            if t.kind == "owl":
                t.x -= 2.5
                t.flap += 1
        self.things = [t for t in self.things if t.x + t.w > -40]
        self.next_at -= self.speed
        while self.next_at < W + 120:
            self._spawn()

        # fox
        self.vy += GRAVITY
        self.y += self.vy
        if not self.falling and self.y >= GROUND:
            if self._on_ground_here():
                if self.jumps:
                    self._puff()
                self.y, self.vy, self.jumps = GROUND, 0.0, 0
            elif self.y > GROUND + 6:
                self.falling = True
        if self.falling and self.y > H + 60:
            self._end()
            return

        for p in self.dust:
            p[0] += p[2] - self.speed * 0.3; p[1] += p[3]; p[4] -= 1
        self.dust = [p for p in self.dust if p[4] > 0]

        # collisions with the fox's body
        fx0, fy0, fx1, fy1 = FOX_X - 22, self.y - 38, FOX_X + 24, self.y - 4
        for t in self.things:
            if t.kind == "gap":
                continue
            x0, y0, x1, y1 = t.box()
            if fx0 < x1 and x0 < fx1 and fy0 < y1 and y0 < fy1:
                self._end()
                return

    def _end(self):
        self.state = "over"
        if self.score > self.best:
            self.best = self.score
            self.new_best = True

    # --- drawing (tkinter Canvas) ---------------------------------------------
    def draw_static(self, c, w, h):
        c.delete("all")
        sx, sy = w / W, h / H
        bands = 30
        for i in range(bands):
            y0 = TOP + (GROUND - TOP) * i / bands
            y1 = TOP + (GROUND - TOP) * (i + 1) / bands
            c.create_rectangle(0, y0 * sy, w, y1 * sy + 1, fill=_mix(SKY_TOP, SKY_BOTTOM, (i / (bands - 1)) ** 1.6),
                               outline="", tags="static")
        for x, y, b in self.stars:
            col = _mix("#FFFFFF", SKY_TOP, 0.2 + 0.5 * b)
            c.create_rectangle(x * sx, y * sy, (x + 2) * sx, (y + 2) * sy, fill=col, outline="", tags="static")
        mx, my = W * 0.78, 120                      # moon
        c.create_oval((mx - 26) * sx, (my - 26) * sy, (mx + 26) * sx, (my + 26) * sy, fill="#FFF1C9", outline="",
                      tags="static")
        c.create_oval((mx - 14) * sx, (my - 30) * sy, (mx + 34) * sx, (my + 18) * sy,
                      fill=_mix(SKY_TOP, SKY_BOTTOM, 0.07), outline="", tags="static")
        c.create_rectangle(0, GROUND * sy, w, h, fill=EARTH, outline="", tags="static")
        c.create_rectangle(0, 0, w, TOP * sy, fill=HUD_BG, outline="", tags="static")
        c.create_line(0, TOP * sy, w, TOP * sy, fill=ACCENT, width=2, tags="static")

    def _hills(self, c, X, Y, offset, base, height, period, color, seed):
        off = offset % period
        i = int(offset // period)
        x = -off
        pts = [X(-10), Y(GROUND)]
        while x <= W + period:
            r = random.Random(seed * 7919 + i)
            pts += [X(x), Y(base - r.uniform(0.2, 0.5) * height), X(x + period / 2), Y(base - r.uniform(0.6, 1.0) * height)]
            x += period
            i += 1
        pts += [X(W + period + 10), Y(GROUND)]
        c.create_polygon(pts, fill=color, outline="", smooth=True, tags="dyn")

    def draw(self, c, w, h):
        sx, sy = w / W, h / H
        c.delete("dyn")
        X = lambda x: x * sx
        Y = lambda y: y * sy
        font = lambda size, bold=True: ("DejaVu Sans", max(8, int(size * sy)), "bold" if bold else "normal")

        self._hills(c, X, Y, self.dist * 0.15, GROUND - 40, 110, 220, HILL_FAR, 1)
        self._hills(c, X, Y, self.dist * 0.35, GROUND, 60, 150, HILL_NEAR, 2)

        # ground: grass edge and moving pebbles; gaps cut through
        c.create_rectangle(0, Y(GROUND), w, Y(GROUND + 8), fill=GRASS, outline="", tags="dyn")
        off = self.dist % 60
        for i in range(12):
            x = i * 60 - off
            c.create_rectangle(X(x), Y(GROUND + 26), X(x + 18), Y(GROUND + 30), fill=EARTH_DARK, outline="", tags="dyn")
            c.create_rectangle(X(x + 34), Y(GROUND + 52), X(x + 42), Y(GROUND + 56), fill=EARTH_DARK, outline="",
                               tags="dyn")
        for t in self.things:
            if t.kind == "gap":
                c.create_rectangle(X(t.x), Y(GROUND), X(t.x + t.w), h, fill=_mix(SKY_TOP, "#000000", 0.5),
                                   outline="", tags="dyn")
                for edge in (t.x, t.x + t.w - 6):
                    c.create_rectangle(X(edge), Y(GROUND), X(edge + 6), h, fill=EARTH_DARK, outline="", tags="dyn")

        for t in self.things:
            if t.kind == "rock":
                x, y = t.x, GROUND
                c.create_polygon(X(x), Y(y), X(x + 4), Y(y - t.h * 0.7), X(x + t.w * 0.4), Y(y - t.h),
                                 X(x + t.w * 0.85), Y(y - t.h * 0.8), X(x + t.w), Y(y), fill=ROCK, outline="", tags="dyn")
                c.create_polygon(X(x + t.w * 0.3), Y(y - t.h * 0.85), X(x + t.w * 0.42), Y(y - t.h * 0.97),
                                 X(x + t.w * 0.7), Y(y - t.h * 0.84), fill=ROCK_LIGHT, outline="", tags="dyn")
            elif t.kind == "log":
                x, y = t.x, GROUND
                c.create_rectangle(X(x + 10), Y(y - t.h), X(x + t.w - 10), Y(y), fill=LOG, outline="", tags="dyn")
                c.create_line(X(x + 16), Y(y - t.h * 0.55), X(x + t.w - 20), Y(y - t.h * 0.55), fill="#5E3B26",
                              width=2, tags="dyn")
                c.create_oval(X(x + t.w - 22), Y(y - t.h), X(x + t.w), Y(y), fill=LOG_END, outline="#5E3B26",
                              width=2, tags="dyn")
                c.create_oval(X(x), Y(y - t.h), X(x + 22), Y(y), fill=LOG, outline="", tags="dyn")
            elif t.kind == "stack":
                x, y = t.x, GROUND
                parts = 3
                ph = t.h / parts
                for k in range(parts):
                    inset = k * 4
                    c.create_rectangle(X(x + inset), Y(y - ph * (k + 1)), X(x + t.w - inset), Y(y - ph * k - 2),
                                       fill=ROCK if k % 2 == 0 else ROCK_LIGHT, outline="", tags="dyn")
            elif t.kind == "owl":
                x, y = t.x, t.y
                up = (t.flap // 5) % 2
                c.create_oval(X(x + 10), Y(y + 4), X(x + 38), Y(y + t.h), fill=OWL, outline="", tags="dyn")
                c.create_oval(X(x + 14), Y(y + 10), X(x + 34), Y(y + t.h - 2), fill=OWL_LIGHT, outline="", tags="dyn")
                for ex in (x + 17, x + 26):
                    c.create_oval(X(ex), Y(y + 10), X(ex + 6), Y(y + 16), fill="#FFD23F", outline="", tags="dyn")
                wy = y - 10 if up else y + 22
                c.create_polygon(X(x + 14), Y(y + 12), X(x - 4), Y(wy), X(x + 10), Y(y + 22), fill=OWL, outline="",
                                 tags="dyn")
                c.create_polygon(X(x + 34), Y(y + 12), X(x + 52), Y(wy), X(x + 38), Y(y + 22), fill=OWL, outline="",
                                 tags="dyn")

        for p in self.dust:
            c.create_oval(X(p[0] - 3), Y(p[1] - 3), X(p[0] + 3), Y(p[1] + 3), fill="#C9B8A8", outline="", tags="dyn")

        self._fox(c, X, Y)

        # HUD
        c.create_text(X(16), Y(TOP / 2), text="%05d" % self.score, anchor="w", fill=TEXT, font=font(24), tags="dyn")
        c.create_text(X(W - 16), Y(TOP / 2), text="Best %05d" % self.best, anchor="e", fill=ACCENT,
                      font=font(18, False), tags="dyn")

        if self.state != "playing":
            c.create_rectangle(X(90), Y(130), X(W - 90), Y(360), fill=HUD_BG, outline=ACCENT, width=2,
                               stipple="gray75", tags="dyn")
            if self.state == "title":
                lines = [("Ridge Run", 46, ACCENT), ("Select jumps  •  again to double jump", 18, TEXT),
                         ("Duck the owls by staying down", 18, TEXT),
                         ("Best %d" % self.best, 20, TEXT), ("Press select to start", 22, GOOD)]
            elif self.state == "paused":
                lines = [("Paused", 46, ACCENT), ("Score %d" % self.score, 22, TEXT),
                         ("Select or play to resume", 20, GOOD)]
            else:
                lines = [("Game Over", 46, WARN),
                         ("Score %d" % self.score + ("  New best!" if self.new_best else ""), 24, TEXT),
                         ("Best %d" % self.best, 20, TEXT), ("Select to run again", 22, GOOD)]
            y = 175
            for text, size, color in lines:
                c.create_text(X(W / 2), Y(y), text=text, fill=color, font=font(size), tags="dyn")
                y += size + 22

    def _fox(self, c, X, Y):
        x, y = FOX_X, self.y
        running = self.y >= GROUND and self.state == "playing"
        step = (self.frame // 3) % 4 if running else 1
        tilt = max(-6, min(6, self.vy * 0.35)) if not running else 0
        # tail
        c.create_polygon(X(x - 20), Y(y - 26), X(x - 46), Y(y - 34 + tilt), X(x - 52), Y(y - 24 + tilt),
                         X(x - 40), Y(y - 18), X(x - 20), Y(y - 18), fill=FOX, outline="", tags="dyn")
        c.create_polygon(X(x - 46), Y(y - 34 + tilt), X(x - 56), Y(y - 30 + tilt), X(x - 52), Y(y - 24 + tilt),
                         fill=FOX_LIGHT, outline="", tags="dyn")
        # legs
        reach = [(-8, 8), (4, -4), (8, -8), (-4, 4)][step]
        for lx, d in ((x - 14, reach[0]), (x + 12, reach[1])):
            c.create_line(X(lx), Y(y - 14), X(lx + d), Y(y), fill=FOX_DARK, width=max(1, int(5 * X(1))), tags="dyn")
        # body and head
        c.create_oval(X(x - 26), Y(y - 34), X(x + 18), Y(y - 12), fill=FOX, outline="", tags="dyn")
        c.create_oval(X(x - 14), Y(y - 22), X(x + 12), Y(y - 12), fill=FOX_LIGHT, outline="", tags="dyn")
        hy = y - 40 + tilt * 0.5
        c.create_polygon(X(x + 8), Y(hy + 4), X(x + 30), Y(hy + 4), X(x + 42), Y(hy + 14), X(x + 28), Y(hy + 22),
                         X(x + 10), Y(hy + 20), fill=FOX, outline="", tags="dyn")
        c.create_polygon(X(x + 28), Y(hy + 14), X(x + 42), Y(hy + 14), X(x + 28), Y(hy + 22), fill=FOX_LIGHT,
                         outline="", tags="dyn")
        for ex in (x + 10, x + 20):                  # ears
            c.create_polygon(X(ex), Y(hy + 6), X(ex + 4), Y(hy - 8), X(ex + 9), Y(hy + 6), fill=FOX_DARK,
                             outline="", tags="dyn")
        c.create_oval(X(x + 41), Y(hy + 12), X(x + 45), Y(hy + 16), fill="#1A1420", outline="", tags="dyn")
        c.create_oval(X(x + 24), Y(hy + 9), X(x + 28), Y(hy + 13), fill="#1A1420", outline="", tags="dyn")


if __name__ == "__main__":
    # headless smoke test: a bot that jumps when something is close and stays down for owls
    for run in range(3):
        g = Game()
        g.press_select()
        for f in range(40000):
            if g.state == "over":
                break
            for t in g.things:
                lead = g.speed * 5
                if t.kind != "owl" and 0 < t.x - FOX_X < lead + 10 and t.x - FOX_X > lead - g.speed - 10:
                    g.press_select()
                if t.kind != "owl" and g.jumps == 1 and g.vy > 2 and t.x < FOX_X + 20 and t.x + t.w > FOX_X - 30:
                    g.press_select()
            g.update()
        print("frames", f, "state", g.state, "score", g.score, "speed %.1f" % g.speed,
              "falling", g.falling)
