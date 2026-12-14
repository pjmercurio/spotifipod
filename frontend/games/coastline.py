"""Coastline: an original sunset road racer for the iPod.

The car drives itself: it speeds up on its own. Turn the wheel to steer.
Curves pull the car toward the outside, running onto the sand slows you down,
hitting a palm or a slower car costs most of your speed. Reach each checkpoint
before the clock runs out to get more time. Score is distance in meters.
Play/pause pauses. Same interface as skyguard.Game.

The road is drawn as projected strips (flat road, curves only) with plain
tkinter Canvas items, far to near.
"""
import math
import random

W, H = 640, 480
TOP = 56                     # HUD strip
HOR = 196                    # horizon line on screen
CAM_H = 1000                 # camera height (world units)
S = 84                       # focal length: y = HOR + CAM_H * S / dz
SEG = 200                    # segment length
DRAW = 40                    # segments drawn
ROAD = 1000                  # road half width
PLAYER_DZ = 365              # player car distance in front of the camera
MAX_SPEED = 190              # world units per frame
ACCEL = 1.6
OFFROAD_MAX = MAX_SPEED * 0.35
STEP = 0.085                 # road half-widths per wheel click
DRIFT = 0.0034               # curve pull per frame, times curve times speed^2
CAR_HALF = 0.21              # car half width in road half-widths
CHECK_EVERY = 320            # segments between checkpoints
START_TIME = 28.0
FPS = 30.0
UNITS_PER_M = 85.0

SKY = ["#1B1446", "#4B2470", "#A23B72", "#F0745A", "#FFC46B"]
SUN, SUN_GLOW = "#FFE9A8", "#FFB36B"
MOUNTAIN = "#5A2A6E"
MOUNTAIN_NEAR = "#3E1F57"
SAND_DARK, SAND_LIGHT = "#C98D5A", "#D9A06A"
ROAD_DARK, ROAD_LIGHT = "#4A4553", "#514C5B"
RUMBLE_A, RUMBLE_B = "#F4F1EA", "#D8434E"
LANE = "#F4F1EA"
HUD_BG = "#140F2E"
TEXT = "#FFFFFF"
ACCENT = "#FFC46B"
GOOD = "#7CF2C8"
WARN = "#FF5D73"
CAR_COLORS = ["#3FA7F5", "#F5D13F", "#7CF2C8", "#F2F2F2", "#B58CFF", "#FF9F45"]


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _shade(c, t):
    return _mix(c, "#000000", t)


class Car:
    def __init__(self, z, lane):
        self.z = z
        self.x = lane
        self.speed = MAX_SPEED * random.uniform(0.35, 0.62)
        self.color = random.choice(CAR_COLORS)


