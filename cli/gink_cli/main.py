"""
gink -- Gink in your terminal (the Gink Developer API, OpenAI-compatible).

    gink "question"                 one answer, streamed
    gink                            a chat (type /help inside)
    cat file | gink "summarise"     send a file's text with the question
    gink -s "question"              search the web (answers list their sources)
    gink --save-artifacts [DIR] "make a pomodoro timer page"   the finished things in the answer, saved as files
    gink --schedule "every morning at 8, the top news"        make the scheduled tasks the answer offers
                                    (links in a question are read and the web searched when needed: --no-auto turns it off)
    gink see PHOTO ["question"]     about a photo: Gink reads it, finds what's wrong, solves it... (Gink Pro)
    gink watch VIDEO ["question"]   about a video: a few frames, in order, taken with ffmpeg (Gink Pro)
    gink read URL ["question"]      a link, opened: a page, a PDF, a post or a reel -- who posted it, its caption,
                                    what its picture shows (with a question: the answer, from the link)
    gink read FILE ["question"]     a file's text: PDF, Word, Excel (every sheet), PowerPoint (every slide and its
                                    notes), LibreOffice, text and code (with a question: the answer, from the file);
                                    any file up to 2 GB -- a ZIP of a project, a database, a long log -- sent in parts
                                    and read in pieces; --files lists an archive's files, --entry PATH reads one
    gink edit FILE "change"         a file changed in its own format, its look kept -- Word, Excel, PowerPoint,
                                    LibreOffice, CSV, text and code, PDF pages and forms, pictures (-o OUT; default
                                    "NAME (edited).ext" next to it; --edits EDITS.json: exact edits, no AI)
    gink convert FILE FORMAT        a copy in another format: pdf, docx, pptx, xlsx, csv, md, txt, html, png, jpg, webp
    gink make FORMAT "title" [FILE|-]   a new Word, PowerPoint, PDF, Excel, CSV, Markdown or web page file from
                                    Markdown (a CSV for a spreadsheet's rows); -o OUT
    gink news                       today's top stories from newsrooms around the world, each with its own video
    gink briefing [--city "Accra, Ghana"] [--no-weather] [--no-news] [--no-plans] [--fahrenheit]
                                    your morning briefing: the weather, today's plans from your synced tasks, a headline
    gink site "description"         a website, made and hosted by Gink (its address printed)
    gink sites | site edit ID "change" | site get ID [FILE] | site publish FILE.html ["title"] | site rm ID
    gink --image "prompt" -o x.png  make an image
    gink agent "task"               a managed agent does it in a workspace that persists (--env ID, --continue,
                                    --project ID: it works inside that project; --effort low|medium|high; --no-review)
    gink projects                   your Workspace projects (the same as in Gink's apps), with their files and chats
    gink projects new "name" [--kind travel] [--instructions "..."] | show ID | rm ID | kinds
    gink projects add ID FILE...    files Gink reads in the project's chats (PDF, Word, Excel... -- or text: --text NAME "words")
    gink projects instructions ID "words" | rename ID "name" | rmfile ID NAME
    gink --project ID "question"    an answer that knows the project: its instructions, files and other chats
    gink run FILE.py|FILE.js | run -c "code" [--lang javascript]   run code in Gink's sandbox (when it's switched on)
    gink env list | new NAME | files ID | check ID [--fix] | pull ID [DIR] | push ID DIR | rm ID
    gink tasks add "task" --every daily --at 08:00 [--day monday] [--date 2026-12-24] [--email]
    gink tasks | show ID | run ID | pause ID | resume ID | rm ID
                                    scheduled tasks: Gink does it at its time; the result is in its chat in your apps
    gink schedule add "task" --every daily --at 08:00 [--env ID] | list | run ID | pause ID | resume ID | rm ID
                                    scheduled agents (the time is your computer's time zone)
    gink export [FILE]              everything Gink's server keeps for you, as a ZIP
    gink remember "fact" | memories | forget ID   what Gink remembers about you
    gink memories edit ID "new words"   change a memory (it keeps its id; the start of an id is enough)
    gink memories prompt            what to ask your other AI assistant, to bring its memory to Gink
    gink memories import FILE|-     add what it answered (one fact per line; --sensitive keeps health, religion...)
    gink memories generate TEXT|-   the lasting facts in a conversation, remembered (--dry-run: only show them)
    gink --no-location ...          no location metadata (city/region): only the clock's UTC offset (or GINK_LOCATION=off)
    gink batch FILE [--name N]      many requests at once (one prompt per line); gink batches | batch results ID
    gink map PLACE [--photos] [--open]   find a place by name or address (with an OpenStreetMap link; --photos: a
                                    picture; --open: the full map in your browser)
    gink places "bars near Westlands, Nairobi" [--open] [--json] [--limit 8]   real places of a kind somewhere, nearest first:
                                    what each is, open now or not, its hours, address and phone (and a rating when the
                                    server has one -- never made up); --open: the full map in your browser
    gink say "text" [-o file.mp3]   Gink's natural voice, saved as audio (the format follows -o: wav, mp3, ogg, m4a,
                                    flac; --voice "Male (Guy)")
    gink transcribe RECORDING       a voice message as text (any language)
    gink research "question" [--kind papers] [--json]   beyond the open web: papers, preprints, medicine, books,
                                    a repository's commit history, open media, country data, public figures --
                                    each record with its source and licence
    gink sources                    the sources research uses, their terms and what they allow
    gink screen ["question"]        what's on this computer's screen (like Live screen view; Gink Pro)
    gink workspace [safety --days 30]   your workspace; admins: healthcare mode's safety report (counts only)
    gink status                     is Gink working right now?
    gink usage [--days 14]          today's messages and images against your daily limit, and a bar for each day
    gink webhook secret             the secret Gink signs webhooks with (schedule add --webhook URL)
    gink ideas                      ready-made image looks: gink --image "my dog" --idea statue --photo dog.jpg
                                    the agents' workspaces (the same projects as Gink Genie)
    gink login                      sign in through your browser -- a passkey works (Face ID, Touch ID, Windows Hello)
                                    (or: gink login --key to paste a key)
    gink logout | models | version
"""
import argparse
import base64
import getpass
import json
import os
import sys
import time

from . import __version__

DEFAULT_BASE = "https://gink-server.onrender.com/v1"
MAX_PIPED_CHARS = 200_000


class GinkError(Exception):
    pass


# ---------------------------------------------------------------- settings
def config_path() -> str:
    if os.name == "nt":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        root = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(root, "gink", "config.json")


def load_config() -> dict:
    try:
        with open(config_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg: dict) -> None:
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)      # only you can read your key
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def settings():
    cfg = load_config()
    key = os.environ.get("GINK_API_KEY") or cfg.get("api_key") or ""
    base = (os.environ.get("GINK_BASE_URL") or cfg.get("base_url") or DEFAULT_BASE).rstrip("/")
    return key, base


# ---------------------------------------------------------------- talking to Gink
def _client(key: str, timeout: float = 120):
    import httpx
    try:
        from gink.client import place_headers           # the computer's time zone + region: local answers
        place = place_headers()
    except Exception:
        place = {}
    return httpx.Client(timeout=httpx.Timeout(timeout, connect=30),
                        headers=dict({"Authorization": f"Bearer {key}", "User-Agent": f"gink-cli/{__version__}"}, **place))


def _waking(r) -> bool:
    """The server restarting or waking up (502, 504, a 503 that isn't Gink's own JSON): worth trying again."""
    if r.status_code in (502, 504):
        return True
    return r.status_code == 503 and "json" not in (r.headers.get("content-type") or "")


def _retry(c, method: str, url: str, patience: float = 300, quiet: bool = False, **kw):
    """One request, again by itself after a dropped connection or while the server restarts (0.1.173), with the same
    Idempotency-Key -- so the server does it once. The last error after `patience` seconds."""
    import httpx
    import random
    import uuid
    headers = dict(kw.pop("headers", None) or {})
    if method.upper() != "GET":
        headers.setdefault("Idempotency-Key", uuid.uuid4().hex)
    started, tries, said = time.monotonic(), 0, False
    while True:
        try:
            r = c.request(method, url, headers=headers, **kw)
            if not _waking(r) or time.monotonic() - started > patience:
                return r
        except httpx.HTTPError:
            if time.monotonic() - started > patience:
                raise
        if not said and not quiet:
            print("(the connection dropped \u2014 trying again by itself\u2026)", file=sys.stderr)
            said = True
        time.sleep(min(20.0, 0.8 * (2 ** min(tries, 5))) * random.uniform(0.75, 1.25))
        tries += 1


def _explain(r) -> GinkError:
    try:
        body = r.json()
        msg = (body.get("error") or {}).get("message") if isinstance(body.get("error"), dict) else body.get("detail")
    except Exception:
        msg = ""
    if r.status_code == 401:
        return GinkError("Your API key isn't valid (or was revoked). Run: gink login")
    if r.status_code == 429:
        wait = r.headers.get("retry-after")
        return GinkError((msg or "Limit reached.") + (f" Try again in {wait} seconds." if wait else ""))
    return GinkError(msg or f"The Gink server answered {r.status_code}.")


def _network(exc) -> GinkError:
    import httpx
    if isinstance(exc, httpx.TimeoutException):
        return GinkError("The Gink server didn't answer in time. If it was asleep it can take up to a minute "
                         "to wake up \u2014 please try again.")
    return GinkError(f"Can't reach the Gink server ({type(exc).__name__}). Check your connection.")


def need_key(key: str):
    if not key:
        raise GinkError("You're not signed in yet. Run: gink login")


def list_models(key: str, base: str) -> list:
    need_key(key)
    import httpx
    try:
        with _client(key, 90) as c:
            r = c.get(base + "/models")
    except httpx.HTTPError as exc:
        raise _network(exc)
    if r.status_code != 200:
        raise _explain(r)
    return [m["id"] for m in r.json().get("data", [])]


