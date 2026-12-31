#!/usr/bin/env python3
"""Films each animated SVG in frames/ into dist/ as a looping WebP, plus a still first frame.

  python3 render.py [folder with the last published images]

Images whose drawing hasn't changed are copied from that folder, so an hourly run only films the header.
Needs: pip install playwright pillow, and Google Chrome.
"""
import hashlib, io, json, re, shutil, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent
SCALE = 2


def film(path):
    from PIL import Image
    from playwright.sync_api import sync_playwright
    svg = path.read_text()
    loop, fps, w, h = (float(re.search(rf'{k}="([\d.]+)"', svg)[1]) for k in ("data-loop", "data-fps", " width", " height"))
    shots, times, last, count = [], [], None, round(loop * fps)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": int(w), "height": int(h)}, device_scale_factor=SCALE)
        page.set_content(f'<body style="margin:0;background:transparent">{svg}')
        page.wait_for_timeout(300)
        for i in range(count):
            page.evaluate("t => document.getAnimations().forEach(a => { a.pause(); a.currentTime = t })", i * 1000 / fps + 1)
            png = page.screenshot(omit_background=True)
            ms = round((i + 1) * 1000 / fps) - round(i * 1000 / fps)
            if png == last: times[-1] += ms  # nothing moved: hold the frame, so the browser can rest
            else: shots.append(Image.open(io.BytesIO(png)).convert("RGBA")); times.append(ms)
            last = png
        browser.close()
    out = ROOT / "dist" / path.stem
    shots[0].save(f"{out}-still.webp", lossless=True, method=4)
    shots[0].save(f"{out}.webp", save_all=True, append_images=shots[1:], duration=times, loop=0, lossless=True, quality=60, method=3)
    return f"{path.stem}: {len(shots)} of {count} frames, {Path(f'{out}.webp').stat().st_size // 1024} KB"


def main():
    old = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    book = old / "rendered.json" if old else None
    before = json.loads(book.read_text()) if book and book.exists() else {}
    recipe = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    now, todo = {}, []
    for path in sorted((ROOT / "frames").glob("*.svg")):
        now[path.stem] = hashlib.sha256(recipe.encode() + path.read_bytes()).hexdigest()
        files = [f"{path.stem}.webp", f"{path.stem}-still.webp"]
        if before.get(path.stem) == now[path.stem] and all((old / f).exists() for f in files):
            for f in files: shutil.copy(old / f, ROOT / "dist" / f)
        else: todo.append(path)
    print(f"{len(now) - len(todo)} unchanged, filming {len(todo)}")
    with ProcessPoolExecutor(4) as pool:
        for line in pool.map(film, todo): print(line, flush=True)
    (ROOT / "dist/rendered.json").write_text(json.dumps(now, indent=1))


if __name__ == "__main__":
    main()
