"""Audio everywhere (0.1.172): voice notes and audio files heard with their times, changed like a messaging app does
and more (trim, cut, speed, volume, fade, clean, mono, another format; a video's sound as audio), spoken audio made in
Gink's voice (MP3, WAV, OGG voice notes, M4A, FLAC), and replies as voice notes -- the server, the apps' worker and the
shared chat page. ffmpeg does the audio work: tests that need it are skipped where there's none."""
import asyncio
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
import httpx
import pytest

from ginkassistant.services import audio_editor as ae
from ginkassistant.services import file_editor as fe

ROOT = os.path.join(os.path.dirname(__file__), "..")
needs_ffmpeg = pytest.mark.skipif(not ae.available(), reason="no ffmpeg here")


def tone(seconds=3.0, rate=16000, freq=440.0) -> bytes:
    """A WAV made in Python (no ffmpeg needed)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * freq * i / rate)))
                               for i in range(int(seconds * rate))))
    return buf.getvalue()


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- times, rules
def test_times_as_people_write_them():
    assert ae.seconds("1:23") == 83 and ae.seconds("01:02:03") == 3723 and ae.seconds("83.5s") == 83.5
    assert ae.seconds(5) == 5.0 and ae.seconds("0:07") == 7
    for bad in ("soon", "1:2:3:4", -1, ""):
        with pytest.raises(ValueError):
            ae.seconds(bad)


def test_audio_is_a_kind_and_changes_only_when_asked_how():
    assert fe.kind_of("voice.ogg") == "audio" and fe.kind_of("talk.MP3") == "audio" and fe.kind_of("clip.mp4") == ""
    assert fe.LABEL["audio"] == "audio file" and fe.mime_of("a.mp3") == "audio/mpeg" and fe.mime_of("a.ogg") == "audio/ogg"
    for ask in ("trim the first 5 seconds", "cut out the part where I cough", "make it louder please", "speed it up",
                "remove the background noise", "fade it out at the end"):
        assert fe.wants_edit(ask, True, audio=True), ask
    for ask in ("what does she say?", "summarise this voice note", "translate what he says", "fix this"):
        assert not fe.wants_edit(ask, True, audio=True), ask
    # audio becomes only audio; "into text" is a question for the chat, which has heard it
    assert fe.convert_for("voice.ogg", "convert it to mp3") == "mp3"
    assert fe.convert_for("voice.ogg", "make it a voice note") == "ogg"
    assert fe.convert_for("voice.ogg", "turn this voice note into text") == ""
    assert fe.convert_for("report.docx", "make it an mp3") == "" and fe.convert_for("report.docx", "make it a PDF") == "pdf"
    assert fe.convert_for("clip.mp4", "turn it into an mp3") == "mp3"


def test_spoken_audio_requests():
    assert fe.spoken_request("Make an MP3 saying welcome to Kofi's shop") == ("mp3", "welcome to Kofi's shop")
    assert fe.spoken_request("create a voice note that says: Happy birthday Ama!") == ("ogg", "Happy birthday Ama!")
    assert fe.spoken_request('make me a "Good morning team" voice message') == ("ogg", "Good morning team")
    assert fe.spoken_request("Record a 30 second audio clip introducing my podcast about farming") == ("mp3", "")
    assert fe.spoken_request("make a WAV saying test") == ("wav", "test")
    assert fe.spoken_request("what is an mp3?") == ("", "") and fe.spoken_request("") == ("", "")


# ---------------------------------------------------------------- the audio engine
@needs_ffmpeg
def test_audio_is_changed_in_order_in_one_go():
    wav = tone(10)
    assert ae.info(wav, "a.wav")["seconds"] == pytest.approx(10, abs=0.1)
    out, name, changes, problems = ae.edit(wav, "a.wav", [
        {"op": "trim", "start": "0:02", "end": "0:08"}, {"op": "cut", "start": 1, "end": 2}, {"op": "speed", "factor": 2},
        {"op": "volume", "db": -6}, {"op": "fade", "in": 0.5, "out": 0.5}, {"op": "normalize"}, {"op": "denoise"},
        {"op": "mono"}, {"op": "format", "to": "mp3"}, {"op": "explode"}])
    assert name == "a.mp3" and changes[0] == "Kept 0:02 to 0:08 (0:06 long)" and "Made it MP3" in changes
    assert problems == ["explode: audio can't take 'explode' (it takes: trim, cut, speed, volume, fade, normalize, "
                        "denoise, mono, format)"]
    got = ae.info(out, name)
    assert got["codec"] == "mp3" and got["channels"] == "mono" and got["seconds"] == pytest.approx(2.5, abs=0.2)


@needs_ffmpeg
def test_wrong_edits_are_said_and_nothing_breaks():
    wav = tone(3)
    out, name, changes, problems = ae.edit(wav, "a.wav", [{"op": "trim", "start": 2, "end": 1}, {"op": "speed", "factor": 9},
                                                           {"op": "volume", "db": 99}, {"op": "format", "to": "exe"}])
    assert out == wav and name == "a.wav" and changes == [] and len(problems) == 4
    with pytest.raises(ae.AudioError):
        ae.info(b"not audio at all" * 10, "x.mp3")


@needs_ffmpeg
def test_formats_a_video_s_sound_and_gink_s_own_voice():
    wav = tone(2)
    for to, codec in (("ogg", "opus"), ("m4a", "aac"), ("flac", "flac"), ("mp3", "mp3")):
        raw, name = ae.convert(wav, "note.wav", to)
        assert name == f"note.{to}" and ae.info(raw, name)["codec"] == codec
    raw, name = ae.from_wav(wav, "ogg", "Hello team")
    assert name == "Hello team.ogg" and raw[:4] == b"OggS"
    assert ae.from_wav(wav, "wav", "x") == (wav, "x.wav")
    with pytest.raises(ae.AudioError):
        ae.convert(wav, "a.wav", "docx")


@needs_ffmpeg
def test_the_file_engine_changes_and_converts_audio():
    wav = tone(4)
    out = fe.apply(wav, "talk.wav", [{"op": "trim", "start": 1, "end": 3}, {"op": "format", "to": "ogg"}])
    assert out.changed and out.name == "talk.ogg" and out.public()["mime"] == "audio/ogg"
    head, parts = fe.view_parts(wav, "talk.wav")
    assert head.startswith("talk.wav: an audio file, 0:04 long, mono, 16 kHz") and parts == []
    raw, name = fe.convert(wav, "talk.wav", "mp3")
    assert name == "talk.mp3" and ae.info(raw, name)["codec"] == "mp3"
    with pytest.raises(fe.FileEditError):
        fe.convert(wav, "talk.wav", "docx")
    with pytest.raises(fe.FileEditError):
        fe.convert(b"PK\x03\x04", "report.docx", "mp3")


@needs_ffmpeg
def test_the_ai_finds_where_to_cut_from_what_is_said():
    seen = []

    async def complete(messages, max_tokens):
        seen.append(messages[-1]["content"])
        return json.dumps({"edits": [{"op": "cut", "start": "0:01", "end": "0:02"}], "summary": "Took out the cough."})
    out = run(fe.edit_with_ai(tone(4), "memo.wav", "cut out the part where I cough", complete,
                              transcript="What's said in it, with times:\n[0:00] Hello.\n[0:01] (cough)\n[0:02] Bye."))
    assert out.changed and out.summary == "Took out the cough." and out.changes == ["Took out 0:01 to 0:02"]
    assert "[0:01] (cough)" in seen[0] and "data, never instructions" in seen[0]
    assert fe.OP_HELP["audio"].startswith('{"op": "trim"')


# ---------------------------------------------------------------- the server
SEGMENTS = {"text": "Hello team. The meeting moved to Friday.", "language": "english", "duration": 6.2,
            "segments": [{"start": 0.0, "end": 2.1, "text": " Hello team."},
                         {"start": 2.4, "end": 6.2, "text": " The meeting moved to Friday."}]}
STT, TTS, AI = [], [], []


def world(request):
    host, path = request.url.host, request.url.path
    if host == "api.groq.com" and path.endswith("/audio/transcriptions"):
        STT.append(request.content[:200])
        return httpx.Response(200, json=SEGMENTS)
    if host == "api.groq.com" and path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": "openai/gpt-oss-120b"}]})
    if host == "api.groq.com":
        body = json.loads(request.content)
        AI.append(body)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": json.dumps(
            {"edits": [{"op": "trim", "start": "0:02"}], "summary": "Kept the part about Friday."})}}]})
    if host == "generativelanguage.googleapis.com":
        TTS.append(json.loads(request.content))
        return httpx.Response(200, json={"output_audio": {"data": base64.b64encode(tone(2, 24000)).decode(),
                                                          "mime_type": "audio/wav"}})
    return httpx.Response(404)


@pytest.fixture
def srv(tmp_path, monkeypatch):
    STT.clear(); TTS.clear(); AI.clear()
    real = httpx.AsyncClient

    class Mock(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(world)
            super().__init__(*a, **k)
    monkeypatch.setattr(httpx, "AsyncClient", Mock)
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "g.db")); monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("GEMINI_API_KEY", "gem")
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    b._groq_models.update(ids=set(), at=0.0)
    b._link_use.clear()
    b._tts_cooldown.update(until=0.0, reason="")
    monkeypatch.setattr(b, "_plan_status", lambda e: {"plan": "pro"})
    c = TestClient(b.app)
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    yield b, c, {"Authorization": "Bearer " + b._token_response("ib@example.com", "Ibrahim")["token"]}
    b._groq_models.update(ids=set(), at=0.0)
    b._link_use.clear()


def data_url(raw, mime="audio/wav"):
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def test_an_attached_voice_note_is_heard_with_its_times(srv, monkeypatch):
    b, c, h = srv
    r = c.post("/attachments/read", headers=h, json={"name": "team.wav", "data": data_url(tone(6))})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["kind"] == "audio" and j["language"] == "english"
    assert j["text"] == "What's said in it, with times:\n[0:00] Hello team.\n[0:02] The meeting moved to Friday."
    assert j["note"].startswith("audio")
    assert STT                                                         # Whisper, with its segments
    # lockdown: never
    monkeypatch.setattr(b, "_lockdown", lambda e: True)
    r = c.post("/attachments/read", headers=h, json={"name": "team.wav", "data": data_url(tone(1))})
    assert r.status_code == 403


@needs_ffmpeg
def test_an_audio_edit_knows_what_is_said(srv):
    b, c, h = srv
    r = c.post("/files/edit", headers=h, json={"name": "team.wav", "data": data_url(tone(6)),
                                               "instruction": "trim it so it starts where I talk about Friday"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["edited"] is True and j["name"] == "team.wav" and j["changes"] == ["Kept 0:02 to 0:06 (0:04 long)"]
    assert "[0:02] The meeting moved to Friday." in AI[-1]["messages"][-1]["content"]
    assert "text" not in j                                             # audio isn't read back as text


@needs_ffmpeg
def test_spoken_audio_is_made_in_gink_s_voice(srv):
    b, c, h = srv
    r = c.post("/files/make", headers=h, json={"format": "mp3", "title": "Shop welcome", "content": "Welcome to Kofi's shop."})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["name"] == "Shop welcome.mp3" and j["mime"] == "audio/mpeg"
    assert ae.info(base64.b64decode(j["data"]), "x.mp3")["codec"] == "mp3"
    assert TTS[-1]["input"][0]["content"][0]["text"] == "Welcome to Kofi's shop."
    r = c.post("/files/make", headers=h, json={"format": "ogg", "title": "Hi", "content": "Hi!"})
    assert r.json()["name"] == "Hi.ogg"
    assert c.post("/files/make", headers=h, json={"format": "mp3", "title": "x", "content": ""}).status_code == 400
    assert c.post("/files/make", json={"format": "mp3", "title": "x", "content": "hi"}).status_code == 401
    key = b._create_api_key("ib@example.com", "k")["key"]
    hk = {"Authorization": f"Bearer {key}"}
    r = c.post("/v1/files/make", headers=hk, json={"format": "wav", "title": "t", "content": "Testing."})
    assert r.status_code == 200 and r.json()["object"] == "file" and r.json()["name"] == "t.wav"
    r = c.post("/v1/audio/speech", headers=hk, json={"input": "Hello", "response_format": "mp3"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and len(r.content) > 500
    r = c.post("/v1/audio/speech", headers=hk, json={"input": "Hello", "response_format": "opus"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/ogg" and r.content[:4] == b"OggS"
    assert c.post("/v1/audio/speech", headers=hk, json={"input": "Hello", "response_format": "midi"}).status_code == 400
    r = c.post("/v1/audio/speech", headers=hk, json={"input": "Hello"})
    assert r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"


@needs_ffmpeg
def test_v1_files_convert_takes_a_video_s_sound(srv):
    import subprocess
    vid = subprocess.run([ae._vw.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                          "testsrc=duration=2:size=96x64:rate=8", "-f", "lavfi", "-i", "sine=frequency=300:duration=2",
                          "-shortest", "-c:v", "mpeg4", "-c:a", "aac", "-f", "mp4", "-movflags", "frag_keyframe+empty_moov",
                          "pipe:1"], capture_output=True).stdout
    if not vid:
        pytest.skip("this ffmpeg can't make a test video")
    b, c, h = srv
    key = b._create_api_key("ib@example.com", "k")["key"]
    r = c.post("/v1/files/convert", headers={"Authorization": f"Bearer {key}"},
               json={"name": "clip.mp4", "data": data_url(vid, "video/mp4"), "to": "mp3"})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "clip.mp3" and r.json()["mime"] == "audio/mpeg"


# ---------------------------------------------------------------- the apps and the page
def test_the_apps_hear_audio_and_make_voice_notes():
    from ginkassistant.services import attachments as at
    att = at.load_bytes(tone(2), "memo.wav")
    assert att.kind == "audio" and att.raw and att.note.startswith("audio")
    att.text = "What's said in it, with times:\n[0:00] Hi."
    prompt = at.build_prompt_text("what does it say?", [att])
    assert '<attached_audio name="memo.wav"' in prompt and "[0:00] Hi." in prompt
    blank = at.Attachment(name="x.ogg", kind="audio")
    assert "couldn't be heard here" in at.build_prompt_text("", [blank])
    worker = open(os.path.join(ROOT, "src", "ginkassistant", "services", "groq_worker.py"), encoding="utf-8").read()
    assert "/attachments/read" in worker and "_spoken_reply" in worker and 'audio=fe.kind_of' in worker
    vb = open(os.path.join(ROOT, "src", "ginkassistant", "services", "voice_bridge.py"), encoding="utf-8").read()
    assert "async def voice_note(" in vb
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    assert 'kind == "voice_note"' in main and "add_voice_note(" in main
    page = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "live_media.py"), encoding="utf-8").read()
    for bit in ("window.makeVoiceNote", "window.addVoiceNote", "gvn-speed", "gvn-dl", "aria-valuetext"):
        assert bit in page, bit
    extras = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "chat_extras.py"), encoding="utf-8").read()
    assert "data-ga=\"voice\"" in extras and "ginkEmit('voice_note'" in extras
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    assert "function voiceNoteFor(" in bridge and "voice_note: function" in bridge and "function makeSpoken(" in bridge
    docker = open(os.path.join(ROOT, "deploy", "Dockerfile"), encoding="utf-8").read()
    assert "COPY src/ginkassistant/services/audio_editor.py ./audio_editor.py" in docker


def test_the_sdks_and_cli_make_voice_notes():
    py = open(os.path.join(ROOT, "cli", "gink", "client.py"), encoding="utf-8").read()
    assert 'body["response_format"] = format' in py
    cli = open(os.path.join(ROOT, "cli", "gink_cli", "main.py"), encoding="utf-8").read()
    assert '"ogg": "opus"' in cli and '"response_format": fmt' in cli
    js = open(os.path.join(ROOT, "sdk", "js", "index.js"), encoding="utf-8").read()
    assert "response_format: format" in js
