"""No raw ``` or ** anywhere (0.1.166). The owner's recordings showed a ```markdown guide with a ```python example
inside it that swallowed the rest of the answer into a grey block full of ** and ```, and answers cut off inside a
block ("```html title=...", "```ask {...") shown as raw text. Blocks now nest the way people write them, a cut-off
block shows as code (a question card or a map is mended), the voice, notifications, titles and the terminal get
plain words, and an answer cut off by its length goes on by itself."""
import io
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cli"))
import httpx
import pytest

from ginkassistant.services import md_fences as mf
from ginkassistant.services.markdown_render import render_markdown_body

ROOT = os.path.join(os.path.dirname(__file__), "..")
NESTED = """**Getting started guide**

```markdown
1. Register at the developer site
4. Test with a minimal script:

```python
import gink
print(gink.chat("hello"))
```
```

**Support & community**

- **Docs & guides:** https://docs.example.org
- **Press kit (logo, brand assets, HQ photo)** - from https://example.org/press-kit.

```map
{"title": "Kumasi office", "places": [{"name": "Office", "lat": 6.69, "lon": -1.62}]}
```"""
CUT_ASK = ('Anything else?\n\n```ask\n{\n"questions": [\n{\n"q": "What would you like to add next?",\n"options": [\n'
           '"Contact form (name, email, message)",\n"Portfolio gallery (image showcase)",\n"')
CUT_PAGE = 'Here\'s the page.\n\n```html title="Personal Portfolio"\n<!DOCTYPE html>\n<html lang="en">\na { color: var(--accent); text'


def _words(html: str) -> str:
    """What a person reads: the HTML without code, attributes or the hidden Markdown source."""
    html = re.sub(r'<pre class="md-block-src".*?</pre>', "", html, flags=re.S)
    html = re.sub(r"<pre.*?</pre>|<code.*?</code>", "", html, flags=re.S)
    return re.sub(r"<[^>]+>", " ", html)


def test_a_guide_with_an_example_inside_shows_formatted_and_the_rest_stays_text():
    parts = mf.split_fences(NESTED)
    assert [k for k, _ in parts] == ["text", "fence", "text", "fence"]
    assert parts[1][1]["lang"] == "markdown" and "```python" in parts[1][1]["code"] and parts[1][1]["closed"]
    html = render_markdown_body(NESTED)
    seen = _words(html)
    assert "```" not in seen and "**" not in seen
    assert '<div class="md-block"' in html and 'data-lang="python"' in html and 'data-lang="map"' in html
    assert "<strong>Support &amp; community</strong>" in html and "<strong>Press kit (logo, brand assets, HQ photo)</strong>" in html
    md = re.search(r'<div class="md-block" data-md="([^"]*)"', html).group(1)
    assert "```python" in md.replace("&#x27;", "'")                # Copy gives the Markdown itself (a README to paste)
    assert 'data-md-act="source"' in html and "onclick" not in html.split('<div class="md-block"')[1].split("</div>")[0]


def test_answers_cut_off_inside_a_block_never_show_raw():
    html = render_markdown_body(CUT_ASK)
    assert "```" not in _words(html)
    card = json.loads(re.sub(r"<[^>]+>", "", re.search(r"<code>(.*?)</code>", html, re.S).group(1)).replace("&quot;", '"'))
    assert card == {"questions": [{"q": "What would you like to add next?",
                                   "options": ["Contact form (name, email, message)", "Portfolio gallery (image showcase)"]}]}
    page = render_markdown_body(CUT_PAGE)
    assert 'data-title="Personal Portfolio" data-cut="1"' in page and "The answer stopped here" in page
    assert "```" not in _words(page) and "&lt;!DOCTYPE html&gt;" in page
    assert render_markdown_body("Cards:\n\n```ask\n{\"q").strip() == "<p>Cards:</p>"        # nothing usable: nothing shown
    assert render_markdown_body("**Press kit (logo - cut").strip() == "<p>Press kit (logo - cut</p>"   # a lone ** goes
    assert "2**10" in render_markdown_body("`x**2` is code and 2**10 is maths")
    assert "(account)" in render_markdown_body("organization org_01exampleexampleexample00 service tier")
    assert 'data-lang="python"' in render_markdown_body("```\ndef add(a, b):\n    return a + b\n```")      # guessed
    assert 'data-lang="html"' in render_markdown_body("```\n<!doctype html>\n<p>Hi</p>\n```")