def stream_answer(key: str, base: str, messages: list, model: str = "", out=None, extra: dict = None) -> str:
    """Send the chat; print the answer as it arrives; return the full text. extra: Gink's own options
    (gink_web, gink_code, gink_artifacts, gink_tasks, gink_fit). 0.1.173: when the connection drops, the answer goes
    on on the server and is picked up from the last piece that arrived; if the server restarted, the rest is asked for
    (gink_resume_from) and joined on without repeats."""
    need_key(key)
    import httpx
    import random
    import uuid
    out = out or sys.stdout
    body = dict({"messages": messages, "stream": True}, **(extra or {}))
    if model:
        body["model"] = model
    body.setdefault("gink_continue", True)            # an answer cut off by its length goes on by itself (0.1.166)
    rid, got, tries, resuming, started = uuid.uuid4().hex, 0, 0, False, time.monotonic()
    body["gink_resume"] = rid
    text = []
    from .term_md import TermMarkdown, wanted
    shown = TermMarkdown(color=True) if wanted(out) else None    # a terminal: no ** or ``` (piped: as written)
    finished = False
    with _client(key) as c:
        while not finished:
            try:
                ctx = (c.stream("GET", f"{base}/chat/completions/resume/{rid}", params={"from": got}) if resuming
                       else c.stream("POST", base + "/chat/completions", json=body))
                with ctx as r:
                    if resuming and r.status_code == 404:       # the server restarted: the rest, from what's here
                        r.read()
                        rid, got, resuming = uuid.uuid4().hex, 0, False
                        body["gink_resume"], body["gink_resume_from"] = rid, "".join(text)
                        continue
                    if r.status_code != 200:
                        r.read()
                        if _waking(r):
                            raise httpx.TransportError(f"the server answered {r.status_code}")
                        raise _explain(r)
                    for line in r.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        got += 1
                        data = line[5:].strip()
                        if data == "[DONE]":
                            finished = True
                            break
                        try:
                            chunk = json.loads(data)
                        except ValueError:
                            continue
                        if chunk.get("error"):
                            raise GinkError(chunk["error"].get("message") or "The AI service had a problem.")
                        piece = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                        if piece:
                            text.append(piece)
                            out.write(shown.feed(piece) if shown else piece)
                            out.flush()
                    if not finished:
                        raise httpx.RemoteProtocolError("the answer's stream ended early")
            except httpx.HTTPError as exc:
                if tries >= 16 or time.monotonic() - started > 900:
                    raise _network(exc)
                if tries == 0:
                    print("\n(the connection dropped \u2014 Gink goes on; picking up where it stopped\u2026)", file=sys.stderr)
                time.sleep(min(20.0, 0.8 * (2 ** min(tries, 5))) * random.uniform(0.75, 1.25))
                tries += 1
                resuming = got > 0 or resuming
    if shown:
        out.write(shown.finish())
    out.write("\n")
    out.flush()
    return "".join(text)


def read_file_command(key: str, base: str, path: str, question: str = "", entry: str = "", listing: bool = False) -> int:
    """gink read FILE ["question"]: the file's text (Gink's own reader, on the server), or the answer from it. Any file,
    up to 2 GB (0.1.175): a big one goes up in parts from the disk (the same file again within the hour carries on --
    or is already there) and is read in pieces. An archive: --files lists what's in it, --entry PATH reads one file."""
    if not os.path.isfile(path):
        raise GinkError(f"there's no file {path} (for a link, start it with https://)")
    name = os.path.basename(path)
    if os.path.getsize(path) > 4 * 1024 * 1024 or entry or listing:   # in parts that continue after a drop (0.1.173)
        up = upload_file(key, base, path, name)
        if listing:
            offset = 0
            while True:
                page = _env_call(key, base, "POST", f"/uploads/{up['id']}/entries", json={"offset": offset}).json()
                for e in page.get("data") or []:
                    print(f"{e['path']}  ({_size_words(e.get('size') or 0)})")
                offset += len(page.get("data") or [])
                if not page.get("has_more") or not page.get("data"):
                    break
            if page.get("truncated"):
                print("(the list stops here: the archive is very long)", file=sys.stderr)
            return 0
        if entry:
            found = _env_call(key, base, "POST", f"/uploads/{up['id']}/entry", json={"path": entry}).json()
        else:
            found = _env_call(key, base, "POST", "/files/read", json={"upload_id": up["id"], "name": name}).json()
    else:
        with open(path, "rb") as f:
            raw = f.read()
        found = _env_call(key, base, "POST", "/files/read", files={"file": (name, raw)}).json()
    text = found.get("text") or ""
    if not question:
        parts = (f"{found['pages']} pages" if found.get("pages") else "",
                 f"{found['slides']} slides" if found.get("slides") else "", found.get("note") or "")
        about = ", ".join(dict.fromkeys(x for x in parts if x))           # "2 slides" once
        if about:
            print(f"({found.get('name')}: {about})", file=sys.stderr)
        print(text)
        return 0
    extra = f" ({found['note']})" if found.get("note") else ""
    stream_answer(key, base, [{"role": "user", "content": f'<attached_file name="{found.get("name")}"{extra}>\n{text}\n'
                                                          f"</attached_file>\n\n{question}"}])
    return 0


def _out_path(path: str, wanted: str, name: str, suffix: str = "") -> str:
    """Where a file Gink made goes: -o, else next to the original ("report (edited).docx"), never over a file."""
    if wanted:
        return wanted
    folder = os.path.dirname(os.path.abspath(path)) if path else os.getcwd()
    stem, ext = os.path.splitext(name)
    out = os.path.join(folder, f"{stem}{suffix}{ext}")
    n = 2
    while os.path.exists(out):
        out = os.path.join(folder, f"{stem}{suffix} ({n}){ext}")
        n += 1
    return out


def _option(argv: list, flag: str) -> tuple:
    """(value, argv without it) for a "--flag value" or "-o value" option."""
    if flag in argv:
        i = argv.index(flag)
        if i + 1 >= len(argv):
            raise GinkError(f"{flag} needs a value")
        return argv[i + 1], argv[:i] + argv[i + 2:]
    return "", argv


def edit_file_command(key: str, base: str, argv: list) -> int:
    """gink edit FILE "change" [-o OUT] [--edits EDITS.json]: the file changed in its own format (0.1.170)."""
    out_path, argv = _option(argv, "-o")
    edits_file, argv = _option(argv, "--edits")
    if not argv:
        raise GinkError('gink edit FILE "what to change"   e.g. gink edit report.docx "replace 2025 with 2026 everywhere"')
    path, instruction = argv[0], " ".join(argv[1:]).strip()
    if not os.path.isfile(path):
        raise GinkError(f"there's no file {path}")
    data = {}
    if edits_file:
        try:
            with open(edits_file, encoding="utf-8") as f:
                data["edits"] = json.load(f)
        except (OSError, ValueError) as exc:
            raise GinkError(f"can't read the edits in {edits_file} ({exc})")
    elif not instruction:
        raise GinkError('say what to change: gink edit FILE "what to change" (or --edits EDITS.json)')
    else:
        data["instruction"] = instruction
    with open(path, "rb") as f:
        raw = f.read()
    form = {k: (json.dumps(v) if not isinstance(v, str) else v) for k, v in data.items()}
    r = _env_call(key, base, "POST", "/files/edit", files={"file": (os.path.basename(path), raw)}, data=form).json()
    if not r.get("edited"):
        print(r.get("answer") or "Nothing was changed. " + " ".join(r.get("problems") or []))
        return 0 if r.get("answer") else 1
    target = _out_path(path, out_path, r.get("name") or os.path.basename(path), " (edited)")
    with open(target, "wb") as f:
        f.write(base64.b64decode(r.get("data") or ""))
    if r.get("summary"):
        print(r["summary"])
    for c in r.get("changes") or []:
        print(f"  - {c}")
    for p_ in r.get("problems") or []:
        print(f"  ! {p_}", file=sys.stderr)
    print(f"Saved {target}")
    return 0


def convert_file_command(key: str, base: str, argv: list) -> int:
    """gink convert FILE FORMAT [-o OUT]: a copy in another format (0.1.170)."""
    out_path, argv = _option(argv, "-o")
    if len(argv) < 2:
        raise GinkError("gink convert FILE FORMAT   e.g. gink convert notes.docx pdf")
    path, to = argv[0], argv[1].lower().lstrip(".")
    if not os.path.isfile(path):
        raise GinkError(f"there's no file {path}")
    with open(path, "rb") as f:
        raw = f.read()
    r = _env_call(key, base, "POST", "/files/convert", files={"file": (os.path.basename(path), raw)}, data={"to": to}).json()
    target = _out_path(path, out_path, r.get("name") or f"file.{to}")
    with open(target, "wb") as f:
        f.write(base64.b64decode(r.get("data") or ""))
    print(f"Saved {target}")
    return 0


def make_file_command(key: str, base: str, argv: list) -> int:
    """gink make FORMAT "title" [FILE|-] [-o OUT]: a new file from Markdown (rows from a CSV for a spreadsheet)."""
    out_path, argv = _option(argv, "-o")
    if len(argv) < 2:
        raise GinkError('gink make FORMAT "title" [FILE|-]   e.g. gink make pptx "Q3 review" notes.md')
    fmt, title, source = argv[0].lower().lstrip("."), argv[1], (argv[2] if len(argv) > 2 else "-")
    try:
        text = sys.stdin.read() if source == "-" else open(source, encoding="utf-8").read()
    except OSError as exc:
        raise GinkError(f"can't read {source} ({exc})")
    body = {"format": fmt, "title": title}
    if fmt in ("xlsx", "csv") and not text.lstrip().startswith("|"):
        import csv as _csv
        import io as _io
        body["rows"] = [r for r in _csv.reader(_io.StringIO(text)) if r]
    else:
        body["content"] = text
    r = _env_call(key, base, "POST", "/files/make", json=body).json()
    target = _out_path("", out_path, r.get("name") or f"{title}.{fmt}")
    with open(target, "wb") as f:
        f.write(base64.b64decode(r.get("data") or ""))
    print(f"Saved {target}")
    return 0


def usage_command(key: str, base: str, argv: list) -> int:
    """gink usage [--days N]: today's messages against the daily limit, and one bar a day for the last N days."""
    days = 14
    if "--days" in argv:
        try:
            days = max(1, min(90, int(argv[argv.index("--days") + 1])))
        except (IndexError, ValueError):
            raise GinkError("gink usage --days 30")
    u = _env_call(key, base, "GET", "/usage", params={"days": days}).json()
    print(f"Today: {u.get('used', 0)} of {u.get('limit', 0)} messages"
          + (f", {u.get('images_used', 0)} of {u.get('images_limit', 0)} images" if u.get("images_limit") else "")
          + f" ({u.get('plan', 'free')} plan)")
    rows = u.get("days") or []
    top = max([d.get("messages", 0) for d in rows] + [1])
    bars, dot = " \u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588", "\u00b7"
    try:                                        # a terminal (or a file) that can't show block characters: plain ones
        (bars + dot).encode(getattr(sys.stdout, "encoding", None) or "utf-8")
    except (UnicodeEncodeError, LookupError):
        bars, dot = " .:-=+*#@", "."
    print("".join(bars[max(1, min(8, round(8 * d.get("messages", 0) / top)))] if d.get("messages") else dot for d in rows)
          + f"   last {len(rows)} days: {sum(d.get('messages', 0) for d in rows)} messages")
    return 0


