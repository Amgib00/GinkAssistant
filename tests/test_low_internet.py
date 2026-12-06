"""Gink on low internet (0.1.173): answers that continue after a dropped connection (the server keeps writing; the
device picks up from the last piece; the rest is joined on when the server no longer has it), requests done once
(Idempotency-Key), agents that keep going and carry on after a restart, large files in parts (encrypted on disk),
compressed pages with ETags and the offline copy -- and any file described when it's dropped."""
import asyncio
import io
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cli"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import httpx
import pytest

from test_genie import SCRIPT, SEEN, call                 # the simulated AI for agents (genie_srv: conftest.py)
from test_gink_cloud import cloud                         # noqa: F401,F811 -- the apps -> the real server (a fixture)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
read = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()
SENT = []


def _sse(*chunks):
    return "".join("data: " + (c if isinstance(c, str) else json.dumps(c)) + "\n\n" for c in chunks)


def _piece(t, fin=None):
    return {"id": "x", "object": "chat.completion.chunk", "model": "openai/gpt-oss-120b",
            "choices": [{"index": 0, "delta": {"content": t}, "finish_reason": fin}]}


WORDS = ["Plant ", "the ", "seeds ", "after ", "the ", "first ", "rain, ", "then ", "water ", "them ", "weekly."]


def _groq(request):
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": "openai/gpt-oss-120b"}, {"id": "openai/gpt-oss-20b"}]})
    body = json.loads(request.content)
    SENT.append(body)
    last = str(body["messages"][-1].get("content") or "")
    if last.startswith("Your answer above was cut off because the connection dropped"):
        said = body["messages"][-2]["content"]          # the rest -- starting with words it already said, and a greeting
        rest = "Sure! " + said[-12:] + "then water them weekly."
        if not body.get("stream"):
            return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": rest},
                                                          "finish_reason": "stop"}]})
        return httpx.Response(200, text=_sse(_piece(rest), _piece("", "stop"), "[DONE]"),
                              headers={"content-type": "text/event-stream"})
    if not body.get("stream"):
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "".join(WORDS)},
                                                      "finish_reason": "stop"}]})
    return httpx.Response(200, text=_sse(*[_piece(w) for w in WORDS], _piece("", "stop"), "[DONE]"),
                          headers={"content-type": "text/event-stream"})


@pytest.fixture
def ai(tmp_path, monkeypatch):
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "c.db"))
    monkeypatch.setenv("GROQ_API_KEY", "g")
    real = httpx.AsyncClient

    class Mock(real):
        def __init__(self, *a, **k):
            k.setdefault("transport", httpx.MockTransport(_groq))
            super().__init__(*a, **k)
    monkeypatch.setattr(httpx, "AsyncClient", Mock)
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    b._groq_models.update(ids=set(), at=0.0)
    monkeypatch.setattr(b, "_plan_status", lambda e: {"plan": "free"})
    monkeypatch.setattr(b, "_needs_search", lambda text: False)
    b._LIVE["answers"] = None
    SENT.clear()
    tok = lambda email: {"Authorization": "Bearer " + b._token_response(email, "I")["token"]}
    yield b, TestClient(b.app), tok("ib@example.com"), tok
    b._groq_models.update(ids=set(), at=0.0)
    b._LIVE["answers"] = None


def _events(text: str) -> list:
    return [line[6:] for line in text.splitlines() if line.startswith("data: ")]


def _words(events: list) -> str:
    out = ""
    for e in events:
        if e != "[DONE]":
            for c in json.loads(e).get("choices") or []:
                out += (c.get("delta") or {}).get("content") or ""
    return out


CHAT = "/ai/openai/v1/chat/completions"
ASK = {"model": "openai/gpt-oss-120b", "stream": True, "messages": [{"role": "user", "content": "When do I plant?"}]}