def test_cut_off_json_is_mended():
    assert mf.repair_json('{"title": "Accra", "places": [{"name": "Osu", "lat": 5.55, "lon": -0.18}, {"name": "Lab') == \
        {"title": "Accra", "places": [{"name": "Osu", "lat": 5.55, "lon": -0.18}]}
    assert mf.repair_json('{"a": [1, 2, 3') == {"a": [1, 2]}            # a number at the very end may be cut: left out
    assert mf.repair_json('{"a": [1, 2, 3]') == {"a": [1, 2, 3]}
    assert mf.repair_json('{"a": tru') is None or mf.repair_json('{"a": tru') == {}
    assert mf.repair_json('{"q": "x", "options": ["A", "B"]}') == {"q": "x", "options": ["A", "B"]}
    assert mf.repair_json("") is None and mf.repair_json("not json") is None


def test_plain_words_for_the_voice_notifications_and_titles():
    from ginkassistant.services import voice_bridge as vb
    said = vb._speakable(NESTED)
    assert "```" not in said and "**" not in said and "print(" not in said and "(code shown on screen)" in said
    assert "Support & community" in said and "https://" not in said and "Kumasi office" not in said
    assert mf.one_line("## **Top stories** today\n- **Rain** in Lagos") == "Top stories today Rain in Lagos"
    assert mf.plain("| City | Rain |\n|---|---|\n| Accra | 12 mm |") == "City, Rain\nAccra, 12 mm"
    assert mf.plain("Run it:\n```bash\nnpm test\n```", code="") == "Run it:"
    # a block still arriving is held back from the voice; a finished one is said as a few words
    text = "Here it is:\n```python\nprint('a. b. c. d. e. f. g long sentence here.')\nmore()"
    assert text[mf.open_fence_at(text):].startswith("```python") and mf.open_fence_at("No code.") == -1
    assert mf.code_said("Intro.\n```js\nx()\n```\nAfter.") == "Intro.\n(code shown on screen).\nAfter."
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    chat = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "web_chat_view.py"), encoding="utf-8").read()
    assert "one_line(msg.get(\"content\") or \"\", 61)" in main and "title, body = one_line(title or \"\", 120), plain(" in chat
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    assert 'plainText(text, "(code shown on screen).")' in bridge and 'plainText(raw, "")' in bridge


def test_the_terminal_shows_answers_without_marks():
    from gink_cli.term_md import TermMarkdown, wanted
    t = TermMarkdown(color=False)
    out = "".join(t.feed(piece) for piece in ("# Plan\nUse **Gink** with ", "`gink ask`.\n```bash\nnpm i\n```\n",
                                              "```ask\n{\"questions\": []}\n```\nSee [docs](https://x.org)."))
    out += t.finish()
    assert out == "Plan\nUse Gink with gink ask.\n  bash:\n    npm i\nSee docs (https://x.org)."
    assert "\033[1mGink\033[0m" in TermMarkdown(color=True).feed("Use **Gink**\n")

    class Tty(io.StringIO):
        def isatty(self):
            return True
    assert wanted(Tty()) is True and wanted(io.StringIO()) is False      # piped into a file: Markdown as written


# ---------------------------------------------------------------- an answer cut off by its length goes on
SENT = []


def _sse(*chunks):
    return "".join("data: " + (c if isinstance(c, str) else json.dumps(c)) + "\n\n" for c in chunks)


