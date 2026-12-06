"""The full map in a real browser (0.1.174): rated pins and kind pins with their names, place cards over the map (photo,
rating and kind, open now -- worked out on the device from the place's hours), a place's details, the photo grid with
what to do there, Data saver, and the full map's own page (/map: search, the chips, a frame for Genie and the console).
Real vector tiles of central Zurich (the website's hero map) so the map is drawn for real; set GINK_SHOTS=DIR to keep
screenshots."""
import base64
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
VENDOR = os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "vendor")
TILES = os.path.join(ROOT, "website", "assets", "map", "t")
FONTS = os.path.join(ROOT, "website", "assets", "map", "fonts")
SHOTS = os.environ.get("GINK_SHOTS", "")
JPEG = base64.b64decode("/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/"
                        "yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k=")
ALL_DAY, WEEKDAYS = [[[0, 1440]]] * 7, [[[480, 1080]]] * 5 + [[[540, 900]], []]
CLOSED = [[]] * 7
PLACES = [
    {"name": "Zürich HB", "lat": 47.37802, "lon": 8.54019, "category": "transport", "note": "Trains to everywhere",
     "tip": "Catch a train anywhere", "ref": "osm:way/1"},
    {"name": "Café Sprüngli", "lat": 47.36975, "lon": 8.53896, "category": "cafe", "note": "Famous for Luxemburgerli",
     "tip": "Pair hot tea with pastries"},
    {"name": "Zeughauskeller", "lat": 47.37083, "lon": 8.53926, "category": "food", "tip": "Sample a hearty Swiss plate"},
    {"name": "Kunsthaus Zürich", "lat": 47.37036, "lon": 8.54809, "category": "museum", "note": "Swiss and modern art"},
    {"name": "Lindenhof", "lat": 47.37306, "lon": 8.54076, "category": "sight", "note": "Old town lookout"},
]
INFO = {
    "Zürich HB": {"found": True, "kind": "transport", "label": "Train station", "week": ALL_DAY, "utc_offset": 60,
                  "photo": "https://gink.test/place/img/hb", "photo_credit": "Awa Diop, CC BY-SA 4.0",
                  "photo_page": "https://commons.wikimedia.org/wiki/File:HB.jpg", "address": "Bahnhofplatz, Zürich",
                  "website": "https://www.sbb.ch", "links": {"osm": "https://www.openstreetmap.org/way/1"}, "sources": ["OpenStreetMap"]},
    "Café Sprüngli": {"found": True, "kind": "cafe", "label": "Café", "rating": 8.9, "rating_scale": 10, "ratings": 412,
                      "rating_source": "Foursquare", "week": CLOSED, "utc_offset": 60, "photo": "https://gink.test/place/img/cafe",
                      "photo_credit": "Foursquare", "phone": "+41 44 224 46 46", "address": "Bahnhofstrasse 21",
                      "links": {"osm": "https://www.openstreetmap.org/node/2", "foursquare": "https://foursquare.com/v/x"},
                      "sources": ["OpenStreetMap", "Foursquare"]},
    "Zeughauskeller": {"found": True, "kind": "food", "label": "Restaurant", "cuisine": "Swiss", "photo": "https://gink.test/place/img/food",
                       "photo_credit": "Jean Muster, CC BY 4.0", "links": {"osm": "https://www.openstreetmap.org/node/3"},
                       "sources": ["OpenStreetMap"]},
    "Kunsthaus Zürich": {"found": True, "kind": "museum", "label": "Art museum", "week": WEEKDAYS, "utc_offset": 60,
                         "hours": "Mo-Fr 08:00-18:00; Sa 09:00-15:00", "links": {"osm": "https://www.openstreetmap.org/node/4"},
                         "sources": ["OpenStreetMap"]},
    "Lindenhof": {"found": False, "links": {}, "sources": []},
}


def _browser(p):
    try:
        return p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    except Exception as exc:
        pytest.skip(f"no browser here: {exc}")


