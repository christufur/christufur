#!/usr/bin/env python3
"""Draws the animated SVGs into dist/ from live GitHub stats and weather. Standard library only.

  python3 build.py            fetch, then draw
  python3 build.py --offline  redraw with what the last run fetched

Edit PROJECTS / MORE to change the words. Each project's animation is the function named in "art".
"""
import base64, json, math, os, random, struct, sys, textwrap, urllib.request, zlib
from datetime import datetime
from html import escape
from pathlib import Path

import scene

ROOT = Path(__file__).parent
USER = "christufur"
PROJECTS = [
    dict(repo="plinth", title="plinth", chip="in progress", art="plinth",
         blurb="gapless playback, smart playlists, synced lyrics and youtube audio import.",
         stack="tauri 2 · svelte 5 · typescript · rust"),
    dict(repo="PantryAI", title="pantry.ai", chip="1st place", art="pantry",
         blurb="snap your fridge, get a plan. gemini vision finds what you have, then builds recipes and meal plans.",
         stack="next.js · typescript · sqlite · gemini"),
    dict(repo="AggieMarket", title="aggiemarket", chip="live", art="aggie",
         blurb="campus marketplace for nmsu students: buy, sell, offer services and post events.",
         stack="expo · react 19 · bun · elysia · aws"),
    dict(repo="MazzyMoney", title="mazzy money", chip="in progress", art="mazzy",
         blurb="personal finance app. syncs bank accounts through plaid and sorts transactions into categories.",
         stack="react · node · postgresql · plaid"),
    dict(repo="DataDorks26", title="data dorks", chip="2nd place", art="dorks",
         blurb="2nd place in the 2026 cahsi data analytics challenge. sorts network traffic into 36 classes, benign or attack.",
         stack="python · lightgbm · scikit-learn"),
]
MORE = [
    dict(repo="christufur.github.io", title="christuphor.dev", blurb="my personal site"),
    dict(repo="Tottenham-Shot-Map", title="tottenham shot map", blurb="spurs shots, sized by chance quality"),
    dict(repo="homebrew-plinth", title="homebrew-plinth", blurb="brew install --cask christufur/plinth/plinth"),
]

THEMES = {
    "dark": dict(bg="#0b0b0c", line="#1f2023", ink="#e8e8ea", dim="#8a8c92", faint="#3a3b40", accent="#e2bd6b",
                 pal=["#76a3ed", "#8988ec", "#b488e7", "#e088ce", "#ed9183", "#e2bd6b"]),
    "light": dict(bg="#fafafa", line="#e5e5e7", ink="#121214", dim="#656770", faint="#c4c5ca", accent="#b3470b",
                  pal=["#7a4fb0", "#a8438f", "#c93d5e", "#cf4a22", "#d9700f", "#c98a04"]),
}
GLYPHS = json.loads((ROOT / "data/glyphs.json").read_text())
SCENES = json.loads((ROOT / "data/mountains.json").read_text())
ADV = 606  # every glyph is this wide, in 1/1000 em


