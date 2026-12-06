"""The full Settings (0.1.167): every section complete, icon buttons instead of "Share", "Open" and "Start import",
Gink's memory (view, search, add, edit, forget) -- and the same everywhere: the apps, the web app, Gink Genie, the
server, the Developer API, both SDKs and the CLI."""
import asyncio
import datetime
import json
import os
import re
import sys
import time
import types

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "cli"))


def _read(*parts):
    return open(os.path.join(ROOT, *parts), encoding="utf-8").read()


SECTIONS = ["General", "Voice", "Keyboard", "Account", "Parental controls", "Workspace", "Scheduled tasks", "Privacy",
            "Billing", "Usage", "Capabilities", "Memory", "Personalization", "Storage", "Connected apps", "Location",
            "Morning briefing", "Sync", "Advanced", "Help", "About"]


# ---------------------------------------------------------------- the page (apps and web app)
def test_every_section_is_there_in_order():
    from ginkassistant.ui import settings_page as sp
    titles = re.findall(r"\{id: '[a-z_]+', group: '(?:Settings|More)', title: '([^']+)'", sp.SETTINGS_JS)
    assert titles == SECTIONS


def test_share_open_and_start_import_are_icons():
    from ginkassistant.ui import settings_page as sp
    js = sp.SETTINGS_JS
    for name in ("share", "open", "link", "eye", "edit", "trash", "plus", "copy", "download", "refresh", "send", "close"):
        assert name in sp.ICONS and sp.ICONS[name].lstrip().startswith("<"), name
    # Help improve Gink: "Share my Gink Genie sessions" -- the share icon (an arrow out of a tray)
    assert "label: 'Share my Gink Genie sessions'" in js and "action: 'training_on', text: 'Share', icon: 'share'" in js
    # every Privacy choice: an icon that opens it
    assert "return {type: 'button', label: p.label, action: 'open_url', value: p.url, text: 'Open', icon: 'open'}; })}" in js
    # Memory: Gink's memory with the eye; the import with the chain link (a close icon while it's open)
    assert ("{type: 'button', label: 'Gink\\u2019s memory', desc: 'View, add to, edit, or delete what\\u2019s in memory.'" in js
            and "action: 'memory_view', text: 'View', icon: 'eye'}" in js)
    assert "text: S.memImport ? 'Cancel the import' : 'Start import', icon: S.memImport ? 'close' : 'link'}" in js
    assert "Learn more" in js and "MEM_HELP('import')" in js
    # the old list of memories with a Forget button each is gone from the panel (it's in Gink's memory now)
    assert "action: 'forget_memory'" not in js.split("{id: 'memory', group:")[1].split("{id: 'personalization'")[0]
    assert '"link": "Start import"' in json.dumps(sp.ICON_WORDS) and sp.ICON_WORDS["share"] == "Share"


def test_new_rows_in_each_section():
    from ginkassistant.ui import settings_page as sp
    js = sp.SETTINGS_JS
    for key in ("text_size", "chat_width", "open_with", "follow_answer", "code_wrap", "spellcheck", "notify_answers",
                "notify_tasks", "notify_sound", "quiet_on", "voice_sounds", "voice_captions", "auto_delete", "effort",
                "read_links", "watch_videos", "maps", "artifacts", "run_code", "chat_memory", "about_me", "units",
                "temp_unit", "time_format", "home_place", "work_place", "briefing_days", "briefing_weather",
                "briefing_plans", "briefing_news"):
        assert f"key: '{key}'" in js, key
    for action in ("memory_view", "receipt", "delete_all_shared", "disconnect_all", "sync_again", "check_updates",
                   "copy_diagnostics", "reset_settings", "report_problem", "licenses", "open_panel"):
        assert f"action: '{action}'" in js, action
    for words in ("Member since", "Sign-in methods", "The last 30 days", "What counts", "Saved places", "Time zone",
                  "What syncs", "Open-source licenses", "Copy diagnostic info", "Gink\\u2019s status"):
        assert words in js, words


def test_settings_page_pieces_fit_together():
    from ginkassistant.ui import settings_page as sp
    page = sp.inject("<html><head><style></style></head><body><script></script></body></html>")
    assert "__ICON_WORDS__" not in page and "__LICENSES__" not in page and "__I_" not in page
    assert 'id="mem-back"' in page and 'id="lic-back"' in page and 'id="mem-q"' in page
    for name, why, licence in sp.LICENSES:
        assert name and why and licence