def _serve(page, seen, photos=None):
    from ginkassistant.services import map_style

    def vendor(route):
        name = route.request.url.split("/vendor/")[1].split("?")[0]
        route.fulfill(status=200, body=open(os.path.join(VENDOR, name), "rb").read(),
                      content_type="text/css" if name.endswith(".css") else "application/javascript")

    def style(route):
        q = dict(re.findall(r"[?&](\w+)=([^&]*)", route.request.url))
        route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
                      body=json.dumps(map_style.style(q.get("theme", "light"), "https://gink.test", q.get("lang", "en"))))

    def tile(route):
        m = re.search(r"/vmap/t/(\d+)/(\d+)/(\d+)\.pbf", route.request.url)
        f = os.path.join(TILES, *m.groups()[:2], m.group(3) + ".pbf") if m else ""
        if f and os.path.exists(f):
            route.fulfill(status=200, body=open(f, "rb").read(), content_type="application/x-protobuf",
                          headers={"Access-Control-Allow-Origin": "*"})
        else:
            route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*"})

    def font(route):
        m = re.search(r"/vmap/fonts/([^/]+)/([\d-]+)\.pbf", route.request.url)
        stack = urllib.parse.unquote(m.group(1)).lower()
        f = os.path.join(FONTS, "bold" if "bold" in stack else "italic" if "italic" in stack else "regular", m.group(2) + ".pbf")
        if os.path.exists(f):
            route.fulfill(status=200, body=open(f, "rb").read(), content_type="application/x-protobuf",
                          headers={"Access-Control-Allow-Origin": "*"})
        else:
            route.fulfill(status=404, headers={"Access-Control-Allow-Origin": "*"})

    def details(route):
        seen["details"].append(route.request.url)
        asked = json.loads(urllib.parse.parse_qs(urllib.parse.urlparse(route.request.url).query)["p"][0])
        route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
                      body=json.dumps({"places": [dict(INFO.get(a["name"], {"found": False}), name=a["name"]) for a in asked]}))

    def img(route):
        seen["img"].append(route.request.url)
        name = route.request.url.rsplit("/", 1)[1]
        body = open(photos[name], "rb").read() if photos and name in photos else JPEG
        route.fulfill(status=200, body=body, content_type="image/jpeg")
    page.route("**/vendor/**", vendor)
    page.route("**/vmap/style.json**", style)
    page.route("**/vmap/t/**", tile)
    page.route("**/vmap/fonts/**", font)
    page.route("**/places/details**", details)
    page.route("**/place/img/**", img)


def _block():
    from ginkassistant.services.markdown_render import render_markdown_body
    return render_markdown_body("A Saturday in the old town.\n\n```map\n" + json.dumps({"title": "A Saturday in Zurich",
                                                                                       "places": PLACES}) + "\n```")


def _photos():
    """Stand-in photos for screenshots (GINK_SHOT_PHOTOS=dir with hb.jpg, cafe.jpg, food.jpg), else plain JPEGs."""
    d = os.environ.get("GINK_SHOT_PHOTOS", "")
    return {n: os.path.join(d, n + ".jpg") for n in ("hb", "cafe", "food") if d and os.path.exists(os.path.join(d, n + ".jpg"))}


def _unhash(url):
    h = url.split("#", 1)[1]
    return json.loads(base64.urlsafe_b64decode(h + "=" * (-len(h) % 4)).decode())


