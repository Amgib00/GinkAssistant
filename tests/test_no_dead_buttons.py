"""Every button does something, on every platform (Upgrade in the apps and Delete account on the web did nothing)."""
import os
import re
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
read = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()


def _actions():
    """{action: shown_on_web} for every Settings row/button."""
    sp = read("src", "ginkassistant", "ui", "settings_page.py")
    out = {}
    for line in sp.splitlines():
        for a in re.findall(r"action: '([a-z_]+)'", line) + re.findall(r'data-act="([a-z_]+)"', line):
            out[a] = out.get(a, False) or ("apps: true" not in line)
    return out


# The page does these by itself, on every platform: open Gink's memory or the licenses, show another section, copy the
# diagnostic info, write the email to support, open a task's editor (0.1.167) -- nothing goes to the apps or the bridge.
PAGE_ONLY = {"memory_view", "licenses", "open_panel", "copy_diagnostics", "report_problem", "tsk_edit", "tsk_edit_cancel"}


def test_page_only_actions_are_done_by_the_page():
    sp = read("src", "ginkassistant", "ui", "settings_page.py")
    for a in PAGE_ONLY:
        body = sp.split("if (name === '" + a + "')", 1)[1].split("\n      if (name === ", 1)[0]
        assert "return;" in body and "ginkEmit('settings_action', {name: '" + a + "'" not in body, a


def test_every_settings_action_works_in_the_apps():
    ctl = read("src", "ginkassistant", "ui", "settings_controller.py")
    handled = set(re.findall(r"def _a_([a-z_]+)\(", ctl))
    web_only = {"passkey_add"}                                     # passkeys are added in a browser
    missing = sorted(a for a in _actions() if a not in handled and a not in web_only and a not in PAGE_ONLY)
    assert missing == [], f"Settings buttons that do nothing in the apps: {missing}"


def test_every_settings_action_shown_on_the_web_works_there():
    bridge = read("webapp", "bridge.js")
    sa = bridge[bridge.index("settings_action: function"):]
    handled = set(re.findall(r'name === "([a-z_]+)"', sa)) | PAGE_ONLY
    missing = sorted(a for a, on_web in _actions().items() if on_web and a not in handled)
    # hidden on the web by its structure (the line check can't see it): free_storage is in the apps' Storage panel.
    # Memories are edited and forgotten in Gink's memory on the web too (0.1.167); the profile photo, the city, the
    # approximate location, the briefing's time and "Try it now", the test notification and the natural voice test
    # work on the web too (0.1.171).
    explained = {"free_storage"}
    sp = read("src", "ginkassistant", "ui", "settings_page.py")
    assert "{type: 'photo', label: 'Profile photo'" in sp and 'name === "forget_memory"' in bridge and 'name === "memory_edit"' in bridge
    assert "{type: 'input', key: 'city', label: 'City'" in sp and "sections: info.web ? [" in sp
    for action in ("set_photo", "remove_photo", "save_city", "detect_location", "save_briefing_time", "brief_now", "test_notify", "test_voice"):
        assert f'name === "{action}"' in sa, action
    assert [a for a in missing if a not in explained] == [], f"buttons shown on the web that only say 'use the app': {missing}"


def test_every_page_event_is_handled_by_the_apps():
    ui = os.path.join(ROOT, "src", "ginkassistant", "ui")
    pages = ["web_chat_view.py", "chat_extras.py", "settings_page.py", "agent_ui.py", "voice_ui.py", "wake_ui.py", "update_ui.py"]
    sent = set()
    for f in pages:
        sent |= set(re.findall(r"ginkEmit\(\s*['\"]([a-z_]+)['\"]", read("src", "ginkassistant", "ui", f)))
    handled = set()
    for f in os.listdir(ui):
        if f.endswith(".py"):
            t = read("src", "ginkassistant", "ui", f)
            handled |= set(re.findall(r'kind\s*==\s*"([a-z_]+)"', t)) | set(re.findall(r'event\.get\("type"\)\s*==\s*"([a-z_]+)"', t))
            for grp in re.findall(r"kind\s+in\s+\(([^)]*)\)", t):
                handled |= set(re.findall(r'"([a-z_]+)"', grp))
    assert sorted(sent - handled) == [], f"page events nobody handles in the apps: {sorted(sent - handled)}"


def test_downloads_links_and_instructions_on_the_web():
    page = read("src", "ginkassistant", "ui", "web_chat_view.py")
    assert "if (link.hasAttribute('download')) return;" in page          # the link catcher blocked every download
    bridge = read("webapp", "bridge.js")
    assert 'if (what === "pro") { window.open(PRICING' in bridge and "/^(mailto|tel|sms):/i.test(u)" in bridge
    assert "The person's own instructions for you" in bridge
    settings = read("src", "ginkassistant", "ui", "settings_page.py")
    assert "var onWeb = !!(S.info && S.info.web);" in settings          # S.info: `info` doesn't exist where Settings draws
    assert "return r && !(r.apps && onWeb);" in settings                # (0.1.171) a row whose info hasn't come is left out


def test_instructions_sync_allows_a_paragraph(tmp_path, monkeypatch):
    import sys
    sys.path.insert(0, os.path.join(ROOT, "src"))
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "i.db"))
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    c = TestClient(b.app)
    h = {"Authorization": "Bearer " + b._token_response("ib@example.com", "I")["token"]}
    text = "Keep answers short. " * 50                                  # 1000 characters
    r = c.put("/account/preferences", headers=h, json={"prefs": {"instructions": text, "theme": "x" * 1000}}).json()
    assert r["prefs"] == {"instructions": text}                          # a paragraph for instructions; other settings stay short


def test_no_window_title_and_chats_glide_open():
    app = read("src", "ginkassistant", "app.py")
    assert 'toga.MainWindow(title="")' in app                          # no "Gink" in the title bar, every platform
    page = read("src", "ginkassistant", "ui", "web_chat_view.py")
    assert "window.loadChat = function" in page and "behavior: 'smooth'" in page and "@keyframes logo-land" in page
    main = read("src", "ginkassistant", "ui", "main_screen.py")
    assert "await web_chat.load_chat(history, _new_message_id)" in main  # one step: no "Thinking..." flicker
    assert "if (window.glideToEnd) glideToEnd();" in read("webapp", "bridge.js")


def test_the_event_handler_never_shadows_module_names():
    """A local 'from x import ApiClient' made ApiClient local to the whole handler and broke feedback."""
    import ast
    src = read("src", "ginkassistant", "ui", "main_screen.py")
    tree = ast.parse(src)
    module_names = {a.asname or a.name for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "handle_composer_event")
    nested = {id(x) for d in ast.walk(fn) if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and d is not fn
              for x in ast.walk(d)}
    local = {a.asname or a.name for n in ast.walk(fn) if isinstance(n, ast.ImportFrom) and id(n) not in nested for a in n.names}
    assert not (local & module_names), f"handle_composer_event imports module names locally: {sorted(local & module_names)}"