def news_command(key: str, base: str) -> int:
    """gink news: today's stories, each with its own video (the article's, or the same story on YouTube) -- 0.1.166."""
    stories = _env_call(key, base, "GET", "/news").json().get("data") or []
    if not stories:
        print("No stories came back just now.")
        return 0
    for i, s in enumerate(stories, 1):
        print(f"{i}. {s.get('title', '')} \u2014 {s.get('source', '')}")
        v = s.get("video") or {}
        watch = (f"https://www.youtube.com/watch?v={v['id']}" if v.get("kind") == "youtube" and v.get("id") else
                 v.get("url") or "")
        if watch:
            print(f"   \u25b6 {watch}")
        if s.get("link"):
            print(f"   {s['link']}")
    return 0


def briefing_command(key: str, base: str, argv: list) -> int:
    """gink briefing: the morning briefing, as Gink's apps and the web make it (0.1.171) -- in this computer's time."""
    import datetime as _dt
    body = {"now": _dt.datetime.now().isoformat(timespec="seconds"), "weather": "--no-weather" not in argv,
            "plans": "--no-plans" not in argv, "news": "--no-news" not in argv}
    if "--fahrenheit" in argv:
        body["units"] = "f"
    if "--city" in argv:
        i = argv.index("--city")
        if i + 1 >= len(argv):
            raise GinkError('gink briefing --city "Accra, Ghana"')
        body["city"] = argv[i + 1]
    known = {"--no-weather", "--no-plans", "--no-news", "--fahrenheit", "--city", body.get("city")}
    extra = [a for a in argv if a not in known]
    if extra:
        raise GinkError(f"gink briefing: unknown option {extra[0]!r}")
    got = _env_call(key, base, "POST", "/briefing", json=body).json()
    print(got.get("markdown") or "No briefing came back just now.")
    return 0


RESEARCH_KINDS = ("papers", "preprints", "medicine", "books", "code", "media", "people", "data")


def research_command(key: str, base: str, argv: list) -> int:
    """gink research "question" [--kind papers]... [--limit N] [--json]: records from scholarly, book, code, media,
    data and public-figure sources, each with its source, licence and relations (0.1.172)."""
    kinds, limit, as_json, words, i = [], 0, False, [], 0
    while i < len(argv):
        a = argv[i]
        if a in ("--kind", "-k"):
            if i + 1 >= len(argv) or argv[i + 1] not in RESEARCH_KINDS:
                raise GinkError("gink research --kind " + "|".join(RESEARCH_KINDS))
            kinds.append(argv[i + 1])
            i += 2
            continue
        if a == "--limit":
            try:
                limit = int(argv[i + 1])
            except (IndexError, ValueError):
                raise GinkError("gink research --limit 1-10")
            i += 2
            continue
        if a == "--json":
            as_json = True
        elif a.startswith("--"):
            raise GinkError(f"gink research: unknown option {a!r}")
        else:
            words.append(a)
        i += 1
    query = " ".join(words).strip()
    if not query:
        raise GinkError('gink research "question"   e.g. gink research "what do studies say about microplastics in water"')
    body = {"query": query}
    if kinds:
        body["kinds"] = kinds
    if limit:
        body["limit"] = limit
    got = _env_call(key, base, "POST", "/research", json=body).json()
    if as_json:
        print(json.dumps(got.get("data") or [], indent=2, ensure_ascii=False))
        return 0
    for step in got.get("steps") or []:
        print(f"\u2022 {step}")
    recs = got.get("data") or []
    if not recs:
        print("Nothing found in those sources for that.")
        return 0
    for n, r in enumerate(recs, 1):
        who = ", ".join((r.get("authors") or [])[:4]) + (" et al." if len(r.get("authors") or []) > 4 else "")
        print(f"\n[{n}] {r.get('title') or '(untitled)'}")
        line = " \u00b7 ".join(x for x in (who, r.get("date") or "", r.get("source") or "") if x)
        if line:
            print(f"    {line}")
        if r.get("url"):
            print(f"    {r['url']}")
        lic = (r.get("license") or {}).get("name")
        if lic:
            print(f"    Licence: {lic}")
        if r.get("summary"):
            s = r["summary"]
            print("    " + (s if len(s) <= 300 else s[:300].rsplit(" ", 1)[0] + "\u2026"))
    return 0


def sources_command(key: str, base: str) -> int:
    """gink sources: the sources research uses, their terms and what they allow (0.1.172)."""
    for s in _env_call(key, base, "GET", "/sources").json().get("data") or []:
        print(f"{s['name']}  ({s['kind']})")
        print(f"    {s['what']}")
        print(f"    Terms: {s['terms']} -- {s['terms_url']}")
        print(f"    Training: {(s.get('use') or {}).get('train', '')}")
    return 0


def site_command(key: str, base: str, argv: list) -> int:
    """gink site "description" | sites | site edit ID "change" | site get ID [FILE] | site publish FILE ["title"] |
    site rm ID."""
    words = argv[1:]
    sub = words[0] if words else ""
    if argv[0] == "sites" or sub in ("list", "ls"):
        found = _env_call(key, base, "GET", "/websites").json()
        for site in found.get("sites", []):
            print(f"{site['id']}  {site['title']}  {site['url']}  ({site.get('views', 0)} views)")
        print(f"({len(found.get('sites', []))} of {found.get('limit', '?')} websites)", file=sys.stderr)
        return 0
    if sub in ("rm", "delete") and len(words) > 1:
        _env_call(key, base, "DELETE", f"/websites/{words[1]}")
        print(f"Took {words[1]} down.")
        return 0
    if sub == "get" and len(words) > 1:
        site = _env_call(key, base, "GET", f"/websites/{words[1]}").json()
        if len(words) > 2:
            with open(words[2], "w", encoding="utf-8") as f:
                f.write(site.get("html") or "")
            print(f"Saved {site.get('title')} to {words[2]} ({site.get('url')})")
        else:
            print(site.get("html") or "")
        return 0
    if sub == "edit" and len(words) > 2:
        site = _env_call(key, base, "POST", f"/websites/{words[1]}/edit", json={"instruction": " ".join(words[2:])}).json()
    elif sub == "publish" and len(words) > 1:
        with open(words[1], encoding="utf-8") as f:
            html = f.read()
        site = _env_call(key, base, "POST", "/websites/publish",
                         json={"html": html, **({"title": " ".join(words[2:])} if len(words) > 2 else {})}).json()
    elif words and sub not in ("edit", "publish", "get", "rm", "delete"):
        print("Making your website...", file=sys.stderr)
        site = _env_call(key, base, "POST", "/websites", json={"prompt": " ".join(words)}).json()
    else:
        raise GinkError('gink site "a page for my bakery in Accra" | sites | site edit ID "change" | site get ID [FILE] | '
                        'site publish FILE.html ["title"] | site rm ID')
    print(f"{site.get('title')}: {site.get('url')}")
    return 0


def link_summary(info: dict) -> str:
    """A link Gink opened, for the terminal: what it is, who posted it, its caption, what its picture shows."""
    site, kind = str(info.get("site") or ""), str(info.get("kind") or "link")
    what = f"{site} {kind}" if site and "." not in site and kind != "page" else (
        f"{kind} on {site}" if site and "." in site else f"{site} page" if site else kind)
    out = [f"{what[:1].upper() + what[1:]}: {info.get('url', '')}"]
    facts = [f"by {info['author']}"] if info.get("author") else []
    if info.get("date"):
        facts.append(f"posted {str(info['date'])[:10]}")
    if info.get("seconds"):
        secs = int(info["seconds"])
        facts.append(f"{secs // 60}:{secs % 60:02d} long")
    facts += [f"{v:,} {k}" for k, v in (info.get("stats") or {}).items() if isinstance(v, int)]
    if facts:
        out.append(", ".join(facts))
    for label, k in (("Title", "title"), ("Caption", "text"), ("What its picture shows", "seen"),
                     ("What's said in it", "heard"), ("Its words", "body"), ("Note", "note"), ("Couldn't be opened", "error")):
        if info.get(k):
            val = " ".join(str(info[k]).split()) if k != "body" else str(info[k]).strip()
            out.append(f"{label}: " + (val[:1500] + "..." if len(val) > 1500 else val))
    return "\n".join(out)


def make_image(key: str, base: str, prompt: str, path: str, idea: str = "", style: str = "", aspect: str = "",
               photo: str = "") -> str:
    """An image; optionally a ready-made idea (gink ideas), a style ("3d"...), a shape ("3:4") and a photo to start from."""
    need_key(key)
    import httpx
    body = {"prompt": prompt}
    if idea:
        body.update(idea=idea, subject=prompt)
    if style:
        body["style"] = style
    if aspect:
        body["aspect_ratio"] = aspect
    if photo:
        try:
            with open(photo, "rb") as f:
                body["photo"] = base64.b64encode(f.read()).decode("ascii")
        except OSError:
            raise GinkError(f"can't read the photo {photo}")
    try:
        with _client(key, 180) as c:
            r = c.post(base + "/images/generations", json=body)
    except httpx.HTTPError as exc:
        raise _network(exc)
    if r.status_code != 200:
        raise _explain(r)
    data = r.json()["data"][0]["b64_json"]
    with open(path, "wb") as f:
        f.write(base64.b64decode(data))
    return path


def run_agent(key: str, base: str, task: str, env: str = "remote", previous: str = "", max_steps: int = 30,
              project: str = "", effort: str = "", review: bool = True) -> dict:
    """A managed agent (POST /v1/interactions): runs in the background while we show its steps."""
    need_key(key)
    import httpx
    body = {"agent": "gink-agent", "input": task, "environment": env or "remote", "background": True, "max_steps": max_steps}
    if project:
        body["project"] = project
    if effort:
        body["effort"] = effort
    if not review:
        body["review"] = False
    if previous:
        body["previous_interaction_id"] = previous
        body.pop("environment")
    try:
        with _client(key, 60) as c:
            r = _retry(c, "POST", base + "/interactions", json=body)     # the same Idempotency-Key: one run (0.1.173)
            if r.status_code != 200:
                raise _explain(r)
            it, shown = r.json(), 0
            while it["status"] == "running":
                time.sleep(1.5)
                r = _retry(c, "GET", f"{base}/interactions/{it['id']}", patience=1800)   # the run goes on: so do we
                if r.status_code != 200:
                    raise _explain(r)
                it = r.json()
                for step in it.get("steps", [])[shown:]:
                    if step.get("tool") == "plan":                 # the agent's plan, as it changes
                        marks = {"done": "\u2713", "doing": "\u25d0", "todo": "\u25cb"}      # (no backslash in f-strings: 3.11)
                        print("  \u2022 plan: " + "  ".join(marks.get(p.get("status"), marks["todo"]) + " " + str(p.get("title"))
                                                          for p in step.get("plan", [])), file=sys.stderr)
                        continue
                    what = step.get("query") or step.get("path") or (
                        str(step.get("result") or "")[:140] if step.get("tool") == "check" else "")   # "2 problems found -- fixing"
                    print(f"  \u2022 {step.get('tool')} {what}".rstrip(), file=sys.stderr)
                shown = len(it.get("steps", []))
    except httpx.HTTPError as exc:
        raise _network(exc)
    return it


