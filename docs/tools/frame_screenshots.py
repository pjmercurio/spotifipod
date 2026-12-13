"""Frames each screenshot in docs/screenshots in a drawn, grayscale third-generation-style
iPod body (white front, screen bezel, four round buttons, touch wheel) and writes the
results to docs/screenshots/framed/. Run: python3 docs/tools/frame_screenshots.py"""
import glob
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "screenshots")
OUT = os.path.join(SRC, "framed")
K = 2                      # drawn at 2x, then scaled down for smooth edges
FINAL_W = 520

# layout at 1x, around a 640x480 screen
BW, BH = 990, 1665         # body
SX, SY = (BW - 640) // 2, 160
BEZEL = 22
BTN_Y, BTN_R = 860, 58     # four round buttons
WHEEL_C, WHEEL_R, CENTER_R = (BW // 2, 1245), 315, 118


def k(*v):
    return [int(round(x * K)) for x in v]


def font(size):
    for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size * K)
    return ImageFont.load_default()


def vgradient(w, h, top, bottom):
    g = Image.new("L", (1, h))
    for y in range(h):
        g.putpixel((0, y), int(top + (bottom - top) * y / max(1, h - 1)))
    return g.resize((w, h)).convert("RGB")


def radial(d, inner, outer):
    """Disc with a soft radial shade (inner color at center)."""
    g = Image.new("L", (d, d), outer)
    dr = ImageDraw.Draw(g)
    steps = 40
    for i in range(steps):
        r = d / 2 * (1 - i / steps)
        c = int(outer + (inner - outer) * i / steps)
        dr.ellipse((d / 2 - r, d / 2 - r, d / 2 + r, d / 2 + r), fill=c)
    return g.convert("RGB")


def disc_mask(d):
    m = Image.new("L", (d, d), 0)
    ImageDraw.Draw(m).ellipse((0, 0, d - 1, d - 1), fill=255)
    return m


def body():
    W, H = BW * K, BH * K
    img = Image.new("RGBA", (W + 80 * K, H + 80 * K), (0, 0, 0, 0))
    ox = oy = 40 * K
    # soft drop shadow
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((ox + 6 * K, oy + 14 * K, ox + W + 6 * K, oy + H + 14 * K),
                                         radius=70 * K, fill=90)
    sh = sh.filter(ImageFilter.GaussianBlur(18 * K))
    img.paste((0, 0, 0, 255), (0, 0), sh)
    # metal back edge peeking out, then the white plastic front
    edge = Image.new("L", (W, H), 0)
    ImageDraw.Draw(edge).rounded_rectangle((0, 0, W - 1, H - 1), radius=70 * K, fill=255)
    img.paste(vgradient(W, H, 196, 150), (ox, oy), edge)
    f = 7 * K
    front = Image.new("L", (W - 2 * f, H - 2 * f), 0)
    ImageDraw.Draw(front).rounded_rectangle((0, 0, W - 2 * f - 1, H - 2 * f - 1), radius=64 * K, fill=255)
    img.paste(vgradient(W - 2 * f, H - 2 * f, 250, 226), (ox + f, oy + f), front)
    d = ImageDraw.Draw(img)
    # screen bezel
    x0, y0 = ox + (SX - BEZEL) * K, oy + (SY - BEZEL) * K
    x1, y1 = ox + (SX + 640 + BEZEL) * K, oy + (SY + 480 + BEZEL) * K
    d.rounded_rectangle((x0 - 3 * K, y0 - 3 * K, x1 + 3 * K, y1 + 3 * K), radius=20 * K, fill=(205, 205, 205))
    d.rounded_rectangle((x0, y0, x1, y1), radius=17 * K, fill=(44, 44, 44))
    # four round buttons: previous, menu, play/pause, next
    labels = ["prev", "MENU", "play", "next"]
    span = 640
    for i, lab in enumerate(labels):
        cx = ox + (SX + span * (i + 0.5) / 4) * K
        cy = oy + BTN_Y * K
        r = BTN_R * K
        d.ellipse((cx - r - 3 * K, cy - r - 3 * K, cx + r + 3 * K, cy + r + 3 * K), fill=(186, 186, 186))
        disc = radial(2 * r, 246, 214)
        img.paste(disc, (int(cx - r), int(cy - r)), disc_mask(2 * r))
        glyph(d, lab, cx, cy, (96, 96, 96))
    # touch wheel with center button
    cx, cy = ox + WHEEL_C[0] * K, oy + WHEEL_C[1] * K
    r = WHEEL_R * K
    d.ellipse((cx - r - 4 * K, cy - r - 4 * K, cx + r + 4 * K, cy + r + 4 * K), fill=(200, 200, 200))
    wheel = radial(2 * r, 236, 218)
    img.paste(wheel, (cx - r, cy - r), disc_mask(2 * r))
    r = CENTER_R * K
    d.ellipse((cx - r - 4 * K, cy - r - 4 * K, cx + r + 4 * K, cy + r + 4 * K), fill=(196, 196, 196))
    center = radial(2 * r, 250, 232)
    img.paste(center, (cx - r, cy - r), disc_mask(2 * r))
    return img, (ox + SX * K, oy + SY * K)


def glyph(d, lab, cx, cy, col):
    s = 13 * K
    if lab == "MENU":
        fnt = font(19)
        w = d.textlength(lab, font=fnt)
        d.text((cx - w / 2, cy - 12 * K), lab, font=fnt, fill=col)
    elif lab == "play":
        d.polygon([(cx - 16 * K, cy - s), (cx - 16 * K, cy + s), (cx + 2 * K, cy)], fill=col)
        d.rectangle((cx + 6 * K, cy - s, cx + 10 * K, cy + s), fill=col)
        d.rectangle((cx + 14 * K, cy - s, cx + 18 * K, cy + s), fill=col)
    else:
        sgn = 1 if lab == "next" else -1
        for off in (-11, 5):
            o = off * K * sgn
            d.polygon([(cx + o - sgn * 8 * K, cy - s), (cx + o - sgn * 8 * K, cy + s), (cx + o + sgn * 8 * K, cy)], fill=col)
        bx = cx + sgn * 15 * K
        d.rectangle((min(bx, bx + sgn * 4 * K), cy - s, max(bx, bx + sgn * 4 * K), cy + s), fill=col)


def main():
    os.makedirs(OUT, exist_ok=True)
    base, (sx, sy) = body()
    for path in sorted(glob.glob(os.path.join(SRC, "*.png")) + glob.glob(os.path.join(SRC, "*.jpg"))):
        shot = Image.open(path).convert("RGB").resize((640 * K, 480 * K), Image.LANCZOS)
        img = base.copy()
        img.paste(shot, (sx, sy))
        # faint glass highlight across the top of the screen
        gl = Image.new("L", shot.size, 0)
        ImageDraw.Draw(gl).polygon([(0, 0), (shot.width, 0), (shot.width, int(shot.height * 0.18)),
                                    (0, int(shot.height * 0.42))], fill=18)
        img.paste((255, 255, 255, 255), (sx, sy), gl)
        h = round(img.height * FINAL_W / img.width)
        out = img.resize((FINAL_W, h), Image.LANCZOS)
        name = os.path.splitext(os.path.basename(path))[0] + ".png"
        out.save(os.path.join(OUT, name), optimize=True)
        print(name, out.size, os.path.getsize(os.path.join(OUT, name)) // 1024, "KB")


if __name__ == "__main__":
    main()
