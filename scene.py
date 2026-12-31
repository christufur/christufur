"""The header (Organ Mountains under the real Las Cruces sky)."""
import json, math, random, time, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PLACE, LAT, LON, TZ = "las cruces, nm", 32.31, -106.78, "America/Denver"
LAST = "https://raw.githubusercontent.com/christufur/christufur/live/data.json"
W, H = 804, 372
TEXT_BOX = (560, 164)  # rain, snow and clouds stay out of this top-left corner so the words stay readable


def fetch_weather():
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&current=temperature_2m,weather_code"
           f"&daily=sunrise,sunset&forecast_days=1&temperature_unit=fahrenheit&timezone=America%2FDenver")
    now = datetime.now(ZoneInfo(TZ))
    clock = dict(time=now.strftime("%Y-%m-%dT%H:%M"), offset=int(now.utcoffset().total_seconds()))
    for wait in (5, 20, 60, 0):  # GitHub's shared addresses are often over the weather service's limit
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                d = json.load(r)
            return dict(temp=round(d["current"]["temperature_2m"]), code=d["current"]["weather_code"],
                        sunrise=d["daily"]["sunrise"][0], sunset=d["daily"]["sunset"][0], **clock)
        except OSError as e:
            print("weather:", e)
            time.sleep(wait)
    return carry_over(last_weather(), clock)


def last_weather():
    with urllib.request.urlopen(LAST, timeout=30) as r:
        return json.load(r)["weather"]


def carry_over(wx, clock):
    """The last known weather under the light of the present hour. The sun moves about a minute a day, so its times are reused."""
    today = clock["time"][:10]
    return {**wx, "sunrise": today + wx["sunrise"][10:], "sunset": today + wx["sunset"][10:], **clock}


def sky_of(code):
    if code <= 1: return "clear"
    if code == 2: return "partly cloudy"
    if code == 3: return "overcast"
    if code in (45, 48): return "fog"
    if code in (71, 73, 75, 77, 85, 86): return "snow"
    if code >= 95: return "thunderstorm"
    return "rain"


def moon_phase(utc):
    """0 new, 0.5 full, 1 new again."""
    return (utc - datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)) / timedelta(days=29.530588) % 1


# The skyline of the one mountain drawing: above it is sky, below it is land.
RIDGE = [(0, 262), (75, 236), (100, 222), (150, 214), (198, 238), (236, 216), (300, 208), (340, 190), (380, 182), (436, 180),
         (468, 202), (490, 192), (520, 184), (588, 182), (626, 226), (660, 238), (738, 238), (770, 216), (804, 220)]

def ridge(x):
    for (a, b), (c, d) in zip(RIDGE, RIDGE[1:]):
        if x <= c: return b + (d - b) * (x - a) / (c - a)
    return RIDGE[-1][1]


# How each colour of the night drawing is lit at other hours: photo colour family -> (sky, land)
LIGHT = {
    "day": dict(blue=("#76a3ed", "#a8683f"), violet=("#8fb6f0", "#c07a45"), pink=("#a9c8f5", "#d98f52"), sand=("#a9c8f5", "#e2bd6b")),
    "golden": dict(blue=("#e588b5", "#9d5fa8"), violet=("#ed9183", "#d0577a"), pink=("#e2bd6b", "#ee7f5c"), sand=("#e2bd6b", "#e8a95c")),
}

def family(color):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "sand" if b < 0x90 else "blue" if r < 0x95 else "violet" if r < 0xdb else "pink"


def deepen(color):
    return "#%02x%02x%02x" % tuple(round(int(color[i:i + 2], 16) * .74) for i in (1, 3, 5))


