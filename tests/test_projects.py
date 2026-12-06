"""Projects in the Workspace (0.1.169): every kind of project, its instructions, files and chats -- kept and synced
by the apps, the web app and the server alike; a project's chat (and agent) starts knowing the project; the API,
both SDKs and the CLI; the page, in a real browser."""
import base64, json, os, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import pytest
from ginkassistant.services import projects as P


TRIP = {"name": "Kyoto in April", "kind": "travel", "instructions": "We like quiet temples and good food.",
        "files": [{"name": "hotels.md", "text": "\n".join(f"Hotel {i}: near Gion, {9000 + i * 150} yen a night, breakfast "
                                                              "included, ten minutes from the station" for i in range(400)),
                   "added": 1},
                  {"name": "trains.txt", "text": "\n".join(f"Note {i}: the JR pass and shinkansen tickets to Osaka and "
                                                               "Nara, day trips, the Haruka airport express" for i in range(400)),
                   "added": 2},
                  {"name": "packing.md", "text": "An umbrella, comfortable shoes, a power adapter.", "added": 3}],
        "created": 10, "pinned": False}
OTHERS = [{"title": "Day one around Gion", "summary": "Planned day one: Yasaka shrine, Hanamikoji, dinner in Pontocho."},
          {"title": "Budget", "summary": ""}]


# ---------------------------------------------------------------- the kinds
def test_every_kind_of_project_is_there_with_what_it_needs():
    ids = [k[0] for k in P.KINDS]
    assert len(ids) == len(set(ids)) >= 18
    for want in ("general", "work", "study", "coding", "writing", "research", "business", "marketing", "personal",
                 "travel", "health", "money", "home", "creative", "events", "jobs", "language", "admin"):
        assert want in ids
    for k in P.kinds_public():
        assert k["label"] and k["emoji"] and k["blurb"] and len(k["starters"]) == 3
        assert k["color"].startswith("#") and len(k["color"]) == 7
        assert k["id"] == "general" or len(k["instructions"]) > 60          # every kind starts with instructions
    assert P.kind("nonsense")["id"] == "general"
    # starters fit any project of the kind (no place or language picked for them)
    for word in ("Kyoto", "Lisbon", "Nairobi", "Japanese", "Spanish", "KES"):
        assert not any(word in s for k in P.KINDS for s in k[6])


def test_clean_keeps_every_field_in_its_limits():
    files = [{"name": "notes.md", "text": "old"}, {"name": "NOTES.md", "text": "new"}, {"name": "a/b\\c.txt", "text": "x"},
             {"name": "", "text": "no name"}, {"name": "blank.txt", "text": "   "}, "not a file"]
    p = P.clean({"name": "  My\n trip  ", "kind": "spaceship", "instructions": "  Be brief.  ", "files": files, "pinned": 1})
    assert p["name"] == "My trip" and p["kind"] == "general" and p["instructions"] == "Be brief." and p["pinned"] is True
    assert [f["name"] for f in p["files"]] == ["NOTES.md", "a_b_c.txt"] and p["files"][0]["text"] == "new"
    assert P.clean({})["name"] == "Untitled project"
    big = [{"name": f"f{i}.txt", "text": "x" * 250_000} for i in range(4)]        # 1,000k characters: two fit
    kept = P.clean({"files": big})["files"]
    assert [f["name"] for f in kept] == ["f2.txt", "f3.txt"] and sum(f["chars"] for f in kept) <= P.TOTAL_CHARS_MAX
    many = P.clean({"files": [{"name": f"n{i}.md", "text": "t"} for i in range(60)]})["files"]
    assert len(many) == P.FILES_MAX and many[-1]["name"] == "n59.md"
    s = P.summary(TRIP)
    assert "text" not in s["files"][0] and s["chars"] == sum(len(f["text"]) for f in TRIP["files"])


# ---------------------------------------------------------------- what the AI reads
def test_a_projects_chat_starts_knowing_the_project():
    msgs = P.context_messages(TRIP, "How much is the JR pass?", OTHERS)
    assert [m["role"] for m in msgs] == ["system", "system"]
    brief, files = msgs[0]["content"], msgs[1]["content"]
    assert '"Kyoto in April" (Travel: trips, bookings and things to see)' in brief
    assert "We like quiet temples and good food." in brief
    assert "- Day one around Gion: Planned day one: Yasaka shrine" in brief and "- Budget" in brief
    assert files.startswith(P.FILES_HEAD) and len(files) < P.CONTEXT_FILES_CHARS + 2000
    first = files.index("--- ")
    assert files[first:].startswith("--- trains.txt (parts of it)")         # the file about the question comes first
    assert "packing.md" in files                                            # small files still fit, or are named
    # a project without files: just the brief
    assert len(P.context_messages(dict(TRIP, files=[]), "hi")) == 1
    # small files go whole
    small = P.files_note(dict(TRIP, files=[{"name": "a.md", "text": "Alpha"}, {"name": "b.md", "text": "Beta"}]), "x")
    assert small == P.FILES_HEAD + " (use them when they help, and say which file you used):\n--- a.md ---\nAlpha\n--- b.md ---\nBeta"


