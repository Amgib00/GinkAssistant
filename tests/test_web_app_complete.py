"""The whole web app (0.1.171). The owner: "build the full web app add all what is missing and fix all what is broken".

Everything the apps' menus offer now works in the browser too, instead of "That's available in the Gink app": the
+ menu's Add photos or files (the browser's file picker -- it did nothing), Morning briefing (made by Gink's server
from the account's synced tasks, the weather and a headline; by itself each morning while Gink is open in a tab),
Tasks & reminders (the apps' Tasks page with the tasks, reminders and events every device syncs), Identify a song
(8 seconds through the microphone, a WAV made in the browser), Today's news, Media Studio (the apps' page, images kept
in the browser) and New chat; the briefing's "Continue" links; and the Settings rows that were only in the apps --
test notification, natural voice test, profile photo, city and approximate location, use memories, the briefing's
time and "Try it now". Developers get the briefing too: POST /v1/briefing, `gink briefing`, client.briefing(),
gink.briefing()."""
import base64
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import wave
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cli"))
import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
read = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()


def item(uid, kind, title, due=None, done=False, parent=None, updated=1.0):
    return {"id": uid, "updated": updated, "deleted": False,
            "payload": {"kind": kind, "title": title, "notes": "", "due": due, "done": done, "fired": False, "parent": parent,
                        "created": "2026-12-01 09:00:00"}}


@pytest.fixture
def brief(genie_srv, monkeypatch):
    """The server with the weather, the news and the AI's opening line simulated (tests have no internet)."""
    b, c, h = genie_srv
    from ginkassistant.services import briefing as br
    seen = {"weather": [], "ask": []}

    async def weather(city):                          # (no city: none, like briefing.fetch_weather)
        if not city.strip():
            return None
        seen["weather"].append(city)
        return {"place": city.split(",")[0], "now": 29, "high": 31, "low": 24, "rain": 20, "sky": "partly cloudy"}

    async def stories():
        return [{"title": "Floods close schools on Kenya's coast", "link": "https://news.example/kenya"}]

    async def ask(system, facts):
        seen["ask"].append(facts)
        return "Two steps left on the harvest plan, Ama — you're nearly there."
    monkeypatch.setattr(br, "fetch_weather", weather)
    monkeypatch.setattr(b, "_news_stories", stories)
    monkeypatch.setattr(b, "_briefing_ask", ask)
    # the server's clock on the day these tests describe (a person's own clock is trusted within 15 hours of it),
    # so they pass whatever day they run on
    monkeypatch.setattr(b, "_utc_clock", lambda: datetime(2026, 12, 4, 12, 0))
    b._BRIEFING_COUNT.clear()
    return b, c, h, seen


# ---------------------------------------------------------------- the server's morning briefing
def test_the_server_makes_the_morning_briefing_from_the_synced_tasks(brief):
    b, c, h, seen = brief
    r = c.post("/sync", headers=h, json={"since": 0, "push": {"items": [
        item("t1", "task", "Harvest plan"), item("s1", "task", "Buy seeds", done=True, parent="t1"),
        item("s2", "task", "Hire help", parent="t1"), item("s3", "task", "Fix the fence", parent="t1"),
        item("r1", "reminder", "Call Kofi", due="2026-12-04 17:00:00"),
        item("e1", "event", "Market day", due="2026-12-04 09:30:00"),
        item("r0", "reminder", "Pay the rent", due="2026-12-01 10:00:00"),
        item("a1", "alarm", "Wake up", due="2026-12-04 06:00:00"),               # alarms stay on their device
        item("d1", "task", "Old done task", done=True)]}})
    assert r.status_code == 200
    r = c.post("/briefing", headers=h, json={"now": "2026-12-04T07:45:00", "city": "Accra, Ghana", "name": "Ama",
                                            "prefs": {"briefing_projects": True},
                                            "chats": [{"id": "chat-1", "title": "Trip to Kumasi", "when": "yesterday"},
                                                      {"id": "bad id!", "title": "x", "when": "yesterday"},
                                                      {"id": "chat-2", "title": "Morning briefing", "when": "earlier today"}]})
    assert r.status_code == 200, r.text
    md, spoken = r.json()["markdown"], r.json()["spoken"]
    assert md.startswith("### ☀️ Good morning, Ama! Here's your Friday, 04 December.")      # THEIR clock
    assert "Two steps left on the harvest plan, Ama" in md and seen["weather"] == ["Accra, Ghana"]
    assert "**Weather in Accra:** partly cloudy, 29° now (high 31°, low 24°, 20% chance of rain)." in md
    assert "- \U0001F4C5 09:30 — Market day" in md and "- \U0001F514 17:00 — Call Kofi" in md and "Wake up" not in md
    assert "**Overdue (1)**" in md and "- Pay the rent (was due Tue 01 Dec)" in md
    assert "- Harvest plan — 1/3 steps" in md and "Old done task" not in md
    assert "- \U0001F4AC Trip to Kumasi (yesterday) — [Continue](gink://chat/chat-1)" in md
    assert "bad id" not in md and "Morning briefing (earlier" not in md               # only real chat ids, never itself
    assert "**Top story:** [Floods close schools on Kenya's coast](https://news.example/kenya)" in md
    assert "In Accra it's 29 degrees" in spoken and "Top story: Floods close schools" in spoken
    assert "Task 'Harvest plan': 1 of 3 steps done" in seen["ask"][-1] and "Recent conversation: 'Trip to Kumasi'" in seen["ask"][-1]
    # what's in it follows Settings > Morning briefing; Fahrenheit when they asked for it
    md = c.post("/briefing", headers=h, json={"now": "2026-12-04T07:45:00", "city": "Accra, Ghana",
                                              "prefs": {"briefing_news": False, "briefing_plans": False, "briefing_projects": False,
                                                        "temp_unit": "f"}}).json()["markdown"]
    assert "84°F now" in md and "Top story" not in md and "Call Kofi" not in md and "Pick up" not in md
    md = c.post("/briefing", headers=h, json={"now": "2026-12-04T19:05:00", "prefs": {"briefing_weather": False}}).json()["markdown"]
    assert md.startswith("### ☀️ Good evening! Here's your Friday, 04 December.") and "Weather" not in md
    md = c.post("/briefing", headers=h, json={"now": "2026-12-04T07:45:00"}).json()["markdown"]
    assert "*Add your city in Settings → Location to get the weather here.*" in md
    md = c.post("/briefing", headers=h, json={"now": "1999-01-01T07:00:00"}).json()["markdown"]   # not a real clock: the server's
    assert "1999" not in md and "Here's your" in md
    assert c.post("/briefing", json={}).status_code == 401


