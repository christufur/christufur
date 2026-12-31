#!/usr/bin/env python3
"""Draws every image from live GitHub stats and weather. Standard library only.

Still images go straight to dist/. Animated ones go to frames/ as SVGs, and render.py plays each one
through once and saves it as an animated WebP: browsers replay those for far less work than a live SVG.

  python3 build.py            fetch, then draw
  python3 build.py --offline  redraw with what the last run fetched

Edit PROJECTS / MORE to change the words. Each project's animation is the function named in "art".
"""
import base64, json, math, os, random, re, struct, sys, textwrap, urllib.request, zlib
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
FPS = 15  # how often the small moving cards change


def place(glyph, x, y, k):
    """Move and scale a glyph outline, so a whole line of text can be one path."""
    out = []
    for cmd, nums in re.findall(r"([MLHVQCZ])([^MLHVQCZ]*)", glyph):
        v = [float(n) for n in re.findall(r"-?[\d.]+", nums)]
        if cmd == "H": v = [x + n * k for n in v]
        elif cmd == "V": v = [y - n * k for n in v]
        else: v = [y - n * k if i % 2 else x + n * k for i, n in enumerate(v)]
        out.append(cmd + " ".join(f"{n:.2f}".rstrip("0").rstrip(".") for n in v))
    return "".join(out)


def blend(color, bg, a):
    return "#" + "".join(f"{round(int(color[i:i + 2], 16) * a + int(bg[i:i + 2], 16) * (1 - a)):02x}" for i in (1, 3, 5))


