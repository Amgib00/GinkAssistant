"""0.1.172 on Gink's chat page, in a real browser (the web app; the apps share the page): the steps Gink took, each
with its mark; a reply as a voice note (play, waveform, speed, download); audio made in Gink's voice from a message;
an attached voice note heard and then trimmed; Live's change detector."""
import base64
import io
import json
import math
import os
import struct
import sys
import wave

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import pytest

from test_web_app_complete import WebApp, _browser     # Playwright's sync_playwright: GitHub's browser job runs this file


def tone(seconds=1.0, rate=16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 330 * i / rate))) for i in range(int(seconds * rate))))
    return buf.getvalue()


class App172(WebApp):
    def api(self, route):
        url, req = route.request.url, route.request
        path = url.split("gink.test", 1)[1] if "gink.test" in url else ""
        try:
            data = json.loads(req.post_data or "{}")
        except ValueError:
            data = {}
        if path == "/ai/openai/v1/chat/completions":
            self.calls.append((req.method, path, data))
            ev = [{"id": "gink-steps", "choices": [], "gink_steps": ["Looked in OpenAlex: 2 papers", "Watched the whole YouTube video: Rain"]},
                  {"choices": [{"delta": {"content": "Rain gardens soak up **storm water**."}}]}]
            if not data.get("stream"):
                return route.fulfill(json={"choices": [{"message": {"role": "assistant", "content": "Welcome to our shop, open 8 to 6."}}]})
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                 body="".join("data: " + json.dumps(e) + "\n\n" for e in ev) + "data: [DONE]\n\n")
        if path == "/voice/speak":
            self.calls.append((req.method, path, data))
            return route.fulfill(json={"audio_b64": base64.b64encode(tone()).decode(), "mime_type": "audio/wav", "voice": "Sulafat"})
        if path == "/files/make":
            self.calls.append((req.method, path, data))
            return route.fulfill(json={"name": "welcome to the shop.mp3", "mime": "audio/mpeg", "size": 2048,
                                       "data": base64.b64encode(b"ID3" + b"\x00" * 64).decode()})
        if path == "/attachments/read" and str(data.get("name", "")).endswith(".wav"):
            self.calls.append((req.method, path, {"name": data.get("name")}))
            return route.fulfill(json={"name": data["name"], "kind": "audio", "note": "audio · 0:06",
                                       "text": "What's said in it, with times:\n[0:00] Hello team.\n[0:02] We meet on Friday."})
        if path == "/files/edit":
            self.calls.append((req.method, path, {k: v for k, v in data.items() if k != "data"}))
            return route.fulfill(json={"name": "memo.wav", "kind": "audio", "mime": "audio/wav", "size": 100, "edited": True,
                                       "data": base64.b64encode(tone(0.5)).decode(), "changes": ["Kept 0:02 to 0:06 (0:04 long)"],
                                       "problems": [], "summary": "Trimmed the start.", "answer": "", "format": "wav"})
        return super().api(route)

    def called(self, path):
        return [d for m, p, d in self.calls if p == path]


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_steps_voice_notes_spoken_audio_and_audio_files(tmp_path):
    with _browser()() as p:
        app = App172(p, tmp_path)
        pg = app.pg
        # the steps Gink took, each with its mark
        pg.evaluate("ginkEmit('send', 'What do studies say about rain gardens?')")
        assert app.wait(lambda: pg.locator(".assistant-text .gactions").count() >= 1)
        steps = pg.locator(".assistant-text .gsteps li")
        assert app.wait(lambda: steps.count() >= 2), pg.inner_text("#feed")
        texts = steps.all_inner_texts()
        assert "Looked in OpenAlex: 2 papers" in texts and "Watched the whole YouTube video: Rain" in texts
        assert pg.locator(".assistant-text .gsteps li svg").count() >= 2
        # a reply as a voice note: play, waveform, speed and download
        pg.locator(".assistant-text .gactions [data-ga=voice]").last.click()
        assert app.wait(lambda: pg.locator(".assistant-text .gvn").count() == 1)
        said = app.called("/voice/speak")[-1]
        assert said["text"] == "Rain gardens soak up storm water." and "**" not in said["text"]
        vn = pg.locator(".assistant-text .gvn")
        assert vn.locator(".gvn-wave i").count() == 36 and vn.locator(".gvn-dl").get_attribute("download") == "Gink voice note.wav"
        vn.locator(".gvn-speed").click()
        assert vn.locator(".gvn-speed").inner_text() == "1.5×"
        assert vn.locator(".gvn-play").get_attribute("aria-label") in ("Play", "Pause")
        copied = pg.evaluate("(() => { var el = document.querySelector('.assistant-text'); return el.innerText; })()")
        assert "Voice note" not in copied
        # audio made in Gink's voice from a message
        pg.evaluate("ginkEmit('send', 'Make an MP3 saying welcome to the shop')")
        assert app.wait(lambda: len(app.called("/files/make")) == 1)
        made = app.called("/files/make")[0]
        assert made["format"] == "mp3" and made["content"] == "welcome to the shop"
        assert app.wait(lambda: "Here it is in Gink’s voice (MP3)" in pg.inner_text("#feed"))
        assert app.wait(lambda: pg.locator(".assistant-text .gvn").count() == 2)
        # a voice note attached: heard (with times), then trimmed in its own format
        url = "data:audio/wav;base64," + base64.b64encode(tone(2)).decode()
        pg.evaluate("([u]) => ginkEmit('attach_data', {name: 'memo.wav', data: u})", [url])
        assert app.wait(lambda: len(app.called("/attachments/read")) == 1)
        pg.wait_for_timeout(300)
        pg.evaluate("ginkEmit('send', 'trim the first 2 seconds please')")
        assert app.wait(lambda: len(app.called("/files/edit")) == 1), pg.inner_text("#feed")
        assert app.called("/files/edit")[0]["name"] == "memo.wav"
        assert app.wait(lambda: "Kept 0:02 to 0:06" in pg.inner_text("#feed"))
        # Live's change detector: the same picture hasn't changed, a different one has
        change = pg.evaluate("""() => {
            const c = document.createElement('canvas'); c.width = 64; c.height = 36; const g = c.getContext('2d');
            g.fillStyle = '#123'; g.fillRect(0, 0, 64, 36); const a = liveSignature(c.getContext ? Object.assign(c, {videoWidth: 64, videoHeight: 36}) : c);
            g.fillStyle = '#f5f5f5'; g.fillRect(0, 0, 40, 36); const b = liveSignature(c);
            return [liveChange(a, a), liveChange(a, b) > 0.5, typeof window.ginkIsSpeaking === 'function'];
        }""")
        assert change == [0, True, True]
        assert app.errors == []
        app.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_live_keeps_watching_when_asked_and_its_answer_can_be_copied(tmp_path):
    with _browser()() as p:
        app = App172(p, tmp_path, launch_args=("--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"),
                     permissions=("camera", "microphone", "clipboard-read", "clipboard-write"))
        pg = app.pg
        pg.evaluate("openLive('environment')")
        assert app.wait(lambda: pg.locator("#live-cam .live-watch").count() == 1)
        watch = pg.locator("#live-cam .live-watch")
        assert watch.get_attribute("aria-pressed") == "false" and pg.locator("#live-cam .live-watching").is_hidden()
        watch.click()
        assert watch.get_attribute("aria-pressed") == "true" and pg.locator("#live-cam .live-watching").is_visible()
        assert "Keep watching is on" in pg.inner_text("#live-cam .live-hint")
        assert app.wait(lambda: any(x.get("live_keep_watching") is True for x in app.prefs))      # remembered, synced
        # ask: the answer shows over the picture, and can be copied
        pg.fill("#live-cam .live-ask input", "What is this?")
        pg.click("#live-cam .live-ask button[type=submit]")
        assert app.wait(lambda: "storm water" in pg.inner_text("#live-cam .live-answer"), 10000)
        pg.click("#live-cam .live-copy")
        pg.wait_for_timeout(200)
        assert "Rain gardens soak up storm water" in pg.evaluate("navigator.clipboard.readText()")
        watch.click()
        assert watch.get_attribute("aria-pressed") == "false"
        pg.keyboard.press("Escape")
        assert app.wait(lambda: pg.locator("#live-cam").count() == 0)
        assert app.errors == []
        app.br.close()
