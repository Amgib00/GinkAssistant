"""Each chat's own memory, and answers that stay in their own chat (0.1.166).

The owner's recording: a question about a camera, asked in one chat while another chat's portfolio page was still
being written, got the portfolio page as its answer -- answers were saved to whichever chat was open at the end. Now
an answer belongs to the chat it was asked in, and each chat in the sidebar has its own memory (what it's about, what
was decided, what was made, what's still to do), used only in that chat, shown in its menu (Chat memory) to read,
forget or turn off, and synced with it. The AI is simulated."""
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
import pytest

from ginkassistant.services import chat_memory as cm
from test_automatic_tools import brain_on, piece, sse
from test_sync_attach_memory_briefing import _Hist

ROOT = os.path.join(os.path.dirname(__file__), "..")
PORTFOLIO = [("user", "Make me a portfolio page for Kofi, a tailor in Kumasi"), ("assistant", "Here it is (v1)."),
             ("user", "Add a gallery of kente shirts"), ("assistant", "Added the gallery (v2)."),
             ("user", "Use green, not blue"), ("assistant", "Now green (v3).")]
MEMORY = {"summary": "Building Kofi's tailoring portfolio page (Kumasi); version 3 is the latest.",
          "facts": ["Kofi is a tailor in Kumasi", "Gallery of kente shirts added (v2)", "Colours: green, not blue",
                    "Still to do: a contact form"]}


def test_a_chats_memory_is_kept_tidy_and_due_every_few_messages():
    m = cm.normal({"summary": "**Kofi's** page " * 80, "facts": ["`a`", "A", "", "b"] + [f"f{i}" for i in range(30)], "upto": "x"})
    assert "**" not in m["summary"] and len(m["summary"]) <= cm.SUMMARY_MAX and m["upto"] == 0
    assert m["facts"][0] != "a" and len(m["facts"]) == cm.MAX_FACTS == 24 and m["facts"][-1] == "f29"    # newest kept
    assert [cm.due(n, {}) for n in (4, 5, 6, 7)] == [False, False, True, True]
    assert cm.due(11, {"upto": 6, "summary": "x"}) is False and cm.due(12, {"upto": 6, "summary": "x"}) is True
    assert cm.due(40, {"off": True}) is False and cm.has(MEMORY) and not cm.has({"off": True, **MEMORY})
    t = cm.transcript([{"role": r, "content": c} for r, c in PORTFOLIO] + [{"role": "user", "content": "x" * 5000}],
                      "Kofi's portfolio", MEMORY)
    assert t.startswith("Chat: Kofi's portfolio\nCurrent memory:") and "Person: Make me a portfolio" in t
    assert max(len(line) for line in t.splitlines()) < cm.READ_MAX + 200
    new = cm.parse('Sure: {"summary": "Kofi\'s page, v4 with a form.", "facts": ["Contact form added (v4)"]}', MEMORY, upto=8)
    assert new["summary"].startswith("Kofi") and new["upto"] == 8 and new["updated"] > 0 and new["off"] is False
    assert cm.parse("no json here", MEMORY) is None and cm.parse('{"summary": ""}', MEMORY) is None
    assert cm.forget(MEMORY, 1)["facts"] == [MEMORY["facts"][0]] + MEMORY["facts"][2:]
    assert cm.forget(MEMORY, -1)["summary"] == "" and cm.forget(dict(MEMORY, upto=12))["facts"] == []
    assert cm.forget(dict(MEMORY, upto=12))["upto"] == 12                 # forgetting doesn't re-read the old messages
    note = cm.note(MEMORY)
    assert note.startswith("What you remember about THIS chat") and "never bring other chats into it" in note
    assert "- Colours: green, not blue" in note and cm.note({"off": True, **MEMORY}) == "" and cm.note({}) == ""


def test_the_history_keeps_and_syncs_each_chats_memory(tmp_path):
    h = _Hist(tmp_path / "a.db")
    for role, text in PORTFOLIO:
        h.save_message("kofi", role, text)
    assert h.get_chat_memory("kofi") == cm.empty() and h.count_messages("kofi") == 6
    h.set_chat_memory("kofi", dict(MEMORY, upto=6))
    assert h.get_chat_memory("kofi")["facts"] == MEMORY["facts"]
    doc = [d for d in h.changes_since(0) if d["id"] == "kofi"][0]
    assert doc["payload"]["memory"]["summary"] == MEMORY["summary"]
    other = _Hist(tmp_path / "b.db")                                        # another device gets it with the chat
    other.apply_remote([doc])
    assert other.get_chat_memory("kofi")["facts"] == MEMORY["facts"] and other.count_messages("kofi") == 6
    h.clear_history("kofi")                                                 # a deleted chat's memory goes with it
    assert h.get_chat_memory("kofi") == cm.empty()
    tmp = h.new_session_id(temporary=True)
    h.set_chat_memory(tmp, MEMORY)
    assert h.get_chat_memory(tmp) == cm.empty()                             # a temporary chat has none