def test_lockdown_a_daily_limit_and_the_docker_image(brief, monkeypatch):
    b, c, h, seen = brief
    assert c.post("/account/lockdown", headers=h, json={"on": True}).status_code == 200
    md = c.post("/briefing", headers=h, json={"now": "2026-12-04T07:45:00", "city": "Accra",
                                              "chats": [{"id": "c1", "title": "Trip", "when": "yesterday"}]}).json()["markdown"]
    assert "Weather" not in md and "Top story" not in md and seen["weather"] == [] and seen["ask"] == []    # never online
    assert "Trip (yesterday)" in md                                                 # what's on this account stays
    c.post("/account/lockdown", headers=h, json={"on": False})
    monkeypatch.setattr(b, "BRIEFINGS_PER_DAY", 3)
    codes = [c.post("/briefing", headers=h, json={"now": "2026-12-04T07:45:00"}).status_code for _ in range(4)]
    assert codes[-1] == 429 and codes[:2] == [200, 200]
    docker = read("deploy", "Dockerfile")
    assert "COPY src/ginkassistant/services/briefing.py ./briefing.py" in docker
    assert "from . import briefing" in read("src", "ginkassistant", "services", "backend_server.py")


def test_the_approximate_city_comes_from_the_connection(genie_srv, monkeypatch):
    b, c, h = genie_srv
    asked = []

    async def place(ip):
        asked.append(ip)
        return {"name": "Kumasi", "country": "Ghana"} if ip == "41.66.1.2" else None
    monkeypatch.setattr(b, "_ip_place", place)
    r = c.get("/geo/approx", headers=dict(h, **{"X-Forwarded-For": "41.66.1.2, 10.0.0.1"}))
    assert r.status_code == 200 and r.json() == {"name": "Kumasi", "country": "Ghana"} and asked == ["41.66.1.2"]
    r = c.get("/geo/approx", headers=h)                                     # a local address: no estimate
    assert r.status_code == 503 and "Type your city instead" in r.json()["detail"]
    c.post("/account/lockdown", headers=h, json={"on": True})
    assert c.get("/geo/approx", headers=dict(h, **{"X-Forwarded-For": "41.66.1.2"})).status_code == 403
    assert c.get("/geo/approx").status_code == 401
    import asyncio
    monkeypatch.undo()
    assert asyncio.run(b._ip_place("127.0.0.1")) is None and asyncio.run(b._ip_place("10.1.2.3")) is None   # never asked


# ---------------------------------------------------------------- developers: the API, the CLI and both SDKs
@pytest.fixture
def devb(brief):
    b, c, h, seen = brief
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    key = b._create_api_key("ib@example.com", "test")["key"]
    c.post("/sync", headers=h, json={"since": 0, "push": {"items": [item("r1", "reminder", "Call Kofi", due="2026-12-04 17:00:00")]}})
    return b, c, {"Authorization": f"Bearer {key}"}, key, seen