class Game:
    def __init__(self, best=0):
        self.best = best
        self.state = "title"          # title | playing | paused | over
        self.reset()

    def reset(self):
        self.z = 0.0                  # camera z
        self.x = 0.0                  # player x, road half-widths (0 = center)
        self.target = 0.0
        self.speed = 0.0
        self.time = START_TIME
        self.frame = 0
        self.checks = 0
        self.lean = 0
        self.bump = 0
        self.flash = 0
        self.message = ""
        self.new_best = False
        self.bg = 0.0
        self.curves = []
        self.palms = {}
        self._extend(DRAW + CHECK_EVERY)
        self.cars = [Car(PLAYER_DZ + 2500 + i * 1800, random.choice((-0.55, 0.0, 0.55))) for i in range(4)]

    # --- track ----------------------------------------------------------------
    def _extend(self, n):
        """Add road: straights and eased curves of random strength."""
        while len(self.curves) < n:
            start = len(self.curves)
            if start < 30 or random.random() < 0.3:
                self.curves += [0.0] * random.randint(15, 40)
            else:
                c = random.choice((-1, 1)) * random.uniform(2.0, 6.5) * min(1.0, 0.55 + start / 2500)
                ease, hold = random.randint(8, 16), random.randint(15, 45)
                self.curves += [c * (i + 1) / ease for i in range(ease)] + [c] * hold + \
                               [c * (ease - i) / ease for i in range(ease)]
            for i in range(start, len(self.curves)):
                # palms: regular rows on both sides, plus a few closer ones
                if i % 4 == 0:
                    side = 1 if (i // 4) % 2 else -1
                    self.palms[i] = side * random.uniform(1.55, 2.4)
                elif i > 40 and random.random() < 0.04:
                    self.palms[i] = random.choice((-1, 1)) * random.uniform(1.3, 1.45)

    def _curve_at(self, seg):
        self._extend(seg + DRAW + 2)
        return self.curves[seg]

    @property
    def meters(self):
        return int(self.z / UNITS_PER_M)

    @property
    def score(self):
        return self.meters

    # --- input ----------------------------------------------------------------
    def aim(self, steps):
        if self.state == "playing":
            self.target = max(-2.2, min(2.2, self.target + steps * STEP))
            self.lean = max(-3, min(3, self.lean + steps))

    def press_select(self):
        if self.state in ("title", "over"):
            self.reset()
            self.state = "playing"
        elif self.state == "paused":
            self.state = "playing"

    def press_play(self):
        if self.state == "playing":
            self.state = "paused"
        elif self.state == "paused":
            self.state = "playing"

    # --- simulation -------------------------------------------------------------
    def update(self):
        if self.state != "playing":
            return
        self.frame += 1
        pz = self.z + PLAYER_DZ
        seg = int(pz // SEG)
        curve = self._curve_at(seg)
        sp = self.speed / MAX_SPEED

        # steering eases toward the wheel target; curves pull outward
        pull = DRIFT * curve * sp * sp
        self.target -= pull
        self.x -= pull
        self.x += (self.target - self.x) * 0.45
        self.lean = int(self.lean * 0.7) if abs(self.lean) > 0 else 0
        self.bg += curve * sp * 0.9

        offroad = abs(self.x) > 1.0
        if offroad:
            self.speed = max(self.speed - 4.5, min(self.speed, OFFROAD_MAX)) if self.speed > OFFROAD_MAX \
                else min(OFFROAD_MAX, self.speed + ACCEL * 0.5)
            self.bump = (self.bump + 1) % 4
        else:
            self.speed = min(MAX_SPEED, self.speed + ACCEL * (1.2 - sp))
            self.bump = 0

        # palms near the player
        for s in (seg, seg + 1):
            px = self.palms.get(s)
            if px is not None and abs(px - self.x) < CAR_HALF + 0.08 and self.speed > 8:
                self._crash("Ouch!")
                self.target = self.x = px - (0.4 if px > 0 else -0.4)
                break

        # traffic
        for car in self.cars:
            car.z += car.speed
            dz = car.z - pz
            if -60 < dz < 230 and abs(car.x - self.x) < CAR_HALF * 2 and self.speed > car.speed:
                self._crash("Bump!")
                self.speed = car.speed * 0.6
                car.z = pz + 240
            if dz < -900 or dz > 20000:
                ahead = self.z + DRAW * SEG + random.uniform(200, 3500)
                if not any(abs(o.z - ahead) < 500 for o in self.cars if o is not car):
                    car.z = ahead
                    car.x = random.choice((-0.55, 0.0, 0.55))
                    car.speed = MAX_SPEED * random.uniform(0.35, 0.62)
        want = min(9, 4 + self.checks)
        while len(self.cars) < want:
            self.cars.append(Car(self.z + DRAW * SEG + random.uniform(500, 4000), random.choice((-0.55, 0.0, 0.55))))

        self.z += self.speed

        # checkpoints
        passed = int((self.z + PLAYER_DZ) // SEG) // CHECK_EVERY
        if passed > self.checks:
            self.checks = passed
            bonus = max(14.0, 24.0 - passed)
            self.time += bonus
            self.message = "Checkpoint  +%d s" % bonus
            self.flash = 60

        if self.flash:
            self.flash -= 1
        self.time -= 1 / FPS
        if self.time <= 0:
            self.time = 0
            self.state = "over"
            if self.score > self.best:
                self.best = self.score
                self.new_best = True

    def _crash(self, text):
        self.speed *= 0.25
        self.message = text
        self.flash = 20

    # --- drawing (tkinter Canvas) ---------------------------------------------
    def draw_static(self, c, w, h):
        c.delete("all")
        sx, sy = w / W, h / H
        # sky
        bands = 36
        for i in range(bands):
            t = i / (bands - 1) * (len(SKY) - 1)
            k = min(int(t), len(SKY) - 2)
            col = _mix(SKY[k], SKY[k + 1], t - k)
            y0 = TOP + (HOR - TOP) * i / bands
            y1 = TOP + (HOR - TOP) * (i + 1) / bands
            c.create_rectangle(0, y0 * sy, w, y1 * sy + 1, fill=col, outline="", tags="static")
        # sun
        cx, cy = W * 0.5, HOR - 34
        for r, col in ((66, _mix(SKY[3], SUN_GLOW, 0.5)), (50, SUN_GLOW), (38, SUN)):
            c.create_oval((cx - r) * sx, (cy - r) * sy, (cx + r) * sx, (cy + r) * sy, fill=col, outline="",
                          tags="static")
        for i, y in enumerate((cy + 10, cy + 20, cy + 28)):      # sun stripes
            c.create_rectangle((cx - 60) * sx, y * sy, (cx + 60) * sx, (y + 3 + i) * sy,
                               fill=_mix(SKY[3], SKY[4], 0.4), outline="", tags="static")
        # ground
        c.create_rectangle(0, HOR * sy, w, h, fill=SAND_DARK, outline="", tags="static")
        c.create_rectangle(0, 0, w, TOP * sy, fill=HUD_BG, outline="", tags="static")
        c.create_line(0, TOP * sy, w, TOP * sy, fill=ACCENT, width=2, tags="static")

    def _mountains(self, c, X, Y, offset, height, color, period, seed):
        pts = []
        off = offset % period
        x = -off
        i = int(offset // period)
        while x <= W + period:
            r = random.Random(seed * 7919 + i)
            pts += [X(x), Y(HOR - r.uniform(0.35, 1.0) * height), X(x + period / 2),
                    Y(HOR - r.uniform(0.15, 0.5) * height)]
            x += period
            i += 1
        c.create_polygon([X(-10), Y(HOR)] + pts + [X(W + period + 10), Y(HOR)], fill=color, outline="",
                         tags="dyn")

    def draw(self, c, w, h):
        sx, sy = w / W, h / H
        c.delete("dyn")
        X = lambda x: x * sx
        Y = lambda y: y * sy
        font = lambda size, bold=True: ("DejaVu Sans", max(8, int(size * sy)), "bold" if bold else "normal")

        self._mountains(c, X, Y, self.bg * 0.6, 46, MOUNTAIN, 150, 1)
        self._mountains(c, X, Y, self.bg * 1.2, 28, MOUNTAIN_NEAR, 90, 2)

        base = int(self.z // SEG)
        frac = (self.z % SEG) / SEG
        cam_x = self.x * ROAD
        self._extend(base + DRAW + 2)

        # project segment edges, near to far
        xo, dx = 0.0, -self._curve_at(base) * frac * 30
        edges = []                               # (screen y, center x, half width, scale) per edge
        for k in range(DRAW + 1):
            dz = max(120.0, (base + k) * SEG - self.z)
            sc = S / dz
            edges.append((HOR + CAM_H * sc, W / 2 + (xo - cam_x) * sc, ROAD * sc, sc))
            if k < DRAW:
                xo += dx
                dx += self.curves[base + k] * 30

        def at(z):
            """Screen x of road center, y, and scale at world z (interpolated)."""
            k = (z - base * SEG) / SEG
            i = int(k)
            if i < 0 or i >= DRAW:
                return None
            t = k - i
            y0, c0, _, s0 = edges[i]
            y1, c1, _, s1 = edges[i + 1]
            dz = z - self.z
            if dz < 120:
                return None
            sc = S / dz
            return c0 + (c1 - c0) * t, HOR + CAM_H * sc, sc

        # road strips, far to near
        for k in range(DRAW - 1, -1, -1):
            yn, cn, hn, _ = edges[k]
            yf, cf, hf, _ = edges[k + 1]
            if yn - yf < 0.4:
                continue
            seg = base + k
            light = (seg // 3) % 2
            if light:
                c.create_rectangle(0, Y(yf), w, Y(yn) + 1, fill=SAND_LIGHT, outline="", tags="dyn")
            rn, rf = hn * 1.12, hf * 1.12
            c.create_polygon(X(cn - rn), Y(yn), X(cf - rf), Y(yf), X(cf + rf), Y(yf), X(cn + rn), Y(yn),
                             fill=RUMBLE_A if light else RUMBLE_B, outline="", tags="dyn")
            c.create_polygon(X(cn - hn), Y(yn), X(cf - hf), Y(yf), X(cf + hf), Y(yf), X(cn + hn), Y(yn),
                             fill=ROAD_LIGHT if light else ROAD_DARK, outline="", tags="dyn")
            if light:
                ln, lf = hn * 0.025, hf * 0.025
                for off in (-0.34, 0.34):
                    a, b = cn + hn * off, cf + hf * off
                    c.create_polygon(X(a - ln), Y(yn), X(b - lf), Y(yf), X(b + lf), Y(yf), X(a + ln), Y(yn),
                                     fill=LANE, outline="", tags="dyn")
            if seg % CHECK_EVERY == 0 and seg > 0:
                c.create_polygon(X(cn - hn), Y(yn), X(cf - hf), Y(yf), X(cf + hf), Y(yf), X(cn + hn), Y(yn),
                                 fill="#F4F1EA", outline="", stipple="gray50", tags="dyn")

        # roadside things and traffic, far to near
        things = []
        for k in range(DRAW - 1, 0, -1):
            seg = base + k
            px = self.palms.get(seg)
            if px is not None:
                things.append((seg * SEG, "palm", px))
            if seg % CHECK_EVERY == 0 and seg > 0:
                things.append((seg * SEG, "gate", 0))
        for car in self.cars:
            things.append((car.z, "car", car))
        things.sort(key=lambda t: -t[0])
        for z, kind, data in things:
            p = at(z)
            if not p:
                continue
            cx, y, sc = p
            if kind == "palm":
                self._palm(c, X, Y, cx + data * ROAD * sc, y, sc)
            elif kind == "gate":
                self._gate(c, X, Y, cx, y, sc, font)
            else:
                self._car(c, X, Y, cx + data.x * ROAD * sc, y, sc, data.color)

        self._player(c, X, Y)

        # HUD
        c.create_text(X(16), Y(TOP / 2), text="%d m" % self.meters, anchor="w", fill=TEXT, font=font(22),
                      tags="dyn")
        t = math.ceil(self.time)
        c.create_text(X(W / 2), Y(TOP / 2), text="%d" % t, fill=WARN if self.time < 6 else ACCENT,
                      font=font(30), tags="dyn")
        c.create_text(X(W - 16), Y(TOP / 2), text="%d km/h" % int(self.speed / MAX_SPEED * 240), anchor="e",
                      fill=TEXT, font=font(20, False), tags="dyn")
        if self.flash and self.state == "playing":
            c.create_text(X(W / 2), Y(TOP + 40), text=self.message, fill=GOOD if "Check" in self.message else WARN,
                          font=font(24), tags="dyn")

        if self.state != "playing":
            c.create_rectangle(X(90), Y(130), X(W - 90), Y(370), fill=HUD_BG, outline=ACCENT, width=2,
                               stipple="gray75", tags="dyn")
            if self.state == "title":
                lines = [("Coastline", 46, ACCENT), ("It drives itself  •  Wheel steers", 20, TEXT),
                         ("Reach checkpoints for more time", 18, TEXT),
                         ("Best %d m" % self.best, 20, TEXT), ("Press select to start", 22, GOOD)]
            elif self.state == "paused":
                lines = [("Paused", 46, ACCENT), ("%d m" % self.meters, 22, TEXT),
                         ("Select or play to resume", 20, GOOD)]
            else:
                lines = [("Time's Up", 46, WARN),
                         ("%d m" % self.meters + ("  New best!" if self.new_best else ""), 24, TEXT),
                         ("Best %d m" % self.best, 20, TEXT), ("Select to drive again", 22, GOOD)]
            y = 175
            for text, size, color in lines:
                c.create_text(X(W / 2), Y(y), text=text, fill=color, font=font(size), tags="dyn")
                y += size + 22

    def _palm(self, c, X, Y, x, y, sc):
        hgt = 1500 * sc
        if hgt < 3:
            return
        tw = max(1.0, 70 * sc)
        lean = 220 * sc * (1 if x > W / 2 else -1)
        tx, ty = x + lean, y - hgt
        c.create_polygon(X(x - tw), Y(y), X(tx - tw * 0.6), Y(ty), X(tx + tw * 0.6), Y(ty), X(x + tw), Y(y),
                         fill="#6B4A3A", outline="", tags="dyn")
        if hgt < 10:
            c.create_oval(X(tx - 3), Y(ty - 2), X(tx + 3), Y(ty + 2), fill="#1E6B4E", outline="", tags="dyn")
            return
        f = 620 * sc
        for ang, col in ((-160, "#1E6B4E"), (-20, "#1E6B4E"), (-120, "#2E8B5E"), (-60, "#2E8B5E"),
                         (-90, "#3BA36C")):
            a = math.radians(ang)
            ex, ey = tx + math.cos(a) * f, ty + math.sin(a) * f * 0.55 + f * 0.35
            mx, my = tx + math.cos(a) * f * 0.5, ty + math.sin(a) * f * 0.5 - f * 0.12
            nx, ny = -math.sin(a) * f * 0.12, math.cos(a) * f * 0.12
            c.create_polygon(X(tx), Y(ty), X(mx + nx), Y(my + ny), X(ex), Y(ey), X(mx - nx), Y(my - ny),
                             fill=col, outline="", tags="dyn")

    def _gate(self, c, X, Y, cx, y, sc, font):
        half = ROAD * 1.25 * sc
        top = y - 1700 * sc
        pw = max(1.0, 50 * sc)
        for side in (-1, 1):
            px = cx + side * half
            c.create_rectangle(X(px - pw), Y(top), X(px + pw), Y(y), fill="#F4F1EA", outline="", tags="dyn")
        bh = 300 * sc
        c.create_rectangle(X(cx - half), Y(top), X(cx + half), Y(top + bh), fill=WARN, outline="", tags="dyn")
        if bh > 9:
            c.create_text(X(cx), Y(top + bh / 2), text="CHECKPOINT", fill=TEXT, font=font(max(8, bh * 0.7)),
                          tags="dyn")

    def _car(self, c, X, Y, x, y, sc, color):
        hw = 210 * sc
        if hw < 1.5:
            return
        hgt = hw * 0.95
        c.create_rectangle(X(x - hw * 1.05), Y(y - hgt * 0.12), X(x + hw * 1.05), Y(y + 1), fill="#2A2233",
                           outline="", tags="dyn")
        c.create_rectangle(X(x - hw), Y(y - hgt * 0.62), X(x + hw), Y(y - hgt * 0.1), fill=color, outline="",
                           tags="dyn")
        c.create_polygon(X(x - hw * 0.8), Y(y - hgt * 0.62), X(x - hw * 0.6), Y(y - hgt), X(x + hw * 0.6),
                         Y(y - hgt), X(x + hw * 0.8), Y(y - hgt * 0.62), fill=_shade(color, 0.25), outline="",
                         tags="dyn")
        if hw > 8:
            c.create_polygon(X(x - hw * 0.66), Y(y - hgt * 0.66), X(x - hw * 0.52), Y(y - hgt * 0.92),
                             X(x + hw * 0.52), Y(y - hgt * 0.92), X(x + hw * 0.66), Y(y - hgt * 0.66),
                             fill="#2B3550", outline="", tags="dyn")
            for side in (-1, 1):
                c.create_rectangle(X(x + side * hw * 0.92), Y(y - hgt * 0.46), X(x + side * hw * 0.62),
                                   Y(y - hgt * 0.34), fill="#FF3B4E", outline="", tags="dyn")

    def _player(self, c, X, Y):
        x = W / 2
        y = H - 18 + (2 if self.bump in (1, 2) else 0)
        hw = 74
        lean = self.lean * 3
        c.create_oval(X(x - hw - 8), Y(y - 10), X(x + hw + 8), Y(y + 10), fill="#2A2233", outline="",
                      tags="dyn")
        for side in (-1, 1):                     # tires
            c.create_rectangle(X(x + side * hw * 0.98 - 14), Y(y - 30), X(x + side * hw * 0.98 + 14), Y(y + 2),
                               fill="#18141F", outline="", tags="dyn")
        c.create_polygon(X(x - hw), Y(y - 10), X(x - hw), Y(y - 44), X(x - hw * 0.86), Y(y - 58),
                         X(x + hw * 0.86), Y(y - 58), X(x + hw), Y(y - 44), X(x + hw), Y(y - 10),
                         fill="#E0344B", outline="", tags="dyn")
        c.create_polygon(X(x - hw * 0.62 + lean), Y(y - 58), X(x - hw * 0.46 + lean), Y(y - 90),
                         X(x + hw * 0.46 + lean), Y(y - 90), X(x + hw * 0.62 + lean), Y(y - 58),
                         fill="#A81F33", outline="", tags="dyn")
        c.create_polygon(X(x - hw * 0.52 + lean), Y(y - 60), X(x - hw * 0.4 + lean), Y(y - 84),
                         X(x + hw * 0.4 + lean), Y(y - 84), X(x + hw * 0.52 + lean), Y(y - 60),
                         fill="#2B3550", outline="", tags="dyn")
        c.create_rectangle(X(x - hw * 0.9), Y(y - 44), X(x + hw * 0.9), Y(y - 38), fill="#FF8A8A", outline="",
                           tags="dyn")
        for side in (-1, 1):                     # tail lights
            c.create_rectangle(X(x + side * hw * 0.9), Y(y - 34), X(x + side * hw * 0.55), Y(y - 24),
                               fill="#FFD23F" if self.speed < MAX_SPEED * 0.5 else "#FF3B4E", outline="",
                               tags="dyn")
        c.create_rectangle(X(x - 18), Y(y - 30), X(x + 18), Y(y - 18), fill="#F4F1EA", outline="", tags="dyn")


if __name__ == "__main__":
    # headless smoke test: a driver that steers toward the road center and dodges cars
    for run in range(2):
        g = Game()
        g.press_select()
        for f in range(30000):
            if g.state == "over":
                break
            pz = g.z + PLAYER_DZ
            aim = 0.0
            for car in g.cars:
                if 0 < car.z - pz < 1500 and abs(car.x - g.target) < 0.5:
                    aim = 0.6 if car.x <= 0 else -0.6
            if abs(aim - g.target) > STEP:
                g.aim(1 if aim > g.target else -1)
            g.update()
        print("frames", f, "state", g.state, "meters", g.meters, "checkpoints", g.checks,
              "cars", len(g.cars))