def _piece(t, fin=None):
    return {"id": "x", "object": "chat.completion.chunk", "model": "openai/gpt-oss-120b",
            "choices": [{"index": 0, "delta": {"content": t}, "finish_reason": fin}]}


def _groq(request):
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": "openai/gpt-oss-120b"}, {"id": "openai/gpt-oss-20b"}]})
    body = json.loads(request.content)
    SENT.append(body)
    first = len([b for b in SENT if b["messages"][-1]["content"] != body["messages"][-1]["content"] or b is body]) == 1
    if not body.get("stream"):
        if body["messages"][-1]["content"].startswith("Your answer above was cut off"):
            return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "Hello world.\n\nDone."},
                                                          "finish_reason": "stop"}]})
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "The plan: Hello"},
                                                      "finish_reason": "length"}]})
    if body["messages"][-1]["content"].startswith("Your answer above was cut off"):
        return httpx.Response(200, text=_sse(_piece("```html\n<p>Hello"), _piece(" world</p>\n</body></html>\n```\n\nDone."),
                                             _piece("", "stop"), "[DONE]"), headers={"content-type": "text/event-stream"})
    assert first
    return httpx.Response(200, text=_sse(_piece("Here's the page.\n\n```html title=\"Portfolio\"\n<!doctype html>\n<html><body>\n"
                                                "<h1>Ama</h1>\n<p>Hello"), _piece("", "length"), "[DONE]"),
                          headers={"content-type": "text/event-stream"})


@pytest.fixture
def ai(tmp_path, monkeypatch):
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "c.db"))
    monkeypatch.setenv("GROQ_API_KEY", "g")
    real = httpx.AsyncClient

    class Mock(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(_groq)
            super().__init__(*a, **k)
    monkeypatch.setattr(httpx, "AsyncClient", Mock)
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    b._groq_models.update(ids=set(), at=0.0)
    monkeypatch.setattr(b, "_plan_status", lambda e: {"plan": "free"})
    SENT.clear()
    yield b, TestClient(b.app), {"Authorization": "Bearer " + b._token_response("ib@example.com", "I")["token"]}
    b._groq_models.update(ids=set(), at=0.0)


def _streamed(r) -> str:
    text = ""
    for line in r.text.splitlines():
        if line.startswith("data: ") and line[6:] != "[DONE]":
            for c in json.loads(line[6:]).get("choices") or []:
                text += (c.get("delta") or {}).get("content") or ""
    return text


def test_an_answer_cut_off_by_its_length_goes_on_by_itself(ai):
    b, c, h = ai
    r = c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "openai/gpt-oss-120b", "stream": True,
                                                                  "messages": [{"role": "user", "content": "make me a page"}]})
    assert _streamed(r) == ('Here\'s the page.\n\n```html title="Portfolio"\n<!doctype html>\n<html><body>\n<h1>Ama</h1>\n'
                            "<p>Hello world</p>\n</body></html>\n```\n\nDone.")
    assert r.text.count("[DONE]") == 1 and r.text.rstrip().endswith("data: [DONE]")
    rest = SENT[-1]
    assert [m["role"] for m in rest["messages"][-2:]] == ["assistant", "user"] and rest["messages"][-2]["content"].endswith("<p>Hello")
    assert "tools" not in rest
    # developers: only when they ask (gink_continue); a whole answer is continued too
    key = b._create_api_key("ib@example.com", "k")["key"]
    api = {"Authorization": f"Bearer {key}"}
    SENT.clear()
    r = c.post("/v1/chat/completions", headers=api, json={"stream": True, "messages": [{"role": "user", "content": "page"}]})
    assert len(SENT) == 1 and _streamed(r).endswith("<p>Hello")
    SENT.clear()
    r = c.post("/v1/chat/completions", headers=api, json={"gink_continue": True, "messages": [{"role": "user", "content": "plan"}]})
    choice = r.json()["choices"][0]
    assert choice["message"]["content"] == "The plan: Hello world.\n\nDone." and choice["finish_reason"] == "stop"