def test_an_answer_stays_in_the_chat_it_was_asked_in(tmp_path):
    """The portfolio is still being written when the person opens another chat and asks about their camera."""
    brain, sent = brain_on(tmp_path, [("sse", sse(piece("Here's the updated portfolio "), piece("page (v4)."), "[DONE]"))])
    for role, text in PORTFOLIO:
        brain.history.save_message("s", role, text)

    async def on_token(t):
        brain.session_id = "camera"                       # they moved to another chat while it was being written
    reply = asyncio.run(brain.ask("continue", on_token=on_token))
    assert reply == "Here's the updated portfolio page (v4)."
    assert brain.history.get_history("s")[-1] == {"role": "assistant", "content": reply}
    assert brain.history.get_history("camera") == []                      # nothing landed in the other chat
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    start = main.index("    async def answer(message: str")
    answer = main[start:start + re.search(r"\n    (async def|def|class) ", main[start + 10:]).start() + 10]
    assert "view = _ChatView(sid)" in answer and "web_chat." not in answer
    assert 'save_message(current_session["id"]' not in answer and answer.count("brain.history.save_message(sid,") >= 5
    assert "if current_session.get(\"id\") == self.sid:" in main
    assert "asked_in = current_session[\"id\"]" in main and "maybe_auto_title(current_session" not in main
    start = main.index("    async def update_chat_memory(session_id: str):")              # like Gink's other memory:
    upd = main[start:main.index("    async def send_query(", start)]                      # never in a healthcare workspace
    assert "if await in_healthcare_workspace():" in upd and "is_temporary(session_id)" in upd


def test_the_chats_memory_goes_with_its_questions_and_is_updated_by_itself(tmp_path):
    brain, sent = brain_on(tmp_path, [
        ("sse", sse(piece("Added a contact form (v4)."), "[DONE]")),
        (200, {"choices": [{"message": {"role": "assistant", "content": json.dumps(
            {"summary": "Kofi's tailoring portfolio page; v4 adds a contact form.",
             "facts": MEMORY["facts"][:3] + ["Contact form added (v4)"]})}}]})])
    for role, text in PORTFOLIO:
        brain.history.save_message("s", role, text)
    brain.history.set_chat_memory("s", dict(MEMORY, upto=6))
    brain.last_turn = None
    asyncio.run(brain.ask("continue"))
    first = sent[0]["body"]["messages"]
    assert first[0]["role"] == "system" and first[1]["role"] == "system" and first[1]["content"] == cm.note(MEMORY)
    turn = sent[0]["headers"].get("x-gink-turn")
    assert asyncio.run(brain.update_chat_memory("s", "Kofi's portfolio")) is False       # 8 messages: not due yet
    for role, text in (("user", "Add prices"), ("assistant", "Added prices."), ("user", "Thanks"), ("assistant", "Welcome.")):
        brain.history.save_message("s", role, text)
    assert asyncio.run(brain.update_chat_memory("s", "Kofi's portfolio", turn)) is True
    ask = sent[1]
    assert ask["body"]["messages"][0]["content"] == cm.SYSTEM and ask["headers"].get("x-gink-turn") == turn
    assert "Person: Add prices" in ask["body"]["messages"][1]["content"] and "Make me a portfolio" not in ask["body"]["messages"][1]["content"]
    mem = brain.history.get_chat_memory("s")
    assert mem["upto"] == 12 and mem["facts"][-1] == "Contact form added (v4)"
    # off for this chat: nothing kept, nothing sent
    brain.history.set_chat_memory("s", {"off": True})
    assert asyncio.run(brain.update_chat_memory("s", "x")) is False and cm.note(brain.history.get_chat_memory("s")) == ""


