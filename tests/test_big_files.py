"""Big files (0.1.175): any file up to 2 GB goes up in parts (encrypted on the server's disk, read back in pieces that
seek), and is read in pieces, never whole -- an archive's list and the files that explain it, a long text's start and
end, a database's tables -- then any file inside an archive is read by its path. The apps read big files where they are
on the device; Genie unpacks a big ZIP sent in parts; the CLI and both SDKs stream files from the disk."""
import base64
import hashlib
import io
import os
import random
import sqlite3
import sys
import tarfile
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cli"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import pytest

from ginkassistant.services import attachments as A, big_files as B, resumable as R

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
read = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()
NOISE = random.Random(5).randbytes(300_000)


def project_zip(extra_mb: int = 0) -> bytes:
    """A project's ZIP: a README, a manifest, code, pictures -- and (extra_mb) big stored files to make it big."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("harbour/README.md", "# Harbour Tracker\nFerry times between Lagos Island and Ikorodu.\n")
        z.writestr("harbour/package.json", '{"name": "harbour-tracker", "version": "2.0.0"}')
        z.writestr("harbour/src/routes.py", "def routes():\n    return ['Lagos Island', 'Ikorodu']\n")
        z.writestr("harbour/src/app/util.js", "export const knots = (kmh) => kmh / 1.852;\n")
        z.writestr("harbour/node_modules/left/index.js", "module.exports = 'not read'")
        z.writestr("harbour/docs/notes.txt", "Dry season timetable starts in November.\n")
        for i in range(extra_mb):
            z.writestr(zipfile.ZipInfo(f"harbour/assets/photo{i}.jpg"), NOISE * 4, compress_type=zipfile.ZIP_STORED)
    return buf.getvalue()


@pytest.fixture
def small_whole(monkeypatch):
    """Files over 64 KB count as big here, so small test files take the big-file paths."""
    monkeypatch.setattr(B, "WHOLE", 64 * 1024)


# ---------------------------------------------------------------- uploads that read in pieces
def test_an_upload_reads_back_in_pieces_that_seek(tmp_path):
    up = R.Uploads(folder=str(tmp_path / "up"))
    raw = random.Random(1).randbytes(3_000_000)
    u = up.start("ama@example.com", "data.bin", len(raw), fingerprint="data.bin|3000000|1")
    at, sizes = 0, [700_001, 1, 1_048_576, 400_000]
    for i in range(100):
        if at >= len(raw):
            break
        at = up.put("ama@example.com", u["id"], at, raw[at:at + sizes[i % 4]])["received"]
    stored = open(up._all[u["id"]].path, "rb").read()
    assert raw[:4096] not in stored and len(stored) > len(raw)                 # encrypted on disk
    with up.open("ama@example.com", u["id"]) as f:
        rnd = random.Random(2)
        for _ in range(200):                                                  # any piece, anywhere
            pos, n = rnd.randrange(len(raw)), rnd.randrange(1, 300_000)
            f.seek(pos)
            assert f.read(n) == raw[pos:pos + n]
        f.seek(-10, 2)
        assert f.read() == raw[-10:] and f.tell() == len(raw)
        assert f.seekable() and f.readable() and not f.writable()
    # the same file again (a reload): the upload already started, not a new one
    again = up.start("ama@example.com", "data.bin", len(raw), fingerprint="data.bin|3000000|1")
    assert again["id"] == u["id"] and again["received"] == len(raw) and again["max_size"] == R.upload_max()
    assert up.start("kofi@example.com", "data.bin", len(raw), fingerprint="data.bin|3000000|1")["id"] != u["id"]   # theirs only
    out = up.copy_to("ama@example.com", u["id"], str(tmp_path / "copy.bin"))
    assert hashlib.sha256(open(out, "rb").read()).digest() == hashlib.sha256(raw).digest()


def test_upload_limits_come_from_the_environment_and_the_disk(tmp_path, monkeypatch):
    up = R.Uploads(folder=str(tmp_path / "up"))
    assert R.upload_max() == 2048 * 1024 * 1024 and R.MAX_CHUNK == 8 * 1024 * 1024
    with pytest.raises(R.UploadError) as e:
        up.start("ama@example.com", "film.mkv", 2049 * 1024 * 1024)
    assert e.value.status == 413 and "2.0 GB" in str(e.value)
    monkeypatch.setenv("GINK_UPLOAD_MAX_MB", "50")
    with pytest.raises(R.UploadError) as e:
        up.start("ama@example.com", "big.zip", 51 * 1024 * 1024)
    assert e.value.status == 413 and "50 MB" in str(e.value)
    monkeypatch.delenv("GINK_UPLOAD_MAX_MB")
    # the disk would fill: refused before a byte is sent (507), with how much room there is
    monkeypatch.setattr(R.shutil, "disk_usage", lambda p: type("U", (), {"free": 900 * 1024 * 1024})())
    with pytest.raises(R.UploadError) as e:
        up.start("ama@example.com", "backup.tar", 600 * 1024 * 1024)
    assert e.value.status == 507 and e.value.code == "no_room"
    ok = up.start("ama@example.com", "small.tar", 100 * 1024 * 1024)        # leaves the 512 MB reserve
    assert ok["received"] == 0
    # an upload too big to give whole (edit, convert) says so -- it's read in pieces instead
    monkeypatch.setattr(R, "READ_WHOLE", 1000)
    u = up.start("ama@example.com", "notes.txt", 2000)
    up.put("ama@example.com", u["id"], 0, b"x" * 2000)
    with pytest.raises(R.UploadError) as e:
        up.read("ama@example.com", u["id"], limit=1000)
    assert e.value.status == 413 and "in pieces" in str(e.value)


# ---------------------------------------------------------------- what's read from a big file
def test_a_big_zip_says_what_it_holds_and_reads_what_explains_it(small_whole):
    raw = project_zip(extra_mb=2)
    att = B.describe(io.BytesIO(raw), "harbour.zip")
    assert att.kind == "text" and att.size == len(raw) and "harbour.zip: a ZIP archive" in att.text
    assert "Everything is in the folder harbour/" in att.text and "Kinds:" in att.text
    text = att.text
    assert "--- harbour/README.md ---" in text and "Ferry times" in text and "harbour-tracker" in text
    assert text.index("README.md ---") < text.index("package.json ---") < text.index("routes.py ---")   # what explains it first
    assert "not read" not in text                                              # node_modules is listed, never read
    assert "harbour/node_modules/left/index.js" in [e["path"] for e in att.entries]
    assert att.note.endswith("files") and att.entries_total == len(att.entries) == 8
    assert "ask about any other file in it by its name or path" in text


def test_a_tar_gz_a_csv_a_database_and_a_binary(small_whole, tmp_path):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, data in (("site/README.txt", b"Backup of the Kumasi market site."), ("site/raw.bin", NOISE)):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    att = B.describe(io.BytesIO(buf.getvalue()), "site-backup.tar.gz")
    assert "a TAR archive (gzip)" in att.text and "Kumasi market" in att.text and len(att.entries) == 2
    rows = "date,city,amount\n" + "".join(f"2026-11-{1 + i % 28:02d},Mombasa,{i}\n" for i in range(20000))
    csv = B.describe(io.BytesIO(rows.encode()), "sales.csv")
    assert "a CSV table" in csv.text and "20,001 lines" in csv.text and "Columns: date, city, amount" in csv.text
    assert "--- the start ---" in csv.text and "Mombasa,19999" in csv.text            # its start and its end
    db = tmp_path / "shop.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table orders (id integer primary key, item text, photo blob)")
    con.executemany("insert into orders (item, photo) values (?, ?)", [(f"basket {i}", NOISE[:5000]) for i in range(40)])
    con.commit()
    con.close()
    with open(db, "rb") as f:
        shop = B.describe(f, "shop.sqlite")
    assert "Table orders (40 rows): id, item, photo" in shop.text and "[5,000 bytes]" in shop.text
    firmware = b"\x00\x01Firmware for the Accra weather station, version 3\x00" + NOISE
    bin_att = B.describe(io.BytesIO(firmware), "station.bin")
    assert "Firmware for the Accra weather station" in bin_att.text
    assert len(bin_att.text) < 2000                                            # its words, not the noise around them


def test_office_files_big_with_pictures_keep_their_text(small_whole):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        z.writestr("word/document.xml", '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
                   'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Rainy season plan for Kisumu</w:t></w:r></w:p>'
                   '</w:body></w:document>')
        for i in range(3):
            z.writestr(f"word/media/image{i}.png", NOISE)
    att = B.describe(io.BytesIO(buf.getvalue()), "plan.docx")
    assert "Rainy season plan for Kisumu" in att.text and "its 3 pictures and other media aren't read" in att.text


def test_a_zip_bomb_is_listed_never_unpacked(small_whole):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.md", "Read me.")
        z.writestr("zeros.txt", b"0" * (120 * 1024 * 1024))                    # 120 MB of zeros: a few hundred KB packed
    raw = buf.getvalue()
    assert len(raw) < 1024 * 1024
    att = B.describe(io.BytesIO(raw), "bomb.zip")
    assert "zeros.txt" in att.text and "Read me." in att.text and "000000000000" not in att.text
    with pytest.raises(A.AttachmentError) as e:
        B.read_entry(io.BytesIO(raw), "bomb.zip", "zeros.txt")
    assert "too big to read here" in str(e.value)


def test_files_inside_an_archive_by_their_path_or_name():
    raw = project_zip()
    paths = [e["path"] for e in B.entries(io.BytesIO(raw), "harbour.zip")["entries"]]
    assert B.mentioned(paths, "What does routes.py do, and app/util.js?") == ["harbour/src/routes.py",
                                                                             "harbour/src/app/util.js"]
    assert B.mentioned(paths, "summarise the README.md please") == ["harbour/README.md"]
    assert B.mentioned(paths, "what's new this week?") == []
    entry = B.describe_entry(io.BytesIO(raw), "harbour.zip", "harbour/src/routes.py")
    assert entry.name == "harbour.zip: harbour/src/routes.py" and "Ikorodu" in entry.text
    with pytest.raises(A.AttachmentError) as e:
        B.read_entry(io.BytesIO(raw), "harbour.zip", "harbour/missing.py")
    assert str(e.value).startswith("There's no harbour/missing.py")
    with pytest.raises(B.TooBig):
        B.read_entry(io.BytesIO(raw), "harbour.zip", "harbour/README.md", limit=10)
    blocks = b"".join(B.iter_entry(io.BytesIO(raw), "harbour.zip", "harbour/docs/notes.txt"))
    assert blocks == b"Dry season timetable starts in November.\n"


# ---------------------------------------------------------------- the apps: big files where they are on the device
def test_the_apps_read_a_big_file_where_it_is_and_the_files_a_message_names(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "MAX_FILE_BYTES", 64 * 1024)
    monkeypatch.setattr(B, "WHOLE", 64 * 1024)
    path = tmp_path / "harbour.zip"
    path.write_bytes(project_zip(extra_mb=1))
    att = A.load_path(str(path))
    assert att.path == str(path) and att.raw == b"" and att.entries                 # never read whole
    prompt = A.build_prompt_text("What does routes.py return?", [att])
    assert '<attached_file name="harbour.zip: harbour/src/routes.py"' in prompt and "Lagos Island" in prompt
    assert A.build_prompt_text("Thanks!", [att]).count("<attached_file") == 1      # nothing named: only the archive
    small = tmp_path / "small.zip"
    small.write_bytes(project_zip())
    monkeypatch.setattr(A, "MAX_FILE_BYTES", 20 * 1024 * 1024)
    s_att = A.load_path(str(small))
    assert s_att.raw and len(s_att.entries) == 6                                    # small: in memory, its files listed
    assert "harbour/docs/notes.txt" in A.build_prompt_text("what's in notes.txt?", [s_att])


def test_the_apps_take_big_dropped_files_in_pieces_and_any_file_from_the_menu():
    page = read("src", "ginkassistant", "ui", "web_chat_view.py")
    assert "function handOver(file, name)" in page and "ginkEmit('attach_part'" in page and "' is over 20 MB.'" not in page
    screen = read("src", "ginkassistant", "ui", "main_screen.py")
    assert 'elif kind == "attach_part"' in screen and "async def take_part(" in screen and "exts = None" in screen
    worker = read("src", "ginkassistant", "services", "groq_worker.py")
    assert "async def _send_in_parts(" in worker and '"fingerprint": f"{name}|{size}|{stamp}"' in worker


# ---------------------------------------------------------------- the server
@pytest.fixture
def srv(genie_srv, tmp_path, monkeypatch):
    b, c, h = genie_srv
    b._UPLOADS["store"] = R.Uploads(folder=str(tmp_path / "uploads"))
    monkeypatch.setattr(B, "WHOLE", 64 * 1024)
    B._LISTS.clear()
    yield b, c, h
    b._UPLOADS["store"] = None


def send(c, h, raw: bytes, name: str, base: str = "/uploads", part: int = 100_000) -> str:
    up = c.post(base, headers=h, json={"name": name, "size": len(raw), "fingerprint": f"{name}|{len(raw)}|7"}).json()
    at = up["received"]
    while at < len(raw):
        at = c.put(f"{base}/{up['id']}?offset={at}", headers=h, content=raw[at:at + part]).json()["received"]
    return up["id"]


def test_the_web_app_reads_a_big_archive_and_any_file_in_it(srv):
    b, c, h = srv
    raw = project_zip(extra_mb=1)
    uid = send(c, h, raw, "harbour.zip")
    got = c.post("/attachments/read", headers=h, json={"name": "harbour.zip", "upload_id": uid}).json()
    assert got["kind"] == "text" and "Ferry times" in got["text"] and got["upload_id"] == uid
    assert got["entries_total"] == 7 and "harbour/src/routes.py" in got["entries"] and got["size"] == len(raw)
    listed = c.get(f"/uploads/{uid}/entries?limit=3", headers=h).json()
    assert listed["format"] == "zip" and listed["total"] == 7 and len(listed["data"]) == 3 and listed["has_more"]
    named = c.post(f"/uploads/{uid}/entries", headers=h, json={"mentioned": "what does routes.py return?"}).json()
    assert [e["path"] for e in named["data"]] == ["harbour/src/routes.py"]
    folder = c.post(f"/uploads/{uid}/entries", headers=h, json={"prefix": "harbour/src/"}).json()
    assert {e["path"] for e in folder["data"]} == {"harbour/src/routes.py", "harbour/src/app/util.js"}
    one = c.post(f"/uploads/{uid}/entry", headers=h, json={"path": "harbour/src/routes.py"}).json()
    assert one["object"] == "entry" and "Lagos Island" in one["text"] and one["name"] == "harbour.zip: harbour/src/routes.py"
    assert c.post(f"/uploads/{uid}/entry", headers=h, json={"path": "nope.txt"}).status_code == 404
    assert c.post(f"/uploads/{uid}/entry", headers=h, json={}).status_code == 400
    dl = c.post(f"/uploads/{uid}/download", headers=h, json={"path": "harbour/docs/notes.txt"})
    assert dl.status_code == 200 and dl.content == b"Dry season timetable starts in November.\n"
    assert 'filename="notes.txt"' in dl.headers["content-disposition"]
    whole = c.post(f"/uploads/{uid}/download", headers=h, json={})
    assert whole.content == raw
    # only its owner; the same file again carries on (already all there)
    eve = {"Authorization": "Bearer " + b._token_response("eve@example.com", "Eve")["token"]}
    assert c.post(f"/uploads/{uid}/entry", headers=eve, json={"path": "harbour/src/routes.py"}).status_code == 404
    again = c.post("/uploads", headers=h, json={"name": "harbour.zip", "size": len(raw), "fingerprint": "harbour.zip|%d|7" % len(raw)}).json()
    assert again["id"] == uid and again["complete"]
    assert c.delete(f"/uploads/{uid}", headers=h).json()["deleted"] is True
    assert c.get(f"/uploads/{uid}/entries", headers=h).status_code == 404


def test_developers_read_big_files_and_archives_with_an_api_key(srv):
    b, c, h = srv
    key = {"Authorization": "Bearer " + b._create_api_key("ib@example.com", "k")["key"]}
    rows = ("city,ferries\n" + "Lagos,12\n" * 30000).encode()
    uid = send(c, key, rows, "ferries.csv", base="/v1/uploads")
    got = c.post("/v1/files/read", headers=key, json={"upload_id": uid}).json()
    assert "30,001 lines" in got["text"] and got["characters"] == len(got["text"]) and got["upload_id"] == uid
    zuid = send(c, key, project_zip(extra_mb=1), "harbour.zip", base="/v1/uploads")
    assert c.post("/v1/files/read", headers=key, json={"upload_id": zuid}).json()["entries_total"] == 7
    entry = c.post(f"/v1/uploads/{zuid}/entry", headers=key, json={"path": "harbour/README.md"}).json()
    assert "Ferry times" in entry["text"]
    assert c.get(f"/v1/uploads/{zuid}/entries", headers=key).json()["total"] == 7
    assert c.post(f"/v1/uploads/{zuid}/download", headers=key, json={"path": "harbour/README.md"}).content.startswith(b"# Harbour")
    not_zip = c.get(f"/v1/uploads/{uid}/entries", headers=key)
    assert not_zip.status_code == 422 and "isn't an archive" in not_zip.json()["error"]["message"]
    spec = c.get("/v1/openapi.json").json()["paths"]
    assert {"/uploads/{id}/entries", "/uploads/{id}/entry", "/uploads/{id}/download",
            "/environments/{environment_id}/import"} <= set(spec)


def test_genie_unpacks_a_big_zip_sent_in_parts(srv):
    b, c, h = srv
    raw = project_zip(extra_mb=1)
    pid = c.post("/genie/projects", headers=h, json={"name": "Harbour"}).json()["project"]["id"]
    uid = send(c, h, raw, "harbour.zip")
    r = c.post(f"/genie/projects/{pid}/import", headers=h, json={"upload_id": uid})
    assert r.status_code == 200, r.text
    got = r.json()
    assert {"README.md", "package.json", "src/routes.py", "src/app/util.js", "docs/notes.txt"} <= set(got["imported"])
    assert not any("node_modules" in p for p in got["imported"])
    assert c.get(f"/uploads/{uid}", headers=h).status_code == 404                  # imported: the upload is gone
    big = base64.b64encode(b"x" * 10_000_001).decode()
    too = c.post(f"/genie/projects/{pid}/import", headers=h, json={"zip_b64": big})
    assert too.status_code == 422 and "upload_id" in too.json()["detail"]
    page = read("src", "ginkassistant", "services", "web_app", "genie.html")
    assert "function uploadZip(file, progress)" in page and "upload_id: upId" in page and "BIG_ZIP" in page


def test_the_server_log_never_shows_what_follows_a_question_mark():
    import logging
    from ginkassistant.services import backend_server as b
    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                            ("1.2.3.4:5", "GET", "/places/nearby?q=pharmacies+near+my+house", "1.1", 200), None)
    assert b._NoQueryInLog().filter(rec) and "pharmacies" not in rec.getMessage() and "/places/nearby?" in rec.getMessage()
    assert any(isinstance(f, b._NoQueryInLog) for f in logging.getLogger("uvicorn.access").filters)


# ---------------------------------------------------------------- the web app, the CLI and the SDKs
def test_the_web_app_sends_big_files_that_carry_on_and_reads_named_files():
    bridge = read("webapp", "bridge.js")
    for must in ("var UP = { max: 2 * 1024 * 1024 * 1024", "fingerprint: fingerprint", "function upNote(",
                 "function archiveParts(", '"/entries", { mentioned:', "slot.archive = true", "gone.cancelled = true",
                 "if (r.ok && took < 1.5 && part < top) part = Math.min(top, part * 2);"):
        assert must in bridge, must
    built = read("src", "ginkassistant", "services", "web_app", "index.html")
    assert "function archiveParts(" in built and "function handOver(file, name)" in built


def test_cli_and_sdks_stream_big_files_from_the_disk(srv, tmp_path, monkeypatch):
    b, c, h = srv
    import gink
    from gink import client as gc
    assert gink.__version__ == "0.3.29" and gc.UPLOAD_PART_MAX == 8 * 1024 * 1024
    monkeypatch.setattr(gc, "UPLOAD_OVER", 64 * 1024)                  # a "big" file here: over 64 KB
    key = b._create_api_key("ib@example.com", "k")["key"]
    sdk = gink.Client(api_key=key, base_url="http://testserver/v1", http=c)   # the test server
    path = tmp_path / "harbour.zip"
    path.write_bytes(project_zip(extra_mb=1))
    seen = []
    found = sdk.files.read(str(path), on_progress=lambda sent, total: seen.append((sent, total)))
    assert "Ferry times" in found.text and seen[-1] == (path.stat().st_size, path.stat().st_size)
    assert [e["path"] for e in sdk.uploads.entries(found.upload_id, mentioned="open util.js").data] == ["harbour/src/app/util.js"]
    assert "knots" in sdk.uploads.entry(found.upload_id, "harbour/src/app/util.js").text
    out = sdk.uploads.download(found.upload_id, "harbour/README.md", to=str(tmp_path / "README.md"))
    assert open(out, "rb").read().startswith(b"# Harbour Tracker")
    again = sdk.uploads.create(str(path))                                   # the same file: carries on (already there)
    assert again.id == found.upload_id
    env = sdk.environments.create("Harbour agent")                          # agents: a whole project, any size
    done = env.import_zip(str(path))
    assert {"README.md", "src/routes.py", "src/app/util.js"} <= set(done.imported)
    assert env.download("src/routes.py").startswith(b"def routes():")
    bad = c.post(f"/v1/environments/{env.id}/import", headers={"Authorization": "Bearer " + key}, json={})
    assert bad.status_code == 400 and "upload_id" in bad.json()["error"]["message"]
    js = read("sdk", "js", "index.js")
    for must in ("export const UPLOAD_PART_MAX", "fingerprint: `${fname}|${blob.size}|${stamp}`", "entries: (id,",
                 "entry: (id, path)", "download: async (id, path", "fs.openAsBlob", "async importZip(file"):
        assert must in js, must
    dts = read("sdk", "js", "index.d.ts")
    assert "export interface EntryList" in dts and "onProgress?: (sent: number, total: number) => void" in dts
    cli = read("cli", "gink_cli", "main.py")
    assert "--entry PATH reads one" in cli and '"fingerprint": f"{name}|{size}|{stamp}"' in cli and "--files" in cli


def test_a_big_file_dropped_on_the_app_arrives_in_pieces_and_is_read_where_it_is(tmp_path, monkeypatch):
    """The app's page hands a big dropped file over in pieces (attach_part); the app writes them to its cache, reads
    the file there, and a message naming a file inside it gets that file too."""
    import asyncio
    import toga  # noqa: F401 -- the dummy backend
    import ginkassistant.app as app_mod
    from ginkassistant.app import GinkAssistantApp
    from ginkassistant.ui import main_screen, web_chat_view
    from ginkassistant.services import groq_worker
    monkeypatch.setattr(app_mod, "is_desktop", lambda: False)
    monkeypatch.setattr(A, "MAX_FILE_BYTES", 64 * 1024)
    monkeypatch.setattr(B, "WHOLE", 64 * 1024)
    app = GinkAssistantApp("Gink", "com.amgib.ginkassistant")
    for attr in ("data", "config", "cache"):
        monkeypatch.setattr(type(app.paths), attr, property(lambda self: tmp_path), raising=False)
    app._setup_task_system()
    js, asked = [], []

    async def record_js(self, script):
        js.append(script)

    async def no_speak(*a, **k):
        pass

    async def fake_ask(self, query, on_token=None, system_prompt=None, on_status=None, attachments=None, **k):
        asked.append((query, list(attachments or []), A.build_prompt_text(query, attachments or [])))
        return "It returns the two stops."
    monkeypatch.setattr(web_chat_view.WebChatFeed, "_js", record_js)
    monkeypatch.setattr(main_screen.voice_bridge, "speak", no_speak)
    monkeypatch.setattr(groq_worker.GroqBrain, "ask", fake_ask)
    raw = project_zip(extra_mb=1)
    pieces = [[{"type": "attach_part", "value": {"id": "h1abc", "name": "harbour.zip", "size": len(raw), "offset": at,
                                                 "data": base64.b64encode(raw[at:at + 300_000]).decode(),
                                                 "last": at + 300_000 >= len(raw)}}] for at in range(0, len(raw), 300_000)]
    queued = pieces + [[], [], [], [], [{"type": "send", "value": "What does routes.py return?"}]]

    async def fake_poll(self):
        return queued.pop(0) if queued else []
    monkeypatch.setattr(web_chat_view.WebChatFeed, "poll", fake_poll)

    async def go():
        main_screen.build_main_screen(app, "ama@example.com")
        for _ in range(80):
            await asyncio.sleep(0.05)
            if asked:
                break
        app._main_screen_token = None
        app.task_scheduler.stop()
    asyncio.run(go())
    assert asked, [s[:80] for s in js if "setAttachments" in s]
    query, atts, prompt = asked[0]
    assert [a.name for a in atts] == ["harbour.zip"] and atts[0].entries and atts[0].raw == b""
    assert atts[0].path == str(tmp_path / "dropped" / "h1abc" / "harbour.zip")      # kept on the device, its own name
    assert open(atts[0].path, "rb").read() == raw
    assert '<attached_file name="harbour.zip: harbour/src/routes.py">' in prompt and "Lagos Island" in prompt
    assert any(s.startswith("setAttachments(") and "harbour.zip" in s for s in js)