def stamp(r, fx, fy):
    """Coverage (0-255) of one dot of radius r pixels, centred at (fx, fy) inside its first pixel."""
    lo, hi = math.floor(min(fx, fy) - r), math.ceil(max(fx, fy) + r)
    sub = [(k + .5) / 4 for k in range(4)]
    cells = [(x, y, sum((x + a - fx) ** 2 + (y + b - fy) ** 2 <= r * r for a in sub for b in sub)) for y in range(lo, hi + 1) for x in range(lo, hi + 1)]
    return [(x, y, n * 255 // 16) for x, y, n in cells if n]


def outline(path, x0, y0, scale):
    """Flatten a glyph path to straight edges in pixel space."""
    edges, start, pen = [], None, None
    def line(p):
        nonlocal pen
        if pen[1] != p[1]: edges.append((*pen, *p))
        pen = p
    for cmd, nums in re.findall(r"([MLHVQCZ])([^MLHVQCZ]*)", path):
        v = [float(n) for n in re.findall(r"-?[\d.]+", nums)]
        if cmd == "Z": line(start); continue
        if cmd == "H": v = [v[0], pen[1] / scale + y0]
        if cmd == "V": v = [pen[0] / scale + x0, v[0]]
        pts = [((v[k] - x0) * scale, (v[k + 1] - y0) * scale) for k in range(0, len(v), 2)]
        if cmd == "M":
            start = pen = pts[0]
            for p in pts[1:]: line(p)
        elif cmd in "LHV":
            for p in pts: line(p)
        else:
            n = 2 if cmd == "Q" else 3
            for k in range(0, len(pts), n):
                c = [pen, *pts[k:k + n]]
                for step in range(1, 7):
                    t, q = step / 6, c
                    while len(q) > 1: q = [(a[0] + (d[0] - a[0]) * t, a[1] + (d[1] - a[1]) * t) for a, d in zip(q, q[1:])]
                    line(q[0])
    return edges


def fill_text(px, W, H, path, color, x0, y0, scale):
    rgb, rows, SUB = bytes.fromhex(color[1:]), {}, 5
    for ax, ay, bx, by in outline(path, x0, y0, scale):
        way = 1 if by > ay else -1
        if way < 0: ax, ay, bx, by = bx, by, ax, ay
        for n in range(math.ceil(ay * SUB - .5), math.ceil(by * SUB - .5)):
            rows.setdefault(n, []).append((ax + (bx - ax) * ((n + .5) / SUB - ay) / (by - ay), way))
    cover = {}
    for n, hits in rows.items():
        hits.sort()
        wind = 0
        for (a, way), (c, _) in zip(hits, hits[1:]):
            wind += way
            if wind:
                for X in range(math.floor(a), math.ceil(c)):
                    key = (n // SUB, X)
                    cover[key] = cover.get(key, 0) + min(c, X + 1) - max(a, X)
    for (Y, X), a in cover.items():
        a = min(255, round(a * 255 / SUB))
        if a and 0 <= X < W and 0 <= Y < H: px[(Y * W + X) * 4:(Y * W + X) * 4 + 4] = rgb + bytes([a])


def baked(layers, scale, attr=""):
    """Bake still dots and text into one small PNG. Repainting that is far cheaper than redrawing the shapes."""
    xs, ys = [], []
    for item in layers:
        if len(item) == 3:
            pts, r, _ = item
            xs += [min(x for x, _ in pts) - r, max(x for x, _ in pts) + r]; ys += [min(y for _, y in pts) - r, max(y for _, y in pts) + r]
        else: xs += item[2][0::2]; ys += item[2][1::2]
    x0, y0 = math.floor(min(xs)) - 1, math.floor(min(ys)) - 1
    w, h = math.ceil(max(xs)) + 1 - x0, math.ceil(max(ys)) + 1 - y0
    W, H, stamps = w * scale, h * scale, {}
    px = bytearray(W * H * 4)
    for item in layers:
        if len(item) == 4:
            fill_text(px, W, H, item[0], item[1], x0, y0, scale)
            continue
        pts, r, color = item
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

    loop and fps say how render.py should film it: every animation inside must repeat within loop seconds.
    """
    def __init__(self, w, h, theme, label, card=True):
        self.w, self.h, self.label, self.css, self.body = w, h, label, [], []
        self.__dict__.update(THEMES[theme])
        self.theme, self.rnd = theme, random.Random(3)
        self.card = card
        self.loop, self.fps = 0, 0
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
        k, d = size / 1000, []
        for i, ch in enumerate(s):
            if ch != " ": d.append(place(GLYPHS[str(weight)][ch], x + i * ADV * k, y, k))
        end, path, color = x + len(s) * ADV * k, "".join(d), fill or self.ink
        if not self.css: self.add(f'<path d="{path}" fill="{color}"/>')  # nothing moves here, so nothing repaints
        else: self.body.append((path, color, (x - 1, y - size, end + 1, y + size * .3), "text", attr))
        return end

    def dots(self, pts, r, fill, attr=""):
        x0, y0, x1, y1 = self.view
        if not attr: pts = [(x, y) for x, y in pts if x0 < x < x1 and y0 < y < y1]
        if pts: self.body.append((pts, r, fill, attr))

    def paint(self):
        out, run, scale = [], [], 2 if self.w > 500 else 3
        for item in self.body + [""]:
            shape = isinstance(item, tuple) and (item[:4] if item[3] == "text" else item[:3])
            if shape and not item[-1]:
                run.append(shape)  # still things drawn one after another share an image
                continue
            if run: out.append(baked(run, scale)); run = []
            out.append(baked([shape], scale, item[-1]) if shape else item)
        return "".join(out)

    def render(self):
        frame = lambda fill, stroke: f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="7.5" fill="{fill}" stroke="{stroke}"/>'
        return (f'<svg data-loop="{self.loop}" data-fps="{self.fps}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-label="{escape(self.label)}">'
                f'<title>{escape(self.label)}</title><style>{"".join(self.css)}@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>'
                + (frame(self.bg, self.line) if self.card else "") + self.paint() + (frame("none", self.line) if self.card else "") + "</svg>\n")


def width(s, size): return len(s) * ADV * size / 1000

# ---------- project art: each draws into the top of its card ----------

def art_plinth(s, w, h):
    """A dotted record turns on its plinth while the description plays as synced lyrics."""
    s.text(32, 42, "● now playing", 13, s.dim)
    fade = lambda t: 1 if t < .3 else round(max(.28, 1 - (t - .3) * 9), 2) if t < .92 else round(min(1, .28 + (t - .92) * 10), 2)
    s.flip("ly", 9, 8, lambda t: f"opacity:{fade(t)}")
    s.style("@keyframes bar{from{transform:scaleX(0)}to{transform:scaleX(1)}}.bar{transform-origin:32px 0;animation:bar 9s steps(72) infinite}")
    for i, line in enumerate(["an offline music player", "for the files", "you already own."]):
        s.text(32, 82 + i * 34, line, 26, weight=500, attr=f'class="ly" style="animation-delay:{i * 3 - 9}s"')
    # equalizer: a fixed dot grid, with covers sliding up and down over each column
    cols, rows, gap, x0, y0 = 68, 7, 6, 35, 176
    for r in range(rows):
        s.dots([(x0 + c * gap, y0 + r * gap) for c in range(cols)], 1.9, s.pal[min(5, r)])
    for v, n in enumerate((12, 18, 36, 36)):  # levels jump a whole dot at a time, four times a second
        level = [round((rows - 1) * (.5 + .32 * math.sin(2 * math.pi * k / n) + .3 * (s.rnd.random() - .5))) for k in range(n)]
        s.flip(f"e{v}", n / 4, 4, lambda t: f"transform:translateY({-gap * level[round(t * n)]}px)")
    group = [s.rnd.randrange(12) for _ in range(cols)]
    for k in range(12):  # covers that move together are one shape
        d = "".join(f"M{x0 + c * gap - 3} {y0 - 45}h6v{42 + (rows - 1) * gap}h-6z" for c in range(cols) if group[c] == k)
        s.add(f'<path class="e{k % 4}" d="{d}" fill="{s.bg}" transform="translate(0 {-(2 + k % 4) * gap})" style="animation-delay:{-(k * 7 % 36) / 4:g}s"/>')
    # text sits above the covers' travel, so repaint it after them
    s.body = s.body[4:] + s.body[:4]
    s.add(f'<rect x="32" y="226" width="408" height="2" fill="{s.line}"/><rect class="bar" x="32" y="226" width="408" height="2" fill="{s.accent}"/>')
    # record
    s.add('<g class="rec">')
    rings = [(r, round(2 * math.pi * r / 6), s.pal[i * 6 // 10]) for i, r in enumerate(range(34, 89, 6))]
    spots = lambda r, n: [(2 * math.pi * k / n, (round(640 + r * math.cos(2 * math.pi * k / n), 1), round(104 + r * math.sin(2 * math.pi * k / n), 1))) for k in range(n)]
    for r, n, _ in rings: s.dots([p for _, p in spots(r, n)], 1.7, s.faint)
    # the dots stay put and the light turns, which films to a tenth of the size of a turning record
    s.style("@keyframes on{0%{opacity:1}2.7778%{opacity:0}}.on{animation:on 4.5s step-end infinite both}")
    for f in range(36):
        s.add(f'<g class="on" style="animation-delay:{f / 8 - 4.5:g}s">')
        for r, n, color in rings:
            s.dots([p for a, p in spots(r, n) if math.cos(2 * (a - math.pi * f / 36) - .4) > .55], 1.8, color)
        s.add("</g>")
    s.style("@keyframes spin{to{transform:rotate(360deg)}}.hub{transform-origin:640px 104px;animation:spin 9s steps(72) infinite}")
    s.add(f'<circle cx="640" cy="104" r="25" fill="{s.accent}"/><circle cx="640" cy="104" r="3.5" fill="{s.bg}"/><circle class="hub" cx="654" cy="104" r="2.5" fill="{s.bg}"/></g>')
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
    s.flip("scan", 8, FPS, lambda t: f"transform:translateX({round(352 * min(1, t / .36))}px);opacity:{int(t < .37)}")
    s.flip("hit", 8, FPS, lambda t: f"opacity:{0 if t >= .77 else .5 if t < .01 or t > .76 else 1}")
    s.dots([(x, 142) for x in range(24, 380, 6)], 1.3, s.dim)
    s.dots([(x, 148) for x in range(27, 380, 6)], 1.3, s.faint)
    for i, (label, (hue, art)) in enumerate(FOOD.items()):
        x0, y0 = 48 + i * 122, 76 if i != 2 else 80
        rows = art.strip().split("\n")
        for ch, color in (("#", s.pal[hue]), ("o", s.ink)):
            s.dots([(x0 + c * 5.4, y0 + r * 5.4) for r, row in enumerate(rows) for c, v in enumerate(row) if v == ch], 2.2, color)
        delay = round((x0 + 40) / 352 * 2.88 * FPS) / FPS - 8  # when the scan line reaches it
        l, t, r, b = x0 - 12, 62, x0 + 71, 152
        s.add(f'<g class="hit" style="animation-delay:{delay:.4f}s">')
        s.add(f'<path d="M{l + 10} {t}H{l}V{b}H{l + 10}M{r - 10} {t}H{r}V{b}H{r - 10}" fill="none" stroke="{s.accent}" stroke-width="2"/>')
        s.text((l + r) / 2 - width(label, 13) / 2, 48, label, 13, weight=500)
        s.add("</g>")
    s.add(f'<g class="scan" opacity="0"><rect x="6" y="26" width="18" height="136" fill="{s.accent}" opacity=".14"/><rect x="23" y="26" width="2" height="136" fill="{s.accent}"/></g>')


def art_aggie(s, w, h):
    """A sale being arranged over the marketplace's live chat."""
    for k in range(3):  # only while someone is typing
        s.flip(f"bob{k}", 10, 10, lambda t: f"transform:translateY({-4 if (8 <= t * 100 < 20 or 40 <= t * 100 < 52) and round(t * 100 - 2 * k) % 9 < 4 else 0}px)")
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
                  + "".join(f'<circle cx="{w - 62 + k * 12}" cy="{y + 16}" r="3" class="bob{k}" style="animation-delay:-7s"/>' for k in range(3)) + "</g></g>")
        if at:
            s.style(f"@keyframes m{i}{{0%{{opacity:0;transform:translateY(8px)}}{at}%{{opacity:.5;transform:translateY(5px)}}{at + 1}%{{opacity:.8;transform:translateY(2px)}}{at + 2}%{{opacity:1;transform:none}}96%{{opacity:.5}}97%{{opacity:0}}}}")
        s.add(f'<g{f""" style="animation:m{i} {loop}" """ if at else ""}><rect x="{x:g}" y="{y}" width="{bw:g}" height="30" rx="15" fill="{s.pal[3] if me else s.line}"/>')
        s.text(x + 13, y + 20, msg, 14, s.bg if me else s.ink, 500 if me else 400)
        s.add("</g>")


def art_mazzy(s, w, h):
    """Spending bars that fill pair by pair as transactions drop into their categories."""
    P, row = 10, 16
    late = 'style="animation-delay:-5.6s"'  # starts mid-loop, with every bar full
    for i, (name, rows) in enumerate([("rent", 7), ("food", 6), ("gas", 3), ("bills", 5), ("fun", 4), ("save", 5)]):
        cx, top, tint = 48 + i * 61, 150 - rows * row, blend(s.pal[i], s.bg, .28)
        s.text(cx - width(name, 13) / 2, 169, name, 13, s.ink)
        s.add(f'<rect x="{cx - 19}" y="{top - 3}" width="38" height="{153 - top}" rx="4" fill="{tint}"/>')
        s.dots([(cx + dx, 140 - r * row) for r in range(rows) for dx in (-8, 8)], 6.6, s.pal[i])
        # a cover in the bar's own colour shrinks a row each time a pair lands, and grows back at the end
        full = rows * row
        begin, beat, fall = .5 + i * .1, .5, .4
        def landed(t): return min(rows, max(0, int((t - begin - fall) / beat + 1.0001)))
        def cover(t):
            t *= P
            up = landed(t) * row if t < 9.2 else rows * row * (1 - min(1, (t - 9.2) / .5))
            return f"transform:scaleY({0 if up >= full else round((full - up + 1.5) / (full + 1.5), 3)})"
        def pair(t):
            t = t * P - begin
            r, k = int(t // beat), (t % beat) / fall
            if t < 0 or r >= rows or k >= 1: return "opacity:0"
            return f"opacity:1;transform:translateY({round(-(150 - r * row) * (1 - k * k))}px) translateY({-r * row}px)"
        s.flip(f"c{i}", P, FPS, cover)
        s.style(f".c{i}{{transform-origin:0 {top - 1.5}px}}")
        s.flip(f"p{i}", P, FPS, pair)
        s.add(f'<rect class="c{i}" x="{cx - 17}" y="{top - 1.5}" width="34" height="{full + 1.5}" fill="{tint}" {late} transform="scale(0)"/>')
        s.add(f'<path class="p{i}" {late} opacity="0" d="M{cx - 8} 140h0M{cx + 8} 140h0" stroke="{s.pal[i]}" stroke-width="13.2" stroke-linecap="round"/>')


DIGITS = {"0": "01110 10001 10011 10101 11001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
          "3": "11111 00010 00100 00010 00001 10001 01110", "2": "01110 10001 00001 00010 00100 01000 11111",
          "8": "01110 10001 10001 01110 10001 10001 01110", ".": "0 0 0 0 0 0 1"}

def art_dorks(s, w, h):
    """Traffic noise settles into the best leaderboard score."""
    def fly(t):  # out for a moment, home for most of the loop
        t = min(1, max(0, (t - .03) / .13)) if t < .86 else 1 - min(1, (t - .86) / .11)
        out = round(1 - t * t * (3 - 2 * t), 3)
        return f"transform:translate(calc(var(--x)*{out:g}),calc(var(--y)*{out:g}))"
    s.flip("fly", 9, FPS, fly)
    s.dots([(x, y) for y in range(14, 180, 10) for x in range(14, w - 8, 10)], .9, s.faint)
    gap, pts, x = 10, [], 0
    for ch in "0.9328":
        rows = DIGITS[ch].split()
        pts += [(x + c, r) for r, row in enumerate(rows) for c, v in enumerate(row) if v == "1"]
        x += len(rows[0]) + 1
    x0 = round((w - (x - 2) * gap) / 20) * 10 + 4
    groups = {}  # dots travel in small scattered flocks: far fewer moving parts, same swarm
    for cx, cy in pts: groups.setdefault((min(5, cx * 6 // x), s.rnd.randrange(3)), []).append((x0 + cx * gap, 44 + cy * gap))
    for i, ((color, _), flock) in enumerate(sorted(groups.items())):
        xs, ys = [p[0] for p in flock], [p[1] for p in flock]
        dx, dy = s.rnd.randint(12 - min(xs), w - 12 - max(xs)), s.rnd.choice((12 - min(ys), 170 - max(ys)))
        s.add(f'<path class="fly" d="{"".join(f"M{a} {b}h0" for a, b in flock)}" stroke="{s.pal[color]}" stroke-width="8" stroke-linecap="round" '
              f'style="--x:{dx}px;--y:{dy}px;animation-delay:{i / FPS - 12:.2f}s"/>')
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
    s.loop, s.fps = dict(plinth=(9, 8), pantry=(8, FPS), aggie=(10, 10), mazzy=(10, FPS), dorks=(9, FPS))[p["art"]]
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
    dist, frames = ROOT / "dist", ROOT / "frames"
    dist.mkdir(exist_ok=True)
    frames.mkdir(exist_ok=True)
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
        ((frames if svg.loop else dist) / f"{name}.svg").write_text(svg.render())
    saved.write_text(json.dumps(data, indent=1) + "\n")


if __name__ == "__main__":
    main()
