"""The full map (0.1.174): places with what they are, whether they're open now (and their hours), their address, phone,
website and a photo with its credit -- from OpenStreetMap, Wikimedia and (when the owner sets it up) Foursquare's
ratings, never made up; real places for "bars near Pikine" in the chat; the full map's own page; the API, the CLI and
both SDKs. Every outside service is simulated."""
import asyncio
import base64
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cli"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import httpx
import pytest

from ginkassistant.services import places as P

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
read = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 80
THUMB = "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1a/Gare_de_Pikine.jpg/640px-Gare_de_Pikine.jpg"
SHOP_THUMB = "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2b/Boutique_Jo.jpg/640px-Boutique_Jo.jpg"

# Pikine, Senegal: three bars, a train station, a shop -- and a street (never a "place")
BARS = [
    {"type": "node", "id": 1001, "lat": 14.75512, "lon": -17.39260,
     "tags": {"name": "Chez Vam", "amenity": "bar", "opening_hours": "Mo-Su 10:00-02:00", "addr:street": "Rue 10",
              "addr:city": "Pikine", "phone": "+221 77 000 00 01"}},
    {"type": "node", "id": 1002, "lat": 14.76010, "lon": -17.38020, "tags": {"name": "Boutique Jo", "amenity": "bar"}},
    {"type": "way", "id": 1004, "center": {"lat": 14.74050, "lon": -17.40500},
     "tags": {"name": "Le Kilimanjaro", "amenity": "nightclub", "website": "kilimanjaro.example", "opening_hours": "Fr,Sa 22:00-05:00"}},
]
GARE = {"type": "way", "id": 2002, "center": {"lat": 14.74930, "lon": -17.39050},
        "tags": {"name": "Gare de Pikine", "railway": "station", "wikidata": "Q4242", "opening_hours": "24/7"}}
SHOP = {"type": "node", "id": 1003, "lat": 14.76000, "lon": -17.38000,
        "tags": {"name": "Boutique Jo", "shop": "convenience", "wikimedia_commons": "File:Boutique Jo.jpg"}}


def outside_world(seen: dict, fsq: bool = False, overpass_down: bool = False):
    def handler(request):
        host = request.url.host
        seen.setdefault("hosts", []).append(host)
        if host == "overpass-api.de":
            q = urllib.parse.parse_qs(request.content.decode())["data"][0]
            seen.setdefault("overpass", []).append(q)
            if overpass_down:
                return httpx.Response(504, text="busy")
            assert request.headers["user-agent"].startswith("Gink/")
            if '["amenity"~"^(bar|pub|nightclub|biergarten)$"]' in q:
                return httpx.Response(200, json={"elements": BARS})
            if '["amenity"~"^(pharmacy)$"]' in q:
                return httpx.Response(200, json={"elements": []})
            els = [GARE] if "way(id:2002)" in q else []
            if "around:250,14.755" in q:
                els += BARS[:1]
            if "around:250,14.760" in q:
                els += [SHOP]
            return httpx.Response(200, json={"elements": els})
        if host == "nominatim.openstreetmap.org":
            return httpx.Response(200, json=[{"name": "Pikine", "display_name": "Pikine, Dakar, Senegal", "lat": "14.7547",
                                              "lon": "-17.3949", "osm_type": "relation", "osm_id": 3376420,
                                              "addresstype": "city", "type": "administrative"}])
        if host == "www.wikidata.org":
            return httpx.Response(200, json={"entities": {"Q4242": {"claims": {"P18": [
                {"mainsnak": {"datavalue": {"value": "Gare de Pikine.jpg"}}}]}}}})
        if host == "commons.wikimedia.org":
            params = dict(request.url.params)
            if params.get("list") == "geosearch":
                return httpx.Response(200, json={"query": {"geosearch": []}})
            titles = params.get("titles", "").split("|")
            pages = []
            for t in titles:
                thumb = THUMB if "Gare" in t else SHOP_THUMB if "Boutique" in t else ""
                if thumb:
                    pages.append({"title": t, "imageinfo": [{"thumburl": thumb, "descriptionurl": "https://commons.wikimedia.org/wiki/" + t,
                                                             "extmetadata": {"Artist": {"value": "<a href='x'>Awa Diop</a>"},
                                                                             "LicenseShortName": {"value": "CC BY-SA 4.0"}}}]})
            return httpx.Response(200, json={"query": {"pages": pages}})
        if host == "en.wikipedia.org":
            return httpx.Response(200, json={"query": {"pages": []}})
        if host == "api.open-meteo.com":
            return httpx.Response(200, json={"timezone": "Africa/Dakar", "utc_offset_seconds": 0})
        if host == "places-api.foursquare.com":
            assert fsq, "Foursquare is only asked when the owner set it up"
            seen.setdefault("fsq", []).append((dict(request.url.params), dict(request.headers)))
            if "Vam" in request.url.params.get("query", "") or "VAM" in request.url.params.get("query", ""):
                return httpx.Response(200, json={"results": [{
                    "fsq_place_id": "4b5c6d7e8f9a0b1c2d3e4f50", "name": "Chez VAM", "latitude": 14.75515, "longitude": -17.39262,
                    "categories": [{"name": "Bar"}], "rating": 8.6, "stats": {"total_ratings": 41},
                    "hours": {"open_now": True, "display": "Mon-Sun 10:00-02:00", "regular": [{"day": 1, "open": "1000", "close": "0200"}]},
                    "photos": [{"prefix": "https://fastly.4sqi.net/img/general/", "suffix": "/123_abcdef.jpg"}],
                    "location": {"formatted_address": "Rue 10, Pikine"}}]})
            return httpx.Response(200, json={"results": []})
        if host in ("upload.wikimedia.org", "fastly.4sqi.net"):
            seen.setdefault("img", []).append(str(request.url))
            return httpx.Response(200, content=JPEG)
        return httpx.Response(404)
    return handler


