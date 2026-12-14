"""The typing screen shared by Google, Podcast search, Wi-Fi passwords and Search.

The wheel moves along a row of characters with the current one highlighted,
Select adds it, back (<<) deletes, forward (>>) adds a space, and Play submits. Drawn with
Pillow in the menu theme, like News.
"""
from PIL import ImageDraw

import themes

LETTERS = "abcdefghijklmnopqrstuvwxyz 0123456789?'.,-&"


def _width(d, text, font):
    return d.textlength(text, font=font) if hasattr(d, "textlength") else font.getsize(text)[0]


def hints(submit="search"):
    return ["Wheel: pick a letter   Select: add it",
            "Back: delete   Forward: space   Play: " + submit]


def render(theme, size, title, text, chars, char_index, info, hint_lines=None,
           placeholder="", status=""):
    """title: header; text: what's typed so far; chars: the wheel's characters;
    status: a line above the hints (Searching..., an error, which network)."""
    st = themes.STYLE[theme]
    img = themes.render_frame(theme, size, title, *info)
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = [int(v) for v in themes.content_box(theme, size)]
    pad = 18
    # the text box
    qf = themes.font("regular", 26)
    box = (x0 + pad, y0 + 22, x1 - pad, y0 + 22 + 3 * (qf.size + 8) + 20)
    d.rectangle(box, outline=st["rule"], width=2)
    if not text:
        d.text((box[0] + 12, box[1] + 10), placeholder or "Type here...", font=qf, fill=st["muted"])
    else:
        lines = themes.wrap(qf, text + "_", box[2] - box[0] - 24, 50)
        if len(lines) == 1 and _width(d, lines[0], qf) > box[2] - box[0] - 24:
            # one long word (a password): keep its end in view
            t = text + "_"
            while t and _width(d, t, qf) > box[2] - box[0] - 24:
                t = t[1:]
            lines = [t]
        for i, line in enumerate(lines[-3:]):        # the end of long text stays in view
            d.text((box[0] + 12, box[1] + 10 + i * (qf.size + 8)), line, font=qf, fill=st["text"])
    # the character wheel: current one highlighted, neighbors fading out on each side
    cy = box[3] + 70
    cell = 52
    n = len(chars)
    big = themes.font("bold", 34)
    small = themes.font("regular", 24)
    cx = (x0 + x1) // 2
    themes.draw_highlight(img, theme, (cx - cell // 2 - 6, cy - cell // 2, cx + cell // 2 + 6, cy + cell // 2))
    d = ImageDraw.Draw(img)
    for off in range(-5, 6):
        c = chars[(char_index + off) % n]
        f = big if off == 0 else small
        label = "␣" if c == " " else c
        tw = _width(d, label, f)
        x = cx + off * cell - tw / 2
        if x < x0 + 4 or x + tw > x1 - 4:
            continue
        color = st["text_hi"] if off == 0 else (st["text"] if abs(off) < 3 else st["muted"])
        d.text((x, cy - f.size / 2 - 4), label, font=f, fill=color)
    # status and hints at the bottom
    hf = themes.font("regular", 17)
    lines = list(hint_lines if hint_lines is not None else hints())
    y = y1 - 22 - len(lines) * (hf.size + 8)
    if status:
        sf = themes.font("bold", 20)
        s = status
        while s and _width(d, s, sf) > x1 - x0 - 2 * pad:
            s = s[:-2]
        d.text(((x0 + x1 - _width(d, s, sf)) / 2, y - sf.size - 14), s, font=sf, fill=st["text"])
    for i, h in enumerate(lines):
        d.text(((x0 + x1 - _width(d, h, hf)) / 2, y + i * (hf.size + 8)), h, font=hf, fill=st["muted"])
    return img