# ---------------------------------------------------------------- answers that continue
def test_an_answer_is_picked_up_from_the_last_piece_that_arrived(ai):
    b, c, h, tok = ai
    r = c.post(CHAT, headers=h, json=dict(ASK, gink_resume="ans_rain_001"))
    assert r.status_code == 200 and r.headers["x-gink-resume"] == "ans_rain_001"
    whole = _events(r.text)
    assert _words(whole) == "".join(WORDS) and whole[-1] == "[DONE]" and "gink_resume" not in SENT[-1]
    # the device had 4 pieces when its connection dropped: the rest, from there -- nothing repeated, nothing missing
    rest = c.get("/ai/resume/ans_rain_001?from=4", headers=h)
    assert rest.status_code == 200 and _events(rest.text) == whole[4:]
    assert _words(whole[:4]) + _words(_events(rest.text)) == "".join(WORDS)
    # the same answer asked for again (its first try's answer never arrived): the same answer, not a second one
    asked = len(SENT)
    again = c.post(CHAT, headers=h, json=dict(ASK, gink_resume="ans_rain_001"))
    assert _events(again.text) == whole and len(SENT) == asked
    # someone else, or an answer the server doesn't have: 404 resume_gone (ask for the rest with gink_resume_from)
    other = c.get("/ai/resume/ans_rain_001?from=0", headers=tok("someone@example.com"))
    assert other.status_code == 404 and other.json()["error"]["code"] == "resume_gone"
    assert c.get("/ai/resume/never_written?from=0", headers=h).status_code == 404
    assert c.get("/ai/resume/ans_rain_001").status_code == 401
    # stopping: the server stops writing it
    assert c.delete("/ai/resume/ans_rain_001", headers=h).json()["stopped"] is True


def test_the_rest_of_an_answer_the_server_no_longer_has_is_joined_on(ai):
    b, c, h, tok = ai
    said = "Plant the seeds after the first rain, "
    r = c.post(CHAT, headers=h, json=dict(ASK, gink_resume="ans_rain_002", gink_resume_from=said))
    rest = _words(_events(r.text))
    assert rest == "then water them weekly." and (said + rest) == "".join(WORDS)     # no "Sure!", no repeated words
    sent = SENT[-1]
    assert sent["messages"][-2] == {"role": "assistant", "content": said}
    assert sent["messages"][-1]["content"].startswith("Your answer above was cut off because the connection dropped")
    assert "gink_resume_from" not in sent and "tools" not in sent
    # a whole (not streamed) answer is joined the same way
    SENT.clear()
    r = c.post(CHAT, headers=h, json={"model": "openai/gpt-oss-120b", "gink_resume_from": said,
                                      "messages": [{"role": "user", "content": "When do I plant?"}]})
    assert r.json()["choices"][0]["message"]["content"] == "then water them weekly."


def test_a_refused_answer_says_why_to_a_device_that_comes_back(ai, monkeypatch):
    b, c, h, tok = ai
    monkeypatch.setattr(b, "_count_call", lambda *a, **k: b._ai_error(429, "You've used today's 20 free messages.", "daily_limit"))
    r = c.post(CHAT, headers=h, json=dict(ASK, gink_resume="ans_limit_01"))
    assert r.status_code == 429
    back = _events(c.get("/ai/resume/ans_limit_01?from=0", headers=h).text)
    assert json.loads(back[0])["error"]["code"] == "daily_limit" and back[-1] == "[DONE]"


def test_developers_resume_their_streams(ai):
    b, c, h, tok = ai
    key = {"Authorization": "Bearer " + b._create_api_key("ib@example.com", "k")["key"]}
    r = c.post("/v1/chat/completions", headers=key, json=dict(ASK, gink_resume="dev_answer_01"))
    whole = _events(r.text)
    rest = c.get("/v1/chat/completions/resume/dev_answer_01?from=2", headers=key)
    assert _events(rest.text) == whole[2:]
    assert c.delete("/v1/chat/completions/resume/dev_answer_01", headers=key).json()["object"] == "chat.completion.resume"
    spec = c.get("/v1/openapi.json").json()["paths"]
    assert {"/chat/completions/resume/{id}", "/interactions/{id}/events", "/uploads", "/uploads/{id}"} <= set(spec)


