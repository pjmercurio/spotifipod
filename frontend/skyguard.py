"""Sky Guard: an original turret-defense game for the iPod.

Drones cross the night sky and drop jumpers. Turn the wheel to aim the turret,
press select to fire. Hit a drone for 10 points, a jumper for 5; popping a
canopy sends the jumper plummeting for 3. Every jumper that lands knocks out
one of your 5 shields. Things speed up as your score climbs.
Play/pause pauses. The best score is saved in settings.

Game logic is plain Python; draw() only uses tkinter Canvas methods.
"""
import math
import random

W, H = 640, 480
GROUND_Y = H - 40
TURRET_X, TURRET_Y = W / 2, GROUND_Y - 6
BARREL = 46
AIM_STEP = 6            # degrees per wheel click
AIM_LIMIT = 84
MAX_SHOTS = 5
SHOT_SPEED = 11
SHIELDS = 5

SKY_TOP, SKY_BOTTOM = "#0B1030", "#1F3A6B"
STAR_COLOR = "#CFE3FF"
GROUND = "#16243F"
TURRET = "#7FE3FF"
SHOT = "#FFF27A"
DRONE = "#FF6FAE"
DRONE_LIGHT = "#FFE3F0"
JUMPER = "#FFFFFF"
CANOPY = ["#7CFFB2", "#FFB86B", "#B39CFF", "#6BE0FF"]
TEXT = "#FFFFFF"
ACCENT = "#7FE3FF"


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Drone:
    def __init__(self, speed):
        self.dir = random.choice((-1, 1))
        self.x = -50 if self.dir == 1 else W + 50
        self.y = random.randint(50, 150)
        self.speed = speed * random.uniform(0.8, 1.25)
        self.drop_at = self._next_drop()

    def _next_drop(self):
        # drop somewhere away from the turret so jumpers are catchable
        while True:
            x = random.uniform(40, W - 40)
            if abs(x - TURRET_X) > 70:
                return x

    def update(self):
        self.x += self.dir * self.speed

    def should_drop(self):
        if self.drop_at is not None and (self.x - self.drop_at) * self.dir >= 0:
            self.drop_at = self._next_drop() if random.random() < 0.35 else None
            return True
        return False

    def gone(self):
        return self.x < -70 or self.x > W + 70

    def hit(self, x, y):
        return abs(x - self.x) < 26 and abs(y - self.y) < 12


class Jumper:
    def __init__(self, x, y, fall_speed):
        self.x, self.y = x, y
        self.vy = fall_speed
        self.open_at = y + random.randint(30, 70)
        self.open = False
        self.popped = False
        self.color = random.choice(CANOPY)
        self.phase = random.uniform(0, 6.28)

    def update(self, slow_fall):
        if not self.open and not self.popped and self.y >= self.open_at:
            self.open = True
        if self.popped:
            self.vy = min(self.vy + 0.5, 12)
        elif self.open:
            self.vy = slow_fall
            self.phase += 0.08
            self.x += math.sin(self.phase) * 0.6
        else:
            self.vy = min(self.vy + 0.25, 6)
        self.y += self.vy

    def hit_body(self, x, y):
        return abs(x - self.x) < 7 and -2 < y - self.y < 18

    def hit_canopy(self, x, y):
        return self.open and not self.popped and abs(x - self.x) < 20 and -30 < y - self.y < -6


