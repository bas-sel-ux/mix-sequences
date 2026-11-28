"""Dark mode must win even when the host forces a light theme on the page."""
import sys, pathlib
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve()
HOST = """
document.addEventListener('DOMContentLoaded', () => {
  document.documentElement.setAttribute('data-theme', 'light');
  document.documentElement.style.colorScheme = 'light';
});
"""
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}, color_scheme="light", device_scale_factor=2)
    ctx.add_init_script(HOST)
    pg = ctx.new_page()
    pg.goto(SRC.as_uri()); pg.wait_for_timeout(300)
    bg = pg.evaluate("getComputedStyle(document.body).backgroundColor")
    print("body bg (should be dark):", bg)
    assert bg == "rgb(15, 14, 13)", bg
    pg.click("text=+ New sequence")
    card_bg = pg.evaluate("getComputedStyle(document.querySelector('.tin')).backgroundColor")
    assert card_bg == "rgb(25, 23, 21)", card_bg
    # compact icons: no '+ link' text rows, two icons on track 1, one on the last
    assert pg.locator("text=+ link").count() == 0
    assert pg.locator('.trow >> nth=0 >> .ib').count() == 2
    assert pg.locator('.trow >> nth=1 >> .ib').count() == 1
    pg.fill('.tin[data-i="0"]', "A - First (D out)")
    pg.fill('.tin[data-i="1"]', "Second")
    pg.click('[data-act="opennote"][data-i="0"]')
    assert pg.locator('.nin[data-i="0"]').count() == 1
    pg.click('[data-act="opennote"][data-i="0"]')
    assert pg.locator('.nin[data-i="0"]').count() == 0
    pg.click('[data-act="addlink"][data-i="1"]')
    pg.fill('.lin[data-i="1"]', "soundcloud.com/x")
    pg.click('[data-act="addlink"][data-i="1"]')
    assert pg.locator('.lin').count() == 0
    assert pg.get_attribute('[data-act="addlink"][data-i="1"]', "aria-pressed") == "true"
    pg.screenshot(path=str(OUT / "d1-editor-dark.png"))
    pg.click("text=Cancel")
    pg.click('[data-act="theme"]')
    bg2 = pg.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg2 == "rgb(239, 236, 231)", bg2
    b.close()
print("DARK OK")
