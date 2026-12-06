"""0.1.173 on Gink's chat page, in a real browser (the web app; the apps share the page): an answer cut mid-way picks
up from the last piece that arrived; a message sent offline goes when the connection is back; an answer still coming
when the page reloaded is picked up when its chat opens; files dropped anywhere -- a big one in parts that carry on
after a 409 -- and folders; the sign-in page tries again with the same Idempotency-Key; Data saver sends smaller
photos; the connection line; the page opens with no internet (the offline copy)."""
import base64
import io
import json
import os
import sys
import time
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import pytest

from test_web_app_complete import WebApp, _browser, read     # Playwright's sync_playwright: GitHub's browser job runs this file

OUT = os.environ.get("GINK_SHOTS", "")                       # where to keep screenshots (optional)
WORDS = ["Plant ", "the ", "seeds ", "after ", "the ", "first ", "rain, ", "then ", "water ", "them ", "weekly."]


def ev(piece):
    return "data: " + json.dumps({"choices": [{"index": 0, "delta": {"content": piece}}]}) + "\n\n"


class App173(WebApp):
    """The web app with the chat stream cut on purpose, resumes, uploads in parts and files read."""

    def __init__(self, *a, cut_after=None, **k):
        self.cut_after = cut_after          # the chat stream ends (without [DONE]) after this many pieces, once
        self.chats, self.resumes, self.puts, self.reads, self.health = [], [], [], [], 0
        self.uploaded, self.offline = {}, False
        super().__init__(*a, **k)

    def go_offline(self, on: bool):
        """No connection: the browser says so (navigator.onLine) and every request fails (routes still answer otherwise)."""
        self.offline = on
        self.ctx.set_offline(on)

    def api(self, route):
        req = route.request
        url = req.url
        path = urlparse(url.split("gink.test", 1)[1] if "gink.test" in url else url).path
        if self.offline:
            return route.abort("internetdisconnected")
        try:
            data = json.loads(req.post_data or "{}") if req.method in ("POST", "PUT") and "/uploads/" not in path else {}
        except ValueError:
            data = {}
        if path == "/health":
            self.health += 1
            return route.fulfill(json={"ok": True})
        if path == "/app/sw.js":
            from ginkassistant.services import backend_server as b
            return route.fulfill(body=b.SW_SCRIPT, content_type="application/javascript",
                                 headers={"Service-Worker-Allowed": "/app"})
        if path == "/ai/openai/v1/chat/completions" and data.get("stream"):
            self.chats.append((data, dict(req.headers)))
            if self.cut_after is not None:
                n, self.cut_after = self.cut_after, None
                return route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                     body="".join(ev(w) for w in WORDS[:n]))          # ...and the line goes quiet
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                 body="".join(ev(w) for w in WORDS) + "data: [DONE]\n\n")
        if path.startswith("/ai/resume/"):
            start = int(parse_qs(urlparse(url).query).get("from", ["0"])[0])
            self.resumes.append((path.rsplit("/", 1)[1], start, req.method))
            if req.method == "DELETE":
                return route.fulfill(json={"stopped": True})
            events = [ev(w) for w in WORDS] + ["data: [DONE]\n\n"]
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"}, body="".join(events[start:]))
        if path == "/uploads" and req.method == "POST":
            self.uploaded = {"id": "upl_bigfile00001", "size": data["size"], "received": 0, "refused": False}
            return route.fulfill(json={"id": "upl_bigfile00001", "received": 0, "size": data["size"], "chunk_size": 524288})
        if path.startswith("/uploads/") and req.method == "PUT":
            at = int(parse_qs(urlparse(url).query)["offset"][0])
            part = req.post_data_buffer or b""
            self.puts.append((at, len(part), req.headers.get("idempotency-key")))
            u = self.uploaded
            if len(self.puts) == 3 and not u["refused"]:          # the server only kept the first part: from there
                u["refused"] = True
                u["received"] = 524288
                return route.fulfill(status=409, json={"detail": "send it from 524288", "received": 524288})
            if at == u["received"]:
                u["received"] += len(part)
            return route.fulfill(json={"id": u["id"], "received": u["received"], "complete": u["received"] >= u["size"]})
        if path == "/attachments/read":
            self.reads.append({k: (v if k != "data" else v[:40]) for k, v in data.items()})
            if data.get("upload_id"):
                return route.fulfill(json={"name": data["name"], "kind": "text", "note": "5.0 MB · binary data",
                                           "text": "[big.bin: binary data, 5.0 MB. Gink can't open everything in this kind of file]"})
            return route.fulfill(json={"name": data.get("name"), "kind": "text", "note": "1 KB", "text": "Bring rain boots."})
        if path == "/ai/openai/v1/chat/completions":
            return route.fulfill(json={"choices": [{"message": {"role": "assistant", "content": "ok"}}]})
        return super().api(route)