def test_an_answer_goes_on_while_nobody_listens_and_stops_when_asked():
    """services/resumable.py on its own: the writer goes on when the reader leaves; a reader picks it up; Stop stops."""
    from ginkassistant.services import resumable as rs

    async def go():
        live = rs.LiveAnswers()
        gate = asyncio.Event()

        async def upstream():
            for i in range(6):
                if i == 3:
                    await gate.wait()                       # the AI is still thinking...
                yield f"data: {json.dumps({'n': i})}\n\n".encode()
            yield b"data: [DONE]\n\n"
        a = live.start("ib@example.com", "ans_live_0001")
        live.attach(a, upstream())
        seen = []
        async for ev in a.follow(0, keepalive=0.05):
            seen.append(ev)
            if len(seen) == 2:
                break                                       # ...and the device's connection drops
        gate.set()
        await asyncio.sleep(0.05)
        assert a.done and len(a.events) == 7                # the server finished it anyway
        rest = [ev async for ev in live.get("ib@example.com", "ans_live_0001").follow(2)]
        assert seen + rest == a.events and live.get("other@example.com", "ans_live_0001") is None
        # quiet: keep-alive comments (skipped by every reader); Stop: nothing more is written
        slow = asyncio.Event()

        async def endless():
            yield b"data: {\"n\": 0}\n\n"
            await slow.wait()
            yield b"data: {\"n\": 1}\n\n"
        b2 = live.start("ib@example.com", "ans_live_0002")
        live.attach(b2, endless())
        got = []
        async for ev in b2.follow(0, keepalive=0.05):
            got.append(ev)
            if len(got) == 3:
                break
        assert got[0].startswith("data:") and got[1] == ": keep-alive\n\n"
        b2.cancel()
        await asyncio.sleep(0.05)
        assert b2.done and rs.sse_data(b2.events[-1]) == "[DONE]" and len(b2.events) == 2
        # an account's answers are capped (the oldest makes room), and old ones go
        small = rs.LiveAnswers(per_owner=2, ttl=0)
        for n in range(3):
            x = small.start("a@x.co", f"ans_cap_{n:04d}")
            x.end()
        assert small.get("a@x.co", "ans_cap_0000") is None and len(small) == 0     # ttl 0: finished ones go at once
    asyncio.run(go())


# ---------------------------------------------------------------- requests done once
def test_a_request_sent_again_is_done_once(ai, monkeypatch):
    b, c, h, tok = ai
    calls = []

    async def make(data, email=""):
        calls.append(data.get("title"))
        return {"name": "Notes.md", "mime": "text/markdown", "size": 5, "data": "IyBIaQ=="}, None
    monkeypatch.setattr(b, "_files_make", make)
    first = c.post("/files/make", headers=dict(h, **{"Idempotency-Key": "make-key-0001"}), json={"format": "md", "title": "Notes"})
    again = c.post("/files/make", headers=dict(h, **{"Idempotency-Key": "make-key-0001"}), json={"format": "md", "title": "Notes"})
    assert first.status_code == again.status_code == 200 and first.json() == again.json() and calls == ["Notes"]
    assert again.headers.get("idempotent-replayed") == "true" and "idempotent-replayed" not in first.headers
    # the same key for a different request: refused; someone else's request with the same key: their own answer
    other = c.post("/files/make", headers=dict(h, **{"Idempotency-Key": "make-key-0001"}), json={"format": "md", "title": "Other"})
    assert other.status_code == 422 and other.json()["error"]["code"] == "idempotency_key_reused"
    theirs = c.post("/files/make", headers=dict(tok("amara@example.com"), **{"Idempotency-Key": "make-key-0001"}),
                    json={"format": "md", "title": "Notes"})
    assert theirs.status_code == 200 and calls == ["Notes", "Notes"]
    # no key: done every time (as before)
    c.post("/files/make", headers=h, json={"format": "md", "title": "Notes"})
    assert len(calls) == 3