# ---------------------------------------------------------------- the page in a real browser
def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


NOW = int(time.time())
MEMS = [{"uid": "m%d" % i, "text": t, "created": NOW - i * 86400 * 9} for i, t in enumerate(
    ["Lives in Kigali, Rwanda", "Works as a maths teacher", "Prefers short answers", "Is learning French"])]
DAYS = [{"day": time.strftime("%Y-%m-%d", time.gmtime(NOW - (29 - i) * 86400)), "messages": (i * 7) % 11, "images": i % 3,
         "songs": 0} for i in range(30)]
INFO = {"name": "Amina", "email": "amina@example.com", "plan": "pro", "version": "0.1.167", "server": "https://gink.example",
        "usage": {"used": 16, "limit": 500, "images_used": 3, "images_limit": 50}, "usage_days": DAYS,
        "account": {"created": NOW - 86400 * 400, "methods": ["Google", "Passkey"]}, "status_text": "Everything is working",
        "support_email": "support@example.com", "training": {"can": True, "genie": False}, "chat_count": 3,
        "storage": {"total": "41 MB", "pct": 2, "free": "180 GB", "parts": {"chats": "1 MB", "images": "8 MB", "files": "4 MB",
                    "offline_ai": "0 MB", "wake_model": "0 MB", "songs": "0 MB"}, "counts": {"images": 3, "files": 2}}}
LISTS = {"memories": MEMS, "payments": [{"plan_label": "Gink Pro, 1 month", "method_label": "M-Pesa", "display": "KES 650",
                                          "date": "12 Feb 2027", "status": "success", "status_label": "Paid", "reference": "gp_1"}],
         "shared": [{"id": "s1", "title": "Trip to Zanzibar", "url": "https://gink.example/s/a", "views": 4},
                    {"id": "s2", "title": "Lesson plan", "url": "https://gink.example/s/b", "views": 1}]}


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_settings_and_ginks_memory_in_a_real_browser(tmp_path):
    from ginkassistant.ui.web_chat_view import _build_page_html
    page_file = tmp_path / "chat.html"
    page_file.write_text(_build_page_html("Hi", "x"), encoding="utf-8")
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        pg = br.new_page(viewport={"width": 1100, "height": 860})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(page_file.as_uri())
        pg.evaluate("window.__sent = []; window.ginkEmit = (k, v) => window.__sent.push([k, v]);")
        state = {"values": {"quiet_on": True, "quiet_from": "22:00", "quiet_to": "07:00"}, "info": INFO, "lists": LISTS}
        sent = lambda: pg.evaluate("window.__sent.filter(e => e[0] === 'settings_action').map(e => e[1])")
        for section in ("general", "voice", "keyboard", "account", "family", "workspace", "schedules", "privacy", "billing",
                        "usage", "capabilities", "memory", "personalization", "storage", "connected", "location",
                        "briefing", "sync", "advanced", "help", "about"):
            pg.evaluate("(id) => openSettings(id)", section)
            pg.evaluate("(s) => setSettingsState(s)", state)
            assert pg.locator("#s-body .s-section").count() >= 1, section
        assert errors == []
        # Privacy: the Genie share and every policy are icon buttons with words for screen readers
        pg.evaluate("openSettings('privacy')")
        share = pg.locator("[data-act=training_on]")
        assert share.get_attribute("class") == "s-icon" and share.inner_text().strip() == ""
        assert share.get_attribute("aria-label") == "Share: Share my Gink Genie sessions" and share.locator("svg").count() == 1
        opens = pg.evaluate("[...document.querySelectorAll('[data-act=open_url].s-icon')].map(b => b.getAttribute('aria-label'))")
        assert "Open: Privacy policy" in opens and all(x.startswith("Open: ") for x in opens)
        assert not pg.evaluate("[...document.querySelectorAll('#s-body button')].some(b => b.textContent.trim() === 'Open')")
        # Usage: a bar a day; the time inputs show AM/PM whole
        pg.evaluate("openSettings('usage')")
        assert pg.locator(".s-bars i").count() == 30 and "in the last 30 days" in pg.inner_text("#s-body")
        pg.evaluate("openSettings('general')")
        assert pg.evaluate("""[...document.querySelectorAll('.s-time')].every(i => {      // as wide as its own words
            var t = document.createElement('input'); t.type = 'time'; t.value = i.value; t.className = i.className;
            t.style.cssText = 'width:auto!important;min-width:0!important'; i.parentNode.appendChild(t);
            var ok = i.offsetWidth >= t.offsetWidth; t.remove(); return ok; })""")
        # Memory: the eye opens Gink's memory
        pg.evaluate("openSettings('memory')")
        assert pg.get_attribute("[data-act=memory_view]", "aria-label") == "View: Gink’s memory"
        assert pg.get_attribute("[data-act=memory_import_open]", "title") == "Start import"
        pg.click("[data-act=memory_view]")
        assert pg.is_visible("#mem-back.open") and pg.locator("#mem-list .mem-item").count() == 4
        assert pg.inner_text("#mem-count") == "4 memories"
        pg.fill("#mem-q", "kigali")
        assert pg.locator("#mem-list .mem-item").count() == 1
        pg.fill("#mem-q", "")
        pg.click("#mem-add-open")
        pg.fill("#mem-new", "Teaches at a school in Musanze")
        pg.click("#mem-add-save")
        assert sent()[-1] == {"name": "memory_add", "value": "Teaches at a school in Musanze"}
        # edit: what's typed survives a refresh from the app; Esc leaves the edit, not the list
        pg.click("[data-mem=edit][data-uid=m1]")
        pg.fill("#mem-edit-text", "Teaches maths at a secondary school")
        pg.evaluate("(s) => setSettingsState(s)", state)
        assert pg.input_value("#mem-edit-text") == "Teaches maths at a secondary school"
        pg.keyboard.press("Escape")
        assert pg.locator("#mem-edit-text").count() == 0 and pg.is_visible("#mem-back.open")
        pg.click("[data-mem=edit][data-uid=m1]")
        pg.fill("#mem-edit-text", "Teaches maths at a secondary school")
        pg.click("[data-mem=save]")
        assert sent()[-1] == {"name": "memory_edit", "value": json.dumps({"id": "m1", "text": "Teaches maths at a secondary school"},
                                                                          separators=(",", ":"))}
        assert "Teaches maths at a secondary school" in pg.inner_text("#mem-list")
        pg.click("[data-mem=forget][data-uid=m2]")
        assert sent()[-1] == {"name": "forget_memory", "value": "m2"} and pg.locator("#mem-list .mem-item").count() == 3
        # Forget everything: the question shows above Gink's memory
        pg.click("#mem-forget-all")
        z = pg.evaluate("[getComputedStyle(document.getElementById('modal-back')).zIndex, getComputedStyle(document.getElementById('mem-back')).zIndex].map(Number)")
        assert z[0] > z[1]
        pg.click("#cd-ok")
        assert sent()[-1] == {"name": "forget_all"}
        pg.keyboard.press("Escape")
        assert not pg.is_visible("#mem-back.open")
        # About: the open-source licenses
        pg.evaluate("openSettings('about')")
        pg.click("[data-act=licenses]")
        assert pg.is_visible("#lic-back.open") and "BeeWare" in pg.inner_text("#lic-list")
        assert errors == []
        br.close()