# ---------------------------------------------------------------- Gink's server (the web app, developers)
@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "s.db"))
    monkeypatch.setenv("GROQ_API_KEY", "g")
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    asked = []

    async def ask(system, transcript):
        asked.append(transcript)
        return json.dumps({"summary": "Kofi's portfolio page, v3 in green.", "facts": ["Colours: green, not blue"]})
    monkeypatch.setattr(b, "_chatmem_ask", ask)
    b._chatmem_calls.clear()
    b._upsert_user("ama@example.org", "Ama", None, "password")
    token = b._token_response("ama@example.org", "Ama")["token"]
    yield b, TestClient(b.app), {"Authorization": f"Bearer {token}"}, asked


def test_the_web_apps_chats_get_their_memory_from_the_server(server, monkeypatch):
    b, c, h, asked = server
    msgs = [{"role": r, "content": t} for r, t in PORTFOLIO]
    r = c.post("/memory/chat", headers=h, json={"title": "Kofi's portfolio", "memory": {}, "messages": msgs, "count": 6})
    mem = r.json()["memory"]
    assert mem["summary"].startswith("Kofi's portfolio") and mem["upto"] == 6 and asked[-1].startswith("Chat: Kofi's portfolio")
    assert c.post("/memory/chat", headers=h, json={"memory": {"off": True}, "messages": msgs}).json()["note"] == \
        "Chat memory is off for this chat."
    monkeypatch.setattr(b, "_org_rules", lambda e: {"healthcare": True})
    got = c.post("/memory/chat", headers=h, json={"messages": msgs}).json()
    assert got["memory"]["facts"] == [] and "healthcare workspace" in got["note"]
    assert c.post("/memory/chat", json={"messages": msgs}).status_code == 401
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    assert "cm = chatMemoryNote(s.memory)" in bridge and "chatMemoryUpdate(s);" in bridge
    assert "memory: s.deleted ? undefined : s.memory" in bridge and "chat_memory_open: function (id)" in bridge
    docker = open(os.path.join(ROOT, "deploy", "Dockerfile"), encoding="utf-8").read()
    assert "COPY src/ginkassistant/services/chat_memory.py ./chat_memory.py" in docker


def test_developers_get_a_conversations_memory(server, tmp_path, monkeypatch, capsys):
    b, c, h, asked = server
    key = c.post("/account/api-keys", json={"name": "t"}, headers=h).json()["key"]
    api = {"Authorization": f"Bearer {key}"}
    msgs = [{"role": r, "content": t} for r, t in PORTFOLIO]
    j = c.post("/v1/chat/memory", headers=api, json={"messages": msgs, "title": "Kofi"}).json()
    assert j["object"] == "chat.memory" and j["facts"] == ["Colours: green, not blue"] and j["upto"] == 6
    assert j["system_message"].startswith("What you remember about THIS chat")
    assert c.post("/v1/chat/memory", headers=api, json={}).json()["error"]["code"] == "invalid_request"
    spec = c.get("/v1/openapi.json").json()
    assert spec["paths"]["/chat/memory"]["post"]["operationId"] == "chatMemory" and "ChatMemory" in spec["components"]["schemas"]
    # the Python SDK
    from gink import client as sdk
    client = sdk.Client(api_key=key, base_url="http://testserver/v1", http=c)
    got = client.chat_memory(msgs, title="Kofi")
    assert got.summary.startswith("Kofi") and client.memories.for_chat(msgs, memory={"summary": "x"}).upto == 6
    # the CLI's chat: it sends the whole chat, and its memory is brought up to date every few messages (0.1.170)
    from gink_cli import main as m

    class _C:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, json=None):
            return c.post(url.replace("x/v1", "/v1"), headers=api, json=json)
    monkeypatch.setattr(m, "_client", lambda key_, timeout=120: _C())
    convo = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"message {i}"} for i in range(32)]
    assert m.chat_memory_update("k", "x/v1", convo[:4]) is None                       # too short for a memory yet
    mem = m.chat_memory_update("k", "x/v1", convo)
    assert mem["upto"] == 32 and mem["system_message"].startswith("What you remember")
    assert m.chat_memory_update("k", "x/v1", convo + convo[:3], mem) is mem          # only 3 more: not yet
    sent = m.with_chat_memory([{"role": "system", "content": "Be brief."}] + convo, mem)
    assert [x["role"] for x in sent[:2]] == ["system", "system"] and len(sent) == 2 + len(convo)    # all of it
    assert sent[1]["content"] == mem["system_message"] and sent[-1]["content"] == "message 31"
    assert m.CHAT_WINDOW >= 2000
    main = open(os.path.join(ROOT, "cli", "gink_cli", "main.py"), encoding="utf-8").read()
    assert 'elif cmd == "memory":' in main and 'elif cmd == "forget":' in main