def test_the_full_map_in_the_chat(tmp_path):
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    from ginkassistant.ui.web_chat_view import _build_page_html
    f = tmp_path / "page.html"
    f.write_text(_build_page_html("Hi", "x"), encoding="utf-8")
    seen = {"details": [], "img": []}
    with sync_playwright() as p:
        browser = _browser(p)
        page = browser.new_page(viewport={"width": 1280, "height": 1000}, device_scale_factor=2 if SHOTS else 1)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        _serve(page, seen, _photos())
        page.goto(f.as_uri())
        if not page.evaluate("!!document.createElement('canvas').getContext('webgl')"):
            browser.close()
            pytest.skip("no WebGL in this browser")
        page.evaluate("window.GINK_ICONS = 'https://gink.test'; document.body.classList.add('theme-dark')")
        page.evaluate("([html]) => { addAssistantMessage('m1', ''); finalizeMessage('m1', html); }", [_block()])
        page.wait_for_selector(".gmap .maplibregl-canvas", timeout=20000)
        page.wait_for_function("document.querySelectorAll('.gm-grid .gm-tile').length === 3", timeout=15000)
        # one request for the whole map, with the place's id when the answer gave one
        assert len(seen["details"]) == 1
        asked = json.loads(urllib.parse.parse_qs(urllib.parse.urlparse(seen["details"][0]).query)["p"][0])
        assert [a["name"] for a in asked] == [p["name"] for p in PLACES] and asked[0]["ref"] == "osm:way/1"
        # the pins: a rating when a source has one, else what kind of place it is -- each with its name
        pills = page.evaluate("[...document.querySelectorAll('.gmap .gm-mk')].map(m => [m.querySelector('.gm-pill').className, "
                              "m.querySelector('.gm-pill').textContent, m.querySelector('.gm-lbl').textContent])")
        assert pills[1] == ["gm-pill", "8.9", "Café Sprüngli"]
        assert pills[0][0] == "gm-pill ic" and pills[0][1] == "" and pills[0][2] == "Zürich HB"
        # the cards over the map: open now (worked out here from the hours), the kind, the rating
        cards = page.evaluate("[...document.querySelectorAll('.gm-card')].map(c => [c.querySelector('.gm-nm').textContent, "
                              "c.querySelector('.gm-meta').textContent, c.querySelector('.gm-open').textContent])")
        assert cards[0] == ["Zürich HB", "Train station", "Open 24 hours"]
        assert cards[1][1] == "8.9·Café" and cards[1][2] == "Closed"
        assert cards[2][1] == "Restaurant · Swiss" and cards[4] == ["Lindenhof", "Sight", "Old town lookout"]
        assert page.locator(".gm-card .gm-open .yes").count() == 1 and page.evaluate(
            "getComputedStyle(document.querySelector('.gm-open .yes')).color") == "rgb(61, 214, 140)"   # dark: a light green
        assert "Powered by Foursquare" in page.locator(".gm-attr").inner_text()
        # the photo grid: what to do there, under the map
        tiles = page.evaluate("[...document.querySelectorAll('.gm-tile')].map(t => [t.querySelector('b').textContent, t.title])")
        assert tiles[0] == ["Catch a train anywhere", "Photo: Awa Diop, CC BY-SA 4.0"]
        assert all(u.startswith("https://gink.test/place/img/") for u in seen["img"])
        # the full map in its own page: the places after the #
        full = page.get_attribute(".gm-fullbtn", "href")
        assert full.startswith("https://gink.test/map#") and _unhash(full)["places"][1]["tip"] == "Pair hot tea with pastries"
        if SHOTS:
            page.evaluate("document.querySelector('.gmap').scrollIntoView({block: 'center'})")
            page.wait_for_timeout(1800)
            page.locator(".gmap").screenshot(path=os.path.join(SHOTS, "gink-0.1.174-map-dark.png"))
        # a card: the place on the map; the same card again: its details
        page.locator(".gm-card").nth(1).click()
        page.wait_for_function("document.querySelectorAll('.gmap .gm-mk')[1].classList.contains('on')", timeout=15000)
        assert page.locator(".gm-sheet.on").count() == 0 and "on" in page.locator(".gm-card").nth(1).get_attribute("class")
        page.locator(".gm-card").nth(1).click()
        page.wait_for_selector(".gm-sheet.on")
        sheet = page.locator(".gm-sheet.on")
        assert sheet.locator(".gm-sh-nm").inner_text() == "Café Sprüngli"
        assert sheet.locator(".gm-sh-meta").inner_text().startswith("8.9/10 (412)")
        assert sheet.locator('[data-a="dir"]').get_attribute("href").startswith(("https://www.google.com/maps/dir/", "https://maps.apple.com/"))
        assert sheet.locator('[data-a="tel"]').get_attribute("href") == "tel:+41442244646"
        assert "Powered by Foursquare" in sheet.locator(".gm-sh-src").inner_text()
        sheet.locator(".gm-sh-more").click()
        assert sheet.locator(".gm-sh-hours div").count() == 7
        if SHOTS:
            page.wait_for_timeout(500)
            page.locator(".gmap").screenshot(path=os.path.join(SHOTS, "gink-0.1.174-place-dark.png"))
        page.keyboard.press("Escape")
        assert page.locator(".gm-sheet.on").count() == 0 and page.locator(".gmap-overlay").count() == 0
        # a photo opens its place
        page.locator(".gm-tile").nth(2).click()
        page.wait_for_selector(".gm-sheet.on")
        assert page.locator(".gm-sheet.on .gm-sh-nm").inner_text() == "Zeughauskeller"
        assert page.locator(".gm-sheet.on .gm-sh-cr").inner_text() == "Photo: Jean Muster, CC BY 4.0"
        page.keyboard.press("Escape")
        # kept in this browser: the next map with these places asks nothing
        page.evaluate("([html]) => { addAssistantMessage('m2', ''); finalizeMessage('m2', html); }", [_block()])
        page.wait_for_function("document.querySelectorAll('.gmap').length === 2 && document.querySelectorAll('.gmap')[1].querySelectorAll('.gm-tile').length === 3", timeout=15000)
        assert len(seen["details"]) == 1
        # Data saver: no photo grid, no photos on the cards
        page.evaluate("window.ginkDataSaver = function () { return true; }")
        page.evaluate("([html]) => { addAssistantMessage('m3', ''); finalizeMessage('m3', html); }", [_block()])
        page.wait_for_function("document.querySelectorAll('.gmap').length === 3 && document.querySelectorAll('.gmap')[2].querySelectorAll('.gm-card').length === 5")
        page.wait_for_timeout(600)
        assert page.evaluate("document.querySelectorAll('.gmap')[2].querySelectorAll('.gm-tile, .gm-ph img').length") == 0
        assert not errors, errors
        browser.close()