def stamp(r, fx, fy):
    """Coverage (0-255) of one dot of radius r pixels, centred at (fx, fy) inside its first pixel."""
    lo, hi = math.floor(min(fx, fy) - r), math.ceil(max(fx, fy) + r)
    sub = [(k + .5) / 4 for k in range(4)]
    cells = [(x, y, sum((x + a - fx) ** 2 + (y + b - fy) ** 2 <= r * r for a in sub for b in sub)) for y in range(lo, hi + 1) for x in range(lo, hi + 1)]
    return [(x, y, n * 255 // 16) for x, y, n in cells if n]


def dot_image(layers, scale, attr=""):
    """Bake dots into one small PNG. Repainting that is far cheaper for a phone than redrawing thousands of dots."""
    pad = max(r for _, r, _ in layers) + 1
    xs, ys = [x for p, _, _ in layers for x, _ in p], [y for p, _, _ in layers for _, y in p]
    x0, y0 = math.floor(min(xs) - pad), math.floor(min(ys) - pad)
    w, h = math.ceil(max(xs) + pad) - x0, math.ceil(max(ys) + pad) - y0
    W, H, stamps = w * scale, h * scale, {}
    px = bytearray(W * H * 4)
    for pts, r, color in layers:
        rgb = bytes.fromhex(color[1:])
        for x, y in pts:
            X, Y = (x - x0) * scale, (y - y0) * scale
            ix, iy = math.floor(X), math.floor(Y)
            key = (r, round(X - ix, 1), round(Y - iy, 1))
            if key not in stamps: stamps[key] = stamp(r * scale, *key[1:])
            for dx, dy, a in stamps[key]:
                o = ((iy + dy) * W + ix + dx) * 4
                if a >= px[o + 3]: px[o:o + 4] = rgb + bytes([a])
    raw = b"".join(b"\0" + px[y * W * 4:(y + 1) * W * 4] for y in range(H))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    return f'<image x="{x0}" y="{y0}" width="{w}" height="{h}" {attr} href="data:image/png;base64,{base64.b64encode(png).decode()}"/>'


class Svg:
    """Text is drawn as outlines, so it looks the same everywhere with no font to load.

    An svg in a README is repainted whole on every animation frame, so motion here runs on a slow shared
    tick (see flip) and dots are baked into images. Smooth 60fps easing would cost several times the battery.
    """
    def __init__(self, w, h, theme, label, card=True):
        self.w, self.h, self.label, self.used, self.css, self.body = w, h, label, {}, [], []
        self.__dict__.update(THEMES[theme])
        self.theme, self.rnd = theme, random.Random(3)
        self.card = card
        self.view = (0, 0, w, h)  # dots outside this are dropped

    def add(self, s): self.body.append(s)
    def style(self, s): self.css.append(s)

    def flip(self, name, seconds, fps, fn):
        """A flipbook: fn(progress 0-1) gives the css at each tick, held until the next. Unchanged ticks cost nothing."""
        n, last, out = round(seconds * fps), None, []
        for i in range(n):
            v = fn(i / n)
            if v != last: out.append(f"{100 * i / n:.5g}%{{{v}}}")
            last = v
        self.css.append(f"@keyframes {name}{{{''.join(out)}}}.{name}{{animation:{name} {seconds}s step-end infinite both}}")

    def text(self, x, y, s, size=13, fill=None, weight=400, attr=""):
        k, uses = size / 1000, []
        for i, ch in enumerate(s):
            if ch == " ": continue
            key = f"{'b' if weight == 500 else 'g'}{ord(ch)}"
            self.used[key] = GLYPHS[str(weight)][ch]
            uses.append(f'<use href="#{key}" x="{i * ADV}"/>')
        self.add(f'<g {attr}><g transform="translate({x:g} {y:g}) scale({k:g} {-k:g})" fill="{fill or self.ink}">{"".join(uses)}</g></g>')
        return x + len(s) * ADV * k

    def dots(self, pts, r, fill, attr=""):
        x0, y0, x1, y1 = self.view
        if not attr: pts = [(x, y) for x, y in pts if x0 < x < x1 and y0 < y < y1]
        if pts: self.body.append((pts, r, fill, attr))

    def paint(self):
        out, run, scale = [], [], 2 if self.w > 500 else 3
        for item in self.body + [""]:
            if isinstance(item, tuple) and not item[3]:
                run.append(item[:3])  # still dots drawn one after another share an image
                continue
            if run: out.append(dot_image(run, scale)); run = []
            out.append(dot_image([item[:3]], scale, item[3]) if isinstance(item, tuple) else item)
        return "".join(out)

    def render(self):
        defs = "".join(f'<path id="{k}" d="{d}"/>' for k, d in sorted(self.used.items()))
        frame = lambda fill, stroke: f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="7.5" fill="{fill}" stroke="{stroke}"/>'
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-label="{escape(self.label)}">'
                f'<title>{escape(self.label)}</title><style>{"".join(self.css)}@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>'
                f'<defs>{defs}</defs>' + (frame(self.bg, self.line) if self.card else "") + self.paint() + (frame("none", self.line) if self.card else "") + "</svg>\n")


def width(s, size): return len(s) * ADV * size / 1000

# ---------- project art: each draws into the top of its card ----------

def art_plinth(s, w, h):
    """A dotted record turns on its plinth while the description plays as synced lyrics."""
    s.text(32, 42, "● now playing", 13, s.dim)
    fade = lambda t: 1 if t < .3 else round(max(.28, 1 - (t - .3) * 9), 2) if t < .92 else round(min(1, .28 + (t - .92) * 10), 2)
    s.flip("ly", 9, 8, lambda t: f"opacity:{fade(t)}")
    s.style("@keyframes spin{to{transform:rotate(360deg)}}.rec{transform-origin:640px 104px;animation:spin 9s steps(72) infinite}"
            "@keyframes bar{from{transform:scaleX(0)}to{transform:scaleX(1)}}.bar{transform-origin:32px 0;animation:bar 9s steps(72) infinite}")
    for i, line in enumerate(["an offline music player", "for the files", "you already own."]):
        s.text(32, 82 + i * 34, line, 26, weight=500, attr=f'class="ly" style="animation-delay:{i * 3 - 9}s"')
    # equalizer: a fixed dot grid, with covers sliding up and down over each column
    cols, rows, gap, x0, y0 = 68, 7, 6, 35, 176
    for r in range(rows):
        s.dots([(x0 + c * gap, y0 + r * gap) for c in range(cols)], 1.9, s.pal[min(5, r)])
    for v, n in enumerate((8, 10, 12, 14)):  # levels jump a whole dot at a time, four times a second
        level = [round((rows - 1) * (.5 + .32 * math.sin(2 * math.pi * k / n) + .3 * (s.rnd.random() - .5))) for k in range(n)]
        s.flip(f"e{v}", n / 4, 4, lambda t: f"transform:translateY({-gap * level[round(t * n)]}px)")
    group = [s.rnd.randrange(12) for _ in range(cols)]
    for k in range(12):  # covers that move together are one shape
        d = "".join(f"M{x0 + c * gap - 3} {y0 - 45}h6v{42 + (rows - 1) * gap}h-6z" for c in range(cols) if group[c] == k)
        s.add(f'<path class="e{k % 4}" d="{d}" fill="{s.bg}" transform="translate(0 {-(2 + k % 4) * gap})" style="animation-delay:{-(k * 5 % 14) / 4:g}s"/>')
    # text sits above the covers' travel, so repaint it after them
    s.body = s.body[4:] + s.body[:4]
    s.add(f'<rect x="32" y="226" width="408" height="2" fill="{s.line}"/><rect class="bar" x="32" y="226" width="408" height="2" fill="{s.accent}"/>')
    # record
    s.add('<g class="rec">')
    for i, r in enumerate(range(34, 89, 6)):
        n = round(2 * math.pi * r / 6)
        lit, dark = [], []
        for k in range(n):
            a = 2 * math.pi * k / n
            p = (round(640 + r * math.cos(a), 1), round(104 + r * math.sin(a), 1))
            (lit if math.cos(2 * a - .4) > .55 else dark).append(p)
        s.dots(dark, 1.6, s.faint)
        s.dots(lit, 1.8, s.pal[i * 6 // 10])
    s.add(f'<circle cx="640" cy="104" r="25" fill="{s.accent}"/><circle cx="640" cy="104" r="3.5" fill="{s.bg}"/><circle cx="654" cy="104" r="2.5" fill="{s.bg}"/></g>')
    s.add(f'<path d="M752 26V84L706 142" fill="none" stroke="{s.ink}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
          f'<circle cx="752" cy="26" r="8" fill="{s.ink}"/><path d="M711 135l-10 13" stroke="{s.ink}" stroke-width="8"/>')
    s.dots([(x, y) for y in range(208, 232, 6) for x in range(532 - (y - 208) // 6 * 6, 750 + (y - 208) // 6 * 6, 6)], 1.6, s.dim)


FOOD = {
    "milk 2d": (0, """
...######...
...######...
..########..
.##########.
.##########.
.#oooooooo#.
.#o#oo#o#o#.
.#oooooooo#.
.##########.
.##########.
.##########.
.##########."""),
    "apple 5d": (3, """
......oo....
.....oo.....
..###.o###..
.##########.
############
############
############
############
.##########.
.##########.
..###..###..
............"""),
    "carrot 9d": (5, """
.......o.oo.
........oo.o
......##.ooo
.....####oo.
....######..
...######...
..#####.....
..####......
.###........
.##.........
#...........
............"""),
}

def art_pantry(s, w, h):
    """A scan line crosses the shelf; each item it passes is boxed and given an expiry."""
    s.flip("scan", 8, 15, lambda t: f"transform:translateX({round(352 * min(1, t / .36))}px);opacity:{int(t < .37)}")
    s.flip("hit", 8, 15, lambda t: f"opacity:{0 if t >= .77 else .5 if t < .01 or t > .76 else 1}")
    s.dots([(x, 142) for x in range(24, 380, 6)], 1.3, s.dim)
    s.dots([(x, 148) for x in range(27, 380, 6)], 1.3, s.faint)
    for i, (label, (hue, art)) in enumerate(FOOD.items()):
        x0, y0 = 48 + i * 122, 76 if i != 2 else 80
        rows = art.strip().split("\n")
        for ch, color in (("#", s.pal[hue]), ("o", s.ink)):
            s.dots([(x0 + c * 5.4, y0 + r * 5.4) for r, row in enumerate(rows) for c, v in enumerate(row) if v == ch], 2.2, color)
        delay = round((x0 + 40) / 352 * 2.88 * 15) / 15 - 8  # when the scan line reaches it
        l, t, r, b = x0 - 12, 62, x0 + 71, 152
        s.add(f'<g class="hit" style="animation-delay:{delay:.4f}s">')
        s.add(f'<path d="M{l + 10} {t}H{l}V{b}H{l + 10}M{r - 10} {t}H{r}V{b}H{r - 10}" fill="none" stroke="{s.accent}" stroke-width="2"/>')
        s.text((l + r) / 2 - width(label, 13) / 2, 48, label, 13, weight=500)
        s.add("</g>")
    s.add(f'<g class="scan" opacity="0"><rect x="6" y="26" width="18" height="136" fill="{s.accent}" opacity=".14"/><rect x="23" y="26" width="2" height="136" fill="{s.accent}"/></g>')


def art_aggie(s, w, h):
    """A sale being arranged over the marketplace's live chat."""
    s.flip("bob", .9, 10, lambda t: f"transform:translateY({-4 if .1 < t < .5 else 0}px)")
    # each number is the moment a message lands, as a % of the 10s loop; they all clear together at 96%
    chat = [(0, "is the desk still available?", 0), (1, "yep! $40", 20), (0, "meet at the library?", 34), (1, "deal", 52)]
    loop = "10s step-end -7s infinite both"  # starts late in the loop, so the whole chat is there on load
    for i, (me, msg, at) in enumerate(chat):
        y = 18 + i * 38
        bw = width(msg, 14) + 26
        x = w - 22 - bw if me else 22
        if me:  # typing dots hold the reply's place until it lands
            s.style(f"@keyframes t{i}{{0%{{opacity:0}}{at - 12}%{{opacity:1}}{at}%{{opacity:0}}}}")
            s.add(f'<g opacity="0" style="animation:t{i} {loop}"><rect x="{w - 78}" y="{y}" width="56" height="30" rx="15" fill="{s.line}"/><g fill="{s.dim}">'
                  + "".join(f'<circle cx="{w - 62 + k * 12}" cy="{y + 16}" r="3" class="bob" style="animation-delay:{k * .2 - .9:.1f}s"/>' for k in range(3)) + "</g></g>")
        if at:
            s.style(f"@keyframes m{i}{{0%{{opacity:0;transform:translateY(8px)}}{at}%{{opacity:.5;transform:translateY(5px)}}{at + 1}%{{opacity:.8;transform:translateY(2px)}}{at + 2}%{{opacity:1;transform:none}}96%{{opacity:.5}}97%{{opacity:0}}}}")
        s.add(f'<g{f""" style="animation:m{i} {loop}" """ if at else ""}><rect x="{x:g}" y="{y}" width="{bw:g}" height="30" rx="15" fill="{s.pal[3] if me else s.line}"/>')
        s.text(x + 13, y + 20, msg, 14, s.bg if me else s.ink, 500 if me else 400)
        s.add("</g>")


def art_mazzy(s, w, h):
    """Spending bars that grow coin by coin as transactions are sorted in."""
    def coin(t):
        fall = min(1, t * 10 / .6)
        return f"opacity:{0 if t >= .9 else .5 if t > .89 else 1};transform:translateY({round(-150 * (1 - fall ** 2))}px)"
    s.flip("coin", 10, 12, coin)
    cats = [("rent", 14), ("food", 12), ("gas", 6), ("bills", 9), ("fun", 7), ("save", 10)]
    coins = []
    for i, (name, n) in enumerate(cats):
        cx = 48 + i * 61
        s.text(cx - width(name, 13) / 2, 169, name, 13, s.ink)
        top = 150 - math.ceil(n / 2) * 16
        s.add(f'<rect x="{cx - 19}" y="{top - 3}" width="38" height="{153 - top}" rx="4" fill="{s.pal[i]}" opacity=".28"/>')  # the bar itself never leaves
        coins += [(k // 2 + s.rnd.random() * 1.5, cx - 8 + (k % 2) * 16, 140 - (k // 2) * 16, s.pal[i]) for k in range(n)]
    for i, (_, x, y, color) in enumerate(sorted(coins)):  # starts mid-loop, with every bar full
        s.add(f'<circle class="coin" cx="{x}" cy="{y}" r="6.6" fill="{color}" style="animation-delay:{round(i * .6) / 12 - 14:.4f}s"/>')


DIGITS = {"0": "01110 10001 10011 10101 11001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
          "3": "11111 00010 00100 00010 00001 10001 01110", "2": "01110 10001 00001 00010 00100 01000 11111",
          "8": "01110 10001 10001 01110 10001 10001 01110", ".": "0 0 0 0 0 0 1"}

def art_dorks(s, w, h):
    """Traffic noise settles into the best leaderboard score."""
    def fly(t):  # out for a moment, home for most of the loop
        t = min(1, max(0, (t - .04) / .16)) if t < .8 else 1 - min(1, (t - .8) / .16)
        out = round(1 - t * t * (3 - 2 * t), 3)
        return f"transform:translate(calc(var(--x)*{out:g}),calc(var(--y)*{out:g}));opacity:{1 - .65 * out:.2f}"
    s.flip("fly", 9, 10, fly)
    s.dots([(x, y) for y in range(14, 180, 10) for x in range(14, w - 8, 10)], .9, s.faint)
    gap, pts, x = 10, [], 0
    for ch in "0.9328":
        rows = DIGITS[ch].split()
        pts += [(x + c, r) for r, row in enumerate(rows) for c, v in enumerate(row) if v == "1"]
        x += len(rows[0]) + 1
    x0 = round((w - (x - 2) * gap) / 20) * 10 + 4
    for cx, cy in pts:
        px, py = x0 + cx * gap, 44 + cy * gap
        s.add(f'<circle class="fly" cx="{px}" cy="{py}" r="4" fill="{s.pal[min(5, cx * 6 // x)]}" '
              f'style="--x:{s.rnd.randint(14, w - 14) - px}px;--y:{s.rnd.randint(14, 170) - py}px;animation-delay:{round(cx * .3) / 10 - 12:.1f}s"/>')
    label = "best macro-f1 across 36 classes"
    lw = width(label, 13)
    s.add(f'<rect x="{w / 2 - lw / 2 - 8:g}" y="136" width="{lw + 16:g}" height="24" fill="{s.bg}"/>')
    s.text(w / 2 - lw / 2, 152, label, 13, s.dim)

# ---------- cards ----------

def star(s, x, y, r=6):
    pts = " ".join(f"{x + (r if k % 2 == 0 else r * .42) * math.sin(k * math.pi / 5):.1f},{y - (r if k % 2 == 0 else r * .42) * math.cos(k * math.pi / 5):.1f}" for k in range(10))
    s.add(f'<polygon points="{pts}" fill="{s.accent}"/>')


def when(iso):
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f"{d:%b} {d.day}, {d.year}".lower()


def card(p, stats, theme, wide=False, stacked=False):
    w, art_h = (804, 244) if wide else (400, 420 if stacked else 184)
    lines = textwrap.wrap(p["blurb"], 90 if wide else 44)
    h = art_h + (120 if wide else 162)
    assert len(lines) <= (1 if wide else 3), p["title"]
    s = Svg(w, h, theme, f'{p["title"]}: {p["blurb"]}')
    if stacked: s.view = (0, 0, 804, 300)
    globals()["art_" + p["art"]](s, w, art_h)
    if stacked:  # plinth on a phone: the record goes under the lyrics
        cut = s.body.index('<g class="rec">')
        s.body = ['<g transform="translate(-9 0) scale(.9)">', *s.body[:cut], '</g><g transform="translate(-350 210) scale(.86)">', *s.body[cut:], "</g>"]
    pad = 32 if wide else 20
    s.add(f'<path d="M0 {art_h}H{w}" stroke="{s.line}"/>')
    y = art_h + 30
    s.text(pad, y, p["title"], 18, weight=500)
    cw = width(p["chip"], 12) + 18
    on = p["chip"] in ("live", "1st place", "2nd place")
    s.add(f'<rect x="{w - pad - cw:g}" y="{y - 15}" width="{cw:g}" height="21" rx="10.5" fill="{s.ink if on else "none"}" stroke="{s.ink if on else s.dim}"/>')
    s.text(w - pad - cw + 9, y, p["chip"], 12, s.bg if on else s.ink)
    for i, line in enumerate(lines):
        s.text(pad, y + 25 + i * 18, line, 13.4)
    s.text(pad, h - 42 if not wide else y + 47, p["stack"], 12.5, s.dim)
    y = h - 17
    x = s.text(pad, y, "[code]", 12.5) + 16
    if stats["stars"]:
        star(s, x + 5, y - 4.5)
        x = s.text(x + 15, y, str(stats["stars"]), 12.5) + 16
    if stats["forks"]:
        x = s.text(x, y, f'{stats["forks"]} fork{"s" * (stats["forks"] != 1)}', 12.5, s.dim)
    pushed = "pushed " + when(stats["pushed"])
    s.text(w - pad - width(pushed, 12.5), y, pushed, 12.5, s.dim)
    return s


def row(p, stats, theme, phone=False):
    if phone:
        s = Svg(400, 70, theme, f'{p["title"]}: {p["blurb"]}')
        s.text(20, 30, p["title"], 16, weight=500)
        s.text(20, 52, p["blurb"], 13.4, s.dim)
        pushed = when(stats["pushed"])
        s.text(380 - width(pushed, 12.5), 30, pushed, 12.5, s.dim)
        return s
    s = Svg(804, 60, theme, f'{p["title"]}: {p["blurb"]}')
    s.text(20, 26, p["title"], 15, weight=500)
    s.text(20, 46, p["blurb"], 13, s.dim)
    pushed = when(stats["pushed"])
    x = 784 - width(pushed, 12.5)
    s.text(x, 35, pushed, 12.5, s.dim)
    if stats["stars"]:
        n = str(stats["stars"])
        x -= width(n, 12.5) + 18
        s.text(x, 35, n, 12.5)
        star(s, x - 11, 30.5)
    return s


def fetch():
    req = urllib.request.Request(f"https://api.github.com/users/{USER}/repos?per_page=100",
                                 headers={"User-Agent": "profile-readme", "Accept": "application/vnd.github+json"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=30) as r:
        repos = {x["name"]: x for x in json.load(r)}
    return {p["repo"]: dict(stars=repos[p["repo"]]["stargazers_count"], forks=repos[p["repo"]]["forks_count"], pushed=repos[p["repo"]]["pushed_at"])
            for p in PROJECTS + MORE}


def main():
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    saved = dist / "data.json"
    if "--offline" in sys.argv:
        data = json.loads(saved.read_text())
    else:
        data = dict(stats=fetch(), weather=scene.fetch_weather())
    stats, wx, out = data["stats"], data["weather"], {}
    for theme in THEMES:
        out[f"hero-{theme}"] = scene.hero(Svg(804, scene.H, theme, "christopher meraz, over the Organ Mountains in the current Las Cruces weather"), SCENES, wx)
        out[f"cat-{theme}"] = scene.cat(Svg(804, 94, theme, "a cat stalking a mouse cursor", card=False))
        out[f"hero-phone-{theme}"] = scene.hero(Svg(400, 440, theme, "christopher meraz, over the Organ Mountains in the current Las Cruces weather"), SCENES, wx, phone=True)
        out[f"cat-phone-{theme}"] = scene.cat(Svg(400, 94, theme, "a cat stalking a mouse cursor", card=False), phone=True)
        out[f"plinth-phone-{theme}"] = card(PROJECTS[0], stats["plinth"], theme, stacked=True)
        for i, p in enumerate(PROJECTS):
            out[f'{p["art"]}-{theme}'] = card(p, stats[p["repo"]], theme, wide=i == 0)
        for p in MORE:
            out[f'more-{p["repo"].lower().split(".")[0]}-{theme}'] = row(p, stats[p["repo"]], theme)
            out[f'more-{p["repo"].lower().split(".")[0]}-phone-{theme}'] = row(p, stats[p["repo"]], theme, phone=True)
    for name, svg in out.items():  # only written once everything has drawn
        (dist / f"{name}.svg").write_text(svg.render())
    saved.write_text(json.dumps(data, indent=1) + "\n")


if __name__ == "__main__":
    main()
