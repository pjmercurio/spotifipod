"""Subhunt: hunt submarines from a destroyer on the surface.

Turn the wheel to slide the ship left and right, press select to drop a depth
charge. Deeper subs are worth more (10 / 20 / 30 / 40). Subs release mines that
float up; a mine reaching the surface under the ship costs one of 3 hulls.
A depth charge can also blow up mines on the way down (+2).
Play/pause pauses. Same interface as skyguard.Game.
"""
import math
import random

W, H = 640, 480
SURFACE_Y = 112
SEABED_Y = H - 22
SHIP_W = 84
SHIP_STEP = 16          # pixels per wheel click
MAX_CHARGES = 3
HULLS = 3
LANES = [(185, 10), (255, 20), (330, 30), (405, 40)]   # (depth, points)

SKY_TOP, SKY_BOTTOM = "#FF9E6B", "#FFD59A"
SEA_TOP, SEA_BOTTOM = "#1E7FB8", "#06263F"
SEABED = "#3B3022"
SHIP = "#E9EEF2"
SHIP_DARK = "#4A5563"
SUB = "#1B1F24"
SUB_LIGHT = "#F2D046"
CHARGE = "#2B2B2B"
MINE = "#C0392B"
BLAST = "#FFE27A"
TEXT = "#FFFFFF"
ACCENT = "#7FE3FF"


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Sub:
    def __init__(self, level):
        self.lane = random.randrange(len(LANES))
        self.y, self.points = LANES[self.lane]
        self.dir = random.choice((-1, 1))
        self.x = -60 if self.dir == 1 else W + 60
        depth_bonus = 0.25 * self.lane
        self.speed = (1.1 + 0.22 * (level - 1) + depth_bonus) * random.uniform(0.8, 1.2)
        self.mine_timer = random.randint(60, 160)

    def update(self):
        self.x += self.dir * self.speed
        self.mine_timer -= 1

    def gone(self):
        return self.x < -80 or self.x > W + 80

    def overlaps(self, x, y, r=0):
        return abs(x - self.x) < 34 + r and abs(y - self.y) < 11 + r


