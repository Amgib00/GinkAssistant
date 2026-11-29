"""The website (0.1.166): the home page's map is a real one -- MapLibre GL in Gink's light style, drawn from the
website's own tiles and letters (website/assets/map, tools/make_hero_map.py), over the picture of the same map until
it's ready, with the pins on their places and nothing loaded from anyone else -- and a docs page, "How to use Gink"."""
import functools
import http.server
import json
import os
import re
import sys
import threading

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
VENDOR = os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "vendor")
MAP = os.path.join(ROOT, "website", "assets", "map")


def read(*p):
    return open(os.path.join(ROOT, *p), encoding="utf-8").read()


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    import build_website
    out = str(tmp_path_factory.mktemp("site") / "_site")
    old = build_website.OUT
    build_website.OUT = out
    try:
        build_website.build()
    finally:
        build_website.OUT = old
    return out


def _labels(tile_bytes):
    """The words a tile's labels can show (names and road numbers)."""
    import make_hero_map as m
    words = []
    for num, _, layer in m._fields(tile_bytes):
        keys, values = [], []
        for n2, _, v in m._fields(layer):
            if n2 == 3:
                keys.append(v.decode())
            elif n2 == 4:
                values.append(m._value(v))
        for n2, _, f in m._fields(layer):                            # keys and values pair through each feature's tags
            if n2 != 2:
                continue
            tags = next((m._unpacked(v) for n3, _, v in m._fields(f) if n3 == 2), [])
            for i in range(0, len(tags) - 1, 2):
                if keys[tags[i]] in m.LABEL_KEYS and isinstance(values[tags[i + 1]], str):
                    words.append(values[tags[i + 1]])
    return words


def _layers(tile_bytes):
    import make_hero_map as m
    out = {}
    for num, _, layer in m._fields(tile_bytes):
        name = next(v.decode() for n2, _, v in m._fields(layer) if n2 == 1)
        out[name] = sum(1 for n2, _, _v in m._fields(layer) if n2 == 2)
    return out