def test_files_too_long_for_one_chat_give_their_most_relevant_parts():
    pages = [{"name": f"chapter{i}.md", "text": "\n".join(f"Chapter {i} paragraph {j}: " + ("cell biology " * 20)
                                                            for j in range(60))} for i in range(8)]
    pages.append({"name": "mitochondria.md", "text": "Mitochondria make ATP through respiration.\n" * 30})
    note = P.files_note({"name": "Biology", "kind": "study", "files": pages}, "How do mitochondria make ATP?")
    assert note.index("--- mitochondria.md") < note.index("--- chapter")
    assert "Also in the project, not shown here" in note and "chapter" in note.split("Also in the project")[1]
    # no question words: the newest files first
    newest = P.files_note({"name": "Biology", "kind": "study", "files": pages}, "")
    assert newest.split("\n")[1].startswith("--- mitochondria.md")
    # parts, cut at line ends
    parts = P.chunks("a\n" + "b" * 3100 + "\nc", 1500)
    assert parts[0] == "a" and all(len(p) <= 1500 for p in parts) and parts[-1].endswith("c")


def test_context_fit_shortens_a_projects_files_and_nothing_else():
    from ginkassistant.services import context_fit
    assert context_fit.PROJECT_FILES_HEAD == P.FILES_HEAD
    files = P.files_note(TRIP, "JR pass")
    msgs = [{"role": "system", "content": "You are Gink."}, {"role": "system", "content": P.brief(TRIP, OTHERS)},
            {"role": "system", "content": files}, {"role": "user", "content": "How much is the JR pass?"}]
    out, _room, notes = context_fit.fit(msgs, 3500, 512, level=1)
    assert any("project's files left out" in n for n in notes)
    assert out[0]["content"] == "You are Gink." and out[1]["content"] == msgs[1]["content"]       # never shortened
    cut = out[2]["content"]
    assert cut.startswith(P.FILES_HEAD) and len(cut) < len(files) and "name a file to see it" in cut
    assert "trains.txt" in cut                                              # its most relevant part stays
    same, _room, n2 = context_fit.fit(msgs, 200_000, 512, level=1)
    assert same[2]["content"] == files and not n2                           # room enough: nothing changes