# ---------------------------------------------------------------- the apps
def test_memory_store_edit_keeps_the_id_and_syncs(tmp_path):
    from ginkassistant.services.memory import MemoryStore
    m = MemoryStore(str(tmp_path / "m.db"))
    uid = m.add("I live in Accra")["uid"]
    before = time.time()
    assert m.update(uid, "  lives in   kumasi.  ") == {"uid": uid, "text": "Lives in kumasi"}
    assert [x["text"] for x in m.list()] == ["Lives in kumasi"] and m.list()[0]["uid"] == uid
    assert [d["payload"]["text"] for d in m.changes_since(before - 1)] == ["Lives in kumasi"]
    with pytest.raises(ValueError, match="empty"):
        m.update(uid, "   ")
    with pytest.raises(ValueError, match="isn't here"):
        m.update("nope", "x")


def test_quiet_hours_across_midnight():
    from ginkassistant.services import prefs
    at = lambda h, mi=0: datetime.datetime(2026, 11, 27, h, mi)
    p = {"quiet_on": True, "quiet_from": "22:00", "quiet_to": "07:00"}
    assert prefs.quiet_now(p, at(23)) and prefs.quiet_now(p, at(3)) and not prefs.quiet_now(p, at(7)) and not prefs.quiet_now(p, at(12))
    day = dict(p, quiet_from="13:00", quiet_to="15:30")
    assert prefs.quiet_now(day, at(14)) and not prefs.quiet_now(day, at(15, 30))
    assert not prefs.quiet_now(dict(p, quiet_on=False), at(23)) and not prefs.quiet_now(dict(p, quiet_to="22:00"), at(23))
    js = _read("src", "ginkassistant", "ui", "settings_page.py")                # the page's rule is the same
    assert "window.ginkQuiet = function" in js and "return a < b ? (n >= a && n < b) : (n >= a || n < b);" in js


