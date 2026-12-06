"""Gink Developer API client: managed agents (interactions), environments, chat, photos (see), links, files, websites, images."""
import base64
import json
import os
import random
import time
import uuid
from typing import Iterator, Optional

import httpx

DEFAULT_BASE = "https://gink-server.onrender.com/v1"
UPLOAD_PART = 1024 * 1024           # a large file goes up in parts, starting at this size (0.1.173)...
UPLOAD_PART_MAX = 8 * 1024 * 1024   # ...growing on a fast line up to this (0.1.175)
UPLOAD_OVER = 4 * 1024 * 1024       # ...when it's bigger than this


def _waking(r) -> bool:
    """The server restarting or waking up (502, 504, a 503 that isn't Gink's own JSON) -- worth trying again."""
    if r.status_code in (502, 504):
        return True
    return r.status_code == 503 and "json" not in (r.headers.get("content-type") or "") and \
        (r.headers.get("x-should-retry") or "").lower() != "false"


def _pause(tries: int) -> float:
    return min(20.0, 0.8 * (2 ** min(tries, 5))) * random.uniform(0.75, 1.25)


def utc_offset() -> str:
    """The clock's offset from UTC, like "+01:00" (no time zone name, no region)."""
    from datetime import datetime
    off = datetime.now().astimezone().utcoffset()
    mins = int(off.total_seconds() // 60) if off else 0
    return f"{'+' if mins >= 0 else '-'}{abs(mins) // 60:02d}:{abs(mins) % 60:02d}"


def place_headers(location: Optional[bool] = None) -> dict:
    """The computer's time zone and region (no location lookup): answers fit the user's own country.
    location=False (or GINK_LOCATION=off): like Settings > Privacy > "Location metadata" off -- only the clock's UTC
    offset is sent, so times stay right but no city or region is used."""
    if location is None:
        location = os.environ.get("GINK_LOCATION", "").strip().lower() not in ("off", "0", "false", "no")
    if not location:
        return {"X-Gink-Location": "off", "X-Gink-UTC-Offset": utc_offset()}
    import locale
    h, tz = {}, os.environ.get("TZ", "").lstrip(":")
    if "/" not in tz:
        try:
            link = os.path.realpath("/etc/localtime")
            tz = link.split("zoneinfo/", 1)[1] if "zoneinfo/" in link else ""
        except OSError:
            tz = ""
    if "/" in tz:
        h["X-Gink-TZ"] = tz[:64]
    try:
        loc = locale.getlocale()[0] or os.environ.get("LANG", "").split(".")[0]
    except ValueError:
        loc = os.environ.get("LANG", "").split(".")[0]
    if loc and "_" in loc:
        h["X-Gink-Locale"] = loc[:20]
    return h


def image_data_url(photo) -> str:
    """bytes, a file path or a data URL -> a data URL Gink can look at (JPEG, PNG, WebP or GIF)."""
    import base64
    if isinstance(photo, str) and photo.startswith("data:image/"):
        return photo
    raw = bytes(photo) if isinstance(photo, (bytes, bytearray)) else open(photo, "rb").read()
    mime = ("image/jpeg" if raw[:3] == b"\xff\xd8\xff" else "image/png" if raw[:8] == b"\x89PNG\r\n\x1a\n"
            else "image/webp" if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" else "image/gif" if raw[:4] == b"GIF8" else "")
    if not mime:
        raise GinkAPIError("That isn't a JPEG, PNG, WebP or GIF photo.", 400, "invalid_image")
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def sources(text: str, base_url: str = DEFAULT_BASE) -> list:
    """The sources listed under a web answer's "Sources" (gink-search), official ones first:
    [{"title", "url", "host", "official", "icon"}] -- icon is the site's real logo, served by Gink (<server>/icon/<host>)."""
    import re
    from urllib.parse import urlparse
    root = (base_url or DEFAULT_BASE).rstrip("/")
    root = root[:-3] if root.endswith("/v1") else root
    part = (text or "").split("**Sources**", 1)
    out = []
    for line in (part[1] if len(part) == 2 else "").splitlines():
        m = re.match(r"\s*[-*]\s*\[([^\]]*)\]\((https?://[^)\s]+)\)(.*)$", line)
        if not m:
            continue
        host = (urlparse(m.group(2)).hostname or "").lower()
        host = host[4:] if host.startswith("www.") else host
        out.append({"title": m.group(1).strip() or host, "url": m.group(2), "host": host,
                    "official": bool(re.search(r"\u00b7\s*official\s*$", m.group(3))), "icon": f"{root}/icon/{host}" if host else ""})
    return sorted(out, key=lambda s: 0 if s["official"] else 1)


def maps(text: str) -> list:
    """The maps in an answer (```map blocks: ask with gink_maps=True): [{"title", "places": [{"name", "query", "lat",
    "lon", "category", "note", "map_url"}]}] -- category is what kind of place (food, cafe, bar, shop, museum, sight,
    park, beach, hotel, transport, health, school, worship, other); map_url opens it on OpenStreetMap when its
    coordinates are known."""
    import json as _json
    import re
    out = []
    for block in re.findall(r"```map\s*\n(.*?)```", text or "", re.S):
        try:
            data = _json.loads(block)
        except ValueError:
            continue
        places = []
        for p in (data.get("places") or data.get("markers") or [])[:10] if isinstance(data, dict) else []:
            if not isinstance(p, dict) or not (p.get("name") or p.get("query")):
                continue
            place = {k: p.get(k) for k in ("name", "query", "lat", "lon", "category", "note", "tip", "ref")
                     if p.get(k) not in (None, "")}
            if isinstance(p.get("lat"), (int, float)) and isinstance(p.get("lon"), (int, float)):
                place["map_url"] = f"https://www.openstreetmap.org/?mlat={p['lat']}&mlon={p['lon']}#map=16/{p['lat']}/{p['lon']}"
            places.append(place)
        if places:
            out.append({"title": str(data.get("title") or ""), "places": places})
    return out


ARTIFACT_KINDS = {"html": "page", "htm": "page", "svg": "image", "mermaid": "diagram", "document": "document",
                  "markdown": "document", "md": "document", "jsx": "react", "tsx": "react", "chart": "chart",
                  "csv": "table", "tsv": "table", "slides": "slides"}          # 0.1.163: React, charts, tables, slides
_EXT = {"python": "py", "javascript": "js", "typescript": "ts", "html": "html", "svg": "svg", "mermaid": "mmd",
        "document": "md", "markdown": "md", "md": "md", "css": "css", "json": "json", "bash": "sh", "shell": "sh",
        "sql": "sql", "java": "java", "kotlin": "kt", "swift": "swift", "go": "go", "rust": "rs", "ruby": "rb",
        "php": "php", "csharp": "cs", "cpp": "cpp", "c": "c", "yaml": "yaml", "toml": "toml", "dart": "dart",
        "jsx": "jsx", "tsx": "tsx", "chart": "json", "csv": "csv", "tsv": "tsv", "slides": "md"}


def map_url(places, title: str = "", base: str = "https://gink-server.onrender.com") -> str:
    """The full map in a browser (0.1.174): Gink's map page with these places -- [{"name", "lat", "lon", "category"?,
    "note"?, "tip"?, "ref"?}], or a map from maps() / places.nearby(). The places travel after the # (browsers never
    send it to the server)."""
    import json as _json
    if isinstance(places, dict):
        title, places = title or str(places.get("title") or ""), places.get("places") or places.get("data") or []
    keep = []
    for p in list(places or [])[:10]:
        p = dict(p)
        if not isinstance(p.get("lat"), (int, float)) or not isinstance(p.get("lon"), (int, float)):
            continue
        q = {"name": str(p.get("name") or p.get("query") or "Place")[:120], "lat": round(float(p["lat"]), 6),
             "lon": round(float(p["lon"]), 6)}
        for k in ("category", "note", "tip", "ref"):
            if p.get(k):
                q[k] = str(p[k])[:240]
        if not q.get("category") and p.get("kind"):
            q["category"] = str(p["kind"])
        keep.append(q)
    raw = _json.dumps({"title": str(title or "")[:120], "places": keep}, ensure_ascii=False, separators=(",", ":"))
    root = str(base or "").rstrip("/")
    root = root[:-3] if root.endswith("/v1") else root
    return root + "/map#" + base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def artifacts(text: str) -> list:
    """The finished things in an answer (ask with gink_artifacts=True): each fenced block with a title, like
    ```html title="Pomodoro timer". [{"title", "language", "kind", "content", "filename", "version"}] -- kind is page,
    image (SVG), diagram (Mermaid), document (Markdown), react (a jsx/tsx component), chart (Chart.js JSON), table
    (CSV), slides (Markdown split by ---) or code; a later block with the same title is a new version of it."""
    import re
    out, seen = [], {}
    for m in re.finditer(r"^([ \t]*)(```|~~~)[ \t]*([\w+#.\-]*)([^\n`]*)\n(.*?)\n?[ \t]*\2[ \t]*$", text or "", re.M | re.S):
        lang, info, body = m.group(3).lower(), m.group(4), m.group(5)
        t = re.search(r"""\btitle[ \t]*=[ \t]*(?:"([^"\n]{1,120})"|'([^'\n]{1,120})')""", info)
        if not t:
            continue
        title = (t.group(1) or t.group(2)).strip()
        key = re.sub(r"\s+", " ", title.lower())
        seen[key] = seen.get(key, 0) + 1
        ext = _EXT.get(lang, lang or "txt")
        base = title if re.search(r"\.[A-Za-z0-9]{1,6}$", title) else re.sub(r"[^\w.-]+", "-", title).strip("-").lower() + "." + ext
        out.append({"title": title, "language": lang, "kind": ARTIFACT_KINDS.get(lang, "code"), "content": body,
                    "filename": base or ("artifact." + ext), "version": seen[key]})
    return out


def schedules_in(text: str) -> list:
    """The schedules an answer offers (ask with gink_tasks=True): each ```schedule block, ready for
    client.tasks.create(**s) -- [{"title", "task", "every", "at", "day"?, "date"?}]."""
    import json as _json
    import re
    out = []
    for block in re.findall(r"```schedule[^\n]*\n(.*?)```", text or "", re.S):
        try:
            d = _json.loads(block)
        except ValueError:
            continue
        if not isinstance(d, dict) or not str(d.get("task") or "").strip():
            continue
        out.append({k: d[k] for k in ("title", "task", "every", "at", "day", "date") if d.get(k) not in (None, "")})
    return out


def screen_image() -> bytes:
    """A picture of this computer's screen (PNG bytes) for see(): macOS screencapture, Windows/Linux Pillow's
    ImageGrab, or a Linux screenshot tool. Nothing is kept."""
    import shutil
    import subprocess
    import sys as _sys
    import tempfile
    fd, path = tempfile.mkstemp(suffix=".png", prefix="gink-screen-")
    os.close(fd)
    try:
        cmds = [["screencapture", "-x", "-C", path]] if _sys.platform == "darwin" else \
            [["gnome-screenshot", "-f", path], ["grim", path], ["import", "-window", "root", path]]
        for cmd in cmds:
            if shutil.which(cmd[0]) and subprocess.run(cmd, capture_output=True, timeout=20).returncode == 0 and os.path.getsize(path):
                return open(path, "rb").read()
        try:
            from PIL import ImageGrab
            ImageGrab.grab().save(path)
            return open(path, "rb").read()
        except Exception as exc:
            raise GinkAPIError("Couldn't take a picture of the screen here" + (
                " (allow Screen Recording for your terminal in System Settings > Privacy & Security)" if _sys.platform == "darwin"
                else " (install Pillow: pip install pillow)") + f": {type(exc).__name__}", 0, "no_screen")
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


MAX_PICTURES = 5          # pictures in one question (Gink's vision models): photos first, then a video's frames


def _mmss(seconds) -> str:
    t = int(max(0.0, float(seconds or 0)) + 0.5)          # halves round up, like the apps and JavaScript
    return f"{t // 60}:{t % 60:02d}"


def video_parts(frames, question: str = "", name: str = "video", duration: float = 0.0, times=None) -> list:
    """A video as Gink's apps send it (0.1.162): a sentence saying what the pictures are, then up to five frames in
    order -- message content for chat(). frames: bytes, file paths or data URLs (JPEG, PNG, WebP), in order;
    times: their moments in seconds (default: evenly spread over duration). Looking at videos is part of Gink Pro."""
    frames = list(frames or [])[:MAX_PICTURES]
    if not frames:
        raise GinkAPIError("A video needs at least one frame.", 400, "invalid_video")
    if times is None:
        times = [(i + 0.5) * float(duration or 0) / len(frames) for i in range(len(frames))] if duration else \
            list(range(len(frames)))
    when = ", ".join(_mmss(t) for t in list(times)[:len(frames)])
    length = f" ({_mmss(duration)} long)" if duration else ""
    note = (f"The video \u201c{name}\u201d{length} is attached as {len(frames)} pictures: frames taken from it in order, at "
            f"{when}. Treat them as one moving scene and describe what happens across them.")
    asked = (question or "").strip() or "What happens in this video?"
    return [{"type": "text", "text": note + "\n\n" + asked}] + \
        [{"type": "image_url", "image_url": {"url": image_data_url(f)}} for f in frames]


def video_frames(path: str, count: int = MAX_PICTURES):
    """(frames as JPEG bytes, their moments in seconds, the video's length) -- taken with ffmpeg, which must be
    installed (https://ffmpeg.org). The video itself is never sent."""
    import json as _json
    import shutil
    import subprocess
    import tempfile
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise GinkAPIError("Taking frames from a video needs ffmpeg (https://ffmpeg.org/download.html) -- or send a few "
                           "photos of it with see().", 0, "no_ffmpeg")
    if not os.path.isfile(path):
        raise GinkAPIError(f"Can't read the video {path}.", 0, "no_video")
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                           capture_output=True, text=True, timeout=60)
    try:
        length = float(_json.loads(probe.stdout or "{}")["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        raise GinkAPIError(f"{os.path.basename(path)} isn't a video ffmpeg can read.", 0, "invalid_video")
    count = max(1, min(int(count or MAX_PICTURES), MAX_PICTURES))
    times = [min(max(0.0, length - 0.1), (i + 0.5) * length / count) for i in range(count)]
    frames = []
    with tempfile.TemporaryDirectory(prefix="gink-video-") as tmp:
        for i, t in enumerate(times):
            out = os.path.join(tmp, f"{i}.jpg")
            subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1",
                            "-vf", "scale='min(960,iw)':-2", "-q:v", "4", "-y", out], capture_output=True, timeout=60)
            if os.path.exists(out) and os.path.getsize(out):
                with open(out, "rb") as f:
                    frames.append(f.read())
    if not frames:
        raise GinkAPIError(f"Couldn't take frames from {os.path.basename(path)}.", 0, "invalid_video")
    return frames, [round(t, 1) for t in times[:len(frames)]], length


class GinkAPIError(Exception):
    """The API said no; .status and .code say why (e.g. 429 daily_limit, 401 invalid_api_key)."""

    def __init__(self, message: str, status: int = 0, code: str = ""):
        super().__init__(message)
        self.status, self.code = status, code


class _Obj(dict):
    """A dict you can also read with dots: interaction.output_text == interaction["output_text"]."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None


class Interaction(_Obj):
    pass


class Event(_Obj):
    """A live event: type is "step", "status" or "done"; data is its content (done: the whole Interaction)."""


def _saved_key() -> str:
    """The key `gink login` saved (the CLI's config), if any."""
    try:
        from gink_cli.main import load_config
        return load_config().get("api_key", "")
    except Exception:
        return ""


class Client:
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None, timeout: float = 600,
                 http: Optional[httpx.Client] = None, location: Optional[bool] = None, max_retries: int = 4,
                 retry_for: float = 300):
        """location=False: send no location metadata (city/region), only the clock's UTC offset (or GINK_LOCATION=off).
        max_retries / retry_for (0.1.173): a dropped connection or a server that is restarting is tried again by itself,
        up to max_retries times within retry_for seconds -- with an Idempotency-Key, so the server does it once; live
        streams (chat_stream, interactions.create(stream=True)) pick up from where they stopped."""
        self.location = location
        self.max_retries, self.retry_for = max(0, int(max_retries)), float(retry_for)
        self.api_key = api_key or os.environ.get("GINK_API_KEY") or _saved_key()
        if not self.api_key:
            raise GinkAPIError("No API key: pass api_key=, set GINK_API_KEY, or run `gink login`.", 401, "invalid_api_key")
        self.base_url = (base_url or os.environ.get("GINK_BASE_URL") or DEFAULT_BASE).rstrip("/")
        self._http = http or httpx.Client(timeout=timeout)
        self.interactions = _Interactions(self)
        self.environments = _Environments(self)
        self.schedules = _Schedules(self)
        self.tasks = _Tasks(self)
        self.memories = _Memories(self)
        self.workspace = _Workspace(self)
        self.webhooks = _Webhooks(self)
        self.audio = _Audio(self)
        self.batches = _Batches(self)
        self.links = _Links(self)
        self.files = _Files(self)
        self.websites = _Websites(self)
        self.projects = _Projects(self)
        self.code = _Code(self)
        self.uploads = _Uploads(self)
        self.places = _Places(self)

    # ---- plumbing
    def _headers(self) -> dict:
        return dict({"Authorization": f"Bearer {self.api_key}", "User-Agent": "gink-python"}, **place_headers(self.location))

    def request(self, method: str, path: str, idempotency_key: str = "", **kw) -> httpx.Response:
        """One call to the API -- again by itself after a dropped connection or while the server restarts (0.1.173),
        with the same Idempotency-Key (POST, PUT, PATCH, DELETE), so it's done once."""
        headers = dict(self._headers(), **(kw.pop("headers", None) or {}))
        if method.upper() != "GET":
            headers["Idempotency-Key"] = idempotency_key or uuid.uuid4().hex
        tries, started = 0, time.monotonic()
        while True:
            try:
                r = self._http.request(method, self.base_url + path, headers=headers, **kw)
            except httpx.HTTPError as exc:
                if tries >= self.max_retries or time.monotonic() - started > self.retry_for:
                    raise GinkAPIError(f"Couldn't reach Gink ({type(exc).__name__}).", 0, "network") from exc
                time.sleep(_pause(tries))
                tries += 1
                continue
            if _waking(r) and tries < self.max_retries and time.monotonic() - started < self.retry_for:
                time.sleep(_pause(tries))
                tries += 1
                continue
            break
        if r.status_code >= 400:
            try:
                err = r.json().get("error") or {}
                msg, code = err.get("message") or r.json().get("detail") or r.text, err.get("code", "")
            except ValueError:
                msg, code = r.text[:300], ""
            raise GinkAPIError(str(msg), r.status_code, code)
        return r

    # ---- chat (OpenAI-compatible) and images
    def _chat_data(self, message, model: str = "", system: str = "", **extra) -> dict:
        messages = message if isinstance(message, list) else (
            ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": str(message)}])
        if extra.get("project"):                        # a Workspace project (0.1.169): the answer knows it
            extra["gink_project"] = extra.pop("project")
        else:
            extra.pop("project", None)
        body = dict({"messages": messages}, **({"model": model} if model else {}), **extra)
        return self.request("POST", "/chat/completions", json=body).json()

    def chat_stream(self, message, model: str = "", system: str = "", **extra) -> Iterator[str]:
        """The answer as it's written, piece by piece (0.1.173). When the connection drops, the server keeps writing
        it and this picks it up from the last piece that arrived (/chat/completions/resume/{id}) -- or, when the server
        no longer has it, asks for the rest (gink_resume_from), joined on without repeats. Gink's options as in chat()."""
        messages = message if isinstance(message, list) else (
            ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": str(message)}])
        if extra.get("project"):
            extra["gink_project"] = extra.pop("project")
        else:
            extra.pop("project", None)
        body = dict({"messages": messages, "stream": True}, **({"model": model} if model else {}), **extra)
        rid, said, got, tries, resuming, started = uuid.uuid4().hex, "", 0, 0, False, time.monotonic()
        body["gink_resume"] = rid
        while True:
            try:
                if resuming:
                    ctx = self._http.stream("GET", f"{self.base_url}/chat/completions/resume/{rid}", params={"from": got},
                                            headers=self._headers())
                else:
                    ctx = self._http.stream("POST", self.base_url + "/chat/completions", json=body, headers=self._headers())
                with ctx as r:
                    if resuming and r.status_code == 404:          # the server restarted: the rest, from what's here
                        r.read()
                        rid, got, resuming = uuid.uuid4().hex, 0, False
                        body["gink_resume"], body["gink_resume_from"] = rid, said
                        continue
                    if r.status_code >= 400:
                        r.read()
                        if _waking(r):
                            raise httpx.TransportError(f"the server answered {r.status_code}")
                        try:
                            err = r.json().get("error") or {}
                        except ValueError:
                            err = {}
                        raise GinkAPIError(str(err.get("message") or r.text[:300]), r.status_code, err.get("code", ""))
                    for line in r.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        got += 1
                        data = line[5:].strip()
                        if data == "[DONE]":
                            return
                        try:
                            chunk = json.loads(data)
                        except ValueError:
                            continue
                        if chunk.get("error"):
                            e = chunk["error"] if isinstance(chunk["error"], dict) else {"message": str(chunk["error"])}
                            raise GinkAPIError(str(e.get("message") or "The AI service had a problem."), 0, str(e.get("code") or ""))
                        piece = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                        if piece:
                            said += piece
                            yield piece
                    raise httpx.RemoteProtocolError("the answer's stream ended early")
            except httpx.HTTPError as exc:
                if tries >= self.max_retries * 4 or time.monotonic() - started > max(self.retry_for, 900):
                    raise GinkAPIError(f"Couldn't reach Gink ({type(exc).__name__}).", 0, "network") from exc
                time.sleep(_pause(tries))
                tries += 1
                resuming = got > 0 or resuming

    def chat(self, message, model: str = "", system: str = "", **extra) -> str:
        """One answer. `message` is text or a full messages list. Live info (date, weather, rates...) is added by Gink.
        Gink's options, as keyword arguments: gink_web="auto" (open the links in the question -- pages, PDFs, posts
        and reels: their caption, what their picture shows -- and search the web when the answer needs it, like
        Gink's apps), gink_code=True (GitHub repositories in the question are
        read), gink_artifacts=True (finished things in titled blocks: artifacts()), gink_tasks=True ("every morning..."
        gets a ```schedule block: schedules_in()), gink_maps=True (```map blocks: maps()), gink_fit=True (a long
        conversation is fitted to the AI's limits -- earlier versions of an artifact left out, older turns folded
        into one message that keeps their details -- instead of a 413 "too large"), gink_continue=True (an answer cut off by its length goes on by itself, joined
        without repeats -- for long pages and documents), project="prj_..." (a Workspace project: the answer follows
        its instructions and reads its files and other chats)."""
        data = self._chat_data(message, model=model, system=system, **extra)
        return ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""

    def search(self, question: str, with_sources: bool = False):
        """An answer from the web, with its sources listed (official ones first). with_sources=True:
        {"answer": text, "sources": [{"title", "url", "host", "official", "icon"}]} -- icon: the site's real logo."""
        data = self._chat_data(question, model="gink-search")
        text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        if not with_sources:
            return text
        found = sources(text, self.base_url)
        hosts = {s["url"]: s for s in found}
        for s in data.get("sources") or []:                       # the server's own list, when it sent one
            if isinstance(s, dict) and s.get("url") in hosts:
                hosts[s["url"]].update(official=bool(s.get("official")), icon=s.get("icon") or hosts[s["url"]]["icon"])
        return {"answer": text, "sources": sorted(found, key=lambda s: 0 if s["official"] else 1)}

    def sources(self, text: str) -> list:
        """The sources under an answer's "Sources", each with its site's real logo (see gink.sources)."""
        return sources(text, self.base_url)

    def maps(self, text: str) -> list:
        """The maps in an answer (ask with gink_maps=True): see gink.maps."""
        return maps(text)

    def artifacts(self, text: str) -> list:
        """The finished things in an answer (ask with gink_artifacts=True): see gink.artifacts."""
        return artifacts(text)

    def schedules_in(self, text: str) -> list:
        """The schedules an answer offers (ask with gink_tasks=True): see gink.schedules_in."""
        return schedules_in(text)

    def geo(self, query: str, limit: int = 5) -> list:
        """Places by name or address (OpenStreetMap): [{"name", "display", "lat", "lon", "type", "map_url"}]."""
        r = self.request("GET", "/geo/search", params={"q": query, "limit": int(limit)})
        return [_Obj(p) for p in r.json().get("data", [])]

    def place_photo(self, name: str, lat: float, lon: float):
        """A picture of a place, like the ones on Gink's map cards (Wikipedia's, for the article about it):
        {"image", "title", "page", "credit"} -- or None when there's no picture of it."""
        try:
            return _Obj(self.request("GET", "/places/photo", params={"name": name, "lat": lat, "lon": lon}).json())
        except GinkAPIError as exc:
            if exc.status == 404:
                return None
            raise

    def see_screen(self, question: str = "", model: str = "", **extra) -> str:
        """Like Live screen view: an answer about what's on this computer's screen right now (Gink Pro)."""
        return self.see(screen_image(), question or "What's on my screen?", model=model, **extra)

    def see(self, photo, question: str = "", model: str = "", **extra) -> str:
        """An answer about a photo -- like the Live camera: Gink works out what it needs (reads text, finds what's
        wrong, solves sums...) and is careful with anything about health. photo: bytes, a file path or a data URL
        (JPEG, PNG, WebP or GIF). Looking at photos is part of Gink Pro."""
        content = [{"type": "text", "text": (question or "").strip() or "What's this?"},
                   {"type": "image_url", "image_url": {"url": image_data_url(photo)}}]
        return self.chat([{"role": "user", "content": content}], model=model, **extra)

    def watch(self, video, question: str = "", model: str = "", name: str = "", duration: float = 0.0, times=None,
              **extra) -> str:
        """An answer about a video, like the apps' (0.1.162): video is a file path (frames taken with ffmpeg) or a list of
        frames you took yourself (bytes, paths or data URLs, in order; give duration or times). Gink Pro."""
        if isinstance(video, (str, os.PathLike)) and not str(video).startswith("data:"):
            frames, times, duration = video_frames(str(video))
            name = name or os.path.basename(str(video))
        else:
            frames = list(video)
        content = video_parts(frames, question, name or "video", duration, times)
        return self.chat([{"role": "user", "content": content}], model=model, **extra)

    def image(self, prompt: str = "", idea: str = "", subject: str = "", style: str = "", aspect_ratio: str = "",
              photo=None) -> bytes:
        """An image (PNG/JPEG bytes). idea: a ready-made look (see image_ideas()), its subject = subject or prompt;
        style: "3d", "photo"... or your own words; aspect_ratio: "1:1", "16:9", "9:16", "4:3", "3:4";
        photo: bytes or a file path, to start from someone's own photo (use photos of people who agreed)."""
        import base64
        body = {"prompt": prompt}
        if idea:
            body.update(idea=idea, subject=subject or prompt)
        if style:
            body["style"] = style
        if aspect_ratio:
            body["aspect_ratio"] = aspect_ratio
        if photo is not None:
            raw = photo if isinstance(photo, (bytes, bytearray)) else open(photo, "rb").read()
            body["photo"] = base64.b64encode(bytes(raw)).decode("ascii")
        data = self.request("POST", "/images/generations", json=body).json()
        return base64.b64decode(data["data"][0]["b64_json"])

    def image_ideas(self) -> dict:
        """{"styles": [...], "ideas": [{"id": "statue", "title", "example_subject", ...}]} -- Media Studio's looks."""
        return self.request("GET", "/images/ideas").json()

    def status(self) -> dict:
        """Is Gink working right now? {"status": "ok" | "degraded" | "down" | "notice", "message", "components"}."""
        base = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
        return self._http.get(base + "/status", headers={"User-Agent": "gink-python"}).json()

    def export_account(self) -> bytes:
        """Everything Gink's server keeps for this account, as a ZIP (bytes). At most once every 10 minutes."""
        return self.request("GET", "/account/export.zip").content

    def models(self) -> list:
        return [m["id"] for m in self.request("GET", "/models").json().get("data", [])]

    def usage(self, days: int = 30) -> _Obj:
        """Settings > Usage (0.1.167): today's .used of .limit messages (.images_used of .images_limit), the .plan,
        when the count .resets_at (Unix time), and .days: {day, messages, images, songs} for each of the last `days`
        days (1-90), today last."""
        return _Obj(self.request("GET", "/usage", params={"days": int(days)}).json())

    def news(self) -> list:
        """Today's top stories from newsrooms around the world, each with its own video when it has one (0.1.166):
        story.video is {"kind": "youtube", "id"}, {"kind": "file", "url"} or {"kind": "embed", "url"}; story.spoken is
        what Gink reads for it."""
        return [_Obj(x) for x in self.request("GET", "/news").json().get("data", [])]

    def briefing(self, city: str = "", now=None, name: str = "", weather: bool = True, plans: bool = True,
                 news: bool = True, units: str = "") -> _Obj:
        """Your morning briefing (0.1.171), the same as in Gink's apps and on the web: the weather in `city`, today's
        plans from the tasks, reminders and events your Gink devices sync, and a headline. `now` is your local time
        (a datetime or ISO text; default: this computer's clock); units="f" gives Fahrenheit. -> .markdown, .spoken."""
        import datetime as _dt
        when = now if now is not None else _dt.datetime.now()
        body = {"city": city, "name": name, "now": when.isoformat(timespec="seconds") if hasattr(when, "isoformat") else str(when),
                "weather": bool(weather), "plans": bool(plans), "news": bool(news)}
        if units:
            body["units"] = units
        return _Obj(self.request("POST", "/briefing", json=body).json())

    def research(self, query: str, kinds=None, limit: int = 0) -> list:
        """Research beyond the open web (0.1.172): scholarly papers, preprints, medicine, books, a GitHub repository's
        commit history, openly licensed pictures and sounds, development data and public figures. kinds: any of
        "papers", "preprints", "medicine", "books", "code", "media", "people", "data" (none: chosen by the query's
        words). Each record: .title, .url, .authors, .date, .summary, .source, .license (name, url), .relations."""
        body = {"query": query}
        if kinds:
            body["kinds"] = [kinds] if isinstance(kinds, str) else list(kinds)
        if limit:
            body["limit"] = int(limit)
        return [_Obj(x) for x in self.request("POST", "/research", json=body).json().get("data", [])]

    def research_sources(self) -> list:
        """The written register of the sources research uses: each one's terms and what they allow (0.1.172)."""
        return [_Obj(x) for x in self.request("GET", "/sources").json().get("data", [])]

    def chat_memory(self, messages: list, memory=None, title: str = "") -> _Obj:
        """A conversation's own memory (see client.memories.for_chat): summary, facts, system_message."""
        return self.memories.for_chat(messages, memory=memory, title=title)

    def read_file(self, file, name: str = "") -> str:
        """A file's text (see client.files.read): PDF, Word, Excel, PowerPoint, LibreOffice, text and code."""
        return self.files.read(file, name=name).text

    def read_link(self, url: str, look: bool = True, listen: bool = True) -> _Obj:
        """What one link is and says (see client.links.read): its site, kind ("reel", "video", "post", "PDF",
        "page"...), title, author, date, text (its caption), body (a page's words), seen (what its picture shows)..."""
        return _Obj(self.links.read(url, look=look, listen=listen)["links"][0])


class _Interactions:
    def __init__(self, client: Client):
        self.c = client

    def create(self, input: str, agent: str = "gink-agent", environment: str = "remote", previous_interaction_id: str = "",
               background: bool = False, stream: bool = False, max_steps: int = 30, tools: Optional[list] = None,
               webhook_url: str = "", notify_email: bool = False, project: str = "", effort: str = "",
               review: bool = True):
        """Run the managed agent. Returns an Interaction -- or, with stream=True, an iterator of live Events.
        tools: any of "files", "web_search", "calculate", "code" (code: when the server runs code); project: a Workspace
        project's id (its instructions, files and chats); effort: "auto" (default: high to plan and to check, medium in
        between), "low", "medium" or "high"; review=False: no check of the answer against the task before it's given."""
        body = {"agent": agent, "input": input, "max_steps": max_steps, "background": bool(background), "stream": bool(stream)}
        if project:
            body["project"] = project
        if effort:
            body["effort"] = effort
        if not review:
            body["review"] = False
        if previous_interaction_id:
            body["previous_interaction_id"] = previous_interaction_id
        if environment and not previous_interaction_id:
            body["environment"] = environment
        if tools is not None:
            body["tools"] = list(tools)
        if webhook_url:
            body["webhook_url"] = webhook_url
        if notify_email:
            body["notify_email"] = True
        if stream:
            return self._stream(body)
        return Interaction(self.c.request("POST", "/interactions", json=body).json())

    def _stream(self, body) -> Iterator[Event]:
        """Live events. A dropped connection (0.1.173): the run goes on on the server, and its events pick up from the
        last step that arrived (/interactions/{id}/events?after=N); before its id is known, the start is sent again
        with the same Idempotency-Key -- the same run."""
        key, iid, steps, tries, started = uuid.uuid4().hex, "", 0, 0, time.monotonic()
        while True:
            try:
                if iid:
                    ctx = self.c._http.stream("GET", f"{self.c.base_url}/interactions/{iid}/events", params={"after": steps},
                                              headers=self.c._headers())
                else:
                    ctx = self.c._http.stream("POST", self.c.base_url + "/interactions", json=body,
                                              headers=dict(self.c._headers(), **{"Idempotency-Key": key}))
                with ctx as r:
                    if r.status_code >= 400:
                        r.read()
                        if _waking(r):
                            raise httpx.TransportError(f"the server answered {r.status_code}")
                        raise GinkAPIError(r.text[:300], r.status_code)
                    kind = ""
                    for line in r.iter_lines():
                        if line.startswith("event: "):
                            kind = line[7:].strip()
                        elif line.startswith("data: "):
                            data = json.loads(line[6:])
                            if kind == "status":
                                iid = data.get("id") or iid
                            elif kind == "step":
                                steps += 1
                            yield Event(type=kind, data=Interaction(data) if kind == "done" else _Obj(data))
                            if kind == "done":
                                return
                    raise httpx.RemoteProtocolError("the run's events ended early")
            except httpx.HTTPError as exc:
                if tries >= self.c.max_retries * 4 or time.monotonic() - started > 1800:
                    raise GinkAPIError(f"Couldn't reach Gink ({type(exc).__name__}).", 0, "network") from exc
                time.sleep(_pause(tries))
                tries += 1

    def events(self, interaction_id: str, after: int = 0) -> Iterator[Event]:
        """A run's live events again, from step `after` on (0.1.173): for a run started elsewhere, or in the background."""
        with self.c._http.stream("GET", f"{self.c.base_url}/interactions/{interaction_id}/events", params={"after": int(after)},
                                 headers=self.c._headers()) as r:
            if r.status_code >= 400:
                r.read()
                raise GinkAPIError(r.text[:300], r.status_code)
            kind = ""
            for line in r.iter_lines():
                if line.startswith("event: "):
                    kind = line[7:].strip()
                elif line.startswith("data: "):
                    data = json.loads(line[6:])
                    yield Event(type=kind, data=Interaction(data) if kind == "done" else _Obj(data))

    def get(self, interaction_id: str) -> Interaction:
        return Interaction(self.c.request("GET", f"/interactions/{interaction_id}").json())

    def cancel(self, interaction_id: str) -> Interaction:
        return Interaction(self.c.request("POST", f"/interactions/{interaction_id}/cancel").json())

    def wait(self, interaction_id: str, every: float = 1.5, timeout: float = 1800) -> Interaction:
        """For background interactions: check until it's no longer running."""
        end = time.time() + timeout
        while True:
            it = self.get(interaction_id)
            if it.status != "running" or time.time() > end:
                return it
            time.sleep(every)


class Environment(_Obj):
    """A persistent workspace (a Gink Genie project). env.files, env.upload(path, data), env.download(path),
    env.import_zip("project.zip") (a whole project, any size up to an upload's -- 0.1.175)."""

    def __init__(self, data: dict, client: Client):
        super().__init__(data)
        self._c = client

    def upload(self, path: str, data) -> "Environment":
        content = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        self.update(self._c.request("PUT", f"/environments/{self['id']}/files/{path}", content=content).json())
        return self

    def download(self, path: str) -> bytes:
        return self._c.request("GET", f"/environments/{self['id']}/files/{path}").content

    def import_zip(self, file, on_progress=None) -> _Obj:
        """A whole project into this environment (0.1.175): a ZIP (a path, bytes or an open file -- any size up to an
        upload's, sent from the disk in parts), unpacked on the server -> {"imported": [paths], "skipped": [why]}."""
        up = self._c.uploads.create(file, "" if not isinstance(file, (bytes, bytearray)) else "project.zip",
                                    on_progress=on_progress)
        out = self._c.request("POST", f"/environments/{self['id']}/import", json={"upload_id": up.id}).json()
        self.update(out.get("environment") or {})
        return _Obj(out)

    def check(self) -> _Obj:
        """The whole environment checked (nothing runs): .ok, .problems, .missing, .broken, .fix_request --
        give fix_request to client.interactions.create(input=..., environment=env.id) to fix them all."""
        return _Obj(self._c.request("GET", f"/environments/{self['id']}/check").json())

    def refresh(self) -> "Environment":
        self.update(self._c.request("GET", f"/environments/{self['id']}").json())
        return self

    def delete(self) -> None:
        self._c.request("DELETE", f"/environments/{self['id']}")


class _Environments:
    def __init__(self, client: Client):
        self.c = client

    def create(self, name: str = "Agent environment") -> Environment:
        return Environment(self.c.request("POST", "/environments", json={"name": name}).json(), self.c)

    def list(self) -> list:
        return [Environment(e, self.c) for e in self.c.request("GET", "/environments").json().get("data", [])]

    def get(self, environment_id: str) -> Environment:
        return Environment(self.c.request("GET", f"/environments/{environment_id}").json(), self.c)


class _Schedules:
    """Scheduled agents: client.schedules.create(input="Update report.md with today's news", every="daily", at="08:00")."""

    def __init__(self, client: Client):
        self.c = client

    def create(self, input: str, every: str = "daily", at: str = "08:00", timezone: str = "", environment: str = "remote",
               tools: Optional[list] = None, webhook_url: str = "", notify_email: bool = False) -> _Obj:
        body = {"input": input, "every": every, "at": at, "environment": environment}
        if webhook_url:
            body["webhook_url"] = webhook_url
        if notify_email:
            body["notify_email"] = True
        if timezone:
            body["timezone"] = timezone
        if tools is not None:
            body["tools"] = list(tools)
        return _Obj(self.c.request("POST", "/schedules", json=body).json())

    def list(self) -> list:
        return [_Obj(s) for s in self.c.request("GET", "/schedules").json().get("data", [])]

    def run(self, schedule_id: str) -> _Obj:
        return _Obj(self.c.request("POST", f"/schedules/{schedule_id}/run").json())

    def pause(self, schedule_id: str) -> _Obj:
        return _Obj(self.c.request("PATCH", f"/schedules/{schedule_id}", json={"enabled": False}).json())

    def resume(self, schedule_id: str) -> _Obj:
        return _Obj(self.c.request("PATCH", f"/schedules/{schedule_id}", json={"enabled": True}).json())

    def delete(self, schedule_id: str) -> None:
        self.c.request("DELETE", f"/schedules/{schedule_id}")


class _Tasks:
    """Scheduled tasks for your account: at its time Gink does the task by itself (searching the web as it needs) and
    the result lands in the task's own chat in your Gink apps -- and by email with notify_email=True.

        task = client.tasks.create("Give me the three biggest news stories, with sources", every="daily", at="08:00")
        client.tasks.run(task.id).text            # now, and wait for the result
        client.tasks.get(task.id).results         # [{"text", "created"}], newest last

    every: once (date="YYYY-MM-DD"), hourly (Gink Pro), daily, weekdays, weekly (day="monday"), monthly (day=1..31).
    The time is your computer's time zone unless you pass timezone="Europe/Paris"."""

    def __init__(self, client: Client):
        self.c = client

    def create(self, task: str, every: str = "daily", at: str = "08:00", title: str = "", day=None, date: str = "",
               timezone: str = "", notify_email: bool = False) -> _Obj:
        body = {"task": task, "every": every, "at": at}
        for k, v in (("title", title), ("day", day), ("date", date), ("timezone", timezone)):
            if v not in (None, ""):
                body[k] = v
        if notify_email:
            body["notify_email"] = True
        return _Obj(self.c.request("POST", "/tasks", json=body).json())

    def list(self) -> list:
        return [_Obj(t) for t in self.c.request("GET", "/tasks").json().get("data", [])]

    def get(self, task_id: str, results: int = 5) -> _Obj:
        return _Obj(self.c.request("GET", f"/tasks/{task_id}", params={"results": int(results)}).json())

    def update(self, task_id: str, **fields) -> _Obj:
        """Change a task: title, task, every, at, day, date, timezone, notify_email, enabled."""
        return _Obj(self.c.request("PATCH", f"/tasks/{task_id}", json=fields).json())

    def pause(self, task_id: str) -> _Obj:
        return self.update(task_id, enabled=False)

    def resume(self, task_id: str) -> _Obj:
        return self.update(task_id, enabled=True)

    def run(self, task_id: str, wait: bool = True) -> _Obj:
        """Run it now. wait=True: {"status", "text", "task"} once it's done (a minute or so)."""
        return _Obj(self.c.request("POST", f"/tasks/{task_id}/run", json={"wait": bool(wait)}).json())

    def delete(self, task_id: str) -> None:
        self.c.request("DELETE", f"/tasks/{task_id}")


class _Webhooks:
    """The secret Gink signs webhooks with (Gink-Signature header). Keep it on your server."""

    def __init__(self, client: Client):
        self.c = client

    def secret(self) -> str:
        return self.c.request("GET", "/webhooks/secret").json()["secret"]

    def rotate(self) -> str:
        return self.c.request("POST", "/webhooks/secret/rotate").json()["secret"]


def verify_webhook(body: bytes, signature: str, secret: str, tolerance: int = 300) -> dict:
    """Check a webhook really came from Gink, then return its JSON. `body`: the raw request body (bytes, exactly as
    received); `signature`: the Gink-Signature header. Raises GinkAPIError if it doesn't match or is too old."""
    import hashlib
    import hmac
    parts = dict(p.split("=", 1) for p in str(signature or "").split(",") if "=" in p)
    try:
        ts = int(parts.get("t", ""))
    except ValueError:
        raise GinkAPIError("Bad Gink-Signature header.", 400, "bad_signature")
    if abs(time.time() - ts) > tolerance:
        raise GinkAPIError("The webhook is too old (or the clocks differ).", 400, "stale_signature")
    raw = body if isinstance(body, (bytes, bytearray)) else str(body).encode()
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + bytes(raw), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, parts.get("v1", "")):
        raise GinkAPIError("The webhook's signature doesn't match.", 400, "bad_signature")
    return json.loads(raw)


class _Memories:
    """What Gink remembers about you -- the same memories as your apps and the web app.
    client.memories.add("I live in Nairobi") -- a single fact said again (a new city, a new number) replaces the old one."""

    def __init__(self, client: Client):
        self.c = client

    def list(self) -> list:
        return [_Obj(m) for m in self.c.request("GET", "/memories").json().get("data", [])]

    def add(self, text: str) -> _Obj:
        return _Obj(self.c.request("POST", "/memories", json={"text": text}).json())

    def forget(self, memory_id: str) -> None:
        self.c.request("DELETE", f"/memories/{memory_id}")

    def update(self, memory_id: str, text: str) -> _Obj:
        """New words for a memory (0.1.167), like editing it in Settings > Memory: it keeps its id, and the change
        reaches your apps and the web app on their next sync."""
        return _Obj(self.c.request("PATCH", f"/memories/{memory_id}", json={"text": text}).json())

    def suggest(self, text: str, sensitive: bool = False):
        """A lasting fact in `text` worth offering to remember ("I live in Nairobi"), or None. Saves nothing.
        sensitive=True also considers health, religion and other sensitive topics (never for teens' accounts)."""
        return self.c.request("POST", "/memories/suggest", json={"text": text, "sensitive": bool(sensitive)}).json().get("fact")

    def generate(self, messages: list, save: bool = True, sensitive: bool = False) -> list:
        """"Generate memory from chats": the lasting facts in a conversation (a messages list, like chat's), picked by
        Gink's AI -- at most 5, saved to memory unless save=False. Returns the saved memories (or, with save=False,
        [{"text"}])."""
        body = {"messages": list(messages), "save": bool(save), "sensitive": bool(sensitive)}
        return [_Obj(m) for m in self.c.request("POST", "/memories/generate", json=body).json().get("data", [])]

    def for_chat(self, messages: list, memory=None, title: str = "") -> _Obj:
        """A conversation's OWN memory (0.1.166) -- not about you, about one chat: what it's about, what was decided,
        what was made, what's still to do. Send .system_message with the chat once older messages no longer fit;
        pass the last memory back (memory=...) with the newest messages to bring it up to date. Nothing is saved."""
        body = {"messages": list(messages)}
        if memory:
            body["memory"] = dict(memory)
        if title:
            body["title"] = str(title)
        return _Obj(self.c.request("POST", "/chat/memory", json=body).json())

    def import_prompt(self) -> str:
        """What to ask your other AI assistant so it lists what it remembers about you (then use import_text)."""
        return self.c.request("GET", "/memories/import-prompt").json().get("prompt", "")

    def import_text(self, text: str, sensitive: bool = False) -> _Obj:
        """"Import memory from other AI providers": another assistant's answer to import_prompt(), one fact per line,
        added to memory. {"data": [saved memories], "skipped", "skipped_sensitive", "memory_full"}."""
        return _Obj(self.c.request("POST", "/memories/import", json={"text": str(text), "sensitive": bool(sensitive)}).json())


class _Batches:
    """Many chat requests at once, answered in the background (up to 100):
    batch = client.batches.create(["Summarise ...", "Translate ..."]); client.batches.wait(batch.id); client.batches.results(batch.id)"""

    def __init__(self, client: Client):
        self.c = client

    def create(self, requests: list, name: str = "", model: str = "") -> _Obj:
        """requests: prompts (strings), message lists, or {"custom_id", "body": {chat request}} items."""
        items = []
        for i, r in enumerate(requests):
            if isinstance(r, dict) and "body" in r:
                items.append({"custom_id": str(r.get("custom_id") or f"request-{i + 1}"), "body": r["body"]})
                continue
            messages = r if isinstance(r, list) else [{"role": "user", "content": str(r)}]
            items.append({"custom_id": f"request-{i + 1}", "body": dict({"messages": messages}, **({"model": model} if model else {}))})
        body = {"requests": items}
        if name:
            body["name"] = name
        return _Obj(self.c.request("POST", "/batches", json=body).json())

    def get(self, batch_id: str) -> _Obj:
        return _Obj(self.c.request("GET", f"/batches/{batch_id}").json())

    def list(self) -> list:
        return [_Obj(b) for b in self.c.request("GET", "/batches").json().get("data", [])]

    def cancel(self, batch_id: str) -> _Obj:
        return _Obj(self.c.request("POST", f"/batches/{batch_id}/cancel").json())

    def results(self, batch_id: str) -> list:
        """[{"custom_id", "response" | "error"}], one per request (JSON Lines on the server)."""
        import json as _json
        text = self.c.request("GET", f"/batches/{batch_id}/results").text
        return [_Obj(_json.loads(line)) for line in text.splitlines() if line.strip()]

    def wait(self, batch_id: str, every: float = 2.0, timeout: float = 3600) -> _Obj:
        start = time.time()
        while True:
            b = self.get(batch_id)
            if b["status"] in ("completed", "failed", "cancelled", "expired") or time.time() - start > timeout:
                return b
            time.sleep(every)


class _Audio:
    """Voice messages in your own app: client.audio.transcribe("note.m4a") and client.audio.speech("Hello")."""

    def __init__(self, client: Client):
        self.c = client

    def transcribe(self, audio, filename: str = "", language: str = "") -> str:
        """Speech to text in any language. audio: a file path or bytes (WAV, WebM, OGG, M4A/MP4, MP3, FLAC)."""
        if isinstance(audio, (bytes, bytearray)):
            raw, name = bytes(audio), filename or "speech.wav"
        else:
            raw, name = open(str(audio), "rb").read(), filename or os.path.basename(str(audio))
        data = {"language": language} if language else {}
        r = self.c.request("POST", "/audio/transcriptions", files={"file": (name, raw)}, data=data)
        return r.json().get("text", "")

    def speech(self, text: str, voice: str = "", speed: str = "", format: str = "") -> bytes:
        """Gink's natural voice: audio bytes (voice: e.g. "Female (Jenny)"; speed: "slow" or "fast"; format: "wav"
        (the default), "mp3", "opus" (a voice note, Ogg), "aac" or "flac" -- 0.1.172)."""
        body = {"input": text}
        if voice:
            body["voice"] = voice
        if speed:
            body["speed"] = speed
        if format:
            body["response_format"] = format
        return self.c.request("POST", "/audio/speech", json=body).content


class FileResult(_Obj):
    """A file Gink changed, converted or made (0.1.170): .bytes is the file, .save(path) writes it."""

    @property
    def bytes(self) -> bytes:
        return base64.b64decode(self.get("data") or "")

    def save(self, path: str = "") -> str:
        """Write the file (to path, or its own name here) -> where it went."""
        path = path or self.get("name") or "gink-file"
        with open(path, "wb") as f:
            f.write(self.bytes)
        return path


class _Files:
    """Files of every kind: read like attachments in Gink's apps (0.1.165) -- and changed in their own format,
    converted and made (0.1.170): client.files.edit("report.docx", "replace 2025 with 2026 everywhere").save()."""

    def __init__(self, client: Client):
        self.c = client

    @staticmethod
    def _load(file, name: str = ""):
        if isinstance(file, (bytes, bytearray)):
            return bytes(file), name or "file"
        with open(str(file), "rb") as f:
            raw = f.read()
        return raw, name or os.path.basename(str(file))

    def read(self, file, name: str = "", on_progress=None) -> _Obj:
        """file: a path or bytes (name says what it is: "plan.pptx") -> {"name", "kind", "text", "characters", "pages",
        "slides", "note", "view"}. PDF (every page), Word, Excel (every sheet, row by row, dates as dates), PowerPoint
        (every slide with its speaker notes), LibreOffice (.odt, .ods, .odp), RTF, EPUB, notebooks, emails, ZIP
        archives, text and code -- and since 0.1.173 any file: what it is and what can be read from it. A file over
        4 MB goes up in parts first (client.uploads) -- since 0.1.175 up to 2 GB, read from the disk piece by piece:
        a big file is read in pieces on the server too (an archive: its files in "entries", and "upload_id" to read
        any of them with client.uploads.entry). on_progress(sent, total) while it goes up. view: a document's parts
        numbered for edit()."""
        if not isinstance(file, (bytes, bytearray)) and os.path.getsize(str(file)) > UPLOAD_OVER:
            fname = name or os.path.basename(str(file))
            up = self.c.uploads.create(str(file), fname, on_progress=on_progress)
            return _Obj(self.c.request("POST", "/files/read", json={"upload_id": up.id, "name": fname}).json())
        raw, fname = self._load(file, name)
        if len(raw) > UPLOAD_OVER:
            up = self.c.uploads.create(raw, fname, on_progress=on_progress)
            return _Obj(self.c.request("POST", "/files/read", json={"upload_id": up.id, "name": fname}).json())
        return _Obj(self.c.request("POST", "/files/read", files={"file": (fname, raw)}).json())

    def edit(self, file, instruction: str = "", edits=None, name: str = "", context: str = "") -> FileResult:
        """The file changed in its own format, its look kept: Word, Excel, PowerPoint, LibreOffice, CSV, text and code,
        PDF (pages, form, details) and pictures. instruction: Gink's AI works out the changes (counts as a message);
        edits: the changes themselves, made exactly with no AI -- [{"op": "replace", "find", "with"}, {"op": "set",
        "at": "\u00b612" | "Budget!B4" | "S2\u00b63" | "L40", "text" | "value"}, ...]. -> FileResult with name, data,
        edited, changes, problems, summary (and answer, when the request was a question about the file)."""
        raw, fname = self._load(file, name)
        form = {}
        if instruction:
            form["instruction"] = instruction
        if edits is not None:
            form["edits"] = json.dumps(edits)
        if context:
            form["context"] = context
        if len(raw) > UPLOAD_OVER:                       # up in parts first (0.1.173)
            body = dict(form, upload_id=self.c.uploads.create(raw, fname).id, name=fname)
            if edits is not None:
                body["edits"] = edits
            return FileResult(self.c.request("POST", "/files/edit", json=body).json())
        return FileResult(self.c.request("POST", "/files/edit", files={"file": (fname, raw)}, data=form).json())

    def convert(self, file, to: str, name: str = "", sheet: str = "") -> FileResult:
        """A copy in another format: pdf, docx, pptx, md, txt, html (documents), xlsx, csv (tables), png, jpg, webp
        (pictures; a picture can become a pdf too)."""
        raw, fname = self._load(file, name)
        form = {"to": to}
        if sheet:
            form["sheet"] = sheet
        if len(raw) > UPLOAD_OVER:                       # up in parts first (0.1.173)
            body = dict(form, upload_id=self.c.uploads.create(raw, fname).id, name=fname)
            return FileResult(self.c.request("POST", "/files/convert", json=body).json())
        return FileResult(self.c.request("POST", "/files/convert", files={"file": (fname, raw)}, data=form).json())

    def make(self, format: str, title: str, content: str = "", rows=None) -> FileResult:
        """A new file: docx, pptx ("# Title", then a slide for each "## Heading"), pdf, md, html, txt or json from
        Markdown content -- or xlsx, csv from rows (a list of lists, the first one the headers)."""
        body = {"format": format, "title": title}
        if content:
            body["content"] = content
        if rows is not None:
            body["rows"] = rows
        return FileResult(self.c.request("POST", "/files/make", json=body).json())


class _Uploads:
    """Large files in parts (0.1.173): each part sent again by itself after a dropped connection, and an upload that
    stopped carries on from what the server has. client.uploads.create("talk.m4a") -> .id, for files.read/edit/convert
    (upload_id). An upload is deleted after an hour unused, or with delete().

    Since 0.1.175 any file up to 2 GB: read from the disk piece by piece (never whole in memory), in parts that grow
    on a fast line, and the same file sent again (after the program stopped) carries on where it stopped. An archive
    (ZIP, JAR, APK, TAR, .tar.gz...) can then be looked into: entries() lists its files, entry() reads one, download()
    saves one."""

    def __init__(self, client: Client):
        self.c = client

    def create(self, file, name: str = "", mime: str = "", on_progress=None) -> _Obj:
        """file: a path, bytes or an open binary file. on_progress(sent, total) after each part."""
        import io as _io
        if isinstance(file, (bytes, bytearray)):
            src, size, fname, stamp, own = _io.BytesIO(bytes(file)), len(file), name or "file", 0, True
        elif hasattr(file, "read"):
            src, own = file, False
            here = src.tell()
            size = src.seek(0, 2) - here
            src.seek(here)
            fname, stamp = name or os.path.basename(str(getattr(file, "name", "") or "file")), 0
        else:
            path = str(file)
            src, size, own = open(path, "rb"), os.path.getsize(path), True
            fname, stamp = name or os.path.basename(path), int(os.path.getmtime(path))
        start = src.tell()
        try:
            up = _Obj(self.c.request("POST", "/uploads", json={"name": fname, "size": size, "mime": mime,
                                                               "fingerprint": f"{fname}|{size}|{stamp}"}).json())
            at, part = int(up.get("received") or 0), UPLOAD_PART
            top = min(UPLOAD_PART_MAX, int(up.get("max_chunk") or UPLOAD_PART_MAX))
            while at < size:
                src.seek(start + at)
                data = src.read(min(part, size - at))
                began = time.monotonic()
                try:
                    up = _Obj(self.c.request("PUT", f"/uploads/{up.id}", params={"offset": at}, content=data,
                                             idempotency_key=f"{up.id}-{at}").json())
                except GinkAPIError as exc:
                    if exc.status == 413 and part > 256 * 1024:  # an older server takes smaller parts
                        part = top = max(256 * 1024, part // 2)
                        continue
                    if exc.status != 409:                # not "send it from where the server is": a real problem
                        raise
                    up = self.get(up.id)
                took = time.monotonic() - began
                if took < 1.5 and part < top:            # a fast line: bigger parts; a slow one: smaller
                    part = min(top, part * 2)
                elif took > 8 and part > 256 * 1024:
                    part = max(256 * 1024, part // 2)
                at = int(up.get("received") or 0)
                if on_progress:
                    on_progress(at, size)
            return up
        finally:
            if own:
                src.close()

    def get(self, upload_id: str) -> _Obj:
        """-> {id, name, size, received, complete, expires}"""
        return _Obj(self.c.request("GET", f"/uploads/{upload_id}").json())

    def delete(self, upload_id: str) -> None:
        self.c.request("DELETE", f"/uploads/{upload_id}")

    def entries(self, upload_id: str, prefix: str = "", mentioned: str = "", limit: int = 0, offset: int = 0) -> _Obj:
        """An archive's files -> {"format": "zip" | "tar", "data": [{"path", "size", "packed"}], "total", "truncated",
        "has_more"}. prefix: one folder's; mentioned: the files a message names ("what does src/app.py do?")."""
        body = {k: v for k, v in (("prefix", prefix), ("mentioned", mentioned), ("limit", limit), ("offset", offset)) if v}
        return _Obj(self.c.request("POST", f"/uploads/{upload_id}/entries", json=body).json())

    def entry(self, upload_id: str, path: str) -> _Obj:
        """One file from inside an archive, read the way Gink reads any file -> {"name", "path", "kind", "text", "note",
        "size"} (a picture: data_url)."""
        return _Obj(self.c.request("POST", f"/uploads/{upload_id}/entry", json={"path": path}).json())

    def download(self, upload_id: str, path: str = "", to: str = "") -> str:
        """One file from inside an archive (or, without path, the whole upload), saved as it is, piece by piece ->
        where it went (to, or its own name here)."""
        out = to or os.path.basename(path.rstrip("/")) or (self.get(upload_id).get("name") or "download")
        headers = dict(self.c._headers(), **{"Idempotency-Key": uuid.uuid4().hex})
        with self.c._http.stream("POST", self.c.base_url + f"/uploads/{upload_id}/download", json={"path": path},
                                 headers=headers) as r:
            if r.status_code >= 400:
                r.read()
                try:
                    err = r.json().get("error") or {}
                    msg, code = err.get("message") or r.text, err.get("code", "")
                except ValueError:
                    msg, code = r.text[:300], ""
                raise GinkAPIError(str(msg), r.status_code, code)
            with open(out, "wb") as f:
                for block in r.iter_bytes():
                    f.write(block)
        return out


class _Places:
    """Real places and what's known about them (0.1.174), from OpenStreetMap and Wikimedia (and Foursquare's ratings
    when the server has them -- never made up):
        found = client.places.nearby("pharmacies", near="Yaba, Lagos")    # or q="bars near Westlands", or lat=, lon=
        client.places.details(found.places)       # what each is, open now, hours, address, phone, website, photo
        client.places.map_url(found)               # the full map in a browser"""
    KINDS = ("food", "cafe", "bar", "shop", "market", "museum", "sight", "park", "beach", "hotel", "transport", "health",
             "pharmacy", "hospital", "school", "worship", "money", "fuel")
    WORDS = {"restaurant": "food", "restaurants": "food", "food": "food", "cafes": "cafe", "café": "cafe", "cafés": "cafe",
             "coffee": "cafe", "bars": "bar", "pubs": "bar", "shops": "shop", "stores": "shop", "markets": "market",
             "museums": "museum", "sights": "sight", "parks": "park", "beaches": "beach", "hotels": "hotel",
             "stations": "transport", "pharmacies": "pharmacy", "hospitals": "hospital", "clinics": "hospital",
             "schools": "school", "mosques": "worship", "churches": "worship", "atm": "money", "atms": "money",
             "banks": "money", "bank": "money", "fuel": "fuel", "gas": "fuel"}

    def __init__(self, client: Client):
        self.c = client

    def nearby(self, what: str = "", near: str = "", lat: Optional[float] = None, lon: Optional[float] = None,
               q: str = "", limit: int = 8, radius: int = 0, order: str = "") -> _Obj:
        """Real places of a kind somewhere, nearest first (order="notable": the best-known first) -> {"title", "places":
        [{"name", "lat", "lon", "kind", "label", "ref", "distance", "address", "hours", "open_now", "open_text", ...}],
        "center", "source"}. what: "pharmacies", "bar", ... -- or q: the whole question."""
        kind = str(what or "").strip().lower()
        kind = kind if kind in self.KINDS else self.WORDS.get(kind, "")
        params = {"limit": int(limit)}
        if what and not kind:                         # words the server reads itself: "vegan places to eat"
            q = q or (f"{what} near {near}" if near else str(what))
        for k, v in (("kind", kind if not q else ""), ("near", near if not q else ""), ("q", q), ("lat", lat), ("lon", lon),
                     ("radius", int(radius) if radius else None), ("order", order)):
            if v not in (None, ""):
                params[k] = v
        j = self.c.request("GET", "/places/nearby", params=params).json()
        return _Obj(dict(j, places=[_Obj(p) for p in j.get("data", [])]))

    def details(self, places) -> list:
        """Everything known about up to 10 places ({"name", "lat", "lon", "ref"?} -- e.g. nearby()'s places or a map's
        from maps()): kind and label, rating (rating_scale, ratings, rating_source), hours, week, open_now, open_text,
        address, phone, website, photo with photo_credit, links."""
        keep = []
        for p in list(places or [])[:10]:
            p = dict(p)
            item = {"name": p.get("name") or p.get("query"), "lat": p.get("lat"), "lon": p.get("lon")}
            if p.get("ref"):
                item["ref"] = p["ref"]
            keep.append(item)
        return [_Obj(x) for x in self.c.request("POST", "/places/details", json={"places": keep}).json().get("data", [])]

    def map_url(self, places, title: str = "") -> str:
        """The full map in a browser, with these places (see gink.map_url)."""
        return map_url(places, title, self.c.base_url)


class _Websites:
    """Websites Gink hosts (0.1.165): client.websites.create("A page for my bakery in Accra, with opening hours")."""

    def __init__(self, client: Client):
        self.c = client

    def create(self, prompt: str) -> _Obj:
        """A website made from a description -> {"id", "title", "url"} (counts as a message)."""
        return _Obj(self.c.request("POST", "/websites", json={"prompt": prompt}).json())

    def publish(self, html: str, title: str = "") -> _Obj:
        """Your own HTML published as a website (no outside scripts, no password fields) -> {"id", "title", "url"}."""
        body = {"html": html}
        if title:
            body["title"] = title
        return _Obj(self.c.request("POST", "/websites/publish", json=body).json())

    def edit(self, site_id: str, instruction: str) -> _Obj:
        """A website changed by an instruction ("make the header green") -> {"id", "title", "url"}."""
        return _Obj(self.c.request("POST", f"/websites/{site_id}/edit", json={"instruction": instruction}).json())

    def list(self) -> list:
        return [_Obj(x) for x in self.c.request("GET", "/websites").json().get("sites", [])]

    def get(self, site_id: str) -> _Obj:
        """One website, with its HTML."""
        return _Obj(self.c.request("GET", f"/websites/{site_id}").json())

    def delete(self, site_id: str) -> None:
        self.c.request("DELETE", f"/websites/{site_id}")


class _Projects:
    """The Workspace's projects (0.1.169), the same as in Gink's apps: client.projects.create("Kyoto in April",
    kind="travel"), .add_file(id, "notes.pdf"), then client.chat("Plan day two", project=id)."""

    def __init__(self, client: Client):
        self.c = client

    def list(self) -> list:
        """Every project, newest first, with its files (names and sizes) and chats."""
        return [_Obj(x) for x in self.c.request("GET", "/projects").json().get("data", [])]

    def kinds(self) -> list:
        """What a project can be for: id, label, emoji, colour, blurb, starter instructions and ideas to ask."""
        return [_Obj(x) for x in self.c.request("GET", "/projects/kinds").json().get("data", [])]

    def create(self, name: str, kind: str = "general", instructions: Optional[str] = None, pinned: bool = False) -> _Obj:
        """A new project; instructions left out: the kind's own (pass "" for none)."""
        body = {"name": name, "kind": kind, "pinned": bool(pinned)}
        if instructions is not None:
            body["instructions"] = instructions
        return _Obj(self.c.request("POST", "/projects", json=body).json())

    def get(self, project_id: str) -> _Obj:
        return _Obj(self.c.request("GET", f"/projects/{project_id}").json())

    def update(self, project_id: str, **fields) -> _Obj:
        """name=, kind=, instructions=, pinned=."""
        body = {k: v for k, v in fields.items() if k in ("name", "kind", "instructions", "pinned") and v is not None}
        return _Obj(self.c.request("PATCH", f"/projects/{project_id}", json=body).json())

    def delete(self, project_id: str) -> _Obj:
        """Its chats stay (back in Recents) -> {"deleted": true, "chats_kept": n}."""
        return _Obj(self.c.request("DELETE", f"/projects/{project_id}").json())

    def add_file(self, project_id: str, file=None, name: str = "", text: Optional[str] = None) -> _Obj:
        """A file Gink reads in the project's chats: a path or bytes (PDF, Word, Excel, PowerPoint, text, code -- read
        like attachments), or text= with a name."""
        if text is not None:
            return _Obj(self.c.request("POST", f"/projects/{project_id}/files", json={"name": name or "Notes.md", "text": text}).json())
        if isinstance(file, (bytes, bytearray)):
            raw, fname = bytes(file), name or "file.txt"
        else:
            with open(str(file), "rb") as f:
                raw = f.read()
            fname = name or os.path.basename(str(file))
        return _Obj(self.c.request("POST", f"/projects/{project_id}/files", files={"file": (fname, raw)}).json())

    def file(self, project_id: str, name: str) -> str:
        """A project file's text."""
        return self.c.request("GET", f"/projects/{project_id}/files/{name}").json().get("text", "")

    def remove_file(self, project_id: str, name: str) -> None:
        self.c.request("DELETE", f"/projects/{project_id}/files/{name}")


class _Code:
    """Code run in Gink's WebAssembly sandbox (0.1.169) -- no internet, files read-only at /work, time and memory
    limits: client.code.run("print(sum(range(10)))"). GinkAPIError code "code_not_enabled" until the server runs code."""

    def __init__(self, client: Client):
        self.c = client

    def runtimes(self) -> _Obj:
        """{"enabled", "languages": [{"id", "name"}], "limits"}."""
        return _Obj(self.c.request("GET", "/code/runtimes").json())

    def run(self, code: str, language: str = "python", stdin: str = "", files: Optional[dict] = None,
            environment: str = "", timeout: float = 10) -> _Obj:
        """-> {"exit_code", "stdout", "stderr", "timed_out", "out_of_memory", "truncated", "duration_ms"} (counts as a
        message). files: {"data.csv": "a,b\n1,2"}; environment: an agent environment's id (its files)."""
        body = {"code": code, "language": language, "timeout": timeout}
        if stdin:
            body["stdin"] = stdin
        if files:
            body["files"] = dict(files)
        if environment:
            body["environment"] = environment
        return _Obj(self.c.request("POST", "/code/run", json=body).json())


class _Links:
    """Links, opened by Gink (0.1.164): client.links.read("https://www.facebook.com/reel/2322629778521786")."""

    def __init__(self, client: Client):
        self.c = client

    def read(self, url=None, urls=None, text: str = "", look: bool = True, listen: bool = True) -> _Obj:
        """One link (url), a few (urls, up to 3) or every link in a message (text) -> {"links": [...], "for_ai": "..."}.
        Each link: url, site, kind ("reel", "video", "short video", "post", "song", "PDF", "picture", "page"...), title,
        author, date, seconds, stats ({"views", "likes", ...}), text (its caption or description), body (a page's or a
        PDF's words), seen (what its picture shows -- Gink looked), heard (what's said in an audio or video file),
        note (what couldn't be opened, and why) -- or error. for_ai: the same links as the note Gink's chat gives the
        AI (data between markers). look=False: pictures aren't looked at; listen=False: audio and video aren't heard."""
        body = {"look": bool(look), "listen": bool(listen)}
        if isinstance(url, (list, tuple)):
            urls, url = list(url), None
        if url:
            body["url"] = str(url)
        if urls:
            body["urls"] = [str(u) for u in urls]
        if text:
            body["text"] = str(text)
        data = self.c.request("POST", "/links/read", json=body).json()
        return _Obj(links=[_Obj(x) for x in data.get("links", [])], for_ai=data.get("for_ai", ""))


class _Workspace:
    """Your workspace (a hospital, school or business). Admins of one in healthcare mode also get its safety report:
    counts only -- patient details removed or stopped, photos checked -- never words."""

    def __init__(self, client: Client):
        self.c = client

    def get(self) -> _Obj:
        """{"workspace": {"id", "name", "healthcare", "patient_details": "remove" | "stop"} or None, "role", "status"}"""
        return _Obj(self.c.request("GET", "/workspace").json())

    def safety(self, days: int = 30) -> _Obj:
        """{"totals": {"patient_details_removed", "patient_details_stopped", "photo_checked"}, "by_day", "by_person",
        "by_feature"} for the last `days` days (admins only)."""
        return _Obj(self.c.request("GET", "/workspace/safety", params={"days": int(days)}).json())