def test_the_web_app_reads_projects_exactly_like_the_apps(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node not installed")
    from ginkassistant.ui import projects_page
    cases = [(TRIP, "How much is the JR pass and the shinkansen?", OTHERS), (TRIP, "", []),
             ({"name": "Biology", "kind": "study", "instructions": "", "files": [{"name": "ch.md", "text": "Cells " * 6000}]},
              "cells", [{"title": "Quiz", "summary": "Ten questions."}]),
             ({"name": " x ", "kind": "bad", "files": [{"name": "a/b.md", "text": "one"}, {"name": "A/B.md", "text": "two"}]}, "", [])]
    js = ("var window = globalThis;\n" + projects_page.logic_js() + "\nvar cases = " + json.dumps(cases) + ";\n"
          "console.log(JSON.stringify(cases.map(function (c) { var G = GinkProjects; return {clean: G.clean(c[0]), "
          "summary: G.summary(c[0]), ctx: G.contextMessages(c[0], c[1], c[2]), words: G.words(c[1]).sort()}; })));")
    (tmp_path / "parity.js").write_text(js, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "parity.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    for (proj, q, others), web in zip(cases, got):
        assert web["clean"] == json.loads(json.dumps(P.clean(proj)))
        assert web["summary"] == json.loads(json.dumps(P.summary(proj)))
        assert web["ctx"] == P.context_messages(proj, q, others)
        assert web["words"] == sorted(P.words(q))


# ---------------------------------------------------------------- the apps' store, history and sync
def test_project_store_keeps_projects_files_and_syncs_them(tmp_path):
    a, b = P.ProjectStore(tmp_path / "a.db"), P.ProjectStore(tmp_path / "b.db")
    made = a.create("Kyoto in April", "travel")
    assert P.ID_RE.match(made["id"]) and made["instructions"] == P.kind("travel")["instructions"]
    assert a.create("Empty", "work", instructions="")["instructions"] == ""
    a.add_file(made["id"], "hotels.md", "Hotel Gion: 9,000 yen")
    a.add_file(made["id"], "HOTELS.md", "Hotel Gion: 9,500 yen")                 # the same name: replaced
    assert [f["name"] for f in a.get(made["id"])["files"]] == ["HOTELS.md"]
    assert a.file_text(made["id"], "HOTELS.md") == "Hotel Gion: 9,500 yen"
    with pytest.raises(ValueError, match="no text"):
        a.add_file(made["id"], "blank.md", "  ")
    with pytest.raises(ValueError, match="too long"):
        a.add_file(made["id"], "book.txt", "x" * (P.FILE_CHARS_MAX + 1))
    a.update(made["id"], name="Kyoto and Osaka", pinned=True)
    assert a.list()[0]["name"] == "Kyoto and Osaka" and a.list()[0]["pinned"] is True
    assert b.apply_remote(a.changes_since(0)) == 2
    assert {p["name"] for p in b.list()} == {"Kyoto and Osaka", "Empty"}
    assert b.apply_remote(a.changes_since(0)) == 0                              # nothing newer
    a.delete(made["id"])
    b.apply_remote(a.changes_since(0))
    assert [p["name"] for p in b.list()] == ["Empty"]
    assert b.apply_remote([{"id": "../../etc", "updated": time.time() + 9, "payload": {"name": "x"}}]) == 0
    with pytest.raises(ValueError):
        a.update(made["id"], name="gone")


def test_a_chat_belongs_to_a_project_and_keeps_it_through_sync(tmp_path):
    from test_sync_attach_memory_briefing import _Hist
    h, other = _Hist(tmp_path / "a.db"), _Hist(tmp_path / "b.db")
    h.save_message("s1", "user", "Which JR pass do we need?")
    h.save_message("s1", "assistant", "The 7-day pass.")
    h.save_message("s2", "user", "Plan day one around Gion")
    h.set_project("s1", "prj_0123456789abcdef")
    h.set_project("s2", "prj_0123456789abcdef")
    assert h.get_project("s1") == "prj_0123456789abcdef" and h.get_meta()["s2"]["project"] == "prj_0123456789abcdef"
    chats = h.chats_in_project("prj_0123456789abcdef", exclude="s2")
    assert [c["title"] for c in chats] == ["Which JR pass do we need?"]
    other.apply_remote(h.changes_since(0))
    assert other.get_project("s1") == "prj_0123456789abcdef"
    # a copy from an older Gink (no "project" in it) doesn't take the chat out of its project
    old = [dict(d, updated=d["updated"] + 5, payload={k: v for k, v in d["payload"].items() if k != "project"})
           for d in h.changes_since(0) if d["id"] == "s1"]
    other.apply_remote(old)
    assert other.get_project("s1") == "prj_0123456789abcdef"
    assert h.clear_project("prj_0123456789abcdef") == 2 and h.get_project("s1") == ""
    assert h.chats_in_project("") == []


def test_the_sync_service_carries_projects(tmp_path):
    from ginkassistant.services.sync import SyncService
    src = open(os.path.join(ROOT, "src", "ginkassistant", "services", "sync.py"), encoding="utf-8").read()
    assert 'self.sources["projects"] = self.projects' in src
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    assert "sync_service.projects = app.projects" in main and "brain.projects = app.projects" in main
    app_py = open(os.path.join(ROOT, "src", "ginkassistant", "app.py"), encoding="utf-8").read()
    assert 'self.projects = ProjectStore(str(d / "projects.db"))' in app_py
    assert SyncService is not None


def test_the_ai_of_a_projects_chat_reads_the_project(tmp_path):
    from ginkassistant.services.groq_worker import GroqBrain as GroqWorker
    store = P.ProjectStore(tmp_path / "p.db")
    pid = store.create("Kyoto in April", "travel")["id"]
    store.add_file(pid, "packing.md", "An umbrella and comfortable shoes.")

    class Hist:
        def get_project(self, sid):
            return pid if sid == "s1" else ""

        def chats_in_project(self, p, exclude=""):
            return [{"id": "s0", "title": "Day one", "summary": "Gion and Pontocho.", "when": 1}]
    w = GroqWorker.__new__(GroqWorker)
    w.history, w.projects = Hist(), store
    msgs = w._project_messages("s1", "What should I pack?")
    assert len(msgs) == 2 and '"Kyoto in April"' in msgs[0]["content"] and "- Day one: Gion and Pontocho." in msgs[0]["content"]
    assert "An umbrella" in msgs[1]["content"]
    assert w._project_messages("s9", "hi") == []
    w.projects = None
    assert w._project_messages("s1", "hi") == []
    src = open(os.path.join(ROOT, "src", "ginkassistant", "services", "groq_worker.py"), encoding="utf-8").read()
    assert "messages += self._project_messages(sid, query)" in src


# ---------------------------------------------------------------- the server: sync and the API
@pytest.fixture
def api(genie_srv):
    b, c, h = genie_srv
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    key = b._create_api_key("ib@example.com", "test")["key"]
    return b, c, h, {"Authorization": f"Bearer {key}"}


def test_projects_sync_through_the_server_and_chats_keep_their_project(api):
    b, c, h, k = api
    pid = "prj_00112233445566aa"
    now = time.time()
    r = c.post("/sync", headers=h, json={"since": 0, "push": {
        "projects": [{"id": pid, "updated": now, "payload": dict(TRIP, kind="spaceship")},
                     {"id": "not-a-project", "updated": now, "payload": {"name": "x"}}],
        "chats": [{"id": "chat1", "updated": now, "payload": {"messages": [{"role": "user", "content": "JR pass?"}],
                                                               "title": "", "project": pid}}]}})
    assert r.status_code == 200, r.text
    got = c.post("/sync", headers=h, json={"since": 0, "push": {}}).json()["changes"]
    assert [d["id"] for d in got["projects"]] == [pid] and got["projects"][0]["payload"]["kind"] == "general"   # cleaned
    # an older Gink pushes the chat again without "project": it stays in the project
    c.post("/sync", headers=h, json={"since": 0, "push": {"chats": [{"id": "chat1", "updated": now + 1, "payload": {
        "messages": [{"role": "user", "content": "JR pass?"}, {"role": "assistant", "content": "7 days."}], "title": ""}}]}})
    chat = [d for d in c.post("/sync", headers=h, json={"since": 0, "push": {}}).json()["changes"]["chats"] if d["id"] == "chat1"][0]
    assert chat["payload"]["project"] == pid and len(chat["payload"]["messages"]) == 2
    # text in other alphabets is measured as stored (UTF-8), not six times over
    arabic = "مرحبا " * 60_000                         # 360k characters, ~660 KB in UTF-8
    r = c.post("/sync", headers=h, json={"since": 0, "push": {"projects": [{"id": "prj_00112233445566bb", "updated": now,
                "payload": {"name": "Arabic notes", "kind": "language", "files": [{"name": "a.txt", "text": arabic[:290_000]}]}}]}})
    ids = [d["id"] for d in c.post("/sync", headers=h, json={"since": 0, "push": {}}).json()["changes"]["projects"]]
    assert "prj_00112233445566bb" in ids


def test_the_projects_api_does_everything_the_apps_do(api):
    b, c, h, k = api
    kinds = c.get("/v1/projects/kinds", headers=k).json()["data"]
    assert len(kinds) == len(P.KINDS) and kinds[0]["object"] == "project_kind"
    assert c.post("/v1/projects", headers=k, json={"name": " "}).status_code == 400
    assert c.post("/v1/projects", headers=k, json={"name": "X", "kind": "spaceship"}).json()["error"]["code"] == "invalid_kind"
    made = c.post("/v1/projects", headers=k, json={"name": "Q3 sales plan", "kind": "work"}).json()
    pid = made["id"]
    assert made["object"] == "project" and made["emoji"] and made["instructions"] == P.kind("work")["instructions"]
    assert made["chats"] == [] and made["files"] == []
    r = c.post(f"/v1/projects/{pid}/files", headers=k, json={"name": "targets.md", "text": "Grow 12% in Lagos and Accra."})
    assert r.status_code == 200 and r.json()["chars"] == 28
    data = "data:text/plain;base64," + base64.b64encode("Region,Target\nEast,40\n".encode()).decode()
    assert c.post(f"/v1/projects/{pid}/files", headers=k, json={"name": "regions.csv", "data": data}).status_code == 200
    up = c.post(f"/v1/projects/{pid}/files", headers=k, files={"file": ("brief.txt", b"Launch in March.")})
    assert up.status_code == 200 and up.json()["name"] == "brief.txt"
    pic = c.post(f"/v1/projects/{pid}/files", headers=k, files={"file": ("photo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 40)})
    assert pic.status_code == 400 and "chat" in pic.json()["error"]["message"]
    assert c.get(f"/v1/projects/{pid}/files/targets.md", headers=k).json()["text"] == "Grow 12% in Lagos and Accra."
    assert c.delete(f"/v1/projects/{pid}/files/brief.txt", headers=k).json()["deleted"] is True
    assert c.delete(f"/v1/projects/{pid}/files/brief.txt", headers=k).status_code == 404
    p = c.patch(f"/v1/projects/{pid}", headers=k, json={"name": "Q3 plan", "pinned": True, "instructions": "Be brief."}).json()
    assert p["name"] == "Q3 plan" and p["pinned"] and [f["name"] for f in p["files"]] == ["targets.md", "regions.csv"]
    listed = c.get("/v1/projects", headers=k).json()["data"]
    assert [x["id"] for x in listed] == [pid]
    # what the apps synced is what the API sees, and the other way round
    sync = c.post("/sync", headers=h, json={"since": 0, "push": {}}).json()["changes"]["projects"]
    assert sync[0]["id"] == pid and sync[0]["payload"]["name"] == "Q3 plan"
    # a chat in the project, then the project deleted: the chat stays, out of it
    now = time.time()
    c.post("/sync", headers=h, json={"since": 0, "push": {"chats": [{"id": "chatQ", "updated": now, "payload": {
        "messages": [{"role": "user", "content": "Draft the Lagos plan"}], "title": "Lagos plan", "project": pid}}]}})
    assert c.get(f"/v1/projects/{pid}", headers=k).json()["chats"][0]["title"] == "Lagos plan"
    gone = c.delete(f"/v1/projects/{pid}", headers=k).json()
    assert gone == {"id": pid, "object": "project", "deleted": True, "chats_kept": 1}
    chat = [d for d in c.post("/sync", headers=h, json={"since": 0, "push": {}}).json()["changes"]["chats"] if d["id"] == "chatQ"][0]
    assert chat["payload"]["project"] == "" and chat["updated"] > now
    assert c.get(f"/v1/projects/{pid}", headers=k).status_code == 404
    assert c.get("/v1/projects", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_a_projects_chat_and_agent_through_the_api_know_the_project(api):
    from test_genie import SCRIPT, SEEN
    b, c, h, k = api
    pid = c.post("/v1/projects", headers=k, json={"name": "Bakery in Lisbon", "kind": "business",
                                                  "instructions": "Prices in euros."}).json()["id"]
    c.post(f"/v1/projects/{pid}/files", headers=k, json={"name": "menu.md", "text": "Pastel de nata: 1.40"})
    SEEN.clear(); SCRIPT[:] = [{"content": "Raise it to 1.60."}]
    r = c.post("/v1/chat/completions", headers=k, json={"messages": [{"role": "system", "content": "Mine first."},
                                                                       {"role": "user", "content": "Price the nata?"}],
                                                          "gink_project": pid})
    assert r.status_code == 200, r.text
    sent = SEEN[-1]["messages"]
    assert sent[0]["content"].startswith("Mine first.")                       # the developer's own system message first
    joined = "\n".join(m["content"] for m in sent if m["role"] == "system" and isinstance(m["content"], str))
    assert '"Bakery in Lisbon"' in joined and "Prices in euros." in joined and "Pastel de nata: 1.40" in joined
    assert "gink_project" not in SEEN[-1]
    assert c.post("/v1/chat/completions", headers=k, json={"messages": [{"role": "user", "content": "x"}],
                                                            "gink_project": "prj_ffffffffffffffff"}).status_code == 404
    SEEN.clear(); SCRIPT[:] = [{"content": "Done: 1.60 is right."}]
    it = c.post("/v1/interactions", headers=k, json={"input": "Check the nata price", "project": pid}).json()
    assert it["status"] == "completed"
    system = "\n".join(m["content"] for m in SEEN[0]["messages"] if m["role"] == "system")
    assert "Bakery in Lisbon" in system and "Pastel de nata" in system
    assert c.post("/v1/interactions", headers=k, json={"input": "x", "project": "prj_ffffffffffffffff"}).status_code == 404
    # the console's agent form lists the projects
    assert c.get("/dev/projects", headers=h).json()["data"][0]["name"] == "Bakery in Lisbon"


def test_the_api_reference_lists_projects():
    from ginkassistant.services import backend_server as b
    doc = b._developer_openapi("https://gink.example")
    for path in ("/projects", "/projects/kinds", "/projects/{project_id}", "/projects/{project_id}/files",
                 "/projects/{project_id}/files/{name}"):
        assert path in doc["paths"], path
    assert "Project" in doc["components"]["schemas"] and "ProjectKind" in doc["components"]["schemas"]
    chat = json.dumps(doc["paths"]["/chat/completions"])
    assert "gink_project" in chat


# ---------------------------------------------------------------- SDKs and CLI
def test_the_python_sdk_and_cli_know_projects():
    sys.path.insert(0, os.path.join(ROOT, "cli"))
    from gink.client import Client
    calls = []

    class Resp:
        def __init__(self, data):
            self._d = data
            self.status_code = 200

        def json(self):
            return self._d
    c = Client(api_key="gink_live_x")
    c.request = lambda method, path, **kw: calls.append((method, path, kw)) or Resp(
        {"data": [{"id": "prj_1", "name": "A"}]} if method == "GET" and path == "/projects" else {"id": "prj_1", "text": "t"})
    assert c.projects.list()[0].name == "A"
    c.projects.create("Kyoto in April", kind="travel")
    assert calls[-1][:2] == ("POST", "/projects") and calls[-1][2]["json"] == {"name": "Kyoto in April", "kind": "travel", "pinned": False}
    c.projects.add_file("prj_1", text="An umbrella.", name="packing.md")
    assert calls[-1][2]["json"] == {"name": "packing.md", "text": "An umbrella."}
    c.projects.add_file("prj_1", b"Region,Target", name="t.csv")
    assert calls[-1][2]["files"]["file"][0] == "t.csv"
    assert c.projects.file("prj_1", "packing.md") == "t"
    c.projects.update("prj_1", name="Kyoto", junk=1)
    assert calls[-1][2]["json"] == {"name": "Kyoto"}
    main = open(os.path.join(ROOT, "cli", "gink_cli", "main.py"), encoding="utf-8").read()
    for want in ("def projects_command", 'argv[:1] in (["projects"], ["project"])', 'extra["gink_project"] = project_id(',
                 'ag.add_argument("--project"', 'ag.add_argument("--effort"', "def run_code_command"):
        assert want in main


def test_the_python_sdk_sends_project_in_chat():
    sys.path.insert(0, os.path.join(ROOT, "cli"))
    from gink.client import Client
    sent = {}
    c = Client(api_key="gink_live_x")

    class Resp:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "ok"}}]}
    c.request = lambda method, path, **kw: sent.update(kw.get("json") or {}) or Resp()
    c.chat("Plan day two", project="prj_1")
    assert sent["gink_project"] == "prj_1" and "project" not in sent


def test_the_js_sdk_knows_projects():
    if not shutil.which("node"):
        pytest.skip("node not installed")
    script = ("import { Gink } from " + json.dumps(os.path.join(ROOT, "sdk", "js", "index.js")) + ";\n"
              "const calls = [];\n"
              "const g = new Gink({ apiKey: 'gink_live_x', fetch: async (url, init) => { calls.push([init.method, url.split('/v1')[1], "
              "typeof init.body === 'string' ? init.body : 'form']);"
              " return new Response(JSON.stringify({ data: [{ id: 'prj_1' }], id: 'prj_1', text: 'T', choices: [{ message: { content: 'ok' } }] }),"
              " { status: 200, headers: { 'content-type': 'application/json' } }); } });\n"
              "await g.projects.create('Kyoto in April', { kind: 'travel' });\n"
              "await g.projects.addFile('prj_1', null, { name: 'packing.md', text: 'An umbrella.' });\n"
              "await g.projects.addFile('prj_1', new Uint8Array([65, 66]), { name: 'a.txt' });\n"
              "const t = await g.projects.file('prj_1', 'packing.md');\n"
              "await g.chat('Plan day two', { project: 'prj_1' });\n"
              "await g.interactions.create({ input: 'Check it', project: 'prj_1', effort: 'high', review: false });\n"
              "console.log(JSON.stringify([t, calls]));")
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    text, calls = json.loads(r.stdout)
    assert text == "T"
    assert calls[0][:2] == ["POST", "/projects"] and json.loads(calls[0][2]) == {"name": "Kyoto in April", "kind": "travel", "pinned": False}
    assert json.loads(calls[1][2]) == {"name": "packing.md", "text": "An umbrella."} and calls[2][2] == "form"
    assert calls[3][:2] == ["GET", "/projects/prj_1/files/packing.md"]
    assert json.loads(calls[4][2])["gink_project"] == "prj_1"
    agent = json.loads(calls[5][2])
    assert agent["project"] == "prj_1" and agent["effort"] == "high" and agent["review"] is False
    types_ = open(os.path.join(ROOT, "sdk", "js", "index.d.ts"), encoding="utf-8").read()
    assert "export interface Project {" in types_ and "projects: {" in types_ and 'effort?: "auto" | "low" | "medium" | "high"' in types_


# ---------------------------------------------------------------- the page (apps and web app)
def test_the_sidebars_workspace_opens_projects_on_every_platform():
    from ginkassistant.ui.web_chat_view import _build_page_html
    page = _build_page_html("Hi", "x")
    for want in ('id="prj-page"', "window.GinkProjects", "window.openProjects", 'data-row="project"', "projectBadge(s.project)",
                 "else if (what === 'tasks' && window.openProjects) openProjects();", "Tasks and reminders"):
        assert want in page, want
    assert page.count("else if (what === 'tasks' && window.openProjects) openProjects();") == 2   # the sidebar and the rail
    built = open(os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "index.html"), encoding="utf-8").read()
    assert 'id="prj-page"' in built and "PROJECT_HANDLERS" in built                     # the web app has it too
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    for want in ("projects: pushP", "project: s.deleted ? \"\" : (s.project || \"\")", "projectContext(s,",
                 "project_create: function", "project_chat: function", "chat_project: function", "/attachments/read",
                 "another account in this browser: only its own chats and projects", '"gink_projects_partial"'):
        assert want in bridge, want
    main = open(os.path.join(ROOT, "src", "ginkassistant", "ui", "main_screen.py"), encoding="utf-8").read()
    for want in ("async def project_event", '"project": meta.get(sid, {}).get("project", "")', "push_chat_project(session_id)",
                 'str(kind or "").startswith("project_")'):
        assert want in main, want


def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_projects_in_a_real_browser(tmp_path):
    from ginkassistant.ui.web_chat_view import _build_page_html
    page_file = tmp_path / "chat.html"
    page_file.write_text(_build_page_html("Hi", "x"), encoding="utf-8")
    now = time.time()
    trip = {"id": "prj_aaaaaaaaaaaaaaaa", "name": "Kyoto in April", "kind": "travel", "instructions": "Quiet temples.",
            "pinned": False, "updated": now, "files": [{"name": "hotels.md", "chars": 4200}],
            "chats": [{"id": "c1", "title": "Day one around Gion", "when": now}]}
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        errors = []
        pg = br.new_page(viewport={"width": 1200, "height": 820})
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(page_file.as_uri())
        pg.evaluate("""() => { window.__sent = []; window.ginkEmit = (k, v) => window.__sent.push([k, v]);
            setSessions([{id: 'c1', title: 'Day one around Gion', when: Date.now(), project: 'prj_aaaaaaaaaaaaaaaa'},
                         {id: 'c2', title: 'Jollof for eight', when: Date.now()}]); setProjects([]); }""")
        pg.click("#side [data-nav=tasks]")                                       # the sidebar's Workspace
        assert pg.is_visible("#prj-page.open") and pg.evaluate("window.__sent")[-1] == ["projects_open", None]
        assert pg.locator(".prj-kinds .prj-kind").count() == len(P.KINDS)       # every kind to start from
        pg.click(".prj-kind[data-kind=travel]")
        assert pg.input_value("#prj-instr") == P.kind("travel")["instructions"]
        pg.click(".prj-kind[data-kind=work]")                                    # untouched: follows the kind
        assert pg.input_value("#prj-instr") == P.kind("work")["instructions"]
        pg.fill("#prj-instr", "My own words.")
        pg.click(".prj-kind[data-kind=travel]")                                  # touched: kept
        assert pg.input_value("#prj-instr") == "My own words."
        pg.click("[data-pa=create]")                                             # no name yet
        assert pg.get_attribute("#prj-name", "aria-invalid") == "true"
        pg.fill("#prj-name", "Kyoto in April")
        pg.press("#prj-name", "Enter")
        assert pg.evaluate("window.__sent")[-1] == ["project_create", {"name": "Kyoto in April", "kind": "travel",
                                                                       "instructions": "My own words."}]
        pg.evaluate("([t]) => { setProjects([t]); projectCreated(t.id); }", [trip])   # the host made it
        assert pg.inner_text("#prj-body .prj-h1") == "Kyoto in April"
        assert pg.locator(".prj-starter").count() == 3 and pg.locator(".prj-chat").count() == 1
        assert pg.is_disabled("#prj-send")
        pg.click(".prj-starter >> nth=0")
        assert pg.input_value("#prj-ask") == P.kind("travel")["starters"][0] and not pg.is_disabled("#prj-send")
        pg.fill("#prj-ask", "Plan day two")
        pg.press("#prj-ask", "Enter")
        assert pg.evaluate("window.__sent")[-1] == ["project_chat", {"id": trip["id"], "text": "Plan day two"}]
        assert not pg.is_visible("#prj-page.open")                               # off to the new chat
        pg.evaluate("([t]) => { setChatProject({id: t.id}); openProjects('project', t.id); }", [trip])
        assert pg.is_visible("#prj-crumb.on") and "Kyoto in April" in pg.inner_text("#prj-crumb")
        pg.click("[data-pa=text]")
        pg.fill("#prj-tname", "Notes from the call")
        pg.fill("#prj-tbody", "Book the ryokan by Friday.")
        pg.click("[data-pa=text-save]")
        assert pg.evaluate("window.__sent")[-1] == ["project_text_add", {"id": trip["id"], "name": "Notes from the call.md",
                                                                         "text": "Book the ryokan by Friday."}]
        pg.click("[data-pa=instr-edit]")
        pg.fill("#prj-instr-edit", "Quiet temples, good food.")
        pg.evaluate("([t]) => setProjects([t])", [trip])                         # a sync arrives while they type
        assert pg.input_value("#prj-instr-edit") == "Quiet temples, good food."
        pg.click("[data-pa=instr-save]")
        assert pg.evaluate("window.__sent")[-1] == ["project_update", {"id": trip["id"], "instructions": "Quiet temples, good food."}]
        pg.click("[data-fview='hotels.md']")
        assert pg.evaluate("window.__sent")[-1] == ["project_file_view", {"id": trip["id"], "name": "hotels.md"}]
        pg.evaluate("showProjectFile('prj_aaaaaaaaaaaaaaaa', 'hotels.md', 'Hotel Gion: 9,000 yen')")
        assert pg.is_visible("#prjf-back.open") and pg.inner_text("#prjf-text") == "Hotel Gion: 9,000 yen"
        pg.keyboard.press("Escape")
        assert not pg.is_visible("#prjf-back.open") and pg.is_visible("#prj-page.open")
        pg.keyboard.press("Escape")
        assert not pg.is_visible("#prj-page.open")
        # Recents: the project's emoji; a chat's menu moves it into a project
        assert pg.inner_text(".recent[data-id=c1] .pj") == P.kind("travel")["emoji"]
        pg.hover(".recent[data-id=c2]")
        pg.click(".recent[data-id=c2] .more")
        pg.click("#row-menu button[data-row=project]")
        pg.click("#prj-move-menu [data-move=prj_aaaaaaaaaaaaaaaa]")
        assert pg.evaluate("window.__sent")[-1] == ["chat_project", {"id": "c2", "project": trip["id"]}]
        assert pg.inner_text(".recent[data-id=c2] .pj") == P.kind("travel")["emoji"]
        # deleting asks first; the crumb goes with the project
        pg.evaluate("([t]) => openProjects('project', t.id)", [trip])
        pg.click("[data-pa=more]")
        pg.click("#prj-more-menu [data-pm=delete]")
        assert "Its chat stays, back in Recents" in pg.inner_text("#modal-back")
        pg.click("#modal-back #cd-ok")
        assert pg.evaluate("window.__sent")[-1] == ["project_delete", {"id": trip["id"]}]
        pg.evaluate("setProjects([])")
        assert not pg.is_visible("#prj-crumb.on")
        pg.screenshot(path=str(tmp_path / "projects.png"))
        pg.close()
        # a phone: everything fits the width, and the Workspace closes for the sidebar
        ph = br.new_page(viewport={"width": 360, "height": 760}, is_mobile=True, has_touch=True)
        ph.on("pageerror", lambda e: errors.append(str(e)))
        ph.goto(page_file.as_uri())
        ph.evaluate("([t]) => { window.ginkEmit = () => {}; setProjects([t]); openProjects('project', t.id); }", [trip])
        assert ph.evaluate("document.getElementById('prj-page').scrollWidth <= window.innerWidth + 1")
        ph.evaluate("openProjects()")
        assert ph.evaluate("document.getElementById('prj-page').scrollWidth <= window.innerWidth + 1")
        ph.close()
        br.close()
    assert not errors, errors


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_projects_in_the_web_app_sync_and_reach_the_ai(tmp_path):
    """The built web app: a project made in the browser is pushed with /sync, a typed file is kept, a document is
    read with /attachments/read, and a chat started in the project sends the project to the AI."""
    import base64 as b64
    html = open(os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "index.html"), encoding="utf-8").read()
    token = "x." + b64.urlsafe_b64encode(json.dumps({"name": "Ibrahim"}).encode()).decode().rstrip("=") + ".y"
    pushes, bodies, reads = [], [], []

    def api(route):
        url = route.request.url
        if url.rstrip("/").endswith("/app"):
            return route.fulfill(body=html, content_type="text/html")
        if url.endswith("/sync"):
            body = json.loads(route.request.post_data or "{}")
            pushes.append(body.get("push") or {})
            return route.fulfill(json={"changes": {}, "now": time.time()})
        if url.endswith("/attachments/read"):
            reads.append(json.loads(route.request.post_data or "{}").get("name"))
            return route.fulfill(json={"name": "itinerary.pdf", "kind": "text", "text": "Day 2: Fushimi Inari at 7am.", "note": ""})
        if "/render" in url:                                                 # the server formats answers
            from ginkassistant.services.markdown_render import render_markdown_body
            data = json.loads(route.request.post_data or "{}")
            if "markdown" in data:
                return route.fulfill(json={"html": render_markdown_body(data["markdown"])})
            return route.fulfill(json={"html": [render_markdown_body(x) for x in data.get("items") or []]})
        if url.endswith("/ai/openai/v1/chat/completions"):
            bodies.append(json.loads(route.request.post_data or "{}"))
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                 body='data: {"choices": [{"delta": {"content": "Day two: Fushimi Inari early."}}]}\n\ndata: [DONE]\n\n')
        return route.fulfill(json={})

    def wait(cond, ms=6000):
        end = time.time() + ms / 1000
        while time.time() < end:
            if cond():
                return True
            pg.wait_for_timeout(100)
        return False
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
        pg.evaluate("([t]) => { localStorage.setItem('gink_token', t); localStorage.setItem('gink_email', 'ib@example.org'); }", [token])
        pg.goto("http://gink.test/app")
        pg.click("#side [data-nav=tasks]")
        assert pg.is_visible("#prj-page.open") and pg.is_visible("[data-pa=tasks]")   # Tasks & reminders on the web too (0.1.171)
        pg.click(".prj-kind[data-kind=travel]")
        pg.fill("#prj-name", "Kyoto in April")
        pg.click("[data-pa=create]")
        assert wait(lambda: any(x.get("projects") for x in pushes)), "the project was never synced"
        sent = [d for x in pushes for d in (x.get("projects") or [])][-1]
        assert sent["id"].startswith("prj_") and sent["payload"]["name"] == "Kyoto in April" and sent["payload"]["kind"] == "travel"
        assert sent["payload"]["instructions"] == P.kind("travel")["instructions"]
        assert pg.inner_text("#prj-body .prj-h1") == "Kyoto in April"
        pg.click("[data-pa=text]")
        pg.fill("#prj-tname", "packing")
        pg.fill("#prj-tbody", "An umbrella and comfortable shoes.")
        pg.click("[data-pa=text-save]")
        assert wait(lambda: "packing.md" in pg.inner_text("#prj-files-sec"))
        pg.evaluate("""() => ginkEmit('project_file_data', {id: Object.keys(JSON.parse(localStorage.getItem('gink_projects')))[0],
                                                             name: 'itinerary.pdf', data: 'data:application/pdf;base64,JVBERi0='})""")
        assert wait(lambda: "itinerary.pdf" in pg.inner_text("#prj-files-sec")) and reads == ["itinerary.pdf"]
        files = [d for x in pushes for d in (x.get("projects") or [])][-1]["payload"]["files"]
        assert [f["name"] for f in files] == ["packing.md", "itinerary.pdf"]
        pg.fill("#prj-ask", "Plan day two")
        pg.press("#prj-ask", "Enter")
        assert wait(lambda: bodies), "the chat was never sent"
        system = "\n".join(m["content"] for m in bodies[0]["messages"] if m["role"] == "system" and isinstance(m["content"], str))
        assert '"Kyoto in April" (Travel' in system and "Fushimi Inari at 7am" in system and "An umbrella" in system
        assert wait(lambda: "Fushimi Inari early" in pg.inner_text("#feed"))
        assert pg.is_visible("#prj-crumb.on") and "Kyoto in April" in pg.inner_text("#prj-crumb")
        assert wait(lambda: any(d["payload"].get("project") == sent["id"] for x in pushes for d in (x.get("chats") or [])))
        assert pg.locator(".recent .pj").count() == 1                        # Recents: the project's emoji
        br.close()
    assert not errors, errors
