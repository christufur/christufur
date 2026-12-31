#!/usr/bin/env python3
"""Draws the animated SVGs into dist/ from live GitHub stats and weather. Standard library only.

  python3 build.py            fetch, then draw
  python3 build.py --offline  redraw with what the last run fetched

Edit PROJECTS / MORE to change the words. Each project's animation is the function named in "art".
"""
import json, math, os, random, sys, textwrap, urllib.request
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


class Svg:
    """Text is drawn as outlines, so it looks the same everywhere with no font to load."""
    def __init__(self, w, h, theme, label, card=True):
        self.w, self.h, self.label, self.used, self.css, self.body = w, h, label, {}, [], []
        self.__dict__.update(THEMES[theme])
        self.theme, self.rnd = theme, random.Random(3)
        self.card = card

    def add(self, s): self.body.append(s)
    def style(self, s): self.css.append(s)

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
        """Many dots as one path: zero-length strokes with round caps."""
        d, px, py = [], None, None
        for x, y in pts:
            d.append(f"M{x:g} {y:g}h0" if px is None else f"m{x - px:g} {y - py:g}h0")
            px, py = x, y
        self.add(f'<path d="{"".join(d)}" stroke="{fill}" stroke-width="{2 * r:g}" stroke-linecap="round" fill="none" {attr}/>')

    def render(self):
        defs = "".join(f'<path id="{k}" d="{d}"/>' for k, d in sorted(self.used.items()))
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-label="{escape(self.label)}">'
                f'<title>{escape(self.label)}</title><style>{"".join(self.css)}@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>'
                f'<defs>{defs}<clipPath id="card"><rect width="{self.w}" height="{self.h}" rx="8"/></clipPath></defs>'
                + (f'<g clip-path="url(#card)"><rect width="{self.w}" height="{self.h}" fill="{self.bg}"/>{"".join(self.body)}</g>'
                   f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="7.5" fill="none" stroke="{self.line}"/>' if self.card else "".join(self.body))
                + "</svg>\n")


def width(s, size): return len(s) * ADV * size / 1000

# ---------- project art: each draws into the top of its card ----------

def art_plinth(s, w, h):
    """A dotted record turns on its plinth while the description plays as synced lyrics."""
    s.text(32, 42, "● now playing", 13, s.dim)
    s.style("@keyframes ly{0%,30%{opacity:1}38%,92%{opacity:.28}100%{opacity:1}}.ly{animation:ly 9s infinite both}"
            "@keyframes spin{to{transform:rotate(360deg)}}.rec{transform-origin:640px 104px;animation:spin 9s linear infinite}"
            "@keyframes bar{from{transform:scaleX(0)}to{transform:scaleX(1)}}.bar{transform-origin:32px 0;animation:bar 9s linear infinite}")
    for i, line in enumerate(["an offline music player", "for the files", "you already own."]):
        s.text(32, 82 + i * 34, line, 26, weight=500, attr=f'class="ly" style="animation-delay:{i * 3 - 9}s"')
    # equalizer: a fixed dot grid, with covers sliding up and down over each column
    cols, rows, gap, x0, y0 = 68, 7, 6, 35, 176
    for r in range(rows):
        s.dots([(x0 + c * gap, y0 + r * gap) for c in range(cols)], 1.9, s.pal[min(5, r)])
    for v in range(4):
        steps = [s.rnd.randint(0, rows - 1) for _ in range(8)]
        steps.append(steps[0])
        s.style(f"@keyframes e{v}{{" + "".join(f"{i * 12.5:g}%{{transform:translateY({-n * gap}px)}}" for i, n in enumerate(steps)) + "}")
    for c in range(cols):
        rest = round((rows - 2) * (.5 + .5 * math.sin(c * .5) * math.cos(c * .17)))
        s.add(f'<rect x="{x0 + c * gap - 3}" y="{y0 - 3 - 42}" width="6" height="{42 + (rows - 1) * gap}" fill="{s.bg}" transform="translate(0 {-rest * gap})" '
              f'style="animation:e{c % 4} {2.4 + s.rnd.random() * 1.6:.2f}s {-s.rnd.random() * 4:.2f}s ease-in-out infinite"/>')
    # text sits above the covers' travel, so repaint it after them
    lyric = s.body[:4]; s.body[:4] = []; s.body += lyric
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
    s.style("@keyframes scan{0%{transform:translateX(0);opacity:0}3%{opacity:1}36%{transform:translateX(352px);opacity:1}40%,100%{transform:translateX(352px);opacity:0}}"
            ".scan{animation:scan 8s linear infinite both}"
            "@keyframes hit{0%{opacity:0;transform:scale(1.15)}4%,72%{opacity:1;transform:none}78%,100%{opacity:0;transform:none}}.hit{transform-box:fill-box;transform-origin:center;animation:hit 8s infinite both}")
    s.dots([(x, 142) for x in range(24, 380, 6)], 1.3, s.dim)
    s.dots([(x, 148) for x in range(27, 380, 6)], 1.3, s.faint)
    for i, (label, (hue, art)) in enumerate(FOOD.items()):
        x0, y0 = 48 + i * 122, 76 if i != 2 else 80
        rows = art.strip().split("\n")
        for ch, color in (("#", s.pal[hue]), ("o", s.ink)):
            s.dots([(x0 + c * 5.4, y0 + r * 5.4) for r, row in enumerate(rows) for c, v in enumerate(row) if v == ch], 2.2, color)
        delay = .3 + (x0 + 40) / 352 * 2.6
        l, t, r, b = x0 - 12, 62, x0 + 71, 152
        s.add(f'<g class="hit" style="animation-delay:{delay:.2f}s">')
        s.add(f'<path d="M{l + 10} {t}H{l}V{b}H{l + 10}M{r - 10} {t}H{r}V{b}H{r - 10}" fill="none" stroke="{s.accent}" stroke-width="2"/>')
        s.text((l + r) / 2 - width(label, 13) / 2, 48, label, 13, weight=500)
        s.add("</g>")
    s.add(f'<g class="scan" opacity="0"><rect x="6" y="26" width="18" height="136" fill="{s.accent}" opacity=".14"/><rect x="23" y="26" width="2" height="136" fill="{s.accent}"/></g>')