def test_retries_wait_for_the_first_try_and_errors_are_tried_again(ai, monkeypatch):
    b, c, h, tok = ai
    calls = []

    async def slow(data, email=""):
        calls.append(1)
        await asyncio.sleep(0.3)
        return {"name": "A.md", "mime": "text/markdown", "size": 1, "data": "QQ=="}, None
    monkeypatch.setattr(b, "_files_make", slow)

    async def both():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=b.app), base_url="http://t") as cl:
            hh = dict(h, **{"Idempotency-Key": "slow-key-0001"})
            return await asyncio.gather(cl.post("/files/make", headers=hh, json={"format": "md", "title": "A"}),
                                        cl.post("/files/make", headers=hh, json={"format": "md", "title": "A"}))
    r1, r2 = asyncio.run(both())
    assert r1.json() == r2.json() and calls == [1]          # the retry waited for the first try: done once
    # a failure isn't kept: the retry runs again
    state = {"n": 0}

    async def flaky(data, email=""):
        state["n"] += 1
        if state["n"] == 1:
            return None, (503, "The voice service had a problem.", "upstream")
        return {"name": "B.md", "mime": "text/markdown", "size": 1, "data": "Qg=="}, None
    monkeypatch.setattr(b, "_files_make", flaky)
    hh = dict(h, **{"Idempotency-Key": "flaky-key-001"})
    assert c.post("/files/make", headers=hh, json={"format": "md", "title": "B"}).status_code == 503
    assert c.post("/files/make", headers=hh, json={"format": "md", "title": "B"}).status_code == 200 and state["n"] == 2


def test_compressed_pages_etags_and_the_offline_copy(ai):
    b, c, h, tok = ai
    page = c.get("/app", headers={"Accept-Encoding": "gzip"})
    if page.status_code == 503:
        pytest.skip("the web app isn't built here")
    assert page.headers.get("content-encoding") == "gzip" and page.headers["etag"].startswith('"')
    again = c.get("/app", headers={"If-None-Match": page.headers["etag"]})
    assert again.status_code == 304 and not again.content
    sw = c.get("/app/sw.js")
    assert sw.headers["service-worker-allowed"] == "/app" and "caches.open" in sw.text and 'r.mode !== "navigate"' in sw.text
    for path in ("/login", "/genie", "/developers"):
        first = c.get(path)
        assert first.status_code == 200 and c.get(path, headers={"If-None-Match": first.headers["etag"]}).status_code == 304
    stream = c.post(CHAT, headers=dict(h, **{"Accept-Encoding": "gzip"}), json=ASK)
    assert "content-encoding" not in stream.headers           # live streams are never held back to be compressed


# ---------------------------------------------------------------- uploads in parts
def test_a_large_file_goes_up_in_parts_and_carries_on(ai, monkeypatch):
    b, c, h, tok = ai
    from ginkassistant.services import resumable as rs
    b._UPLOADS["store"] = rs.Uploads(folder=os.path.join(os.path.dirname(b._resumable().__file__), "..", "..", "..", "build",
                                                          "test-uploads"))
    text = ("Cooperative minutes, 4 December.\n" + "We agreed to buy a second grinder. " * 40000).encode()
    up = c.post("/uploads", headers=h, json={"name": "minutes.txt", "size": len(text), "mime": "text/plain"}).json()
    assert up["received"] == 0 and up["complete"] is False and up["id"].startswith("upl_")
    part = 300_000
    assert c.put(f"/uploads/{up['id']}?offset={part}", headers=h, content=text[:10]).status_code == 409   # not the next part
    at = 0
    while at < len(text):
        r = c.put(f"/uploads/{up['id']}?offset={at}", headers=h, content=text[at:at + part])
        if at == part:                                       # a part sent again (its answer was lost): nothing doubled
            assert c.put(f"/uploads/{up['id']}?offset={at}", headers=h, content=text[at:at + part]).json()["received"] == r.json()["received"]
        at = r.json()["received"]
    info = c.get(f"/uploads/{up['id']}", headers=h).json()
    assert info["complete"] and info["received"] == len(text)
    stored = open(b._UPLOADS["store"]._all[up["id"]].path, "rb").read()
    assert b"second grinder" not in stored and len(stored) > len(text)        # encrypted on disk, the key in memory only
    got = c.post("/attachments/read", headers=h, json={"name": "minutes.txt", "upload_id": up["id"]}).json()
    assert got["text"].startswith("Cooperative minutes") and got["kind"] == "text"
    conv = c.post("/files/convert", headers=h, json={"upload_id": up["id"], "to": "md"})
    assert conv.status_code == 200 and conv.json()["name"].endswith(".md")
    # only its owner; deleted when asked
    assert c.get(f"/uploads/{up['id']}", headers=tok("amara@example.com")).status_code == 404
    assert c.delete(f"/uploads/{up['id']}", headers=h).json()["deleted"] is True
    assert c.post("/attachments/read", headers=h, json={"upload_id": up["id"]}).status_code == 404
    too_big = c.post("/uploads", headers=h, json={"name": "film.mov", "size": 2049 * 1024 * 1024})   # 2 GB (0.1.175)
    assert too_big.status_code == 413
    # developers: the same, with an API key
    key = {"Authorization": "Bearer " + b._create_api_key("ib@example.com", "k")["key"]}
    dev = c.post("/v1/uploads", headers=key, json={"name": "notes.txt", "size": 5}).json()
    c.put(f"/v1/uploads/{dev['id']}?offset=0", headers=key, content=b"Hello")
    assert c.post("/v1/files/read", headers=key, json={"upload_id": dev["id"]}).json()["text"] == "Hello"