def test_chats_deleted_automatically_and_the_last_chat(tmp_path, monkeypatch):
    from ginkassistant.services import history
    monkeypatch.setattr(history, "data_dir", lambda app: tmp_path)
    h = history.HistoryStore(types.SimpleNamespace())
    for sid in ("old", "pinned", "open", "new"):
        h.save_message(sid, "user", "hello " + sid)
    h.set_pinned("pinned", True)
    with h._connect() as con:                    # three chats untouched for 100 days
        con.execute("UPDATE chat_meta SET updated=? WHERE session_id IN ('old', 'pinned', 'open')", (time.time() - 100 * 86400,))
        con.execute("UPDATE chat_history SET timestamp='2020-01-01 10:00:00' WHERE session_id IN ('old', 'pinned', 'open')")
        con.commit()
    assert h.latest_session() == "new"
    assert h.delete_older_than(90, keep=("open",)) == 1
    left = set(h.get_all_sessions())
    assert "old" not in left and {"pinned", "open", "new"} <= left
    assert h.get_meta().get("old", {}).get("deleted") in (None, True, 1)


def test_units_formats_and_about_you_are_the_same_in_apps_and_web():
    from ginkassistant.services import personality
    bridge = _read("webapp", "bridge.js")
    for key, choices in personality.FORMATS.items():
        for value, text in choices.items():
            assert json.dumps(text) in bridge, (key, value)
    p = {"units": "imperial", "temp_unit": "f", "time_format": "12", "about_me": "I run a bakery in Kumasi.",
         "home_place": "Adum, Kumasi"}
    note = personality.note(p)
    assert "imperial units" in note and "Fahrenheit" in note and "12-hour" in note
    assert "I run a bakery in Kumasi." in note and "Home: Adum, Kumasi" in note
    assert personality.note({"units": "auto", "temp_unit": "auto", "time_format": "auto"}) == ""
    assert "function aboutNote()" in bridge and "What the person told Gink about themselves" in bridge


def test_briefing_days_parts_and_fahrenheit():
    from ginkassistant.services import briefing
    sat, mon = datetime.datetime(2026, 11, 28, 8, 0), datetime.datetime(2026, 11, 30, 8, 0)
    base = {"briefing_enabled": True, "briefing_time": "07:30"}
    assert briefing.is_due(base, sat) and briefing.is_due(base, mon)
    assert not briefing.is_due(dict(base, briefing_days="weekdays"), sat) and briefing.is_due(dict(base, briefing_days="weekdays"), mon)
    assert briefing.is_due(dict(base, briefing_days="weekends"), sat) and not briefing.is_due(dict(base, briefing_days="weekends"), mon)

    async def weather(city):
        return {"place": "Kumasi", "sky": "sunny", "now": 30, "high": 32, "low": 22, "rain": 10}

    class Store:
        def list(self, *a, **k):
            return []
    real = briefing.fetch_weather
    briefing.fetch_weather = weather
    try:
        md, say = asyncio.run(briefing.build_briefing(Store(), {"city": "Kumasi", "temp_unit": "f"}, now=mon))
        assert "86°F now" in md and "high 90°F" in md
        md2, _ = asyncio.run(briefing.build_briefing(Store(), {"city": "Kumasi", "briefing_weather": False}, now=mon))
        assert "Weather in" not in md2 and "Add your city" not in md2
    finally:
        briefing.fetch_weather = real


def test_capabilities_reach_the_apps_ai():
    from ginkassistant.services.groq_worker import GroqBrain
    w = GroqBrain.__new__(GroqBrain)
    assert GroqBrain.capabilities is None and w._caps() == {}
    w.capabilities = lambda: {"maps": False, "artifacts": True, "read_links": False}
    assert w._caps() == {"maps": False, "artifacts": True, "read_links": False}
    w.capabilities = lambda: 1 / 0
    assert w._caps() == {}
    ctl = _read("src", "ginkassistant", "ui", "settings_controller.py")
    assert "brain.capabilities" in ctl


