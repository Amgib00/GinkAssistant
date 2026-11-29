"""Link cards (0.1.165): when Gink's server opens the links in a message, the answer starts with a card for each --
what it is ("Facebook reel"), its title, who posted it, its length and counts, and the picture Gink looked at -- in the
apps and the web app. The picture is kept by the server for 15 minutes under an unguessable address, so cards belong
to that answer; developers' streams never carry them."""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import pytest

from ginkassistant.services import web_reader as wr
from test_links_seen_and_read import CHATS, JPEG, REEL, net, srv  # noqa: F401  (the simulated internet and server)

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _events(text):
    return [json.loads(line[5:]) for line in text.splitlines() if line.startswith("data:") and line[5:].strip() != "[DONE]"]


def test_a_card_says_what_was_opened_and_keeps_the_picture_briefly(net, monkeypatch):  # noqa: F811 (the fixture)
    async def see(data_url, what):
        return "A pot of jollof rice."
    info = asyncio.run(wr.fetch_link(REEL, see=see))
    card = wr.card(info)
    assert card["what"] == "Facebook reel" and card["title"] == "Jollof rice in 60 seconds"
    assert card["author"] == "Kitchen Stories Lagos" and card["length"] == "1:02" and card["views"] == 12400
    assert card["likes"] == 830 and card["preview_only"] is True and "walled" not in card and "error" not in card
    token = card["picture"].rsplit("/", 1)[-1]
    assert card["picture"] == f"/links/picture/{token}" and len(token) >= 20
    assert wr.picture(token) == ("image/jpeg", JPEG)
    assert wr.card({"url": "https://x.example/", "site": "x.example", "kind": "page", "error": "the site answered 404"}) == \
        {"url": "https://x.example/", "site": "x.example", "kind": "page", "what": "page on x.example",
         "error": "the site answered 404"}
    assert wr.card({"url": "https://www.facebook.com/reel/9", "site": "Facebook", "kind": "reel",
                    "note": "Facebook only showed its sign-in page to Gink, ..."})["walled"] is True
    monkeypatch.setattr(wr, "PICTURE_STORE_BYTES", len(JPEG) * 2)       # full: the oldest pictures go first
    a, b_ = wr.keep_picture(JPEG, "image/jpeg"), wr.keep_picture(JPEG, "image/jpeg")
    assert wr.picture(token) is None and wr.picture(a) and wr.picture(b_)
    real = time.time
    monkeypatch.setattr(wr.time, "time", lambda: real() + 901)          # 15 minutes later
    assert wr.picture(a) is None and wr.card(info).get("picture") is None
    wr._PICTURES.clear()


def test_the_answer_starts_with_the_cards_and_the_picture_is_served(srv):  # noqa: F811 (the fixture)
    b, c, h = srv
    r = c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "gink-crystal", "stream": True,
                                                                  "messages": [{"role": "user", "content": f"what is this? {REEL}"}]})
    assert r.status_code == 200
    events = _events(r.text)
    first = events[0]
    assert first["id"] == "gink-links" and first["choices"] == []
    card = first["gink_links"][0]
    assert (card["what"], card["title"], card["url"]) == ("Facebook reel", "Jollof rice in 60 seconds", REEL)
    assert any((e.get("choices") or [{}])[0].get("delta", {}).get("content") == "Here's what it is." for e in events[1:])
    pic = c.get(card["picture"])
    assert pic.status_code == 200 and pic.content == JPEG and pic.headers["content-type"] == "image/jpeg"
    assert pic.headers["x-content-type-options"] == "nosniff" and "sandbox" in pic.headers["content-security-policy"]
    assert pic.headers["cache-control"] == "private, max-age=900"
    assert c.get("/links/picture/not-a-real-token-at-all").status_code == 404
    assert c.get("/links/picture/..%2F..%2Fetc").status_code == 404
    # a follow-up has the link for the AI, but no new cards; developers' streams never have them
    r = c.post("/ai/openai/v1/chat/completions", headers=h, json={"model": "gink-crystal", "stream": True, "messages": [
        {"role": "user", "content": f"what is this? {REEL}"}, {"role": "assistant", "content": "A reel."},
        {"role": "user", "content": "who posted it?"}]})
    assert not any(e.get("gink_links") for e in _events(r.text))
    key = b._create_api_key("ib@example.com", "k")["key"]
    r = c.post("/v1/chat/completions", headers={"Authorization": f"Bearer {key}"},
               json={"stream": True, "gink_web": "auto", "messages": [{"role": "user", "content": f"what is {REEL}"}]})
    assert "[Link 1] A Facebook reel" in "\n".join(m["content"] for m in CHATS[-1]["messages"] if m["role"] == "system")
    assert not any(e.get("gink_links") for e in _events(r.text))