def test_joining_the_rest_leaves_out_repeats():
    from ginkassistant.services.backend_server import _join_continuation as join
    assert join("```python\nx = 1\ny =", "```python\ny = 2\n```") == " 2\n```"
    assert join("The capital of Ghana is Accra, a city on the", "Sure, here's the rest:\na city on the coast.") == " coast."
    assert join("Lists:\n- one\n", "- two\n") == "- two\n"


# ---------------------------------------------------------------- the page (Chromium)
def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_the_page_formats_like_the_server_and_tables_have_no_stripes(tmp_path):
    from ginkassistant.ui.web_chat_view import _build_page_html
    page_file = tmp_path / "chat.html"
    page_file.write_text(_build_page_html("Hi", "x"), encoding="utf-8")
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        pg = br.new_page(viewport={"width": 900, "height": 800})
        pg.goto(page_file.as_uri())
        quick = pg.evaluate("(t) => quickMarkdown(t)", NESTED)
        assert '<div class="md-block md-quick">' in quick and "language-python" in quick and "```" not in _words(quick)
        assert "**" not in _words(quick) and "language-map" not in quick            # maps and cards: once formatted
        assert "```" not in _words(pg.evaluate("(t) => quickMarkdown(t)", CUT_ASK))
        assert pg.evaluate("(t) => plainText(t, '(code)')", NESTED).count("(code)") == 1
        # the server's formatting in the page: Source shows the Markdown, again the formatted view
        pg.evaluate("([h]) => { addAssistantMessage('a1', ''); finalizeMessage('a1', h); }", [render_markdown_body(NESTED)])
        assert pg.is_visible("#a1 .md-block-body") and not pg.is_visible("#a1 .md-block-src")
        pg.click("#a1 .md-block-bar button[data-md-act=source]")
        assert pg.is_visible("#a1 .md-block-src") and "```python" in pg.inner_text("#a1 .md-block-src")
        assert pg.inner_text("#a1 .md-block-bar button[data-md-act=source]") == "Formatted"
        # tables: no background stripes; an edge shadow only where a table goes on past the chat's edge
        narrow = render_markdown_body("| Model | Power |\n|---|---|\n| Chiron | 1,500 hp |\n| Divo | 1,500 hp |")
        wide = render_markdown_body("| " + " | ".join(f"Column {i} with long words" for i in range(14)) + " |\n|" + "---|" * 14 +
                                    "\n| " + " | ".join("value number %d here" % i for i in range(14)) + " |")
        pg.evaluate("([a, b]) => { addAssistantMessage('t1', ''); finalizeMessage('t1', a); addAssistantMessage('t2', ''); finalizeMessage('t2', b); }",
                    [narrow, wide])
        pg.wait_for_timeout(150)
        assert pg.evaluate("() => getComputedStyle(document.querySelector('#t1 .table-wrap')).backgroundImage") == "none"
        assert pg.evaluate("() => document.querySelector('#t1 .table-wrap').className") == "table-wrap"
        assert "more-right" in pg.evaluate("() => document.querySelector('#t2 .table-wrap').className")
        pg.evaluate("() => { var w = document.querySelector('#t2 .table-wrap'); w.scrollLeft = 99999; w.dispatchEvent(new Event('scroll')); }")
        pg.wait_for_timeout(50)
        cls = pg.evaluate("() => document.querySelector('#t2 .table-wrap').className")
        assert "more-left" in cls and "more-right" not in cls
        pg.screenshot(path=str(tmp_path / "formatting.png"), full_page=True)
        br.close()