# ---------------------------------------------------------------- agents
@pytest.fixture
def agents(genie_srv):
    b, c, h = genie_srv
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    return b, c, {"Authorization": "Bearer " + b._create_api_key("ib@example.com", "test")["key"]}


def test_agents_events_pick_up_and_the_same_key_is_the_same_run(agents):
    b, c, k = agents
    SCRIPT[:] = [{"content": "", "tool_calls": [call("calculate", expression="6*7")]}, {"content": "It's 42."}]
    hk = dict(k, **{"Idempotency-Key": "run-key-000001"})
    it = c.post("/v1/interactions", headers=hk, json={"input": "What's 6 times 7?", "tools": ["calculate"]}).json()
    assert it["status"] == "completed"
    again = c.post("/v1/interactions", headers=hk, json={"input": "What's 6 times 7?", "tools": ["calculate"]}).json()
    assert again["id"] == it["id"]                           # the same run, not a second one
    ev = c.get(f"/v1/interactions/{it['id']}/events?after=1", headers=k).text
    kinds = [line[7:] for line in ev.splitlines() if line.startswith("event: ")]
    assert kinds[0] == "status" and kinds[-1] == "done" and kinds.count("step") == len(it["steps"]) - 1


def test_a_run_a_restart_interrupted_carries_on_by_itself(agents):
    b, c, k = agents
    SCRIPT[:] = [{"content": "Background done."}]
    it = c.post("/v1/interactions", headers=k, json={"input": "Write the harvest plan", "background": True}).json()
    for _ in range(100):
        it = c.get(f"/v1/interactions/{it['id']}", headers=k).json()
        if it["status"] != "running":
            break
        time.sleep(0.03)
    # it was cut off by a restart halfway: running, a step saved, its conversation saved
    b._agent_db(lambda con: con.execute("UPDATE agent_interactions SET status='running', steps=?, output_text='' WHERE id=?",
                                        (json.dumps([{"tool": "web_search", "query": "harvest"}]), it["id"])))
    ids = b._agents_after_restart()
    assert ids == [it["id"]]
    SCRIPT[:] = [{"content": "The harvest plan is ready."}]

    async def carry_on():
        await b._agents_carry_on(ids)
        for _ in range(200):
            await asyncio.sleep(0.02)
            if b._agent_public(b._agent_get("ib@example.com", it["id"]))["status"] != "running":
                break
    asyncio.run(carry_on())
    done = c.get(f"/v1/interactions/{it['id']}", headers=k).json()
    assert done["status"] == "completed" and done["output_text"] == "The harvest plan is ready."
    assert [s["tool"] for s in done["steps"]][:2] == ["web_search", "resume"]
    told = [m["content"] for m in SEEN[-1]["messages"] if m["role"] == "user"][-1]
    assert told.startswith("The server you run on restarted")