class Game:
    def __init__(self, best=0):
        self.best = best
        self.state = "title"          # title | playing | paused | over
        self.stars = [(random.uniform(0, W), random.uniform(0, GROUND_Y - 60), random.random()) for _ in range(45)]
        self.reset()

    def reset(self):
        self.angle = 0.0
        self.shots = []
        self.drones = []
        self.jumpers = []
        self.sparks = []
        self.score = 0
        self.shields = SHIELDS
        self.frame = 0
        self.spawn_timer = 40
        self.new_best = False

    # --- difficulty ---------------------------------------------------------
    @property
    def level(self):
        return 1 + self.score // 120

    def _drone_speed(self):
        return 1.8 + 0.35 * (self.level - 1)

    def _spawn_gap(self):
        return max(35, 110 - 10 * (self.level - 1))

    # --- input --------------------------------------------------------------
    def aim(self, steps):
        if self.state == "playing":
            self.angle = max(-AIM_LIMIT, min(AIM_LIMIT, self.angle + steps * AIM_STEP))

    def press_select(self):
        if self.state in ("title", "over"):
            self.reset()
            self.state = "playing"
        elif self.state == "paused":
            self.state = "playing"
        elif len(self.shots) < MAX_SHOTS:
            a = math.radians(self.angle)
            tip_x = TURRET_X + math.sin(a) * BARREL
            tip_y = TURRET_Y - math.cos(a) * BARREL
            self.shots.append([tip_x, tip_y, math.sin(a) * SHOT_SPEED, -math.cos(a) * SHOT_SPEED])

    def press_play(self):
        if self.state == "playing":
            self.state = "paused"
        elif self.state == "paused":
            self.state = "playing"

    # --- simulation -----------------------------------------------------------
    def _burst(self, x, y, color, n=10):
        for _ in range(n):
            a = random.uniform(0, 6.28)
            v = random.uniform(1, 4)
            self.sparks.append([x, y, math.cos(a) * v, math.sin(a) * v, 18, color])

    def update(self):
        if self.state != "playing":
            return
        self.frame += 1
        self.spawn_timer -= 1
        if self.spawn_timer <= 0:
            self.drones.append(Drone(self._drone_speed()))
            self.spawn_timer = self._spawn_gap() + random.randint(0, 40)

        for d in self.drones:
            d.update()
            if d.should_drop():
                self.jumpers.append(Jumper(d.x, d.y + 12, 1.5))
        self.drones = [d for d in self.drones if not d.gone()]

        slow = 0.9 + 0.12 * (self.level - 1)
        for j in self.jumpers:
            j.update(slow)
        landed = [j for j in self.jumpers if j.y >= GROUND_Y - 16]
        for j in landed:
            if j.popped:
                self._burst(j.x, GROUND_Y - 4, "#FF8A8A", 6)
            else:
                self.shields -= 1
                self._burst(j.x, GROUND_Y - 4, "#FF5A5A", 14)
        self.jumpers = [j for j in self.jumpers if j not in landed]

        live_shots = []
        for s in self.shots:
            s[0] += s[2]
            s[1] += s[3]
            hit = False
            for d in self.drones:
                if d.hit(s[0], s[1]):
                    self.score += 10
                    self._burst(d.x, d.y, DRONE, 16)
                    self.drones.remove(d)
                    hit = True
                    break
            if not hit:
                for j in self.jumpers:
                    if j.hit_canopy(s[0], s[1]):
                        j.popped, j.open = True, False
                        self.score += 3
                        self._burst(j.x, j.y - 18, j.color, 8)
                        hit = True
                        break
                    if j.hit_body(s[0], s[1]):
                        self.score += 5
                        self._burst(j.x, j.y + 6, JUMPER, 10)
                        self.jumpers.remove(j)
                        hit = True
                        break
            if not hit and -10 < s[0] < W + 10 and s[1] > -10:
                live_shots.append(s)
        self.shots = live_shots

        for p in self.sparks:
            p[0] += p[2]
            p[1] += p[3]
            p[3] += 0.15
            p[4] -= 1
        self.sparks = [p for p in self.sparks if p[4] > 0]

        if self.shields <= 0:
            self.state = "over"
            if self.score > self.best:
                self.best = self.score
                self.new_best = True

    # --- drawing (tkinter Canvas) ---------------------------------------------
    def draw_static(self, c, w, h):
        """Background: sky gradient, stars, ground. Drawn once per size."""
        c.delete("all")
        sx, sy = w / W, h / H
        bands = 30
        for i in range(bands):
            c.create_rectangle(0, GROUND_Y * sy * i / bands, w, GROUND_Y * sy * (i + 1) / bands + 1,
                               fill=_mix(SKY_TOP, SKY_BOTTOM, i / (bands - 1)), outline="", tags="static")
        for x, y, b in self.stars:
            r = 1 + b
            c.create_oval(x * sx - r, y * sy - r, x * sx + r, y * sy + r,
                          fill=_mix("#5C6E99", STAR_COLOR, b), outline="", tags="static")
        c.create_rectangle(0, GROUND_Y * sy, w, h, fill=GROUND, outline="", tags="static")
        c.create_line(0, GROUND_Y * sy, w, GROUND_Y * sy, fill=ACCENT, width=2, tags="static")

    def draw(self, c, w, h):
        sx, sy = w / W, h / H
        c.delete("dyn")
        X = lambda x: x * sx
        Y = lambda y: y * sy
        font = lambda size, bold=True: ("DejaVu Sans", max(8, int(size * sy)), "bold" if bold else "normal")

        for d in self.drones:
            c.create_oval(X(d.x - 26), Y(d.y - 8), X(d.x + 26), Y(d.y + 8), fill=DRONE, outline="", tags="dyn")
            c.create_oval(X(d.x - 10), Y(d.y - 14), X(d.x + 10), Y(d.y - 2), fill=DRONE_LIGHT, outline="", tags="dyn")
            blink = DRONE_LIGHT if (self.frame // 8) % 2 else DRONE
            c.create_oval(X(d.x - 3), Y(d.y + 6), X(d.x + 3), Y(d.y + 12), fill=blink, outline="", tags="dyn")

        for j in self.jumpers:
            if j.open:
                c.create_arc(X(j.x - 20), Y(j.y - 34), X(j.x + 20), Y(j.y - 4), start=0, extent=180,
                             fill=j.color, outline="", tags="dyn")
                c.create_line(X(j.x - 19), Y(j.y - 19), X(j.x), Y(j.y + 2), fill="#C8D3E8", tags="dyn")
                c.create_line(X(j.x + 19), Y(j.y - 19), X(j.x), Y(j.y + 2), fill="#C8D3E8", tags="dyn")
            c.create_oval(X(j.x - 4), Y(j.y), X(j.x + 4), Y(j.y + 8), fill=JUMPER, outline="", tags="dyn")
            c.create_line(X(j.x), Y(j.y + 8), X(j.x), Y(j.y + 16), fill=JUMPER, width=3, tags="dyn")

        for s in self.shots:
            c.create_oval(X(s[0] - 3), Y(s[1] - 3), X(s[0] + 3), Y(s[1] + 3), fill=SHOT, outline="", tags="dyn")

        for p in self.sparks:
            c.create_rectangle(X(p[0] - 2), Y(p[1] - 2), X(p[0] + 2), Y(p[1] + 2), fill=p[5], outline="", tags="dyn")

        # turret
        a = math.radians(self.angle)
        c.create_line(X(TURRET_X), Y(TURRET_Y), X(TURRET_X + math.sin(a) * BARREL), Y(TURRET_Y - math.cos(a) * BARREL),
                      fill=TURRET, width=max(4, int(9 * sy)), capstyle="round", tags="dyn")
        c.create_arc(X(TURRET_X - 30), Y(TURRET_Y - 26), X(TURRET_X + 30), Y(TURRET_Y + 26), start=0, extent=180,
                     fill=TURRET, outline="", tags="dyn")

        # HUD
        c.create_text(X(14), Y(18), text="%d" % self.score, anchor="w", fill=TEXT, font=font(26), tags="dyn")
        c.create_text(X(W / 2), Y(18), text="Level %d" % self.level, fill=ACCENT, font=font(18, False), tags="dyn")
        for i in range(SHIELDS):
            color = ACCENT if i < self.shields else "#3A4A6A"
            x = W - 22 - i * 22
            c.create_polygon(X(x - 8), Y(10), X(x + 8), Y(10), X(x + 8), Y(20), X(x), Y(28), X(x - 8), Y(20),
                             fill=color, outline="", tags="dyn")

        if self.state != "playing":
            c.create_rectangle(X(90), Y(130), X(W - 90), Y(350), fill="#0B1030", outline=ACCENT, width=2,
                               stipple="gray75", tags="dyn")
            if self.state == "title":
                lines = [("Sky Guard", 46, ACCENT), ("Wheel aims  •  Select fires", 20, TEXT),
                         ("Best %d" % self.best, 20, TEXT), ("Press select to start", 22, SHOT)]
            elif self.state == "paused":
                lines = [("Paused", 46, ACCENT), ("Score %d" % self.score, 22, TEXT),
                         ("Select or play to resume", 20, SHOT)]
            else:
                lines = [("Game Over", 46, "#FF6F91"),
                         ("Score %d" % self.score + ("  New best!" if self.new_best else ""), 24, TEXT),
                         ("Best %d" % self.best, 20, TEXT), ("Select to play again", 22, SHOT)]
            y = 175
            for text, size, color in lines:
                c.create_text(X(W / 2), Y(y), text=text, fill=color, font=font(size), tags="dyn")
                y += size + 26


if __name__ == "__main__":
    # headless smoke test: play 3000 frames with a simple auto-aimer
    g = Game()
    g.press_select()
    for f in range(3000):
        if g.state == "over":
            break
        targets = g.jumpers + g.drones
        if targets:
            t = min(targets, key=lambda o: o.y if isinstance(o, Jumper) else 999)
            want = math.degrees(math.atan2(t.x - TURRET_X, TURRET_Y - t.y))
            g.aim(1 if want > g.angle + 3 else -1 if want < g.angle - 3 else 0)
            if f % 6 == 0:
                g.press_select()
        g.update()
    print("frames", f, "state", g.state, "score", g.score, "level", g.level, "shields", g.shields,
          "drones", len(g.drones), "jumpers", len(g.jumpers))