@pytest.fixture
def maps(tmp_path, monkeypatch):
    """The server, with OpenStreetMap, Wikimedia, Open-Meteo (and Foursquare, when asked) simulated."""
    seen: dict = {}
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "m.db"))
    monkeypatch.delenv("GINK_FOURSQUARE_KEY", raising=False)
    state = {"fsq": False, "down": False}
    real = httpx.AsyncClient

    class Mock(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(lambda r: outside_world(seen, state["fsq"], state["down"])(r))
            super().__init__(*a, **k)
    monkeypatch.setattr(httpx, "AsyncClient", Mock)
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    for t in (b._PHOTO_CACHE, b._PHOTO_IMG, b._PHOTO_ASKS, b._PLACES_ASKS, b._NEARBY_ASKS, b._GEO_CACHE, b._GEO_ASKS,
              P._DETAILS, P._TZ_CACHE):
        t.clear()
    b._geo_gate["last"] = 0.0
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    key = b._create_api_key("ib@example.com", "maps")["key"]
    yield b, TestClient(b.app), {"Authorization": f"Bearer {key}"}, seen, state


# ---------------------------------------------------------------- opening hours, kinds, names
def test_opening_hours_are_read_exactly_or_not_at_all():
    week = P.parse_hours("Mo-Fr 08:00-12:00,14:00-18:00; Sa 09:00-13:00; PH off")
    assert week[0] == [[480, 720], [840, 1080]] and week[5] == [[540, 780]] and week[6] == []
    assert P.parse_hours("24/7") == [[[0, 1440]]] * 7
    assert P.parse_hours("Mo-Su 10:00-02:00")[6] == [[600, 1560]]                     # past midnight
    assert P.parse_hours("Mo-Sa 8h30-19h")[0] == [[510, 1140]]                          # written the French way
    assert P.parse_hours("Mo-Fr 08:00-12:00, We 14:00-18:00")[2] == [[480, 720], [840, 1080]]   # an added rule
    assert P.parse_hours("Fr-Mo 18:00-23:00")[1] == [] and P.parse_hours("Fr-Mo 18:00-23:00")[0] == [[1080, 1380]]
    for unknown in ("sunrise-sunset", "Jan-Mar Mo-Fr 08:00-12:00", "Mo-Fr 18:00+", "Mo[1] 10:00-12:00", "by appointment", ""):
        assert P.parse_hours(unknown) is None, unknown                                    # never guessed
    # open now, at the place's own time
    late = P.parse_hours("Mo-Su 10:00-02:00")
    assert P.open_state(late, dt.datetime(2026, 12, 7, 1, 30))["text"] == "Open · closes 02:00"     # Monday, from Sunday
    assert P.open_state(late, dt.datetime(2026, 12, 7, 3, 0))["text"] == "Closed · opens 10:00"
    office = P.parse_hours("Mo-Fr 08:00-12:00,14:00-18:00; Sa 09:00-13:00")
    assert P.open_state(office, dt.datetime(2026, 12, 5, 14, 0))["text"] == "Closed · opens Mon 08:00"   # Saturday
    assert P.open_state(office, dt.datetime(2026, 12, 4, 12, 30))["text"] == "Closed · opens 14:00"      # lunch
    assert P.open_state(office, dt.datetime(2026, 12, 4, 21, 0))["text"] == "Closed · opens tomorrow 09:00"
    assert P.open_state(P.parse_hours("24/7"), dt.datetime(2026, 12, 4, 3, 0))["text"] == "Open 24 hours"
    assert P.hours_lines(office)[6] == "Sunday: Closed" and P.hours_lines(office)[0] == "Monday: 08:00–12:00, 14:00–18:00"
    assert P.fsq_week([{"day": 1, "open": "1000", "close": "0200"}])[0] == [[600, 1560]]


def test_what_a_place_is_and_which_one_it_is():
    assert P.kind_of({"amenity": "bar"}) == ("bar", "Bar")
    assert P.kind_of({"amenity": "place_of_worship", "religion": "muslim"}) == ("worship", "Mosque")
    assert P.kind_of({"railway": "station"}) == ("transport", "Train station")
    assert P.kind_of({"shop": "shoes"}) == ("shop", "Shoes shop") and P.kind_of({"amenity": "pharmacy"}) == ("health", "Pharmacy")
    assert P.kind_of({"highway": "residential"}) == ("other", "")
    assert P.similar("Chez VAM", "Chez Vam") == 1.0 and P.similar("Gare de Pikine", "Pikine") >= 0.72
    assert P.similar("Boutique Jo", "Restaurant My Food") < 0.4
    near = [dict(BARS[0]), {"type": "node", "id": 7, "lat": 14.75512, "lon": -17.39262, "tags": {"name": "Chez Fatou", "amenity": "bar"}}]
    assert P.match("Chez VAM", 14.7550, -17.3925, near)["id"] == 1001
    assert P.match("Chez VAM", 14.80, -17.30, near) is None                           # the same name, but kilometres away
    osm = P.from_osm(BARS[2])
    assert osm["website"] == "https://kilimanjaro.example" and osm["lat"] == 14.7405 and osm["osm"] == "way/1004"
    assert P._commons_file("https://commons.wikimedia.org/wiki/File:Lac%20Rose.jpg") == "File:Lac Rose.jpg"
    assert P._commons_file("Category:Dakar") == ""
    assert P.clean_places([{"name": "Chez VAM", "lat": "14.75", "lon": "-17.39", "ref": "javascript:alert(1)"}])[0]["ref"] == ""


def test_what_a_message_asks_for():
    assert P.asked_for("bars near Pikine") == {"kind": "bar", "where": "Pikine", "near_me": False, "best": False, "words": "bars"}
    assert P.asked_for("pharmacie de garde à Guédiawaye")["where"] == "Guédiawaye"
    assert P.asked_for("where can I eat near me?")["near_me"] is True
    assert P.asked_for("best restaurants in Accra, Ghana")["best"] is True
    assert P.asked_for("I need a hotel in Nairobi with a pool")["where"] == "Nairobi"
    for no in ("Tell me about the history of Dakar", "food in the fridge", "hotels in town", "what's the weather in Lagos"):
        assert P.asked_for(no) is None, no


# ---------------------------------------------------------------- the details of a map's places
def test_details_from_openstreetmap_wikimedia_and_the_place_s_own_time(maps):
    b, c, h, seen, state = maps
    asked = [{"name": "Chez VAM", "lat": 14.7550, "lon": -17.3925},
             {"name": "Gare de Pikine", "lat": 14.7493, "lon": -17.3905, "ref": "osm:way/2002"},
             {"name": "Boutique Jo", "lat": 14.7600, "lon": -17.3800},
             {"name": "Nowhere Café", "lat": 14.70, "lon": -17.45}]
    r = c.get("/places/details", params={"p": json.dumps(asked)})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "*"
    vam, gare, shop, nowhere = r.json()["places"]
    assert vam["found"] and vam["kind"] == "bar" and vam["label"] == "Bar" and vam["address"] == "Rue 10, Pikine"
    assert vam["hours"] == "Mo-Su 10:00-02:00" and vam["week"][0] == [[600, 1560]] and vam["utc_offset"] == 0
    assert isinstance(vam["open_now"], bool) and vam["open_text"]
    assert (vam["lat"], vam["lon"]) == (14.75512, -17.3926) and vam["links"]["osm"] == "https://www.openstreetmap.org/node/1001"
    assert vam["rating"] is None and vam["rating_source"] == ""                   # no ratings source: none -- never made up
    assert gare["label"] == "Train station" and gare["open_text"] == "Open 24 hours"
    assert gare["photo"].startswith("http://testserver/place/img/") and gare["photo_credit"] == "Awa Diop, CC BY-SA 4.0"
    assert gare["photo_page"].startswith("https://commons.wikimedia.org/wiki/File:Gare")
    assert shop["label"] == "Convenience store" and shop["photo"].startswith("http://testserver/place/img/")
    assert nowhere["found"] is False and nowhere["photo"] == "" and nowhere["kind"] == ""
    assert len(seen["overpass"]) == 1 and "way(id:2002)" in seen["overpass"][0]   # one question for the whole map
    # the photo comes through Gink's server (never straight from the device)
    img = c.get(gare["photo"].replace("http://testserver", ""))
    assert img.status_code == 200 and img.content == JPEG and seen["img"] == [THUMB]
    # asked again: from this server's memory
    before = len(seen["overpass"])
    assert c.get("/places/details", params={"p": json.dumps(asked[:2])}).json()["places"][1]["label"] == "Train station"
    assert len(seen["overpass"]) == before
    assert c.get("/places/details", params={"p": "[]"}).status_code == 400
    assert c.get("/places/details", params={"p": "not json"}).status_code == 400


def test_ratings_and_photos_from_foursquare_only_when_the_owner_sets_it_up(maps, monkeypatch):
    b, c, h, seen, state = maps
    state["fsq"] = True
    monkeypatch.setenv("GINK_FOURSQUARE_KEY", "fsq-test-key")
    r = c.get("/places/details", params={"p": json.dumps([{"name": "Chez VAM", "lat": 14.7550, "lon": -17.3925}])}).json()
    vam = r["places"][0]
    assert (vam["rating"], vam["rating_scale"], vam["ratings"], vam["rating_source"]) == (8.6, 10, 41, "Foursquare")
    assert vam["links"]["foursquare"] == "https://foursquare.com/v/4b5c6d7e8f9a0b1c2d3e4f50" and r["powered_by"] == ["OpenStreetMap", "Foursquare"]
    assert vam["photo"].startswith("http://testserver/place/img/f.") and vam["photo_credit"] == "Foursquare"
    params, headers = seen["fsq"][0]
    assert headers["authorization"] == "Bearer fsq-test-key" and headers["x-places-api-version"] == "2025-06-17"
    assert params["ll"] == "14.755000,-17.392500" and "rating" in params["fields"]
    img = c.get(vam["photo"].replace("http://testserver", ""))
    assert img.status_code == 200 and seen["img"][-1] == "https://fastly.4sqi.net/img/general/400x400/123_abcdef.jpg"
    # nothing else can be fetched through it
    bad = "f." + base64.urlsafe_b64encode(b"img/general/400x400/../../secret.jpg").decode().rstrip("=")
    assert c.get("/place/img/" + bad).status_code == 404


# ---------------------------------------------------------------- real places of a kind somewhere
def test_nearby_places_nearest_first_with_their_hours(maps):
    b, c, h, seen, state = maps
    r = c.get("/places/nearby", params={"q": "bars near Pikine"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["title"] == "Bars near Pikine" and j["kind"] == "bar" and j["source"] == "OpenStreetMap"
    assert j["center"] == {"lat": 14.7547, "lon": -17.3949, "name": "Pikine"} and j["radius"] == 3500
    assert [p["name"] for p in j["places"]] == ["Chez Vam", "Boutique Jo", "Le Kilimanjaro"]     # nearest first
    vam = j["places"][0]
    assert vam["ref"] == "osm:node/1001" and vam["distance"] < 300 and vam["open_text"] and vam["phone"] == "+221 77 000 00 01"
    assert '"amenity"~"^(bar|pub|nightclub|biergarten)$"' in seen["overpass"][-1] and "around:3500,14.754700,-17.394900" in seen["overpass"][-1]
    assert c.get("/places/nearby", params={"q": "Tell me about Dakar's history"}).status_code == 422
    assert c.get("/places/nearby", params={"kind": "pharmacy", "lat": 14.75, "lon": -17.39}).json()["places"] == []
    assert c.get("/places/nearby", params={"kind": "volcano", "lat": 14.75, "lon": -17.39}).status_code == 400
    state["down"] = True
    busy = c.get("/places/nearby", params={"kind": "bar", "lat": 14.70, "lon": -17.40})
    assert busy.status_code == 503 and "busy" in busy.json()["detail"]


def test_the_api_finds_places_and_their_details(maps):
    b, c, h, seen, state = maps
    assert c.get("/v1/places/nearby", params={"near": "Pikine", "kind": "bar"}).status_code == 401
    r = c.get("/v1/places/nearby", headers=h, params={"near": "Pikine", "kind": "bar", "limit": 2}).json()
    assert r["object"] == "list" and [p["object"] for p in r["data"]] == ["place", "place"] and r["title"] == "Bars near Pikine"
    d = c.post("/v1/places/details", headers=h, json={"places": [{"name": "Gare de Pikine", "lat": 14.7493, "lon": -17.3905,
                                                                  "ref": "osm:way/2002"}]}).json()
    assert d["data"][0]["object"] == "place_details" and d["data"][0]["label"] == "Train station"
    assert c.post("/v1/places/details", headers=h, json={"places": []}).json()["error"]["code"] == "missing_places"
    no = c.get("/v1/places/nearby", headers=h, params={"q": "write me a poem"})
    assert no.status_code == 422 and no.json()["error"]["code"] == "not_a_place_search"
    spec = c.get("/v1/openapi.json").json()
    assert spec["paths"]["/places/details"]["post"]["operationId"] == "placeDetails"
    assert spec["paths"]["/places/nearby"]["get"]["operationId"] == "nearbyPlaces"
    assert "PlaceDetails" in spec["components"]["schemas"]


# ---------------------------------------------------------------- the chat: real places before the AI answers
def test_the_chat_gets_real_places_for_places_near_somewhere(maps):
    b, c, h, seen, state = maps
    body = {"messages": [{"role": "system", "content": "You are Gink. The user's location: Pikine, Senegal."},
                         {"role": "user", "content": "any bars near me that are open late?"}]}
    b._work_steps.set([])
    b._client_place.set({"tz": "Africa/Dakar", "city": "Dakar"})
    n = asyncio.run(b._add_places(body, "ib@example.com", body["messages"][-1]["content"]))
    assert n == 3
    note = next(m["content"] for m in body["messages"] if "Real places found just now" in str(m.get("content")))
    assert 'Chez Vam -- Bar -- lat 14.755120, lon -17.392600 -- ref "osm:node/1001"' in note
    assert "never give a rating, opening hours or a phone number that isn't listed" in note
    assert body["messages"][-1]["role"] == "user"                                     # the question stays last
    assert b._work_steps.get() == ["Found 3 bars near Pikine on OpenStreetMap"]
    # location metadata off: Gink asks where -- it never guesses
    b._client_place.set({"location": "off"})
    off = {"messages": [{"role": "user", "content": "pharmacies near me"}]}
    assert asyncio.run(b._add_places(off, "ib@example.com", "pharmacies near me")) == 0
    assert "turned off location metadata" in off["messages"][0]["content"]
    b._client_place.set(None)
    # nothing to find: no note at all
    plain = {"messages": [{"role": "user", "content": "write a poem about the sea"}]}
    assert asyncio.run(b._add_places(plain, "ib@example.com", "write a poem about the sea")) == 0 and len(plain["messages"]) == 1


def test_the_map_instructions_are_the_same_everywhere():
    from ginkassistant.services import backend_server as b, groq_worker as g
    js = re.search(r'var MAP_PROMPT = ("(?:[^"\\]|\\.)*");', read("webapp", "bridge.js")).group(1)
    assert b.MAP_PROMPT == g.MAP_PROMPT == json.loads(js)
    assert '"tip"' in b.MAP_PROMPT and "copy each one's \"ref\"" in b.MAP_PROMPT and "never invent a rating" in b.MAP_PROMPT


# ---------------------------------------------------------------- the full map's own page
def test_the_full_map_page(maps):
    b, c, h, seen, state = maps
    r = c.get("/map")
    assert r.status_code == 200 and "upgradeMaps" in r.text and "/places/nearby" in r.text
    csp = r.headers["content-security-policy"]
    assert "frame-ancestors *" in csp and "connect-src 'self'" in csp and "img-src 'self' data: blob:" in csp
    assert r.headers["x-robots-tag"] == "noindex" and "x-frame-options" not in r.headers
    assert c.get("/map", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_web_app
    assert read("src", "ginkassistant", "services", "web_app", "map.html") == build_web_app.build_map(), \
        "run python tools/build_web_app.py"
    assert "COPY src/ginkassistant/services/places.py ./places.py" in read("deploy", "Dockerfile")


# ---------------------------------------------------------------- the CLI and both SDKs
def _unhash(url: str) -> dict:
    h = url.split("#", 1)[1]
    return json.loads(base64.urlsafe_b64decode(h + "=" * (-len(h) % 4)).decode())


def test_the_python_sdk_finds_places_and_makes_full_map_links(maps):
    b, c, h, seen, state = maps
    from gink import Client, map_url
    from gink import maps as maps_in
    gink = Client(api_key=h["Authorization"][7:], base_url="http://testserver/v1", http=c)
    found = gink.places.nearby("bars", near="Pikine")
    assert [p.name for p in found.places] == ["Chez Vam", "Boutique Jo", "Le Kilimanjaro"] and found.title == "Bars near Pikine"
    assert found.places[0].ref == "osm:node/1001" and found.source == "OpenStreetMap"
    same = gink.places.nearby(q="bars near Pikine", limit=1)
    assert len(same.places) == 1
    info = gink.places.details([{"name": "Gare de Pikine", "lat": 14.7493, "lon": -17.3905, "ref": "osm:way/2002"}])
    assert info[0].label == "Train station" and info[0].open_text == "Open 24 hours"
    url = gink.places.map_url(found)
    assert url.startswith("http://testserver/map#")
    data = _unhash(url)
    assert data["title"] == "Bars near Pikine" and data["places"][0] == {"name": "Chez Vam", "lat": 14.75512, "lon": -17.3926,
                                                                         "category": "bar", "ref": "osm:node/1001"}
    assert map_url([{"name": "Lac Rose", "lat": 14.84, "lon": -17.23}], "A day trip").startswith("https://gink-server.onrender.com/map#")
    text = 'Here.\n\n```map\n{"title": "Z", "places": [{"name": "Gare de Pikine", "lat": 14.7493, "lon": -17.3905, ' \
           '"tip": "Catch the TER to Dakar", "ref": "osm:way/2002"}]}\n```'
    assert maps_in(text)[0]["places"][0]["tip"] == "Catch the TER to Dakar" and maps_in(text)[0]["places"][0]["ref"] == "osm:way/2002"


def test_the_cli_lists_places_and_opens_the_full_map(monkeypatch, capsys):
    from gink_cli import main as cli
    opened = []

    class R:
        def __init__(self, j):
            self._j = j

        def json(self):
            return self._j

    def fake(key, base, method, path, **kw):
        assert path == "/places/nearby" and kw["params"]["q"] == "pharmacies near Pikine" and kw["params"]["limit"] == 3
        return R({"object": "list", "title": "Pharmacies near Pikine", "source": "OpenStreetMap", "data": [
            {"name": "Pharmacie Guigon", "lat": 14.75, "lon": -17.39, "kind": "health", "label": "Pharmacy", "distance": 420,
             "open_text": "Open · closes 22:00", "hours": "Mo-Sa 08:00-22:00", "address": "Route de Rufisque", "ref": "osm:node/9"},
            {"name": "Pharmacie du Marché", "lat": 14.76, "lon": -17.38, "kind": "health", "label": "Pharmacy", "distance": 1500,
             "open_text": "", "hours": "", "rating": 8.1, "rating_scale": 10}]})
    monkeypatch.setattr(cli, "_env_call", fake)
    monkeypatch.setattr(cli, "settings", lambda: ("k", "https://gink.example/v1"))
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda url: opened.append(url))
    assert cli.main(["places", "pharmacies near Pikine", "--limit", "3", "--open"]) == 0
    out = capsys.readouterr().out
    assert "Pharmacies near Pikine · from OpenStreetMap" in out and " 1. Pharmacie Guigon  (Pharmacy · 420 m)" in out
    assert "Open · closes 22:00  [Mo-Sa 08:00-22:00]" in out and "(Pharmacy · 1.5 km · ★ 8.1/10)" in out
    assert opened and opened[0].startswith("https://gink.example/map#")
    assert _unhash(opened[0])["places"][0]["category"] == "health"
    assert 'gink places "bars near Westlands, Nairobi"' in cli.__doc__


def test_the_js_sdk_finds_places_and_makes_full_map_links():
    import shutil
    import subprocess
    if shutil.which("node") is None:
        pytest.skip("no node")
    script = os.path.join(os.path.dirname(__file__), "_places_tmp.mjs")
    open(script, "w", encoding="utf-8").write('''
import { Gink, mapUrl, maps } from "%s";
const seen = [];
const gink = new Gink({ apiKey: "k", baseURL: "https://x/v1", fetch: async (url, init) => {
  seen.push([url, init && init.body ? JSON.parse(init.body) : null]);
  if (url.includes("/places/nearby")) return new Response(JSON.stringify({ object: "list", title: "Bars near Pikine", source: "OpenStreetMap",
    data: [{ name: "Chez Vam", lat: 14.75512, lon: -17.3926, kind: "bar", ref: "osm:node/1001" }] }), { status: 200 });
  return new Response(JSON.stringify({ object: "list", data: [{ name: "Gare de Pikine", label: "Train station" }] }), { status: 200 });
} });
const found = await gink.places.nearby("bars", { near: "Pikine" });
const info = await gink.places.details([{ name: "Gare de Pikine", lat: 14.7493, lon: -17.3905, ref: "osm:way/2002", extra: 1 }]);
const url = gink.places.mapUrl(found);
const plain = mapUrl([{ name: "Lac Rose", lat: 14.84, lon: -17.23 }], { title: "Trip" });
const m = maps('x\\n```map\\n{"places":[{"name":"K","lat":1,"lon":2,"tip":"See it","ref":"osm:node/5"}]}\\n```');
console.log(JSON.stringify({ seen, found, info, url, plain, m }));
''' % os.path.join(ROOT, "sdk", "js", "index.js").replace("\\", "/"))
    try:
        r = subprocess.run(["node", script], capture_output=True, text=True, timeout=60)
    finally:
        os.remove(script)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["seen"][0][0] == "https://x/v1/places/nearby?limit=8&kind=bar&near=Pikine"
    assert out["seen"][1][1] == {"places": [{"name": "Gare de Pikine", "lat": 14.7493, "lon": -17.3905, "ref": "osm:way/2002"}]}
    assert out["found"]["places"][0]["name"] == "Chez Vam" and out["info"][0]["label"] == "Train station"
    assert out["url"].startswith("https://x/map#") and _unhash(out["url"])["places"][0]["category"] == "bar"
    assert out["plain"].startswith("https://gink-server.onrender.com/map#") and _unhash(out["plain"])["title"] == "Trip"
    assert out["m"][0]["places"][0]["tip"] == "See it"
    d = read("sdk", "js", "index.d.ts")
    assert "export declare function mapUrl(" in d and "nearby(what?: string" in d and "interface PlaceDetails" in d


def test_genie_and_the_console_show_maps():
    console, genie = read("src", "ginkassistant", "services", "web_app", "console.html"), read("src", "ginkassistant", "services", "web_app", "genie.html")
    for page in (console, genie):
        assert "function mapFrames(" in page and '"/map?embed=1#" + hash' in page and ".map-frame iframe" in page
    assert 'id="pg-maps"' in console and "body.gink_maps = true" in console
    from ginkassistant.services import backend_server as b
    b._server_base.set("https://gink.example")
    note = b._genie_map_note()
    assert 'src="https://gink.example/map?embed=1&amp;place=Name|lat|lon"' in note and "never made up" in note
    b._server_base.set("")


def test_a_whole_country_is_too_big_to_list_places_around(maps, monkeypatch):
    b, c, h, seen, state = maps

    async def europe(q, limit=5):
        return [{"name": "Europe", "lat": 54.5, "lon": 15.3, "display": "Europe", "type": "continent", "level": "continent"}]
    monkeypatch.setattr(b, "_geo_lookup", europe)
    body = {"messages": [{"role": "user", "content": "best hotels in Europe"}]}
    b._work_steps.set([])
    assert asyncio.run(b._add_places(body, "ib@example.com", "best hotels in Europe")) == 0
    assert len(body["messages"]) == 1 and "overpass" not in seen                       # no list of random places