def _env_call(key: str, base: str, method: str, path: str, **kw):
    need_key(key)
    import httpx
    try:
        with _client(key, 120) as c:
            r = _retry(c, method, base + path, **kw)               # again after a dropped connection (0.1.173)
    except httpx.HTTPError as exc:
        raise _network(exc)
    if r.status_code != 200:
        raise _explain(r)
    return r


def open_map(base: str, places: list, title: str = "") -> str:
    """The full map in the browser (Gink's /map, the places after # -- never sent to the server). -> its address."""
    from gink.client import map_url
    url = map_url(places, title, base)
    print(f"Full map: {url}")
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass
    return url


def places_command(key: str, base: str, argv: list) -> int:
    """gink places "cafés in Osu, Accra" [--open] [--json] [--limit N]: real places, nearest first (0.1.174)."""
    want_open, as_json, limit = "--open" in argv, "--json" in argv, 8
    if "--limit" in argv:
        i = argv.index("--limit")
        try:
            limit = max(1, min(int(argv[i + 1]), 10))
        except (IndexError, ValueError):
            raise GinkError("gink places: --limit takes a number from 1 to 10")
        argv = argv[:i] + argv[i + 2:]
    q = " ".join(a for a in argv if a not in ("--open", "--json")).strip()
    if not q:
        raise GinkError('gink places "what near where"   e.g. gink places "pharmacies near Yaba, Lagos" --open')
    j = _env_call(key, base, "GET", "/places/nearby", params={"q": q, "limit": limit}).json()
    if as_json:
        print(json.dumps(j, ensure_ascii=False, indent=1))
        return 0
    found = j.get("data") or []
    if not found:
        print(f"No places found for \u201c{q}\u201d on {j.get('source') or 'OpenStreetMap'}.")
        return 0
    print(f"{j.get('title') or q} \u00b7 from {j.get('source') or 'OpenStreetMap'}\n")
    for i, p in enumerate(found, 1):
        far = p.get("distance")
        bits = [p.get("label") or p.get("kind") or ""]
        if far is not None:
            bits.append(f"{far} m" if far < 1000 else f"{far / 1000:.1f} km")
        if p.get("rating") is not None:
            bits.append(f"\u2605 {p['rating']}/{p.get('rating_scale') or 5}")
        about = " \u00b7 ".join(b for b in bits if b)
        print(f"{i:>2}. {p['name']}  ({about})")
        if p.get("open_text"):
            print(f"    {p['open_text']}" + (f"  [{p['hours']}]" if p.get("hours") else ""))
        elif p.get("hours"):
            print(f"    Hours: {p['hours']}")
        for k in ("address", "phone", "website"):
            if p.get(k):
                print(f"    {p[k]}")
        print(f"    https://www.openstreetmap.org/?mlat={p['lat']}&mlon={p['lon']}#map=18/{p['lat']}/{p['lon']}")
    if want_open:
        open_map(base, [dict(p, category=p.get("kind")) for p in found], j.get("title") or q)
    else:
        print("\n(gink places ... --open: the full map in your browser)")
    return 0


def _size_words(n: int) -> str:
    return f"{n / 1024 ** 3:.1f} GB" if n >= 1024 ** 3 else f"{n / 1024 ** 2:.1f} MB" if n >= 1024 ** 2 else \
        f"{n / 1024:.1f} KB" if n >= 1024 else f"{n} B"