def _controller(tmp_path, monkeypatch):
    import toga
    from ginkassistant.services.memory import MemoryStore
    from ginkassistant.ui.settings_controller import SettingsController
    app = toga.App("t", "org.t")
    for attr in ("data", "config"):
        monkeypatch.setattr(type(app.paths), attr, property(lambda self: tmp_path), raising=False)
    from ginkassistant.services.actions import DeviceActions, ReminderScheduler, TaskStore, ToolRunner
    app.memory = MemoryStore(str(tmp_path / "m.db"))
    app.task_store = TaskStore(str(tmp_path / "t.db"))
    app.task_runner = ToolRunner(app.task_store, DeviceActions(str(tmp_path)), memory=app.memory)
    app.task_scheduler = ReminderScheduler(app.task_store)
    app.state = types.SimpleNamespace(base_url="http://t")

    class Web:
        def __init__(self):
            self.toasts, self.states, self.page = [], [], []
        async def set_settings_state(self, st): self.states.append(st)
        async def settings_toast(self, t, k="ok"): self.toasts.append((t, k))
        async def set_appearance(self, *a): pass
        async def set_keyboard_prefs(self, p): pass
        async def set_page_prefs(self, p): self.page.append(p)
        async def set_voice_config(self, c): pass

    class Brain:
        preferred_model = ""; memory_provider = None; reply_language_note = None; history = None; capabilities = None
    web = Web()
    ctl = SettingsController(app, web, Brain(), {"value": "Female (Jenny)"}, types.SimpleNamespace(voice_key=None),
                             email="amina@example.com", display_name="Amina", models_fn=lambda: [], push_models=None,
                             open_pro=lambda: None, on_log_out=lambda: None, refresh_sidebar=lambda: None,
                             clear_all_chats=lambda: 0, brief_now=None, sync_fn=None, open_url=None)
    return app, web, ctl


def test_the_apps_settings_actions(tmp_path, monkeypatch):
    from ginkassistant.services import prefs
    app, web, ctl = _controller(tmp_path, monkeypatch)
    run = asyncio.run
    run(ctl.on_action("memory_add", "I live in Kigali"))
    uid = app.memory.list()[0]["uid"]
    assert web.toasts[-1] == ("Added to memory.", "ok")
    run(ctl.on_action("memory_edit", json.dumps({"id": uid, "text": "I live in Musanze"})))
    assert [m["text"] for m in app.memory.list()] == ["I live in Musanze"]
    run(ctl.on_action("memory_edit", json.dumps({"id": uid, "text": " "})))
    assert web.toasts[-1][1] == "err" and app.memory.list()[0]["text"] == "I live in Musanze"
    run(ctl.on_action("save_about_me", "I teach maths."))
    assert prefs.load(app)["about_me"] == "I teach maths."
    run(ctl.on_setting("text_size", "large")); run(ctl.on_setting("quiet_from", "21:30")); run(ctl.on_setting("quiet_to", "nope"))
    p = prefs.load(app)
    assert p["text_size"] == "large" and p["quiet_from"] == "21:30" and p["quiet_to"] == "07:00"
    run(ctl.on_setting("home_place", "  Kacyiru,   Kigali "))
    assert prefs.load(app)["home_place"] == "Kacyiru, Kigali"
    run(ctl.push_page_prefs())
    assert web.page[-1]["text_size"] == "large" and web.page[-1]["quiet_from"] == "21:30"
    run(ctl.on_setting("theme", "dark")); run(ctl.on_setting("people_on", True))
    run(ctl.on_action("reset_settings", None))
    p = prefs.load(app)
    assert p["theme"] == prefs.DEFAULTS["theme"] and p["text_size"] == prefs.DEFAULTS["text_size"] and p["people_on"] is True
    assert [m["text"] for m in app.memory.list()] == ["I live in Musanze"]              # memories stay
    run(ctl.on_action("no_such_button", None))
    assert web.toasts[-1] == ("That isn’t available here yet.", "err")


