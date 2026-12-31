"""One-time step: turn Paper Mono and the dotted mountains from christuphor.dev into plain JSON.

Only needed again if the site's font or mountains change:
  uv run --with fonttools --with brotli --with pillow tools/bake.py ../christufur.github.io
"""
import json, random, sys
from pathlib import Path
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image

site, out = Path(sys.argv[1]), Path(__file__).parent.parent / "data"

glyphs = {}
for weight in (400, 500):
    font = instantiateVariableFont(TTFont(site / "fonts/paper-mono.woff2"), {"wght": weight})
    gs, table = font.getGlyphSet(), {}
    for code, name in font.getBestCmap().items():
        if 32 < code < 127 or chr(code) in "·—–→●’…°":
            pen = SVGPathPen(gs, ntos=lambda v: str(round(v)))
            gs[name].draw(pen)
            table[chr(code)] = pen.getCommands()
    glyphs[weight] = table
(out / "glyphs.json").write_text(json.dumps(glyphs, ensure_ascii=False, separators=(",", ":")))

def bayer(n=8):
    m = [[0]]
    while len(m) < n:
        s = len(m)
        m = [[4 * m[y % s][x % s] + [[0, 2], [3, 1]][y // s][x // s] for x in range(2 * s)] for y in range(2 * s)]
    return [[(v + .5) / (n * n) for v in r] for r in m]

B, STEP, W, H = bayer(), 4, 804, 372
COLS, ROWS = W // STEP, H // STEP
scenes = {}
for mode in ("dark",):  # one photo for every hour, so the range never changes shape
    rnd = random.Random(7)
    img = Image.open(site / f"images/mountains-{mode}.webp").convert("RGBA")
    mh = round(COLS * img.height / img.width)
    small, top = img.resize((COLS, mh), Image.LANCZOS), ROWS - mh
    pal = small.convert("RGB").quantize(10, kmeans=3)
    colors = pal.getpalette()
    land, sky = {}, [[] for _ in range(6)]
    for y in range(ROWS):
        for x in range(COLS):
            a = small.getpixel((x, y - top))[3] / 255 if y >= top else 0
            i = pal.getpixel((x, y - top)) if y >= top else 0
            if mode == "dark" and (x - 162) ** 2 + (y - top - 14) ** 2 < 72:
                a, i = .27, pal.getpixel((184, 14))  # paint sky over the photo's own moon; scene.py draws the real phase
            if a > B[y % 8][x % 8]:
                land.setdefault("#%02x%02x%02x" % tuple(colors[i * 3:i * 3 + 3]), []).append((x, y))
            elif a < .05 and x % 2 == 0 and y % 2 == 0 and y < top + mh * .5:
                if .03 + .3 * (y / (top + mh * .5)) ** 2 > B[y // 2 % 8][x // 2 % 8] and rnd.random() < .8:
                    sky[rnd.randrange(6)].append((x, y))


    scenes[{"dark": "night", "light": "day"}[mode]] = {"step": STEP, "land": land, "sky": sky}
(out / "mountains.json").write_text(json.dumps(scenes, separators=(",", ":")))
print({m: (list((c, len(d)) for c, d in s["land"].items()), [len(d) for d in s["sky"]]) for m, s in scenes.items()})
