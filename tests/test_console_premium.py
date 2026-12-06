"""The developer console (0.1.172): answers rendered by Gink's own formatter (never raw ** or ```), a copy button on
every answer and code block, each step shown as it happens (playground and agents), Run code for agents when the
server's sandbox is on, and two new pages -- Research (records with their licences) and Audio (speech in Gink's
voices, recordings heard with times). Checked in a real browser where Chromium is installed."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
PAGE = os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "console.html")


def read():
    return open(PAGE, encoding="utf-8").read()


def test_the_console_has_what_was_missing():
    page = read()
    for must in ('data-v="research"', 'data-view="research"', 'data-v="audio"', 'data-view="audio"', '"/dev/research"',
                 '"/dev/sources"', '"/dev/code/runtimes"', 'id="ag-code"', 'tools.push("code")', "function renderInto(",
                 'api("/render"', "function copyBtn(", "function quickMd(", "j.gink_steps", "window.copyCodeBlock",
                 'class="timeline"', '"/files/make"', '"/attachments/read"', "pg-export", 'st.tool === "plan"',
                 'st.tool === "check"', '"/genie#" + it.environment', "stream: true"):
        assert must in page, must
    assert 'white-space:pre-wrap"></div>' not in page                    # the agent's answer isn't raw text any more


@pytest.fixture
def srv(tmp_path, monkeypatch):
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "g.db")); monkeypatch.setenv("GROQ_API_KEY", "g")
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    b._link_use.clear()
    c = TestClient(b.app)
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    yield b, c, {"Authorization": "Bearer " + b._token_response("ib@example.com", "Ibrahim")["token"]}
    b._link_use.clear()


def test_the_console_s_own_routes(srv, monkeypatch):
    b, c, h = srv
    assert c.get("/dev/sources").status_code == 401 and c.get("/dev/code/runtimes").status_code == 401
    reg = c.get("/dev/sources", headers=h).json()
    assert {s["id"] for s in reg["data"]} >= {"openalex", "arxiv", "gutenberg", "github", "openverse", "worldbank"}
    rt = c.get("/dev/code/runtimes", headers=h).json()
    assert rt["object"] == "code_runtimes" and "enabled" in rt and "self_check" in rt
    ks = b._sources_mod()

    async def find(text, kinds, n=5, client=None):
        return [{"source": "openalex", "kind": "paper", "title": "Rain gardens in cities", "url": "https://doi.org/10.1/r",
                 "authors": ["Amina Yusuf"], "date": "2025-01-01", "summary": "", "ids": {}, "license": {"name": "CC BY 4.0", "url": ""},
                 "relations": {}, "retrieved": "2026-12-04T00:00:00Z"}]
    monkeypatch.setattr(ks, "find", find)
    r = c.post("/dev/research", headers=h, json={"query": "rain gardens", "kinds": ["papers"]})
    assert r.status_code == 200 and r.json()["data"][0]["title"] == "Rain gardens in cities"
    assert c.post("/dev/research", headers=h, json={}).status_code == 400
    assert c.post("/dev/research", json={"query": "x"}).status_code == 401


ANSWER = "**Bold** start.\n\n- one\n- two\n\n```python\nprint('hi')\n```"


def test_the_console_in_a_browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("no Playwright here")
    from ginkassistant.services import knowledge_sources as ks
    from ginkassistant.services import markdown_render
    page_html = read()
    sent = {"interactions": [], "research": [], "make": []}

    def api(route):
        url, method = route.request.url, route.request.method
        if url.endswith("/developers"):
            return route.fulfill(status=200, headers={"content-type": "text/html"}, body=page_html)
        if "/app/lock.js" in url:
            return route.fulfill(status=200, headers={"content-type": "application/javascript"}, body="")
        if url.endswith("/dev/overview"):
            return route.fulfill(json={"today": {"requests": 1, "errors": 0, "avg_ms": 1, "tokens": 1}, "last7": {"requests": 1, "errors": 0, "avg_ms": 1, "tokens": 1},
                                       "active_keys": 1, "plan": "pro", "daily_limit": 500, "per_minute": 60, "base_url": "https://gink.test/v1"})
        if "/dev/metrics" in url:
            return route.fulfill(json={"days": [{"day": "2026-12-04", "requests": 1, "errors": 0, "avg_ms": 1, "p95_ms": 1, "tokens": 1}],
                                       "models": [], "statuses": {}})
        if url.endswith("/ai/openai/v1/models"):
            return route.fulfill(json={"data": [{"id": "gink-crystal"}]})
        if url.endswith("/ai/openai/v1/chat/completions"):
            ev = [{"choices": [], "gink_steps": ["Looked in OpenAlex: 2 papers"]}, {"choices": [{"delta": {"content": ANSWER}}]}]
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                 body="".join("data: " + json.dumps(e) + "\n\n" for e in ev) + "data: [DONE]\n\n")
        if url.endswith("/render"):
            md = json.loads(route.request.post_data or "{}").get("markdown", "")
            return route.fulfill(json={"html": markdown_render.render_markdown_body(md)})
        if url.endswith("/dev/code/runtimes"):
            return route.fulfill(json={"enabled": True, "languages": [{"id": "python", "name": "Python"}], "self_check": "passed"})
        if url.endswith("/dev/interactions") and method == "POST":
            sent["interactions"].append(json.loads(route.request.post_data))
            body = "event: step\ndata: " + json.dumps({"tool": "research_sources", "query": "rain", "result": "[1] Rain gardens"}) + "\n\n"
            body += "event: step\ndata: " + json.dumps({"tool": "run_code", "query": "python", "result": "42"}) + "\n\n"
            body += "event: done\ndata: " + json.dumps({"status": "completed", "environment": "gp_1", "files_changed": [],
                                                       "output_text": "**Done**: 42."}) + "\n\n"
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"}, body=body)
        if url.endswith("/dev/sources"):
            return route.fulfill(json=ks.register())
        if url.endswith("/dev/research"):
            sent["research"].append(json.loads(route.request.post_data))
            return route.fulfill(json={"object": "list", "kinds": ["papers"], "steps": ["Looked in OpenAlex: 1 paper"], "data": [
                {"source": "openalex", "kind": "paper", "title": "Rain gardens in cities", "url": "https://doi.org/10.1/r",
                 "authors": ["Amina Yusuf"], "date": "2025-01-01", "summary": "They soak up storm water.",
                 "license": {"name": "CC BY 4.0", "url": ""}, "relations": {"cited_by": 9}}]})
        if url.endswith("/files/make"):
            sent["make"].append(json.loads(route.request.post_data))
            return route.fulfill(json={"name": "Welcome.mp3", "mime": "audio/mpeg", "size": 3, "data": "SUQz"})
        return route.fulfill(json={"data": []})

    with sync_playwright() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        ctx = br.new_context(viewport={"width": 1280, "height": 900})
        ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin="https://gink.test")
        ctx.route("https://gink.test/**", api)
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("https://gink.test/developers")
        pg.evaluate("localStorage.setItem('gink_token', 'tok')")
        pg.goto("https://gink.test/developers#playground")
        pg.reload()
        pg.wait_for_selector("#pg-model option", state="attached")
        # the playground: steps, then a formatted answer -- never raw ** or ``` -- with copy buttons
        pg.fill("#pg-input", "rain gardens?")
        pg.click("#pg-send")
        pg.wait_for_selector("#pg-thread .msg.a .meta .acts")
        msg = pg.locator("#pg-thread .msg.a")
        assert msg.locator(".steps .chip").inner_text() == "Looked in OpenAlex: 2 papers"
        assert msg.locator(".md strong").first.inner_text() == "Bold" and "**" not in msg.locator(".md").inner_text()
        assert "```" not in msg.locator(".md").inner_text() and msg.locator(".md .code-block").count() == 1
        msg.locator(".acts button").first.click()
        pg.wait_for_timeout(200)
        assert pg.evaluate("navigator.clipboard.readText()") == ANSWER
        assert pg.locator("#toast.on").count() == 1
        # agents: Run code is on here and goes with the run; each step with its mark; the answer formatted, with copy
        pg.evaluate("location.hash = 'agents'")
        pg.wait_for_function("() => !document.getElementById('ag-code').disabled")
        pg.fill("#ag-input", "Find rain garden studies and work out the average")
        pg.click("#ag-run")
        pg.wait_for_selector("#ag-out strong")
        assert "code" in sent["interactions"][0]["tools"] and "web_search" in sent["interactions"][0]["tools"]
        texts = pg.locator("#ag-steps li .t").all_inner_texts()
        assert texts == ["Looked in research sources “rain”", "Ran Python"]
        assert pg.locator("#ag-steps li .ic svg").count() == 2 and pg.locator("#ag-out-acts button").count() == 1
        # research: records with their licences; the register of sources
        pg.evaluate("location.hash = 'research'")
        pg.wait_for_selector("#rs-reg tr", state="attached")
        pg.fill("#rs-q", "rain gardens")
        pg.locator("#rs-kinds button[data-k=papers]").click()
        pg.click("#rs-go")
        pg.wait_for_selector("#rs-out .rec")
        assert sent["research"][0] == {"query": "rain gardens", "kinds": ["papers"]}
        assert pg.locator("#rs-out .rec .lic").inner_text() == "CC BY 4.0" and "open" in pg.locator("#rs-out .rec .lic").get_attribute("class")
        assert pg.locator("#rs-reg tr").count() == len(ks.SOURCES)
        # audio: speech in Gink's voice, as a file to play and download
        pg.evaluate("location.hash = 'audio'")
        pg.wait_for_selector("#au-voice option", state="attached")
        pg.fill("#au-text", "Welcome!")
        pg.select_option("#au-format", "ogg")
        pg.click("#au-make")
        pg.wait_for_selector("#au-out audio")
        assert sent["make"][0]["format"] == "ogg" and sent["make"][0]["content"] == "Welcome!" and sent["make"][0]["voice"]
        assert pg.locator("#au-out a[download]").get_attribute("download") == "Welcome.mp3"
        # the docs' code blocks have copy buttons too
        pg.evaluate("location.hash = 'docs'")
        pg.wait_for_timeout(200)
        assert pg.locator("section[data-view=docs] pre .copy-code").count() >= 2
        assert errors == []
        br.close()


def test_the_console_offers_gink_s_own_voices():
    import re
    from ginkassistant.services import backend_server as b
    voices = re.findall(r'\["([^"]+)", "[^"]+ \\u2014 [^"]+"\]', read())
    assert voices and set(voices) == set(b.TTS_PERSONAS)