def test_the_server_image_carries_the_new_module(tmp_path):
    docker = open(os.path.join(ROOT, "deploy", "Dockerfile"), encoding="utf-8").read()
    assert "COPY src/ginkassistant/services/md_fences.py ./md_fences.py" in docker
    for name in ("markdown_render.py", "md_fences.py"):               # side by side, as in the image
        shutil.copy(os.path.join(ROOT, "src", "ginkassistant", "services", name), tmp_path / name)
    r = subprocess.run([sys.executable, "-c", "import markdown_render as m; "
                        "print(m.render_markdown_body('```ask\\n{\"questions\": [{\"q\": \"Add what?\", \"options\": [\"A\", \"B'))"],
                       cwd=str(tmp_path), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert 'data-lang="ask"' in r.stdout


# ---------------------------------------------------------------- code blocks: run it, preview it (0.1.166)
FAKE_PYODIDE = """window.loadPyodide = async function (o) { return { setStdin: function () {}, loadPackagesFromImports: async function () {},
  runPythonAsync: async function (code) { if (code.indexOf('boom') >= 0) throw new Error('NameError: boom'); o.stdout('Hello, Ama');
  o.stdout('Hello, Kofi'); return undefined; } }; };"""


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_code_blocks_run_python_and_javascript_and_preview_html(tmp_path):
    from ginkassistant.ui.web_chat_view import _build_page_html
    from ginkassistant.services import backend_server as b
    page_file = tmp_path / "chat.html"
    html = _build_page_html("Hi", "x")
    assert "var PYODIDE_JS = '" + b.PYODIDE_URL + "pyodide.js'" in html          # the same Python as Genie's runner
    page_file.write_text(html, encoding="utf-8")
    md = ("```python\nnames = ['Ama', 'Kofi']\nfor n in names:\n    print('Hello,', n)\n```\n\n```javascript\n"
          "const total = [2, 3, 5].reduce((a, b) => a + b, 0);\nconsole.log('total', total);\nconsole.log({city: 'Accra'});\n```\n\n"
          "```html\n<button style=\"padding:8px\">Hi</button>\n```\n\n```bash\nnpm test\n```\n\n```js\nthrow new Error('oops')\n```")
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        pg = br.new_page(viewport={"width": 1200, "height": 800})
        pg.route("https://cdn.jsdelivr.net/pyodide/**", lambda r: r.fulfill(status=200, body=FAKE_PYODIDE, content_type="application/javascript"))
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(page_file.as_uri())
        pg.evaluate("([h]) => { window.ginkEmit = function () {}; addAssistantMessage('a1', ''); finalizeMessage('a1', h); }",
                    [render_markdown_body(md)])
        bars = pg.evaluate("Array.prototype.map.call(document.querySelectorAll('#a1 .code-block'), b => Array.prototype.map.call("
                           "b.querySelectorAll('.code-block-bar button'), x => x.getAttribute('data-code')).join(','))")
        assert bars == ["run,save,copy", "run,save,copy", "show,save,copy", "save,copy", "run,save,copy"]   # bash: not run here

        def output():
            frame = [f for f in pg.frames if f != pg.main_frame][-1]
            frame.wait_for_function("document.getElementById('s') && /^(Done|It stopped)/.test(document.getElementById('s').textContent)",
                                    timeout=8000)
            return frame.inner_text("#s"), frame.inner_text("#o")
        pg.click("#a1 .code-block[data-lang=python] button[data-code=run]")
        assert output() == ("Done.", "Hello, Ama\nHello, Kofi\n")
        assert pg.inner_text("#codeview .cvtabs button[data-tab=preview]") == "Output" and pg.is_hidden("#codeview .cvpub")
        pg.click("#a1 .code-block[data-lang=javascript] >> nth=0 >> button[data-code=run]")
        assert output() == ("Done.", 'total 10\n{"city":"Accra"}\n')
        pg.click("#a1 .code-block[data-lang=javascript] >> nth=1 >> button[data-code=run]")    # ```js: javascript too
        status, out = output()
        assert status == "It stopped with an error:" and "oops" in out
        pg.click("#a1 .code-block[data-lang=html] button[data-code=show]")
        frame = [f for f in pg.frames if f != pg.main_frame][-1]
        assert frame.inner_text("button") == "Hi" and pg.inner_text("#codeview .cvtabs button[data-tab=preview]") == "Preview"
        assert not errors, errors
        br.close()