# ---------------------------------------------------------------- any file
def test_any_file_is_attached_and_described():
    from ginkassistant.services import attachments as att
    import sqlite3
    import tarfile
    import tempfile
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("AndroidManifest.xml", "<manifest package='org.farmers.market'/>")
        z.writestr("classes.dex", b"dex\n035\x00")
    apk = att.load_bytes(buf.getvalue(), "market.apk")
    assert apk.kind == "text" and "an Android app" in apk.text and "org.farmers.market" in apk.text
    assert apk.note.endswith("Android app (a ZIP archive inside)")
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "shop.db")
        con = sqlite3.connect(p)
        con.execute("CREATE TABLE stock (item TEXT, qty INTEGER)")
        con.execute("INSERT INTO stock VALUES ('Millet', 40)")
        con.commit(); con.close()
        db = att.load_bytes(open(p, "rb").read(), "shop.db")
    assert "Table stock (1 row): item, qty" in db.text and "Millet | 40" in db.text
    old = att.load_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64 + "Harvest budget for the cooperative".encode("utf-16-le"),
                         "budget.doc")
    assert "Harvest budget for the cooperative" in old.text and "save it as .docx" in old.text
    tb = io.BytesIO()
    with tarfile.open(fileobj=tb, mode="w:gz") as t:
        data = b"Meeting at 6."
        ti = tarfile.TarInfo("notes/today.txt"); ti.size = len(data); t.addfile(ti, io.BytesIO(data))
    tgz = att.load_bytes(tb.getvalue(), "backup.tar.gz")
    assert "a TAR archive (gzip)" in tgz.text and "notes/today.txt" in tgz.text and "Meeting at 6." in tgz.text
    exe = att.load_bytes(b"MZ\x90\x00" + b"\x00" * 60 + b"This program cannot be run in DOS mode", "setup.exe")
    assert "a Windows program" in exe.text and "cannot be run in DOS mode" in exe.text
    raw = att.load_bytes(os.urandom(64), "scan.xyz")
    assert raw.kind == "text" and raw.text.startswith("[scan.xyz: a XYZ file, 64 B.")
    from PIL import Image
    t = io.BytesIO(); Image.new("RGB", (40, 30), (20, 120, 40)).save(t, "TIFF")
    pic = att.load_bytes(t.getvalue(), "field.tiff")
    assert pic.kind == "image" and pic.data_url.startswith("data:image/jpeg;base64,")


def test_pictures_browsers_cant_show_come_back_as_pictures(ai):
    b, c, h, tok = ai
    import base64
    from PIL import Image
    t = io.BytesIO(); Image.new("RGB", (40, 30), (20, 120, 40)).save(t, "TIFF")
    r = c.post("/attachments/read", headers=h, json={"name": "field.tiff",
                                                     "data": "data:image/tiff;base64," + base64.b64encode(t.getvalue()).decode()})
    assert r.status_code == 200 and r.json()["kind"] == "image" and r.json()["data_url"].startswith("data:image/jpeg")


# ---------------------------------------------------------------- the apps, the CLI and the SDKs
def test_the_apps_send_again_with_the_same_key_and_wait_for_a_waking_server():
    from ginkassistant.services import net
    seen = []

    def handler(request):
        seen.append(request.headers.get("idempotency-key"))
        if len(seen) == 1:
            raise httpx.ConnectError("no route to host")
        if len(seen) == 2:
            return httpx.Response(503, text="<html>Service waking up</html>", headers={"content-type": "text/html"})
        return httpx.Response(200, json={"ok": True})
    net.pause = lambda tries: 0.0

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as cl:
            return await net.send("POST", "http://t/sync", client=cl, json={"push": {}})
    assert asyncio.run(go()).json() == {"ok": True} and len(seen) == 3 and len(set(seen)) == 1 and seen[0]
    # Gink's own 503 ("not set up yet") is an answer, not a waking server
    gink = httpx.Response(503, json={"error": {"code": "not_configured"}})
    assert not net.waking(gink) and net.waking(httpx.Response(502)) and net.waking(httpx.Response(504))