def upload_file(key: str, base: str, src, name: str) -> dict:
    """A large file in parts (POST /uploads, PUT /uploads/{id}?offset=N): each part again by itself after a drop, and
    an upload that stopped carries on from what the server has (0.1.173). src: a path (0.1.175: read from the disk
    piece by piece, up to 2 GB; the same file again carries on -- its fingerprint) or bytes."""
    import io
    if isinstance(src, (bytes, bytearray)):
        f, size, stamp = io.BytesIO(bytes(src)), len(src), 0
    else:
        f, size, stamp = open(src, "rb"), os.path.getsize(src), int(os.path.getmtime(src))
    with f:
        up = _env_call(key, base, "POST", "/uploads", json={"name": name, "size": size,
                                                            "fingerprint": f"{name}|{size}|{stamp}"}).json()
        at, part = int(up.get("received") or 0), 1024 * 1024
        top = min(8 * 1024 * 1024, int(up.get("max_chunk") or 4 * 1024 * 1024))
        first, started = at, time.monotonic()
        while at < size:
            done, secs = at - first, time.monotonic() - started
            left = f" \u00b7 about {max(1, round((size - at) / (done / secs) / 60))} min left" if done > 0 and secs > 3 else ""
            print(f"\r(uploading {name}: {_size_words(at)} of {_size_words(size)}{left})" + " " * 8, end="", file=sys.stderr)
            f.seek(at)
            data, began = f.read(min(part, size - at)), time.monotonic()
            try:
                up = _env_call(key, base, "PUT", f"/uploads/{up['id']}", params={"offset": at}, content=data,
                               headers={"Idempotency-Key": f"{up['id']}-{at}"}).json()
            except GinkError:
                up = _env_call(key, base, "GET", f"/uploads/{up['id']}").json()      # where the server is: from there
            took = time.monotonic() - began
            part = min(top, part * 2) if took < 1.5 else max(256 * 1024, part // 2) if took > 8 else part
            at = int(up.get("received") or 0)
    print(f"\r(uploaded {name}, {_size_words(size)})" + " " * 40, file=sys.stderr)
    return up


def project_id(key: str, base: str, short: str) -> str:
    """A project's id -- or the start of it, or its name -- as `gink projects` shows them."""
    rows = _env_call(key, base, "GET", "/projects").json()["data"]
    hits = ([p["id"] for p in rows if p["id"] == short] or [p["id"] for p in rows if p["id"].startswith(short)]
            or [p["id"] for p in rows if p["name"].lower() == short.lower()])
    if len(hits) != 1:
        raise GinkError("No project with that id or name (gink projects lists them)." if not hits
                        else "More than one project matches: use more of its id.")
    return hits[0]


def _project_line(p: dict) -> str:
    bits = [f"{len(p.get('chats') or [])} chats", f"{len(p.get('files') or [])} files"]
    return f"{p['id']}  {p.get('emoji', '')} {p['name']}  ({p['kind']}; " + ", ".join(bits) + ")" + ("  pinned" if p.get("pinned") else "")


def projects_command(key: str, base: str, args: list) -> int:
    """gink projects ...: the Workspace's projects (the same as the apps'): list, create, look into, add files, delete."""
    what = args[0] if args else "list"
    if what in ("list", "ls"):
        rows = _env_call(key, base, "GET", "/projects").json()["data"]
        for p in rows:
            print(_project_line(p))
        if not rows:
            print('No projects yet. Make one: gink projects new "Kyoto in April" --kind travel')
        return 0
    if what == "kinds":
        for k in _env_call(key, base, "GET", "/projects/kinds").json()["data"]:
            print(f"{k['id']:<10} {k['emoji']} {k['label']} -- {k['blurb']}")
        return 0
    if what == "new":
        pa = argparse.ArgumentParser(prog="gink projects new")
        pa.add_argument("name", nargs="+")
        pa.add_argument("--kind", default="general", help="gink projects kinds lists them")
        pa.add_argument("--instructions", default=None, help="what Gink follows in its chats (default: the kind's own)")
        b = pa.parse_args(args[1:])
        body = {"name": " ".join(b.name), "kind": b.kind}
        if b.instructions is not None:
            body["instructions"] = b.instructions
        p = _env_call(key, base, "POST", "/projects", json=body).json()
        print("Made " + _project_line(p))
        return 0
    if len(args) < 2:
        raise GinkError("gink projects [list] | kinds | new NAME [--kind K] | show ID | add ID FILE... | add ID --text NAME \"words\" "
                        "| rmfile ID NAME | instructions ID \"words\" | rename ID \"name\" | rm ID")
    pid = project_id(key, base, args[1])
    if what == "show":
        p = _env_call(key, base, "GET", f"/projects/{pid}").json()
        print(_project_line(p))
        if p.get("instructions"):
            print("\nInstructions:\n  " + p["instructions"].replace("\n", "\n  "))
        if p.get("files"):
            print("\nFiles:")
            for f in p["files"]:
                print(f"  {f['name']}  ({f['chars']:,} characters)")
        if p.get("chats"):
            print("\nChats:")
            for c in p["chats"]:
                print(f"  {c['title']}")
        return 0
    if what == "add":
        if args[2:3] == ["--text"]:
            if len(args) < 5:
                raise GinkError('gink projects add ID --text NAME "the words"')
            r = _env_call(key, base, "POST", f"/projects/{pid}/files", json={"name": args[3], "text": " ".join(args[4:])}).json()
            print(f"Added {r['name']} ({r['chars']:,} characters).")
            return 0
        for path in args[2:]:
            try:
                raw = open(path, "rb").read()
            except OSError:
                raise GinkError(f"can't read {path}")
            r = _env_call(key, base, "POST", f"/projects/{pid}/files", files={"file": (os.path.basename(path), raw)}).json()
            print(f"Added {r['name']} ({r['chars']:,} characters).")
        return 0
    if what == "rmfile" and len(args) > 2:
        _env_call(key, base, "DELETE", f"/projects/{pid}/files/{args[2]}")
        print(f"Removed {args[2]}.")
        return 0
    if what in ("instructions", "rename") and len(args) > 2:
        field = "instructions" if what == "instructions" else "name"
        text = " ".join(args[2:])
        if text == "-":
            text = sys.stdin.read()
        p = _env_call(key, base, "PATCH", f"/projects/{pid}", json={field: text}).json()
        print("Changed " + _project_line(p))
        return 0
    if what in ("rm", "delete"):
        r = _env_call(key, base, "DELETE", f"/projects/{pid}").json()
        print("Deleted." + (f" Its {r['chats_kept']} chats stayed, in Recents." if r.get("chats_kept") else ""))
        return 0
    raise GinkError(f"gink projects: unknown command {what}")


def run_code_command(key: str, base: str, args: list) -> int:
    """gink run FILE.py | FILE.js | -c "code" [--lang javascript] [--stdin FILE] -- in Gink's WebAssembly sandbox."""
    lang, code, stdin = "", "", ""
    if "--lang" in args:
        i = args.index("--lang")
        lang = args[i + 1] if i + 1 < len(args) else ""
        args = args[:i] + args[i + 2:]
    if "--stdin" in args:
        i = args.index("--stdin")
        try:
            stdin = open(args[i + 1], encoding="utf-8").read() if i + 1 < len(args) else ""
        except OSError:
            raise GinkError(f"can't read {args[i + 1]}")
        args = args[:i] + args[i + 2:]
    if args[:1] == ["-c"]:
        code = " ".join(args[1:])
    elif args:
        try:
            code = open(args[0], encoding="utf-8").read()
        except OSError:
            raise GinkError(f"can't read {args[0]}")
        lang = lang or ("javascript" if args[0].lower().endswith((".js", ".mjs")) else "python")
    elif not sys.stdin.isatty():
        code = sys.stdin.read()
    if not code.strip():
        raise GinkError('gink run FILE.py | gink run -c "print(2 ** 10)" [--lang javascript]')
    body = {"code": code, "language": lang or "python"}
    if stdin:
        body["stdin"] = stdin
    r = _env_call(key, base, "POST", "/code/run", json=body).json()
    if r.get("stdout"):
        sys.stdout.write(r["stdout"] if r["stdout"].endswith("\n") else r["stdout"] + "\n")
    if r.get("stderr"):
        sys.stderr.write(r["stderr"] if r["stderr"].endswith("\n") else r["stderr"] + "\n")
    if r.get("timed_out"):
        print("(stopped: it ran past its time limit)", file=sys.stderr)
    if r.get("truncated"):
        print("(the output was longer: only its start is shown)", file=sys.stderr)
    code_out = r.get("exit_code")
    return code_out if isinstance(code_out, int) and 0 <= code_out < 256 else 1


def env_command(key: str, base: str, args: list) -> int:
    """gink env ...: list, create, look into, download, upload, delete environments (Genie projects)."""
    what = args[0] if args else "list"
    if what == "list":
        for e in _env_call(key, base, "GET", "/environments").json()["data"]:
            print(f"{e['id']}  {e['name']}  ({len(e['files'])} files)")
        return 0
    if what == "new":
        e = _env_call(key, base, "POST", "/environments", json={"name": " ".join(args[1:]) or "Agent environment"}).json()
        print(e["id"])
        return 0
    if len(args) < 2:
        raise GinkError("say which environment (its id from 'gink env list')")
    env = args[1]
    if what == "check":                                    # the whole project; --fix asks an agent to fix it all
        r = _env_call(key, base, "GET", f"/environments/{env}/check").json()
        if r["ok"]:
            print(f"All good: {r['files']} files checked.")
            return 0
        print(f"{len(r['problems'])} problem" + ("s" if len(r["problems"]) != 1 else "") + f" in {r['files']} files:")
        for p in r["problems"]:
            print(f"  - {p}")
        if "--fix" in args[2:]:
            print("Fixing them all...")
            run_agent(key, base, r["fix_request"], env, max_steps=30)        # shows each step as it happens
            after = _env_call(key, base, "GET", f"/environments/{env}/check").json()
            print("All fixed." if after["ok"] else f"{len(after['problems'])} still left: gink env check {env} --fix")
            return 0 if after["ok"] else 1
        print(f"Fix them all: gink env check {env} --fix")
        return 1
    if what == "files":
        for f in _env_call(key, base, "GET", f"/environments/{env}").json()["files"]:
            print(f"{f['size']:>9}  {f['path']}" + (f"  ({f['kind']})" if f.get("kind") else ""))   # picture, document
        return 0
    if what == "pull":
        target = args[2] if len(args) > 2 else env
        files = _env_call(key, base, "GET", f"/environments/{env}").json()["files"]
        for f in files:
            dest = os.path.normpath(os.path.join(target, f["path"]))
            if not dest.startswith(os.path.normpath(target)):
                continue                                   # never write outside the folder
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            with open(dest, "wb") as out:
                out.write(_env_call(key, base, "GET", f"/environments/{env}/files/{f['path']}").content)
        print(f"Downloaded {len(files)} files to {target}/")
        return 0
    if what == "push":
        if len(args) < 3 or not os.path.isdir(args[2]):
            raise GinkError("gink env push ID FOLDER")
        n = 0
        for root, dirs, names in os.walk(args[2]):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", ".venv", "venv")]
            for name in names:
                path = os.path.join(root, name)
                rel = os.path.relpath(path, args[2]).replace(os.sep, "/")
                with open(path, "rb") as f:
                    _env_call(key, base, "PUT", f"/environments/{env}/files/{rel}", content=f.read())
                n += 1
        print(f"Uploaded {n} files to {env}")
        return 0
    if what == "rm":
        _env_call(key, base, "DELETE", f"/environments/{env}")
        print(f"Deleted {env}")
        return 0
    raise GinkError("gink env list | new NAME | files ID | check ID [--fix] | pull ID [DIR] | push ID DIR | rm ID")


def schedule_command(key: str, base: str, args: list) -> int:
    """gink schedule add|list|run|pause|resume|rm: agents that run hourly, daily or weekly."""
    what = args[0] if args else "list"
    if what == "add":
        ap = argparse.ArgumentParser(prog="gink schedule add")
        ap.add_argument("task", nargs="+")
        ap.add_argument("--every", default="daily", choices=["hourly", "daily", "weekdays", "weekly"])
        ap.add_argument("--at", default="08:00", help="24-hour time, in your computer's time zone")
        ap.add_argument("--env", default="remote")
        ap.add_argument("--webhook", default="", help="https address Gink notifies after each run (signed)")
        ap.add_argument("--email", action="store_true", help="email me the result of each run")
        b = ap.parse_args(args[1:])
        body = {"input": " ".join(b.task), "every": b.every, "at": b.at, "environment": b.env}
        if b.webhook:
            body["webhook_url"] = b.webhook
        if b.email:
            body["notify_email"] = True
        s = _env_call(key, base, "POST", "/schedules", json=body).json()
        print(f"{s['id']}  {s['every']} at {s['at']} ({s['timezone']})  next: {time.strftime('%a %d %b %H:%M', time.localtime(s['next_run']))}")
        print(f"Workspace: {s['environment']}  (see the results in Gink Genie, or: gink env files {s['environment']})")
        return 0
    if what == "list":
        rows = _env_call(key, base, "GET", "/schedules").json()["data"]
        for s in rows:
            state = "on " if s["enabled"] else "off"
            print(f"{s['id']}  {state} {s['every']:<6} {s['at']}  {s['input'][:60]}")
        if not rows:
            print("No schedules. Add one: gink schedule add \"Update report.md with today's news\" --every daily --at 08:00")
        return 0
    if len(args) < 2:
        raise GinkError("say which schedule (its id from 'gink schedule list')")
    sid = args[1]
    if what == "run":
        r = _env_call(key, base, "POST", f"/schedules/{sid}/run").json()
        print(f"Started {r['interaction_id']}. Follow it on the console's Agents page, or open its workspace in Gink Genie.")
        return 0
    if what in ("pause", "resume"):
        _env_call(key, base, "PATCH", f"/schedules/{sid}", json={"enabled": what == "resume"})
        print(("Resumed " if what == "resume" else "Paused ") + sid)
        return 0
    if what == "rm":
        _env_call(key, base, "DELETE", f"/schedules/{sid}")
        print(f"Deleted {sid}")
        return 0
    raise GinkError("gink schedule add | list | run ID | pause ID | resume ID | rm ID")


def _when(t: dict) -> str:
    nxt = time.strftime("%a %d %b %H:%M", time.localtime(t["next_run"])) if t.get("next_run") else ""
    return t.get("when", "") + (f" ({t.get('timezone')})" if t.get("timezone") else "") + (f"  next: {nxt}" if nxt else "")


def tasks_command(key: str, base: str, args: list) -> int:
    """gink tasks add|list|show|run|pause|resume|rm: scheduled tasks -- the result lands in the task's chat."""
    what = args[0] if args else "list"
    if what == "add":
        ap = argparse.ArgumentParser(prog="gink tasks add")
        ap.add_argument("task", nargs="+")
        ap.add_argument("--every", default="daily", choices=["once", "hourly", "daily", "weekdays", "weekly", "monthly"])
        ap.add_argument("--at", default="08:00", help="the time, in your computer's time zone (08:00, 8am, 17:30)")
        ap.add_argument("--day", default="", help="weekly: monday ... sunday; monthly: 1-31")
        ap.add_argument("--date", default="", help="once: YYYY-MM-DD")
        ap.add_argument("--title", default="")
        ap.add_argument("--email", action="store_true", help="email me each result")
        b = ap.parse_args(args[1:])
        body = {"task": " ".join(b.task), "every": b.every, "at": b.at}
        for k in ("day", "date", "title"):
            if getattr(b, k):
                body[k] = getattr(b, k)
        if b.email:
            body["notify_email"] = True
        t = _env_call(key, base, "POST", "/tasks", json=body).json()
        print(f"{t['id']}  “{t['title']}”  {_when(t)}")
        print("Each result arrives in its own chat in your Gink apps (and the web app). See them here: gink tasks show " + t["id"])
        return 0
    if what == "list":
        j = _env_call(key, base, "GET", "/tasks").json()
        for t in j["data"]:
            state = "on " if t["enabled"] else "off"
            print(f"{t['id']}  {state} {t['title'][:40]:<40}  {_when(t)}")
        lim = j.get("limits") or {}
        if not j["data"]:
            print("No scheduled tasks. Add one: gink tasks add \"Give me the top three news stories\" --every daily --at 08:00")
        elif lim.get("max"):
            print(f"\n{lim.get('used', len(j['data']))} of {lim['max']} tasks on your plan.")
        return 0
    if len(args) < 2:
        raise GinkError("say which task (its id from 'gink tasks')")
    tid = args[1]
    if what == "show":
        t = _env_call(key, base, "GET", f"/tasks/{tid}", params={"results": 3}).json()
        print(f"“{t['title']}”  {_when(t)}\n{t['task']}\n")
        for r in t.get("results") or []:
            print(time.strftime("%a %d %b %H:%M", time.localtime(r["created"])) if r.get("created") else "")
            print(r["text"] + "\n")
        if not t.get("results"):
            print("No results yet.")
        return 0
    if what == "run":
        print("Running it now (this takes a minute or so)…", file=sys.stderr)
        r = _env_call(key, base, "POST", f"/tasks/{tid}/run", json={"wait": True}).json()
        if r.get("text"):
            print(r["text"])
            return 0
        print(f"gink: {r.get('status')}: {r.get('note') or ''}", file=sys.stderr)
        return 1
    if what in ("pause", "resume"):
        _env_call(key, base, "PATCH", f"/tasks/{tid}", json={"enabled": what == "resume"})
        print(("Resumed " if what == "resume" else "Paused ") + tid)
        return 0
    if what == "rm":
        _env_call(key, base, "DELETE", f"/tasks/{tid}")
        print(f"Deleted {tid} (its chat and results stay in your apps)")
        return 0
    raise GinkError("gink tasks add | list | show ID | run ID | pause ID | resume ID | rm ID")


def save_artifacts(text: str, folder: str) -> list:
    """The answer's finished things (titled blocks) as files in `folder`; a newer version of the same one replaces it."""
    from gink.client import artifacts
    os.makedirs(folder or ".", exist_ok=True)
    saved = []
    for a in artifacts(text):
        name = os.path.basename(a["filename"]) or "artifact.txt"
        path = os.path.join(folder or ".", name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(a["content"] + ("" if a["content"].endswith("\n") else "\n"))
        if path not in saved:
            saved.append(path)
    return saved


def show_agent_result(it: dict) -> int:
    if it.get("output_text"):
        print(it["output_text"])
    if it.get("files_changed"):
        print(f"\nFiles changed: {', '.join(it['files_changed'])}", file=sys.stderr)
    print(f"Environment: {it.get('environment')}   Interaction: {it.get('id')}   "
          f"(continue with: gink agent --continue {it.get('id')} \"...\")", file=sys.stderr)
    if it.get("status") not in ("completed",):
        print(f"gink: {it.get('status')}: {(it.get('error') or {}).get('message', '')}", file=sys.stderr)
        return 1
    return 0


# ---------------------------------------------------------------- the commands
def with_piped_text(question: str, piped: str) -> str:
    if not piped:
        return question
    if len(piped) > MAX_PIPED_CHARS:
        piped = piped[:MAX_PIPED_CHARS] + "\n[... cut: only the first 200,000 characters were sent]"
    return (f'<attached_file name="input">\n{piped}\n</attached_file>\n\n'
            + (question or "Please read this and summarise the important points."))


CHAT_WINDOW = 2000          # an interactive chat sends all of it (0.1.170: it was its last 30 messages): Gink's
#                             server folds a long chat's older turns to fit the model ("gink_fit": true)
MEMORY_EVERY = 6            # the chat's memory is brought up to date every few messages


def chat_memory_update(key: str, base: str, convo: list, memory: dict = None, title: str = "") -> dict:
    """The chat's own memory (0.1.166), brought up to date every MEMORY_EVERY messages from its newest ones: what it's
    about, what was decided, what was made, what's still to do -- names, numbers and dates exactly (0.1.170). It goes
    with the chat as a system message. On a problem, the old memory stays."""
    import httpx
    out = len(convo)
    upto = int((memory or {}).get("upto") or 0)
    if out < MEMORY_EVERY or out - upto < MEMORY_EVERY:
        return memory
    body = {"messages": convo[upto:out][-24:], "count": out}
    if memory:
        body["memory"] = memory
    if title:
        body["title"] = title
    try:
        with _client(key, timeout=60) as c:
            r = c.post(base + "/chat/memory", json=body)
        if r.status_code != 200:
            return memory
        j = r.json()
        return {"summary": j.get("summary") or "", "facts": list(j.get("facts") or []), "upto": int(j.get("upto") or out),
                "system_message": j.get("system_message") or ""}
    except (httpx.HTTPError, ValueError):
        return memory


def with_chat_memory(history: list, memory: dict = None, window: int = CHAT_WINDOW) -> list:
    """What an interactive chat sends: its system message, its memory (once it has one) and its newest messages."""
    lead = [m for m in history[:1] if m.get("role") == "system"]
    convo = history[len(lead):]
    note = (memory or {}).get("system_message") or ""
    return lead + ([{"role": "system", "content": note}] if note else []) + convo[-window:]


def chat(key: str, base: str, model: str, system: str = "") -> int:
    """An interactive chat. /help for commands; Ctrl+C stops an answer, Ctrl+D (or /exit) leaves."""
    need_key(key)
    color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    you = "\033[1;32myou \u203a\033[0m " if color else "you > "
    history = [{"role": "system", "content": system}] if system else []
    memory = None                       # this chat's own memory: its thread once older messages leave the window
    print(f"Gink chat \u00b7 {model or 'default model'} \u00b7 /help for commands, /exit to leave")
    while True:
        try:
            line = input(you).strip()
        except EOFError:
            print()
            return 0
        except KeyboardInterrupt:
            print()
            return 0
        if not line:
            continue
        if line.startswith("/"):
            cmd, _, arg = line[1:].partition(" ")
            if cmd in ("exit", "quit", "q"):
                return 0
            if cmd == "new":
                history = history[:1] if system else []
                memory = None
                print("New chat.")
            elif cmd == "memory":
                if memory and (memory.get("summary") or memory.get("facts")):
                    print(("About: " + memory["summary"]) if memory.get("summary") else "")
                    for fact in memory.get("facts") or []:
                        print("- " + fact)
                else:
                    print(f"Nothing yet: this chat gets a memory after {MEMORY_EVERY} messages.")
            elif cmd == "forget":
                memory = None
                print("Forgot this chat's memory.")
            elif cmd == "model":
                model = arg.strip()
                print(f"Model: {model or 'default'}")
            elif cmd == "search":
                model = "gink-search" if arg.strip() != "off" else ""
                print("Web search on." if model == "gink-search" else "Web search off.")
            elif cmd == "models":
                try:
                    print("\n".join(list_models(key, base)))
                except GinkError as exc:
                    print(f"gink: {exc}")
            else:
                print("/new  start over  \u00b7  /model NAME  \u00b7  /models  \u00b7  /search on|off  \u00b7  "
                      "/memory  what Gink keeps about this chat  \u00b7  /forget  \u00b7  /exit")
            continue
        history.append({"role": "user", "content": line})
        try:
            # a long chat goes whole: Gink folds its older turns (and leaves out earlier versions of what it made)
            # to fit the AI's limits, instead of refusing it (0.1.163, 0.1.170)
            answer = stream_answer(key, base, with_chat_memory(history, memory), model, extra={"gink_fit": True})
            history.append({"role": "assistant", "content": answer})
            convo = [m for m in history if m.get("role") in ("user", "assistant")]
            memory = chat_memory_update(key, base, convo, memory)
        except KeyboardInterrupt:
            print("\n(stopped)")
            history.pop()
        except GinkError as exc:
            print(f"gink: {exc}")
            history.pop()


def device_login(base: str, open_browser: bool = True, sleep=time.sleep, say=print) -> str:
    """Sign in through the browser: show a code, the person approves it at /device, we get a key."""
    import socket
    import httpx
    root = base[:-3] if base.endswith("/v1") else base
    client = f"gink CLI on {socket.gethostname()[:40]}"
    try:
        with httpx.Client(timeout=60) as c:
            r = c.post(root + "/auth/device/start", json={"client": client})
            if r.status_code != 200:
                raise _explain(r)
            d = r.json()
            say(f"To sign in, open  {d['verification_uri']}  and enter:  {d['user_code']}")
            if open_browser:
                try:
                    import webbrowser
                    webbrowser.open(d["verification_uri_complete"])
                except Exception:
                    pass
            say("Waiting for you to approve in the browser\u2026  (Ctrl+C to cancel)")
            say("(Signing in there with a passkey works too: Face ID, Touch ID, Windows Hello or your phone.)")
            deadline = time.time() + int(d.get("expires_in", 600))
            while time.time() < deadline:
                sleep(int(d.get("interval", 5)))
                p = c.post(root + "/auth/device/poll", json={"device_code": d["device_code"]}).json()
                if p.get("status") == "approved":
                    return p["api_key"]
                if p.get("status") == "denied":
                    raise GinkError("The sign-in was denied in the browser.")
                if p.get("status") == "expired":
                    break
    except httpx.HTTPError as exc:
        raise _network(exc)
    raise GinkError("The code expired. Run gink login again.")


def login(base: str, paste_key: bool = False) -> int:
    if not paste_key:
        key = device_login(base)
        cfg = load_config()
        cfg["api_key"] = key
        if base != DEFAULT_BASE:
            cfg["base_url"] = base
        save_config(cfg)
        print("\u2713 Signed in. Try: gink \"hello\"")
        return 0
    print("Paste your Gink API key (Gink > Settings > Developers > Create key). It starts with gink_live_")
    key = getpass.getpass("API key: ").strip()
    if not key.startswith("gink_live_"):
        print("gink: that doesn't look like a Gink API key (it should start with gink_live_).")
        return 1
    models = list_models(key, base)                      # check it works before saving it
    cfg = load_config()
    cfg["api_key"] = key
    if base != DEFAULT_BASE:
        cfg["base_url"] = base
    save_config(cfg)
    print(f"Signed in. {len(models)} models available. Try: gink \"hello\"")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--no-location" in argv:                        # like Settings > Privacy > "Location metadata" off
        argv = [a for a in argv if a != "--no-location"]
        os.environ["GINK_LOCATION"] = "off"
    key, base = settings()
    try:
        if argv[:1] == ["login"]:
            return login(base, paste_key="--key" in argv)
        if argv[:1] == ["logout"]:
            cfg = load_config()
            cfg.pop("api_key", None)
            save_config(cfg)
            print("Signed out: your API key was removed from this computer.")
            return 0
        if argv[:1] == ["models"]:
            print("\n".join(list_models(key, base)))
            return 0
        if argv[:1] == ["agent"]:
            ag = argparse.ArgumentParser(prog="gink agent", description="A managed agent with a workspace that persists.")
            ag.add_argument("task", nargs="+", help="what the agent should do")
            ag.add_argument("--env", default="remote", help="an environment id (default: a new one)")
            ag.add_argument("--continue", dest="previous", default="", help="an interaction id to continue")
            ag.add_argument("--max-steps", type=int, default=30, help="1-60 (default 30)")
            ag.add_argument("--project", default="", help="a Workspace project's id: its instructions, files and chats")
            ag.add_argument("--effort", default="", choices=["", "auto", "low", "medium", "high"],
                            help="how hard it thinks (default auto: high to plan and to check, medium in between)")
            ag.add_argument("--no-review", action="store_true", help="don't check the answer against the task first")
            b = ag.parse_args(argv[1:])
            return show_agent_result(run_agent(key, base, " ".join(b.task), b.env, b.previous, b.max_steps, b.project,
                                               b.effort, not b.no_review))
        if argv[:1] in (["projects"], ["project"]):    # the Workspace's projects (0.1.169)
            return projects_command(key, base, argv[1:])
        if argv[:1] == ["run"]:                        # code in Gink's sandbox (0.1.169)
            return run_code_command(key, base, argv[1:])
        if argv[:1] == ["workspace"]:                 # your workspace; admins: healthcare mode's safety report
            if argv[1:2] == ["safety"]:
                days = 30
                if "--days" in argv:
                    try:
                        days = int(argv[argv.index("--days") + 1])
                    except (IndexError, ValueError):
                        raise GinkError("gink workspace safety --days 30")
                r = _env_call(key, base, "GET", f"/workspace/safety?days={days}").json()
                t = r["totals"]
                print(f"{r['workspace']['name']} \u2014 last {r['days']} days (counts only, never words)")
                print(f"  patient details removed   {t['patient_details_removed']}")
                print(f"  messages stopped          {t['patient_details_stopped']}")
                print(f"  photos checked            {t['photo_checked']}")
                for p in r["by_person"]:
                    bits = [f"{p[k]} {w}" for k, w in (("patient_details_removed", "removed"), ("patient_details_stopped", "stopped"),
                                                      ("photo_checked", "photos")) if p.get(k)]
                    print(f"    {p['name'] or p['account']}: " + ", ".join(bits))
                return 0
            r = _env_call(key, base, "GET", "/workspace").json()
            w = r.get("workspace")
            if not w:
                print("You're not in a workspace (create or join one in Gink > Settings > Workspace).")
                return 0
            mode = ("on \u2014 " + ("messages with patient details are stopped" if w["patient_details"] == "stop"
                                    else "patient details are removed automatically")) if w["healthcare"] else "off"
            print(f"{w['name']}  ({r.get('role')}, {r.get('status')})\n  healthcare mode: {mode}")
            if w["healthcare"] and r.get("role") == "admin":
                print("  safety report: gink workspace safety [--days 30]")
            return 0
        if argv[:1] == ["see"]:                       # a photo: Gink works out what it needs (like the Live camera)
            if len(argv) < 2:
                raise GinkError('gink see PHOTO ["question"]   e.g. gink see label.jpg "what does this say?"')
            try:
                from gink.client import image_data_url
                url = image_data_url(argv[1])
            except OSError:
                raise GinkError(f"can't read the photo {argv[1]}")
            except Exception as exc:                          # not a photo Gink can look at
                raise GinkError(str(exc))
            question = " ".join(argv[2:]).strip() or "What's this?"
            stream_answer(key, base, [{"role": "user", "content": [{"type": "text", "text": question},
                                                                   {"type": "image_url", "image_url": {"url": url}}]}])
            return 0
        if argv[:1] == ["watch"]:                     # a video: a few frames, in order (ffmpeg), like the apps (0.1.162)
            if len(argv) < 2:
                raise GinkError('gink watch VIDEO ["question"]   e.g. gink watch clip.mp4 "why does my camera look like this?"')
            from gink.client import GinkAPIError as _SdkError, video_frames, video_parts
            try:
                frames, times, length = video_frames(argv[1])
                content = video_parts(frames, " ".join(argv[2:]).strip(), os.path.basename(argv[1]), length, times)
            except _SdkError as exc:
                raise GinkError(str(exc))
            stream_answer(key, base, [{"role": "user", "content": content}])
            return 0
        if argv[:1] == ["read"] and len(argv) > 1 and not argv[1].lower().startswith(("http://", "https://")):
            entry, rest = _option(argv[2:], "--entry")                               # a file inside an archive (0.1.175)
            listing = "--files" in rest
            rest = [a for a in rest if a != "--files"]
            return read_file_command(key, base, argv[1], " ".join(rest).strip(), entry or "", listing)    # a file (0.1.165)
        if argv[:1] in (["site"], ["sites"]):         # websites Gink hosts (0.1.165)
            return site_command(key, base, argv)
        if argv[:1] == ["edit"]:                      # files of every kind, changed in their own format (0.1.170)
            return edit_file_command(key, base, argv[1:])
        if argv[:1] == ["convert"]:
            return convert_file_command(key, base, argv[1:])
        if argv[:1] == ["make"]:
            return make_file_command(key, base, argv[1:])
        if argv[:1] == ["news"] and len(argv) == 1:   # today's stories, each with its own video (0.1.166)
            return news_command(key, base)
        if argv[:1] == ["briefing"]:                  # the morning briefing (0.1.171)
            return briefing_command(key, base, argv[1:])
        if argv[:1] == ["research"]:                  # beyond the open web, with licences (0.1.172)
            return research_command(key, base, argv[1:])
        if argv[:1] == ["sources"] and len(argv) == 1:
            return sources_command(key, base)
        if argv[:1] == ["read"]:                      # a link: a page, a PDF, a post, a reel -- opened by Gink (0.1.164)
            if len(argv) < 2:
                raise GinkError('gink read URL|FILE ["question"]   e.g. gink read https://www.facebook.com/reel/2322629778521786')
            question = " ".join(argv[2:]).strip()
            if question:                              # the server opens the link for the answer
                stream_answer(key, base, [{"role": "user", "content": f"{question}\n\n{argv[1]}"}], extra={"gink_web": "auto"})
                return 0
            r = _env_call(key, base, "POST", "/links/read", json={"url": argv[1]}).json()
            print(link_summary((r.get("links") or [{"url": argv[1], "error": "nothing came back"}])[0]))
            return 0
        if argv[:1] in (["batch"], ["batches"]):      # many requests at once, answered in the background
            sub = argv[1] if len(argv) > 1 else ("list" if argv[0] == "batches" else "")
            if sub == "list" or (argv[0] == "batches" and len(argv) == 1):
                for b in _env_call(key, base, "GET", "/batches").json()["data"]:
                    c = b["request_counts"]
                    print(f"{b['id']}  {b['status']:<10} {c['completed']}/{c['total']} done" + (f", {c['failed']} failed" if c["failed"] else "")
                          + (f"  {b['name']}" if b.get("name") else ""))
                return 0
            if sub in ("status", "results", "cancel") and len(argv) > 2:
                bid = argv[2]
                if sub == "results":
                    print(_env_call(key, base, "GET", f"/batches/{bid}/results").text, end="")
                    return 0
                b = _env_call(key, base, "POST" if sub == "cancel" else "GET", f"/batches/{bid}" + ("/cancel" if sub == "cancel" else "")).json()
                print(f"{b['id']}  {b['status']}  {b['request_counts']['completed']}/{b['request_counts']['total']} done")
                return 0
            if not sub:
                raise GinkError("gink batch FILE [--name NAME]   (one prompt per line, or JSON Lines {\"custom_id\", \"body\"})\n"
                                "gink batches | gink batch status|results|cancel BATCH_ID")
            name = ""
            if "--name" in argv:
                i = argv.index("--name")
                name = argv[i + 1] if i + 1 < len(argv) else ""
            try:
                lines = [ln for ln in open(sub, encoding="utf-8").read().splitlines() if ln.strip()]
            except OSError:
                raise GinkError(f"can't read {sub}")
            items = []
            for i, ln in enumerate(lines):
                try:
                    obj = json.loads(ln)
                except ValueError:
                    obj = None
                if isinstance(obj, dict) and "body" in obj:
                    items.append({"custom_id": str(obj.get("custom_id") or f"request-{i + 1}"), "body": obj["body"]})
                else:
                    items.append({"custom_id": f"request-{i + 1}", "body": {"messages": [{"role": "user", "content": ln}]}})
            b = _env_call(key, base, "POST", "/batches", json=dict({"requests": items}, **({"name": name} if name else {}))).json()
            print(f"{b['id']}  {b['status']}  ({len(items)} requests) -- gink batch results {b['id']} when it's done")
            return 0
        if argv[:1] == ["screen"]:                    # like Live screen view: what's on this computer's screen
            from gink.client import GinkAPIError as _SdkError, image_data_url, screen_image
            try:
                url = image_data_url(screen_image())
            except _SdkError as exc:
                raise GinkError(str(exc))
            question = " ".join(argv[1:]).strip() or "What's on my screen?"
            stream_answer(key, base, [{"role": "user", "content": [{"type": "text", "text": question},
                                                                   {"type": "image_url", "image_url": {"url": url}}]}])
            return 0
        if argv[:1] == ["places"]:                    # real places of a kind somewhere (0.1.174)
            return places_command(key, base, argv[1:])
        if argv[:1] == ["map"]:                       # places by name or address, with a map link each
            photos = "--photos" in argv                 # and a picture of each, like Gink's map cards
            want_open = "--open" in argv                # and the full map in the browser (0.1.174)
            query = " ".join(a for a in argv[1:] if a not in ("--photos", "--open")).strip()
            if not query:
                raise GinkError('gink map PLACE [--photos] [--open]   e.g. gink map "National Museum, Lagos" --photos')
            places = _env_call(key, base, "GET", "/geo/search", params={"q": query, "limit": 5}).json()["data"]
            if want_open and places:
                open_map(base, places, query)
            if not places:
                print(f"No place found for \u201c{query}\u201d.")
            for p in places:
                print(f"\U0001F4CD {p['name']}  ({p['lat']}, {p['lon']})\n   {p['display']}\n   {p['map_url']}")
                if photos:
                    try:
                        pic = _env_call(key, base, "GET", "/places/photo",
                                        params={"name": p["name"], "lat": p["lat"], "lon": p["lon"]}).json()
                        print(f"   Photo: {pic['image']}  ({pic['credit']}: {pic['page']})")
                    except GinkError:
                        print("   (no photo)")
            return 0
        if argv[:1] == ["say"]:                       # Gink's natural voice, saved as audio (its format from -o, 0.1.172)
            out, voice = "gink-voice.wav", ""
            if "-o" in argv:
                i = argv.index("-o")
                out = argv[i + 1] if i + 1 < len(argv) else out
                argv = argv[:i] + argv[i + 2:]
            if "--voice" in argv:
                i = argv.index("--voice")
                voice = argv[i + 1] if i + 1 < len(argv) else ""
                argv = argv[:i] + argv[i + 2:]
            text = " ".join(argv[1:]).strip() or (sys.stdin.read() if not sys.stdin.isatty() else "")
            if not text:
                raise GinkError('gink say "text" [-o hello.mp3] [--voice "Male (Guy)"]')
            ext = os.path.splitext(out)[1].lower().lstrip(".")
            fmt = {"wav": "wav", "mp3": "mp3", "ogg": "opus", "opus": "opus", "m4a": "aac", "aac": "aac", "flac": "flac"}.get(ext)
            if not fmt:
                raise GinkError("gink say: -o can end in .wav, .mp3, .ogg, .m4a or .flac")
            body = {"input": text[:1500], "response_format": fmt}
            if voice:
                body["voice"] = voice
            audio = _env_call(key, base, "POST", "/audio/speech", json=body).content
            with open(out, "wb") as f:
                f.write(audio)
            print(f"Saved {out} ({len(audio) // 1024} KB).")
            return 0
        if argv[:1] == ["transcribe"]:                # a voice message (any language) as text
            if len(argv) < 2:
                raise GinkError("gink transcribe RECORDING   (WAV, WebM, OGG, M4A, MP3 or FLAC)")
            try:
                raw = open(argv[1], "rb").read()
            except OSError:
                raise GinkError(f"can't read {argv[1]}")
            r = _env_call(key, base, "POST", "/audio/transcriptions", files={"file": (os.path.basename(argv[1]), raw)}).json()
            print(r.get("text", ""))
            return 0
        if argv[:1] == ["ideas"]:                     # Media Studio's looks, for --image --idea
            import httpx
            with httpx.Client(timeout=30) as c:
                cat = c.get(base + "/images/ideas").json()
            for i in cat["ideas"]:
                print(f"{i['id']:<11} {i['title']:<18} e.g. gink --image \"{i['example_subject']}\" --idea {i['id']}")
            if cat.get("looks"):                       # picked by themselves from the words
                print("automatic: " + ", ".join(i["title"] for i in cat["looks"])
                      + ' -- just say it: gink --image "an x-ray of my camera"')
            print("styles: " + ", ".join(s["id"] for s in cat["styles"]))
            return 0
        if argv[:1] == ["status"]:                      # is Gink working right now? (no key needed)
            import httpx
            st = httpx.get((base[:-3] if base.endswith("/v1") else base) + "/status", timeout=15).json()
            print({"ok": "\u2705 Gink is working normally.", "notice": "\u2139\ufe0f " + st.get("message", ""),
                   "degraded": "\u26a0\ufe0f " + st.get("message", ""), "down": "\u274c " + st.get("message", "")}.get(st["status"], st["status"]))
            for k, v in st.get("components", {}).items():
                print(f"  {k:<8} {v}")
            return 0 if st["status"] in ("ok", "notice") else 1
        if argv[:2] == ["memories", "prompt"]:          # what to ask the other AI assistant
            print(_env_call(key, base, "GET", "/memories/import-prompt").json()["prompt"])
            return 0
        if argv[:2] in (["memories", "import"], ["memories", "generate"]):
            flags = {a for a in argv[2:] if a.startswith("--")}
            rest = [a for a in argv[2:] if not a.startswith("--")]
            if argv[1] == "import":                     # what the other assistant answered
                src = rest[0] if rest else "-"
                text = sys.stdin.read() if src == "-" else open(src, encoding="utf-8").read()
                r = _env_call(key, base, "POST", "/memories/import",
                              json={"text": text, "sensitive": "--sensitive" in flags}).json()
                for m in r["data"]:
                    print("Remembered: " + m["text"])
                print(f"Added {len(r['data'])}." + (f" Skipped {r['skipped_sensitive']} about sensitive topics (--sensitive keeps them)."
                                                   if r.get("skipped_sensitive") else "")
                      + (f" Skipped {r['skipped']} Gink never keeps." if r.get("skipped") else "")
                      + (" Gink's memory is full." if r.get("memory_full") else ""))
                return 0
            text = sys.stdin.read() if rest[:1] == ["-"] or not rest else " ".join(rest)
            r = _env_call(key, base, "POST", "/memories/generate", json={
                "messages": [{"role": "user", "content": text[:20000]}], "save": "--dry-run" not in flags,
                "sensitive": "--sensitive" in flags}).json()
            for m in r["data"]:
                print(("Would remember: " if "--dry-run" in flags else "Remembered: ") + m["text"])
            if not r["data"]:
                print(r.get("note") or "Nothing lasting to remember in that.")
            return 0
        if argv[:1] in (["remember"], ["memories"], ["forget"]):    # what Gink remembers (the same as the apps)
            def memory_id(short: str) -> str:            # the id, or the start of it that `gink memories` shows
                rows = _env_call(key, base, "GET", "/memories").json()["data"]
                hits = [m["id"] for m in rows if m["id"] == short] or [m["id"] for m in rows if m["id"].startswith(short)]
                if len(hits) != 1:
                    raise GinkError("No memory with that id." if not hits else "More than one memory starts with that: use more of its id.")
                return hits[0]
            if argv[:2] == ["memories", "edit"]:          # new words for a memory (0.1.167); it keeps its id
                if len(argv) < 4:
                    raise GinkError('gink memories edit ID "I live in Kigali now"   (ids: gink memories)')
                m = _env_call(key, base, "PATCH", f"/memories/{memory_id(argv[2])}", json={"text": " ".join(argv[3:])}).json()
                print("Changed: " + m["text"])
                return 0
            if argv[0] == "remember":
                if len(argv) < 2:
                    raise GinkError('gink remember "I live in Nairobi"')
                m = _env_call(key, base, "POST", "/memories", json={"text": " ".join(argv[1:])}).json()
                print(("Updated: " if m.get("replaced") else "Remembered: ") + m["text"]
                      + (f"   (replaces: {m['replaced']})" if m.get("replaced") else ""))
            elif argv[0] == "forget":
                if len(argv) < 2:
                    raise GinkError("gink forget ID   (ids: gink memories)")
                _env_call(key, base, "DELETE", f"/memories/{memory_id(argv[1])}")
                print("Forgotten.")
            else:
                rows = _env_call(key, base, "GET", "/memories").json()["data"]
                for m in rows:
                    print(f"{m['id'][:8]}  {m['text']}")
                if not rows:
                    print('Nothing yet. Add one: gink remember "I prefer short answers"')
            return 0
        if argv[:1] == ["usage"]:                       # today's allowance, and the last days (0.1.167)
            return usage_command(key, base, argv[1:])
        if argv[:1] == ["export"]:                      # everything on the server, as a ZIP
            out = argv[1] if len(argv) > 1 else f"gink-data-{time.strftime('%Y-%m-%d')}.zip"
            data = _env_call(key, base, "GET", "/account/export.zip").content
            with open(out, "wb") as f:
                f.write(data)
            print(f"Saved {out} ({len(data) // 1024} KB)")
            return 0
        if argv[:2] == ["webhook", "secret"]:           # the secret webhooks are signed with
            print(_env_call(key, base, "GET", "/webhooks/secret").json()["secret"])
            return 0
        if argv[:1] in (["tasks"], ["task"]):
            return tasks_command(key, base, argv[1:])
        if argv[:1] == ["schedule"]:
            return schedule_command(key, base, argv[1:])
        if argv[:1] == ["env"]:
            return env_command(key, base, argv[1:])
        if argv[:1] in (["version"], ["--version"]):
            print(f"gink {__version__}")
            return 0

        ap = argparse.ArgumentParser(prog="gink", description="Gink in your terminal.",
                                     epilog="Also: gink agent \"task\" | env ... | login | logout | models | version")
        ap.add_argument("question", nargs="*", help="what to ask (leave out for a chat)")
        ap.add_argument("-m", "--model", default="", help="a model from 'gink models' (default: your account's)")
        ap.add_argument("-s", "--search", action="store_true", help="search the web; answers list their sources")
        ap.add_argument("--system", default="", help="instructions for Gink in this conversation")
        ap.add_argument("--image", metavar="PROMPT", help="make an image instead of answering")
        ap.add_argument("-o", "--output", default="", help="where to save the image (default gink-image-<time>.png)")
        ap.add_argument("--idea", default="", help="with --image: a ready-made look (gink ideas), the prompt is its subject")
        ap.add_argument("--style", default="", help="with --image: photo, 3d, illustration, sticker, anime... or your own words")
        ap.add_argument("--aspect", default="", help="with --image: 1:1, 16:9, 9:16, 4:3 or 3:4")
        ap.add_argument("--photo", default="", help="with --image: start from this photo (JPEG, PNG or WebP)")
        ap.add_argument("--save-artifacts", nargs="?", const=".", default=None, metavar="DIR",
                        help="save the finished things in the answer (pages, SVGs, documents, code files) in DIR")
        ap.add_argument("--schedule", action="store_true", help="make the scheduled tasks the answer offers")
        ap.add_argument("--no-auto", action="store_true", help="don't read linked pages or code, or search by itself")
        ap.add_argument("--project", default="", help="a Workspace project's id: the answer knows the project")
        a = ap.parse_args(argv)
        model = "gink-search" if a.search else a.model

        if a.image:
            path = make_image(key, base, a.image, a.output or f"gink-image-{int(time.time())}.png", a.idea, a.style,
                              a.aspect, a.photo)
            print(f"Saved {path}")
            return 0
        question = " ".join(a.question).strip()
        piped = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
        if not question and not piped:
            return chat(key, base, model, a.system)
        messages = ([{"role": "system", "content": a.system}] if a.system else []) + \
                   [{"role": "user", "content": with_piped_text(question, piped)}]
        extra = {} if a.no_auto else {"gink_web": "auto", "gink_code": True}   # like the apps (0.1.161)
        if a.project:
            extra["gink_project"] = project_id(key, base, a.project)
        if a.save_artifacts is not None:
            extra["gink_artifacts"] = True
        if a.schedule:
            extra["gink_tasks"] = True
        if not extra:
            stream_answer(key, base, messages, model)
            return 0
        answer = stream_answer(key, base, messages, model, extra=extra)
        if a.save_artifacts is not None:
            for path in save_artifacts(answer, a.save_artifacts):
                print(f"Saved {path}", file=sys.stderr)
        if a.schedule:
            from gink.client import schedules_in
            for offer in schedules_in(answer):
                t = _env_call(key, base, "POST", "/tasks", json=offer).json()
                print(f"Scheduled \u201c{t['title']}\u201d: {_when(t)} (results in its chat in your Gink apps)", file=sys.stderr)
        return 0
    except GinkError as exc:
        print(f"gink: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n(stopped)", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