def test_developers_get_the_briefing_from_the_api_cli_and_python_sdk(devb, monkeypatch, capsys):
    b, c, k, key, seen = devb
    r = c.post("/v1/briefing", headers=k, json={"city": "Lagos, Nigeria", "now": "2026-12-04T08:00:00", "units": "f"})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["object"] == "briefing" and isinstance(got["created"], int)
    assert "**Weather in Lagos:**" in got["markdown"] and "84°F" in got["markdown"] and "Call Kofi" in got["markdown"]
    got = c.post("/v1/briefing", headers=k, json={"now": "2026-12-04T08:00:00", "weather": False, "news": False, "plans": False}).json()
    assert "Weather" not in got["markdown"] and "Top story" not in got["markdown"] and "Call Kofi" not in got["markdown"]
    assert c.post("/v1/briefing", json={}).status_code == 401
    spec = c.get("/v1/openapi.json").json()
    assert spec["paths"]["/briefing"]["post"]["operationId"] == "getBriefing" and "Briefing" in spec["components"]["schemas"]
    from gink_cli import main as m

    def api(key_, base, method, path, **kw):
        r = c.request(method, "/v1" + path, headers=k, **kw)
        if r.status_code != 200:
            raise m.GinkError(r.json()["error"]["message"])
        return r
    monkeypatch.setattr(m, "_env_call", api)
    assert m.briefing_command(key, "x", ["--city", "Nairobi, Kenya", "--no-news"]) == 0
    out = capsys.readouterr().out
    assert "**Weather in Nairobi:**" in out and "Top story" not in out
    with pytest.raises(m.GinkError, match="unknown option"):
        m.briefing_command(key, "x", ["--sunny"])
    assert 'if argv[:1] == ["briefing"]' in read("cli", "gink_cli", "main.py")
    from gink import client as sdk
    client = sdk.Client(api_key=key, base_url="http://testserver/v1", http=c)
    got = client.briefing(city="Dakar, Senegal", now=datetime(2026, 12, 4, 18, 30), news=False)
    assert got.object == "briefing" and got.markdown.startswith("### ☀️ Good evening") and "Weather in Dakar" in got.markdown


def test_managed_agents_can_get_the_owners_briefing(devb):
    from test_genie import SCRIPT, SEEN, call
    b, c, k, key, seen = devb
    SCRIPT[:] = [{"content": "", "tool_calls": [call("morning_briefing", city="Kigali, Rwanda", now="2026-12-04T07:10:00")]},
                 {"content": "Your day: call Kofi at 17:00; 29 degrees in Kigali."}]
    it = c.post("/v1/interactions", headers=k, json={"input": "What does my day look like?"}).json()
    assert it["status"] == "completed", it
    step = it["steps"][0]
    assert step["tool"] == "morning_briefing" and step["query"] == "Kigali, Rwanda" and "Weather in Kigali" in step["result"]
    told = [m["content"] for m in SEEN[-1]["messages"] if m["role"] == "tool"][-1]
    assert "Call Kofi" in told and "Here's your Friday, 04 December" in told and seen["weather"][-1] == "Kigali, Rwanda"
    SCRIPT[:] = [{"content": "Done"}]
    c.post("/v1/interactions", headers=k, json={"input": "x", "tools": ["files"]})
    assert "morning_briefing" not in [t["function"]["name"] for t in SEEN[-1]["tools"]]          # it goes online: with the web


def test_the_js_sdk_asks_for_the_briefing():
    src = read("sdk", "js", "index.js")
    assert 'async briefing({ city = "", now, name = "", weather = true, plans = true, news = true, units = "" } = {})' in src
    assert "export interface Briefing" in read("sdk", "js", "index.d.ts") and "gink.briefing(" in read("sdk", "js", "README.md")
    if not shutil.which("node"):
        pytest.skip("node not installed")
    script = ("import { Gink } from " + json.dumps(os.path.join(ROOT, "sdk", "js", "index.js")) + ";\n"
              "const calls = [];\n"
              "const g = new Gink({ apiKey: 'gink_live_x', fetch: async (url, init) => { calls.push([url.split('/v1')[1], JSON.parse(init.body)]);\n"
              "  return new Response(JSON.stringify({ object: 'briefing', created: 1, markdown: '### Hi', spoken: 'Hi' }),"
              " { status: 200, headers: { 'content-type': 'application/json' } }); } });\n"
              "const b = await g.briefing({ city: 'Accra, Ghana', now: new Date(2026, 11, 4, 7, 5, 9), news: false, units: 'f' });\n"
              "console.log(JSON.stringify([b.markdown, calls]));\n")
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    markdown, calls = json.loads(out.stdout.strip().splitlines()[-1])
    assert markdown == "### Hi" and calls == [["/briefing", {"city": "Accra, Ghana", "name": "", "now": "2026-12-04T07:05:09",
                                                              "weather": True, "plans": True, "news": False, "units": "f"}]]


# ---------------------------------------------------------------- nothing on the web says "use the app" any more
def test_every_menu_item_and_place_works_on_the_web():
    page = read("src", "ginkassistant", "ui", "web_chat_view.py")
    bridge = read("webapp", "bridge.js")
    menu = bridge[bridge.index("    menu: function (what) {"):]
    menu = menu[:menu.index("\n    },") + 6]
    opens = bridge[bridge.index("    open: function (what) {"):bridge.index("    menu: function (what) {")]
    plus = re.findall(r'data-act="([a-z]+)"', page[page.index('id="plus-menu"'):page.index("</div>", page.index('id="plus-menu"'))])
    assert plus == ["attach", "camera", "briefing", "tasks", "song", "news", "media", "newchat"]
    for act in plus:
        if act == "camera":                                                    # the page opens the camera itself
            assert "if (b.getAttribute('data-act') === 'camera') { openCamera(); return; }" in page
            continue
        assert f'what === "{act}"' in menu or f'what === "{act}"' in opens, act
    places = set(re.findall(r'data-nav="([a-z]+)"', page)) | set(re.findall(r'data-rail="([a-z]+)"', page)) | set(re.findall(r'data-open="([a-z]+)"', page))
    by_page = {"new", "search", "scheduled", "tasks"}                          # the page does these itself (Workspace: projects)
    for place in places - by_page:
        assert f'what === "{place}"' in opens, place
    assert 'if (a === \'tasks\') { ginkEmit(\'open\', \'tasks\'); return; }' in read("src", "ginkassistant", "ui", "projects_page.py")
    assert "body.webapp .prj-tasks { display: none; }" not in read("src", "ginkassistant", "ui", "projects_page.py")
    # links in answers: the briefing's chats, file cards
    for want in ('/^gink:\\/\\/chat\\//i.test(u)', '/^gink:\\/\\/file\\//i.test(u)', '/^gink:\\/\\/open\\//i.test(u)'):
        assert want in bridge, want
    # another account in this browser never sees the last one's memories, profile, tasks or briefing day
    switch = bridge[bridge.index("another account in this browser"):][:700]
    for key in ("gink_memories", "gink_profile", "gink_items", "gink_idirty", "gink_briefing_last"):
        assert key in switch, key


