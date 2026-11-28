"""Render icon.svg to the PNG icons the PWA needs. Run from the repo root: py tools/make_icons.py"""
import pathlib
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SVG = (ROOT / "icon.svg").read_text(encoding="utf-8")

with sync_playwright() as p:
    b = p.chromium.launch()
    for size in (180, 192, 512):
        pg = b.new_page(viewport={"width": size, "height": size})
        pg.set_content(
            '<style>html,body{margin:0;background:#0f0e0d}svg{display:block;width:100vw;height:100vh}</style>' + SVG
        )
        pg.screenshot(path=str(ROOT / f"icon-{size}.png"))
        pg.close()
    b.close()
print("icons written")