def test_every_settings_button_has_a_handler_in_the_apps_and_the_web_app():
    from ginkassistant.ui import settings_page as sp
    from ginkassistant.ui.settings_controller import SettingsController
    bridge = _read("webapp", "bridge.js")
    page_only = {"memory_view", "licenses", "open_panel", "copy_diagnostics", "report_problem", "tsk_edit", "tsk_edit_cancel",
                 "memory_import_open", "memory_import_close", "memory_import_copy", "upgrade"}
    new = ("receipt", "delete_all_shared", "disconnect_all", "sync_again", "check_updates", "reset_settings", "save_about_me",
           "memory_add", "memory_edit", "forget_memory", "forget_all", "org_rename", "org_admin", "tsk_save", "copy_text")
    for name in new:
        assert hasattr(SettingsController, "_a_" + name), name
        if name not in ("check_updates",):
            assert f'name === "{name}"' in bridge, name
    for name in page_only:
        assert f"'{name}'" in sp.SETTINGS_JS, name


# ---------------------------------------------------------------- the server
@pytest.fixture
def srv(genie_srv):
    b, c, h = genie_srv
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    key = b._create_api_key("ib@example.com", "s")["key"]
    return b, c, h, {"Authorization": f"Bearer {key}"}


def test_memory_edit_on_the_server_and_the_api(srv):
    b, c, h, k = srv
    made = c.post("/v1/memories", headers=k, json={"text": "I live in Accra"}).json()
    r = c.post("/memory/edit", headers=h, json={"id": made["id"], "text": "lives in kumasi."}).json()
    assert r["id"] == made["id"] and r["text"] == "Lives in kumasi"
    assert [m["text"] for m in c.get("/v1/memories", headers=k).json()["data"]] == ["Lives in kumasi"]
    synced = c.post("/sync", headers=h, json={"since": 0, "push": {}}).json()["changes"]["memories"]
    assert [d["payload"]["text"] for d in synced if not d["deleted"]] == ["Lives in kumasi"]     # the apps get the edit
    api = c.patch(f"/v1/memories/{made['id']}", headers=k, json={"text": "I teach in Tamale"}).json()
    assert api == {"id": made["id"], "text": "I teach in Tamale", "created": api["created"], "object": "memory"}
    assert c.patch("/v1/memories/nope", headers=k, json={"text": "x"}).json()["error"]["code"] == "not_found"
    assert c.patch(f"/v1/memories/{made['id']}", headers=k, json={"text": " "}).json()["error"]["code"] == "invalid_memory"
    assert c.post("/memory/edit", headers=h, json={"id": "nope", "text": "x"}).status_code == 404
    other = {"Authorization": "Bearer " + b._token_response("eve@example.com", "Eve")["token"]}
    assert c.post("/memory/edit", headers=other, json={"id": made["id"], "text": "mine now"}).status_code == 404
    ops = {op for op in json.dumps(c.get("/v1/openapi.json").json()).split('"') if op in ("updateMemory", "getUsage")}
    assert ops == {"updateMemory", "getUsage"}


