"""Live News that shows what it says (0.1.166). The owner: "upgrade the live News to automatically use any [source],
not only YouTube -- what it speaks, it shows -- not some random video news from Al Jazeera or other channels on
YouTube". Gink reads today's stories one by one, and the player shows THAT story's video while it's read: the
article's own (its file, its player, the YouTube/Vimeo/Dailymotion player in it), else the same story on YouTube
(only a close title match from the last few days), else the article's picture -- never an unrelated video. The
newsrooms and YouTube are simulated."""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cli"))
import httpx
import pytest

from ginkassistant.services import news_stories as ns
from ginkassistant.services import web_reader as wr
from ginkassistant.services.news import asks_for_news

ROOT = os.path.join(os.path.dirname(__file__), "..")
ASKS = ["news", "What's the news today?", "latest news", "today's headlines", "live news", "world news please",
        "tell me the news", "what's going on", "What’s happening in the world today?", "Hey Gink, what is the news"]
NOT_ASKS = ["news about the Lagos floods", "write a news article about my bakery", "what's going on with my phone?",
            "is there news from my sister?"]

RSS_BBC = """<?xml version="1.0"?><rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title>Floods close schools across Kenya's coast</title><link>https://www.bbc.example/news/kenya-floods</link>
<description><![CDATA[<p>Heavy rain has closed <b>200 schools</b> in Mombasa.</p>]]></description>
<media:thumbnail url="https://ichef.bbc.example/kenya.jpg" width="240"/></item>
<item><title>Japan's new rocket reaches orbit</title><link>https://www.bbc.example/news/japan-rocket</link>
<description>The H3 rocket carried a weather satellite.</description></item>
<item><title>A third story</title><link>https://www.bbc.example/news/third</link></item>
</channel></rss>"""
RDF_DW = """<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/">
<item><title>Brazil hosts the climate talks in Belem</title><link>https://www.dw.example/en/belem-talks/a-1</link>
<description>Delegates from 190 countries meet in the Amazon.</description></item>
<item><title>Floods close schools on Kenya's coast</title><link>https://www.dw.example/en/kenya/a-2</link></item>
</rdf:RDF>"""
ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom story</title>
<link href="https://atom.example/s/1"/><summary>Short.</summary><updated>2026-11-27T08:00:00Z</updated></entry></feed>"""
PAGES = {
    "https://www.bbc.example/news/kenya-floods": (   # the newsroom's own video file
        '<html><head><meta property="og:image" content="https://ichef.bbc.example/kenya-big.jpg">'
        '<meta property="og:video:secure_url" content="https://media.bbc.example/kenya-floods.mp4">'
        '<meta property="og:video:type" content="video/mp4"></head><body>Rain.</body></html>'),
    "https://www.bbc.example/news/japan-rocket": (   # no video in the article: the same story on YouTube
        '<html><head><meta property="og:image" content="https://ichef.bbc.example/h3.jpg"></head><body>Rocket.</body></html>'),
    "https://www.dw.example/en/belem-talks/a-1": (   # a YouTube player inside the article
        '<html><head></head><body><p>Talks.</p><iframe width="560" src="https://www.youtube-nocookie.com/embed/AbCdEfGhIjK?rel=0">'
        '</iframe></body></html>'),
    "https://atom.example/s/1": '<html><head><meta property="og:image" content="https://atom.example/p.jpg"></head></html>',
}
SEARCHES = []


def world(request):
    u, host = str(request.url), request.url.host
    if host == "feeds.example":
        feed = {"/bbc": RSS_BBC, "/dw": RDF_DW, "/atom": ATOM}.get(request.url.path)
        return httpx.Response(200, headers={"content-type": "application/rss+xml"}, text=feed) if feed else httpx.Response(404)
    if u in PAGES:
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGES[u])
    if host == "www.googleapis.com" and request.url.path.endswith("/search"):
        SEARCHES.append(u)
        q = request.url.params.get("q", "")
        items = [{"id": {"videoId": "LiVeChAnNeL"}, "snippet": {"title": "Al Jazeera English | LIVE", "channelTitle": "AJ",
                                                                 "liveBroadcastContent": "live"}},
                 {"id": {"videoId": "RaNdOmViDeO"}, "snippet": {"title": "Top 10 cats", "channelTitle": "Cats"}}]
        if "rocket" in q.lower():
            items.append({"id": {"videoId": "H3RoCkEtOk1"}, "snippet": {"title": "Japan&#39;s H3 rocket reaches orbit with a new satellite",
                                                                         "channelTitle": "NHK World"}})
        return httpx.Response(200, json={"items": items})
    return httpx.Response(404, text="no")


FEEDS = (("BBC News", "https://feeds.example/bbc"), ("DW", "https://feeds.example/dw"), ("Atom Times", "https://feeds.example/atom"))


@pytest.fixture
def net(monkeypatch):
    real = httpx.AsyncClient

    class Mock(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(world)
            super().__init__(*a, **k)
    monkeypatch.setattr(httpx, "AsyncClient", Mock)
    monkeypatch.setattr(wr, "_resolve", lambda host: ["93.184.216.34"])
    ns._CACHE.clear(); wr._CACHE.clear(); SEARCHES.clear()
    yield
    ns._CACHE.clear()


def test_only_asking_for_the_news_opens_it():
    assert all(asks_for_news(t) for t in ASKS) and not any(asks_for_news(t) for t in NOT_ASKS)
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    assert "if asks_for_news(lowered):" in main and "any(trigger in lowered for trigger in NEWS_TRIGGERS)" not in main
    if not shutil.which("node"):
        return
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    rx = re.search(r"var NEWS_ASK = (new RegExp\(.*?\"i\"\));", bridge, re.S).group(1)
    fn = re.search(r"function asksForNews\(text\) \{.*?\}\n", bridge).group(0)
    script = f"var NEWS_ASK = {rx};\n{fn}\nconsole.log(JSON.stringify({json.dumps(ASKS + NOT_ASKS)}.map(asksForNews)));"
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [True] * len(ASKS) + [False] * len(NOT_ASKS)        # the web app: the same words


def test_feeds_of_every_kind_are_read():
    bbc = ns.parse_feed(RSS_BBC.encode(), "BBC News")
    assert [s["title"] for s in bbc] == ["Floods close schools across Kenya's coast", "Japan's new rocket reaches orbit"]
    assert bbc[0]["summary"] == "Heavy rain has closed 200 schools in Mombasa." and bbc[0]["image"] == "https://ichef.bbc.example/kenya.jpg"
    dw = ns.parse_feed(RDF_DW.encode(), "DW")
    assert dw[0]["title"].startswith("Brazil hosts") and dw[0]["link"].endswith("/a-1")
    atom = ns.parse_feed(ATOM.encode(), "Atom Times")
    assert atom[0]["link"] == "https://atom.example/s/1" and atom[0]["published"].startswith("2026-11-27")
    assert ns.parse_feed(b"<not xml", "x") == [] and ns.parse_feed(b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>', "x") == []
    # one story from each newsroom in turn; the same story told twice is kept once
    mixed = ns._interleave([bbc, dw], 6)
    assert [s["source"] for s in mixed] == ["BBC News", "DW", "BBC News"]


def test_the_story_s_own_video_is_found_in_its_article():
    base = "https://news.example/a"
    assert ns.find_video(PAGES["https://www.bbc.example/news/kenya-floods"], base) == \
        {"kind": "file", "url": "https://media.bbc.example/kenya-floods.mp4"}
    assert ns.find_video(PAGES["https://www.dw.example/en/belem-talks/a-1"], base) == {"kind": "youtube", "id": "AbCdEfGhIjK"}
    assert ns.find_video('<meta name="twitter:player" content="https://players.example-tv.org/embed/77">', base) == \
        {"kind": "embed", "url": "https://players.example-tv.org/embed/77"}
    ld = ('<script type="application/ld+json">{"@type": "VideoObject", "name": "Belem", '
          '"embedUrl": "https://player.vimeo.com/video/123"}</script>')
    assert ns.find_video(ld, base) == {"kind": "embed", "url": "https://player.vimeo.com/video/123"}
    assert ns.find_video('<iframe src="https://ads.example/x"></iframe><p>No video.</p>', base) is None
    assert ns.find_video('<meta property="og:video" content="http://media.example/a.mp4">', base) is None   # https only
    assert ns.similar("Japan's new rocket reaches orbit", "Japan's H3 rocket reaches orbit with a new satellite") >= ns.MATCH
    assert ns.similar("Japan's new rocket reaches orbit", "Top 10 cats") == 0


def test_each_story_gets_its_own_video_or_its_picture_never_a_random_one(net):
    stories = asyncio.run(ns.build({"youtube": "yt-key"}, FEEDS, 6))
    by = {s["title"]: s for s in stories}
    assert by["Floods close schools across Kenya's coast"]["video"] == {"kind": "file", "url": "https://media.bbc.example/kenya-floods.mp4"}
    assert by["Brazil hosts the climate talks in Belem"]["video"] == {"kind": "youtube", "id": "AbCdEfGhIjK"}
    rocket = by["Japan's new rocket reaches orbit"]["video"]
    assert rocket["id"] == "H3RoCkEtOk1" and rocket["channel"] == "NHK World"          # the same story, not a live channel
    atom = by["Atom story"]
    assert "video" not in atom and atom["image"] == "https://atom.example/p.jpg"        # no match: its picture
    assert "Floods close schools on Kenya's coast" not in by                             # told twice: kept once
    assert all("publishedAfter=" in u and "videoCategoryId=25" in u for u in SEARCHES)
    assert stories[0]["spoken"].startswith("First, from BBC News: Floods close schools across Kenya's coast.")
    assert stories[-1]["spoken"].startswith("And finally, from")
    md = ns.markdown(stories)
    assert md.startswith("**Today's stories**") and "[Floods close schools across Kenya's coast](https://www.bbc.example/news/kenya-floods)" in md
    again = asyncio.run(ns.build({"youtube": "yt-key"}, FEEDS, 6))                    # kept 10 minutes
    assert [s["title"] for s in again] == [s["title"] for s in stories] and len(SEARCHES) <= 3


@pytest.fixture
def server(tmp_path, monkeypatch, net):
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "n.db"))
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("YOUTUBE_API_KEY", "yt-key")
    monkeypatch.setattr(ns, "FEEDS", FEEDS)
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    real_build = ns.build
    monkeypatch.setattr(ns, "build", lambda keys=None, feeds=FEEDS, limit=6: real_build(keys, FEEDS, limit))
    b._NEWS_PLAYERS.clear()
    c = TestClient(b.app)
    b._upsert_user("ama@example.org", "Ama", None, "password")
    yield b, c, {"Authorization": "Bearer " + b._token_response("ama@example.org", "Ama")["token"]}


def test_the_apps_and_the_web_app_get_the_stories_and_a_player(server, monkeypatch):
    b, c, h = server
    j = c.post("/news/stories", headers=h, json={}).json()
    assert len(j["stories"]) == 4 and j["player"].startswith("/news/watch/") and j["markdown"].startswith("**Today's stories**")
    page = c.get(j["player"])
    assert page.status_code == 200 and "newsShow" in page.text and "Floods close schools across Kenya" in page.text
    csp = page.headers["content-security-policy"]
    assert "frame-ancestors 'self'" in csp and "default-src 'none'" in csp and "connect-src" not in csp
    assert c.get("/news/watch/not-a-real-player-id").status_code == 404
    assert c.post("/news/stories", json={}).status_code == 401
    monkeypatch.setattr(b, "_lockdown", lambda e: True)
    assert c.post("/news/stories", headers=h, json={}).status_code == 403
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    assert "news_stories(token)" in main and 'await viewer.run_js(f"window.newsShow && newsShow({i})")' in main
    assert 'news_reading["on"] = False' in main.split("def stop_everything")[1][:400]
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    assert "readNews(aid)" in bridge and 'postMessage({ gink: "news", show: i }, location.origin)' in bridge
    docker = open(os.path.join(ROOT, "deploy", "Dockerfile"), encoding="utf-8").read()
    assert "COPY src/ginkassistant/services/news_stories.py ./news_stories.py" in docker


def test_developers_sdks_and_the_cli_get_the_news(server, monkeypatch, capsys):
    b, c, h = server
    key = c.post("/account/api-keys", json={"name": "t"}, headers=h).json()["key"]
    api = {"Authorization": f"Bearer {key}"}
    data = c.get("/v1/news", headers=api).json()["data"]
    assert data[0]["object"] == "news.story" and data[0]["video"]["kind"] == "file" and data[0]["spoken"]
    assert c.get("/v1/openapi.json").json()["paths"]["/news"]["get"]["operationId"] == "listNews"
    from gink import client as sdk
    stories = sdk.Client(api_key=key, base_url="http://testserver/v1", http=c).news()
    assert stories[0].title.startswith("Floods") and stories[1].video["kind"] == "youtube"
    from gink_cli import main as m
    monkeypatch.setattr(m, "_env_call", lambda key_, base, method, path, **kw: c.request(method, "/v1" + path, headers=api, **kw))
    assert m.news_command("k", "x") == 0
    out = capsys.readouterr().out
    assert out.startswith("1. Floods close schools across Kenya's coast — BBC News\n   ▶ https://media.bbc.example/kenya-floods.mp4")
    assert "▶ https://www.youtube.com/watch?v=AbCdEfGhIjK" in out
    if shutil.which("node"):
        script = ("import { Gink } from " + json.dumps(os.path.join(ROOT, "sdk", "js", "index.js")) + ";\n"
                  "const g = new Gink({ apiKey: 'gink_live_x', fetch: async (url) => new Response(JSON.stringify("
                  "{ data: [{ title: 'T', video: { kind: 'youtube', id: 'x' } }] }), { status: 200, headers: "
                  "{ 'content-type': 'application/json' } }) });\nconsole.log(JSON.stringify(await g.news()));")
        r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0 and json.loads(r.stdout)[0]["video"]["id"] == "x", r.stderr


def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_the_player_shows_the_story_being_read_in_a_real_browser(tmp_path):
    stories = [{"title": "Floods close schools across Kenya's coast", "link": "https://www.bbc.example/news/kenya-floods",
                "source": "BBC News", "summary": "Heavy rain.", "video": {"kind": "file", "url": "https://media.bbc.example/k.mp4"}},
               {"title": "Japan's new rocket reaches orbit", "link": "https://www.bbc.example/news/japan-rocket",
                "source": "BBC News", "video": {"kind": "youtube", "id": "H3RoCkEtOk1"}},
               {"title": "Atom story", "link": "https://atom.example/s/1", "source": "Atom Times", "image": "https://atom.example/p.jpg"}]
    page = tmp_path / "news.html"
    page.write_text(ns.player_page(stories, "https://gink-server.example"), encoding="utf-8")
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        pg = br.new_page(viewport={"width": 520, "height": 560})
        pg.route("**/*", lambda route: route.fulfill(status=204) if not route.request.url.startswith("file:") else route.continue_())
        pg.goto(page.as_uri())
        assert pg.evaluate("document.querySelector('#stage video').muted") is True          # Gink is speaking: muted
        assert pg.inner_text("#src") == "1 of 3 · BBC News" and pg.get_attribute("#open", "href").endswith("kenya-floods")
        pg.evaluate("newsShow(1)")
        src = pg.get_attribute("#stage iframe", "src")
        assert src.startswith("https://www.youtube-nocookie.com/embed/H3RoCkEtOk1?") and "mute=1" in src
        assert "origin=https%3A%2F%2Fgink-server.example" in src
        assert pg.evaluate("document.querySelectorAll('.row.on').length") == 1 and "rocket" in pg.inner_text(".row.on")
        pg.click("#stage .sound")                                                       # tap for sound
        assert "mute=0" in pg.get_attribute("#stage iframe", "src")
        pg.evaluate("newsShow(2)")
        assert pg.get_attribute("#stage img", "src") == "https://atom.example/p.jpg"   # no video: its picture
        pg.screenshot(path=str(tmp_path / "news-player.png"))
        br.close()
