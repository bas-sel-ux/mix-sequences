"""PWA: served under a sub-path like GitHub Pages (/<repo>/). Manifest + icons, the service worker
caches the shell, the app opens offline with its data, nothing loads from other hosts, and a new
release (bumped VERSION in sw.js) reaches an open app."""
import functools, http.server, json, pathlib, struct, sys, threading
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(sys.argv[1]).resolve()
ROOT = SRC.parent
OUT = pathlib.Path(sys.argv[2]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
PREFIX = "/mix-sequences/"
overrides = {}  # path below PREFIX -> bytes, to simulate a new release


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if not path.startswith(PREFIX):
            self.send_error(404); return
        rel = path[len(PREFIX):] or "index.html"
        if rel in overrides:
            body = overrides[rel]
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript" if rel.endswith(".js") else "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body); return
        self.path = "/" + rel
        super().do_GET()


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}{PREFIX}"


def png_size(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    return struct.unpack(">II", data[16:24])


errors, foreign = [], []
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    ctx.on("request", lambda r: foreign.append(r.url) if not r.url.startswith(BASE) and not r.url.startswith(("blob:", "data:")) else None)
    pg.goto(BASE)

    # manifest + icons, all relative to the sub-path
    man_href = pg.evaluate("document.querySelector('link[rel=manifest]').href")
    assert man_href == BASE + "manifest.webmanifest", man_href
    man = json.loads(pg.request.get(man_href).text())
    assert man["name"] == "Sequences" and man["display"] == "standalone", man
    assert man["background_color"] == man["theme_color"] == "#0f0e0d"
    assert man["start_url"] == "./" and man["scope"] == "./"
    for icon in man["icons"]:
        w, h = png_size(pg.request.get(BASE + icon["src"]).body())
        assert f"{w}x{h}" == icon["sizes"], (icon, w, h)
    touch = pg.evaluate("document.querySelector('link[rel=apple-touch-icon]').href")
    assert png_size(pg.request.get(touch).body()) == (180, 180)
    meta = lambda n: pg.evaluate(f"(document.querySelector('meta[name=\"{n}\"]')||{{}}).content")
    assert meta("apple-mobile-web-app-capable") == "yes"
    assert meta("apple-mobile-web-app-status-bar-style")
    assert "viewport-fit=cover" in meta("viewport")
    dock_pad = pg.evaluate("getComputedStyle(document.querySelector('.dock')).paddingBottom")
    assert dock_pad == "16px", dock_pad  # env(safe-area-inset-bottom) is 0 here; on iPhone it adds the home bar

    # service worker takes control, scoped to the sub-path
    pg.wait_for_function("navigator.serviceWorker.controller !== null", timeout=10000)
    scope = pg.evaluate("navigator.serviceWorker.ready.then(r => r.scope)")
    assert scope == BASE, scope
    cache = pg.evaluate("caches.keys()")
    assert cache == ["seqnb-v1"], cache

    # write something, go offline (airplane mode), close and reopen
    pg.click("text=+ New sequence")
    pg.fill('.tin[data-i="0"]', "Offline one")
    pg.fill('.tin[data-i="1"]', "Offline two")
    pg.click("#savebtn")
    pg.wait_for_timeout(100)
    ctx.set_offline(True)
    pg.reload(); pg.wait_for_timeout(300)
    assert pg.locator(".card").count() == 1, "data or app missing offline"
    assert pg.inner_text("#status") == "Saved on this phone"
    pg.goto(BASE + "index.html?from=homescreen"); pg.wait_for_timeout(200)
    assert pg.locator(".card").count() == 1
    pg2 = ctx.new_page()  # a cold start in airplane mode
    pg2.goto(BASE); pg2.wait_for_timeout(300)
    assert "Offline two" in pg2.inner_text("#cards")
    pg2.click('[data-act="export"]')
    pg2.wait_for_function("document.getElementById('exver').textContent !== ''")
    assert pg2.inner_text("#exver") == "App version v1"
    pg2.screenshot(path=str(OUT / "p1-offline.png"))
    pg2.close()
    ctx.set_offline(False)

    # a new release: bump VERSION in sw.js, change index.html; the open app picks it up by itself
    sw = (ROOT / "sw.js").read_text(encoding="utf-8")
    assert "const VERSION = 'v1';" in sw
    overrides["sw.js"] = sw.replace("const VERSION = 'v1';", "const VERSION = 'v2';").encode()
    html = SRC.read_text(encoding="utf-8")
    overrides["index.html"] = overrides[""] = html.replace("<title>Sequences</title>", "<title>Sequences next</title>").encode()
    pg.evaluate("navigator.serviceWorker.getRegistration().then(r => r.update())")
    pg.wait_for_function("document.title === 'Sequences next'", timeout=15000)
    pg.wait_for_timeout(300)
    assert pg.evaluate("caches.keys()") == ["seqnb-v2"]
    assert pg.locator(".card").count() == 1, "data lost on update"
    b.close()
srv.shutdown()

print("errors:", errors, "foreign requests:", foreign)
assert not errors, errors
assert not foreign, foreign  # offline must not depend on Google Fonts or any other host
print("PWA OK")