def hero(s, scenes, wx, phone=False):
    """On phones the words sit above a close-up of the same mountains instead of beside the sky."""
    now, rise, sett = (datetime.fromisoformat(wx[k]) for k in ("time", "sunrise", "sunset"))
    sky, dark = sky_of(wx["code"]), s.theme == "dark"
    is_day = rise <= now < sett
    golden = min(abs(now - rise), abs(now - sett)) < timedelta(minutes=45)
    light = "golden" if golden else "day" if is_day else "night"
    scene = scenes["night"]
    st = scene["step"]
    at = lambda pts: [(x * st + 2, y * st + 2) for x, y in pts]
    grey = sky not in ("clear", "partly cloudy")
    rnd = random.Random(11)
    # stars, sun and cursor share a half-second tick; only rain and snow move faster
    falling = {"rain": (3, 8), "thunderstorm": (6, 8), "snow": (12, 4)}
    s.loop, s.fps = falling.get(sky, (4 if sky == "clear" else 20, 2))
    s.flip("tw", 4, 2, lambda t: f"opacity:{(1, .8, .55, .3, .15, .3, .55, .8)[round(t * 8)]}")
    s.flip("cur", 1, 2, lambda t: f"opacity:{int(t < .5)}")
    s.flip("sway", 20, 2, lambda t: f"transform:translateX({round(14 * math.sin(2 * math.pi * t))}px)")
    bx, by = (0, 0) if phone else TEXT_BOX
    if phone: s.add('<g transform="translate(-404 139)">')
    if phone: s.view = (404, -139, 804, 301)
    s.add(f'<defs><clipPath id="open"><path d="M{bx} 0H{W}V{H}H0V{by}H{bx}Z"/></clipPath></defs>')

    # daylight fills the sky, down to the skyline
    if is_day or golden:
        tint = {"dark": ("#2a2140", "#5a2f45") if golden else ("#1d2430", "#2b3442") if grey else ("#123463", "#2a6096"),
                "light": ("#f3e4f3", "#ffdcc2") if golden else ("#e6e9ee", "#d8dde5") if grey else ("#b9d9fb", "#e2f0fe")}[s.theme]
        top = -139 if phone else 1
        line = "".join(f"L{x} {y}" for x, y in RIDGE)
        card = 'x="404.5" y="-138.5" width="399" height="439"' if phone else f'x=".5" y=".5" width="{W - 1}" height="{H - 1}"'
        s.add(f'<defs><linearGradient id="air" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{tint[0]}"/><stop offset="1" stop-color="{tint[1]}"/></linearGradient><clipPath id="card"><rect {card} rx="7.5"/></clipPath></defs>'
              f'<path d="M0 {top}{line}V{top}Z" fill="url(#air)" clip-path="url(#card)"/>')

    # stars at night, a thin haze of sky colour by day
    if golden: tones = ["#e2bd6b", "#ed9183", "#e588b5"] if dark else ["#d9700f", "#c93d5e", "#a8438f"]
    elif is_day: tones = ["#76a3ed", "#5b86cc", "#8fb6f0"] if dark else ["#3f78c9", "#6d9bdc", "#5b86cc"]
    else: tones = ["#e8e8ea", "#8988ec", "#76a3ed"] if dark else ["#7a4fb0", "#5b6fc0", "#121214"]
    if not grey:
        for i, pts in enumerate(scene["sky"]):
            pts = [p for p in at(pts) if p[0] > bx or p[1] > by]
            s.dots(pts, 1.6 if golden else 1.1, tones[i % 3], f'class="tw" style="animation-delay:{-i * .5 - 4:g}s"')
        if not is_day and not golden:
            for i in range(5):
                s.dots([(rnd.randrange(570, 796), rnd.randrange(10, 150)) for _ in range(9)], 1.2 + i * .1, tones[i % 3], f'class="tw" style="animation-delay:{-i * 1.5:g}s"')

    # the sun or moon crosses the open right-hand sky over the course of the day or night
    if sky in ("clear", "partly cloudy"):
        if is_day: t = (now - rise) / (sett - rise)
        else:
            start = sett if now >= sett else sett - timedelta(days=1)
            t = min(1, (now - start) / (timedelta(days=1) - (sett - rise)))
        cx, cy = round(600 + 150 * t), round(104 - 52 * math.sin(math.pi * t))
        disc = [(x, y) for x in range(-22, 23, 4) for y in range(-22, 23, 4) if x * x + y * y <= 23 ** 2]
        gold = "#e2bd6b" if dark else "#d98e04"
        if is_day:
            s.dots([(cx + x, cy + y) for x, y in disc], 1.9, gold)
            for ring in range(3):
                n = 16
                s.dots([(round(cx + (32 + ring * 7) * math.cos(2 * math.pi * k / n), 1), round(cy + (32 + ring * 7) * math.sin(2 * math.pi * k / n), 1)) for k in range(n)],
                       1.7 - ring * .4, gold, f'class="tw" style="animation-delay:{ring * .5 - 4:g}s"')
        else:
            p = moon_phase((now - timedelta(seconds=wx["offset"])).replace(tzinfo=timezone.utc))
            edge = math.cos(2 * math.pi * p)  # where the shadow line sits, as a share of each row's half width
            lit = lambda x, y: (x > edge * math.sqrt(max(0, 529 - y * y))) if p < .5 else (x < -edge * math.sqrt(max(0, 529 - y * y)))
            s.dots([(cx + x, cy + y) for x, y in disc if not lit(x, y)], 1.2, s.faint)
            s.dots([(cx + x, cy + y) for x, y in disc if lit(x, y)], 1.9, gold)

    snowy = lambda x, y: sky == "snow" and 0 <= y - ridge(x) < 20 + x * 7 % 13
    caps = [p for pts in scene["land"].values() for p in at(pts) if snowy(*p)]
    words = lambda x, y: not phone and y < 40 and x < 126  # keep dots out from under the text
    s.add(f'<g opacity="{.5 if sky == "fog" else .72 if grey else 1}">')
    for color, pts in scene["land"].items():
        pts = [p for p in at([p for p in pts if not words(*p)]) if not snowy(*p)]
        lit_as = LIGHT[light][family(color)] if light != "night" else (color, color)
        for is_land in (0, 1):
            part = [p for p in pts if (p[1] >= ridge(p[0])) == bool(is_land)]
            c = s.dim if grey and not is_land else lit_as[is_land]
            if part: s.dots(part, 1.25 if dark else 1.4, c if dark or c == s.dim else deepen(c))
    s.add("</g>")
    if caps: s.dots(caps, 1.6, "#f4f6ff" if dark else "#8fa3c4")

    s.add('<g clip-path="url(#open)">')
    if sky != "clear" and sky != "fog":
        clouds = [(690, 66, 1.1), (610, 118, .8)] if sky == "partly cloudy" else [(640, 42, 1.2), (752, 66, 1.2), (628, 102, 1), (700, 118, 1.1)]
        for i, (cx, cy, k) in enumerate(clouds):
            puffs = [(-34 * k, 6 * k, 16 * k), (-12 * k, -6 * k, 22 * k), (14 * k, -2 * k, 19 * k), (36 * k, 7 * k, 14 * k)]
            pts = [(x, y) for x in range(cx - 64, cx + 65, 5) for y in range(cy - 32, round(cy + 14 * k), 5)
                   if any((x - cx - a) ** 2 + (y - cy - b) ** 2 < r * r for a, b, r in puffs)]
            s.add(f'<g class="{'still' if sky in falling else 'sway'}" style="animation-delay:{-i * 5}s">')
            s.dots(pts, 2.7, s.bg)
            s.dots(pts, 1.8, s.dim if i % 2 else (s.ink if dark else "#8b8e96"))
            s.add("</g>")
    if sky in ("rain", "thunderstorm", "snow"):
        snow = sky == "snow"
        color = ("#f4f6ff" if dark else "#7f95b8") if snow else ("#76a3ed" if dark else "#3f78c9")
        s.style(f"@keyframes fall{{from{{transform:translate({0 if snow else 48}px,-{H}px)}}to{{transform:none}}}}.fall{{animation:fall infinite}}")
        for layer in range(3):
            secs = (6, 12, 12)[layer] if snow else (1, 1.5, 1.5)[layer]
            drops = [(rnd.randrange(0, W + 40), rnd.randrange(0, H)) for _ in range(46)]
            drops += [(x - (0 if snow else 48), y + H) for x, y in drops]
            s.add(f'<g class="fall" style="animation-duration:{secs:g}s;animation-timing-function:steps({round(secs * (4 if snow else 8))})">')
            if snow: s.dots(drops, 2.1 - layer * .4, color)
            else: s.add(f'<path d="{"".join(f"M{x} {y}l-1.7 12" for x, y in drops)}" stroke="{color}" stroke-width="{1.8 - layer * .3:g}" stroke-linecap="round" opacity="{1 - layer * .2:g}"/>')
            s.add("</g>")
    if sky == "thunderstorm":
        s.style("@keyframes zap{0%{opacity:0}90%{opacity:1}91.6667%{opacity:0}95%{opacity:1}98.3333%{opacity:0}}.zap{animation:zap 6s step-end infinite}")
        bolt = [(650, 96), (636, 128), (652, 130), (632, 176)]
        pts = [(round(a + (c - a) * k / 7, 1), round(b + (d - b) * k / 7, 1)) for (a, b), (c, d) in zip(bolt, bolt[1:]) for k in range(7)]
        s.add('<g class="zap">'); s.dots(pts, 2.4, s.accent); s.add("</g>")
    if sky == "fog":
        for band in range(5):
            y0 = 206 + band * 30
            s.add(f'<g class="sway" style="animation-delay:{-band * 4}s">')
            s.dots([(x, y0 + r * 6) for r in range(3) for x in range(-20 + r * 3, W + 20, 6) if math.sin(x / 70 + band * 1.9) > -.45 + abs(r - 1) * .3], 1.8, s.dim if dark else "#b4b6bd")
            s.add("</g>")
    s.add("</g>")

    part = "sunrise" if golden and abs(now - rise) < abs(now - sett) else "sunset" if golden else "day" if is_day else "night"
    here, sky_now = f"{PLACE} · {wx['temp']}°f", f"{sky}, {part}"
    soft = "#c2ccda" if dark and (is_day or golden) else s.dim  # plain grey is too faint on a lit sky
    if phone:
        s.add("</g>")
        x, y, size, small = 20, 48, 33, 14.5
        lines = [("software engineer · ms cs @ nmsu", 74, soft), ("i like to build full-stack web apps", 94, soft), (here, 120, s.accent), (sky_now, 139, s.accent)]
    else:
        x, y, size, small = 32, 66, 40, 16
        lines = [("software engineer · ms cs @ nmsu", 98, soft), ("i like to build full-stack web apps", 121, soft), (f"{here} · {sky_now}", 150, s.accent)]
    end = s.text(x, y, "christopher meraz", size, weight=500)
    s.add(f'<rect class="cur" x="{end + size * .15:g}" y="{y - size * .75:g}" width="{size * .4:g}" height="{size * .85:g}" fill="{s.accent}"/>')
    for line, ly, color in lines:
        s.text(x + 1, ly, line, 13 if color == s.accent else small, color)
    return s
