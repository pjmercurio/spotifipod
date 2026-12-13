"""Rebound: an original brick-breaker for the iPod.

Turn the wheel to move the paddle, press select to launch the ball.
Where the ball hits the paddle sets its angle. Clear every brick for the next
wall; each wall has its own pattern and the ball gets a little faster.
Tough (silver) bricks take two hits. 3 balls. Play/pause pauses.
Same interface as skyguard.Game.
"""
import math
import random

W, H = 640, 480
TOP = 56                    # below the HUD strip
PADDLE_Y = H - 34
PADDLE_W, PADDLE_H = 96, 14
PADDLE_STEP = 22            # pixels per wheel click
BALL_R = 8
COLS = 10
BRICK_W, BRICK_H = 58, 20
GAP = 4
LEFT = (W - (COLS * BRICK_W + (COLS - 1) * GAP)) / 2
BALLS = 3

BG_TOP, BG_BOTTOM = "#14213D", "#3A1C5C"
HUD_BG = "#0C1428"
TEXT = "#FFFFFF"
ACCENT = "#FFD166"
PADDLE = "#5EEAD4"
BALL = "#FFFFFF"
ROW_COLORS = ["#EF476F", "#F78C6B", "#FFD166", "#06D6A0", "#118AB2", "#9B5DE5", "#F15BB5"]
TOUGH = "#C9D1D9"

# Walls: one string per row, "#" brick, "T" tough brick, "." gap.
WALLS = [
    ["##########", "##########", "##########", "##########", "##########"],
    ["#.#.#.#.#.", ".#.#.#.#.#", "#.#.#.#.#.", ".#.#.#.#.#", "TTTTTTTTTT", "##########"],
    ["....##....", "...####...", "..######..", ".###TT###.", "##########", ".##.##.##.", "#........#"],
    ["T########T", "#TT####TT#", "##########", "#.#.TT.#.#", "##########", "T.T.T.T.T."],
]


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Brick:
    def __init__(self, col, row, tough):
        self.x = LEFT + col * (BRICK_W + GAP)
        self.y = TOP + 26 + row * (BRICK_H + GAP)
        self.hits = 2 if tough else 1
        self.tough = tough
        self.color = ROW_COLORS[row % len(ROW_COLORS)]
        self.points = 25 if tough else 10