def test_the_apps_pick_an_answer_up_after_the_line_drops(cloud, tmp_path):  # noqa: F811 (the fixture)
    b, seen, tok, to_server = cloud
    b._LIVE["answers"] = None
    from ginkassistant.services import net
    net.pause = lambda tries: 0.0

    class Cut(httpx.AsyncByteStream):
        def __init__(self, inner):
            self.inner = inner

        async def __aiter__(self):
            buf = b""
            async for chunk in self.inner:
                buf += chunk
                if b"\n\n" in buf:
                    yield buf.split(b"\n\n", 1)[0] + b"\n\n"     # the first piece arrives...
                    raise httpx.ReadError("the connection dropped")   # ...then the line drops

    class Flaky(httpx.AsyncBaseTransport):
        def __init__(self, inner):
            self.inner, self.cut = inner, True

        async def handle_async_request(self, request):
            resp = await self.inner.handle_async_request(request)
            if self.cut and request.url.path.endswith("/chat/completions"):
                self.cut = False
                return httpx.Response(resp.status_code, headers=resp.headers, stream=Cut(resp.stream))
            return resp
    from ginkassistant.services.groq_worker import GroqBrain
    from test_sync_attach_memory_briefing import _Hist
    brain = GroqBrain.__new__(GroqBrain)
    brain.history, brain.session_id, brain.active_models = _Hist(tmp_path / "h.db"), "s", []
    brain.preferred_model, brain.memory_provider, brain.city_fn, brain.api_key, brain.client = \
        "llama-3.3-70b-versatile", None, None, "", None
    brain.on_connection = None
    states = []
    brain.on_connection = states.append
    client = httpx.AsyncClient(transport=Flaky(httpx.ASGITransport(app=b.app)), base_url="http://t")   # (the fixture's class)
    assert brain.use_cloud("http://t", tok("ib@x.co"), http_client=client)
    tokens = []

    async def on_token(t):
        tokens.append(t)
    reply = asyncio.run(brain.ask("hi", on_token=on_token))
    assert reply == "Hello!" and tokens == ["Hel", "lo!"] and states == ["reconnecting", "online"]
    chats = [s for s in seen if s["path"].endswith("/chat/completions")]
    assert len(chats) == 1                                    # picked up -- not asked twice


def test_the_cli_and_both_sdks_retry_and_resume():
    from gink import client as sdk
    src = read("cli", "gink", "client.py")
    for must in ("def chat_stream(", "/chat/completions/resume/", "gink_resume_from", "class _Uploads", "Idempotency-Key",
                 "/interactions/{iid}/events", "def events("):
        assert must in src, must
    cli = read("cli", "gink_cli", "main.py")
    assert "def _retry(" in cli and "gink_resume" in cli and "def upload_file(" in cli and "/chat/completions/resume/" in cli
    js = read("sdk", "js", "index.js")
    for must in ("async *chatStream(", "/chat/completions/resume/", "this.uploads = {", "Idempotency-Key", "/events?after=",
                 "gink_resume_from"):
        assert must in js, must
    dts = read("sdk", "js", "index.d.ts")
    assert "chatStream(" in dts and "uploads: {" in dts and "maxRetries?: number" in dts
    import gink                                                # the SDKs move together (0.3.27: these features)
    assert json.loads(read("sdk", "js", "package.json"))["version"] == gink.__version__ >= "0.3.27"
    # the Python SDK, for real: a dropped stream picks up where it stopped
    events = [json.dumps(_piece(w)) for w in WORDS] + ["[DONE]"]
    state = {"posts": 0, "resumes": []}

    def handler(request):
        if request.method == "POST":
            state["posts"] += 1
            body = json.loads(request.content)
            assert body["gink_resume"] and request.headers.get("authorization")

            class Half(httpx.SyncByteStream):
                def __iter__(self):
                    yield _sse(*[json.loads(e) for e in events[:3]]).encode()
                    raise httpx.ReadError("the line dropped")
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Half())
        state["resumes"].append(request.url.params.get("from"))
        return httpx.Response(200, text="".join(f"data: {e}\n\n" for e in events[int(request.url.params["from"]):]),
                              headers={"content-type": "text/event-stream"})
    sdk._pause = lambda tries: 0.0
    cl = sdk.Client(api_key="gink_test", base_url="http://t/v1", http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert "".join(cl.chat_stream("When do I plant?")) == "".join(WORDS)
    assert state == {"posts": 1, "resumes": ["3"]}
