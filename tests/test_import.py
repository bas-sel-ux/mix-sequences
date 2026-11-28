import sys, pathlib
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve()
OUT.mkdir(parents=True, exist_ok=True)

NOTES = """A (bass out) - Sammy W & Tobus (D out)
B - Got the fire


NWA, Ice Cube  (D out - C end)
Yankk - Eazy Says (D out)
A - Two tails bath time (D out)
B - Micheal Bibi Got the fire (Loop G)
A - Premiere_ josh Butler Need Me (D out slowly)
Chic Good Times (D out)
Castion - Castion- Quimbara (Loop H 8bar)
B - seperation paswa - (Loop H 8bar)
B - waddup- (D, cut before next beat drop)
A - Deep City Groove Police brutality (Loop H 4 or 8)
Ice Ice Baby (D out)
Crystal Waters - Gypsy woman (C out)
B - Safar(FR) - Love parade

Track with bpm (D out, 126)
Other one 124 bpm
A-ha - Take on me (Original Mix)

lonely single line
"""

errors = []
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(SRC.as_uri()); pg.wait_for_timeout(300)

    pg.click("text=Paste notes")
    pg.fill("#imptext", NOTES)
    summary = pg.inner_text("#impsum")
    print("summary:", summary)
    assert summary.startswith("3 sequences · 18 tracks"), summary
    assert "1 single line skipped" in summary
    pg.screenshot(path=str(OUT / "i1-preview.png"))
    pg.click("#impbtn")
    pg.wait_for_timeout(150)
    assert pg.locator(".card").count() == 3

    cards = pg.locator(".card")
    # order kept: first pasted group is first card
    c0 = cards.nth(0).inner_text()
    assert "Sammy W & Tobus" in c0 and "bass out" in c0 and "next in at" in c0, c0
    c1 = cards.nth(1)
    t1 = c1.inner_text()
    print(t1)
    names = c1.locator(".trk").all_inner_texts()
    assert len(names) == 13, len(names)
    assert names[0].strip() == "NWA, Ice Cube", names[0]
    assert names[7].endswith("seperation paswa"), names[7]
    assert names[8].endswith("waddup"), names[8]
    assert "ends at" in t1 and "keeps running" in t1 and "loop" in t1 and "8 bars" in t1 and "4 or 8 bars" in t1
    assert "cut at" in t1 and "cut before next beat drop" in t1 and "slowly" in t1
    assert "Safar(FR) - Love parade" in t1
    c2 = cards.nth(2).inner_text()
    assert "126 BPM" in c2 and "124 BPM" in c2, c2
    assert "A-ha - Take on me (Original Mix)" in c2, c2  # not mistaken for cue A, bracket kept in the name
    pg.screenshot(path=str(OUT / "i2-list.png"), full_page=True)

    # export, then paste the export back in: must reproduce the same lines
    pg.click("text=Export")
    exp1 = pg.input_value("#extext")
    print(exp1)
    pg.click('[data-x="close"]')
    pg.click("text=Paste notes")
    pg.fill("#imptext", exp1)
    assert pg.inner_text("#impsum").startswith("3 sequences · 18 tracks"), pg.inner_text("#impsum")
    pg.click("#impbtn"); pg.wait_for_timeout(100)
    pg.click("text=Export")
    exp2 = pg.input_value("#extext")
    body1 = exp1.split("\n", 2)[2]
    assert exp2.count(body1.strip()) == 2 or body1.strip() in exp2, "round trip changed text"
    for line in body1.strip().splitlines():
        assert exp2.count(line) >= 2, line
    pg.click('[data-x="close"]')

    # editing keeps the shorthand and shows a live hint
    pg.locator(".card", has_text="NWA, Ice Cube").first.click()
    v = pg.input_value('.tin[data-i="0"]')
    assert v.startswith("NWA, Ice Cube (D out - C end)") or "(D out - C end)" in v, v
    pg.fill('.tin[data-i="1"]', "A - Something new (Loop H 8bar)")
    hint = pg.inner_text('.cuehint[data-h="1"]')
    assert "starts at" in hint and "loop" in hint and "8 bars" in hint, hint
    pg.screenshot(path=str(OUT / "i3-editor.png"))
    pg.click("#savebtn"); pg.wait_for_timeout(100)
    assert pg.locator(".card", has_text="Something new").count() == 1
    b.close()

print("errors:", errors)
assert not errors
print("IMPORT OK")
