"""Google: type a question with the click wheel, read Gemini's answer.

Answers come from the Gemini API with Google Search grounding, so they cover
current events too. The API key lives in ~/.config/spotifypod/gemini_key (one
line, never in git); get one at https://aistudio.google.com/apikey.

The question and answer screens are drawn with Pillow, like News.
"""
import base64
import itertools
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image, ImageDraw

import features
import themes

MODEL = getattr(features, "GEMINI_MODEL", "gemini-3.5-flash-lite")
API = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
KEY_FILE = os.path.expanduser("~/.config/spotifypod/gemini_key")
CHARS = "abcdefghijklmnopqrstuvwxyz 0123456789?'.,-&"
MAX_QUERY = 80
HISTORY = 8
INSTRUCTIONS = (
    "You answer questions on a tiny 640x480 iPod screen. Reply in plain text only: "
    "no markdown, no asterisks, no bullet symbols, no tables, no links. Be direct and "
    "brief, usually 2 to 5 short sentences and never more than 150 words. If the "
    "question is about current events, prices, scores or weather, use Google Search.")

version = 0              # bumps whenever an answer arrives, so screens redraw
_answers = {}            # question -> {"text", "error", "loading", "sources", "time"}
history = []             # recent questions, newest first


LOG_FILE = os.path.expanduser("~/.cache/spotifypod/gemini.log")


def _log(msg):
    """Failures go to the app's output and to LOG_FILE (the app started at boot
    has no log of its own)."""
    print(msg)
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def has_key():
    return bool(_key())


def _key():
    try:
        with open(KEY_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def answer(question, retry=False):
    """The answer record for question; starts fetching it if needed (and again
    after a failure when retry is set)."""
    global version
    q = question.strip()
    rec = _answers.get(q)
    if rec is not None and q.startswith("voice:"):
        if retry and rec.get("error") and not rec["loading"] and (rec.get("audio") or rec.get("question")):
            rec.update(error="", loading=True)      # ask again with the kept recording
            version += 1
            threading.Thread(target=_fetch, args=(q, rec), daemon=True).start()
        return rec
    if rec is None or (retry and rec.get("error") and not rec["loading"]):
        rec = _answers[q] = {"text": "", "error": "", "loading": True, "sources": [], "time": time.time()}
        if q in history:
            history.remove(q)
        history.insert(0, q)
        del history[HISTORY:]
        version += 1
        threading.Thread(target=_fetch, args=(q, rec), daemon=True).start()
    return rec


_voice_ids = itertools.count(1)

def ask_audio(wav):
    """Ask a spoken question (WAV bytes). Returns the record's key; the record's
    "question" fills in with what Gemini heard."""
    global version
    key = "voice:%d" % next(_voice_ids)
    rec = _answers[key] = {"text": "", "error": "", "loading": True, "sources": [], "time": time.time(),
                           "question": "", "audio": wav}
    version += 1
    threading.Thread(target=_fetch, args=(key, rec), daemon=True).start()
    return key


def _post(body, timeout=40):
    """POST to Gemini; one retry after a network hiccup (Wi-Fi shares the radio
    with Bluetooth on the Pi Zero, so a request can drop right after the mic closes)."""
    req = urllib.request.Request(API % MODEL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "x-goog-api-key": _key(), "User-Agent": "spotifypod"})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, OSError) as e:
            _log("gemini request failed (attempt %d): %s: %s" % (attempt, type(e).__name__, e))
            if attempt == 2:
                raise
            time.sleep(1.5)


def transcribe(wav):
    """The words in a spoken search (WAV bytes) as text, or raises."""
    body = {"contents": [{"role": "user", "parts": [
        {"text": "Transcribe this spoken search query. Reply with only the words, no quotes or punctuation at the end."},
        {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode()}}]}],
        "generationConfig": {"maxOutputTokens": 100}}
    data = _post(body, timeout=30)
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    text = " ".join("".join(p.get("text", "") for p in parts).split()).strip().strip('".')
    if not text:
        raise RuntimeError("Didn't catch that.")
    return text


# --- Our own web lookup, for when Gemini's search tool isn't available ------------
# (On a free key Gemini's google_search tool has no quota.) Google News RSS gives
# recent headlines and Wikipedia gives background; both are public and keyless.
_grounding_off_until = 0.0