def test_the_js_sdk_asks_for_a_conversations_memory():
    if not shutil.which("node"):
        pytest.skip("node not installed")
    script = ("import { Gink } from " + json.dumps(os.path.join(ROOT, "sdk", "js", "index.js")) + ";\n"
              "const calls = [];\n"
              "const g = new Gink({ apiKey: 'gink_live_x', fetch: async (url, init) => { calls.push([init.method, url.split('/v1')[1], init.body]);"
              " return new Response(JSON.stringify({ object: 'chat.memory', summary: 'S', facts: ['F'], upto: 2, system_message: 'M' }),"
              " { status: 200, headers: { 'content-type': 'application/json' } }); } });\n"
              "const m = await g.chatMemory([{ role: 'user', content: 'hi' }], { title: 'T' });\n"
              "await g.memories.forChat([{ role: 'user', content: 'hi' }], { memory: m });\n"
              "console.log(JSON.stringify([m.system_message, calls]));")
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    said, calls = json.loads(r.stdout)
    assert said == "M" and calls[0][:2] == ["POST", "/chat/memory"] and json.loads(calls[0][2]) == {
        "messages": [{"role": "user", "content": "hi"}], "title": "T"}
    assert json.loads(calls[1][2])["memory"]["summary"] == "S"
    types_ = open(os.path.join(ROOT, "sdk", "js", "index.d.ts"), encoding="utf-8").read()
    assert "export interface ChatMemory" in types_ and "chatMemory(messages" in types_ and "forChat(messages" in types_


# ---------------------------------------------------------------- the chat's menu (Chromium)
def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_chat_memory_in_the_chats_menu_in_a_real_browser(tmp_path):
    from ginkassistant.ui.web_chat_view import _build_page_html
    page_file = tmp_path / "chat.html"
    page_file.write_text(_build_page_html("Hi", "x"), encoding="utf-8")
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        for scheme in ("light", "dark"):
            pg = br.new_page(viewport={"width": 1000, "height": 760}, color_scheme=scheme)
            pg.goto(page_file.as_uri())
            pg.evaluate("""() => { window.__sent = []; window.ginkEmit = (k, v) => window.__sent.push([k, v]);
                setSessions([{id: 'kofi', title: "Kofi's portfolio", current: true, when: Date.now()},
                             {id: 'cam', title: 'Camera check', when: Date.now()}]); }""")
            pg.hover(".recent[data-id=kofi]")
            pg.click(".recent[data-id=kofi] .more")
            pg.click("#row-menu button[data-row=memory]")
            assert pg.evaluate("window.__sent") == [["chat_memory_open", "kofi"]]
            pg.evaluate("([m]) => showChatMemory('kofi', m)", [MEMORY])
            assert pg.is_visible("#modal-back.open .cm-modal")
            items = pg.locator(".cm-list li")
            assert items.count() == 5 and items.nth(0).inner_text().startswith("Building Kofi")
            assert "Kofi’s portfolio" in pg.inner_text(".cm-sub") or "Kofi's portfolio" in pg.inner_text(".cm-sub")
            pg.wait_for_timeout(450)                                                 # after the sheet's fade-in
            pg.screenshot(path=str(tmp_path / f"chat-memory-{scheme}.png"))
            pg.click(".cm-list li >> nth=2 >> .cm-x")                        # forget "Gallery of kente shirts"
            assert pg.evaluate("window.__sent")[-1] == ["chat_memory_forget", {"id": "kofi", "index": 1}]
            assert pg.locator(".cm-list li").count() == 4
            pg.uncheck("#cm-on")
            assert pg.evaluate("window.__sent")[-1] == ["chat_memory_off", {"id": "kofi", "off": True}]
            assert pg.locator(".cm-list li").count() == 0 and "Off for this chat" in pg.inner_text(".cm-empty")
            pg.evaluate("([m]) => setChatMemory('cam', m)", [MEMORY])               # another chat's update: not here
            assert pg.locator(".cm-list li").count() == 0
            pg.click("#cm-done")
            assert not pg.is_visible("#modal-back.open")
            pg.close()
        br.close()
