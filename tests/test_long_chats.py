"""Long chats are read whole (0.1.170). Before, the apps and the web app sent only a chat's last 24 messages, and when
those didn't fit the model its oldest turns were left out -- a budget given in the first message was gone ("This chat
has grown too long for Gink's AI to read in one go"). Now the whole chat goes, its older part is FOLDED instead of
left out (the person's words and what matters for the newest message word for word, every other message by its
start), a too-long newest message gives its parts that matter, and files attached in a chat stay with it."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import pytest

from ginkassistant.services import chat_reader as cr
from ginkassistant.services import context_fit as cf

TOPICS = ["the hotel in Alfama", "the metro card", "a day in Sintra", "a fado show", "museums", "Belém pastries",
          "the airport transfer", "a rain plan", "souvenirs", "restaurants without meat", "tram 28", "LX Factory"]
SYSTEM = {"role": "system", "content": "You are Gink, a warm assistant. " * 200}


def trip_chat(turns=60, last="Remind me: what was our total budget, and on which day do we arrive?"):
    chat = [SYSTEM,
            {"role": "user", "content": "Plan a 5-day trip to Lisbon for 2 people. Our budget is 1,850 euros in total and "
                                        "we arrive on 3 March. We don't eat meat."},
            {"role": "assistant", "content": "Here's a first plan for your 5 days in Lisbon:\n" + "Day plan details. " * 120}]
    for i in range(turns):
        t = TOPICS[i % len(TOPICS)]
        chat.append({"role": "user", "content": f"What about {t}? Tell me more about {t} please."})
        chat.append({"role": "assistant", "content": f"About {t}: " + ("A long, useful explanation about " + t + ". ") * 40})
    chat.append({"role": "user", "content": last})
    return chat


# ---------------------------------------------------------------- the fold
def test_the_fold_keeps_the_persons_words_and_what_matters_word_for_word():
    items = list(enumerate([m for m in trip_chat(30)[1:-1]], start=1))
    text = cr.fold(items, "what was our total budget and when do we arrive?", 5000, total=63)
    assert text.startswith(cr.FOLD_HEAD) and len(text) <= 5000
    assert "messages #1 to #62 of 63" in text and "never guess one that isn't shown" in text
    assert ("#1 Person: Plan a 5-day trip to Lisbon for 2 people. Our budget is 1,850 euros in total and we arrive on "
            "3 March. We don't eat meat.") in text                                          # word for word
    for n in range(1, 63):                                                                 # every message is there
        assert f"#{n} " in text or any(f"#{a}-#{b}:" in text for a in range(1, n + 1) for b in range(n, 63)), n
    # a much bigger chat in a small room: stretches by what they were about -- still every number accounted for
    big = list(enumerate([m for m in trip_chat(400)[1:-1]], start=1))
    small = cr.fold(big, "how much was the budget?", 3500)
    assert len(small) <= 3500 and "1,850 euros" in small and "shortened to fit -- about:" in small
    # quoted words, a message's number, "at the start"
    talk = [{"role": "user", "content": f"note {i}: the colour is {c}"} for i, c in enumerate(
        ["teal", "amber", "violet", "crimson", "ochre", "indigo"] * 20)]
    talk[56]["content"] = "Use the code word “blue kite” for the gate."
    ask = cr.fold(list(enumerate(talk, start=1)), "What was the code word “blue kite” for?", 1600)
    assert "#57 Person: Use the code word “blue kite” for the gate." in ask
    by_number = cr.fold(list(enumerate(talk, start=1)), "What did I say in message 33?", 1600)
    assert "#33 Person: note 32: the colour is violet" in by_number
    first = cr.fold(list(enumerate(talk, start=1)), "what colour did I give at the start?", 1600)
    assert "#1 Person: note 0: the colour is teal" in first and "#2 Person: note 1: the colour is amber" in first


def test_long_messages_give_their_parts_that_matter():
    doc = "\n".join(f"Section {i}: " + ("filler words about nothing in particular. " * 12) for i in range(60))
    doc = doc.replace("Section 41: ", "Section 41: The deposit is 375 dollars, paid by 14 May. ")
    out = cr.passages(doc, "how much is the deposit and when is it due?", 1800)
    assert len(out) <= 1800 + 40 and "The deposit is 375 dollars, paid by 14 May." in out and out.startswith("Section 0:")
    assert "[...]" in out
    # the newest message too long for the model: what they typed stays, with the parts of the file that matter
    msg = '<attached_file name="lease.pdf">\n' + doc + "\n</attached_file>\n\nWhat's the deposit, and the date it's due?"
    short = cr.newest_parts(msg, 3000)
    assert len(short) <= 3300 and short.rstrip().endswith("if you need a part that isn't shown.]")
    assert "What's the deposit, and the date it's due?" in short and "375 dollars, paid by 14 May" in short


def test_a_long_chat_is_folded_to_fit_never_left_out():
    chat = trip_chat(60)
    got = cf.fit(chat, 8000, 1024, level=1)
    assert got is not None and "older turns folded" in got[2]
    msgs, room, _notes = got
    assert cf.estimate(msgs) + room <= 8000 * cf.MARGIN
    assert [m["role"] for m in msgs[:3]] == ["system", "system", "user"]
    fold = msgs[1]["content"]
    assert fold.startswith(cf.FOLD_HEAD) and "1,850 euros" in fold and "3 March" in fold
    assert msgs[-1] == chat[-1] and msgs[-2] == chat[-2]                               # the newest turns, in full
    assert not any(k.startswith("_") for m in msgs for k in m)                          # nothing extra goes to the AI
    # a paid plan's big limit: the model's context window binds -- and the whole chat goes when it fits
    assert cf.window("openai/gpt-oss-120b") == 131072 and cf.window("claude-sonnet-5-5") == cf.CLAUDE_WINDOW
    whole = cf.fit(chat, cf.window("openai/gpt-oss-120b"), 4096, level=1)
    assert whole[0] == chat and whole[1] == 4096
    # level 2: a huge document in the newest message is shortened to what matters (it used to be "too long")
    doc = "\n".join(f"Clause {i}: " + "standard wording of this agreement. " * 20 for i in range(300))
    doc = doc.replace("Clause 211: ", "Clause 211: Pets are allowed with a deposit of 200 pounds. ")
    huge = [SYSTEM, {"role": "user", "content": f'<attached_file name="lease.pdf">\n{doc}\n</attached_file>\n\nAre pets allowed?'}]
    assert cf.fit(huge, 8000, 1024, level=1) is None
    deep = cf.fit(huge, 8000, 1024, level=2)
    assert deep and "the newest message shortened" in deep[2]
    said = deep[0][-1]["content"]
    assert "Are pets allowed?" in said and "deposit of 200 pounds" in said and cf.estimate(deep[0]) + deep[1] <= 7200


def test_a_chats_files_message_is_shortened_like_a_projects():
    from ginkassistant.services import projects
    files = [{"name": "menu.md", "text": "Jollof rice: 4,500 CFA\n" * 900}, {"name": "hours.md", "text": "Open 9 to 21."}]
    note = projects.files_note({"files": files}, "price of jollof", 4000, head=cr.FILES_HEAD, where="this chat")
    assert note.startswith("Files in this chat (the parts that matter most") and "Jollof rice: 4,500 CFA" in note
    full = projects.files_note({"files": files[1:]}, "", 4000, head=cr.FILES_HEAD, where="this chat")
    assert full.startswith("Files in this chat (use them when they help")
    msgs, n = cf._shorten_project_files([{"role": "system", "content": cr.FILES_HEAD + ": " + "x\n" * 9000}], 3000)
    assert n == 1 and "more of this chat's files are left out" in msgs[0]["content"]


# ---------------------------------------------------------------- the server
def test_the_server_folds_a_long_chat_for_the_model(tmp_path, monkeypatch):
    from test_context_fit import server, said, SCOUT
    limits = {"openai/gpt-oss-120b": 8000, "openai/gpt-oss-20b": 8000, "qwen/qwen3.8-27b": 6000,
              "llama-3.3-70b-versatile": 12000, SCOUT: 30000}
    b, c, h, sent = server(monkeypatch, tmp_path, limits, plan="free")
    b._tpm_counts["v"] = True
    r = c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "openai/gpt-oss-120b", "stream": True,
                                                                  "messages": trip_chat(60)})
    assert r.status_code == 200 and said(r).startswith("Added it")
    assert len(sent) == 1 and sent[0]["model"] == "openai/gpt-oss-120b"                 # the model they chose
    text = json.dumps(sent[0]["messages"], ensure_ascii=False)
    assert "Earlier in this chat" in text and "Our budget is 1,850 euros in total and we arrive on 3 March" in text
    assert "_folded" not in text and '"_n"' not in text
    b._groq_models.update(ids=set(), at=0.0)
    b._tpm_counts["v"] = None


def test_claude_gets_a_very_long_chat_folded_to_its_window():
    from ginkassistant.services import backend_server as b
    chat = [SYSTEM] + [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i} " + "words " * 3000}
                       for i in range(400)] + [{"role": "user", "content": "and the last thing?"}]
    body = b._fit_claude({"model": "claude-sonnet-5-5", "max_tokens": 4096, "messages": chat})
    assert cf.estimate(body["messages"]) + int(body.get("max_tokens") or 4096) <= cf.CLAUDE_WINDOW * cf.MARGIN
    assert body["messages"][1]["content"].startswith(cf.FOLD_HEAD) and body["messages"][-1]["content"] == "and the last thing?"
    small = [SYSTEM, {"role": "user", "content": "hi"}]
    assert b._fit_claude({"model": "claude-sonnet-5-5", "messages": small})["messages"] == small
    src = open(os.path.join(ROOT, "src", "ginkassistant", "services", "backend_server.py"), encoding="utf-8").read()
    assert "body = _fit_claude(body, floor)" in src and "limit = min(tpm, cf.window(model))" in src


# ---------------------------------------------------------------- the apps, the agent, the CLI
def test_the_apps_send_and_show_the_whole_chat(tmp_path):
    from test_sync_attach_memory_briefing import _Hist
    from ginkassistant.services.groq_worker import GroqBrain
    h = _Hist(tmp_path / "h.db")
    for i in range(80):
        h.save_message("long", "user" if i % 2 == 0 else "assistant", f"message {i}")
    w = GroqBrain.__new__(GroqBrain)
    w.history, w.session_id = h, "long"
    got = w.get_history()
    assert len(got) == 80 and got[0]["content"] == "message 0"                       # it was the last 24
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    assert "history = brain.history.get_history(session_id, limit=WHOLE_CHAT)" in main   # opening a chat: all of it
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    assert "s.messages.slice(-WHOLE_CHAT)" in bridge and "s.messages.slice(-24).map" not in bridge


def test_files_attached_in_a_chat_stay_with_it_and_reach_later_messages(tmp_path):
    from test_sync_attach_memory_briefing import _Hist
    from ginkassistant.services.attachments import load_bytes
    from ginkassistant.services.groq_worker import GroqBrain
    h = _Hist(tmp_path / "h.db")
    w = GroqBrain.__new__(GroqBrain)
    w.history, w.session_id = h, "c1"
    att = load_bytes("Opening hours: 9 to 21.\nJollof rice: 4,500 CFA".encode(), "menu.txt")
    assert att.raw.startswith(b"Opening hours")
    w.keep_chat_files("c1", [att])
    assert [f["name"] for f in h.chat_files("c1")] == ["menu.txt"] and h.chat_file_raw("c1", "menu.txt") == att.raw
    note = w._chat_files_note("c1", "how much is the jollof?")
    assert note.startswith("Files in this chat") and "Jollof rice: 4,500 CFA" in note
    assert w._chat_files_note("c1", "again", [att]) == ""                              # attached now: already inline
    w.keep_chat_files("tmp-x", [att])
    assert h.chat_files("tmp-x") == []                                                 # a temporary chat keeps none
    h.save_message("c1", "user", "hi")
    h.clear_history("c1")
    assert h.chat_files("c1") == []                                                    # gone with the chat
    src = open(os.path.join(ROOT, "src", "ginkassistant", "services", "groq_worker.py"), encoding="utf-8").read()
    assert "files_note = self._chat_files_note(sid, query, attachments)" in src


def test_the_agent_reads_the_whole_chat_too():
    from ginkassistant.services.actions import agent
    src = open(os.path.join(ROOT, "src", "ginkassistant", "services", "actions", "agent.py"), encoding="utf-8").read()
    assert "chat_reader.fold(older, user_text, AGENT_FOLD_CHARS, total=len(talk))" in src
    assert agent.AGENT_HISTORY == 10 and agent.AGENT_FOLD_CHARS >= 4000


def test_chat_memory_keeps_details_exactly():
    from ginkassistant.services import chat_memory as cm
    assert cm.MAX_FACTS >= 24 and cm.READ_MAX >= 3000
    assert "EXACTLY as it was written" in cm.SYSTEM and "(#12)" in cm.SYSTEM
    t = cm.transcript([{"role": "user", "content": "Budget 1,850 euros"}, {"role": "assistant", "content": "Noted."}],
                      "Lisbon", {}, first=13)
    assert "#13 Person: Budget 1,850 euros" in t and "#14 Gink: Noted." in t


# ---------------------------------------------------------------- the web app (Chromium)
def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_the_web_app_sends_the_whole_chat_and_keeps_its_files(tmp_path):
    import base64 as b64
    html = open(os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "index.html"), encoding="utf-8").read()
    token = "x." + b64.urlsafe_b64encode(json.dumps({"name": "Ibrahim"}).encode()).decode().rstrip("=") + ".y"
    bodies = []

    def api(route):
        url = route.request.url
        if url.rstrip("/").endswith("/app"):
            return route.fulfill(body=html, content_type="text/html")
        if url.endswith("/sync"):
            return route.fulfill(json={"changes": {}, "now": time.time()})
        if url.endswith("/attachments/read"):
            return route.fulfill(json={"name": "menu.pdf", "kind": "text", "text": "Jollof rice: 4,500 CFA. Open 9 to 21.", "note": ""})
        if "/render" in url:
            from ginkassistant.services.markdown_render import render_markdown_body
            data = json.loads(route.request.post_data or "{}")
            if "markdown" in data:
                return route.fulfill(json={"html": render_markdown_body(data["markdown"])})
            return route.fulfill(json={"html": [render_markdown_body(x) for x in data.get("items") or []]})
        if url.endswith("/ai/openai/v1/chat/completions"):
            bodies.append(json.loads(route.request.post_data or "{}"))
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                 body='data: {"choices": [{"delta": {"content": "Noted."}}]}\n\ndata: [DONE]\n\n')
        return route.fulfill(json={})

    def wait(cond, ms=15000):                   # a busy machine (the whole suite at once) is slower
        end = time.time() + ms / 1000
        while time.time() < end:
            if cond():
                return True
            pg.wait_for_timeout(100)
        return False
    long_chat = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"message {i}", "ts": "x"} for i in range(60)]
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        errors = []
        ctx = br.new_context(viewport={"width": 1200, "height": 850})
        ctx.route("http://gink.test/**", api)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://gink.test/app")
        pg.evaluate("""([t, msgs]) => { localStorage.setItem('gink_token', t); localStorage.setItem('gink_email', 'ib@example.org');
            localStorage.setItem('gink_sessions', JSON.stringify({long1: {id: 'long1', title: 'Long', messages: msgs,
                                                                          updated: Date.now() / 1000}})); }""", [token, long_chat])
        pg.goto("http://gink.test/app")
        pg.wait_for_function("() => window.ginkStarted === true", timeout=20000)   # started: it won't open a new chat
        pg.evaluate("ginkEmit('select_session', 'long1')")
        pg.evaluate("ginkEmit('attach_data', {name: 'menu.pdf', data: 'data:application/pdf;base64,JVBERi0='})")
        pg.wait_for_timeout(300)
        pg.evaluate("ginkEmit('send', 'How much is the jollof?')")
        assert wait(lambda: len(bodies) == 1), "the chat was never sent"
        talk = [m for m in bodies[0]["messages"] if m["role"] != "system"]
        assert len(talk) == 61 and talk[0]["content"] == "message 0"                    # all of it, not the last 24
        assert "Jollof rice: 4,500 CFA" in talk[-1]["content"]                         # attached now: in the message
        assert wait(lambda: "Noted." in pg.inner_text("#feed"))
        pg.wait_for_timeout(300)
        pg.evaluate("ginkEmit('send', 'And what time does it open?')")
        assert wait(lambda: len(bodies) == 2)
        system = "\n".join(m["content"] for m in bodies[1]["messages"] if m["role"] == "system" and isinstance(m["content"], str))
        assert "Files in this chat" in system and "Open 9 to 21." in system            # kept with the chat
        kept = pg.evaluate("ginkChatFiles('long1').then(f => f.map(x => [x.name, !!x.data]))")
        assert kept == [["menu.pdf", True]]
        pg.evaluate("ginkEmit('delete_session', 'long1')")
        assert pg.evaluate("ginkChatFiles('long1').then(f => f.length)") == 0           # gone with the chat
        br.close()
    assert not errors, errors