def test_usage_history_on_the_server_and_the_api(srv):
    b, c, h, k = srv
    con = b._usage_db()
    cols = {r[1] for r in con.execute("PRAGMA table_info(ai_usage)").fetchall()}
    today = int(time.time() // 86400)
    for i, n in ((0, 4), (2, 9)):
        day = time.strftime("%Y-%m-%d", time.gmtime((today - i) * 86400))
        if "images" in cols:
            con.execute("INSERT OR REPLACE INTO ai_usage (email, day, messages, images) VALUES (?,?,?,?)", ("ib@example.com", day, n, 1))
        else:
            con.execute("INSERT OR REPLACE INTO ai_usage (email, day, messages) VALUES (?,?,?)", ("ib@example.com", day, n))
    con.commit(); con.close()
    days = c.get("/ai/usage/history?days=3", headers=h).json()["days"]
    assert [d["messages"] for d in days] == [9, 0, 4] and days[-1]["day"] == time.strftime("%Y-%m-%d", time.gmtime())
    assert len(c.get("/ai/usage/history?days=500", headers=h).json()["days"]) == 90
    u = c.get("/v1/usage?days=7", headers=k).json()
    assert u["object"] == "usage" and u["used"] == 4 and len(u["days"]) == 7 and {"limit", "plan", "resets_at"} <= set(u)


def test_daily_counts_are_kept_100_days(srv, monkeypatch):
    b, c, h, k = srv
    old, kept = (time.strftime("%Y-%m-%d", time.gmtime(time.time() - d * 86400)) for d in (b.USAGE_KEEP_DAYS + 20, 80))
    con = b._usage_db()
    for day in (old, kept):
        con.execute("INSERT OR REPLACE INTO ai_usage (email, day, messages) VALUES (?,?,?)", ("ib@example.com", day, 5))
    con.commit(); con.close()
    moment = float((int(time.time()) // 50 + 1) * 50)
    with monkeypatch.context() as m:                     # "now and then": a moment the clean-up runs
        m.setattr(b.time, "time", lambda: moment)
        assert b._count_call("ib@example.com", "", "pro") is None
    con = b._usage_db()
    days = {r[0] for r in con.execute("SELECT day FROM ai_usage WHERE email=?", ("ib@example.com",)).fetchall()}
    con.close()
    assert old not in days and kept in days
    assert "kept for 100 days" in _read("website", "pages", "privacy.html") and b.USAGE_KEEP_DAYS == 100


def test_account_info_receipt_and_workspace_me(srv):
    b, c, h, k = srv
    info = c.get("/account/info", headers=h).json()
    assert info["created"] and "Email and password" in info["methods"]
    con = b._billing_db()
    con.execute("INSERT INTO payments (reference, email, provider, plan, method, amount, currency, status, created, updated)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)", ("gp_ok", "ib@example.com", "x", "pro_1m", "mpesa", 650, "KES", "success", time.time(), time.time()))
    con.execute("INSERT INTO payments (reference, email, provider, plan, method, amount, currency, status, created, updated)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)", ("gp_no", "ib@example.com", "x", "pro_1m", "card", 650, "KES", "failed", time.time(), time.time()))
    con.commit(); con.close()
    r = c.get("/billing/receipt/gp_ok", headers=h)
    assert r.status_code == 200 and "Gink Pro, 1 month" in r.text and "M-Pesa" in r.text and "gp_ok" in r.text
    assert "attachment" in r.headers["content-disposition"]
    assert c.get("/billing/receipt/gp_no", headers=h).status_code == 404                     # only payments that went through
    other = {"Authorization": "Bearer " + b._token_response("eve@example.com", "Eve")["token"]}
    assert c.get("/billing/receipt/gp_ok", headers=other).status_code == 404                  # only your own
    src = _read("src", "ginkassistant", "services", "backend_server.py")
    assert '"me": email' in src and "messages_week=" in src


def test_links_and_videos_follow_the_capabilities_settings(srv, monkeypatch):
    b, c, h, k = srv
    seen = []

    class Web:
        def find_links(self, text):
            return re.findall(r"https?://\S+", text)
        def cached(self, *a):
            return True
        async def read_links(self, links, see, hear, keys, watch, watch_url=None):
            seen.append(watch)
            whole.append(watch_url)
            return []
    whole = []
    monkeypatch.setattr(b, "_reader", lambda name: Web())
    monkeypatch.setenv("GEMINI_API_KEY", "gem")                     # whole YouTube videos too (0.1.172)
    asyncio.run(b._read_links_for("ib@example.com", ["https://example.com/v.mp4"], settings=True))
    assert callable(seen[-1]) and callable(whole[-1])                                         # videos watched
    c.put("/account/preferences", headers=h, json={"prefs": {"watch_videos": False}})
    asyncio.run(b._read_links_for("ib@example.com", ["https://example.com/v.mp4"], settings=True))
    assert seen[-1] is None and whole[-1] is None
    asyncio.run(b._read_links_for("ib@example.com", ["https://example.com/v.mp4"]))           # developers: their parameters
    assert callable(seen[-1])
    c.put("/account/preferences", headers=h, json={"prefs": {"read_links": False}})
    assert asyncio.run(b._genie_links("ib@example.com", "make it like https://example.com", [])) == ""   # Genie too
    assert "read_links = developer or _account_prefs(email).get(\"read_links\") is not False" in _read(
        "src", "ginkassistant", "services", "backend_server.py")


def test_synced_settings_lists_match():
    from ginkassistant.services import prefs, backend_server as b
    bridge = _read("webapp", "bridge.js")
    web = set(re.findall(r'"([a-z_]+)"', re.search(r"var SYNCED_PREFS = \[(.*?)\];", bridge, re.S).group(1)))
    new = {"open_with", "follow_answer", "code_wrap", "notify_answers", "notify_tasks", "quiet_on", "quiet_from", "quiet_to",
           "voice_sounds", "voice_captions", "auto_delete", "effort", "read_links", "watch_videos", "maps", "artifacts",
           "run_code", "chat_memory", "about_me", "units", "temp_unit", "time_format", "home_place", "work_place",
           "briefing_days", "briefing_weather", "briefing_plans", "briefing_news"}
    assert new <= prefs.SYNCED and prefs.SYNCED == b.SYNCED_PREFS == web
    assert not ({"text_size", "chat_width", "spellcheck", "notify_sound"} & prefs.SYNCED)     # this device only


# ---------------------------------------------------------------- Gink Genie, the web app's links, Gink's own knowledge
def test_genie_and_links_into_settings():
    genie = _read("src", "ginkassistant", "services", "web_app", "genie.html")
    assert '<a class="rs-link" href="/app#settings"' in genie
    bridge = _read("webapp", "bridge.js")
    assert "function openFromLink()" in bridge and "/^#(settings(?:\\/([a-z_]+))?|memory)$/" in bridge
    assert "openFromLink();" in bridge and "history.replaceState(null" in bridge
    from ginkassistant.services.about_gink import ABOUT_GINK
    assert "Gink's memory, the eye" in ABOUT_GINK and "Reset all settings" in ABOUT_GINK and "(0.1.167)" in ABOUT_GINK


# ---------------------------------------------------------------- SDKs and CLI
def test_python_sdk_memory_update_and_usage():
    from gink.client import Client
    calls = []

    class Resp:
        def __init__(self, data):
            self.data = data
        def json(self):
            return self.data
    c = Client.__new__(Client)
    c.request = lambda method, path, **kw: calls.append((method, path, kw)) or Resp(
        {"id": "m1", "text": "New words", "object": "memory"} if method == "PATCH" else {"object": "usage", "used": 2, "days": []})
    from gink.client import _Memories
    mem = _Memories(c)
    assert mem.update("m1", "New words").text == "New words"
    assert calls[-1] == ("PATCH", "/memories/m1", {"json": {"text": "New words"}})
    assert Client.usage(c, days=14).used == 2 and calls[-1] == ("GET", "/usage", {"params": {"days": 14}})


def test_js_sdk_memory_update_and_usage():
    js = _read("sdk", "js", "index.js")
    assert 'update: (id, text) => this.request("PATCH", `/memories/${encodeURIComponent(id)}`' in js
    assert 'usage({ days = 30 } = {}) { return this.request("GET", `/usage?days=${encodeURIComponent(days)}`); }' in js
    types_ = _read("sdk", "js", "index.d.ts")
    assert "export interface Usage" in types_ and "usage(options?: { days?: number }): Promise<Usage>;" in types_
    assert "update(id: string, text: string)" in types_


def test_cli_usage_and_memories_edit(srv, monkeypatch, capsys):
    from gink_cli import main as m
    b, c, h, k = srv

    def call(key_, base, method, path, **kw):
        r = c.request(method, "/v1" + path, headers=k, **kw)
        if r.status_code != 200:
            raise m.GinkError(r.json()["error"]["message"])
        return r
    monkeypatch.setattr(m, "_env_call", call)
    made = c.post("/v1/memories", headers=k, json={"text": "I live in Accra"}).json()
    assert m.main(["memories", "edit", made["id"][:6], "I", "live", "in", "Tamale"]) == 0
    assert capsys.readouterr().out.strip() == "Changed: I live in Tamale"
    assert [x["text"] for x in c.get("/v1/memories", headers=k).json()["data"]] == ["I live in Tamale"]
    assert m.main(["memories", "edit", "zzzz", "x"]) == 1 and "No memory with that id" in capsys.readouterr().err
    assert m.main(["forget", made["id"][:6]]) == 0 and c.get("/v1/memories", headers=k).json()["data"] == []
    capsys.readouterr()
    assert m.usage_command("k", "x", ["--days", "5"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("Today: 0 of ") and out[1].endswith("last 5 days: 0 messages")
    with pytest.raises(m.GinkError, match="gink usage --days 30"):
        m.usage_command("k", "x", ["--days", "many"])
    main = _read("cli", "gink_cli", "main.py")
    assert 'gink memories edit ID "new words"' in main and "gink usage [--days 14]" in main


def test_docs_and_website_describe_the_new_settings():
    docs, memory, dev = _read("website", "pages", "docs.html"), _read("website", "pages", "memory.html"), _read("website", "pages", "developers.html")
    assert 'id="settings"' in docs and "Gink&rsquo;s memory" in docs and "/app#settings/usage" in docs
    assert 'id="view"' in memory and "Start import" not in memory and "PATCH /v1/memories/{id}" in memory
    assert "client.memories.update(m.id" in dev and "GET /v1/usage?days=14" in dev and "gink usage" in dev
