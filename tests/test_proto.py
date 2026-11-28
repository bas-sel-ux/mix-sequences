import json, sys, pathlib
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve()
OUT.mkdir(parents=True, exist_ok=True)

def stored(pg):
    return json.loads(pg.evaluate("localStorage.getItem('seqnb-state')") or "null")

errors = []
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, accept_downloads=True)
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and "fonts" not in m.text else None)
    pg.goto(SRC.as_uri())
    pg.wait_for_timeout(300)
    assert pg.evaluate("document.documentElement.dataset.mode") == "dark"
    pg.screenshot(path=str(OUT / "1-empty.png"))
    pg.click('[data-act="theme"]')
    assert pg.evaluate("document.documentElement.dataset.mode") == "light"
    pg.screenshot(path=str(OUT / "1b-empty-light.png"))
    pg.click('[data-act="theme"]')
    assert pg.evaluate("document.documentElement.dataset.mode") == "dark"
    assert "What did you just mix?" in pg.content()

    # create a 3-track sequence
    pg.click("text=+ New sequence")
    pg.fill('.tin[data-i="0"]', "Artist A – Opening tool")
    assert pg.is_disabled("#savebtn")
    pg.fill('.tin[data-i="1"]', "Artist B – Rolling one")
    assert not pg.is_disabled("#savebtn")
    pg.click('[data-act="opennote"][data-i="0"]')
    pg.click('[data-act="chip"][data-i="0"][data-c="bass swap"]')
    pg.fill('.nin[data-i="0"]', "on the drop, 32 bars")
    pg.click("text=+ track")
    pg.fill('.tin[data-i="2"]', "Artist C – Peak thing")
    pg.click('[data-act="addlink"][data-i="2"]')
    pg.fill('.lin[data-i="2"]', "soundcloud.com/someone/peak")
    pg.screenshot(path=str(OUT / "2-editor.png"), full_page=True)
    pg.click("#savebtn")
    pg.wait_for_timeout(200)
    assert pg.locator(".card").count() == 1
    assert pg.locator(".card .trk").count() == 3
    assert "Next from" in pg.inner_text(".toast")
    href = pg.get_attribute(".lnk", "href")
    assert href == "https://soundcloud.com/someone/peak", href

    # saved straight to localStorage, no self-publish
    st = stored(pg)
    assert st and len(st["sequences"]) == 1, st
    assert st["sequences"][0]["tracks"][2]["link"] == "https://soundcloud.com/someone/peak"
    assert pg.inner_text("#status") == "Saved on this phone", pg.inner_text("#status")

    # chain mode: next from last track
    pg.click(".toast button")
    assert pg.input_value('.tin[data-i="0"]') == "Artist C – Peak thing"
    # autocomplete
    pg.fill('.tin[data-i="1"]', "artist")
    pg.wait_for_timeout(50)
    n_sugg = pg.locator(".sg").count()
    assert n_sugg >= 2, n_sugg
    pg.screenshot(path=str(OUT / "3-suggest.png"))
    pg.locator(".sg", has_text="Artist A").first.dispatch_event("pointerdown")
    pg.locator(".sg", has_text="Artist A").first.click()
    assert pg.input_value('.tin[data-i="1"]') == "Artist A – Opening tool"
    pg.click('[data-act="opennote"][data-i="0"]')
    pg.click('[data-act="chip"][data-i="0"][data-c="cut"]')
    pg.click("#savebtn")
    pg.wait_for_timeout(200)
    assert pg.locator(".card").count() == 2
    first_card = pg.inner_text(".card >> nth=0")
    assert "Transition" in first_card and "cut" in first_card, first_card

    # search
    pg.fill("#q", "bass swap")
    assert pg.locator(".card").count() == 1
    pg.fill("#q", "zzz")
    assert "Nothing matches" in pg.inner_text("#cards")
    pg.fill("#q", "")

    # edit then delete + undo
    pg.click(".card >> nth=0")
    assert pg.inner_text("h1") == "Edit sequence"
    pg.click("text=Delete sequence")
    assert pg.locator(".card").count() == 1
    pg.click(".toast button")
    assert pg.locator(".card").count() == 2

    # draft survives a reload
    pg.click("text=+ New sequence")
    pg.fill('.tin[data-i="0"]', "Half typed track")
    pg.reload()
    pg.wait_for_timeout(300)
    assert pg.input_value('.tin[data-i="0"]') == "Half typed track"
    pg.click("text=Cancel")

    # export
    pg.click("text=Export")
    txt = pg.input_value("#extext")
    assert "Artist B – Rolling one" in txt and "↓ bass swap · on the drop, 32 bars" in txt, txt
    pg.screenshot(path=str(OUT / "4-export.png"))
    # .txt backup via a plain <a download>
    assert pg.get_attribute("#exfile", "download").startswith("sequences-")
    with pg.expect_download() as dl_info:
        pg.click("#exfile")
    dl_path = OUT / dl_info.value.suggested_filename
    dl_info.value.save_as(str(dl_path))
    assert dl_path.read_text(encoding="utf-8") == txt
    assert "Saved as" in pg.inner_text("#exmsg")
    pg.click('[data-x="close"]')

    # backup reminder: one line after 14+ days without export, tap opens Export
    pg.evaluate("localStorage.setItem('seqnb-backup', String(Date.now() - 15 * 864e5))")
    pg.reload(); pg.wait_for_timeout(200)
    assert pg.inner_text("#status") == "No backup for 15 days", pg.inner_text("#status")
    assert pg.evaluate("document.getElementById('status').getClientRects().length") == 1  # one line, no wrap
    assert "warn" in pg.get_attribute("#status", "class")
    pg.screenshot(path=str(OUT / "4b-reminder.png"))
    pg.click("#status")
    assert pg.locator("#extext").count() == 1
    pg.click('[data-x="close"]')
    assert pg.inner_text("#status") == "No backup for 15 days"  # opening alone isn't a backup
    pg.click('[data-act="export"]')
    with pg.expect_download():
        pg.click("#exfile")
    pg.click('[data-x="close"]')
    assert pg.inner_text("#status") == "Saved on this phone", pg.inner_text("#status")
    pg.screenshot(path=str(OUT / "5-list.png"), full_page=True)

    # ---- genres ----
    assert pg.locator(".filters").count() == 0  # no genres yet, no filter row
    pg.click("text=+ New sequence")
    pg.click('[data-act="newg"]')
    pg.fill("#gname", "Techno")
    pg.click('.gnew [data-act="swatch"][data-c="#fb923c"]')
    pg.click('[data-act="addg"]')
    assert pg.get_attribute('[data-act="pickg"]', "aria-pressed") == "true"
    pg.fill('.tin[data-i="0"]', "Techno one")
    pg.fill('.tin[data-i="1"]', "Techno two")
    pg.screenshot(path=str(OUT / "7-genre-editor.png"))
    pg.click("#savebtn")
    pg.wait_for_timeout(100)
    first = pg.locator(".card").first
    assert "has-g" in first.get_attribute("class")
    assert first.locator(".gtag").inner_text() == "Techno"
    assert "#fb923c" in first.get_attribute("style")
    # chain keeps the genre
    pg.click(".toast button")
    assert pg.get_attribute('[data-act="pickg"]', "aria-pressed") == "true"
    pg.click("text=Cancel")
    # filter row
    assert pg.locator(".filters .fchip").count() == 3  # All, Techno, No genre
    pg.click('.fchip:has-text("Techno")')
    assert pg.locator(".card").count() == 1
    # new sequence inside an active filter is preset to that genre; create a second genre via Enter
    pg.click("text=+ New sequence")
    assert pg.get_attribute('[data-act="pickg"]', "aria-pressed") == "true"
    pg.click('[data-act="newg"]')
    pg.fill("#gname", "Downtempo")
    pg.press("#gname", "Enter")
    pressed = pg.locator('[data-act="pickg"][aria-pressed="true"]').inner_text()
    assert pressed == "Downtempo", pressed
    pg.fill('.tin[data-i="0"]', "Slow one")
    pg.fill('.tin[data-i="1"]', "Slower one")
    pg.click("#savebtn")
    pg.wait_for_timeout(100)
    assert pg.locator(".card").count() == 1  # still filtered to Techno
    pg.click('.fchip:has-text("All")')
    assert pg.locator(".card").count() == 4
    pg.fill("#q", "downtempo")
    assert pg.locator(".card").count() == 1
    pg.fill("#q", "")
    pg.screenshot(path=str(OUT / "8-genre-list.png"), full_page=True)
    # edit genres: rename, recolour, delete
    pg.click("text=Edit genres")
    pg.click('.grow:has(input[value="Techno"]) [data-c="#7f1d1d"]')
    pg.fill('.grow:has(input[value="Techno"]) .gren', "Hard techno")
    pg.screenshot(path=str(OUT / "9-edit-genres.png"))
    pg.click('.grow:has(input[value="Downtempo"]) [data-x="gdel"]')
    assert "Tap again" in pg.inner_text('.grow:has(input[value="Downtempo"]) [data-x="gdel"]')
    pg.click('.grow:has(input[value="Downtempo"]) [data-x="gdel"]')
    assert pg.locator(".grow").count() == 1
    assert [g["name"] for g in stored(pg)["genres"]] == ["Hard techno"]
    pg.click('[data-x="close"]')
    assert pg.locator(".card").count() == 4
    assert pg.locator(".gtag", has_text="Hard techno").count() == 1
    assert "#7f1d1d" in pg.locator(".card.has-g").first.get_attribute("style")
    pg.click("text=Export")
    assert "[Hard techno]" in pg.input_value("#extext")
    pg.click('[data-x="close"]')

    # data survives closing the app: reload keeps everything (the PWA's only store is localStorage)
    pg.reload(); pg.wait_for_timeout(300)
    assert pg.locator(".card").count() == 4, pg.locator(".card").count()
    assert pg.locator(".gtag", has_text="Hard techno").count() == 1
    assert pg.inner_text("#status") == "Saved on this phone"
    assert "window.claude" not in pg.content() and 'id="data"' not in pg.content()
    saved = pg.evaluate("localStorage.getItem('seqnb-state')")
    seed = "localStorage.setItem('seqnb-state', " + json.dumps(saved) + ");"

    # dark theme + desktop width look (fresh browser seeded with the same data)
    ctx3 = b.new_context(viewport={"width": 1100, "height": 800}, color_scheme="dark")
    ctx3.add_init_script(seed)
    pg3 = ctx3.new_page()
    pg3.goto(SRC.as_uri())
    pg3.wait_for_timeout(300)
    assert pg3.locator(".card").count() == 4
    pg3.screenshot(path=str(OUT / "6-dark-desktop.png"))
    # no horizontal overflow at 360px
    ctx4 = b.new_context(viewport={"width": 360, "height": 740})
    ctx4.add_init_script(seed)
    pg4 = ctx4.new_page()
    pg4.goto(SRC.as_uri())
    pg4.wait_for_timeout(200)
    sw = pg4.evaluate("document.documentElement.scrollWidth")
    assert sw <= 360, sw
    b.close()

print("errors:", errors)
print("ALL OK")