def test_the_apps_hand_the_cards_to_the_chat(tmp_path):
    from test_automatic_tools import brain_on, piece, sse
    cards = [{"url": REEL, "what": "Facebook reel", "title": "Jollof rice in 60 seconds"}]
    stream = sse({"id": "gink-links", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [],
                  "gink_links": cards}, piece("It's a jollof reel."), "[DONE]")
    brain, _sent = brain_on(tmp_path, [("sse", stream)])
    got = []
    reply = asyncio.run(brain.ask("what is this reel about?", on_links=got.append))
    assert reply == "It's a jollof reel." and got == [cards]
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    assert "view.show_links(msg_id, links" in main            # through the chat it was asked in (0.1.166: _ChatView)
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    assert "if (d.gink_links && window.showLinks) showLinks(aid, d.gink_links, \"\")" in bridge


def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_cards_show_above_the_answer_and_stay_after_it_in_a_real_browser(tmp_path):
    import base64
    from ginkassistant.ui.web_chat_view import _build_page_html
    page_file = tmp_path / "chat.html"
    page_file.write_text(_build_page_html("Hi", "x"), encoding="utf-8")
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    cards = [{"url": REEL, "site": "Facebook", "what": "Facebook reel", "title": "Jollof rice in 60 seconds",
              "author": "Kitchen Stories Lagos", "length": "1:02", "views": 12400, "picture": "/links/picture/abcdefghijklmnopqrstuv",
              "preview_only": True},
             {"url": "https://x.example/", "site": "x.example", "what": "page on x.example", "error": "the site answered 404"}]
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        for scheme in ("light", "dark"):
            ctx = br.new_context(viewport={"width": 900, "height": 700}, color_scheme=scheme)
            ctx.route("https://server.test/links/picture/**", lambda route: route.fulfill(body=png, content_type="image/png"))
            pg = ctx.new_page()
            pg.goto(page_file.as_uri())
            pg.evaluate("() => { addAssistantMessage('a1', 'Looking at the reel\\u2026'); }")
            pg.evaluate("([c]) => showLinks('a1', c, 'https://server.test/')", [cards])
            assert pg.locator("#a1 .glinks .glink").count() == 2
            pg.wait_for_function("() => document.querySelector('#a1 .gl-pic img') !== null")
            assert pg.inner_text("#a1 .glink >> nth=0").split("\n")[:4] == [
                "Facebook reel", "Jollof rice in 60 seconds", "Kitchen Stories Lagos · 1:02 · 12K views",
                "Only its preview could be seen — attach the video and Gink watches it"]
            assert pg.get_attribute("#a1 .glink >> nth=0", "href") == REEL and pg.get_attribute("#a1 .glink >> nth=0", "target") == "_blank"
            assert "Couldn’t open it: the site answered 404" in pg.inner_text("#a1 .glink >> nth=1")
            pg.evaluate("() => finalizeMessage('a1', '<p>It\\u2019s a jollof reel by Kitchen Stories Lagos.</p>')")
            order = pg.evaluate("() => Array.prototype.map.call(document.getElementById('a1').children, function (n) { return n.className; })")
            assert order.index("glinks") < next(i for i, c in enumerate(order) if c == "")    # cards first, then the answer
            assert "jollof reel by Kitchen Stories" in pg.inner_text("#a1")
            pg.screenshot(path=str(tmp_path / f"cards-{scheme}.png"))
            ctx.close()
        br.close()