def art_aggie(s, w, h):
    """A sale being arranged over the marketplace's live chat."""
    s.style("@keyframes bob{30%{transform:translateY(-4px)}60%{transform:none}}.bob circle{animation:bob .9s infinite}")
    # each number is the moment a message lands, as a % of the 10s loop; they all clear together at 96%
    chat = [(0, "is the desk still available?", 0), (1, "yep! $40", 20), (0, "meet at the library?", 34), (1, "deal", 52)]
    loop = "10s -7s infinite both"  # starts late in the loop, so the whole chat is there on load
    for i, (me, msg, at) in enumerate(chat):
        y = 18 + i * 38
        bw = width(msg, 14) + 26
        x = w - 22 - bw if me else 22
        if me:  # typing dots hold the reply's place until it lands
            s.style(f"@keyframes t{i}{{0%,{at - 12}%{{opacity:0}}{at - 11}%,{at - 1}%{{opacity:1}}{at}%,100%{{opacity:0}}}}")
            s.add(f'<g opacity="0" style="animation:t{i} {loop}"><rect x="{w - 78}" y="{y}" width="56" height="30" rx="15" fill="{s.line}"/><g class="bob" fill="{s.dim}">'
                  + "".join(f'<circle cx="{w - 62 + k * 12}" cy="{y + 16}" r="3" style="animation-delay:{k * .15:g}s"/>' for k in range(3)) + "</g></g>")
        if at:
            s.style(f"@keyframes m{i}{{0%,{at}%{{opacity:0;transform:translateY(8px)}}{at + 3}%,96%{{opacity:1;transform:none}}99%,100%{{opacity:0;transform:none}}}}")
        s.add(f'<g{f""" style="animation:m{i} {loop}" """ if at else ""}><rect x="{x:g}" y="{y}" width="{bw:g}" height="30" rx="15" fill="{s.pal[3] if me else s.line}"/>')
        s.text(x + 13, y + 20, msg, 14, s.bg if me else s.ink, 500 if me else 400)
        s.add("</g>")


def art_mazzy(s, w, h):
    """Spending bars that grow coin by coin as transactions are sorted in."""
    s.style("@keyframes coin{0%{opacity:0;transform:translateY(-110px)}2%{opacity:1}7%,88%{opacity:1;transform:none}93%,100%{opacity:0;transform:none}}.coin{animation:coin 10s cubic-bezier(.5,0,.9,.6) infinite both}")
    cats = [("rent", 14), ("food", 12), ("gas", 6), ("bills", 9), ("fun", 7), ("save", 10)]
    coins = []
    for i, (name, n) in enumerate(cats):
        cx = 48 + i * 61
        s.text(cx - width(name, 13) / 2, 169, name, 13, s.ink)
        top = 150 - math.ceil(n / 2) * 16
        s.add(f'<rect x="{cx - 19}" y="{top - 3}" width="38" height="{153 - top}" rx="4" fill="{s.pal[i]}" opacity=".28"/>')  # the bar itself never leaves
        coins += [(k // 2 + s.rnd.random() * 1.5, cx - 8 + (k % 2) * 16, 140 - (k // 2) * 16, s.pal[i]) for k in range(n)]
    for i, (_, x, y, color) in enumerate(sorted(coins)):  # starts mid-loop, with every bar full
        s.add(f'<circle class="coin" cx="{x}" cy="{y}" r="6.6" fill="{color}" style="animation-delay:{i * .05 - 14:.2f}s"/>')


DIGITS = {"0": "01110 10001 10011 10101 11001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
          "3": "11111 00010 00100 00010 00001 10001 01110", "2": "01110 10001 00001 00010 00100 01000 11111",
          "8": "01110 10001 10001 01110 10001 10001 01110", ".": "0 0 0 0 0 0 1"}

def art_dorks(s, w, h):
    """Traffic noise settles into the best leaderboard score."""
    s.style("@keyframes fly{0%,4%{transform:translate(var(--x),var(--y));opacity:.35}22%,80%{transform:none;opacity:1}98%,100%{transform:translate(var(--x),var(--y));opacity:.35}}.fly{animation:fly 9s cubic-bezier(.4,0,.2,1) infinite both}")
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
              f'style="--x:{s.rnd.randint(14, w - 14) - px}px;--y:{s.rnd.randint(14, 170) - py}px;animation-delay:{cx * .03 - 12:.2f}s"/>')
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