# ---------------------------------------------------------------- the pieces
def test_the_home_page_map_comes_from_the_website_itself(site):
    import make_hero_map as m
    from ginkassistant.services import map_style
    for name in ("maplibre-gl.js", "maplibre-gl.css", "MAPLIBRE-LICENSE.txt"):          # the library, copied at build
        assert open(os.path.join(site, "assets", "vendor", name), "rb").read() == open(os.path.join(VENDOR, name), "rb").read()
    style = json.load(open(os.path.join(site, "assets", "map", "style.json"), encoding="utf-8"))
    src = style["sources"]["omt"]
    assert src["tiles"] == ["GINK_MAP/t/{z}/{x}/{y}.pbf"] and style["glyphs"] == "GINK_MAP/fonts/{fontstack}/{range}.pbf"
    assert (src["minzoom"], src["maxzoom"]) == (min(m.ZOOMS), max(m.ZOOMS)) and src["bounds"] == list(m.AREA)
    assert style["metadata"]["gink:theme"] == "light" and [l["id"] for l in style["layers"]] == \
        [l["id"] for l in map_style.style("light", "", "en")["layers"]]                # Gink's own style, as the apps draw it
    fonts = {f for l in style["layers"] for f in l.get("layout", {}).get("text-font", [])}
    assert fonts == {"regular", "bold", "italic"}
    # every tile the map can ask for is there, cut down to what the style draws
    used = {l["source-layer"] for l in style["layers"] if "source-layer" in l}
    letters = set()
    for z in m.ZOOMS:
        for _, x, y in m.area_tiles(z):
            data = open(os.path.join(MAP, "t", str(z), str(x), f"{y}.pbf"), "rb").read()
            layers = _layers(data)
            assert layers and set(layers) <= used and "housenumber" not in layers, (z, x, y, layers)
            for word in _labels(data):
                letters.update(word)
                letters.update(word.upper())
    assert {"ü", "Z", "L"} <= letters
    # and every letter a label can show, in each of the three fonts
    for font in fonts:
        for start in sorted({ord(c) // 256 * 256 for c in letters}):
            raw = open(os.path.join(MAP, "fonts", font, f"{start}-{start + 255}.pbf"), "rb").read()
            have = set()
            for num, _, stack in m._fields(raw):
                for n2, _, g in m._fields(stack):
                    if n2 == 3:
                        have.add(next(v for n3, _, v in m._fields(g) if n3 == 1))
            need = {ord(c) for c in letters if start <= ord(c) < start + 256}
            assert need <= have, (font, start, sorted(chr(c) for c in need - have))
    # the picture stays as the placeholder; the pins carry their places
    page = open(os.path.join(site, "index.html"), encoding="utf-8").read()
    assert re.search(r'<script src="assets/hero-map\.js\?v=[0-9a-f]{10}"></script>', page)
    assert 'data-hero-map' in page and 'src="assets/hero-map.png"' in page
    assert re.findall(r'class="pin p\d" data-at="([\d.]+,[\d.]+)"', page) == ["47.3703,8.5481", "47.37161,8.54393",
                                                                              "47.37259,8.53231"]
    assert "&copy; OpenStreetMap" in page and "OpenMapTiles" in page
    js = read("website", "assets", "hero-map.js")
    assert "webgl2" in js and "saveData" in js and "cooperativeGestures: true" in js and "keyboard: false" in js
    assert re.findall(r"https?://", js) == []                          # nothing from anyone else
    assert "OFL" in read("website", "assets", "map", "OFL-Noto.txt") and "Open Database License" in read("website", "assets", "map", "README.md")


def test_the_map_tool_keeps_only_what_the_style_draws():
    import make_hero_map as m

    def tile(layers):
        out = b""
        for name, feats in layers:
            keys, vals, fs = [], [], b""
            for props, geom in feats:
                tags = []
                for k, v in props.items():
                    if k not in keys:
                        keys.append(k)
                    raw = m._field(1, v.encode()) if isinstance(v, str) else m._field(4, v)
                    if raw not in vals:
                        vals.append(raw)
                    tags += [keys.index(k), vals.index(raw)]
                fs += m._field(2, m._field(2, m._packed(tags)) + m._field(3, 1) + m._field(4, m._packed(geom)))
            lay = (m._field(15, 2) + m._field(1, name.encode()) + fs + b"".join(m._field(3, k.encode()) for k in keys)
                   + b"".join(m._field(4, v) for v in vals) + m._field(5, 4096))
            out += m._field(3, lay)
        return out
    point = [9, 2048 * 2, 2048 * 2]                                    # MoveTo(1) to the tile's middle (zigzag)
    far = [9, 9000 * 2, 9000 * 2]                                      # far outside the area
    raw = tile([("poi", [({"name": "Kunsthaus Zürich", "class": "museum", "rank": 3, "name:fr": "Musée"}, point),
                         ({"name": "Kiosk", "class": "shop", "rank": 40}, point),               # too minor
                         ({"name": "Parkhaus", "class": "parking", "rank": 1}, point),          # never shown
                         ({"name": "Zürich Selnau", "class": "railway", "rank": 60}, point),    # stations: always
                         ({"name": "Far away", "class": "museum", "rank": 1}, far)]),
                ("housenumber", [({"housenumber": "12"}, point)])])
    layers_used, keys_used = m._style_needs()
    letters = set()
    out = m.slim_tile(raw, layers_used, keys_used, letters, box=(0, 0, 4096, 4096))
    assert _layers(out) == {"poi": 2}
    assert sorted(_labels(out)) == ["Kunsthaus Zürich", "Zürich Selnau"]
    assert b"name:fr" not in out and b"Mus\xc3\xa9e" not in out and "ü" in letters and "Ü" in letters
    assert m.area_tiles(14) and all(z == 14 for z, _, _ in m.area_tiles(14))


# ---------------------------------------------------------------- in a real browser
@pytest.fixture
def served(site):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_the_home_page_map_in_a_real_browser(served):
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        except Exception as exc:
            pytest.skip(f"no browser here: {exc}")
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        if not page.evaluate("!!document.createElement('canvas').getContext('webgl2')"):
            browser.close()
            pytest.skip("no WebGL 2 in this browser")
        errors, asked = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: asked.append(r.url))
        page.goto(served + "/index.html")
        page.wait_for_selector(".map.is-live .maplibregl-canvas", timeout=30000)
        page.wait_for_timeout(700)
        w, h = page.evaluate("(() => { const r = document.querySelector('.map').getBoundingClientRect(); return [r.width, r.height]; })()")
        where = page.evaluate("[...document.querySelectorAll('.map .pin')].map(p => [parseFloat(p.style.left), parseFloat(p.style.top)])")
        for (x, y), (px, py) in zip(where, [(88.50, 81.25), (68.17, 59.77), (11.50, 43.75)]):   # where the picture has them
            assert abs(x - px / 100 * w) < 2 and abs(y - py / 100 * h) < 2, (where, w, h)
        mine = lambda u: u.startswith(served) or u.startswith("blob:" + served)    # (blob: the map's own worker)
        assert all(mine(u) for u in asked), [u for u in asked if not mine(u)]
        assert any("/assets/map/t/13/" in u for u in asked) and any("/assets/map/fonts/" in u for u in asked)
        assert page.evaluate("document.querySelector('.maplibregl-canvas').getAttribute('tabindex')") == "-1"
        box = page.locator(".map-live").bounding_box()
        # a plain scroll over it scrolls the page, not the map
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.wheel(0, -120)
        page.wait_for_timeout(500)
        assert page.evaluate("[...document.querySelectorAll('.map .pin')].map(p => [parseFloat(p.style.left), parseFloat(p.style.top)])") == where
        # dragged: the map moves, the pins with it
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] / 2 - 60, box["y"] + box["height"] / 2 + 20, steps=8)
        page.mouse.up()
        page.wait_for_timeout(400)
        moved = page.evaluate("[...document.querySelectorAll('.map .pin')].map(p => [parseFloat(p.style.left), parseFloat(p.style.top)])")
        d = [(a[0] - b[0], a[1] - b[1]) for a, b in zip(moved, where)]          # (a little more: the drag glides on)
        assert d[0][0] < -50 and d[0][1] > 15 and all(abs(x - d[0][0]) < 1 and abs(y - d[0][1]) < 1 for x, y in d), (where, moved)
        assert not errors, errors
        # no WebGL 2 (an older engine): the picture stays, and the map library isn't even fetched
        old = browser.new_page(viewport={"width": 1280, "height": 900})
        old.add_init_script("""(() => { const get = HTMLCanvasElement.prototype.getContext;
            HTMLCanvasElement.prototype.getContext = function (kind) { return kind === 'webgl2' ? null : get.apply(this, arguments); }; })()""")
        seen = []
        old.on("request", lambda r: seen.append(r.url))
        old.goto(served + "/index.html")
        old.wait_for_timeout(1500)
        assert old.locator(".map-live").count() == 0 and old.locator(".map.is-live").count() == 0
        assert old.evaluate("document.querySelector('.map img').complete && document.querySelector('.map img').naturalWidth") == 800
        assert not [u for u in seen if "maplibre" in u or "/assets/map/" in u]
        browser.close()


