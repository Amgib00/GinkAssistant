"""
Builds Gink on the web:  src/ginkassistant/services/web_app/index.html  (and the full map: web_app/map.html, 0.1.174)

    python tools/build_web_app.py

= the app's own chat page (ui/web_chat_view.py: sidebar, composer, Settings, themes)
+ the sign-in screen (webapp/signin.html) + the browser bridge (webapp/bridge.js).
The server serves it at /app (backend_server.py). Run this after changing the chat
page or webapp/*; tests/test_web_app.py fails if the built file is out of date.
"""
import base64
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "index.html")
sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")


def build_html():
    from ginkassistant.ui.web_chat_view import _build_page_html
    page = _build_page_html("Hi there", "How can I help today?")
    icon = "data:image/png;base64," + base64.b64encode(
        open(os.path.join(ROOT, "icons", "ginkassistant-128.png"), "rb").read()).decode()
    signin = open(os.path.join(ROOT, "webapp", "signin.html"), encoding="utf-8").read().replace("__ICON__", icon)
    bridge = open(os.path.join(ROOT, "webapp", "bridge.js"), encoding="utf-8").read()
    import json
    from ginkassistant.services.voice_profiles import VOICE_PROFILES          # the voice picker's voices
    voices = [{k: v[k] for k in ("key", "name", "desc", "colors")} for v in VOICE_PROFILES]
    bridge = "window.GINK_VOICES = " + json.dumps(voices) + ";\n" + bridge
    import re as _re                                     # Settings > About: the version (pyproject.toml), 0.1.167
    version = _re.search(r'^version = "([^"]+)"', open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read(), _re.M).group(1)
    bridge = "window.GINK_VERSION = " + json.dumps(version) + ";\n" + bridge
    # Media Studio and Tasks & reminders (0.1.171): the apps' own pages, opened over the chat (bridge.js openSub).
    # "</" never ends this <script> early.
    bridge = "window.GINK_PAGES = " + json.dumps(sub_pages()).replace("</", "<\\/").replace("<!--", "<\\!--") + ";\n" + bridge
    # (the phone viewport is in the chat page itself; the browser's bar colour follows the page: syncBars)
    head = f'<title>Gink</title><link rel="icon" href="{icon}"><meta name="theme-color" content="#FFFFFF">'
    page = page.replace("<head>", "<head>" + head, 1) if "<head>" in page else head + page
    i = page.rindex("</body>")
    return ("<!-- Built by tools/build_web_app.py -- edit webapp/* or the app's chat page, not this file. -->\n"
            + page[:i] + signin + "\n<script>\n" + bridge + "\n</script>\n" + page[i:])


# The Tasks page on the web: tasks, reminders and events (what devices sync) -- alarms and timers ring on the device
# that set them, so they aren't offered here; the chat's own colours (light or dark) come in when it opens.
WEB_TASKS = [
    ("<h1>Tasks &amp; alarms</h1>", "<h1>Tasks &amp; reminders</h1>"),
    ("  @media (prefers-color-scheme: dark) { :root { --bg: #111613; --surface: #161C18; --elevated: #1E2620; --border: #2A332C;\n"
     "    --text-main: #E8EEE9; --text-muted: #94A096; --accent-soft: rgba(168,240,60,.12); } }\n", ""),
    ('var KINDS = [["", "All"], ["task", "Tasks"], ["reminder", "Reminders"], ["alarm", "Alarms"], ["timer", "Timers"], ["event", "Events"]];',
     'var KINDS = [["", "All"], ["task", "Tasks"], ["reminder", "Reminders"], ["event", "Events"]];'),
    (r'["alarm", "Alarms", "\u23F0", "rgba(59,91,219,.12)"], ["timer", "Timers", "\u23F2\uFE0F", "rgba(174,62,201,.12)"]',
     r'["event", "Events", "\uD83D\uDCC5", "rgba(59,91,219,.12)"]'),
    (".cards { display: grid; grid-template-columns: repeat(4, 1fr);", ".cards { display: grid; grid-template-columns: repeat(3, 1fr);"),
    (".cards { grid-template-columns: repeat(2, 1fr); gap: 10px; }", ".cards { grid-template-columns: repeat(3, 1fr); gap: 8px; }"),
    ('["Remind me to drink water in 30 minutes", "Wake me up at 6:30", "Help me plan my exam revision", "Set a timer for 10 minutes"]',
     '["Remind me to drink water in 30 minutes", "Remind me to call Ama at 5pm", "Add buy seeds to my list", "Plan my exam revision"]'),
]


def sub_pages() -> dict:
    """The apps' own Media Studio and Tasks pages for Gink on the web (0.1.171). __THEME__ stays: the chat's colours
    go in when a page opens."""
    import json
    from ginkassistant.ui.media_studio_screen import ASPECT_LABELS, PAGE as MEDIA, STYLE_LABELS
    from ginkassistant.services.image_service import ASPECTS, STYLES
    from ginkassistant.services.image_ideas import IDEAS
    from ginkassistant.ui.workspace_page import PAGE as TASKS
    media = (MEDIA.replace("__STYLES__", json.dumps([[k, STYLE_LABELS[k]] for k in STYLES]))
                  .replace("__ASPECTS__", json.dumps([[a, ASPECT_LABELS[a]] for a in ASPECTS]))
                  .replace("__IDEAS__", json.dumps(IDEAS)))
    tasks = TASKS
    for old, new in WEB_TASKS:
        if old not in tasks:
            raise SystemExit(f"ui/workspace_page.py changed: {old[:70]!r} isn't in it any more (tools/build_web_app.py WEB_TASKS)")
        tasks = tasks.replace(old, new)
    return {"media": media, "tasks": tasks}


MAP_OUT = os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "map.html")


def build_map():
    """The full map's page (/map): ui/full_map.py with the chat page's own map (ui/live_media.py) in it."""
    from ginkassistant.ui.full_map import page
    return "<!-- Built by tools/build_web_app.py from ui/full_map.py and ui/live_media.py -- don't edit this file. -->\n" + page()


def sync_genie():
    """Gink Genie's page is a static file: refresh its copy of the older-engines fix (ui/compat.py)."""
    from ginkassistant.ui.compat import with_genie_copy
    path = os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "genie.html")
    old = open(path, encoding="utf-8").read()
    new = with_genie_copy(old)
    if new != old:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
        print("refreshed the compat copy in genie.html")


if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    html = build_html()
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"built {os.path.relpath(OUT, ROOT)} ({len(html) // 1024} KB)")
    full = build_map()
    with open(MAP_OUT, "w", encoding="utf-8") as f:
        f.write(full)
    print(f"built {os.path.relpath(MAP_OUT, ROOT)} ({len(full) // 1024} KB)")
    sync_genie()