class Game:
    def __init__(self, best=0):
        self.best = best
        self.state = "title"          # title | playing | paused | over
        self.reset()

    def reset(self):
        self.ship_x = W / 2
        self.charges = []             # [x, y, vy]
        self.subs = []
        self.mines = []               # [x, y]
        self.blasts = []              # [x, y, age]
        self.bubbles = []             # [x, y, life]
        self.score = 0
        self.hulls = HULLS
        self.frame = 0
        self.spawn_timer = 30
        self.hit_flash = 0
        self.new_best = False

    @property
    def level(self):
        return 1 + self.score // 150

    # --- input --------------------------------------------------------------
    def aim(self, steps):
        if self.state == "playing":
            half = SHIP_W / 2
            self.ship_x = max(half, min(W - half, self.ship_x + steps * SHIP_STEP))

    def press_select(self):
        if self.state in ("title", "over"):
            self.reset()
            self.state = "playing"
        elif self.state == "paused":
            self.state = "playing"
        elif len(self.charges) < MAX_CHARGES:
            self.charges.append([self.ship_x, SURFACE_Y + 4, 1.2])

    def press_play(self):
        if self.state == "playing":
            self.state = "paused"
        elif self.state == "paused":
            self.state = "playing"

    # --- simulation -----------------------------------------------------------
    def _blast(self, x, y):
        self.blasts.append([x, y, 0])
        for _ in range(6):
            self.bubbles.append([x + random.uniform(-14, 14), y + random.uniform(-8, 8), 40])

    def update(self):
        if self.state != "playing":
            return
        self.frame += 1
        if self.hit_flash:
            self.hit_flash -= 1

        self.spawn_timer -= 1
        if self.spawn_timer <= 0 and len(self.subs) < 3 + self.level:
            self.subs.append(Sub(self.level))
            self.spawn_timer = max(40, 120 - 12 * (self.level - 1)) + random.randint(0, 50)

        for s in self.subs:
            s.update()
            if s.mine_timer <= 0 and 30 < s.x < W - 30:
                self.mines.append([s.x, s.y - 14])
                s.mine_timer = random.randint(max(70, 200 - 20 * self.level), 260)
        self.subs = [s for s in self.subs if not s.gone()]

        # depth charges sink and go off on contact or at the seabed
        live = []
        for c in self.charges:
            c[2] = min(c[2] + 0.06, 3.2)
            c[1] += c[2]
            hit = any(s.overlaps(c[0], c[1]) for s in self.subs) or \
                any(abs(m[0] - c[0]) < 12 and abs(m[1] - c[1]) < 12 for m in self.mines)
            if hit or c[1] >= SEABED_Y - 6:
                self._blast(c[0], c[1])
            else:
                live.append(c)
        self.charges = live

        # blasts grow, destroying anything inside
        for b in self.blasts:
            b[2] += 1
            r = 10 + b[2] * 2.6
            if b[2] <= 10:
                for s in self.subs[:]:
                    if s.overlaps(b[0], b[1], r * 0.6):
                        self.score += s.points
                        self.subs.remove(s)
                        self._blast(s.x, s.y)
                for m in self.mines[:]:
                    if math.hypot(m[0] - b[0], m[1] - b[1]) < r:
                        self.score += 2
                        self.mines.remove(m)
        self.blasts = [b for b in self.blasts if b[2] < 14]

        # mines float up
        live = []
        rise = 0.9 + 0.08 * (self.level - 1)
        for m in self.mines:
            m[1] -= rise
            m[0] += math.sin((self.frame + m[1]) / 18) * 0.3
            if m[1] <= SURFACE_Y + 6:
                if abs(m[0] - self.ship_x) < SHIP_W / 2 + 6:
                    self.hulls -= 1
                    self.hit_flash = 12
                self._blast(m[0], SURFACE_Y + 4)
            else:
                live.append(m)
        self.mines = live

        for p in self.bubbles:
            p[1] -= 0.8
            p[2] -= 1
        self.bubbles = [p for p in self.bubbles if p[2] > 0 and p[1] > SURFACE_Y]

        if self.hulls <= 0:
            self.state = "over"
            if self.score > self.best:
                self.best = self.score
                self.new_best = True

    # --- drawing (tkinter Canvas) ---------------------------------------------
    def draw_static(self, c, w, h):
        c.delete("all")
        sx, sy = w / W, h / H
        bands = 12
        for i in range(bands):
            c.create_rectangle(0, SURFACE_Y * sy * i / bands, w, SURFACE_Y * sy * (i + 1) / bands + 1,
                               fill=_mix(SKY_TOP, SKY_BOTTOM, i / (bands - 1)), outline="", tags="static")
        c.create_oval(w * 0.72, SURFACE_Y * sy * 0.35, w * 0.72 + 70 * sx, SURFACE_Y * sy * 0.35 + 70 * sy,
                      fill="#FFF3C4", outline="", tags="static")
        bands = 30
        depth = SEABED_Y - SURFACE_Y
        for i in range(bands):
            c.create_rectangle(0, (SURFACE_Y + depth * i / bands) * sy, w,
                               (SURFACE_Y + depth * (i + 1) / bands) * sy + 1,
                               fill=_mix(SEA_TOP, SEA_BOTTOM, i / (bands - 1)), outline="", tags="static")
        pts = []
        for i in range(17):
            x = i * W / 16
            pts += [x * sx, (SEABED_Y + 6 * math.sin(i * 1.7)) * sy]
        pts += [w, h, 0, h]
        c.create_polygon(pts, fill=SEABED, outline="", tags="static")

    def draw(self, c, w, h):
        sx, sy = w / W, h / H
        c.delete("dyn")
        X = lambda x: x * sx
        Y = lambda y: y * sy
        font = lambda size, bold=True: ("DejaVu Sans", max(8, int(size * sy)), "bold" if bold else "normal")

        # surface waves
        pts = []
        for i in range(33):
            x = i * W / 32
            pts += [X(x), Y(SURFACE_Y + 3 * math.sin(i * 0.9 + self.frame / 10))]
        c.create_line(pts, fill="#BDE7FF", width=max(2, int(3 * sy)), smooth=True, tags="dyn")

        for p in self.bubbles:
            r = 2 + (p[2] % 3)
            c.create_oval(X(p[0] - r), Y(p[1] - r), X(p[0] + r), Y(p[1] + r), outline="#BDE7FF", tags="dyn")

        for s in self.subs:
            c.create_oval(X(s.x - 34), Y(s.y - 10), X(s.x + 34), Y(s.y + 10), fill=SUB, outline="", tags="dyn")
            tx = s.x - 6 * s.dir
            c.create_rectangle(X(tx - 8), Y(s.y - 20), X(tx + 8), Y(s.y - 6), fill=SUB, outline="", tags="dyn")
            c.create_line(X(tx + 2), Y(s.y - 20), X(tx + 2), Y(s.y - 28), X(tx + 8 * s.dir + 2), Y(s.y - 28),
                          fill=SUB, width=2, tags="dyn")
            for k in (-14, 0, 14):
                c.create_oval(X(s.x + k - 3), Y(s.y - 3), X(s.x + k + 3), Y(s.y + 3), fill=SUB_LIGHT,
                              outline="", tags="dyn")

        for m in self.mines:
            for a in range(0, 360, 45):
                r = math.radians(a)
                c.create_line(X(m[0]), Y(m[1]), X(m[0] + math.cos(r) * 10), Y(m[1] + math.sin(r) * 10),
                              fill=MINE, width=2, tags="dyn")
            c.create_oval(X(m[0] - 7), Y(m[1] - 7), X(m[0] + 7), Y(m[1] + 7), fill=MINE, outline="", tags="dyn")

        for ch in self.charges:
            c.create_rectangle(X(ch[0] - 6), Y(ch[1] - 8), X(ch[0] + 6), Y(ch[1] + 8), fill=CHARGE,
                               outline="#888888", tags="dyn")

        for b in self.blasts:
            r = 10 + b[2] * 2.6
            color = _mix(BLAST, "#FF6A3D", b[2] / 14)
            c.create_oval(X(b[0] - r), Y(b[1] - r), X(b[0] + r), Y(b[1] + r), outline=color,
                          width=max(2, int(4 * sy)), tags="dyn")
            if b[2] < 6:
                c.create_oval(X(b[0] - r / 2), Y(b[1] - r / 2), X(b[0] + r / 2), Y(b[1] + r / 2),
                              fill=BLAST, outline="", tags="dyn")

        # ship
        x, y = self.ship_x, SURFACE_Y
        hull = "#FF8080" if self.hit_flash % 4 >= 2 else SHIP
        c.create_polygon(X(x - 42), Y(y - 14), X(x + 42), Y(y - 14), X(x + 32), Y(y + 4), X(x - 32), Y(y + 4),
                         fill=hull, outline=SHIP_DARK, tags="dyn")
        c.create_rectangle(X(x - 16), Y(y - 30), X(x + 12), Y(y - 14), fill=hull, outline=SHIP_DARK, tags="dyn")
        c.create_rectangle(X(x - 10), Y(y - 40), X(x - 2), Y(y - 30), fill=SHIP_DARK, outline="", tags="dyn")
        c.create_line(X(x + 22), Y(y - 14), X(x + 22), Y(y - 40), fill=SHIP_DARK, width=2, tags="dyn")
        c.create_polygon(X(x + 22), Y(y - 40), X(x + 34), Y(y - 36), X(x + 22), Y(y - 32), fill="#E74C3C",
                         outline="", tags="dyn")
        # ready charges on deck
        ready = MAX_CHARGES - len(self.charges)
        for i in range(ready):
            cx = x - 34 + i * 9
            c.create_rectangle(X(cx), Y(y - 22), X(cx + 6), Y(y - 15), fill=CHARGE, outline="", tags="dyn")

        # HUD
        c.create_text(X(14), Y(18), text="%d" % self.score, anchor="w", fill="#3A2A1A", font=font(26), tags="dyn")
        c.create_text(X(W / 2), Y(18), text="Level %d" % self.level, fill="#3A2A1A", font=font(18, False),
                      tags="dyn")
        for i in range(HULLS):
            color = "#2E7D32" if i < self.hulls else "#B9A58C"
            hx = W - 26 - i * 30
            c.create_polygon(X(hx - 12), Y(12), X(hx + 12), Y(12), X(hx + 8), Y(24), X(hx - 8), Y(24),
                             fill=color, outline="", tags="dyn")

        if self.state != "playing":
            c.create_rectangle(X(90), Y(140), X(W - 90), Y(360), fill="#06263F", outline=ACCENT, width=2,
                               stipple="gray75", tags="dyn")
            if self.state == "title":
                lines = [("Subhunt", 46, ACCENT), ("Wheel moves  •  Select drops", 20, TEXT),
                         ("Best %d" % self.best, 20, TEXT), ("Press select to start", 22, SUB_LIGHT)]
            elif self.state == "paused":
                lines = [("Paused", 46, ACCENT), ("Score %d" % self.score, 22, TEXT),
                         ("Select or play to resume", 20, SUB_LIGHT)]
            else:
                lines = [("Game Over", 46, "#FF6F91"),
                         ("Score %d" % self.score + ("  New best!" if self.new_best else ""), 24, TEXT),
                         ("Best %d" % self.best, 20, TEXT), ("Select to play again", 22, SUB_LIGHT)]
            y = 185
            for text, size, color in lines:
                c.create_text(X(W / 2), Y(y), text=text, fill=color, font=font(size), tags="dyn")
                y += size + 26


if __name__ == "__main__":
    # headless smoke test: an auto-player chases the nearest sub and dodges mines
    for run in range(2):
        g = Game()
        g.press_select()
        for f in range(4000):
            if g.state == "over":
                break
            danger = [m for m in g.mines if m[1] < SURFACE_Y + 90 and abs(m[0] - g.ship_x) < SHIP_W]
            if danger:
                g.aim(-1 if danger[0][0] > g.ship_x else 1)
            elif g.subs:
                t = min(g.subs, key=lambda s: abs(s.x - g.ship_x))
                lead = t.x + t.dir * t.speed * (t.y - SURFACE_Y) / 2.6
                if abs(lead - g.ship_x) > SHIP_STEP:
                    g.aim(1 if lead > g.ship_x else -1)
                elif f % 10 == 0:
                    g.press_select()
            g.update()
        print("frames", f, "state", g.state, "score", g.score, "level", g.level, "hulls", g.hulls,
              "subs", len(g.subs), "mines", len(g.mines))
