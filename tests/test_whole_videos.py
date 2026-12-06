"""Whole videos from links (0.1.172): a YouTube link is watched from start to end by Google's video model -- what it
shows and what's said, with times -- and the answer is made from all of it. Only the link's address is sent; Settings >
"Watch videos from links" turns it off; each person has a daily allowance. Every request is simulated (no internet)."""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import httpx
import pytest

import test_links_seen_and_read as links
from ginkassistant.services import web_reader as wr

YT = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
GEMINI = []
NOTES = ("SEEN: 0:00 A night market in Lagos, lights on. 2:10 A cook flips suya on a grill; the sign says \"SUYA ₦500\".\n"
         "SAID: 0:05 \"Tonight we eat our way through Lagos.\" 4:30 Puff-puff costs 200 naira a bag.")


def world(request):
    if request.url.host == "generativelanguage.googleapis.com":
        body = json.loads(request.content)
        GEMINI.append(body)
        return httpx.Response(200, json={"id": "i1", "steps": [
            {"type": "thought", "content": [{"type": "text", "text": "thinking..."}]},
            {"type": "model_output", "content": [{"type": "text", "text": NOTES}]}]})
    return links.world(request)


@pytest.fixture
def net(monkeypatch):
    links.HITS.clear(); links.LOOKS.clear(); links.CHATS.clear(); GEMINI.clear()
    wr._CACHE.clear(); wr._PICTURES.clear()
    real = httpx.AsyncClient

    class Mock(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(world)
            super().__init__(*a, **k)
    monkeypatch.setattr(httpx, "AsyncClient", Mock)
    monkeypatch.setattr(wr, "_resolve", lambda host: ["93.184.216.34"])
    yield
    wr._CACHE.clear(); wr._PICTURES.clear()


def run(coro):
    return asyncio.run(coro)


def test_the_notes_split_into_what_it_shows_and_what_is_said():
    assert wr.split_watched(NOTES)[0].startswith("0:00 A night market") and wr.split_watched(NOTES)[1].startswith("0:05")
    assert wr.split_watched("**SEEN:** a cat\n**SAID:** meow") == ("a cat", "meow")
    assert wr.split_watched("just a description") == ("just a description", "")
    assert wr.split_watched("") == ("", "")


def test_a_youtube_link_is_watched_whole(net):
    asked = []

    async def watch_url(address, what, seconds):
        asked.append((address, what, seconds))
        return NOTES
    info = run(wr.fetch_link("https://youtu.be/dQw4w9WgXcQ?t=3", keys={"youtube": "K"}, watch_url=watch_url))
    assert asked == [(YT, "a YouTube video", 750.0)]                       # its own address, its length from the API
    assert info["whole"] is True and "SUYA" in info["watched"] and info["heard"].startswith("0:05")
    assert "preview" not in str(info.get("note") or "")
    card = wr.card(info)
    assert card["whole"] is True and card["watched"] is True and card["heard"] is True
    note = wr.context_note([info], "4 December 2026")
    assert "Gink watched the whole video, with times" in note and "Gink listened to all of it, with times" in note
    # other links never go to the video model; a failed watch keeps what the page gave
    run(wr.fetch_link(links.REEL, watch_url=watch_url))
    assert len(asked) == 1

    async def nothing(address, what, seconds):
        return ""
    wr._CACHE.clear()
    info = run(wr.fetch_link(YT, keys={"youtube": "K"}, watch_url=nothing))
    assert "whole" not in info and info["title"] == "Lagos street food tour"


@pytest.fixture
def srv(tmp_path, monkeypatch, net):
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "g.db")); monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("GEMINI_API_KEY", "gem")
    for k in ("META_OEMBED_TOKEN", "YOUTUBE_API_KEY", "META_GRAPH_VERSION", "GINK_VIDEO_DAILY_PRO", "GINK_VIDEO_MODEL"):
        monkeypatch.delenv(k, raising=False)
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    b._groq_models.update(ids=set(), at=0.0)
    b._link_use.clear(); b._video_days.clear()
    monkeypatch.setattr(b, "_plan_status", lambda e: {"plan": "pro"})
    c = TestClient(b.app)
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    yield b, c, {"Authorization": "Bearer " + b._token_response("ib@example.com", "Ibrahim")["token"]}
    b._groq_models.update(ids=set(), at=0.0)
    b._link_use.clear(); b._video_days.clear()


def _events(text):
    return [json.loads(line[5:]) for line in text.splitlines() if line.startswith("data:") and line[5:].strip() != "[DONE]"]


def test_chat_watches_a_shared_youtube_video_whole(srv):
    b, c, h = srv
    r = c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "gink-crystal", "stream": True, "messages": [
        {"role": "user", "content": f"how much is puff-puff in this video? {YT}"}]})
    assert r.status_code == 200
    assert len(GEMINI) == 1
    sent = GEMINI[0]
    assert sent["model"] == "gemini-3.8-flash" and sent["input"][1] == {"type": "video", "uri": YT}
    assert "never who someone is from their face" in sent["input"][0]["text"]
    assert "ib@example.com" not in json.dumps(sent)                         # only the link goes to Google
    notes = "\n".join(m["content"] for m in links.CHATS[-1]["messages"] if m["role"] == "system")
    assert "Gink watched the whole video, with times" in notes and "Puff-puff costs 200 naira" in notes
    events = _events(r.text)
    assert events[0]["gink_links"][0]["whole"] is True
    steps = [e for e in events if e.get("gink_steps")][0]["gink_steps"]
    assert steps == ["Watched the whole YouTube video: Lagos street food tour"]


def test_settings_and_the_daily_allowance_decide(srv, monkeypatch):
    b, c, h = srv
    assert c.put("/account/preferences", headers=h, json={"prefs": {"watch_videos": False}}).status_code == 200
    c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "gink-crystal", "messages": [
        {"role": "user", "content": f"what is this? {YT}"}]})
    assert GEMINI == []
    assert c.put("/account/preferences", headers=h, json={"prefs": {"watch_videos": True}}).status_code == 200
    monkeypatch.setenv("GINK_VIDEO_DAILY_PRO", "1")
    wr._CACHE.clear()
    c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "gink-crystal", "messages": [
        {"role": "user", "content": f"what is this? {YT}"}]})
    wr._CACHE.clear()
    c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "gink-crystal", "messages": [
        {"role": "user", "content": f"and this one? {YT}&list=x"}]})
    assert len(GEMINI) == 1                                                  # today's one whole video was used
    monkeypatch.delenv("GEMINI_API_KEY")
    wr._CACHE.clear(); b._video_days.clear()
    c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "gink-crystal", "messages": [
        {"role": "user", "content": f"what is this? {YT}"}]})
    assert len(GEMINI) == 1                                                  # no key: the preview, as before


def test_the_answer_text_of_an_interaction():
    from ginkassistant.services import backend_server as b
    assert b._interaction_text({"output_text": " hi "}) == "hi"
    assert b._interaction_text({"steps": [{"type": "thought", "content": [{"type": "text", "text": "no"}]},
                                          {"type": "model_output", "content": [{"type": "text", "text": "a"},
                                                                               {"type": "image", "data": "x"},
                                                                               {"type": "text", "text": "b"}]}]}) == "a\nb"
    assert b._interaction_text(None) == "" and b._interaction_text({}) == ""
