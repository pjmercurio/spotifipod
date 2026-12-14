"""Menu screens for the non-Spotify themes, drawn as one PIL image.

  ipod   classic iPod: white list, gray title bar with battery, blue highlight
  glass  glassmorphism: blurred color-blob backdrop with frosted panels

The Spotify theme keeps the original tkinter menu (spotifypod.StartPage).
PALETTES recolors the other screens (Now Playing, Search) for each theme.
No tkinter in here, so it can be previewed anywhere:  python3 themes.py
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

LINE_NORMAL, LINE_HIGHLIGHT, LINE_TITLE = 0, 1, 2   # same as pages/base.py

# Colors used to recolor the tkinter screens: bg, fg (main text/accents), fg2 (secondary)
PALETTES = {
    "spotify": {"bg": "#191414", "fg": "#1DB954", "fg2": "#FFFFFF"},
    "ipod":    {"bg": "#FFFFFF", "fg": "#000000", "fg2": "#2C6FD1"},
    "glass":   {"bg": "#2A1B5C", "fg": "#FFFFFF", "fg2": "#FF9BDE"},
}

_FONT_FILES = {
    "bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf"],
    "regular": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/System/Library/Fonts/Supplemental/Arial.ttf"],
}
_fonts = {}
_cache = {}


def _font(kind, size):
    key = (kind, size)
    if key not in _fonts:
        for path in _FONT_FILES[kind]:
            if os.path.exists(path):
                _fonts[key] = ImageFont.truetype(path, size)
                break
        else:
            _fonts[key] = ImageFont.load_default()
    return _fonts[key]


def _text_width(font, text):
    try:
        return font.getlength(text)
    except AttributeError:
        return font.getsize(text)[0]


def _fit(font, text, max_w):
    """Shorten text with an ellipsis until it fits max_w pixels."""
    if _text_width(font, text) <= max_w:
        return text
    while text and _text_width(font, text + "...") > max_w:
        text = text[:-1]
    return text.rstrip() + "..."


def _rounded_mask(size, box, r):
    """Mask with a rounded rectangle (Pillow 8.1 has no rounded_rectangle)."""
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    x0, y0, x1, y1 = [int(v) for v in box]
    r = int(min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    d.rectangle((x0 + r, y0, x1 - r, y1), fill=255)
    d.rectangle((x0, y0 + r, x1, y1 - r), fill=255)
    for cx, cy in ((x0, y0), (x1 - 2 * r, y0), (x0, y1 - 2 * r), (x1 - 2 * r, y1 - 2 * r)):
        d.pieslice((cx, cy, cx + 2 * r, cy + 2 * r), 0, 360, fill=255)
    return m


def _vgradient(size, top, bottom):
    w, h = size
    col = Image.new("RGB", (1, h))
    t, b = [int(top[i:i + 2], 16) for i in (1, 3, 5)], [int(bottom[i:i + 2], 16) for i in (1, 3, 5)]
    for y in range(h):
        f = y / max(1, h - 1)
        col.putpixel((0, y), tuple(int(t[i] + (b[i] - t[i]) * f) for i in range(3)))
    return col.resize((w, h))


def _chevron(d, x, y, size, color, width):
    d.line([(x - size / 2, y - size), (x + size / 2, y), (x - size / 2, y + size)], fill=color, width=width, joint="curve")


def _play_icon(d, x, y, s, color, playing):
    if playing:
        d.polygon([(x, y - s), (x + s * 1.6, y), (x, y + s)], fill=color)
    else:
        d.rectangle((x, y - s, x + s * 0.55, y + s), fill=color)
        d.rectangle((x + s * 1.05, y - s, x + s * 1.6, y + s), fill=color)


def _wifi_icon(d, x, y, s, color):
    for i, r in enumerate((s, s * 0.66, s * 0.33)):
        d.arc((x - r, y - r, x + r, y + r), 225, 315, fill=color, width=max(2, int(s / 6)))
    d.ellipse((x - s / 9, y - s / 9, x + s / 9, y + s / 9), fill=color)


def _bt_icon(d, x, y, s, color):
    """Bluetooth rune centered at (x, y), half-height s."""
    w = max(2, int(s / 5))
    d.line([(x - s * 0.5, y - s * 0.45), (x + s * 0.5, y + s * 0.45), (x, y + s), (x, y - s),
            (x + s * 0.5, y - s * 0.45), (x - s * 0.5, y + s * 0.45)], fill=color, width=w, joint="curve")


WIFI_COLORS = {"ipod": "#2C6FD1", "glass": "#FFFFFF", "spotify": "#1DB954"}
BT_BADGE = "#0A3D91"
_icon_cache = {}


def wifi_icon_rgba(height, color):
    """Solid one-color Wi-Fi fan (dot + two bands), smooth edges, transparent bg."""
    key = ("wifi", height, color)
    if key not in _icon_cache:
        k = 4                                   # draw 4x, scale down = anti-aliased
        h = height * k
        w = int(h * 1.3)
        mask = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(mask)
        cx, cy = w / 2, h * 0.86
        for r, fill in ((h * 0.86, 255), (h * 0.66, 0), (h * 0.5, 255), (h * 0.31, 0)):
            d.pieslice((cx - r, cy - r, cx + r, cy + r), 225, 315, fill=fill)
        dot = h * 0.14
        d.ellipse((cx - dot, cy - dot * 1.25, cx + dot, cy + dot * 0.75), fill=255)
        img = Image.new("RGBA", (w, h), color)
        img.putalpha(mask)
        _icon_cache[key] = img.resize((w // k, height), Image.LANCZOS)
    return _icon_cache[key]


def bluetooth_icon_rgba(height):
    """Bluetooth rune in white on a blue rounded badge, transparent bg."""
    key = ("bt", height)
    if key not in _icon_cache:
        k = 4
        h = height * k
        w = int(h * 0.66)
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        badge = _rounded_mask((w, h), (0, 0, w - 1, h - 1), w / 2)
        img.paste(Image.new("RGBA", (w, h), BT_BADGE), (0, 0), badge)
        d = ImageDraw.Draw(img)
        P = lambda x, y: (x * w, y * h)
        d.line([P(0.25, 0.33), P(0.74, 0.65), P(0.5, 0.86), P(0.5, 0.14), P(0.74, 0.35), P(0.25, 0.67)],
               fill="#FFFFFF", width=int(h * 0.075), joint="curve")
        _icon_cache[key] = img.resize((w // k, height), Image.LANCZOS)
    return _icon_cache[key]


def _paste_icon(img, icon, x_right, y_center):
    """Paste an RGBA icon with its right edge at x_right; returns its left x."""
    x = int(x_right - icon.width)
    img.paste(icon, (x, int(y_center - icon.height / 2)), icon)
    return x


def bluetooth_icon_image(height, color, bg):
    """Bluetooth badge flattened onto bg (for the Spotify theme's tkinter header)."""
    icon = bluetooth_icon_rgba(int(height * 0.9))
    img = Image.new("RGB", (icon.width + 4, height), bg)
    img.paste(icon, (2, (height - icon.height) // 2), icon)
    return img


def wifi_icon_image(height, color, bg):
    """Wi-Fi fan flattened onto bg (for the Spotify theme's tkinter header)."""
    icon = wifi_icon_rgba(int(height * 0.8), color)
    img = Image.new("RGB", (icon.width + 4, height), bg)
    img.paste(icon, (2, (height - icon.height) // 2), icon)
    return img


# ---------------------------------------------------------------------------
# iPod theme
# ---------------------------------------------------------------------------
def _ipod_static(W, H, title_h):
    key = ("ipod", W, H)
    if key not in _cache:
        img = Image.new("RGB", (W, H), "#FFFFFF")
        img.paste(_vgradient((W, title_h), "#FDFDFD", "#C9CBCF"), (0, 0))
        d = ImageDraw.Draw(img)
        d.line((0, title_h, W, title_h), fill="#7E8086", width=2)
        # battery (decorative), like the classic title bar
        bw, bh = int(W * 0.075), int(title_h * 0.36)
        bx, by = W - bw - 18, (title_h - bh) // 2
        d.rectangle((bx, by, bx + bw, by + bh), outline="#3A3A3A", width=2)
        d.rectangle((bx + bw + 1, by + bh * 0.3, bx + bw + 5, by + bh * 0.7), fill="#3A3A3A")
        img.paste(_vgradient((bw - 5, bh - 5), "#B7EC7A", "#4E9E22"), (bx + 3, by + 3))
        _cache[key] = img
    return _cache[key].copy()


def render_ipod(size, header, lines, playing, has_wifi, total, page_start, page_size, has_bt=False):
    W, H = size
    title_h = int(H * 0.12)
    img = _ipod_static(W, H, title_h)
    d = ImageDraw.Draw(img)
    title_font = _font("bold", int(title_h * 0.52))
    t = _fit(title_font, header, W * 0.62)
    d.text(((W - _text_width(title_font, t)) / 2, title_h * 0.2), t, font=title_font, fill="#111111")
    if playing is not None:
        _play_icon(d, 20, title_h / 2, title_h * 0.18, "#2F6FD0", playing)
    x = W - int(W * 0.075) - 30
    if has_wifi:
        x = _paste_icon(img, wifi_icon_rgba(int(title_h * 0.46), WIFI_COLORS["ipod"]), x, title_h / 2) - 12
    if has_bt:
        _paste_icon(img, bluetooth_icon_rgba(int(title_h * 0.56)), x, title_h / 2)

    row_h = (H - title_h - 2) / page_size
    scroll = total > page_size
    right = W - (30 if scroll else 0)
    font = _font("bold", int(row_h * 0.46))
    for i, (text, kind, arrow) in enumerate(lines[:page_size]):
        y0 = title_h + 2 + i * row_h
        if kind == LINE_HIGHLIGHT:
            img.paste(_vgradient((int(right), int(row_h) + 1), "#68ADF0", "#2766C8"), (0, int(y0)))
            d.line((0, y0 + row_h, right, y0 + row_h), fill="#1F55A8")
            color = "#FFFFFF"
        else:
            color = "#8A8A8A" if kind == LINE_TITLE else "#000000"
        if not text.strip():
            continue
        label = _fit(font, text, right - 70)
        d.text((16, y0 + (row_h - font.size) / 2 - 3), label, font=font, fill=color)
        if arrow:
            _chevron(d, right - 24, y0 + row_h / 2, row_h * 0.16, color, max(3, int(row_h / 16)))
    if scroll:
        x0, y0, y1 = W - 24, title_h + 8, H - 8
        d.rectangle((x0, y0, W - 8, y1), fill="#FFFFFF", outline="#9A9A9A", width=2)
        thumb_h = max(24, (y1 - y0) * page_size / total)
        ty = y0 + (y1 - y0 - thumb_h) * page_start / max(1, total - page_size)
        img.paste(_vgradient((W - 8 - x0 - 5, int(thumb_h) - 4), "#68ADF0", "#2766C8"), (x0 + 3, int(ty) + 2))
    return img


# ---------------------------------------------------------------------------
# Glass theme
# ---------------------------------------------------------------------------
def _glass_static(W, H, header_box, list_box):
    key = ("glass", W, H)
    if key not in _cache:
        bg = _vgradient((W, H), "#24135F", "#5B2C8F")
        blobs = Image.new("RGB", (W, H), (0, 0, 0))
        mask = Image.new("L", (W, H), 0)
        bd, md = ImageDraw.Draw(blobs), ImageDraw.Draw(mask)
        for (cx, cy, r, color) in ((0.15, 0.2, 0.32, "#FF4FB8"), (0.85, 0.25, 0.3, "#2FD3FF"),
                                   (0.7, 0.85, 0.36, "#8A5CFF"), (0.2, 0.9, 0.28, "#FFB347"),
                                   (0.5, 0.5, 0.2, "#FF6F91")):
            box = (W * cx - H * r, H * cy - H * r, W * cx + H * r, H * cy + H * r)
            bd.ellipse(box, fill=color)
            md.ellipse(box, fill=230)
        bg.paste(blobs, (0, 0), mask)
        bg = bg.filter(ImageFilter.GaussianBlur(int(H * 0.09)))
        frosted = bg.filter(ImageFilter.GaussianBlur(int(H * 0.03)))
        white = Image.new("RGB", (W, H), "#FFFFFF")
        for box, alpha in ((header_box, 70), (list_box, 50)):
            m = _rounded_mask((W, H), box, 26)
            bg.paste(Image.blend(frosted, white, alpha / 255.0), (0, 0), m)
            # thin light border
            edge = Image.new("L", (W, H), 0)
            ImageDraw.Draw(edge).rectangle((0, 0, W, H), fill=0)
            inner = _rounded_mask((W, H), (box[0] + 2, box[1] + 2, box[2] - 2, box[3] - 2), 24)
            border = Image.eval(m, lambda v: v)
            border.paste(0, (0, 0), inner)
            bg.paste(Image.new("RGB", (W, H), "#E9E4FF"), (0, 0), Image.eval(border, lambda v: v * 0.6))
        _cache[key] = bg
    return _cache[key].copy()


def render_glass(size, header, lines, playing, has_wifi, total, page_start, page_size, has_bt=False):
    W, H = size
    m = 12
    header_box = (m, m, W - m, int(H * 0.15))
    list_box = (m, header_box[3] + m, W - m, H - m)
    img = _glass_static(W, H, header_box, list_box)
    d = ImageDraw.Draw(img)
    hh = header_box[3] - header_box[1]
    title_font = _font("bold", int(hh * 0.45))
    t = _fit(title_font, header, W * 0.6)
    tx = (W - _text_width(title_font, t)) / 2
    d.text((tx + 1, header_box[1] + hh * 0.22 + 2), t, font=title_font, fill="#3B1C7A")
    d.text((tx, header_box[1] + hh * 0.22), t, font=title_font, fill="#FFFFFF")
    if playing is not None:
        _play_icon(d, header_box[0] + 22, header_box[1] + hh / 2, hh * 0.16, "#FFFFFF", playing)
    x = header_box[2] - 18
    if has_wifi:
        x = _paste_icon(img, wifi_icon_rgba(int(hh * 0.4), WIFI_COLORS["glass"]), x, header_box[1] + hh / 2) - 12
    if has_bt:
        _paste_icon(img, bluetooth_icon_rgba(int(hh * 0.5)), x, header_box[1] + hh / 2)

    pad = 10
    scroll = total > page_size
    lx0, ly0, lx1, ly1 = list_box[0] + pad, list_box[1] + pad, list_box[2] - pad - (22 if scroll else 0), list_box[3] - pad
    row_h = (ly1 - ly0) / page_size
    font = _font("bold", int(row_h * 0.5))
    for i, (text, kind, arrow) in enumerate(lines[:page_size]):
        y0 = ly0 + i * row_h
        if kind == LINE_HIGHLIGHT:
            pill = (lx0, y0 + 3, lx1, y0 + row_h - 3)
            glow = _rounded_mask((W, H), (pill[0] - 4, pill[1] - 4, pill[2] + 4, pill[3] + 4), 24).filter(ImageFilter.GaussianBlur(6))
            img.paste(Image.new("RGB", (W, H), "#FFFFFF"), (0, 0), Image.eval(glow, lambda v: v * 0.35))
            img.paste(Image.new("RGB", (W, H), "#FFFFFF"), (0, 0), Image.eval(_rounded_mask((W, H), pill, 20), lambda v: v * 0.82))
            color = "#2A1660"
        else:
            color = "#D9D0FF" if kind == LINE_TITLE else "#FFFFFF"
        if not text.strip():
            continue
        label = _fit(font, text, lx1 - lx0 - 60)
        d.text((lx0 + 16, y0 + (row_h - font.size) / 2 - 3), label, font=font, fill=color)
        if arrow:
            _chevron(d, lx1 - 22, y0 + row_h / 2, row_h * 0.14, color, max(3, int(row_h / 16)))
    if scroll:
        x0, x1 = list_box[2] - pad - 12, list_box[2] - pad - 4
        track = (x0, ly0 + 6, x1, ly1 - 6)
        img.paste(Image.new("RGB", (W, H), "#FFFFFF"), (0, 0), Image.eval(_rounded_mask((W, H), track, 4), lambda v: v * 0.25))
        th = max(24, (track[3] - track[1]) * page_size / total)
        ty = track[1] + (track[3] - track[1] - th) * page_start / max(1, total - page_size)
        img.paste(Image.new("RGB", (W, H), "#FFFFFF"), (0, 0), Image.eval(_rounded_mask((W, H), (x0, ty, x1, ty + th), 4), lambda v: v * 0.9))
    return img


RENDERERS = {"ipod": render_ipod, "glass": render_glass}


# ---------------------------------------------------------------------------
# Screens with their own content (News): themed header + background, free body
# ---------------------------------------------------------------------------
# text colors per theme: normal, on the highlight, secondary, secondary on highlight
STYLE = {
    "ipod": {"text": "#000000", "text_hi": "#FFFFFF", "muted": "#6B6B6B", "muted_hi": "#DCE9FB",
             "rule": "#D5D5D5", "placeholder": "#C9D6EA"},
    "glass": {"text": "#FFFFFF", "text_hi": "#2A1660", "muted": "#D9D0FF", "muted_hi": "#5B3FA0",
              "rule": "#8E7BD0", "placeholder": "#6E58B8"},
    "spotify": {"text": "#FFFFFF", "text_hi": "#191414", "muted": "#B3B3B3", "muted_hi": "#0F3D20",
                "rule": "#333333", "placeholder": "#2E2A2A"},
}


def content_box(theme, size):
    """Area below the header that a custom screen can draw in."""
    W, H = size
    if theme == "ipod":
        return (0, int(H * 0.12) + 2, W, H)
    if theme == "glass":
        m, pad = 12, 10
        return (m + pad, int(H * 0.15) + m + pad, W - m - pad, H - m - pad)
    return (0, int(H * 0.12) + 4, W, H)


def render_frame(theme, size, header, playing=None, has_wifi=False, has_bt=False):
    """Header (title, play state, Wi-Fi/Bluetooth icons) and background, no list."""
    if theme in RENDERERS:
        return RENDERERS[theme](size, header, [], playing, has_wifi, 0, 0, 1, has_bt)
    W, H = size
    pal = PALETTES["spotify"]
    img = Image.new("RGB", (W, H), pal["bg"])
    d = ImageDraw.Draw(img)
    title_h = int(H * 0.12)
    f = _font("bold", int(title_h * 0.52))
    t = _fit(f, header, W * 0.62)
    d.text(((W - _text_width(f, t)) / 2, title_h * 0.2), t, font=f, fill=pal["fg"])
    d.line((10, title_h, W - 10, title_h), fill=pal["fg"], width=3)
    if playing is not None:
        _play_icon(d, 20, title_h / 2, title_h * 0.18, pal["fg"], playing)
    x = W - 16
    if has_wifi:
        x = _paste_icon(img, wifi_icon_rgba(int(title_h * 0.46), WIFI_COLORS["spotify"]), x, title_h / 2) - 12
    if has_bt:
        _paste_icon(img, bluetooth_icon_rgba(int(title_h * 0.56)), x, title_h / 2)
    return img


def draw_highlight(img, theme, box):
    """The theme's selected-row look over box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = [int(v) for v in box]
    if theme == "ipod":
        img.paste(_vgradient((x1 - x0, y1 - y0), "#68ADF0", "#2766C8"), (x0, y0))
    elif theme == "glass":
        W, H = img.size
        img.paste(Image.new("RGB", (W, H), "#FFFFFF"), (0, 0),
                  Image.eval(_rounded_mask((W, H), (x0, y0 + 2, x1, y1 - 2), 18), lambda v: v * 0.82))
    else:
        ImageDraw.Draw(img).rectangle((x0, y0, x1, y1), fill=PALETTES["spotify"]["fg"])


def wrap(font, text, max_w, max_lines):
    """Word-wrap text to max_w pixels; the last line gets '...' if it doesn't all fit."""
    words, lines, cur = text.split(), [], ""
    for i, w in enumerate(words):
        test = (cur + " " + w).strip()
        if _text_width(font, test) <= max_w:
            cur = test
            continue
        if cur:
            lines.append(cur)
        cur = w
        if len(lines) == max_lines:
            break
    if len(lines) < max_lines and cur:
        lines.append(cur)
        cur = ""
    used = sum(len(l.split()) for l in lines)
    if used < len(words) and lines:
        lines[-1] = _fit(font, lines[-1] + " " + " ".join(words[used:]), max_w)
    return lines[:max_lines]


def font(kind, size):
    return _font(kind, size)


def render_menu(theme, size, header, lines, playing, has_wifi, total, page_start, page_size, has_bt=False):
    """lines: [(text, line_type, show_arrow)]; playing: None, True or False."""
    return RENDERERS[theme](size, header, lines, playing, has_wifi, total, page_start, page_size, has_bt)


if __name__ == "__main__":
    sample = [("Artists", LINE_HIGHLIGHT, True), ("Albums", LINE_NORMAL, True), ("Songs", LINE_NORMAL, True),
              ("Podcasts", LINE_NORMAL, True), ("Weather", LINE_NORMAL, True), ("Pier Cam", LINE_NORMAL, True)]
    for name in RENDERERS:
        render_menu(name, (640, 480), "Paul's iPod", sample, True, True, 8, 0, 6, has_bt=True).save("/tmp/theme-%s.png" % name)
        print("wrote /tmp/theme-%s.png" % name)