def _get_url(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "spotifypod/1.0 (iPod; personal use)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _news_results(q, limit=6):
    import xml.etree.ElementTree as ET
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    root = ET.fromstring(_get_url(url))
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        src = (item.findtext("source") or "").strip()
        date = (item.findtext("pubDate") or "")[:16]
        if title:
            out.append("- %s (%s, %s)" % (title, src or "news", date))
        if len(out) >= limit:
            break
    return out


def _wiki_results(q):
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "list": "search", "srsearch": q, "srlimit": 3, "format": "json"})
    hits = json.loads(_get_url(url)).get("query", {}).get("search", [])
    if not hits:
        return []
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1, "redirects": 1,
         "titles": hits[0]["title"], "format": "json"})
    pages = json.loads(_get_url(url)).get("query", {}).get("pages", {})
    extract = " ".join((next(iter(pages.values()), {}).get("extract") or "").split())[:1200]
    out = ["- %s: %s" % (hits[0]["title"], extract)] if extract else []
    for h in hits[1:]:
        out.append("- %s: %s" % (h["title"], re.sub(r"<[^>]+>", "", h.get("snippet", ""))))
    return out


def web_lookup(q):
    """(context text, source names) from Google News and Wikipedia, fetched in parallel."""
    found = {}

    def run(name, fn):
        try:
            found[name] = fn(q)
        except Exception as e:
            _log("lookup %s failed for %r: %s: %s" % (name, q[:40], type(e).__name__, e))
    threads = [threading.Thread(target=run, args=(n, f), daemon=True)
               for n, f in (("Google News", _news_results), ("Wikipedia", _wiki_results))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    blocks, names = [], []
    for name in ("Google News", "Wikipedia"):
        if found.get(name):
            blocks.append("%s:\n%s" % (name, "\n".join(found[name])))
            names.append(name)
    return "\n\n".join(blocks), names


def _fetch(q, rec):
    global version, _grounding_off_until
    today = time.strftime("Today is %A, %B %d, %Y. ")
    try:
        if not _key():
            raise RuntimeError("No Gemini API key on the iPod yet.")
        if rec.get("audio"):                     # spoken: find out what was asked first
            rec["question"] = transcribe(rec["audio"])
            rec["audio"] = None
            version += 1
        question = rec.get("question") or q
        body = {"systemInstruction": {"parts": [{"text": today + INSTRUCTIONS}]},
                "contents": [{"role": "user", "parts": [{"text": question}]}],
                "generationConfig": {"maxOutputTokens": 1024}}
        data, sources, note = None, [], ""
        if time.time() > _grounding_off_until:
            try:
                data = _post(dict(body, tools=[{"google_search": {}}]))
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise
                _grounding_off_until = time.time() + 3600    # don't keep asking for an hour
        if data is None:
            context, sources = web_lookup(question)
            if context:
                prompt = ("Search results gathered just now (they may be incomplete):\n\n%s\n\n"
                          "Question: %s\n\nUse the results for anything recent or time-sensitive, and your "
                          "own knowledge for the rest. Never say you can't search or lack real-time access: "
                          "if the results don't cover it, give your best answer and say how current it is."
                          % (context, question))
                body["contents"] = [{"role": "user", "parts": [{"text": prompt}]}]
            else:
                note = "\n\n(Couldn't look this up on the web, so it may be out of date.)"
            data = _post(body)
        else:
            chunks = ((data.get("candidates") or [{}])[0].get("groundingMetadata") or {}).get("groundingChunks") or []
            sources = [c["web"].get("title", "") for c in chunks if c.get("web")][:4]
        cand = (data.get("candidates") or [{}])[0]
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text.strip():
            reason = cand.get("finishReason") or (data.get("promptFeedback") or {}).get("blockReason")
            raise RuntimeError("No answer came back%s." % (" (%s)" % reason.lower() if reason else ""))
        rec["text"] = clean(text) + note
        rec["sources"] = sources
    except urllib.error.HTTPError as e:
        _log("gemini HTTP %d for %r: %s" % (e.code, q[:40], e.read()[:200]))
        rec["error"] = {400: "Gemini didn't accept the request.",
                        401: "The Gemini API key was refused.",
                        403: "The Gemini API key was refused.",
                        429: "Gemini's free limit is used up for now. Try again later."
                        }.get(e.code, "Gemini error %d." % e.code)
    except (urllib.error.URLError, OSError) as e:
        _log("gemini unreachable for %r: %s: %s" % (q[:40], type(e).__name__, e))
        reason = getattr(e, "reason", e)
        rec["error"] = "Couldn't reach Gemini (%s). Press play to try again." % (str(reason)[:60] or "no network")
    except Exception as e:
        _log("gemini failed for %r: %s: %s" % (q[:40], type(e).__name__, e))
        rec["error"] = str(e) or "Something went wrong."
    rec["loading"] = False
    version += 1


def clean(text):
    """Strip markdown the model may add anyway."""
    t = text.replace("\r", "")
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"(?<!\w)[*_](.+?)[*_](?!\w)", r"\1", t)
    t = re.sub(r"^#+\s*", "", t, flags=re.M)
    t = re.sub(r"^\s*[*-]\s+", "• ", t, flags=re.M)
    t = re.sub(r"\[(.+?)\]\(.+?\)", r"\1", t)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# --- Drawing -------------------------------------------------------------------