def test_the_built_web_app_has_the_apps_own_pages():
    html = read("src", "ginkassistant", "services", "web_app", "index.html")
    m = re.search(r"window\.GINK_PAGES = (\{.*?\});\n", html)
    assert m, "the pages aren't built in"
    pages = json.loads(m.group(1).replace("<\\/", "</"))
    media, tasks = pages["media"], pages["tasks"]
    from ginkassistant.services.image_ideas import IDEAS
    assert ":root { __THEME__ }" in media and "__STYLES__" not in media and json.dumps(IDEAS) in media
    assert "<h1>Tasks &amp; reminders</h1>" in tasks and '["alarm", "Alarms"]' not in tasks and '"Set a timer for 10 minutes"' not in tasks
    assert "prefers-color-scheme: dark" not in tasks and "__THEME__" in tasks                 # the chat's own colours go in
    assert "</script>" not in m.group(1)                                                     # never ends the page's script
    assert "<h1>Tasks &amp; alarms</h1>" in read("src", "ginkassistant", "ui", "workspace_page.py")   # the apps keep alarms


# ---------------------------------------------------------------- in a real browser
def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


def png_bytes(w=8, h=6, rgb=(200, 120, 30)) -> bytes:
    import zlib
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


class WebApp:
    """The built web app in Chromium, with Gink's server simulated (every request recorded)."""

    def __init__(self, p, tmp_path, sync_items=(), media_reply=None, launch_args=(), permissions=(), sessions=None):
        self.html = read("src", "ginkassistant", "services", "web_app", "index.html")
        self.calls, self.pushes, self.prefs, self.errors = [], [], [], []
        self.sync_items, self.media_reply = list(sync_items), media_reply
        try:
            self.br = p.chromium.launch(args=list(launch_args))
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        self.ctx = self.br.new_context(viewport={"width": 1200, "height": 850}, permissions=list(permissions), accept_downloads=True)
        self.ctx.route("https://gink.test/**", self.api)
        self.pg = self.ctx.new_page()
        self.pg.on("pageerror", lambda e: self.errors.append(str(e)))
        self.pg.on("dialog", lambda d: d.accept())
        token = "x." + base64.urlsafe_b64encode(json.dumps({"name": "Ama Owusu"}).encode()).decode().rstrip("=") + ".y"
        self.pg.goto("https://gink.test/app")
        self.pg.evaluate("([t, s]) => { localStorage.setItem('gink_token', t); localStorage.setItem('gink_email', 'ama@example.org');"
                         " localStorage.setItem('gink_policy_seen', '2099'); if (s) localStorage.setItem('gink_sessions', JSON.stringify(s)); }",
                         [token, sessions])
        self.pg.goto("https://gink.test/app")
        self.pg.wait_for_function("() => window.ginkStarted === true", timeout=15000)

    def api(self, route):
        from ginkassistant.services.markdown_render import render_markdown_body
        url, req = route.request.url, route.request
        if url.rstrip("/").endswith("/app"):
            return route.fulfill(body=self.html, content_type="text/html")
        path = url.split("gink.test", 1)[1]
        body = req.post_data or ""
        try:
            data = json.loads(body) if body else {}
        except ValueError:
            data = {}
        self.calls.append((req.method, path, data))
        if path == "/sync":
            self.pushes.append(data.get("push") or {})
            changes = {"items": self.sync_items} if not data.get("since") else {}
            return route.fulfill(json={"changes": changes, "now": time.time()})
        if path == "/account/preferences":
            if req.method == "PUT":
                self.prefs.append(data.get("prefs") or {})
            return route.fulfill(json={"updated": time.time(), "prefs": {}})
        if path == "/render":
            if "markdown" in data:
                return route.fulfill(json={"html": render_markdown_body(data["markdown"])})
            return route.fulfill(json={"html": [render_markdown_body(x) for x in data.get("items") or []]})
        if path == "/ai/usage":
            return route.fulfill(json={"plan": "free", "used": 2, "limit": 50, "images_used": 1, "images_limit": 3})
        if path == "/media/image":
            if self.media_reply:
                return route.fulfill(**self.media_reply)
            return route.fulfill(json={"image_b64": base64.b64encode(png_bytes(64, 48)).decode(), "mime_type": "image/png",
                                       "used": 2, "limit": 3})
        if path == "/briefing":
            return route.fulfill(json={"markdown": "### ☀️ Good morning, Ama! Here's your Friday, 04 December.\n\n"
                                                   "**Pick up where you left off**\n\n- \U0001F4AC Trip to Kumasi (yesterday) — "
                                                   "[Continue](gink://chat/old-chat-1)\n\nHave a great day!",
                                       "spoken": "Good morning, Ama!"})
        if path == "/media/song":
            return route.fulfill(json={"match": True, "title": "Calm Down", "artist": "Rema", "url": "https://www.shazam.com/track/1"})
        if path.startswith("/geo/search"):
            return route.fulfill(json={"places": [{"name": "Accra", "display": "Accra, Greater Accra Region, Ghana", "lat": 5.6, "lon": -0.2}]})
        if path == "/geo/approx":
            return route.fulfill(json={"name": "Kumasi", "country": "Ghana"})
        if path == "/news/stories":
            return route.fulfill(json={"stories": [{"title": "Floods close schools", "link": "https://news.example/a", "spoken": "Floods."}],
                                       "markdown": "**Today's stories**\n1. [Floods close schools](https://news.example/a)",
                                       "player": "/news/watch/abc"})
        if path.startswith("/news/watch"):
            return route.fulfill(body="<html><body>player</body></html>", content_type="text/html")
        if path == "/voice/speak":
            return route.fulfill(status=503, json={"detail": "The natural voice isn't set up on this server yet."})
        return route.fulfill(json={})

    def wait(self, cond, ms=8000):
        end = time.time() + ms / 1000
        while time.time() < end:
            if cond():
                return True
            self.pg.wait_for_timeout(100)
        return False

    def plus(self, act):
        self.pg.click("#plus")
        self.pg.click(f'#plus-menu [data-act="{act}"]')

    def frame(self):
        return self.pg.frame_locator("#gink-sub iframe")

    def pushed(self, kind):
        return [d for x in self.pushes for d in (x.get(kind) or [])]


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_the_plus_menu_does_everything_in_the_browser(tmp_path):
    old = {"old-chat-1": {"id": "old-chat-1", "messages": [{"role": "user", "content": "Plan my trip to Kumasi"},
                                                           {"role": "assistant", "content": "Day one: Manhyia Palace."}],
                          "title": "Trip to Kumasi", "updated": time.time() - 86400, "pinned": False, "deleted": False}}
    with _browser()() as p:
        w = WebApp(p, tmp_path, sessions=old)
        pg = w.pg
        pg.click("#plus")
        assert pg.inner_text('#plus-menu [data-act="tasks"]').endswith("Tasks & reminders")
        pg.keyboard.press("Escape"); pg.evaluate("document.querySelectorAll('.menu').forEach(m => m.classList.add('hidden'))")
        # Add photos or files: the browser's own picker, then read like a dropped file
        with pg.expect_file_chooser() as fc:
            w.plus("attach")
        assert fc.value.is_multiple()
        fc.value.set_files(files=[{"name": "budget.txt", "mimeType": "text/plain", "buffer": b"Budget: 1850 euros"}])
        assert w.wait(lambda: any(c[1] == "/attachments/read" and c[2].get("name") == "budget.txt" for c in w.calls))
        assert "DESKTOP" not in pg.inner_text("body") and "available in the Gink app" not in pg.inner_text("body")
        pg.evaluate("ginkEmit('remove_attachment', 0)")
        # New chat
        w.plus("newchat")
        assert w.wait(lambda: pg.evaluate("document.body.classList.contains('home')"))
        # Today's news: Live News, as when it's asked in the chat
        w.plus("news")
        assert w.wait(lambda: any(c[1] == "/news/stories" for c in w.calls))
        assert w.wait(lambda: "Floods close schools" in pg.inner_text("#feed"))
        pg.evaluate("document.querySelector('#gink-news button') && document.querySelector('#gink-news button').click()")
        # Morning briefing: its own chat, with the server's briefing; its "Continue" opens that chat
        w.plus("briefing")
        assert w.wait(lambda: "Good morning, Ama!" in pg.inner_text("#feed"))
        sent = [c for c in w.calls if c[1] == "/briefing"][-1][2]
        assert sent["now"][:10] == datetime.now().strftime("%Y-%m-%d") and sent["name"] == "Ama"
        assert sent["prefs"]["briefing_weather"] is True and {"id": "old-chat-1", "title": "Trip to Kumasi", "when": "yesterday"} in sent["chats"]
        chats = pg.evaluate("JSON.parse(localStorage.getItem('gink_sessions'))")
        mine = [s for s in chats.values() if (s.get("messages") or [{}])[0].get("content") == "☀️ Morning briefing"]
        assert len(mine) == 1 and mine[0]["messages"][1]["content"].startswith("### ☀️ Good morning, Ama!")
        pg.click("#feed a:has-text('Continue')")
        assert w.wait(lambda: "Manhyia Palace" in pg.inner_text("#feed"))
        assert not w.errors, w.errors
        w.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_identify_a_song_records_a_wav_in_the_browser(tmp_path):
    with _browser()() as p:
        w = WebApp(p, tmp_path, launch_args=("--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                              "--autoplay-policy=no-user-gesture-required"), permissions=("microphone",))
        pg = w.pg
        w.plus("song")
        assert w.wait(lambda: "Listening\u2026 hold your device near the music." in pg.inner_text("#notify-host"), 3000)
        assert w.wait(lambda: any(c[1] == "/media/song" for c in w.calls), 20000), "nothing was sent"
        sent = [c for c in w.calls if c[1] == "/media/song"][-1][2]
        wav = base64.b64decode(sent["audio_b64"])
        with wave.open(io.BytesIO(wav)) as f:
            assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 16000)
            assert 7.5 <= f.getnframes() / 16000 <= 8.6 and sent["format"] == "wav"
        assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE" and 1000 <= len(wav) <= 3_000_000      # what the server takes
        assert w.wait(lambda: "I’m hearing Calm Down by Rema right now" in pg.inner_text("#feed"))
        assert pg.locator("#feed a[href='https://www.shazam.com/track/1']").count() == 1
        chats = pg.evaluate("JSON.parse(localStorage.getItem('gink_sessions'))")
        assert any(s["messages"][0]["content"] == "\U0001F3B5 Identify a song" for s in chats.values())
        assert not w.errors, w.errors
        w.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_media_studio_makes_keeps_and_deletes_images_in_the_browser(tmp_path):
    with _browser()() as p:
        w = WebApp(p, tmp_path)
        pg = w.pg
        pg.click('#side [data-nav="media"]')
        f = w.frame()
        f.locator("#prompt").wait_for()
        assert w.wait(lambda: f.locator("#usage").inner_text() == "2 of 3 images left today · more with Gink Pro")
        f.locator(".idea").first.click()
        f.locator("[data-style=illustration]").click(); f.locator("[data-aspect='16:9']").click()
        f.locator("#prompt").fill("A sunset over the old harbour in Saint-Louis")
        with pg.expect_file_chooser() as fc:
            f.locator("#add-photo").click()
        fc.value.set_files(files=[{"name": "me.png", "mimeType": "image/png", "buffer": png_bytes(40, 30)}])
        assert w.wait(lambda: f.locator("#photo").is_visible())
        pg.wait_for_timeout(300)
        f.locator("#create").click()
        assert w.wait(lambda: f.locator(".tile:not(.pending)").count() == 1), "no image in the gallery"
        sent = [c for c in w.calls if c[1] == "/media/image"][-1][2]
        assert sent["prompt"] == "A sunset over the old harbour in Saint-Louis" and sent["aspect_ratio"] == "16:9"
        assert sent["style"] == "illustration" and base64.b64decode(sent["photo_b64"])[:3] == b"\xff\xd8\xff"   # the photo, as a JPEG
        assert f.locator("#msg").inner_text() == "Done — saved to your gallery."
        assert "A sunset over the old harbour" in f.locator(".tile .cap").inner_text()
        f.locator(".tile img").click()                                          # Open: the picture, big
        assert w.wait(lambda: f.locator("#gink-lightbox img").count() == 1)
        pg.keyboard.press("Escape")
        assert f.locator("#gink-lightbox").count() == 0 and pg.is_visible("#gink-sub")
        with pg.expect_download() as dl:
            f.locator(".tile [data-a=save]").click()
        assert dl.value.suggested_filename == "A sunset over the old harbour.png"
        f.locator("#back").click()
        assert not pg.is_visible("#gink-sub")
        # kept in this browser: there again after a reload
        pg.reload(); pg.wait_for_function("() => window.ginkStarted === true")
        pg.evaluate("ginkEmit('open', 'media')")
        f = w.frame()
        assert w.wait(lambda: f.locator(".tile:not(.pending)").count() == 1)
        f.locator(".tile [data-a=delete]").click()                              # (the page asks; the test says yes)
        assert w.wait(lambda: f.locator(".tile:not(.pending)").count() == 0)
        # the server's own words when it can't: today's images are used up
        w.media_reply = {"status": 429, "json": {"error": {"message": "You've created today's 3 images. More tomorrow.", "code": "daily_limit"}}}
        f.locator("#prompt").fill("A baobab at dawn")
        f.locator("#create").click()
        assert w.wait(lambda: f.locator("#msg").inner_text() == "You've created today's 3 images. More tomorrow.")
        assert f.locator("#create").is_enabled() and f.locator(".tile.pending").count() == 0
        # dark: the chat's own colours
        pg.evaluate("ginkEmit('setting', {key: 'theme', value: 'dark'}); ginkEmit('open', 'media')")
        f = w.frame()
        f.locator("#prompt").wait_for()
        assert w.frame().locator("body").evaluate("b => getComputedStyle(b).backgroundColor") == "rgb(22, 25, 23)"
        assert not w.errors, w.errors
        w.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_tasks_and_reminders_sync_with_the_apps(tmp_path):
    today = datetime.now()
    soon = (today - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S")
    synced = [item("t1", "task", "Harvest plan"), item("s1", "task", "Buy seeds", done=True, parent="t1"),
              item("s2", "task", "Hire help", parent="t1"),
              item("r0", "reminder", "Pay the rent", due=(today - timedelta(days=3)).strftime("%Y-%m-%d 10:00:00")),
              item("r9", "reminder", "Take the bread out", due=soon)]
    with _browser()() as p:
        w = WebApp(p, tmp_path, sync_items=synced)
        pg = w.pg
        # a reminder that comes due while Gink is open: a notification, with Done
        assert w.wait(lambda: "Take the bread out" in pg.inner_text("body"), 12000), "the reminder never showed"
        assert w.wait(lambda: any(d["id"] == "r9" and d["payload"]["fired"] for d in w.pushed("items")), 8000)
        pg.click("#notify-host .gnote:has-text('Take the bread out') button.primary")      # Done
        assert w.wait(lambda: any(d["id"] == "r9" and d["payload"]["done"] for d in w.pushed("items")), 6000)
        w.plus("tasks")
        f = w.frame()
        f.locator("#lists").wait_for()
        lists = f.locator("#lists").inner_text()
        assert "Harvest plan" in lists and "1/2 steps" in lists and "Hire help" in lists and "Buy seeds" not in lists
        assert "OVERDUE" in lists.upper() and "Pay the rent" in lists
        assert f.locator(".card").count() == 3 and "Alarms" not in f.locator("#seg").inner_text()
        f.locator("#cmd").fill("remind me to call Ama at 5pm")
        f.locator("#go").click()
        assert f.locator("#status").inner_text().startswith("Reminder set: Call Ama — ")
        f.locator("#cmd").fill("Add buy seeds for the north field to my list")
        f.locator("#cmd").press("Enter")
        f.locator("#cmd").fill("set a timer for 10 minutes")
        f.locator("#cmd").press("Enter")
        assert f.locator("#status").inner_text().startswith("Alarms and timers ring on the device that set them")
        assert w.wait(lambda: any(d["payload"].get("title") == "Call Ama" for d in w.pushed("items")), 6000)
        call = [d for d in w.pushed("items") if d["payload"].get("title") == "Call Ama"][-1]
        assert call["payload"]["kind"] == "reminder" and call["payload"]["due"].endswith(" 17:00:00") and re.fullmatch(r"[0-9a-f]{32}", call["id"])
        assert any(d["payload"].get("title") == "Buy seeds for the north field" and d["payload"]["kind"] == "task" for d in w.pushed("items"))
        f.locator(".row:has-text('Hire help') .chk").click()
        assert w.wait(lambda: any(d["id"] == "s2" and d["payload"].get("done") for d in w.pushed("items")), 6000)
        f.locator("[data-kind=reminder]").click()
        assert "Harvest plan" not in f.locator("#lists").inner_text() and "Call Ama" in f.locator("#lists").inner_text()
        f.locator("[data-kind='']").click()
        f.locator(".row:has-text('Harvest plan') .del").click()                # a task goes with its steps
        assert w.wait(lambda: {"t1", "s1", "s2"} <= {d["id"] for d in w.pushed("items") if d["deleted"]}, 6000)
        f.locator("#back").click()
        assert not pg.is_visible("#gink-sub")
        assert not w.errors, w.errors
        w.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_tell_gink_and_the_briefing_time_follow_the_apps_rules(tmp_path):
    """The web's quick rules give the apps' answers (services/actions/quick_parse.py), and its morning check the apps'
    briefing.is_due."""
    from ginkassistant.services.actions import quick_parse as qp
    from ginkassistant.services import briefing as br
    at = datetime(2026, 12, 4, 8, 0)
    asks = ["remind me to call Ama at 5pm", "Remind me to stretch in 20 minutes", "remind me about the rent tomorrow at 9:30",
            "remind me to water the plants at 7am", "remind me to buy bread in 1 hour and 30 minutes",
            "remind me to send the report at 12am", "add buy seeds to my list", "put pay the electricity bill on my to-do list"]
    with _browser()() as p:
        w = WebApp(p, tmp_path)
        pg = w.pg
        for ask in asks:
            want = qp.parse(ask, at)
            got = pg.evaluate("([t, a]) => ginkQuickItem(t, a)", [ask, at.isoformat()])
            if want[0] == "add_reminder":
                assert got["kind"] == "reminder" and got["due"] == want[1]["when"] and got["title"].lower() == want[1]["text"].lower(), (ask, got, want)
            else:
                assert want[0] == "add_task" and got == {"kind": "task", "title": want[1]["title"]}, (ask, got, want)
        assert pg.evaluate("ginkQuickItem('Wake me up at 6:30')") == {"device": True}
        assert pg.evaluate("ginkQuickItem('remind me every day at 8 to drink water')") == {"repeat": True}
        assert pg.evaluate("ginkQuickItem('Meet Kofi at 3 Main Street')") is None             # not a time
        assert pg.evaluate("([a]) => ginkQuickItem('Call Ama tomorrow at 10', a)", [at.isoformat()])["due"] == "2026-12-05 10:00"
        # the morning check: a day already briefed, a new browser, the days and the hours
        pg.evaluate("localStorage.setItem('gink_briefing_last', '2026-12-03')")
        cases = [("07:30", "every", datetime(2026, 12, 4, 7, 29)), ("07:30", "every", datetime(2026, 12, 4, 7, 30)),
                 ("07:30", "every", datetime(2026, 12, 4, 11, 59)), ("07:30", "every", datetime(2026, 12, 4, 12, 0)),
                 ("11:30", "every", datetime(2026, 12, 4, 12, 15)), ("08:00", "weekdays", datetime(2026, 12, 5, 9, 0)),
                 ("08:00", "weekends", datetime(2026, 12, 5, 9, 0)), ("08:00", "weekends", datetime(2026, 12, 7, 9, 0))]
        for when, days, now in cases:
            pg.evaluate("([t, d]) => { ginkEmit('setting', {key: 'briefing_time', value: t}); ginkEmit('setting', {key: 'briefing_days', value: d}); }", [when, days])
            want = br.is_due({"briefing_time": when, "briefing_days": days, "briefing_last_date": "2026-12-03"}, now)
            assert pg.evaluate("([a]) => ginkBriefingDue(a)", [now.isoformat()]) is want, (when, days, now)
        pg.evaluate("ginkEmit('setting', {key: 'briefing_enabled', value: false})")
        assert pg.evaluate("ginkBriefingDue('2026-12-04T08:00:00')") is False
        pg.evaluate("ginkEmit('setting', {key: 'briefing_enabled', value: true}); localStorage.removeItem('gink_briefing_last')")
        assert pg.evaluate("ginkBriefingDue('2026-12-04T08:00:00')") is False                 # a new browser: from tomorrow
        assert pg.evaluate("localStorage.getItem('gink_briefing_last')") == "2026-12-04"
        assert not w.errors, w.errors
        w.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_the_settings_rows_from_the_apps_work_on_the_web(tmp_path):
    with _browser()() as p:
        w = WebApp(p, tmp_path, permissions=("notifications",))
        pg = w.pg
        pg.evaluate("""() => { window.__notes = []; const N = window.Notification;
            window.Notification = function (t, o) { window.__notes.push([t, (o || {}).body]); };
            window.Notification.permission = 'granted'; window.Notification.requestPermission = () => Promise.resolve('granted'); }""")
        pg.evaluate("openSettings('general')")
        pg.click("[data-act=test_notify]")
        assert w.wait(lambda: pg.evaluate("window.__notes.length") == 1)
        assert pg.evaluate("window.__notes")[0] == ["Notifications work", "This is how Gink’s notifications look on this device."]
        pg.evaluate("openSettings('voice')")
        pg.click("[data-act=test_voice]")
        assert w.wait(lambda: "Natural voice not working: The natural voice isn't set up on this server yet." in pg.inner_text("body"))
        # the profile photo: a square, follows the account to the apps
        pg.evaluate("openSettings('account')")
        pg.wait_for_timeout(800)                                                # (the panel draws again with the account's info)
        pg.set_input_files("#photo-file", files=[{"name": "me.png", "mimeType": "image/png", "buffer": png_bytes(300, 200)}])
        assert w.wait(lambda: any((d.get("payload") or {}).get("photo", "").startswith("data:image/jpeg;base64,") for d in w.pushed("profile")))
        photo = [d for d in w.pushed("profile") if (d.get("payload") or {}).get("photo")][-1]["payload"]["photo"]
        assert pg.evaluate("([s]) => new Promise(ok => { const i = new Image(); i.onload = () => ok([i.width, i.height]); i.src = s; })", [photo]) == [256, 256]
        assert w.wait(lambda: pg.locator(".avatar-lg img").count() == 1)
        pg.click("[data-act=remove_photo]")
        assert w.wait(lambda: any(d.get("payload", {}).get("photo") == "" for d in w.pushed("profile")))
        # Privacy: Use memories in answers
        pg.evaluate("openSettings('privacy')")
        assert pg.locator("input[data-key=use_memory]").count() == 1
        # Location: the city (found by Gink's server), or estimated from the connection
        pg.evaluate("openSettings('location')")
        pg.fill("[data-input=city]", "accra")
        pg.click("[data-act=save_city]")
        assert w.wait(lambda: any(x.get("briefing_city") == "Accra, Ghana" for x in w.prefs))
        assert any(c[1].startswith("/geo/search") and "q=accra" in c[1] for c in w.calls)
        pg.click("[data-act=detect_location]")
        assert w.wait(lambda: any(x.get("briefing_city") == "Kumasi, Ghana" for x in w.prefs))
        assert w.wait(lambda: pg.input_value("[data-input=city]") == "Kumasi, Ghana")
        assert "Kumasi, Ghana" in pg.inner_text("#s-main")                      # Your area
        # Morning briefing: its time, and Try it now
        pg.evaluate("openSettings('briefing')")
        assert "On the web, your briefing comes while Gink is open in a tab" in pg.inner_text("body")
        pg.fill("[data-input=briefing_time]", "6.45")
        pg.click("[data-act=save_briefing_time]")
        assert w.wait(lambda: any(x.get("briefing_time") == "06:45" for x in w.prefs))
        pg.click("[data-act=brief_now]")
        assert w.wait(lambda: "Good morning, Ama!" in pg.inner_text("#feed"))
        sent = [c for c in w.calls if c[1] == "/briefing"][-1][2]
        assert sent["city"] == "Kumasi, Ghana"
        # the AI knows where they are now (Settings > Location), as in the apps
        pg.evaluate("window.closeSettings && closeSettings(); ginkEmit('new_chat'); ginkEmit('send', 'What should I wear today?')")
        assert w.wait(lambda: any(c[1].endswith("/chat/completions") for c in w.calls))
        body = [c for c in w.calls if c[1].endswith("/chat/completions")][-1][2]
        system = "\n".join(m["content"] for m in body["messages"] if m["role"] == "system" and isinstance(m["content"], str))
        assert "The user's location: Kumasi, Ghana." in system and "+ menu > Tasks & reminders" in system
        assert not w.errors, w.errors
        w.br.close()