def test_the_full_map_page(tmp_path):
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    html = open(os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "map.html"), encoding="utf-8").read()
    seen = {"details": [], "img": [], "nearby": [], "geo": []}
    nearby = {"title": "Cafés and bakeries near Zürich", "kind": "cafe", "source": "OpenStreetMap",
              "places": [{"name": "Café Sprüngli", "lat": 47.36975, "lon": 8.53896, "kind": "cafe", "label": "Café", "ref": "osm:node/2",
                          "distance": 640}, {"name": "Zeughauskeller", "lat": 47.37083, "lon": 8.53926, "kind": "food",
                                              "label": "Restaurant", "ref": "osm:node/3", "distance": 520}]}

    def near(route):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(route.request.url).query)
        seen["nearby"].append(q)
        if q.get("q") == ["Lindenhof"]:
            route.fulfill(status=422, content_type="application/json", body=json.dumps({"detail": "Say what kind of place"}))
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(nearby))

    def geo(route):
        seen["geo"].append(route.request.url)
        route.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"places": [{"name": "Lindenhof", "lat": 47.37306, "lon": 8.54076, "display": "Lindenhof, Zürich", "osm": "way/7"}]}))
    with sync_playwright() as p:
        browser = _browser(p)
        page = browser.new_page(viewport={"width": 1200, "height": 820}, color_scheme="light",
                                device_scale_factor=2 if SHOTS else 1)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        _serve(page, seen, _photos())
        page.route("https://gink.test/map**", lambda r: r.fulfill(status=200, body=html, content_type="text/html"))
        page.route("**/places/nearby**", near)
        page.route("**/geo/search**", geo)
        data = {"title": "A Saturday in Zurich", "places": PLACES}
        h = base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
        page.goto("https://gink.test/map#" + h)
        page.wait_for_selector(".gmap.full .gm-card", timeout=20000)
        assert page.locator(".gmap.full .gm-card").count() == 5 and page.locator(".gm-bigbtn, .gm-fullbtn").count() == 0
        assert page.title() == "A Saturday in Zurich — Gink map" and page.locator("#top").is_visible()
        if not page.evaluate("!!document.createElement('canvas').getContext('webgl')"):
            browser.close()
            pytest.skip("no WebGL in this browser")
        page.wait_for_selector(".gmap.full .maplibregl-canvas", timeout=20000)
        if SHOTS:
            page.wait_for_timeout(2200)
            page.screenshot(path=os.path.join(SHOTS, "gink-0.1.174-full-map.png"))
        # a chip: real places of that kind around the middle of the map
        page.locator("#chips button", has_text="Cafés").click()
        page.wait_for_function("document.querySelectorAll('.gmap.full .gm-card').length === 2", timeout=15000)
        q = seen["nearby"][-1]
        assert q["kind"] == ["cafe"] and abs(float(q["lat"][0]) - 47.37) < 0.05 and abs(float(q["lon"][0]) - 8.54) < 0.05
        assert page.locator("#chips button[aria-pressed=true]").inner_text() == "Cafés"
        # the search bar: what and where -- or a place itself
        page.fill("#q", "cafés near Zürich")
        page.press("#q", "Enter")
        page.wait_for_function("document.title.indexOf('Cafés and bakeries near Zürich') === 0")
        assert seen["nearby"][-1]["q"] == ["cafés near Zürich"]
        page.fill("#q", "Lindenhof")
        page.press("#q", "Enter")
        page.wait_for_function("document.querySelectorAll('.gmap.full .gm-card').length === 1 && document.title.indexOf('Lindenhof') === 0")
        assert seen["geo"] and "q=Lindenhof" in seen["geo"][-1]
        # in a frame (Genie's pages, the console): just the map
        page.goto("https://gink.test/map?embed=1&place=" + urllib.parse.quote("Kunsthaus Zürich|47.37036|8.54809|museum"))
        page.wait_for_selector(".gmap.full .gm-card", timeout=15000)
        assert not page.locator("#top").is_visible() and page.locator(".gm-card .gm-nm").inner_text() == "Kunsthaus Zürich"
        assert not errors, errors
        browser.close()