def answer_in(pg):
    return pg.locator("#feed .assistant-text").last.inner_text()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_an_answer_cut_mid_way_picks_up_where_it_stopped(tmp_path):
    with _browser()() as p:
        app = App173(p, tmp_path, cut_after=4)
        pg = app.pg
        pg.evaluate("ginkEmit('send', 'When do I plant?')")
        assert app.wait(lambda: len(app.resumes) >= 1, 15000), "it never picked the answer up"
        assert app.wait(lambda: "".join(WORDS) in answer_in(pg) and pg.locator("#feed .assistant-text .gactions").count() >= 1, 10000)
        body, headers = app.chats[0]
        rid = body["gink_resume"]
        assert app.resumes[0] == (rid, 4, "GET") and headers.get("x-gink-turn") == rid and len(app.chats) == 1
        saved = pg.evaluate("JSON.parse(localStorage.getItem('gink_sessions'))")
        msgs = [m for s in saved.values() for m in s["messages"]]
        assert msgs[-1]["role"] == "assistant" and msgs[-1]["content"] == "".join(WORDS)
        assert pg.evaluate("JSON.parse(localStorage.getItem('gink_inflight') || '{}')") == {}
        assert app.errors == []
        app.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_a_message_sent_offline_goes_when_the_connection_is_back(tmp_path):
    with _browser()() as p:
        app = App173(p, tmp_path)
        pg = app.pg
        app.go_offline(True)
        pg.evaluate("ginkEmit('send', 'Remind me what to plant')")
        assert app.wait(lambda: "Waiting for the connection" in pg.inner_text("#feed"), 8000), pg.inner_text("#feed")
        assert app.wait(lambda: pg.locator("#netline.on.offline").count() == 1, 5000)
        assert "Offline" in pg.inner_text("#netline")
        if OUT:
            pg.screenshot(path=os.path.join(OUT, "gink-0.1.173-offline.png"))
        kept = pg.evaluate("JSON.parse(localStorage.getItem('gink_inflight'))")
        assert len(kept) == 1 and list(kept.values())[0]["rid"] and app.chats == []
        app.go_offline(False)
        assert app.wait(lambda: "".join(WORDS) in answer_in(pg), 20000), pg.inner_text("#feed")
        assert len(app.chats) == 1 and app.chats[0][0]["gink_resume"] == list(kept.values())[0]["rid"]   # once, the same answer
        assert app.wait(lambda: "Back online" in pg.inner_text("#netline") or pg.locator("#netline.on").count() == 0, 5000)
        assert app.errors == []
        app.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_an_answer_still_coming_at_a_reload_is_picked_up(tmp_path):
    now = time.time()
    sessions = {"plan-1": {"id": "plan-1", "title": "Planting", "updated": now, "created": now,
                           "messages": [{"role": "user", "content": "When do I plant?"}]}}
    with _browser()() as p:
        app = App173(p, tmp_path, sessions=sessions)
        pg = app.pg
        pg.evaluate("([at]) => localStorage.setItem('gink_inflight', JSON.stringify({'plan-1': {rid: 'reloadedanswer0001', "
                    "at: at, text: 'Plant ', files: false}}))", [int(time.time() * 1000)])
        pg.evaluate("ginkEmit('select_session', 'plan-1')")
        assert app.wait(lambda: "".join(WORDS) in pg.inner_text("#feed"), 15000), pg.inner_text("#feed")
        assert app.chats and app.chats[0][0]["gink_resume"] == "reloadedanswer0001"         # the same answer: once
        assert [m["role"] for m in app.chats[0][0]["messages"] if m["role"] != "system"] == ["user"]
        assert app.wait(lambda: pg.evaluate("JSON.parse(localStorage.getItem('gink_inflight') || '{}')") == {})
        saved = pg.evaluate("JSON.parse(localStorage.getItem('gink_sessions'))")["plan-1"]["messages"]
        assert [m["role"] for m in saved] == ["user", "assistant"]
        assert app.errors == []
        app.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_any_file_dropped_anywhere_and_big_ones_in_parts(tmp_path):
    with _browser()() as p:
        app = App173(p, tmp_path)
        pg = app.pg
        # dragging files over the page: a clear place to drop them
        pg.evaluate("""() => { const dt = new DataTransfer(); dt.items.add(new File(['x'], 'a.txt'));
                               document.body.dispatchEvent(new DragEvent('dragenter', {dataTransfer: dt, bubbles: true})); }""")
        assert pg.locator("#dropzone.on").is_visible() and "Drop to add to your message" in pg.inner_text("#dropzone")
        if OUT:
            pg.screenshot(path=os.path.join(OUT, "gink-0.1.173-drop-zone.png"))
        pg.evaluate("""() => {
            const dt = new DataTransfer();
            dt.items.add(new File(['Bring rain boots.'], 'notes.txt', {type: 'text/plain'}));
            const big = new Uint8Array(5 * 1024 * 1024); for (let i = 0; i < big.length; i += 4096) big[i] = i % 251;
            dt.items.add(new File([big], 'big.bin', {type: 'application/octet-stream'}));
            document.body.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
        }""")
        assert pg.locator("#dropzone.on").count() == 0
        assert app.wait(lambda: len(app.reads) == 2, 20000), (app.reads, app.puts)
        names = sorted(r["name"] for r in app.reads)
        assert names == ["big.bin", "notes.txt"] and any(r.get("upload_id") == "upl_bigfile00001" for r in app.reads)
        # in parts from 512 KB (growing on a fast line since 0.1.175); the server said it only had the first one: the
        # rest from there, each once
        offsets, sizes = [at for at, n, k in app.puts], [n for at, n, k in app.puts]
        assert offsets[:2] == [0, 524288] and sizes[0] == 524288 and offsets[3] == 524288
        assert offsets[-1] + sizes[-1] == 5 * 1024 * 1024 and max(sizes) > 524288 and max(sizes) <= 8 * 1024 * 1024
        assert all(k == f"upl_bigfile00001-{at}" for at, n, k in app.puts)
        assert app.wait(lambda: "5.0 MB" in pg.inner_text("#atts") and "1 KB" in pg.inner_text("#atts"))
        pg.evaluate("ginkEmit('send', 'What are these?')")
        assert app.wait(lambda: len(app.chats) == 1, 10000)
        said = app.chats[0][0]["messages"][-1]["content"]
        assert '<attached_file name="big.bin"' in said and "Bring rain boots." in said
        # a dropped folder: every file inside, with its path -- hidden files and build folders left out
        found = pg.evaluate("""() => new Promise(resolve => {
            const file = (name, path) => ({isFile: true, isDirectory: false, name, fullPath: path,
                                           file: (ok) => ok(new File(['x'], name))});
            const dir = (name, path, kids) => ({isFile: false, isDirectory: true, name, fullPath: path,
                                                createReader: () => { let done = false;
                                                  return {readEntries: (ok) => { const out = done ? [] : kids; done = true; ok(out); }}; }});
            const trip = dir('trip', '/trip', [file('notes.txt', '/trip/notes.txt'), file('.DS_Store', '/trip/.DS_Store'),
                                               dir('photos', '/trip/photos', [file('day1.txt', '/trip/photos/day1.txt')]),
                                               dir('node_modules', '/trip/node_modules', [file('x.js', '/trip/node_modules/x.js')])]);
            ginkFilesFromDrop({items: [{kind: 'file', webkitGetAsEntry: () => trip}], files: []},
                              (list, skipped) => resolve(list.map(x => x[1]).sort().concat([skipped])));
        })""")
        assert found == ["trip/notes.txt", "trip/photos/day1.txt", 0]
        assert app.errors == []
        app.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_data_saver_sends_smaller_photos_and_the_connection_line(tmp_path):
    with _browser()() as p:
        app = App173(p, tmp_path)
        pg = app.pg
        pg.evaluate("ginkEmit('setting', {key: 'data_saver', value: 'on'})")
        assert pg.evaluate("window.ginkDataSaver()") is True
        pg.evaluate("""() => new Promise(resolve => {
            const c = document.createElement('canvas'); c.width = 2400; c.height = 1200;
            const g = c.getContext('2d'); g.fillStyle = '#2a7'; g.fillRect(0, 0, 2400, 1200);
            c.toBlob(b => { ginkReadFile(new File([b], 'field.png', {type: 'image/png'})); resolve(); }, 'image/png');
        })""")
        assert app.wait(lambda: pg.locator("#atts img").count() == 1, 8000)
        pg.evaluate("ginkEmit('send', 'What is in this field?')")
        assert app.wait(lambda: len(app.chats) == 1, 10000)
        parts = app.chats[0][0]["messages"][-1]["content"]
        url = [x["image_url"]["url"] for x in parts if x.get("type") == "image_url"][0]
        from PIL import Image
        img = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
        assert max(img.size) == 1024                                       # Data saver: 1,024 pixels at most
        assert pg.evaluate("ginkEmit('setting', {key: 'data_saver', value: 'off'}), window.ginkDataSaver()") is False
        # the connection line
        pg.evaluate("setConnection('reconnecting')")
        assert "Reconnecting" in pg.inner_text("#netline") and pg.locator("#netline.on.reconnecting").count() == 1
        if OUT:
            pg.screenshot(path=os.path.join(OUT, "gink-0.1.173-reconnecting.png"))
        pg.evaluate("setConnection('online')")
        assert pg.inner_text("#netline") == "Back online"
        assert app.wait(lambda: pg.locator("#netline.on").count() == 0, 5000)
        assert app.errors == []
        app.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_signing_in_tries_again_with_the_same_key(tmp_path):
    page = read("src", "ginkassistant", "services", "web_app", "auth.html")
    logins = []

    def api(route):
        req = route.request
        path = urlparse(req.url).path
        if path in ("/login", "/signup"):
            return route.fulfill(body=page, content_type="text/html")
        if path == "/auth/login":
            logins.append(req.headers.get("idempotency-key"))
            if len(logins) == 1:
                return route.abort("internetdisconnected")             # the first try's line drops
            return route.fulfill(json={"token": "x.eyJuYW1lIjoiQW1hIn0.y", "email": "ama@example.org", "name": "Ama"})
        if path == "/app":
            return route.fulfill(body="<html><body>app</body></html>", content_type="text/html")
        return route.fulfill(json={})
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        ctx = br.new_context()
        ctx.route("https://gink.test/**", api)
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("https://gink.test/login")
        pg.fill("#li-email", "ama@example.org")
        pg.fill("#li-pass", "rainy-season-2026")
        pg.click("#v-login button[type=submit]")
        pg.wait_for_url("https://gink.test/app", timeout=15000)
        assert len(logins) == 2 and logins[0] and logins[0] == logins[1]       # once, however often it was sent
        assert pg.evaluate("localStorage.getItem('gink_token')").startswith("x.")
        assert errors == []
        br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_the_page_opens_without_internet(tmp_path):
    with _browser()() as p:
        app = App173(p, tmp_path)
        pg = app.pg
        ready = pg.evaluate("""() => navigator.serviceWorker.register('/app/sw.js', {scope: '/app'})
                                 .then(() => navigator.serviceWorker.ready).then(() => true, () => false)""")
        if not ready:
            pytest.skip("service workers aren't allowed here")
        pg.reload()                                                     # through the offline copy once: it's kept
        pg.wait_for_function("() => window.ginkStarted === true", timeout=15000)
        has = pg.evaluate("caches.open('gink-app-page').then(c => c.match('/app')).then(r => !!r)")
        if not has:
            pytest.skip("this browser's service worker can't reach the simulated server")
        app.go_offline(True)
        pg.reload()
        pg.wait_for_function("() => window.ginkStarted === true", timeout=15000)   # Gink opened -- with no internet
        assert pg.locator("#composer").count() == 1
        app.go_offline(False)
        app.br.close()