class Game:
    def __init__(self, best=0):
        self.best = best
        self.state = "title"          # title | playing | paused | over
        self.reset()

    def reset(self):
        self.score = 0
        self.balls = BALLS
        self.wall = 0
        self.frame = 0
        self.new_best = False
        self.sparks = []
        self.paddle_x = W / 2
        self._build_wall()

    def _build_wall(self):
        rows = WALLS[self.wall % len(WALLS)]
        self.bricks = [Brick(c, r, ch == "T") for r, line in enumerate(rows)
                       for c, ch in enumerate(line) if ch in "#T"]
        self.speed = 7.5 + 0.6 * self.wall
        self._hold_ball()

    def _hold_ball(self):
        self.held = True
        self.bx, self.by = self.paddle_x, PADDLE_Y - BALL_R - 1
        self.vx = self.vy = 0.0

    @property
    def level(self):
        return self.wall + 1

    # --- input --------------------------------------------------------------
    def aim(self, steps):
        if self.state == "playing":
            half = PADDLE_W / 2
            self.paddle_x = max(half, min(W - half, self.paddle_x + steps * PADDLE_STEP))
            if self.held:
                self.bx = self.paddle_x

    def press_select(self):
        if self.state in ("title", "over"):
            self.reset()
            self.state = "playing"
        elif self.state == "paused":
            self.state = "playing"
        elif self.held:
            self.held = False
            a = math.radians(random.uniform(-30, 30))
            self.vx, self.vy = math.sin(a) * self.speed, -math.cos(a) * self.speed

    def press_play(self):
        if self.state == "playing":
            self.state = "paused"
        elif self.state == "paused":
            self.state = "playing"

    # --- simulation -----------------------------------------------------------
    def _burst(self, x, y, color):
        for _ in range(8):
            a = random.uniform(0, 6.28)
            v = random.uniform(1, 3.5)
            self.sparks.append([x, y, math.cos(a) * v, math.sin(a) * v, 16, color])

    def update(self):
        if self.state != "playing":
            return
        self.frame += 1
        for p in self.sparks:
            p[0] += p[2]; p[1] += p[3]; p[3] += 0.15; p[4] -= 1
        self.sparks = [p for p in self.sparks if p[4] > 0]
        if self.held:
            return

        # move in small steps so the fast ball can't tunnel through bricks
        n = int(math.ceil(self.speed / 3))
        for _ in range(n):
            self.bx += self.vx / n
            self.by += self.vy / n
            if self._collide():
                break

        if self.by - BALL_R > H:
            self.balls -= 1
            if self.balls <= 0:
                self.state = "over"
                if self.score > self.best:
                    self.best = self.score
                    self.new_best = True
            else:
                self._hold_ball()

    def _collide(self):
        r = BALL_R
        if self.bx - r < 0:
            self.bx, self.vx = r, abs(self.vx)
        elif self.bx + r > W:
            self.bx, self.vx = W - r, -abs(self.vx)
        if self.by - r < TOP:
            self.by, self.vy = TOP + r, abs(self.vy)

        # paddle: hit position sets the bounce angle (up to 60 degrees)
        if self.vy > 0 and PADDLE_Y - r <= self.by <= PADDLE_Y + PADDLE_H and \
                abs(self.bx - self.paddle_x) <= PADDLE_W / 2 + r:
            off = max(-1, min(1, (self.bx - self.paddle_x) / (PADDLE_W / 2)))
            a = math.radians(off * 60)
            self.vx, self.vy = math.sin(a) * self.speed, -math.cos(a) * self.speed
            self.by = PADDLE_Y - r
            return True

        for b in self.bricks:
            cx = max(b.x, min(self.bx, b.x + BRICK_W))
            cy = max(b.y, min(self.by, b.y + BRICK_H))
            if (self.bx - cx) ** 2 + (self.by - cy) ** 2 <= r * r:
                # bounce off the side that was hit
                if cx in (b.x, b.x + BRICK_W) and b.y < self.by < b.y + BRICK_H:
                    self.vx = -self.vx
                else:
                    self.vy = -self.vy
                b.hits -= 1
                if b.hits <= 0:
                    self.bricks.remove(b)
                    self.score += b.points
                    self._burst(b.x + BRICK_W / 2, b.y + BRICK_H / 2, b.color)
                if not self.bricks:
                    self.wall += 1
                    self.score += 100
                    self._build_wall()
                return True
        return False

    # --- drawing (tkinter Canvas) ---------------------------------------------
    def draw_static(self, c, w, h):
        c.delete("all")
        sx, sy = w / W, h / H
        bands = 30
        for i in range(bands):
            c.create_rectangle(0, h * i / bands, w, h * (i + 1) / bands + 1,
                               fill=_mix(BG_TOP, BG_BOTTOM, i / (bands - 1)), outline="", tags="static")
        for i in range(0, W, 40):   # faint grid
            c.create_line(i * sx, TOP * sy, i * sx, h, fill="#22305A", tags="static")
        c.create_rectangle(0, 0, w, TOP * sy, fill=HUD_BG, outline="", tags="static")
        c.create_line(0, TOP * sy, w, TOP * sy, fill=ACCENT, width=2, tags="static")

    def draw(self, c, w, h):
        sx, sy = w / W, h / H
        c.delete("dyn")
        X = lambda x: x * sx
        Y = lambda y: y * sy
        font = lambda size, bold=True: ("DejaVu Sans", max(8, int(size * sy)), "bold" if bold else "normal")

        for b in self.bricks:
            color = TOUGH if b.tough and b.hits > 1 else b.color
            c.create_rectangle(X(b.x), Y(b.y), X(b.x + BRICK_W), Y(b.y + BRICK_H), fill=color,
                               outline="", tags="dyn")
            c.create_rectangle(X(b.x + 3), Y(b.y + 3), X(b.x + BRICK_W - 3), Y(b.y + 7),
                               fill=_mix(color, "#FFFFFF", 0.45), outline="", tags="dyn")
            if b.tough and b.hits > 1:
                c.create_line(X(b.x + 8), Y(b.y + BRICK_H - 5), X(b.x + BRICK_W - 8), Y(b.y + BRICK_H - 5),
                              fill="#8B949E", width=2, tags="dyn")

        for p in self.sparks:
            c.create_rectangle(X(p[0] - 2), Y(p[1] - 2), X(p[0] + 2), Y(p[1] + 2), fill=p[5], outline="",
                               tags="dyn")

        px = self.paddle_x
        c.create_rectangle(X(px - PADDLE_W / 2), Y(PADDLE_Y), X(px + PADDLE_W / 2), Y(PADDLE_Y + PADDLE_H),
                           fill=PADDLE, outline="", tags="dyn")
        c.create_rectangle(X(px - PADDLE_W / 2 + 4), Y(PADDLE_Y + 2), X(px + PADDLE_W / 2 - 4), Y(PADDLE_Y + 5),
                           fill="#CCFBF1", outline="", tags="dyn")

        r = BALL_R
        c.create_oval(X(self.bx - r), Y(self.by - r), X(self.bx + r), Y(self.by + r), fill=BALL, outline="",
                      tags="dyn")
        c.create_oval(X(self.bx - r / 2), Y(self.by - r / 2), X(self.bx), Y(self.by), fill="#FFF3B0",
                      outline="", tags="dyn")

        # HUD
        c.create_text(X(16), Y(TOP / 2), text="%d" % self.score, anchor="w", fill=TEXT, font=font(24),
                      tags="dyn")
        c.create_text(X(W / 2), Y(TOP / 2), text="Wall %d" % self.level, fill=ACCENT, font=font(18, False),
                      tags="dyn")
        for i in range(BALLS):
            color = BALL if i < self.balls else "#2E3B63"
            x = W - 24 - i * 26
            c.create_oval(X(x - 8), Y(TOP / 2 - 8), X(x + 8), Y(TOP / 2 + 8), fill=color, outline="", tags="dyn")

        if self.state == "playing" and self.held:
            c.create_text(X(W / 2), Y(PADDLE_Y - 60), text="Select to launch", fill=ACCENT, font=font(18),
                          tags="dyn")
        if self.state != "playing":
            c.create_rectangle(X(90), Y(140), X(W - 90), Y(360), fill=HUD_BG, outline=ACCENT, width=2,
                               stipple="gray75", tags="dyn")
            if self.state == "title":
                lines = [("Rebound", 46, ACCENT), ("Wheel moves  •  Select launches", 20, TEXT),
                         ("Best %d" % self.best, 20, TEXT), ("Press select to start", 22, PADDLE)]
            elif self.state == "paused":
                lines = [("Paused", 46, ACCENT), ("Score %d" % self.score, 22, TEXT),
                         ("Select or play to resume", 20, PADDLE)]
            else:
                lines = [("Game Over", 46, "#EF476F"),
                         ("Score %d" % self.score + ("  New best!" if self.new_best else ""), 24, TEXT),
                         ("Best %d" % self.best, 20, TEXT), ("Select to play again", 22, PADDLE)]
            y = 185
            for text, size, color in lines:
                c.create_text(X(W / 2), Y(y), text=text, fill=color, font=font(size), tags="dyn")
                y += size + 26


if __name__ == "__main__":
    # headless smoke test: the paddle tracks the ball, aiming slightly off-center
    for run in range(2):
        g = Game()
        g.press_select()
        for f in range(12000):
            if g.state == "over":
                break
            if g.held:
                g.press_select()
            target = g.bx + (12 if f // 300 % 2 else -12)
            if abs(target - g.paddle_x) > PADDLE_STEP / 2:
                g.aim(1 if target > g.paddle_x else -1)
            g.update()
            assert TOP - 1 <= g.by or g.vy > 0
        print("frames", f, "state", g.state, "score", g.score, "wall", g.level, "balls", g.balls,
              "bricks left", len(g.bricks))