def _char_label(c):
    return "space" if c == " " else c


def render_query(theme, size, query, char_index, info, status="", listening=False):
    """The question being typed (the shared typing screen). With nothing typed,
    play speaks the question instead."""
    import text_entry
    if not has_key():
        status = "No Gemini API key on the iPod yet."
    if listening:
        return text_entry.render(theme, size, "Google", "", CHARS, char_index, info,
                                 ["Play: done   Menu: cancel"], "Listening... speak now", status)
    hints = text_entry.hints("ask" if query.strip() else "speak")
    return text_entry.render(theme, size, "Google", query, CHARS, char_index, info,
                             hints, "Ask anything, or press play to speak", status)


def answer_layout(theme, size, question, rec):
    """Question and answer as one tall transparent image; the page scrolls it."""
    st = themes.STYLE[theme]
    x0, y0, x1, y1 = themes.content_box(theme, size)
    w = int(x1 - x0)
    pad = 18
    qf = themes.font("bold", 24)
    bf = themes.font("regular", 21)
    mf = themes.font("regular", 15)
    if question.startswith("voice:"):
        question = rec.get("question") or ("Listening back..." if rec["loading"] else "Voice question")
        question = "\u201c" + question + "\u201d"
    head = themes.wrap(qf, question[:1].upper() + question[1:], w - 2 * pad, 6)
    if rec["loading"]:
        paras = ["Asking Gemini..."]
    elif rec["error"]:
        paras = [rec["error"]]
        if not has_key():
            paras.append("Put a key from aistudio.google.com/apikey in ~/.config/spotifypod/gemini_key.")
        paras.append("Press play to try again.")
    else:
        paras = [p for p in rec["text"].split("\n") if p.strip()]
    body = []
    for p in paras:
        if body:
            body.append(None)
        body += themes.wrap(bf, p, w - 2 * pad, 400)
    src = []
    if rec["sources"]:
        src = themes.wrap(mf, "Sources: " + ", ".join(s for s in rec["sources"] if s), w - 2 * pad, 4)
    line_h, gap = bf.size + 8, 10
    height = (pad + len(head) * (qf.size + 6) + 18 + sum(gap if l is None else line_h for l in body)
              + (16 + len(src) * (mf.size + 5) if src else 0) + 40)
    layer = Image.new("RGBA", (w, max(height, int(y1 - y0))), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    y = pad
    for line in head:
        d.text((pad, y), line, font=qf, fill=st["text"])
        y += qf.size + 6
    y += 6
    d.line((pad, y, w - pad, y), fill=st["rule"], width=2)
    y += 12
    color = st["muted"] if rec["loading"] or rec["error"] else st["text"]
    for line in body:
        if line is None:
            y += gap
            continue
        d.text((pad, y), line, font=bf, fill=color)
        y += line_h
    if src:
        y += 16
        for line in src:
            d.text((pad, y), line, font=mf, fill=st["muted"])
            y += mf.size + 5
    return layer


def render_answer(theme, size, layer, offset, info):
    img = themes.render_frame(theme, size, "Google", *info)
    x0, y0, x1, y1 = [int(v) for v in themes.content_box(theme, size)]
    view = layer.crop((0, offset, layer.width, offset + (y1 - y0)))
    img.paste(view, (x0, y0), view)
    if layer.height > y1 - y0:                       # thin scroll indicator
        d = ImageDraw.Draw(img)
        track = y1 - y0
        bar = max(30, track * track / layer.height)
        by = y0 + (track - bar) * offset / max(1, layer.height - track)
        d.rectangle((x1 - 5, by, x1 - 1, by + bar), fill=themes.STYLE[theme]["muted"])
    return img


if __name__ == "__main__":
    import sys
    q = " ".join(a for a in sys.argv[1:] if not a.startswith("--")) or "what is the tallest mountain"
    if "--preview" in sys.argv:
        render_query("ipod", (640, 480), "who won the world", 4, (True, True, True)).save("/tmp/google_query.png")
    rec = answer(q)
    while rec["loading"]:
        time.sleep(0.5)
    print(rec["error"] or rec["text"])
    print("sources:", rec["sources"])
    if "--preview" in sys.argv:
        layer = answer_layout("ipod", (640, 480), q, rec)
        render_answer("ipod", (640, 480), layer, 0, (True, True, True)).save("/tmp/google_answer.png")