# ---------------------------------------------------------------- the docs page
def test_the_docs_page(site):
    import build_website
    page = open(os.path.join(site, "docs.html"), encoding="utf-8").read()
    assert "<title>Docs | Gink</title>" in page and '<a href="docs.html" aria-current="page">Docs</a>' in page
    toc = re.findall(r'<li><a href="#([a-z]+)">', page)
    heads = re.findall(r'<h2 id="([a-z]+)">', page)
    assert toc == heads and len(toc) >= 10                                  # contents and sections line up
    for words in ("Chat memory", "watches it", "first 30 minutes", "Run", "Preview", "what&rsquo;s the news?",
                  "Scheduled tasks", "tccutil reset Microphone com.amgib.ginkassistant", "32-bit"):
        assert words in page, words
    assert "{{" not in page and "https://gink-server.onrender.com/app" in page
    for href in set(re.findall(r'href="([a-z-]+\.html)(?:#[a-z]+)?"', page)):    # every link goes to a page that exists
        assert os.path.exists(os.path.join(site, href)), href
    # every page's menu and footer lead to it
    for name in ("index.html", "features.html", "developers.html"):
        other = open(os.path.join(site, name), encoding="utf-8").read()
        assert '<a href="docs.html">Docs</a>' in other and '<li><a href="docs.html">How to use Gink</a></li>' in other
    assert ("docs.html", "Docs") in build_website.NAV
