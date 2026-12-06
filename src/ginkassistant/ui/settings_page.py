"""
Settings window and account menu, drawn inside the chat page.

* Account menu: click your name in the sidebar (or the avatar in the rail):
  Settings, Usage, Reply language, Get help, Upgrade plan, About, Log out.
* Settings window: section list on the left with search, rows on the right.
  Cmd/Ctrl + , opens it; Esc closes it.

The page only DRAWS settings. Python (main_screen.py) owns the values:
  Python -> page:  setSettingsState({values, info, lists, ...}), settingsToast(text, kind),
                   setAppearance(theme, font, motion), openSettings(panel)
  page -> Python:  ginkEmit("setting", {key, value}), ginkEmit("settings_action", {name, value})
Every row maps to something Gink really does -- no decorative switches.

Kept as raw strings (r\"\"\") so JavaScript backslashes need no escaping.
"""

ICONS = {
    "general": '<path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    "account": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "privacy": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "billing": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h3"/>',
    "usage": '<path d="M12 21a9 9 0 1 1 9-9"/><path d="M12 12l4-4"/><circle cx="12" cy="12" r="1.2"/>',
    "capabilities": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
    "memory": '<path d="M12 4a4 4 0 0 0-4 4v1a3 3 0 0 0-2 5 3 3 0 0 0 3 5h6a3 3 0 0 0 3-5 3 3 0 0 0-2-5V8a4 4 0 0 0-4-4z"/><path d="M12 4v16"/>',
    "storage": '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
    "personalization": '<path d="M12 3l1.9 5.8H20l-4.9 3.6 1.9 5.8L12 14.6l-5 3.6 1.9-5.8L4 8.8h6.1z"/>',
    "location": '<path d="M12 21s-7-6.2-7-12a7 7 0 0 1 14 0c0 5.8-7 12-7 12z"/><circle cx="12" cy="9" r="2.5"/>',
    "connected": '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
    "briefing": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "sync": '<path d="M20 11a8 8 0 0 0-14.3-4.9L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.9L20 16"/><path d="M20 20v-4h-4"/>',
    "advanced": '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14"/><circle cx="12" cy="17.2" r=".6"/>',
    "about": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><circle cx="12" cy="7.8" r=".6"/>',
    "voice": '<path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4"/>',
    # their own icons (they had borrowed General's gear)
    "family": '<circle cx="9" cy="7.5" r="3"/><circle cx="17" cy="9.5" r="2.3"/><path d="M3.5 20a5.5 5.5 0 0 1 11 0M14.2 20a3.8 3.8 0 0 1 6.6-2.6"/>',
    "workspace": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 21v-4h6v4M8 7h2M14 7h2M8 11h2M14 11h2"/>',
    "schedules": '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5M9 2h6"/>',
    "keyboard": '<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
    "language": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 2.5 15.3 0 18M12 3c-2.5 2.7-2.5 15.3 0 18"/>',
    "upgrade": '<circle cx="12" cy="12" r="9"/><path d="M12 16V8M8.5 11.5L12 8l3.5 3.5"/>',
    "logout": '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l-5-5 5-5M5 12h11"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "moon": '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
    # icon buttons (0.1.167): share (an arrow out of a tray), open (out of the window), link (a chain), eye (view)...
    "share": '<path d="M12 15.5V3.5"/><path d="M7.5 8L12 3.5 16.5 8"/><path d="M5 12.5V19a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 19v-6.5"/>',
    "open": '<path d="M14 4h6v6"/><path d="M20 4l-8.5 8.5"/><path d="M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/>',
    "link": '<path d="M9.6 14.4l4.8-4.8"/><path d="M11 6.6l1.7-1.7a4.3 4.3 0 0 1 6.1 6.1l-1.7 1.7"/><path d="M13 17.4l-1.7 1.7a4.3 4.3 0 0 1-6.1-6.1l1.7-1.7"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    "edit": '<path d="M4 20h4L19.2 8.8a2.8 2.8 0 0 0-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/>',
    "trash": '<path d="M4.5 7h15"/><path d="M10 11v6M14 11v6"/><path d="M6.5 7l.9 11.6A2 2 0 0 0 9.4 20.5h5.2a2 2 0 0 0 2-1.9L17.5 7"/><path d="M9.5 7V4.5h5V7"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
    "download": '<path d="M12 4v11"/><path d="M7.5 10.5L12 15l4.5-4.5"/><path d="M5 17v1.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V17"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v4.5h-4.5"/>',
    "send": '<path d="M4 12l16-8-6 16-2.5-6.5z"/><path d="M11.5 13.5L20 4"/>',
}
# what each icon button says (its tooltip and what a screen reader reads) when the row doesn't say it
ICON_WORDS = {"share": "Share", "open": "Open", "link": "Start import", "eye": "View", "edit": "Edit", "trash": "Delete",
              "plus": "Add", "copy": "Copy", "download": "Download", "refresh": "Check", "send": "Send"}


# Settings > Privacy > Privacy choices when the server doesn't list its own (the same as backend_server.POLICY_PAGES)
GINK_SITE = "https://amgib00.github.io/GinkAssistant/"
POLICY_PAGES = (("privacy", "Privacy policy", "privacy.html"),
                ("disclosure", "Responsible disclosure policy", "responsible-disclosure.html"),
                ("terms_commercial", "Terms of service: Commercial", "terms-commercial.html"),
                ("terms_consumer", "Terms of service: Consumer", "terms.html"),
                ("dpa", "Data Processing Agreement", "dpa.html"),
                ("usage", "Usage Policy", "usage-policy.html"))


# Settings > About > Open-source licenses (0.1.167): what Gink is built with, and each project's license
LICENSES = (
    ("Python", "The language Gink is written in", "Python Software Foundation License"),
    ("BeeWare Toga and Briefcase", "The apps' windows and their installers", "BSD-3-Clause"),
    ("httpx", "Every network call", "BSD-3-Clause"),
    ("Groq Python library", "Talking to the AI", "Apache-2.0"),
    ("FastAPI, Starlette and Uvicorn", "Gink's server", "MIT (FastAPI) and BSD-3-Clause"),
    ("Pydantic", "Checking what the server receives", "MIT"),
    ("Python-Markdown", "Formatting answers", "BSD-3-Clause"),
    ("Pygments", "Colouring code", "BSD-2-Clause"),
    ("Pillow", "Photos and images", "MIT-CMU"),
    ("pypdf", "Reading PDFs", "BSD-3-Clause"),
    ("openpyxl", "Excel files", "MIT"),
    ("fpdf2", "PDFs Gink makes", "LGPL-3.0"),
    ("segno", "QR codes", "BSD-3-Clause"),
    ("defusedxml", "Reading news feeds safely", "Python Software Foundation License"),
    ("SpeechRecognition", "Turning speech into text", "BSD-3-Clause"),
    ("Vosk", "Listening for \u201cHey Gink\u201d on the device", "Apache-2.0"),
    ("pygame", "Playing Gink's voice", "LGPL-2.1"),
    ("NumPy, SciPy, librosa and Numba", "Recognising songs", "BSD-3-Clause, BSD-3-Clause, ISC, BSD-2-Clause"),
    ("llama-cpp-python", "The offline AI model", "MIT"),
    ("psutil", "Checking the device", "BSD-3-Clause"),
    ("MapLibre GL JS", "The maps", "BSD-3-Clause"),
    ("Pyodide", "Running Python code in the chat", "MPL-2.0"),
    ("Noto Sans", "The letters on the maps", "SIL Open Font License 1.1"),
    ("OpenStreetMap", "Map data", "Open Database License (ODbL)"),
    ("OpenMapTiles", "How the map data is organised", "CC-BY 4.0"),
)


def icon(name: str, size: int = 18) -> str:
    return (f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="currentColor" '
            f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


SETTINGS_CSS = r"""
  /* ---------- appearance: dark theme, fonts, reduced motion ---------- */
  html.theme-dark, body.theme-dark {
    --bg: #161917; --surface: #1C201D; --elevated: #252A26; --border: #333A35; --hover: #2D332E;
    --text-main: #E6EBE3; --text-muted: #9AA398; --accent: #8FD14A; --accent-dim: #7BBF22;
    --accent-soft: #24331A; --on-accent: #0F1410; --sidebar: #131614; --danger: #FF7A6E;
    color-scheme: dark;
  }
  body.theme-dark #composer-wrap { background: linear-gradient(to bottom, rgba(22,25,23,0), var(--bg) 22px); }
  body.theme-dark.home #composer-wrap { background: transparent; }
  body.theme-dark #cin::placeholder { color: #7D857B; }
  body.theme-dark .vcard:hover, body.theme-dark #composer { box-shadow: none; }
  body.font-serif #feed { font-family: "New York", "Iowan Old Style", Georgia, "Times New Roman", serif; }
  body.font-mono #feed { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; font-size: 14px; }
  body.reduced-motion *, body.reduced-motion *::before, body.reduced-motion *::after {
    animation: none !important; transition: none !important;
  }

  /* ---------- account menu ---------- */
  .side-foot { cursor: pointer; }
  #acct-menu {
    position: fixed; left: 12px; bottom: 64px; width: 248px; z-index: 45;
    background: var(--bg); border: 1px solid var(--border); border-radius: 14px; padding: 6px;
    box-shadow: 0 12px 34px rgba(0,0,0,0.16); display: none;
  }
  #acct-menu.open { display: block; animation: pop-in 0.14s ease-out; }
  #acct-menu .email { padding: 8px 10px 6px; font-size: 12.5px; color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  #acct-menu button {
    display: flex; align-items: center; width: 100%; border: none; background: transparent; font: inherit;
    font-size: 14px; color: var(--text-main); padding: 8px 10px; border-radius: 9px; cursor: pointer; text-align: left;
  }
  #acct-menu button:hover { background: var(--elevated); }
  #acct-menu button svg { margin-right: 11px; color: var(--text-muted); flex: none; }
  #acct-menu .kbd { margin-left: auto; color: var(--text-muted); font-size: 12px; }
  #acct-menu .sep { height: 1px; background: var(--border); margin: 6px 4px; }

  /* ---------- settings window ---------- */
  #settings-back {
    position: fixed; top: 0; right: 0; bottom: 0; left: 0; z-index: 48; background: rgba(15,18,16,0.32);
    display: none; align-items: center; justify-content: center; padding: 18px;
  }
  #settings-back.open { display: flex; animation: fade-in 0.15s ease-out; }
  .settings {
    width: 100%; max-width: 1000px; height: 100%; max-height: 740px; display: flex; overflow: hidden;
    background: var(--bg); border-radius: 18px; box-shadow: 0 24px 70px rgba(0,0,0,0.28);
    animation: pop-in 0.18s cubic-bezier(0.22, 1, 0.36, 1);
  }
  .s-nav { width: 220px; flex: none; border-right: 1px solid var(--border); padding: 14px 10px; overflow-y: auto; background: var(--sidebar); }
  .s-search { display: flex; align-items: center; border: 1px solid var(--border); border-radius: 10px; padding: 0 10px; margin-bottom: 12px; background: var(--bg); }
  .s-search svg { color: var(--text-muted); flex: none; }
  .s-search input { border: none; outline: none; background: transparent; font: inherit; font-size: 14px; color: var(--text-main); padding: 8px; width: 100%; }
  .s-group { font-size: 12px; color: var(--text-muted); padding: 10px 10px 4px; }
  .s-nav button {
    display: flex; align-items: center; width: 100%; border: none; background: transparent; font: inherit; font-size: 14px;
    color: var(--text-main); padding: 7px 10px; border-radius: 9px; cursor: pointer; text-align: left; margin-bottom: 1px;
  }
  .s-nav button svg { margin-right: 11px; color: var(--text-muted); flex: none; }
  .s-nav button:hover { background: var(--elevated); }
  .s-nav button.active { background: var(--hover, var(--elevated)); font-weight: 500; }
  .s-main { flex: 1; overflow-y: auto; position: relative; padding: 18px 30px 40px; }
  .s-close {
    position: sticky; top: 0; float: right; margin-right: -12px; width: 32px; height: 32px; border-radius: 8px;
    border: none; background: var(--bg); color: var(--text-muted); cursor: pointer; display: flex; align-items: center; justify-content: center; z-index: 2;
  }
  .s-close:hover { background: var(--elevated); color: var(--text-main); }
  .s-section h3 { font-size: 16px; font-weight: 600; margin: 26px 0 6px; }
  .s-section:first-child h3 { margin-top: 32px; }
  .s-row { display: flex; align-items: center; padding: 14px 0; border-bottom: 1px solid var(--border); min-height: 30px; }
  .s-row:last-child { border-bottom: none; }
  .s-row .lab { flex: 1; min-width: 0; padding-right: 18px; }
  .s-row .lab b { font-weight: 500; font-size: 14.5px; display: block; }
  .s-row .lab span { color: var(--text-muted); font-size: 13px; display: block; margin-top: 3px; line-height: 1.4; }
  .s-row .ctl { flex: none; display: flex; align-items: center; }
  .s-row.stack { display: block; }
  .s-row.stack .ctl { margin-top: 10px; }
  .s-row.hit { background: var(--accent-soft); border-radius: 8px; padding-left: 8px; padding-right: 8px; }
  /* switch */
  .sw { position: relative; width: 40px; height: 24px; flex: none; }
  .sw input { opacity: 0; width: 0; height: 0; position: absolute; }
  .sw i { position: absolute; top: 0; right: 0; bottom: 0; left: 0; background: #C9CFC6; border-radius: 999px; cursor: pointer; transition: background 0.18s; }
  .sw i::after { content: ""; position: absolute; width: 18px; height: 18px; left: 3px; top: 3px; border-radius: 50%; background: #fff; transition: transform 0.18s; box-shadow: 0 1px 2px rgba(0,0,0,0.2); }
  .sw input:checked + i { background: #2F7DE1; }
  body.theme-dark .sw i { background: #4A524C; }
  body.theme-dark .sw input:checked + i { background: #2F7DE1; }     /* ON must still look on in dark mode */
  .sw input:checked + i::after { transform: translateX(16px); }
  .sw input:disabled + i { opacity: 0.45; cursor: default; }
  /* segmented */
  .seg { display: flex; background: var(--elevated); border-radius: 10px; padding: 3px; }
  .seg button { border: none; background: transparent; font: inherit; font-size: 13.5px; color: var(--text-muted); padding: 5px 12px; border-radius: 8px; cursor: pointer; display: flex; align-items: center; }
  .seg button.on { background: var(--bg); color: var(--text-main); box-shadow: 0 1px 3px rgba(0,0,0,0.12); }
  .seg.icons button { padding: 5px 8px; }
  /* select */
  .s-select { font: inherit; font-size: 14px; color: var(--text-main); background: transparent; border: none; padding: 4px 22px 4px 8px; border-radius: 8px; cursor: pointer; -webkit-appearance: none; appearance: none;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%23889086' stroke-width='2'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E");
    background-repeat: no-repeat; background-position: right 4px center; }
  .s-select:hover { background-color: var(--elevated); }
  .s-select option { color: #1C211D; }
  .s-input { font: inherit; font-size: 14px; color: var(--text-main); background: var(--bg); border: 1px solid var(--border); border-radius: 9px; padding: 7px 10px; width: 230px; outline: none; }
  .s-input:focus { border-color: var(--accent); }
  .s-btn { font: inherit; font-size: 13.5px; border-radius: 999px; padding: 7px 15px; cursor: pointer; border: 1px solid var(--border); background: var(--bg); color: var(--text-main); margin-left: 8px; white-space: nowrap; }
  .s-btn:hover { background: var(--elevated); }
  .s-btn.primary { background: var(--accent); border-color: var(--accent); color: var(--on-accent); font-weight: 500; }
  .s-btn.danger { color: #fff; background: #E5251B; border-color: #E5251B; }
  .s-btn.danger-ghost { color: var(--danger); }
  .s-btn:disabled { opacity: 0.5; cursor: default; }
  .s-note { color: var(--text-muted); font-size: 13px; line-height: 1.5; padding: 10px 0; }
  .s-link { border: none; background: none; padding: 0; margin: 0; font: inherit; color: var(--text-main); text-decoration: underline;
            text-underline-offset: 2px; cursor: pointer; }
  .s-link:hover { color: var(--accent); }
  .s-prompt { white-space: pre-wrap; word-wrap: break-word; margin: 0; padding: 12px 14px; border: 1px solid var(--border); border-radius: 10px;
              background: var(--elevated); color: var(--text-main); font: 13px/1.55 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
              max-height: 220px; overflow: auto; -webkit-user-select: text; user-select: text; }
  .s-list { width: 100%; }
  .s-item { display: flex; align-items: center; padding: 9px 0; border-bottom: 1px solid var(--border); font-size: 14px; }
  .s-item:last-child { border-bottom: none; }
  .s-item .t { flex: 1; min-width: 0; }
  .s-item .m { color: var(--text-muted); font-size: 12.5px; margin-left: 10px; white-space: nowrap; }
  .s-item.tall { flex-wrap: wrap; gap: 8px 12px; align-items: flex-start; padding: 12px 0; }
  .s-item.tall .tm { flex: 1 1 260px; min-width: 0; }
  .s-item.tall .t { font-weight: 600; }
  .s-item.tall .m { margin: 3px 0 0; white-space: normal; line-height: 1.45; }
  .s-item-acts { display: flex; flex-wrap: wrap; gap: 6px; }
  .meter2 { width: 100%; height: 10px; border-radius: 999px; background: var(--elevated); overflow: hidden; margin: 6px 0 4px; }
  .meter2 i { display: block; height: 100%; border-radius: 999px; background: var(--accent); transition: width 0.4s; }
  .meter2.high i { background: #E0812A; } .meter2.full i { background: var(--danger); }
  .badge { display: inline-block; font-size: 12px; font-weight: 600; padding: 2px 9px; border-radius: 999px; background: var(--elevated); color: var(--text-muted); margin-left: 8px; }
  .badge.pro { background: var(--accent-soft); color: var(--accent); }
  kbd.kbd { display: inline-block; min-width: 26px; text-align: center; font: 600 12.5px -apple-system, 'Segoe UI', Roboto, sans-serif;
    color: var(--text-main); background: var(--elevated); border: 1px solid var(--border); border-bottom-width: 2px;
    border-radius: 7px; padding: 3px 8px; }
  .kplus { color: var(--text-muted); margin: 0 5px; font-size: 12px; }
  .avatar-lg { width: 44px; height: 44px; border-radius: 50%; background: var(--elevated); display: inline-flex; align-items: center; justify-content: center;
    font-weight: 600; font-size: 15px; color: var(--text-main); margin-left: 12px; overflow: hidden; flex: none; }
  .avatar-lg img { width: 100%; height: 100%; object-fit: cover; }
  .s-textarea { width: 100%; min-height: 96px; font: inherit; font-size: 14px; color: var(--text-main); background: var(--bg);
    border: 1px solid var(--border); border-radius: 12px; padding: 10px 12px; outline: none; resize: vertical; line-height: 1.5; }
  .s-textarea:focus { border-color: var(--accent); }
  #lang-back { position: fixed; top: 0; right: 0; bottom: 0; left: 0; z-index: 55; background: rgba(15,18,16,0.32); display: none; align-items: center; justify-content: center; padding: 18px; }
  #lang-back.open { display: flex; }
  .lang-box { width: 100%; max-width: 760px; max-height: 80vh; background: var(--bg); border-radius: 18px; box-shadow: 0 24px 70px rgba(0,0,0,0.28); display: flex; flex-direction: column; overflow: hidden; }
  .lang-head { display: flex; align-items: center; padding: 20px 22px 12px; flex: none; }
  .lang-head h2 { flex: 1; margin: 0; font-size: 21px; }
  .lang-search { margin: 0 22px 12px; display: flex; align-items: center; border: 1.5px solid #2F7DE1; border-radius: 10px; padding: 0 10px; flex: none; min-height: 42px; }
  .lang-search input { border: none; outline: none; background: transparent; font: inherit; font-size: 15px; color: var(--text-main); padding: 9px 8px; width: 100%; }
  .lang-grid { overflow-y: auto; padding: 0 16px 18px; display: -webkit-flex; display: flex; -webkit-flex-wrap: wrap; flex-wrap: wrap; align-content: flex-start; flex: 1 1 auto; min-height: 0; }
  .lang-grid button { text-align: left; border: none; background: transparent; border-radius: 10px; padding: 9px 12px; cursor: pointer; font: inherit; color: var(--text-main); display: flex; align-items: center; width: 33.33%; margin: 0; }
  .lang-grid button:hover { background: var(--elevated); }
  .lang-grid button.sel { background: #E5EEFB; }
  body.theme-dark .lang-grid button.sel { background: #22324A; }
  .lang-grid .ln { flex: 1; min-width: 0; }
  .lang-grid b { display: block; color: var(--text-main); font-weight: 600; font-size: 14.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .lang-grid span { display: block; font-size: 12.5px; color: var(--text-muted); margin-top: 2px; }
  .lang-grid .ck { color: #2F7DE1; margin-left: 6px; flex: none; }
  @media (max-width: 700px) { .lang-grid button { width: 50%; } }
  /* icon buttons (0.1.167): one round button with its icon; what it does is its tooltip and its accessible name */
  .s-icon { width: 36px; height: 36px; flex: none; display: inline-flex; align-items: center; justify-content: center; margin-left: 8px;
    border-radius: 999px; border: 1px solid var(--border); background: var(--bg); color: var(--text-main); cursor: pointer; padding: 0; }
  .s-icon:hover { background: var(--elevated); }
  .s-icon:focus-visible, .s-btn:focus-visible { outline: 2px solid #2F7DE1; outline-offset: 2px; }
  .s-icon.danger { color: var(--danger); }
  .s-icon.primary { background: var(--accent); border-color: var(--accent); color: var(--on-accent); }
  .s-icon svg { width: 18px; height: 18px; }
  .s-time { width: auto !important; min-width: 112px; }
  /* Settings > Usage: the last 30 days, one bar a day */
  .s-bars { display: flex; align-items: flex-end; gap: 3px; height: 92px; margin: 10px 0 4px; padding-bottom: 2px; border-bottom: 1px solid var(--border); }
  .s-bars i { flex: 1; min-width: 3px; background: var(--accent); border-radius: 3px 3px 0 0; opacity: .85; }
  .s-bars i.zero { background: var(--border); height: 2px !important; }
  .s-bars i.today { opacity: 1; box-shadow: 0 0 0 1px var(--accent); }
  .s-bars-axis { display: flex; justify-content: space-between; font-size: 12px; color: var(--text-muted); }
  /* Settings > Scheduled tasks > Edit: the task's own fields, in place */
  .tsk-edit { width: 100%; padding: 10px 0 4px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .tsk-edit textarea { width: 100%; min-height: 64px; }
  /* Gink's memory (0.1.167): view, add to, edit or delete what Gink remembers */
  #mem-back, #lic-back { position: fixed; top: 0; right: 0; bottom: 0; left: 0; z-index: 56; background: rgba(15,18,16,0.32); display: none;
    align-items: center; justify-content: center; padding: 18px; }
  #mem-back.open, #lic-back.open { display: flex; }
  .mem-box { width: 100%; max-width: 720px; max-height: 84vh; background: var(--bg); border-radius: 18px; box-shadow: 0 24px 70px rgba(0,0,0,0.28);
    display: flex; flex-direction: column; overflow: hidden; }
  .mem-head { display: flex; align-items: center; gap: 10px; padding: 20px 22px 4px; flex: none; }
  .mem-head h2 { margin: 0; font-size: 21px; }
  .mem-count { color: var(--text-muted); font-size: 13.5px; flex: 1; }
  .mem-sub { padding: 2px 22px 12px; color: var(--text-muted); font-size: 13.5px; line-height: 1.5; flex: none; }
  .mem-tools { display: flex; gap: 10px; align-items: center; padding: 0 22px 12px; flex: none; }
  .mem-tools .lang-search { margin: 0; flex: 1; }
  .mem-add { padding: 0 22px 12px; flex: none; }
  .mem-acts { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
  .mem-list { overflow-y: auto; padding: 0 22px; flex: 1 1 auto; min-height: 60px; }
  .mem-item { display: flex; align-items: flex-start; gap: 10px; padding: 12px 0; border-bottom: 1px solid var(--border); }
  .mem-item:last-child { border-bottom: none; }
  .mem-item .mt { flex: 1; min-width: 0; font-size: 14.5px; line-height: 1.5; overflow-wrap: anywhere; padding-top: 7px; }
  .mem-item .mt small { display: block; color: var(--text-muted); font-size: 12px; margin-top: 2px; }
  .mem-item .s-icon { margin-left: 0; }
  .mem-item.editing { display: block; }
  .mem-foot { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 12px 22px 16px; border-top: 1px solid var(--border); flex: none; }
  .mem-foot span { color: var(--text-muted); font-size: 12.5px; }
  .lic-list { overflow-y: auto; padding: 0 22px 18px; }
  .lic-list div { padding: 10px 0; border-bottom: 1px solid var(--border); font-size: 14px; }
  .lic-list b { font-weight: 600; } .lic-list span { color: var(--text-muted); font-size: 13px; display: block; }
  @media (max-width: 700px) { #mem-back, #lic-back { padding: 0; } .mem-box { max-height: none; height: 100%; border-radius: 0; } }

  /* ---------- how the chat looks (Settings > General, 0.1.167) ---------- */
  body.ts-small #feed { font-size: 13.5px; } body.ts-large #feed { font-size: 17px; } body.ts-larger #feed { font-size: 19px; }
  body.ts-large #cin, body.ts-larger #cin { font-size: 16.5px; }
  body.wide-chat #feed { max-width: 1060px; }
  body.wide-chat .assistant-text, body.wide-chat .code-block, body.wide-chat .doc-block, body.wide-chat .md-block { max-width: 1020px; }
  body.wide-chat #composer, body.wide-chat #cstatus, body.wide-chat .disclaimer { max-width: 1060px; }
  body.code-wrap .code-block-body pre { white-space: pre-wrap !important; overflow-wrap: anywhere; }
  body.code-wrap .code-block-body .lns { display: none; }
  body.no-run .code-block [data-cb="run"] { display: none !important; }
  body.no-captions #v-you, body.no-captions #v-gink { visibility: hidden; }
  #s-toast { position: fixed; left: 50%; bottom: 28px; transform: translateX(-50%); z-index: 60; background: #1C211D; color: #fff;
    padding: 9px 16px; border-radius: 10px; font-size: 13.5px; opacity: 0; pointer-events: none; transition: opacity 0.2s; max-width: 80vw; }
  #s-toast.show { opacity: 1; }
  #s-toast.err { background: #B4261C; }
  .s-empty { color: var(--text-muted); font-size: 14px; padding: 20px 0; }
  .s-skel { padding: 4px 0; }
  .sk-row { display: flex; align-items: center; gap: 12px; padding: 10px 2px; }
  .sk-col { flex: 1; display: flex; flex-direction: column; gap: 7px; }
  .sk { display: block; border-radius: 6px; background: linear-gradient(90deg, var(--border) 25%, var(--elevated, #eee) 50%, var(--border) 75%);
        background-size: 200% 100%; animation: sk-shine 1.3s ease-in-out infinite; }
  .sk-dot { width: 34px; height: 34px; border-radius: 50%; flex: none; } .sk-l1 { height: 12px; width: 45%; } .sk-l2 { height: 10px; width: 70%; }
  @keyframes sk-shine { from { background-position: 100% 0; } to { background-position: -100% 0; } }
  @media (prefers-reduced-motion: reduce) { .sk { animation: none; } }
  @media (max-width: 700px) {
    #settings-back { padding: 0; }
    .settings { border-radius: 0; max-height: none; flex-direction: column; }
    .s-nav { width: auto; border-right: none; border-bottom: 1px solid var(--border); display: flex; overflow-x: auto; padding: 8px; }
    .s-nav .s-search, .s-nav .s-group { display: none; }
    .s-nav button { width: auto; white-space: nowrap; }
    .s-main { padding: 6px 16px 40px; }
    .s-row { flex-wrap: wrap; } .s-row .ctl { margin-top: 8px; }
    /* the label keeps a readable width; a wide control (a value + a button) moves under it instead of
       squeezing the description into a narrow column. Switches still fit beside it. */
    .s-row .lab { min-width: 58%; }
    .s-row .ctl { margin-left: auto; max-width: 100%; flex-wrap: wrap; justify-content: flex-end; }
  }
"""

SETTINGS_HTML = r"""
  <div id="acct-menu" role="menu">
    <div class="email" id="am-email"></div>
    <button data-am="settings">__I_general__Settings<span class="kbd" id="am-kbd">Ctrl ,</span></button>
    <button data-am="usage">__I_usage__Usage</button>
    <button data-am="language">__I_language__Reply language</button>
    <button data-am="help">__I_help__Get help</button>
    <div class="sep"></div>
    <button data-am="upgrade">__I_upgrade__Upgrade plan</button>
    <button data-am="about">__I_about__About Gink</button>
    <div class="sep"></div>
    <button data-am="logout">__I_logout__Log out</button>
  </div>
  <div id="settings-back">
    <div class="settings" role="dialog" aria-modal="true" aria-label="Settings">
      <nav class="s-nav" id="s-nav">
        <div class="s-search">__I_search__<input id="s-q" placeholder="Search" autocomplete="off"></div>
      </nav>
      <div class="s-main" id="s-main">
        <button class="s-close" id="s-close" title="Close">__I_close__</button>
        <div id="s-body"></div>
      </div>
    </div>
  </div>
  <div id="s-toast"></div>
  <div id="mem-back"><div class="mem-box" role="dialog" aria-modal="true" aria-labelledby="mem-title">
    <div class="mem-head"><h2 id="mem-title">Gink’s memory</h2><span class="mem-count" id="mem-count"></span>
      <button class="s-close" id="mem-close" style="position:static;margin:0" title="Close" aria-label="Close">__I_close__</button></div>
    <div class="mem-sub">What Gink remembers about you, on all your devices. It uses these in your chats when they help.</div>
    <div class="mem-tools"><div class="lang-search">__I_search__<input id="mem-q" placeholder="Search memories" autocomplete="off" aria-label="Search memories"></div>
      <button class="s-icon primary" id="mem-add-open" title="Add to memory" aria-label="Add to memory">__I_plus__</button></div>
    <div class="mem-add" id="mem-add" hidden>
      <textarea class="s-textarea" id="mem-new" maxlength="300" placeholder="e.g. I live in Accra and work as a nurse" aria-label="Something for Gink to remember"></textarea>
      <div class="mem-acts"><button class="s-btn" id="mem-add-cancel">Cancel</button><button class="s-btn primary" id="mem-add-save">Save to memory</button></div></div>
    <div class="mem-list" id="mem-list"></div>
    <div class="mem-foot"><span id="mem-note"></span><button class="s-btn danger-ghost" id="mem-forget-all">Forget everything</button></div>
  </div></div>
  <div id="lic-back"><div class="mem-box" role="dialog" aria-modal="true" aria-labelledby="lic-title">
    <div class="mem-head"><h2 id="lic-title">Open-source licenses</h2><span class="mem-count"></span>
      <button class="s-close" id="lic-close" style="position:static;margin:0" title="Close" aria-label="Close">__I_close__</button></div>
    <div class="mem-sub">Gink is built with these open-source projects. Thank you to everyone who makes them.</div>
    <div class="lic-list" id="lic-list"></div>
  </div></div>
  <div id="lang-back"><div class="lang-box" role="dialog" aria-label="Choose your language">
    <div class="lang-head"><h2>Choose your language</h2><button class="s-close" id="lang-close" style="position:static;margin:0">__I_close__</button></div>
    <div class="lang-search">__I_search__<input id="lang-q" placeholder="Search languages" autocomplete="off"></div>
    <div class="lang-grid" id="lang-grid"></div>
  </div></div>
"""

SETTINGS_JS = r"""
  // ======================= settings window & account menu =======================
  var S = {values: {}, info: {}, lists: {}, open: false, panel: 'general'};
  var SICON = __SICONS__;
  var LANGS = [['auto','Same as my message'],['en','English'],['fr','Fran\u00e7ais'],['wo','Wolof (experimental)'],
               ['kri','Krio (experimental)'],['ar','\u0627\u0644\u0639\u0631\u0628\u064a\u0629'],['pt','Portugu\u00eas'],['es','Espa\u00f1ol']];

  // Settings > Memory > "Import memory from other AI providers": what to ask the other assistant (memory_rules.IMPORT_PROMPT)
  var MEM_IMPORT_PROMPT = __MEM_IMPORT_PROMPT__;
  var GINK_SITE = __GINK_SITE__;
  var DEFAULT_POLICIES = __POLICY_PAGES__;            // the same list as the server's POLICY_PAGES (a test keeps them equal)
  function POLICIES() {                                // Settings > Privacy > Privacy choices: Gink's own pages
    var mine = (S.info.policies || []).filter(function (p) { return p && p.url && p.label; });
    return mine.length ? mine : DEFAULT_POLICIES.map(function (p) { return {id: p[0], label: p[1], url: GINK_SITE + p[2]}; });
  }
  function MEM_HELP(part) { return (S.info.memory_help_url || GINK_SITE + 'memory.html') + '#' + part; }

  // Each panel: sections of rows. Row types: seg, select, toggle, input, button, info, html, prompt.
  function PANELS() {
    var v = S.values, info = S.info, L = S.lists;
    var pro = info.plan === 'pro';
    return [
      {id: 'general', group: 'Settings', title: 'General', sections: [
        {title: 'Appearance', rows: [
          {type: 'seg', key: 'theme', label: 'Theme', icons: true, options: [['system', SICON.monitor, 'Match system'], ['light', SICON.sun, 'Light'], ['dark', SICON.moon, 'Dark']]},
          {type: 'select', key: 'chat_font', label: 'Chat font', options: [['sans', 'System'], ['serif', 'Serif'], ['mono', 'Monospace']]},
          {type: 'seg', key: 'text_size', label: 'Text size', desc: 'How big the conversation’s text is on this device.',
           options: [['small', 'Small'], ['default', 'Default'], ['large', 'Large'], ['larger', 'Larger']]},
          {type: 'seg', key: 'chat_width', label: 'Chat width', desc: 'Wide gives answers, tables and code more of a big screen.', options: [['default', 'Default'], ['wide', 'Wide']]},
          {type: 'seg', key: 'motion', label: 'Motion', desc: 'Reduce animation in streaming responses and other interface elements.', options: [['system', 'System'], ['reduced', 'Reduced']]}]},
        {title: 'Language', rows: [
          {type: 'lang', label: 'Reply language', desc: 'The language Gink answers in. Answers are best in widely used languages; ones marked experimental may contain mistakes.'}]},
        {title: 'Chats', rows: [
          {type: 'select', key: 'open_with', label: 'Open Gink with', desc: 'What you see when Gink opens.', options: [['new', 'A new chat'], ['last', 'My last chat']]},
          {type: 'toggle', key: 'follow_answer', label: 'Follow answers as they’re written', desc: 'Keep the newest words in view while Gink writes. Scroll up to read from the start; turn this off to stay where you are.'},
          {type: 'toggle', key: 'code_wrap', label: 'Wrap long lines of code', desc: 'Long lines continue on the next line instead of scrolling sideways.'},
          {type: 'toggle', key: 'spellcheck', label: 'Check spelling as I type', desc: 'Underline misspelled words in the message box.'}]},
        {title: 'Connection', rows: [
          {type: 'seg', key: 'data_saver', label: 'Data saver', desc: 'Sends smaller photos and video frames and checks for changes less often. Auto turns it on when your connection is slow or your device asks to save data. Whatever you send while offline waits, and goes when you\u2019re back.',
           options: [['auto', 'Auto'], ['on', 'On'], ['off', 'Off']]}]},
        {title: 'Notifications', rows: [
          info.web
            ? {type: 'toggle', key: 'notify_system', label: 'Browser notifications',
               desc: 'When this tab isn\u2019t in front, Gink\u2019s notifications \u2014 scheduled task results, reminders, updates \u2014 also show on your computer or phone (your browser asks you first).'}
            : {type: 'toggle', key: 'notify_system', label: 'Show in ' + (info.notify_where || 'your notifications'),
               desc: 'Gink\u2019s notifications \u2014 scheduled task results, reminders, updates, notices \u2014 also go to ' +
                     (info.notify_where || 'your device\u2019s notifications') + ', with a banner when Gink isn\u2019t in front.' +
                     (info.notify_status ? ' ' + info.notify_status : '')},
          {type: 'button', label: 'Test notification', desc: 'Send one now to see it arrive.', action: 'test_notify', text: 'Send', icon: 'send'},
          {type: 'toggle', key: 'notify_answers', label: 'When an answer is ready', desc: 'If Gink isn’t in front when a longer answer finishes, it tells you.'},
          {type: 'toggle', key: 'notify_tasks', label: 'Scheduled task results', desc: 'Tell you when a scheduled task has a new result. It’s in the task’s own chat either way.'},
          {type: 'toggle', key: 'notify_reminders', label: 'Reminders and alarms', desc: 'Show a system notification when a reminder, alarm or timer is due.'},
          {type: 'toggle', key: 'briefing_enabled', label: 'Morning briefing', desc: 'Get your daily briefing automatically at your briefing time.'},
          {type: 'toggle', key: 'notify_sound', label: 'Play a sound', desc: 'A soft chime with Gink’s notifications on this device.'},
          {type: 'toggle', key: 'quiet_on', label: 'Quiet hours', desc: 'No sounds or banners between these times; notifications wait in Gink. Reminders and alarms you set still come.'},
          {type: 'html', label: 'Quiet from', desc: 'Your time on this device.', html: timePair('quiet_from', 'quiet_to', v.quiet_from || '22:00', v.quiet_to || '07:00', !v.quiet_on)}]}]},
      {id: 'voice', group: 'Settings', title: 'Voice', sections: [
        {title: '', rows: [{type: 'voicecar'}]},
        {title: 'Voice settings', rows: [
          {type: 'select', key: 'speech_lang', label: 'Language', desc: 'The language you speak to Gink in. Speech recognition needs one language \u2014 it can\u2019t detect it automatically.',
           options: (info.speech_langs || [['en-US', 'English (United States)']])},
          {type: 'select', key: 'voice_speed', label: 'Speed', options: [['slow', 'Slow'], ['normal', 'Normal'], ['fast', 'Fast']]},
          {type: 'toggle', key: 'read_aloud', label: 'Read replies aloud', desc: 'Speak answers to typed messages too. Voice conversations are always spoken.'},
          {type: 'button', label: 'Natural voice', desc: 'Check that the human-sounding voice works. If it doesn\u2019t, Gink uses a standard voice and this tells you why.', action: 'test_voice', text: 'Test'}]},
        {title: 'Voice conversations', rows: [
          {type: 'toggle', key: 'voice_sounds', label: 'Sounds', desc: 'A soft tone when Gink starts listening, and another when it has heard you.'},
          {type: 'toggle', key: 'voice_captions', label: 'Show the words', desc: 'What you said and what Gink says, on the screen while you talk.'},
          {type: 'toggle', key: 'live_keep_watching', label: 'Keep watching in Live', desc: 'When you share your screen or camera in Live, Gink looks again whenever it changes and speaks up when there\u2019s something worth saying. Off: it looks when you ask.'}]},
        {title: 'Hey Gink', rows: [
          {type: 'toggle', key: 'wake_enabled', label: 'Listen for \u201cHey Gink\u201d', disabled: info.wake_supported === false,
           desc: (info.wake_web
                  ? 'Say \u201cHey Gink\u201d to ask something hands-free while this tab is open. In the browser, listening uses the browser\u2019s speech service: Chrome sends what it hears to Google, Safari to Apple. The Gink apps listen entirely on your device instead.'
                  : info.wake_android
                  ? 'Say \u201cHey Gink\u201d to ask something hands-free. Gink uses your phone\u2019s speech recognizer, which works on the phone when it has the offline language pack; otherwise it uses the phone\u2019s online speech service.'
                  : 'Say \u201cHey Gink\u201d to ask something hands-free. Listening for it happens entirely on this device \u2014 nothing is sent anywhere until you say it.') +
                 (info.wake_supported === false ? ' (Not available on this device yet.)' : '')},
          {type: 'info', label: 'Status', value: info.wake_status || 'Off'},
          {type: 'toggle', key: 'wake_short', label: 'Also wake on just \u201cGink\u201d', desc: 'Say \u201cGink\u201d (or \u201cJink\u201d) without \u201cHey\u201d. On a computer, say it, pause a moment, then ask. Turn it off if Gink wakes up when nobody called it.'},
          {type: 'toggle', key: 'wake_followup', label: 'Keep listening for a follow-up', desc: 'After answering, Gink listens a few more seconds so you can carry on without saying \u201cHey Gink\u201d again.'},
          info.wake_android
            ? {apps: true, type: 'toggle', key: 'wake_background', label: 'Keep listening in the background',
               desc: 'Hear \u201cHey Gink\u201d even when Gink isn\u2019t on screen. Android shows a notification and its microphone indicator while it listens, and it uses more battery. Gink answers out loud; open it to see the chat.'}
            : {apps: true, type: 'toggle', key: 'wake_front', label: 'Bring Gink to the front', desc: 'Show the Gink window when you wake it.'}]},
        {title: 'Privacy', rows: [{type: 'note', text: 'To understand you, your speech is sent to Google\u2019s speech service and turned into text. Voice conversations are saved like any chat, and you can delete them at any time.'}]}]},
      {id: 'keyboard', group: 'Settings', title: 'Keyboard', sections: [
        {title: 'Typing', rows: [
          {type: 'seg', key: 'send_key', label: 'Send messages with', desc: KB_SEND_DESC(v.send_key),
           options: [['enter', 'Enter'], ['mod', MODKEY + ' + Enter']]},
          {type: 'toggle', key: 'single_keys', label: 'Single-key shortcuts', desc: 'Use / to jump to the message box, and Space to mute during voice conversations. Turn off if they get in your way.'}]},
        {title: 'Shortcuts', rows: SHORTCUTS().map(function (sc) { return {type: 'html', label: sc[0], html: sc[1].map(function (key) { return '<kbd class="kbd">' + esc(key) + '</kbd>'; }).join('<span class="kplus">+</span>')}; })}]},
      {id: 'account', group: 'Settings', title: 'Account', sections: [
        {title: 'Profile', rows: [
          {type: 'photo', label: 'Profile photo', desc: 'PNG, JPEG or WebP, up to 10 MB.'},
          {type: 'text', key: 'full_name', label: 'Full name', placeholder: 'Your full name'},
          {type: 'text', key: 'nickname', label: 'What should Gink call you?', placeholder: 'e.g. Ibrahim'},
          {type: 'select', key: 'work', label: 'What best describes your work?', desc: 'Gink uses this to pick examples that fit you.',
           options: (info.work_options || ['']).map(function (w) { return [w, w || 'Select']; })}]},
        {title: 'Account', rows: [
          {type: 'info', label: 'Email', value: info.email || ''},
          {type: 'html', label: 'Plan', html: pro ? '<span class="badge pro">Gink Pro</span>' : '<span class="badge">Free</span>'},
          info.account && info.account.created ? {type: 'info', label: 'Member since', value: new Date(info.account.created * 1000).toLocaleDateString([], {day: 'numeric', month: 'long', year: 'numeric'})} : null,
          info.account && (info.account.methods || []).length ? {type: 'info', label: 'Sign-in methods', value: info.account.methods.join(', '),
            desc: 'The ways you can sign in to this account. Add a passkey or a phone number below.'} : null,
          {type: 'button', label: 'Log out', desc: 'Sign out of Gink on this device.', action: 'logout', text: 'Log out'}]},
        {title: 'Phone number', rows: phoneRows(info.phone || {})},
        {title: 'Passkeys', rows: [
          {type: 'note', text: 'Sign in with your fingerprint, face or device PIN instead of a password. Passkeys only work on the real Gink site, so they can\u2019t be phished.'},
          {type: 'list', items: (L.passkeys || []).map(function (k) {
            return {t: k.name || 'Passkey', m: 'Added ' + new Date(k.created * 1000).toLocaleDateString() + (k.last_used ? ' \u00b7 last used ' + new Date(k.last_used * 1000).toLocaleDateString() : ''),
                    button: {text: 'Remove', action: 'passkey_remove', value: k.id}}; }),
           empty: 'No passkeys yet.'},
          info.web ? {type: 'button', label: 'Add a passkey', desc: 'Your browser or phone will ask for your fingerprint, face or PIN.', action: 'passkey_add', text: 'Add', style: 'plain'}
                   : {type: 'note', text: 'Add passkeys in Gink on the web (sign in at your Gink server\u2019s /app in a browser). Passkeys work in browsers; the apps keep their usual sign-in.'}]},
        {title: 'Two-step verification', rows: twofaRows(info.twofa || {})},
        {title: 'Your websites', rows: [
          {type: 'list', items: (L.sites || []).map(function (w) {
            return {t: w.title, m: w.url + ' \u00b7 ' + (w.views || 0) + (w.views === 1 ? ' view' : ' views'),
                    button: {text: 'Delete', action: 'delete_site', value: w.id}}; }),
           empty: 'No websites yet. Ask Gink: \u201cmake me a website for my business\u201d.'}]},
        {title: 'Signed-in devices', rows: [
          {type: 'list', items: (L.sessions || []).map(function (d) {
            return {t: d.device, m: d.when, button: d.current ? null : {text: 'Log out', action: 'revoke_session', value: d.id}}; }),
           empty: info.sessions_error || 'Loading your devices\u2026'}].concat(
          (L.sessions || []).length > 1 ? [{type: 'button', label: 'Log out of all other devices', desc: 'If you lost a phone or used a shared computer, this signs you out everywhere except here.',
                                            action: 'sign_out_others', text: 'Log out others', style: 'danger-ghost'}] : [])},
        {title: 'Security history', rows: [
          {type: 'list', items: (L.security || []).map(function (e) {
            return {t: e.text, m: new Date(e.ts * 1000).toLocaleString() + (e.device ? ' \u00b7 ' + e.device : '')}; }),
           empty: 'Sign-ins and security changes will appear here.'}]},
        {title: 'Delete account', rows: [
          {type: 'button', label: 'Delete your account', desc: 'Permanently deletes your account and everything synced to it. Payment records are kept for accounting, without your name or email. This can\u2019t be undone.', action: 'delete_account', text: 'Delete account', style: 'danger-ghost'}]}]},
      {id: 'family', group: 'Settings', title: 'Parental controls', sections: familySections(info.family, info.family_error)},
      {id: 'workspace', group: 'Settings', title: 'Workspace', sections: workspaceSections(info.org, info.org_error)},
      {id: 'schedules', group: 'Settings', title: 'Scheduled tasks', sections: scheduleSections(info.tasks, info.tasks_error, info.schedules, info.tasks_limits)},
      {id: 'privacy', group: 'Settings', title: 'Privacy', sections: [
        {title: info.web ? 'Lock Gink in this browser' : 'Lock Gink', rows: info.web ? [
          {type: 'toggle', key: 'app_lock', label: 'Lock with a passkey', desc: 'Gink covers itself when it opens and after you\u2019ve been away, until you unlock with Face ID, Touch ID, Windows Hello or your phone \u2014 a passkey (Account > Passkeys). Gink Genie and the developer console in this browser lock too.'},
          {type: 'select', key: 'app_lock_after', label: 'Lock again', options: LOCK_AFTER}]
          : info.lock_kind ? [
          {type: 'toggle', key: 'app_lock', label: 'Require ' + info.lock_kind + ' to open Gink', desc: 'Gink locks when it opens and after you\u2019ve been away. Your device checks it\u2019s you and tells Gink only yes or no \u2014 Gink never sees your face or fingerprint.'},
          {type: 'select', key: 'app_lock_after', label: 'Lock again', options: LOCK_AFTER}]
          : [{type: 'note', text: 'Set up Face ID, Touch ID, Windows Hello, or a screen lock (face, fingerprint or PIN) on this device, and Gink can lock with it.'}]},
        {title: 'People', rows: info.care ? [{type: 'note', text: 'Off in healthcare workspaces: patients\u2019 faces must never be grouped or kept.'}] : [
          {type: 'toggle', key: 'people_on', label: 'Find people in your photos', desc: 'Like Photos on iPhone: the faces in photos you share with Gink are grouped on this device, by themselves. Ask \u201cshow me photos of Awa\u201d or \u201cshow my people\u201d and People opens. Faces never leave this device \u2014 not to Gink\u2019s server, the AI or your other devices.'},
          {type: 'button', label: 'People', desc: 'See the people in your photos and name them.', action: 'people_open', text: 'Open People', icon: 'open'},
          {type: 'button', label: 'Delete People data', desc: 'Every face group, name and photo People kept on this device.', action: 'people_delete', text: 'Delete', style: 'danger-ghost'}]},
        {title: 'Your data', rows: [
          {type: 'toggle', key: 'use_memory', label: 'Use memories in answers', desc: 'When off, Gink ignores what you asked it to remember (they stay saved \u2014 manage them under Memory).'},
          {type: 'toggle', key: 'location_metadata', label: 'Location metadata', desc: 'Allow Gink to use coarse location metadata (city/region) to improve product experiences. When off, Gink only knows your clock\u2019s time difference from UTC, so times stay right.',
           learn: info.location_help_url || GINK_SITE + 'privacy.html#location-metadata'},
          {type: 'toggle', key: 'send_errors', label: 'Send error reports', desc: 'When something breaks, Gink tells its team what went wrong and where in Gink\u2019s code \u2014 never your chats, files or what you typed. It helps fix problems faster.'},
          {type: 'button', label: 'Export my data', desc: 'Save your chats, Workspace, memories and settings as a file.', action: 'export', text: 'Export'},
          {type: 'button', label: 'Download everything on the server', desc: 'Your Gink Genie projects, websites, agent runs, scheduled tasks and account records, as a ZIP. Passwords and keys are never included.', action: 'export_server', text: 'Download'},
          {type: 'select', key: 'auto_delete', label: 'Delete chats automatically', desc: 'Chats you haven\u2019t touched for this long are deleted on all your devices. Pinned chats are kept.',
           options: [['never', 'Never'], ['30', 'After 30 days'], ['90', 'After 90 days'], ['365', 'After a year']]},
          {type: 'button', label: 'Delete all chats', desc: 'Removes every conversation from this device and your other devices.', action: 'delete_chats', text: 'Delete all', style: 'danger-ghost'}]},
        {title: 'Help improve Gink', rows: trainingRows(info.training)},
        {title: 'Archived chats', rows: [
          {type: 'list', items: (L.archived || []).map(function (c) {
            return {t: c.title || 'Untitled chat', m: '', button: {text: 'Unarchive', action: 'unarchive_chat', value: c.id, style: 'plain'}}; }),
           empty: 'No archived chats. Archive one from its \u22ef menu in the sidebar.'},
          {type: 'button', label: 'Archive all chats', desc: 'Moves every chat out of Recents. Nothing is deleted.', action: 'archive_all', text: 'Archive all'}]},
        {title: 'Shared links', rows: [
          {type: 'list', items: (L.shared || []).map(function (x) {
            return {t: x.title, m: x.url + ' \u00b7 ' + (x.views || 0) + (x.views === 1 ? ' view' : ' views'),
                    button: {text: 'Delete link', action: 'delete_shared', value: x.id, icon: 'trash', style: 'danger'}}; }),
           empty: 'No shared links. Share a chat from its \u22ef menu in the sidebar.'}].concat(
          (L.shared || []).length > 1 ? [{type: 'button', label: 'Delete all shared links', desc: 'Every link stops working. Your chats stay.', action: 'delete_all_shared', text: 'Delete all', style: 'danger-ghost'}] : [])},
        {title: 'Your chats and AI training', rows: [
          {type: 'note', text: 'Gink never uses your chats, files or voice to train AI models, and doesn\u2019t use tracking or advertising cookies.'}]},
        {title: 'Lockdown mode', rows: [
          {type: 'note', text: 'Protects you from hidden instructions in web pages and emails (prompt injection) by turning off everything that brings outside content into Gink: web search, connected apps, and images from web addresses. Your server enforces it on every device.'},
          info.lockdown_on === undefined ? {type: 'note', text: 'Sign in to use Lockdown mode.'} :
          {type: 'button', label: info.lockdown_on ? 'Lockdown mode is on' : 'Lockdown mode is off', desc: info.lockdown_on ? 'Web search and connected apps are off.' : 'Turn it on if you handle sensitive information.',
           action: info.lockdown_on ? 'lockdown_off' : 'lockdown_on', text: info.lockdown_on ? 'Turn off' : 'Turn on', style: info.lockdown_on ? '' : 'danger-ghost'}]},
        {title: 'Privacy choices', rows: POLICIES().map(function (p) {
          return {type: 'button', label: p.label, action: 'open_url', value: p.url, text: 'Open', icon: 'open'}; })}]},
      {id: 'billing', group: 'Settings', title: 'Billing', sections: [
        {title: 'Plan', rows: [
          {type: 'html', label: pro ? 'Gink Pro' : 'Free plan', desc: pro ? ('Active until ' + (info.pro_until_text || '')) : 'Upgrade for more messages, photo and file analysis, and premium voices.',
           html: '<button class="s-btn primary" data-act="upgrade">' + (pro ? 'Add more time' : 'Upgrade') + '</button>'}]},
        {title: 'What Gink Pro adds', rows: [
          {type: 'note', text: 'More messages every day, looking at photos and videos, the live camera and your screen, premium voices, Claude models, 25 scheduled tasks (hourly ones too) and more images.'},
          {type: 'button', label: 'Plans and prices', desc: 'In your country\u2019s currency, with Wave, Orange Money, M-Pesa, cards and more.', action: 'open_url', value: GINK_SITE + 'pricing.html', text: 'Open plans and prices', icon: 'open'}]},
        {title: 'Payment history', rows: [{type: 'list', items: (L.payments || []).map(function (p) {
            return {t: (p.plan_label || p.plan) + ' \u00b7 ' + p.method_label, m: p.display + ' \u00b7 ' + p.date + ' \u00b7 ' + p.status_label,
                    button: p.status === 'success' ? {text: 'Download receipt', action: 'receipt', value: p.reference, icon: 'download', style: 'plain'} : null}; }),
          empty: L.payments_error || 'No payments yet.'}]}]},
      {id: 'usage', group: 'Settings', title: 'Usage', sections: [
        {title: 'Today', rows: info.usage ? [
          {type: 'meter', label: info.usage.used + ' of ' + info.usage.limit + ' messages used', used: info.usage.used, limit: info.usage.limit,
           desc: 'Resets ' + (info.usage.resets_text || 'at midnight (UTC)') + '. One request counts once, even when Gink needs several steps.'},
          info.usage.images_limit ? {type: 'meter', label: (info.usage.images_used || 0) + ' of ' + info.usage.images_limit + ' images made', used: info.usage.images_used || 0,
           limit: info.usage.images_limit, desc: 'Images Gink made for you today.'} : null,
          pro ? null : {type: 'html', label: 'Need more?', desc: 'Gink Pro raises your daily limit.', html: '<button class="s-btn primary" data-act="upgrade">Upgrade</button>'}].filter(Boolean)
          : [{type: 'note', text: info.usage_error || 'Usage is shown when you\u2019re connected to your Gink server.'}]},
        {title: 'The last 30 days', rows: info.usage_days ? [{type: 'bars', days: info.usage_days}]
          : [{type: 'note', text: info.usage_days_error || (info.usage ? 'Loading\u2026' : 'Shown when you\u2019re signed in.')}]},
        {title: 'What counts', rows: [
          {type: 'note', text: 'A message is one question and its answer, however many steps Gink takes. In a voice conversation, each thing you say counts. Scheduled tasks count when they run. Limits reset every day at midnight (UTC).'}]}]},
      {id: 'capabilities', group: 'Settings', title: 'Capabilities', sections: [
        {title: 'AI', rows: [
          {type: 'select', key: 'model', label: 'Model', desc: 'Faster models answer quicker; deeper ones reason more.', options: (info.models || []).map(function (m) { return [m.id, m.name + (m.tier ? ' \u2014 ' + m.tier : '')]; })},
          {type: 'toggle', key: 'web_search', label: 'Search the web', desc: 'Let Gink look things up online for current facts.'},
          {type: 'toggle', key: 'agent_confirm', label: 'Ask before sensitive actions', desc: 'Gink asks before it sends a message, makes a call, deletes something, or locks or sleeps your computer as part of a longer task.'},
          {type: 'select', key: 'effort', label: 'Effort', desc: 'How hard Gink thinks before answering. More effort is slower and better for hard problems.',
           options: [['low', 'Light'], ['medium', 'Standard'], ['high', 'Extended'], ['max', 'Max']]},
          {type: 'toggle', key: 'video_suggestions', label: 'Suggest videos', desc: 'Add YouTube guides to how-to answers.'}]},
        {title: 'In answers', rows: [
          {type: 'toggle', key: 'read_links', label: 'Open links in my messages', desc: 'Gink reads the pages, PDFs and posts you link to before answering.'},
          {type: 'toggle', key: 'watch_videos', label: 'Watch videos from links', desc: 'When a link leads to a video, Gink watches it from start to end and listens to what\u2019s said \u2014 YouTube videos whole.'},
          {type: 'toggle', key: 'research', label: 'Research beyond the web', desc: 'When a question needs them, Gink also looks in scholarly papers, books, code history, open data and public figures\u2019 profiles \u2014 each with its source and licence.'},
          {type: 'toggle', key: 'maps', label: 'Maps', desc: 'Show a real map with answers about places.'},
          {type: 'toggle', key: 'artifacts', label: 'Artifacts', desc: 'Pages, apps, charts, tables, slides and documents Gink makes open beside the chat, ready to use.'},
          {type: 'toggle', key: 'run_code', label: 'Run code', desc: 'Python and JavaScript in answers get a Run button; the code runs in a sealed space on this device.'}]}]},
      {id: 'memory', group: 'Settings', title: 'Memory', sections: [
        {title: 'Instructions for Gink', rows: [
          {type: 'textarea', key: 'instructions', label: 'Gink will keep these in mind in every chat, on all your devices.',
           placeholder: 'e.g. Keep answers short. When I learn something new, analogies help me. I study medicine.',
           action: 'save_instructions', text: 'Save'}]},
        {title: 'What Gink remembers', rows: [
          {type: 'button', label: 'Gink\u2019s memory', desc: 'View, add to, edit, or delete what\u2019s in memory.' + (L.memories ? ' ' + memCountText((L.memories || []).length) : ''),
           action: 'memory_view', text: 'View', icon: 'eye'},
          {type: 'toggle', key: 'memory_suggest', label: 'Generate memory from chats', desc: 'Allow Gink to generate memories from chats. When you mention something lasting about yourself (\u201cI live in\u2026\u201d, \u201cI\u2019m vegetarian\u201d), Gink remembers it by itself and tells you, with Undo. Never in temporary chats or a healthcare workspace.',
           learn: MEM_HELP('generate')},
          info.care ? {type: 'note', text: 'Sensitive topics are never kept in a healthcare workspace.'} :
          info.teen ? {type: 'note', text: 'Sensitive topics (like health or religion) aren\u2019t kept in memory for accounts under 18.'} :
          {type: 'toggle', key: 'memory_sensitive', label: 'Include sensitive topics in memory', desc: 'Allow Gink to save details about sensitive topics, like health conditions or religious beliefs, to memory. Off unless you turn it on. Gink still never keeps passwords, card numbers or anything about self-harm by itself.',
           learn: MEM_HELP('sensitive')},
          {type: 'button', label: 'Import memory from other AI providers', desc: 'Bring relevant context and data from another AI provider to Gink. We\u2019ll provide a prompt you can use to fetch the memory from your other account.',
           learn: MEM_HELP('import'), action: S.memImport ? 'memory_import_close' : 'memory_import_open', text: S.memImport ? 'Cancel the import' : 'Start import', icon: S.memImport ? 'close' : 'link'}]},
        {title: 'Chat memory', rows: [
          {type: 'toggle', key: 'chat_memory', label: 'Keep a memory for each chat', desc: 'In a long chat, Gink keeps what it\u2019s about, what was decided and what\u2019s still to do, and uses it in that chat only. See or forget it from the chat\u2019s \u22ef menu in the sidebar.'}]}].concat(
        S.memImport ? [{title: 'Import memory from another AI', rows: [
          {type: 'prompt', label: '1. Copy this prompt into a chat with your other AI assistant', text: MEM_IMPORT_PROMPT, action: 'memory_import_copy', button: 'Copy prompt'},
          {type: 'textarea', key: 'memory_import_text', label: '2. Paste its whole answer here. Gink adds each lasting fact to your memory and skips anything it already knows' +
             (v.memory_sensitive && !info.teen && !info.care ? '.' : ', and sensitive topics (they\u2019re off).'),
           placeholder: '- I live in \u2026\n- I prefer short answers', action: 'memory_import', text: 'Add to memory'}]}] : [])},
      {id: 'personalization', group: 'Settings', title: 'Personalization', sections: [
        {title: 'About you', rows: [
          {type: 'textarea', key: 'about_me', label: 'Anything else Gink should know about you? Your interests, what you\u2019re working on, how you like to learn. Gink keeps it in mind in every chat, on all your devices.',
           placeholder: 'e.g. I\u2019m learning French. I run a small bakery in Kumasi. Football examples help me.', action: 'save_about_me', text: 'Save'}]},
        {title: 'Style and tone', rows: [
          {type: 'note', text: 'Choose how Gink writes to you. This doesn\u2019t change what Gink can do.'},
          {type: 'select', key: 'style_base', label: 'Base style and tone', options: [['default', 'Default'], ['professional', 'Professional'], ['friendly', 'Friendly'], ['concise', 'Concise'], ['candid', 'Candid'], ['playful', 'Playful']]},
          {type: 'select', key: 'style_warmth', label: 'Warmth', options: [['less', 'Less'], ['default', 'Default'], ['more', 'More']]},
          {type: 'select', key: 'style_enthusiasm', label: 'Enthusiasm', options: [['less', 'Less'], ['default', 'Default'], ['more', 'More']]},
          {type: 'select', key: 'style_emoji', label: 'Emoji', options: [['less', 'Less'], ['default', 'Default'], ['more', 'More']]},
          {type: 'select', key: 'style_headers', label: 'Headers and lists', options: [['less', 'Less'], ['default', 'Default'], ['more', 'More']]}]},
        {title: 'Units and formats', rows: [
          {type: 'seg', key: 'units', label: 'Units', desc: 'Kilometres and kilograms, or miles and pounds. Automatic: whatever fits the question.', options: [['auto', 'Automatic'], ['metric', 'Metric'], ['imperial', 'Imperial']]},
          {type: 'seg', key: 'temp_unit', label: 'Temperature', options: [['auto', 'Automatic'], ['c', '\u00b0C'], ['f', '\u00b0F']]},
          {type: 'seg', key: 'time_format', label: 'Time', desc: 'How Gink writes times: 18:30, or 6:30 PM.', options: [['auto', 'Automatic'], ['24', '24-hour'], ['12', '12-hour']]}]},
        {title: 'Prompt library', rows: [
          {type: 'note', text: 'Type / at the start of a message to pick a prompt. Gink includes some; add your own here.'},
          {type: 'input', key: 'new_prompt', label: 'New prompt', placeholder: 'e.g. Reply to this customer politely and briefly:', action: 'add_prompt', text: 'Add'},
          {type: 'list', items: (L.prompts || []).map(function (x) {
            return {t: x.text.split('\n')[0].slice(0, 80), m: x.text.length > 80 ? x.text.length + ' characters' : '',
                    button: {text: 'Delete prompt', action: 'delete_prompt', value: x.id, icon: 'trash', style: 'danger'}}; }),
           empty: 'No prompts of your own yet.'}]}]},
      {id: 'storage', group: 'Settings', title: 'Storage', sections: info.web ? [
        {title: 'This browser', rows: [
          {type: 'meter', label: (info.browser_storage ? info.browser_storage.used : '\u2026') + ' used by Gink in this browser', used: info.browser_storage ? info.browser_storage.pct : 0, limit: 100,
           desc: info.browser_storage ? info.browser_storage.quota + ' this browser lets Gink keep' : 'Checking\u2026'},
          {type: 'info', label: 'Chats kept here', value: String(info.chat_count || 0)},
          {type: 'info', label: 'Memories kept here', value: String((L.memories || []).length)},
          {type: 'note', text: 'Gink on the web keeps your chats in this browser and syncs them to your account. To free space, archive or delete chats in Settings > Privacy, or let Gink delete old ones by itself there.'}]}] : [
        {title: 'Storage', rows: [
          {type: 'meter', label: (info.storage ? info.storage.total : '\u2026') + ' used by Gink on this device', used: info.storage ? info.storage.pct : 0, limit: 100,
           desc: info.storage ? info.storage.free + ' free on this device' : ''}]},
        {title: 'Manage storage', rows: info.storage ? [
          {type: 'info', label: 'Chats', value: info.storage.parts.chats + (info.chat_count ? ' \u00b7 ' + info.chat_count + ' chats' : '')},
          {type: 'button', label: 'Images', desc: info.storage.parts.images + ' \u00b7 ' + info.storage.counts.images + ' images Gink made', action: 'free_storage', value: 'images', text: 'Delete', style: 'danger-ghost'},
          {type: 'button', label: 'Files', desc: info.storage.parts.files + ' \u00b7 ' + info.storage.counts.files + ' files Gink made (PDF, Word, Excel\u2026)', action: 'free_storage', value: 'files', text: 'Delete', style: 'danger-ghost'},
          {type: 'button', label: 'Offline AI model', desc: info.storage.parts.offline_ai + ' \u00b7 downloads again if you use offline mode', action: 'free_storage', value: 'offline_ai', text: 'Remove', style: 'danger-ghost'},
          {type: 'button', label: '\u201cHey Gink\u201d speech model', desc: info.storage.parts.wake_model + ' \u00b7 downloads again when \u201cHey Gink\u201d is on', action: 'free_storage', value: 'wake_model', text: 'Remove', style: 'danger-ghost'},
          {type: 'button', label: 'Song recognition data', desc: info.storage.parts.songs, action: 'free_storage', value: 'songs', text: 'Remove', style: 'danger-ghost'}] : []},
        {title: 'Where it is', rows: [
          {type: 'info', label: 'Gink\u2019s folder', value: info.data_dir || '', desc: 'Chats, memories, images and files Gink keeps on this device.'}]}]},
      {id: 'connected', group: 'Settings', title: 'Connected apps', sections: [
        {title: 'Connected apps', rows: [
          {type: 'note', text: 'Let Gink use your Google apps to answer and help. Each one is connected separately; Gink asks before it adds an event or writes or sends an email, and never keeps what it reads.'},
          {type: 'list', items: (L.connected || []).map(function (a) {
            return {t: a.label + (a.connected ? ' \u00b7 connected' : ''), m: a.can,
                    button: a.connected ? {text: 'Disconnect', action: 'disconnect_app', value: a.id}
                                        : {text: 'Connect', action: 'connect_app', value: a.id, style: 'plain'}}; }),
           empty: info.connected_error || 'Loading\u2026'}].concat(
          (L.connected || []).filter(function (a) { return a.connected; }).length > 1
            ? [{type: 'button', label: 'Disconnect all', desc: 'Gink can no longer use any of them.', action: 'disconnect_all', text: 'Disconnect all', style: 'danger-ghost'}] : [])},
        {title: 'Your Google Account', rows: [
          {type: 'button', label: 'Manage Gink\u2019s access in your Google Account', desc: 'See or remove what Gink can use, on Google\u2019s side too.', action: 'open_url',
           value: 'https://myaccount.google.com/connections', text: 'Open your Google Account', icon: 'open'}]}]},
      {id: 'location', group: 'Settings', title: 'Location', sections: [
        {title: 'Your location', rows: [
          {type: 'info', label: 'Your area', value: info.location_text || ''},
          {type: 'input', key: 'city', label: 'City', desc: 'Used for weather, air quality, sunrise and sunset, prayer times and your briefing. Leave empty to use an approximate location from your connection.',
           placeholder: LOCAL_CITY ? 'e.g. ' + LOCAL_CITY : 'Your city', action: 'save_city', text: 'Save'},
          {type: 'button', label: 'Use my approximate location', desc: 'Estimate your city from your internet connection.', action: 'detect_location', text: 'Detect'},
          {type: 'toggle', key: 'use_location', label: 'Use location in answers', desc: 'When off, Gink doesn\u2019t use your city or estimate where you are \u2014 it asks when it needs a place.'}]},
        {title: 'Saved places', rows: [
          {type: 'note', text: 'Places you often mean. Gink uses them for directions and travel times, and when you say \u201cat home\u201d or \u201cnear work\u201d. They follow your account.'},
          {type: 'text', key: 'home_place', label: 'Home', placeholder: LOCAL_CITY ? 'e.g. a street or area in ' + LOCAL_CITY : 'A street or area'},
          {type: 'text', key: 'work_place', label: 'Work or school', placeholder: 'e.g. your office, school or campus'}]},
        {title: 'Time zone', rows: [
          {type: 'info', label: 'Time zone', value: TZ_TEXT(), desc: 'From this device. Gink uses it for times, reminders, your briefing and scheduled tasks.'}]},
        {title: 'About this location', rows: [
          {type: 'note', text: 'Your general area is estimated from your IP address. An IP address is assigned to your device by your internet provider, and it\u2019s needed to connect to websites and online services. Gink doesn\u2019t keep a history of your location.'}]}]},
      {id: 'briefing', group: 'Settings', title: 'Morning briefing', sections: [
        {title: 'Daily briefing', rows: [
          {type: 'toggle', key: 'briefing_enabled', label: 'Brief me every morning', desc: 'In its own chat at your briefing time.'},
          {type: 'input', key: 'briefing_time', label: 'Time', desc: '24-hour time, e.g. 07:30.', placeholder: '07:30', action: 'save_briefing_time', text: 'Save', narrow: true},
          {type: 'seg', key: 'briefing_days', label: 'Days', options: [['every', 'Every day'], ['weekdays', 'Weekdays'], ['weekends', 'Weekends']]},
          {type: 'toggle', key: 'briefing_speak', label: 'Read it aloud'},
          {type: 'button', label: 'Try it now', action: 'brief_now', text: 'Brief me'},
          info.web ? {type: 'note', text: 'On the web, your briefing comes while Gink is open in a tab \u2014 at your briefing time, or the first time you open Gink that morning (until noon). These choices follow your account to the Gink apps too.'} : null].filter(Boolean)},
        {title: 'What\u2019s in it', rows: [
          {type: 'toggle', key: 'briefing_weather', label: 'Weather', desc: 'Where you are (Settings > Location), with the chance of rain.'},
          {type: 'toggle', key: 'briefing_plans', label: 'Today\u2019s plans', desc: 'Alarms, reminders, events and tasks that are due or late.'},
          {type: 'toggle', key: 'briefing_news', label: 'A headline', desc: 'The day\u2019s top story.'},
          {type: 'toggle', key: 'briefing_projects', label: 'Pick up where you left off', desc: 'Add tasks in progress, recent conversations and files you were editing, with a nudge to continue or finish them. File names stay on this computer.'}]}]},
      {id: 'sync', group: 'Settings', title: 'Sync', sections: [
        {title: 'Your devices', rows: [
          {type: 'info', label: 'Status', value: info.sync_status || '\u2014', desc: 'Chats, Workspace and memories follow your account. Alarms stay on each device.'},
          {type: 'button', label: 'Sync now', action: 'sync_now', text: 'Sync now', icon: 'refresh'},
          {type: 'button', label: 'Sync everything again', desc: 'Download all your chats, memories and settings from your account again. Use it if something seems to be missing here.', action: 'sync_again', text: 'Sync again'},
          {type: 'button', label: 'Your signed-in devices', desc: 'See them, or sign one out.', action: 'open_panel', value: 'account', text: 'Show signed-in devices', icon: 'open'}]},
        {title: 'What syncs', rows: [
          {type: 'note', text: 'Following your account to every device: chats (with each chat\u2019s memory), Gink\u2019s memory, your instructions and personalization, your prompts, scheduled tasks and most settings. Staying on each device: alarms, \u201cHey Gink\u201d, text size and chat width, notification sounds, location access, People and the offline AI model.'}]}]},
      {id: 'advanced', group: 'More', title: 'Advanced', sections: [
        {title: 'Connection', rows: [
          {apps: true, type: 'input', key: 'server_url', label: 'Login server', desc: 'Only change this if you know your Gink server\u2019s address. Empty = default.', placeholder: info.default_server || '', action: 'save_server', text: 'Save & test'}]},
        {title: 'Startup', rows: [
          {type: 'toggle', key: 'launch_at_login', label: 'Open Gink when I log in', disabled: !info.launch_supported,
           desc: info.launch_supported ? 'Start Gink automatically on this computer.' : 'Available in the installed Mac app.'}]},
        {title: 'Updates', rows: info.web ? [{type: 'note', text: 'Gink on the web is always the newest version.'}] : [
          {type: 'button', label: 'Check for updates', desc: 'You have Gink ' + (info.version || '') + '.', action: 'check_updates', text: 'Check for updates', icon: 'refresh'}]},
        {title: 'Developers', rows: [
          {type: 'button', label: 'Developer platform', desc: 'API keys, docs, agents and the console, to build with Gink.', action: 'open_url',
           value: String(info.server || '').replace(/\/+$/, '') + '/developers', text: 'Open the developer platform', icon: 'open'}]},
        {title: 'Troubleshooting', rows: [
          {type: 'button', label: 'Copy diagnostic info', desc: 'Version, device, server, sync and time zone \u2014 no chats or personal details. Paste it when you contact support.', action: 'copy_diagnostics', text: 'Copy diagnostic info', icon: 'copy'},
          {type: 'button', label: 'Reset all settings', desc: 'Every setting goes back to how it started \u2014 on all your devices for the ones that follow your account. Your chats, memories, prompts and account stay.', action: 'reset_settings', text: 'Reset', style: 'danger-ghost'}]}]},
      {id: 'help', group: 'More', title: 'Help', sections: [
        {title: 'Learn', rows: [
          {type: 'button', label: 'How to use Gink', desc: 'Voice, chats, links and videos, the news, maps, code, scheduled tasks and more.', action: 'open_url', value: GINK_SITE + 'docs.html', text: 'Open how to use Gink', icon: 'open'},
          {type: 'button', label: 'What\u2019s new', desc: 'What changed in each version.', action: 'open_url', value: GINK_SITE + 'release-notes.html', text: 'Open what\u2019s new', icon: 'open'},
          {type: 'button', label: 'Keyboard shortcuts', action: 'open_panel', value: 'keyboard', text: 'Show keyboard shortcuts', icon: 'open'}]},
        {title: 'Things to try', rows: [{type: 'note', text: '\u201cWake me up at 6:30\u201d \u00b7 \u201cRemind me to call Mom at 5\u201d \u00b7 \u201cWhat\u2019s the weather tomorrow?\u201d \u00b7 \u201c100 dollars to CFA\u201d \u00b7 \u201cHow do I change a tyre?\u201d \u00b7 \u201cBrief me\u201d \u00b7 paste a screenshot and ask about it.'}]},
        {title: 'Gink\u2019s status', rows: [
          {type: 'info', label: 'Right now', value: info.status_text || 'Checking\u2026', desc: 'Whether everything on Gink\u2019s side is working.'}]},
        {title: 'Report a problem', rows: info.support_email ? [
          {type: 'textarea', key: 'problem', label: 'What happened, and what did you expect? Gink writes an email to support with this and its version \u2014 nothing else \u2014 for you to send.',
           placeholder: 'e.g. The map stays empty when I ask for caf\u00e9s in Nairobi.', action: 'report_problem', text: 'Write the email'}]
          : [{type: 'note', text: 'Support contact isn\u2019t set on your server yet (GINK_SUPPORT_EMAIL).'}]},
        {title: 'Contact', rows: info.support_email || info.help_url ? [
          info.help_url ? {type: 'button', label: 'Help centre', action: 'open_url', value: info.help_url, text: 'Open the help centre', icon: 'open'} : null,
          info.support_email ? {type: 'button', label: 'Email support', desc: info.support_email, action: 'open_url', value: 'mailto:' + info.support_email, text: 'Email'} : null].filter(Boolean)
          : [{type: 'note', text: 'Support contact isn\u2019t set on your server yet (GINK_SUPPORT_EMAIL).'}]}]},
      {id: 'about', group: 'More', title: 'About', sections: [
        {title: 'Gink Assistant', rows: [
          {type: 'info', label: 'Version', value: info.version || ''},
          {type: 'info', label: 'Build', value: info.build || '', desc: 'When this copy of Gink was last updated \u2014 handy for checking you\u2019re running the latest version.'},
          {type: 'info', label: 'Device', value: info.platform || PLATFORM_TEXT()},
          {type: 'info', label: 'Server', value: info.server || ''},
          {type: 'button', label: 'Copy version info', desc: 'For a bug report or support.', action: 'copy_diagnostics', text: 'Copy version info', icon: 'copy'},
          info.web ? null : {type: 'button', label: 'Check for updates', action: 'check_updates', text: 'Check for updates', icon: 'refresh'}].filter(Boolean)},
        {title: 'More about Gink', rows: [
          {type: 'button', label: 'What\u2019s new', action: 'open_url', value: GINK_SITE + 'release-notes.html', text: 'Open what\u2019s new', icon: 'open'},
          {type: 'button', label: 'Gink\u2019s website', action: 'open_url', value: GINK_SITE, text: 'Open Gink\u2019s website', icon: 'open'},
          {type: 'button', label: 'Terms of service', action: 'open_url', value: GINK_SITE + 'terms.html', text: 'Open the terms of service', icon: 'open'},
          {type: 'button', label: 'Privacy policy', action: 'open_url', value: GINK_SITE + 'privacy.html', text: 'Open the privacy policy', icon: 'open'},
          {type: 'button', label: 'Open-source licenses', desc: 'The projects Gink is built with, and their licenses.', action: 'licenses', text: 'Show open-source licenses', icon: 'eye'}]}]}
    ];
  }

  var MODKEY = /Mac|iPhone|iPad/.test(navigator.platform || '') ? '\u2318' : 'Ctrl';
  function KB_SEND_DESC(v) { return v === 'mod' ? 'Enter adds a new line; ' + MODKEY + ' + Enter sends.' : 'Shift + Enter adds a new line.'; }
  function SHORTCUTS() {
    return [['New chat', [MODKEY, 'Shift', 'O']], ['Search chats', [MODKEY, 'K']], ['Open Settings', [MODKEY, ',']],
            ['Show keyboard shortcuts', [MODKEY, '/']], ['Start a voice conversation', [MODKEY, 'Shift', 'V']],
            ['Copy the last reply', [MODKEY, 'Shift', 'C']], ['Copy the last code block', [MODKEY, 'Shift', ';']],
            ['Delete this chat', [MODKEY, 'Shift', '⌫']], ['Show or hide the sidebar', [MODKEY, '.']],
            ['Stop the answer', ['Esc']], ['Jump to the message box', ['/']],
            ['Mute during voice', ['Space']], ['End a voice conversation', ['Esc']]];
  }
  function esc(t) { var d = document.createElement('div'); d.textContent = t == null ? '' : String(t); return d.innerHTML; }
  // An icon button (0.1.167): the icon alone, with what it does as its tooltip and its name for screen readers
  // ("Open: Privacy policy"). style: danger, danger-ghost or primary.
  var ICON_WORDS = __ICON_WORDS__;
  function iconBtn(icon, action, value, words, style, about) {
    var say = words || ICON_WORDS[icon] || '', cls = /danger/.test(style || '') ? ' danger' : style === 'primary' ? ' primary' : '';
    return '<button type="button" class="s-icon' + cls + '" data-act="' + esc(action) + '"' + (value != null && value !== '' ? ' data-value="' + esc(value) + '"' : '') +
           ' title="' + esc(say) + '" aria-label="' + esc(say + (about ? ': ' + about : '')) + '">' + (SICON[icon] || '') + '</button>';
  }
  function memCountText(n) { return n === 1 ? '1 memory.' : n + ' memories.'; }
  function TZ_TEXT() {
    try {
      var tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '', off = -new Date().getTimezoneOffset();
      var sign = off >= 0 ? '+' : '\u2212', h = Math.floor(Math.abs(off) / 60), m = Math.abs(off) % 60;
      return (tz ? tz.replace(/_/g, ' ') + ' \u00b7 ' : '') + 'UTC' + (off ? sign + h + (m ? ':' + ('0' + m).slice(-2) : '') : '');
    } catch (e) { return 'Unknown'; }
  }
  function PLATFORM_TEXT() {
    var ua = navigator.userAgent || '', touch = (navigator.maxTouchPoints || 0) > 1;
    var os = /Android/.test(ua) ? 'Android' : /iPhone|iPod/.test(ua) ? 'iPhone' : /iPad/.test(ua) || (/Macintosh/.test(ua) && touch) ? 'iPad' :
             /Mac OS X|Macintosh/.test(ua) ? 'Mac' : /Windows/.test(ua) ? 'Windows' : /CrOS/.test(ua) ? 'ChromeOS' : /Linux/.test(ua) ? 'Linux' : 'This device';
    var br = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : '';
    return os + (S.info.web && br ? ' \u00b7 ' + br : '');
  }
  // two times side by side (quiet hours), saved as settings like any other row
  function timePair(a, b, va, vb, off) {
    return '<input type="time" class="s-input s-time" data-key="' + a + '" value="' + esc(va) + '" aria-label="From"' + (off ? ' disabled' : '') + '>' +
           '<span style="margin:0 8px;color:var(--text-muted)">to</span>' +
           '<input type="time" class="s-input s-time" data-key="' + b + '" value="' + esc(vb) + '" aria-label="To"' + (off ? ' disabled' : '') + '>';
  }
  // Settings > Usage: one bar a day for the last 30 days (messages), today's highlighted
  function barsHtml(days) {
    var max = 1, total = 0;
    days.forEach(function (d) { max = Math.max(max, d.messages || 0); total += d.messages || 0; });
    var first = days.length ? days[0].day : '', last = days.length ? days[days.length - 1].day : '';
    var fmt = function (day) { try { return new Date(day + 'T12:00:00Z').toLocaleDateString([], {day: 'numeric', month: 'short'}); } catch (e) { return day; } };
    var busiest = days.reduce(function (a, d) { return (d.messages || 0) > (a.messages || 0) ? d : a; }, {});
    return '<div class="s-row stack" data-search="usage last 30 days"><div class="lab"><b>' + total + (total === 1 ? ' message' : ' messages') + ' in the last 30 days</b>' +
      '<span>' + (busiest.messages ? 'Busiest day: ' + esc(fmt(busiest.day)) + ', with ' + busiest.messages + (busiest.messages === 1 ? ' message' : ' messages') : 'No messages yet') + '</span></div>' +
      '<div class="s-bars" role="img" aria-label="Messages per day, the last 30 days">' + days.map(function (d, i) {
        var n = d.messages || 0;
        return '<i class="' + (n ? '' : 'zero') + (i === days.length - 1 ? ' today' : '') + '" style="height:' + Math.max(4, Math.round(88 * n / max)) + 'px" title="' +
               esc(fmt(d.day)) + ': ' + n + (n === 1 ? ' message' : ' messages') + (d.images ? ', ' + d.images + (d.images === 1 ? ' image' : ' images') : '') + '"></i>'; }).join('') +
      '</div><div class="s-bars-axis"><span>' + esc(fmt(first)) + '</span><span>Today</span></div></div>';
  }

  // ---- how the chat looks and behaves (0.1.167): Settings > General, Voice and Capabilities, applied to the page.
  // The apps send them with setPagePrefs() (settings_controller.push_page_prefs), the web app from its own settings.
  var PAGE = {text_size: 'default', chat_width: 'default', follow_answer: true, code_wrap: false, spellcheck: true, run_code: true,
              notify_sound: false, quiet_on: false, quiet_from: '22:00', quiet_to: '07:00', voice_sounds: true, voice_captions: true,
              live_keep_watching: false, data_saver: 'auto'};
  // Data saver (0.1.173): the web app answers with its own (it also knows when the line is slow); the apps with this
  if (!window.ginkDataSaver) window.ginkDataSaver = function () {
    var p = PAGE.data_saver || 'auto';
    if (p === 'on') return true;
    if (p === 'off') return false;
    var c = navigator.connection || {};
    return !!c.saveData || /(^|-)2g$/.test(String(c.effectiveType || ''));
  };
  function setPagePrefs(p) {
    for (var k in (p || {})) if (Object.prototype.hasOwnProperty.call(PAGE, k) && p[k] !== undefined && p[k] !== null) PAGE[k] = p[k];
    var b = document.body; if (!b) return;
    ['small', 'large', 'larger'].forEach(function (x) { b.classList.toggle('ts-' + x, PAGE.text_size === x); });
    b.classList.toggle('wide-chat', PAGE.chat_width === 'wide');
    b.classList.toggle('code-wrap', !!PAGE.code_wrap);
    b.classList.toggle('no-run', PAGE.run_code === false);
    b.classList.toggle('no-captions', PAGE.voice_captions === false);
    var c = document.getElementById('cin'); if (c) c.spellcheck = PAGE.spellcheck !== false;
  }
  window.setPagePrefs = setPagePrefs;
  document.addEventListener('DOMContentLoaded', function () { setPagePrefs({}); });
  // quiet hours: from-to on this device's clock, across midnight too (22:00 to 07:00)
  function minutesOf(t) { var m = /^(\d{1,2}):(\d{2})/.exec(t || ''); return m ? (+m[1]) * 60 + (+m[2]) : -1; }
  function inQuiet(now) {
    if (!PAGE.quiet_on) return false;
    var a = minutesOf(PAGE.quiet_from), b = minutesOf(PAGE.quiet_to), n = now.getHours() * 60 + now.getMinutes();
    if (a < 0 || b < 0 || a === b) return false;
    return a < b ? (n >= a && n < b) : (n >= a || n < b);
  }
  window.ginkQuiet = function (now) { return inQuiet(now || new Date()); };
  // soft tones (Web Audio): a notification, Gink starting to listen, Gink having heard you
  var CHIME = {ctx: null};
  window.ginkChime = function (kind) {
    if (kind === 'notify' && (!PAGE.notify_sound || inQuiet(new Date()))) return;
    if ((kind === 'listen' || kind === 'heard') && PAGE.voice_sounds === false) return;
    try {
      var AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
      var ctx = CHIME.ctx || (CHIME.ctx = new AC()); if (ctx.state === 'suspended' && ctx.resume) ctx.resume();
      var notes = kind === 'listen' ? [660, 880] : kind === 'heard' ? [880, 660] : [784, 1047], t0 = ctx.currentTime + 0.01;
      notes.forEach(function (f, i) {
        var o = ctx.createOscillator(), g = ctx.createGain(), t = t0 + i * 0.11;
        o.type = 'sine'; o.frequency.value = f;
        g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.12, t + 0.015); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.22);
        o.connect(g); g.connect(ctx.destination); o.start(t); o.stop(t + 0.24);
      });
    } catch (e) { /* no sound here */ }
  };

  // ---- Gink's memory (0.1.167): view, add to, edit, or delete what Gink remembers -- the apps and the web app keep
  // the list (S.lists.memories: uid, text, created); this window asks them: memory_add, memory_edit, forget_memory,
  // forget_all (settings_controller.py / bridge.js).
  var MEM = {open: false, editing: '', q: '', draft: null};       // draft: the words being typed in an edit, kept across refreshes
  function memList() { return (S.lists.memories || []).slice().sort(function (a, b) { return (b.created || 0) - (a.created || 0); }); }
  function renderMemory() {
    if (!MEM.open) return;
    var all = memList(), q = MEM.q.trim().toLowerCase();
    var shown = q ? all.filter(function (m) { return String(m.text || '').toLowerCase().indexOf(q) >= 0; }) : all;
    document.getElementById('mem-count').textContent = all.length ? memCountText(all.length).replace(/\.$/, '') : '';
    document.getElementById('mem-forget-all').hidden = !all.length;
    document.getElementById('mem-note').textContent = S.values.use_memory === false ? 'Gink isn\u2019t using memories in answers (Settings > Privacy).' : '';
    var box = document.getElementById('mem-list');
    if (!all.length) { box.innerHTML = '<div class="s-empty">Nothing yet. Add something above, or say \u201cremember that my exams start on 12 November\u201d in a chat.</div>'; return; }
    if (!shown.length) { box.innerHTML = '<div class="s-empty">No memories match \u201c' + esc(MEM.q) + '\u201d.</div>'; return; }
    box.innerHTML = shown.map(function (m) {
      var when = m.created ? new Date(m.created * 1000).toLocaleDateString([], {day: 'numeric', month: 'short', year: 'numeric'}) : '';
      if (MEM.editing === m.uid) {
        return '<div class="mem-item editing" data-uid="' + esc(m.uid) + '"><textarea class="s-textarea" id="mem-edit-text" maxlength="300" aria-label="Edit this memory">' + esc(MEM.draft !== null ? MEM.draft : m.text) +
               '</textarea><div class="mem-acts"><button class="s-btn" data-mem="cancel">Cancel</button><button class="s-btn primary" data-mem="save" data-uid="' + esc(m.uid) + '">Save</button></div></div>';
      }
      return '<div class="mem-item" data-uid="' + esc(m.uid) + '"><div class="mt">' + esc(m.text) + (when ? '<small>Added ' + esc(when) + '</small>' : '') + '</div>' +
             iconBtn('edit', '', '', 'Edit', '', m.text).replace('data-act=""', 'data-mem="edit" data-uid="' + esc(m.uid) + '"') +
             iconBtn('trash', '', '', 'Forget', 'danger', m.text).replace('data-act=""', 'data-mem="forget" data-uid="' + esc(m.uid) + '"') + '</div>';
    }).join('');
    var ed = document.getElementById('mem-edit-text'); if (ed && document.activeElement !== ed) { ed.focus(); ed.setSelectionRange(ed.value.length, ed.value.length); }
  }
  function openMemory() {
    MEM.open = true; MEM.editing = ''; MEM.q = ''; MEM.draft = null;
    document.getElementById('mem-q').value = ''; document.getElementById('mem-add').hidden = true;
    document.getElementById('mem-back').classList.add('open'); renderMemory();
    ginkEmit('settings_action', {name: 'refresh', value: 'memory'});
    setTimeout(function () { document.getElementById('mem-add-open').focus(); }, 30);
  }
  window.openMemory = openMemory;
  function closeMemory() { MEM.open = false; MEM.editing = ''; MEM.draft = null; document.getElementById('mem-back').classList.remove('open'); }
  function memEditCancel() { MEM.editing = ''; MEM.draft = null; renderMemory(); }
  function memAddSave() {
    var t = document.getElementById('mem-new'), text = (t.value || '').trim();
    if (!text) { settingsToast('Write what Gink should remember first.', 'err'); t.focus(); return; }
    ginkEmit('settings_action', {name: 'memory_add', value: text.slice(0, 300)});
    t.value = ''; document.getElementById('mem-add').hidden = true;
  }
  document.addEventListener('DOMContentLoaded', function () {
    var back = document.getElementById('mem-back');
    document.getElementById('mem-close').addEventListener('click', closeMemory);
    back.addEventListener('click', function (e) { if (e.target === back) closeMemory(); });
    document.getElementById('mem-q').addEventListener('input', function () { MEM.q = this.value; renderMemory(); });
    document.getElementById('mem-add-open').addEventListener('click', function () {
      var a = document.getElementById('mem-add'); a.hidden = !a.hidden; if (!a.hidden) document.getElementById('mem-new').focus();
    });
    document.getElementById('mem-add-cancel').addEventListener('click', function () { document.getElementById('mem-add').hidden = true; });
    document.getElementById('mem-add-save').addEventListener('click', memAddSave);
    document.getElementById('mem-new').addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); memAddSave(); } });
    document.getElementById('mem-forget-all').addEventListener('click', function () {
      confirmDanger('Forget everything?', 'Gink will forget everything in its memory, on all your devices.', null, function () { ginkEmit('settings_action', {name: 'forget_all'}); }, 'Forget everything');
    });
    document.getElementById('mem-list').addEventListener('click', function (e) {
      var b = e.target.closest('[data-mem]'); if (!b) return;
      var what = b.getAttribute('data-mem'), uid = b.getAttribute('data-uid') || '';
      if (what === 'edit') { MEM.editing = uid; MEM.draft = null; renderMemory(); }
      else if (what === 'cancel') memEditCancel();
      else if (what === 'forget') { ginkEmit('settings_action', {name: 'forget_memory', value: uid}); S.lists.memories = memList().filter(function (m) { return m.uid !== uid; }); renderMemory(); }
      else if (what === 'save') {
        var text = (document.getElementById('mem-edit-text').value || '').trim();
        if (!text) { settingsToast('A memory can\u2019t be empty. Forget it instead.', 'err'); return; }
        ginkEmit('settings_action', {name: 'memory_edit', value: JSON.stringify({id: uid, text: text.slice(0, 300)})});
        S.lists.memories = memList().map(function (m) { return m.uid === uid ? Object.assign({}, m, {text: text}) : m; });
        MEM.editing = ''; MEM.draft = null; renderMemory();
      }
    });
    document.getElementById('mem-list').addEventListener('input', function (e) { if (e.target.id === 'mem-edit-text') MEM.draft = e.target.value; });
    document.getElementById('mem-list').addEventListener('keydown', function (e) {
      if (e.target.id === 'mem-edit-text' && e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); var s = document.querySelector('[data-mem="save"]'); if (s) s.click(); }
    });
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      if (document.getElementById('lic-back').classList.contains('open')) { e.stopPropagation(); closeLicenses(); }
      else if (MEM.open && !document.getElementById('modal-back').classList.contains('open')) {
        e.stopPropagation(); e.preventDefault();
        if (MEM.editing) memEditCancel(); else closeMemory();        // Esc while editing leaves the edit, not the list
      }
    }, true);
    document.getElementById('lic-close').addEventListener('click', closeLicenses);
    document.getElementById('lic-back').addEventListener('click', function (e) { if (e.target.id === 'lic-back') closeLicenses(); });
  });
  // ---- Settings > About > Open-source licenses
  var LICENSES = __LICENSES__;
  function openLicenses() {
    document.getElementById('lic-list').innerHTML = LICENSES.map(function (x) {
      return '<div><b>' + esc(x[0]) + '</b> \u00b7 ' + esc(x[2]) + '<span>' + esc(x[1]) + '</span></div>'; }).join('');
    document.getElementById('lic-back').classList.add('open');
  }
  function closeLicenses() { document.getElementById('lic-back').classList.remove('open'); }
  // ---- Settings > Advanced > Copy diagnostic info: no chats, no personal details
  function diagnosticText() {
    var i = S.info || {};
    return ['Gink ' + (i.version || '') + (i.build ? ' (' + i.build + ')' : ''), 'Device: ' + (i.platform || PLATFORM_TEXT()),
            'Server: ' + (i.server || ''), 'Sync: ' + (i.sync_status || '\u2014'), 'Time zone: ' + TZ_TEXT(),
            'Language: ' + (navigator.language || ''), 'Screen: ' + window.screen.width + '\u00d7' + window.screen.height].join('\n');
  }
  function copyText2(text, done) {
    var ok = function () { settingsToast(done); };
    try { if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(text).then(ok, fallback); return; } } catch (e) {}
    fallback();
    function fallback() {
      var t = document.createElement('textarea'); t.value = text; t.style.cssText = 'position:fixed;left:-9999px;top:0';
      document.body.appendChild(t); t.select(); var good = false; try { good = document.execCommand('copy'); } catch (e) {}
      t.remove(); if (good) ok(); else ginkEmit('settings_action', {name: 'copy_text', value: text});
    }
  }
  // Settings > Scheduled tasks > Edit: the task's words, how often and when -- in place
  var TSK_EDIT = '';
  function taskEditor(x) {
    var days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
    var opt = function (v, label, cur) { return '<option value="' + v + '"' + (String(cur) === String(v) ? ' selected' : '') + '>' + label + '</option>'; };
    return '<div class="tsk-edit" data-tsk-edit="' + esc(x.id) + '">' +
      '<textarea class="s-textarea" data-te="task" maxlength="4000" aria-label="Task">' + esc(x.prompt || x.task || x.title || '') + '</textarea>' +
      '<select class="s-input" data-te="every" style="width:auto" aria-label="How often">' + TSK_EVERY.map(function (e) { return opt(e[0], e[1], x.every); }).join('') + '</select>' +
      '<select class="s-input" data-te="day" style="width:auto" aria-label="Day of the week"' + (x.every === 'weekly' ? '' : ' hidden') + '>' +
        days.map(function (d, i) { return opt(i, d, x.day); }).join('') + '</select>' +
      '<input class="s-input" type="number" min="1" max="31" data-te="mday" value="' + esc(x.every === 'monthly' ? (x.day || 1) : 1) + '" style="width:72px" aria-label="Day of the month"' + (x.every === 'monthly' ? '' : ' hidden') + '>' +
      '<input class="s-input" type="date" data-te="date" value="' + esc(x.date || '') + '" style="width:auto" aria-label="Date"' + (x.every === 'once' ? '' : ' hidden') + '>' +
      '<input class="s-input" type="time" data-te="at" value="' + esc(x.at || '08:00') + '" style="width:auto" aria-label="Time">' +
      '<label style="font-size:13px"><input type="checkbox" data-te="email"' + (x.notify_email ? ' checked' : '') + '> Email me the result</label>' +
      '<span style="flex:1"></span><button class="s-btn" data-act="tsk_edit_cancel">Cancel</button>' +
      '<button class="s-btn primary" data-act="tsk_save" data-value="' + esc(x.id) + '">Save</button></div>';
  }
  // Settings > Parental controls (server: /family). Parents never see chats -- only these controls,
  // today's message count, and safety notices that name the kind of risk, never the words.
  var FAM_FEATURES = [['voice', 'Voice', 'Voice conversations, dictation and reading answers aloud'],
                      ['images', 'Making images', 'Media Studio and \u201ccreate an image of\u2026\u201d'],
                      ['web', 'Web search', 'Gink looking things up online'],
                      ['websites', 'Making websites', 'Gink\u2019s website builder'],
                      ['apps', 'Connected apps', 'Google Calendar, Gmail and Drive'],
                      ['genie', 'Gink Genie', 'The coding workspace']];
  var FAM_NOTICES = 'If Gink thinks a linked teen may be in serious danger \u2014 thinking about hurting themselves, someone threatening them or asking for photos or secrecy, or planning to hurt someone \u2014 the parent gets a short notice saying so. Never the teen\u2019s words. (Not when the danger could be at home.)';
  var FAM_NOTICES_TEEN = 'If Gink thinks you may be in serious danger \u2014 thinking about hurting yourself, someone threatening you or asking you for photos or secrecy, or planning to hurt someone \u2014 your parent gets a short notice saying so. Never your messages. (Not when the danger could be at home: then Gink helps you find support instead.)';
  function famSwitch(teen, key, on) {
    return '<label class="sw"><input type="checkbox" data-fam="' + key + '" data-teen="' + esc(teen) + '"' + (on ? ' checked' : '') + '><i></i></label>';
  }
  function famDate(ts) { return new Date(ts * 1000).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'}); }
  function familySections(f, err) {
    if (!f) return [{title: 'Parental controls', rows: [{type: 'list', items: [], empty: err || 'Loading\u2026'}]}];
    var out = [];
    if (f.birth_year_needed) {
      out.push({title: 'Your age', rows: [
        {type: 'note', text: 'Gink is for people 13 and older. Add the year you were born to use parental controls (it can\u2019t be changed later).'},
        {type: 'input', key: 'family_year', label: 'Year you were born', placeholder: 'e.g. 1990', narrow: true, action: 'family_birth_year', text: 'Save'}]});
      return out;
    }
    if (f.teen) {
      var p = f.parent;
      if (p && p.status === 'pending') {
        out.push({title: 'Invitation', rows: [
          {type: 'note', text: (p.name || p.label) + ' wants to link your account as your parent. If you accept, they can set quiet hours and a daily message limit, and turn off voice, images, web search, websites and connected apps. They never see your chats.'},
          {type: 'note', text: FAM_NOTICES_TEEN},
          {type: 'button', label: 'Accept', desc: 'You can unlink any time (your parent is told).', action: 'family_accept', text: 'Accept', style: 'primary'},
          {type: 'button', label: 'Decline', action: 'family_decline', text: 'Decline', style: 'danger-ghost'}]});
      } else if (p) {
        var c = f.my_controls || {}, off = FAM_FEATURES.filter(function (x) { return c[x[0]] === false; }).map(function (x) { return x[1]; });
        out.push({title: 'Linked to ' + (p.name || p.label), rows: [
          {type: 'info', label: 'Turned off', value: off.length ? off.join(', ') : 'Nothing'},
          {type: 'info', label: 'Quiet hours', value: c.quiet ? (c.quiet_from + ' \u2013 ' + c.quiet_to) : 'Off'},
          {type: 'info', label: 'Daily messages', value: c.daily_limit ? String(c.daily_limit) : 'No limit'},
          {type: 'note', text: 'Your parent never sees your chats. ' + FAM_NOTICES_TEEN},
          {type: 'list', items: (f.notices_about_me || []).map(function (n) { return {t: 'A safety notice was sent to your parent', m: famDate(n.at)}; }),
           empty: 'No safety notices have been sent.'},
          {type: 'button', label: 'Unlink from your parent', desc: 'The controls stop applying, and your parent is told.', action: 'family_unlink', value: '', text: 'Unlink', style: 'danger-ghost'}]});
      } else {
        out.push({title: 'Parental controls', rows: [{type: 'note', text: 'Your account isn\u2019t linked to a parent. A parent can invite you from their Gink account; you\u2019ll see the invitation here.'}]});
      }
      return out;
    }
    if (!f.can_be_parent) return [{title: 'Parental controls', rows: [{type: 'note', text: 'Parental controls are for parents (18+).'}]}];
    out.push({title: 'Link a teen', rows: [
      {type: 'note', text: 'Invite your teen (13\u201317) by their Gink email or phone number. Nothing applies until they accept. You never see their chats. ' + FAM_NOTICES},
      {type: 'input', key: 'family_teen', label: 'Teen\u2019s email or phone', placeholder: 'email, or phone with country code (+\u2026)', action: 'family_invite', text: 'Invite'}]});
    (f.teens || []).forEach(function (t) {
      var who = t.name || t.label, rows;
      if (t.status !== 'active') {
        rows = [{type: 'note', text: 'Waiting for ' + who + ' to accept.'},
                {type: 'button', label: 'Cancel the invitation', action: 'family_unlink', value: t.id, text: 'Cancel', style: 'danger-ghost'}];
      } else {
        var c = t.controls || {};
        rows = [{type: 'info', label: 'Messages today', value: String(t.messages_today || 0) + (c.daily_limit ? ' of ' + c.daily_limit : '')}]
          .concat(t.messages_week != null ? [{type: 'info', label: 'Messages in the last 7 days', value: String(t.messages_week)}] : [])
          .concat(FAM_FEATURES.map(function (x) { return {type: 'html', label: x[1], desc: x[2], html: famSwitch(t.id, x[0], c[x[0]] !== false)}; }))
          .concat([
            {type: 'html', label: 'Quiet hours', desc: 'Gink is off between these times (your time zone).',
             html: '<input type="time" class="s-input s-time" data-famtime="quiet_from" data-teen="' + esc(t.id) + '" value="' + esc(c.quiet_from || '21:30') + '">' +
                   '<span style="margin:0 6px">\u2013</span><input type="time" class="s-input s-time" data-famtime="quiet_to" data-teen="' + esc(t.id) + '" value="' + esc(c.quiet_to || '06:30') + '">' +
                   '<span style="margin-left:12px">' + famSwitch(t.id, 'quiet', !!c.quiet) + '</span>'},
            {type: 'html', label: 'Daily message limit', desc: '0 means no limit.',
             html: '<input type="number" min="0" max="1000" class="s-input" style="width:90px" data-famnum="daily_limit" data-teen="' + esc(t.id) + '" value="' + esc(String(c.daily_limit || 0)) + '">'},
            {type: 'button', label: 'Unlink', desc: 'Your controls stop applying to ' + who + '.', action: 'family_unlink', value: t.id, text: 'Unlink', style: 'danger-ghost'}]);
      }
      out.push({title: who + (t.status === 'active' ? '' : ' \u00b7 invited'), rows: rows});
    });
    out.push({title: 'Safety notices', rows: [{type: 'list', items: (f.notices || []).map(function (n) {
      return {t: (n.name || n.teen) + ' ' + n.text, m: famDate(n.at)}; }), empty: 'No notices.'}]});
    return out;
  }

  // Settings > Scheduled tasks (0.1.161, server: /tasks): Gink does a task by itself at its time and puts the result in
  // the task's own chat. Below them: the scheduled agents (/dev/schedules, files in a Genie project) if there are any.
  var TSK_EVERY = [['daily', 'Every day'], ['weekdays', 'Weekdays'], ['weekly', 'Every week'], ['monthly', 'Every month'],
                   ['once', 'Once'], ['hourly', 'Every hour']];
  function tskNextText(ts) {
    if (!ts) return '';
    var d = new Date(ts * 1000);
    return 'next: ' + d.toLocaleDateString([], {weekday: 'short', day: 'numeric', month: 'short'}) + ', ' +
           d.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
  }
  function scheduleSections(list, err, agents, limits) {
    if (!list) return [{title: 'Scheduled tasks', rows: [{type: 'list', items: [], empty: err || 'Loading…'}]}];
    var lim = limits || {}, pro = !!lim.hourly, full = lim.max && lim.used >= lim.max;
    var days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
    var today = new Date(), iso = today.getFullYear() + '-' + ('0' + (today.getMonth() + 1)).slice(-2) + '-' + ('0' + today.getDate()).slice(-2);
    var out = [{title: 'New scheduled task', rows: [
      {type: 'note', text: 'Gink does a task by itself at the time you choose — the day’s news at 8, a reminder on Friday, a summary every month — and puts the result in its own chat on all your devices, even when your apps are closed. You can also ask in any chat: “every morning at 8, give me the top news”.'},
      {type: 'input', key: 'tsk_task', label: 'Task', placeholder: 'e.g. Give me the three biggest news stories of the day, with sources', wide: true},
      {type: 'html', label: 'When', html:
        '<select class="s-input" data-input="tsk_every" aria-label="How often" style="width:auto">' + TSK_EVERY.map(function (e) {
          return '<option value="' + e[0] + '"' + (e[0] === 'hourly' && !pro ? ' disabled' : '') + '>' + e[1] + (e[0] === 'hourly' && !pro ? ' (Pro)' : '') + '</option>'; }).join('') + '</select> ' +
        '<select class="s-input" data-input="tsk_day" data-tsk-for="weekly" aria-label="Day of the week" style="width:auto" hidden>' +
          days.map(function (d, i) { return '<option value="' + i + '"' + (i === (today.getDay() + 6) % 7 ? ' selected' : '') + '>' + d + '</option>'; }).join('') + '</select>' +
        '<input class="s-input" type="number" min="1" max="31" value="' + today.getDate() + '" data-input="tsk_mday" data-tsk-for="monthly" aria-label="Day of the month" style="width:72px" hidden>' +
        '<input class="s-input" type="date" min="' + iso + '" value="' + iso + '" data-input="tsk_date" data-tsk-for="once" aria-label="Date" style="width:auto" hidden> ' +
        '<input class="s-input" type="time" data-input="tsk_at" value="08:00" aria-label="Time" style="width:auto">'},
      {type: 'html', label: '', html: '<label style="font-size:13px"><input type="checkbox" data-tsk-email> Email me the result</label> ' +
        '<button class="s-btn primary" data-act="tsk_add"' + (full ? ' disabled' : '') + '>Schedule</button>'}]}];
    var meta = function (x) {
      var bits = [x.when + (x.timezone ? ' (' + x.timezone + ')' : '')];
      if (x.enabled && x.next_run) bits.push(tskNextText(x.next_run));
      if (!x.enabled) bits.push(x.every === 'once' && x.runs ? 'done' : 'paused');
      if (x.notify_email) bits.push('emails you');
      if (x.last_status === 'ok' && x.last_run) bits.push('last ran ' + new Date(x.last_run * 1000).toLocaleString([], {weekday: 'short', hour: '2-digit', minute: '2-digit'}));
      else if (x.last_status && x.last_status !== 'ok' && x.last_note) bits.push('last run: ' + x.last_note);
      return bits.join(' · ');
    };
    out.push({title: 'Your scheduled tasks', rows: [
      lim.max ? {type: 'note', text: (lim.used || 0) + ' of ' + lim.max + ' tasks' + (pro ? '.' : ' on the Free plan. Gink Pro has ' + 25 + ', and hourly tasks.')} : null,
      {type: 'list', items: list.map(function (x) {
        return {t: x.title, m: meta(x), editor: TSK_EDIT === x.id ? taskEditor(x) : '', buttons: [
          {text: 'Open its chat', action: 'tsk_open', value: x.chat_id, style: 'plain'},
          {text: 'Edit', action: 'tsk_edit', value: x.id, style: 'plain'},
          x.enabled ? {text: 'Run now', action: 'tsk_run', value: x.id, style: 'plain'} : null,
          (x.every === 'once' && x.runs && !x.enabled) ? null : {text: x.enabled ? 'Pause' : 'Resume', action: x.enabled ? 'tsk_pause' : 'tsk_resume', value: x.id, style: 'plain'},
          {text: 'Delete', action: 'tsk_delete', value: x.id, style: 'danger'}].filter(Boolean)}; }),
        empty: 'Nothing scheduled yet.'}].filter(Boolean)});
    if (agents && agents.length) out.push({title: 'Scheduled agents', rows: [
      {type: 'note', text: 'Agents that work on files in a Gink Genie project at their time (made in Genie, the console or the API).'},
      {type: 'list', items: agents.map(function (x) {
        return {t: x.input.slice(0, 80), m: (x.every === 'hourly' ? 'Every hour at :' + x.at.slice(3) : (x.every === 'weekly' ? 'Every week at ' : x.every === 'weekdays' ? 'Weekdays at ' : 'Every day at ') + x.at) +
                   ' · ' + x.timezone + (x.notify_email ? ' · emails you' : '') + (x.enabled ? '' : ' · paused') + (x.last_run ? ' · last ran ' + new Date(x.last_run * 1000).toLocaleString() : ''),
                button: {text: x.enabled ? 'Pause' : 'Resume', action: x.enabled ? 'sch_pause' : 'sch_resume', value: x.id, style: 'plain'},
                button2: {text: 'Delete', action: 'sch_delete', value: x.id}}; }), empty: ''}]});
    return out;
  }

  // The device's time zone names a nearby city ("Europe/Paris" -> "Paris"): local examples, not one country's
  var LOCAL_CITY = (function () {
    try { var tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
          return /\//.test(tz) && !/^(Etc|UTC|GMT)/.test(tz) ? tz.split('/').pop().replace(/_/g, ' ') : ''; } catch (e) { return ''; }
  })();
  var LOCK_AFTER = [['1', 'After 1 minute away'], ['5', 'After 5 minutes away'], ['15', 'After 15 minutes away'],
                    ['60', 'After 1 hour away'], ['launch', 'Only when Gink opens']];
  // Settings > Workspace (server: /org): hospitals, schools, businesses. Admins see members and today's
  // message counts -- never chats -- and set instructions Gink follows for everyone; healthcare mode keeps
  // patient data out (a patient's details are removed automatically -- or the message stopped, if the admins
  // chose that) and gives admins a safety report: counts only, never words or photos.
  function safetyRows(sf) {
    var t = (sf && sf.totals) || {};
    var rows = [
      {type: 'info', label: 'Patient details removed automatically', value: String(t.patient_details_removed || 0)},
      {type: 'info', label: 'Messages stopped (patient details)', value: String(t.patient_details_stopped || 0)},
      {type: 'info', label: 'Photos checked with the patient-privacy rules', value: String(t.photo_checked || 0)},
      {type: 'list', items: ((sf && sf.by_person) || []).map(function (p) {
        var bits = [];
        if (p.patient_details_removed) bits.push(p.patient_details_removed + ' removed');
        if (p.patient_details_stopped) bits.push(p.patient_details_stopped + ' stopped');
        if (p.photo_checked) bits.push(p.photo_checked + (p.photo_checked === 1 ? ' photo' : ' photos'));
        return {t: p.name || p.account, m: bits.join(' \u00b7 ')}; }),
       empty: 'Nothing in the last 30 days.'},
      {type: 'note', text: 'Counts only \u2014 never what anyone wrote or photographed. Use it to see where a reminder about patient privacy could help.'},
      {type: 'button', label: 'Download the safety report', desc: 'Date, person, what happened, where (chat, Genie, agents\u2026) and how many times, for the last 30 days (a spreadsheet file).', action: 'org_safety', text: 'Download'}];
    return rows;
  }
  function detailsChoice(org) {
    var opt = function (v, label) { return '<option value="' + v + '"' + ((org.patient_details || 'remove') === v ? ' selected' : '') + '>' + label + '</option>'; };
    return '<select class="s-select" data-org="patient_details" aria-label="When patient details are typed">' +
      opt('remove', 'Remove automatically') + opt('stop', 'Stop the message') + '</select>';
  }
  function workspaceSections(o, err) {
    if (!o) return [{title: 'Workspace', rows: [{type: 'list', items: [], empty: err || 'Loading\u2026'}]}];
    if (!o.org) return [{title: 'Create a workspace', rows: [
      {type: 'note', text: 'A workspace is Gink for a team: a hospital, school or business. You invite people by their Gink email or phone; they accept first. Admins see who is in it and how many messages each person sent today \u2014 never their chats \u2014 and can give Gink instructions for everyone.'},
      {type: 'input', key: 'org_name', label: 'Workspace name', placeholder: 'e.g. City Hospital \u2014 Admin team', action: 'org_create', text: 'Create'}]}];
    var org = o.org, admin = o.role === 'admin' && o.status === 'active', out = [];
    if (admin && S.values.org_instructions === undefined) S.values.org_instructions = org.instructions || '';
    if (o.status === 'invited') return [{title: 'Invitation', rows: [
      {type: 'note', text: org.name + ' invited you to its workspace. Its admins would see your name and how many messages you send each day \u2014 never your chats \u2014 and Gink would follow the workspace\u2019s instructions.' + (org.healthcare ? ' It\u2019s in healthcare mode: a patient\u2019s details are kept out of Gink (' + (org.patient_details === 'stop' ? 'messages with them are stopped' : 'removed automatically') + '), and admins see how many times that happened for each person \u2014 never what was written.' : '')},
      {type: 'button', label: 'Accept', action: 'org_accept', text: 'Accept', style: 'primary'},
      {type: 'button', label: 'Decline', action: 'org_decline', text: 'Decline', style: 'danger-ghost'}]}];
    out.push({title: org.name, rows: [
      {type: 'info', label: 'You are', value: admin ? 'An admin' : 'A member'}]
      .concat(admin ? [] : [{type: 'info', label: 'Healthcare mode', value: org.healthcare ? (org.patient_details === 'stop' ? 'On \u2014 messages with patient details are stopped' : 'On \u2014 patient details are removed automatically') : 'Off'}])
      .concat(admin || !org.healthcare ? [] : [{type: 'note', text: 'Your admins see how many times patient details were removed or stopped for each person, and how many photos were checked with the patient-privacy rules \u2014 never what anyone wrote or photographed.'}])
      .concat(admin ? [
        {type: 'html', label: 'Healthcare mode', desc: 'For hospitals and clinics: Gink won\u2019t diagnose or decide treatment, and keeps a patient\u2019s details out (name, record or ID number, date of birth, phone, email) everywhere \u2014 chat, photos, Genie, agents, websites.',
         html: '<label class="sw"><input type="checkbox" data-org="healthcare"' + (org.healthcare ? ' checked' : '') + '><i></i></label>'}]
      .concat(org.healthcare ? [{type: 'html', label: 'When a patient\u2019s details are typed', desc: 'Remove automatically (recommended): Gink takes them out before anything is sent and says so above its answer. Stop the message: it isn\u2019t sent, and the person is asked to take them out.', html: detailsChoice(org)}] : [])
      .concat([
        {type: 'input', key: 'org_rename', label: 'Workspace name', desc: 'Everyone in the workspace sees it.', placeholder: org.name, action: 'org_rename', text: 'Rename'},
        {type: 'textarea', key: 'org_instructions', label: 'Instructions Gink follows for everyone in the workspace', placeholder: 'e.g. Use plain language. Mention our ward names. Answer in the language staff write in.', action: 'org_instructions', text: 'Save'}]) :
        (org.instructions ? [{type: 'note', text: 'Workspace instructions: ' + org.instructions}] : []))
      .concat([{type: 'button', label: 'Leave the workspace', action: 'org_leave', text: 'Leave', style: 'danger-ghost'}])});
    if (admin && org.healthcare) out.push({title: 'Safety \u2014 last 30 days', rows: safetyRows(o.safety)});
    if (admin) {
      out.push({title: 'People', rows: [
        {type: 'button', label: 'Download usage', desc: 'Messages, images and songs per person per day for the last 30 days (a spreadsheet file). Never chats.', action: 'org_usage', text: 'Download'},
        {type: 'input', key: 'org_invite', label: 'Invite by Gink email or phone', placeholder: 'email, or phone with country code (+\u2026)', action: 'org_invite', text: 'Invite'},
        {type: 'list', items: (o.members || []).map(function (m) {
          var me = o.me && m.id === o.me;
          return {t: (m.name || m.label) + (me ? ' (you)' : '') + (m.role === 'admin' ? ' \u00b7 admin' : '') + (m.status === 'invited' ? ' \u00b7 invited' : ''),
                  m: m.status === 'active' ? (m.messages_today || 0) + ' messages today' : 'hasn\u2019t accepted yet',
                  buttons: me ? [] : [
                    m.status === 'active' ? {text: m.role === 'admin' ? 'Remove as admin' : 'Make admin', action: 'org_admin',
                                              value: JSON.stringify({email: m.id, admin: m.role !== 'admin'}), style: 'plain'} : null,
                    m.role === 'admin' ? null : {text: 'Remove', action: 'org_remove', value: m.id, style: 'danger'}].filter(Boolean)}; }),
         empty: 'Nobody yet.'}]});
      out.push({title: 'Delete the workspace', rows: [
        {type: 'input', key: 'org_delete', label: 'Type the workspace\u2019s name to delete it for everyone', placeholder: org.name, action: 'org_delete', text: 'Delete'}]});
    }
    return out;
  }

  // Settings > Privacy > Help improve Gink (server: /account/training) -- off unless switched on
  function trainingRows(t) {
    var what = 'Your Gink Genie requests, Genie\u2019s steps and the code it writes in your projects help train Gink\u2019s own coding model. Not your chats or anything else. Keys and passwords are removed automatically, and files like .env are never shared. Adults only.';
    if (!t) return [{type: 'note', text: what}];
    if (!t.can) return [{type: 'note', text: what}, {type: 'note', text: t.why}];
    if (!t.genie) return [{type: 'note', text: what},
      {type: 'button', label: 'Share my Gink Genie sessions', desc: 'You can stop any time, and delete what you shared.', action: 'training_on', text: 'Share', icon: 'share'}];
    return [{type: 'info', label: 'Sharing Gink Genie sessions', value: (t.shared || 0) + (t.shared === 1 ? ' shared' : ' shared') +
               (t.since ? ' \u00b7 since ' + new Date(t.since * 1000).toLocaleDateString() : '')},
      {type: 'note', text: what},
      {type: 'button', label: 'Stop sharing', desc: 'What you already shared is kept for training.', action: 'training_off', text: 'Stop'},
      {type: 'button', label: 'Stop and delete what I shared', action: 'training_delete', text: 'Delete', style: 'danger-ghost'}];
  }

  function phoneRows(p) {
    if (p.phone) {
      return [{type: 'info', label: 'Phone number', value: p.phone},
              p.phone_only ? {type: 'note', text: 'Your account signs in with this number.'}
                           : {type: 'button', label: 'Remove this number', desc: 'You can still sign in with your email.', action: 'phone_remove', text: 'Remove', style: 'danger-ghost'}];
    }
    if (!p.enabled) return [{type: 'note', text: 'Signing in with a phone number isn\u2019t set up on this server yet.'}];
    var rows = [{type: 'input', key: 'phone_new', label: 'Add a phone number', desc: 'With its country code. We\u2019ll text you a code to confirm it.', placeholder: '+ country code and number', action: 'phone_send', text: 'Send code'}];
    if (p.pending) rows.push({type: 'input', key: 'phone_code', label: 'Code sent to ' + p.pending, placeholder: '123456', action: 'phone_verify', text: 'Confirm'});
    return rows;
  }
  function twofaRows(t) {
    if (t.codes && t.codes.length) {                       // shown once, right after turning it on
      return [{type: 'note', text: 'Two-step verification is on. Save these recovery codes somewhere safe \u2014 each one signs you in once if you lose your phone. They won\u2019t be shown again.'},
              {type: 'html', label: 'Recovery codes', html: '<div style="font-family:ui-monospace,Menlo,monospace;font-size:14px;line-height:1.9">' +
                 t.codes.map(esc).join('<br>') + '</div>'},
              {type: 'button', label: 'I\u2019ve saved them', action: 'twofa_done', text: 'Done'}];
    }
    if (t.setup) {
      var qr = /^data:image\/svg\+xml;base64,[A-Za-z0-9+\/=]+$/.test(t.setup.qr || '') ? t.setup.qr : '';
      return [{type: 'note', text: '1. Open an authenticator app (Google Authenticator, Microsoft Authenticator, Authy\u2026) and scan this code.'},
              {type: 'html', label: 'Scan with your app', html: (qr ? '<img src="' + qr + '" alt="QR code for your authenticator app" width="170" height="170" style="border-radius:8px;background:#fff">' : '') +
                 '<div style="margin-top:6px;font-size:12px;color:var(--text-muted)">Can\u2019t scan? Enter this key:<br><b style="font-family:ui-monospace,Menlo,monospace;letter-spacing:1px">' + esc(t.setup.secret) + '</b></div>'},
              {type: 'input', key: 'twofa_code', label: '2. Enter the 6-digit code it shows', placeholder: '123456', action: 'twofa_enable', text: 'Turn on'},
              {type: 'button', label: 'Cancel', action: 'twofa_cancel', text: 'Cancel', style: 'ghost'}];
    }
    if (t.enabled) {
      return [{type: 'info', label: 'Status', value: 'On \u2014 signing in needs a code from your authenticator app' + (t.recovery_left != null ? ' (' + t.recovery_left + ' recovery codes left)' : '')},
              {type: 'input', key: 'twofa_off', label: 'Turn off', desc: 'Enter a current code from your app, or a recovery code.', placeholder: 'Code', action: 'twofa_disable', text: 'Turn off', style: 'danger-ghost'}];
    }
    return [{type: 'button', label: 'Turn on two-step verification', desc: 'After your password, Gink asks for a code from an authenticator app on your phone. Someone who learns your password still can\u2019t get in.',
             action: 'twofa_setup', text: 'Turn on'}];
  }

  function rowHtml(r, pid) {
    var learn = r.learn ? ' <button type="button" class="s-link" data-act="open_url" data-value="' + esc(r.learn) + '">Learn more</button>' : '';
    var v = S.values, ctl = '', lab = '<div class="lab"><b>' + esc(r.label || '') + '</b>' + (r.desc ? '<span>' + esc(r.desc) + learn + '</span>' : '') + '</div>';
    if (r.type === 'note') return '<div class="s-note">' + esc(r.text) + '</div>';
    if (r.type === 'prompt') {
      return '<div class="s-row stack"><div class="lab"><b>' + esc(r.label) + '</b></div><div class="ctl" style="display:block">' +
             '<pre class="s-prompt" id="s-prompt">' + esc(r.text) + '</pre><div style="text-align:right;margin-top:8px">' +
             '<button class="s-btn" data-act="' + r.action + '">' + esc(r.button) + '</button></div></div></div>';
    }
    if (r.type === 'toggle') {
      ctl = '<label class="sw"><input type="checkbox" data-key="' + r.key + '"' + (v[r.key] ? ' checked' : '') + (r.disabled ? ' disabled' : '') + '><i></i></label>';
    } else if (r.type === 'seg') {
      ctl = '<div class="seg' + (r.icons ? ' icons' : '') + '">' + r.options.map(function (o) {
        return '<button data-key="' + r.key + '" data-value="' + o[0] + '" class="' + (v[r.key] === o[0] ? 'on' : '') + '" title="' + esc(o[2] || o[1]) + '">' + (r.icons ? o[1] : esc(o[1])) + '</button>'; }).join('') + '</div>';
    } else if (r.type === 'select') {
      ctl = '<select class="s-select" data-key="' + r.key + '">' + r.options.map(function (o) {
        return '<option value="' + esc(o[0]) + '"' + (String(v[r.key]) === String(o[0]) ? ' selected' : '') + '>' + esc(o[1]) + '</option>'; }).join('') + '</select>';
    } else if (r.type === 'input' && r.wide) {      // a long entry (a scheduled task): the label above, the box full width
      return '<div class="s-row stack" data-search="' + esc((r.label || '').toLowerCase()) + '"><div class="lab"><span>' + esc(r.label) + '</span></div>' +
             '<div class="ctl" style="display:block"><input class="s-input" style="width:100%;max-width:none" data-input="' + r.key + '" value="' + esc(v[r.key] || '') +
             '" placeholder="' + esc(r.placeholder || '') + '" aria-label="' + esc(r.label) + '" maxlength="4000"></div></div>';
    } else if (r.type === 'input') {
      ctl = '<input class="s-input" data-input="' + r.key + '" value="' + esc(v[r.key] || '') + '" placeholder="' + esc(r.placeholder || '') + '"' + (r.narrow ? ' style="width:90px"' : '') + '>' +
            (r.action ? '<button class="s-btn" data-act="' + r.action + '" data-from="' + r.key + '">' + esc(r.text) + '</button>' : '');
    } else if (r.type === 'button') {
      ctl = r.icon ? iconBtn(r.icon, r.action, r.value, r.text, r.style, r.label)
                   : '<button class="s-btn ' + (r.style || '') + '" data-act="' + r.action + '"' + (r.value ? ' data-value="' + esc(r.value) + '"' : '') + '>' + esc(r.text) + '</button>';
    } else if (r.type === 'info') {
      ctl = '<span style="color:var(--text-muted);font-size:14px;max-width:420px;text-align:right">' + esc(r.value) + '</span>';
    } else if (r.type === 'voicecar') {
      return '<div class="s-row stack" style="border-bottom:none;padding-top:4px"><div id="s-voicecar" style="width:100%"></div></div>';
    } else if (r.type === 'photo') {
      var ph = S.info.photo, nm = (S.values.full_name || S.info.name || S.info.email || '?').trim();
      var initials = nm.split(/\s+/).map(function (w) { return w.charAt(0); }).join('').slice(0, 2).toUpperCase();
      ctl = '<input type="file" id="photo-file" accept="image/png,image/jpeg,image/webp" style="display:none">' +
            (ph ? '<button class="s-btn danger-ghost" data-act="remove_photo">Remove</button>' : '') +
            '<button class="s-btn" id="photo-pick">' + (ph ? 'Change' : 'Upload') + '</button>' +
            '<span class="avatar-lg">' + (ph ? '<img src="' + ph + '" alt="">' : esc(initials)) + '</span>';
    } else if (r.type === 'text') {
      ctl = '<input class="s-input" data-key="' + r.key + '" value="' + esc(v[r.key] || '') + '" placeholder="' + esc(r.placeholder || '') + '" maxlength="120">';
    } else if (r.type === 'textarea') {
      return '<div class="s-row stack"><div class="lab"><span>' + esc(r.label) + '</span></div><div class="ctl" style="display:block">' +
             '<textarea class="s-textarea" data-input="' + r.key + '" maxlength="3000" placeholder="' + esc(r.placeholder || '') + '">' + esc(v[r.key] || '') + '</textarea>' +
             '<div style="text-align:right;margin-top:8px"><button class="s-btn primary" data-act="' + r.action + '" data-from="' + r.key + '">' + esc(r.text) + '</button></div></div></div>';
    } else if (r.type === 'lang') {
      ctl = '<span style="font-size:14px;margin-right:4px">' + esc(S.info.language_label || 'Same as my message') + '</span>' +
            '<button class="s-btn" id="lang-open">Change</button>';
    } else if (r.type === 'html') {
      ctl = r.html;
    } else if (r.type === 'bars') {
      return barsHtml(r.days || []);
    } else if (r.type === 'meter') {
      var pct = r.limit ? Math.min(100, Math.round(100 * r.used / r.limit)) : 0;
      return '<div class="s-row stack"><div class="lab"><b>' + esc(r.label) + '</b></div><div class="meter2 ' + (pct >= 100 ? 'full' : pct >= 80 ? 'high' : '') +
             '"><i style="width:' + pct + '%"></i></div><div class="lab"><span>' + esc(r.desc || '') + '</span></div></div>';
    } else if (r.type === 'list') {
      if (!r.items.length && /^Loading/.test(r.empty || '')) {       // skeleton rows while the list loads
        return '<div class="s-skel" aria-busy="true" aria-label="' + esc(r.empty) + '">' +
          [0, 1, 2].map(function () { return '<div class="sk-row"><span class="sk sk-dot"></span><span class="sk-col">' +
            '<span class="sk sk-l1"></span><span class="sk sk-l2"></span></span></div>'; }).join('') + '</div>';
      }
      if (!r.items.length) return '<div class="s-empty">' + esc(r.empty || '') + '</div>';
      return '<div class="s-list">' + r.items.map(function (it) {
        if (it.buttons && it.buttons.length) {      // a row with its own actions: title and details, buttons beside or below
          return '<div class="s-item tall"><div class="tm"><div class="t">' + esc(it.t) + '</div>' + (it.m ? '<div class="m">' + esc(it.m) + '</div>' : '') +
                 '</div><div class="s-item-acts">' + it.buttons.map(function (b) {
                   if (b.icon) return iconBtn(b.icon, b.action, b.value, b.text, b.style, it.t);
                   return '<button class="s-btn ' + (b.style === 'danger' ? 'danger-ghost' : b.style === 'primary' ? 'primary' : '') + '" data-act="' + b.action +
                          '" data-value="' + esc(b.value) + '">' + esc(b.text) + '</button>'; }).join('') + '</div></div>' +
                 (it.editor ? it.editor : '');
        }
        return '<div class="s-item"><div class="t">' + esc(it.t) + '</div>' + (it.m ? '<div class="m">' + esc(it.m) + '</div>' : '') +
               (it.button && it.button.icon ? iconBtn(it.button.icon, it.button.action, it.button.value, it.button.text, it.button.style, it.t) : '') +
               (it.button && !it.button.icon ? '<button class="s-btn ' + (it.button.style === 'plain' ? '' : 'danger-ghost') + '" data-act="' + it.button.action + '" data-value="' + esc(it.button.value) + '">' + esc(it.button.text) + '</button>' : '') +
               (it.button2 ? ' <button class="s-btn danger-ghost" data-act="' + it.button2.action + '" data-value="' + esc(it.button2.value) + '">' + esc(it.button2.text) + '</button>' : '') + '</div>'; }).join('') + '</div>';
    }
    return '<div class="s-row" data-search="' + esc(((r.label || '') + ' ' + (r.desc || '')).toLowerCase()) + '">' + lab + '<div class="ctl">' + ctl + '</div></div>';
  }

  function renderSettings() {
    var panels = PANELS(), q = (document.getElementById('s-q').value || '').trim().toLowerCase();
    var nav = document.getElementById('s-nav');
    Array.prototype.slice.call(nav.querySelectorAll('button, .s-group')).forEach(function (n) { n.parentNode.removeChild(n); });
    var group = '';
    panels.forEach(function (p) {
      if (p.group !== group) { group = p.group; var g = document.createElement('div'); g.className = 's-group'; g.textContent = group; nav.appendChild(g); }
      var b = document.createElement('button'); b.setAttribute('data-panel', p.id);
      b.className = (!q && S.panel === p.id) ? 'active' : '';
      b.innerHTML = (SICON[p.id] || SICON.general) + esc(p.title); nav.appendChild(b);
    });
    var html = '';
    var onWeb = !!(S.info && S.info.web);
    panels.forEach(function (p) {             // rows marked apps: only in the Gink apps, never on the web; and a row
      p.sections = p.sections.map(function (sec) {   // that isn't there yet (null: its info hasn't come) is left out
        return Object.assign({}, sec, {rows: (sec.rows || []).filter(function (r) { return r && !(r.apps && onWeb); })}); })
        .filter(function (sec) { return sec.rows.length; });
    });
    if (q) {                               // search across every panel
      panels.forEach(function (p) {
        var hits = [];
        p.sections.forEach(function (sec) { sec.rows.forEach(function (r) {
          var hay = ((r.label || '') + ' ' + (r.desc || '') + ' ' + sec.title + ' ' + p.title).toLowerCase();
          if (hay.indexOf(q) >= 0 && r.type !== 'note' && r.type !== 'list') hits.push(rowHtml(r, p.id)); }); });
        if (hits.length) html += '<div class="s-section"><h3>' + esc(p.title) + '</h3>' + hits.join('') + '</div>';
      });
      if (!html) html = '<div class="s-empty" style="padding-top:40px">No settings match \u201c' + esc(q) + '\u201d.</div>';
    } else {
      var p = panels.filter(function (x) { return x.id === S.panel; })[0] || panels[0];
      p.sections.forEach(function (sec) {
        html += '<div class="s-section">' + (sec.title ? '<h3>' + esc(sec.title) + '</h3>' : '') + sec.rows.map(function (r) { return rowHtml(r, p.id); }).join('') + '</div>';
      });
    }
    document.getElementById('s-body').innerHTML = html;
    var vc = document.getElementById('s-voicecar');
    if (vc && typeof voiceCarousel === 'function') {
      voiceCarousel(vc, S.values.voice || VC.voice, function (key) {
        S.values.voice = key; VC.voice = key; ginkEmit('setting', {key: 'voice', value: key}); ginkEmit('voice_preview', {key: key});
      }, 170);
    }
  }

  function openSettings(panel) {
    if (panel) S.panel = panel;
    S.open = true;
    closeAcctMenu();
    document.getElementById('settings-back').classList.add('open');
    renderSettings();
    ginkEmit('settings_action', {name: 'refresh', value: S.panel});
  }
  function closeSettings() { S.open = false; document.getElementById('settings-back').classList.remove('open'); document.getElementById('s-q').value = ''; }
  function setSettingsState(st) {
    ['values', 'info', 'lists'].forEach(function (k) { if (st[k]) { for (var x in st[k]) S[k][x] = st[k][x]; } });
    if (S.info.email) document.getElementById('am-email').textContent = S.info.email;
    if (MEM.open) renderMemory();
    if (S.open) {
      var a = document.activeElement, keep = a && a.getAttribute && a.getAttribute('data-input');
      var val = keep ? a.value : null;
      renderSettings();
      if (keep) { var el = document.querySelector('[data-input="' + keep + '"]'); if (el) { el.value = val; el.focus(); } }
    }
  }
  var toastTimer = null;
  function settingsToast(text, kind) {
    if (typeof ginkNotify === 'function') {             // the same notification cards as everywhere (Apple style)
      ginkNotify({id: 'settings', system: false, title: kind === 'err' ? 'Couldn\u2019t do that' : 'Settings', body: text, kind: kind === 'err' ? 'warn' : '',
                  icon: kind === 'err' ? '\u26a0\ufe0f' : '\u2713', timeout: kind === 'err' ? 7000 : 3200});
      return;
    }
    var t = document.getElementById('s-toast'); t.textContent = text; t.className = 'show' + (kind === 'err' ? ' err' : '');
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.className = ''; }, kind === 'err' ? 7000 : 3200);
  }
  var darkQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  var appearance = {theme: 'system', font: 'sans', motion: 'system'};
  function setAppearance(theme, font, motion) {
    appearance = {theme: theme || 'system', font: font || 'sans', motion: motion || 'system'};
    var dark = appearance.theme === 'dark' || (appearance.theme === 'system' && darkQuery && darkQuery.matches);
    document.body.classList.toggle('theme-dark', !!dark);
    document.documentElement.classList.toggle('theme-dark', !!dark);   // <html> paints below short pages
    document.body.classList.toggle('font-serif', appearance.font === 'serif');
    document.body.classList.toggle('font-mono', appearance.font === 'mono');
    var reduced = appearance.motion === 'reduced' || (appearance.motion === 'system' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    document.body.classList.toggle('reduced-motion', !!reduced);
    if (window.syncBars) syncBars();                 // the phone's status bar follows light / dark
  }
  if (darkQuery && darkQuery.addEventListener) darkQuery.addEventListener('change', function () { setAppearance(appearance.theme, appearance.font, appearance.motion); });

  function closeAcctMenu() { var m = document.getElementById('acct-menu'); if (m) m.classList.remove('open'); }
  function toggleAcctMenu(anchor) {
    var m = document.getElementById('acct-menu'), r = anchor.getBoundingClientRect();
    if (m.classList.contains('open')) { closeAcctMenu(); return; }
    m.style.left = Math.max(8, Math.min(r.left, window.innerWidth - 260)) + 'px';
    m.style.bottom = (window.innerHeight - r.top + 6) + 'px';
    m.classList.add('open');
  }

  document.addEventListener('DOMContentLoaded', function () {
    var mac = /Mac|iPhone|iPad/.test(navigator.platform || '');
    document.getElementById('am-kbd').textContent = mac ? '\u2318 ,' : 'Ctrl ,';
    // account menu from the sidebar footer (gear still opens Settings directly) and the rail avatar
    document.querySelector('.side-foot').addEventListener('click', function (e) {
      if (e.target.closest('#gear')) return;
      e.stopPropagation(); toggleAcctMenu(this);
    });
    var ra = document.getElementById('rail-avatar');
    if (ra) ra.addEventListener('click', function (e) { e.stopPropagation(); toggleAcctMenu(this); }, true);
    document.getElementById('acct-menu').addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      e.stopPropagation(); closeAcctMenu();
      var what = b.getAttribute('data-am');
      if (what === 'settings') openSettings('general');
      else if (what === 'usage') openSettings('usage');
      else if (what === 'language') { openSettings('general'); openLangPicker(); }
      else if (what === 'help') openSettings('help');
      else if (what === 'about') openSettings('about');
      else if (what === 'upgrade') ginkEmit('open', 'pro');
      else if (what === 'logout') ginkEmit('settings_action', {name: 'logout'});
    });
    document.addEventListener('click', function (e) { if (!e.target.closest('#acct-menu')) closeAcctMenu(); });
    document.getElementById('s-close').addEventListener('click', closeSettings);
    document.getElementById('settings-back').addEventListener('click', function (e) { if (e.target.id === 'settings-back') closeSettings(); });
    document.getElementById('s-q').addEventListener('input', renderSettings);
    document.getElementById('s-nav').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-panel]'); if (!b) return;
      document.getElementById('s-q').value = ''; S.panel = b.getAttribute('data-panel'); renderSettings();
      document.getElementById('s-main').scrollTop = 0;
      ginkEmit('settings_action', {name: 'refresh', value: S.panel});
    });
    var body = document.getElementById('s-body');
    body.addEventListener('change', function (e) {
      var t = e.target, fk = t.getAttribute('data-fam') || t.getAttribute('data-famtime') || t.getAttribute('data-famnum');
      if (t.getAttribute('data-input') === 'tsk_every') {   // Scheduled tasks: the day or date field that fits
        Array.prototype.forEach.call(document.querySelectorAll('[data-tsk-for]'), function (x) { x.hidden = x.getAttribute('data-tsk-for') !== t.value; });
        return;
      }
      if (t.getAttribute('data-org')) {          // Workspace: healthcare mode, and what happens to patient details
        ginkEmit('settings_action', {name: 'org_set', value: JSON.stringify({key: t.getAttribute('data-org'),
                                                                            value: t.type === 'checkbox' ? t.checked : t.value})});
        return;
      }
      if (fk) {                                    // Parental controls: one teen's setting
        var fv = t.type === 'checkbox' ? t.checked : t.getAttribute('data-famnum') ? parseInt(t.value || '0', 10) : t.value;
        var tz = ''; try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (err) {}
        ginkEmit('settings_action', {name: 'family_set', value: JSON.stringify({teen: t.getAttribute('data-teen'), key: fk, value: fv, tz: tz})});
        return;
      }
      if (t.getAttribute('data-te') === 'every') {      // Scheduled tasks > Edit: the day or date field that fits
        var box = t.closest('[data-tsk-edit]');
        [['day', 'weekly'], ['mday', 'monthly'], ['date', 'once']].forEach(function (f) { var x = box.querySelector('[data-te="' + f[0] + '"]'); if (x) x.hidden = t.value !== f[1]; });
        return;
      }
      if (t.getAttribute('data-te')) return;
      var key = t.getAttribute('data-key'); if (!key) return;
      var val = t.type === 'checkbox' ? t.checked : t.value;
      if ((key === 'quiet_from' || key === 'quiet_to') && !/^\d{1,2}:\d{2}$/.test(val)) return;
      S.values[key] = val;
      if (Object.prototype.hasOwnProperty.call(PAGE, key)) { var pv2 = {}; pv2[key] = val; setPagePrefs(pv2); }
      if (key === 'theme' || key === 'chat_font' || key === 'motion') setAppearance(S.values.theme, S.values.chat_font, S.values.motion);
      ginkEmit('setting', {key: key, value: val});
    });
    body.addEventListener('click', function (e) {
      var seg = e.target.closest('.seg button');
      if (seg) {
        var key = seg.getAttribute('data-key'), val = seg.getAttribute('data-value');
        S.values[key] = val; setAppearance(S.values.theme, S.values.chat_font, S.values.motion);
        if (Object.prototype.hasOwnProperty.call(PAGE, key)) { var pv = {}; pv[key] = val; setPagePrefs(pv); }
        ginkEmit('setting', {key: key, value: val}); renderSettings(); return;
      }
      var b = e.target.closest('[data-act]'); if (!b) return;
      var name = b.getAttribute('data-act'), from = b.getAttribute('data-from'), value = b.getAttribute('data-value');
      if (from) { var inp = document.querySelector('[data-input="' + from + '"]'); value = inp ? inp.value : ''; }
      if (name === 'upgrade') { closeSettings(); ginkEmit('open', 'pro'); return; }
      if (name === 'memory_view') { openMemory(); return; }                       // Gink's memory (0.1.167)
      if (name === 'licenses') { openLicenses(); return; }
      if (name === 'open_panel') { S.panel = value || 'general'; renderSettings(); document.getElementById('s-main').scrollTop = 0;
                                   ginkEmit('settings_action', {name: 'refresh', value: S.panel}); return; }
      if (name === 'copy_diagnostics') { copyText2(diagnosticText(), 'Copied. Paste it in your message to support.'); return; }
      if (name === 'report_problem') {                 // an email to support, for the person to send: their words + the version
        var said = String(value || '').trim();
        if (!said) { settingsToast('Write what happened first.', 'err'); return; }
        if (!S.info.support_email) return;
        ginkEmit('settings_action', {name: 'open_url', value: 'mailto:' + S.info.support_email + '?subject=' + encodeURIComponent('A problem with Gink') +
                                      '&body=' + encodeURIComponent(said + '\n\n---\n' + diagnosticText())});
        S.values.problem = ''; var pt = document.querySelector('[data-input="problem"]'); if (pt) pt.value = '';
        return;
      }
      if (name === 'reset_settings') { confirmDanger('Reset all settings?', 'Every setting goes back to how it started, on all your devices for the ones that follow your account. Your chats, memories, prompts and account stay.', null,
                                                     function () { ginkEmit('settings_action', {name: 'reset_settings'}); }, 'Reset'); return; }
      if (name === 'delete_all_shared') { confirmDanger('Delete all shared links?', 'Every link you shared stops working. Your chats stay.', null,
                                                        function () { ginkEmit('settings_action', {name: 'delete_all_shared'}); }); return; }
      if (name === 'tsk_edit') { TSK_EDIT = value || ''; renderSettings(); return; }
      if (name === 'tsk_edit_cancel') { TSK_EDIT = ''; renderSettings(); return; }
      if (name === 'tsk_save') {                       // the edited task: its words, how often, when, and the email choice
        var ed = document.querySelector('[data-tsk-edit="' + value + '"]'); if (!ed) return;
        var te = function (k) { var x = ed.querySelector('[data-te="' + k + '"]'); return x ? (x.type === 'checkbox' ? x.checked : x.value) : ''; };
        if (!String(te('task')).trim()) { settingsToast('Write the task first.', 'err'); return; }
        var ch = {id: value, task: String(te('task')).trim(), every: te('every'), at: te('at') || '08:00', notify_email: !!te('email')};
        if (ch.every === 'weekly') ch.day = parseInt(te('day'), 10) || 0;
        if (ch.every === 'monthly') ch.day = parseInt(te('mday'), 10) || 1;
        if (ch.every === 'once') ch.date = te('date');
        TSK_EDIT = '';
        ginkEmit('settings_action', {name: 'tsk_save', value: JSON.stringify(ch)});
        return;
      }
      if (name === 'memory_import_open' || name === 'memory_import_close') { S.memImport = name === 'memory_import_open'; renderSettings(); return; }
      if (name === 'memory_import_copy') { copyPrompt(); return; }
      if (name === 'memory_import') {
        if (!String(value || '').trim()) { settingsToast('Paste what your other AI assistant answered first.', 'err'); return; }
        S.memImport = false; renderSettings();
        ginkEmit('settings_action', {name: 'memory_import', value: String(value).slice(0, 200000)});
        return;
      }
      if (name === 'people_open') { closeSettings(); if (window.openPeople) openPeople(); return; }   // People lives in the page
      if (name === 'tsk_add') {                       // Scheduled tasks (0.1.161): the task, how often and when, together
        var g = function (k) { var x = document.querySelector('[data-input="' + k + '"]'); return x ? x.value : ''; };
        var ev = g('tsk_every'), te = document.querySelector('[data-tsk-email]');
        if (!g('tsk_task').trim()) { settingsToast('Write the task first.', 'err'); return; }
        var t = {task: g('tsk_task').trim(), every: ev, at: g('tsk_at') || '08:00', notify_email: !!(te && te.checked)};
        if (ev === 'weekly') t.day = parseInt(g('tsk_day'), 10) || 0;
        if (ev === 'monthly') t.day = parseInt(g('tsk_mday'), 10) || 1;
        if (ev === 'once') t.date = g('tsk_date');
        ginkEmit('settings_action', {name: 'tsk_add', value: JSON.stringify(t)});
        return;
      }
      if (name === 'sch_add') {                       // Scheduled tasks: the task, how often and when, together
        var q = function (k) { var x = document.querySelector('[data-input="' + k + '"]'); return x ? x.value : ''; };
        var em = document.querySelector('[data-sch-email]');
        ginkEmit('settings_action', {name: 'sch_add', value: JSON.stringify({input: q('sch_task'), every: q('sch_every'), at: q('sch_at') || '08:00',
                                                                           notify_email: !!(em && em.checked)})});
        return;
      }
      if (name === 'delete_account') { confirmDanger('Delete your account?', 'Your account and everything synced to it will be permanently deleted. Type DELETE to confirm.', 'DELETE', function () { ginkEmit('settings_action', {name: 'delete_account'}); }); return; }
      if (name === 'delete_chats') { confirmDanger('Delete all chats?', 'Every conversation will be removed from this device and your other devices.', null, function () { ginkEmit('settings_action', {name: 'delete_chats'}); }); return; }
      if (name === 'forget_all') { confirmDanger('Forget everything?', 'Gink will forget everything you asked it to remember.', null, function () { ginkEmit('settings_action', {name: 'forget_all'}); }); return; }
      ginkEmit('settings_action', {name: name, value: value});
    });
    body.addEventListener('keydown', function (e) {
      var t = e.target; if (e.key !== 'Enter' || !t.getAttribute('data-input')) return;
      e.preventDefault(); var btn = document.querySelector('[data-from="' + t.getAttribute('data-input') + '"]'); if (btn) btn.click();
    });
    document.addEventListener('keydown', function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key === ',') { e.preventDefault(); openSettings(); }
      if (e.key === 'Escape' && S.open && !document.getElementById('modal-back').classList.contains('open')) closeSettings();
    });
  });

  // ---- profile photo ----
  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('#photo-pick')) { e.preventDefault(); document.getElementById('photo-file').click(); }
  });
  document.addEventListener('change', function (e) {
    if (!e.target || e.target.id !== 'photo-file' || !e.target.files || !e.target.files[0]) return;
    var f = e.target.files[0];
    if (!/^image\/(png|jpeg|webp)$/.test(f.type)) { settingsToast('Use a PNG, JPEG or WebP photo.', 'err'); return; }
    if (f.size > 10 * 1024 * 1024) { settingsToast('That photo is over 10 MB.', 'err'); return; }
    var r = new FileReader();
    r.onload = function () { ginkEmit('settings_action', {name: 'set_photo', value: r.result}); };
    r.readAsDataURL(f);
  });

  // ---- language picker ----
  function renderLangs() {
    var q = (document.getElementById('lang-q').value || '').trim().toLowerCase(), cur = S.values.reply_language || 'auto';
    var list = (S.info.languages || []).filter(function (l) { return !q || (l[1] + ' ' + l[2] + ' ' + l[0]).toLowerCase().indexOf(q) >= 0; });
    document.getElementById('lang-grid').innerHTML = list.length ? list.map(function (l) {
      return '<button data-lang="' + esc(l[0]) + '" class="' + (l[0] === cur ? 'sel' : '') + '"><span class="ln"><b>' + esc(l[1]) + '</b><span>' +
        esc(l[2]) + (l[3] ? ' \u00b7 experimental' : '') + '</span></span>' + (l[0] === cur ? '<span class="ck">\u2713</span>' : '') + '</button>'; }).join('')
      : '<div class="s-empty" style="grid-column:1/-1">No language matches \u201c' + esc(q) + '\u201d.</div>';
  }
  function openLangPicker() {
    document.getElementById('lang-q').value = ''; renderLangs();
    document.getElementById('lang-back').classList.add('open');
    setTimeout(function () { document.getElementById('lang-q').focus(); var s = document.querySelector('#lang-grid .sel'); if (s && s.scrollIntoView) s.scrollIntoView({block: 'center'}); }, 30);
  }
  function closeLangPicker() { document.getElementById('lang-back').classList.remove('open'); }
  document.addEventListener('click', function (e) {
    if (!e.target.closest) return;
    if (e.target.closest('#lang-open')) { e.preventDefault(); openLangPicker(); return; }
    if (e.target.closest('#lang-close') || e.target.id === 'lang-back') { closeLangPicker(); return; }
    var b = e.target.closest('#lang-grid button[data-lang]'); if (!b) return;
    var code = b.getAttribute('data-lang'), l = (S.info.languages || []).filter(function (x) { return x[0] === code; })[0];
    S.values.reply_language = code; if (l) S.info.language_label = l[1] + (l[3] ? ' \u00b7 experimental' : '');
    ginkEmit('setting', {key: 'reply_language', value: code}); closeLangPicker(); if (S.open) renderSettings();
  });
  document.addEventListener('input', function (e) { if (e.target && e.target.id === 'lang-q') renderLangs(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && document.getElementById('lang-back').classList.contains('open')) { e.stopPropagation(); closeLangPicker(); } }, true);

  // Copy the import prompt: the clipboard API where there is one, else the selected text (older WebKit)
  function copyPrompt() {
    var done = function () { settingsToast('Prompt copied. Paste it into a chat with your other AI assistant.'); };
    try { if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(MEM_IMPORT_PROMPT).then(done, fallback); return; } } catch (e) {}
    fallback();
    function fallback() {
      var box = document.getElementById('s-prompt'); if (!box) return;
      var range = document.createRange(); range.selectNodeContents(box);
      var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
      var ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
      if (ok) done(); else ginkEmit('settings_action', {name: 'memory_import_copy'});   // the apps copy it themselves
    }
  }

  // a reusable confirm dialog (re-uses the delete-chat modal)
  function confirmDanger(title, text, typeWord, onOk, okLabel) {
    var back = document.getElementById('modal-back'), modal = back.querySelector('.modal');
    var old = modal.innerHTML;
    modal.innerHTML = '<h3></h3><p class="sub" style="font-size:14.5px;color:var(--text-main)"></p>' +
      (typeWord ? '<input class="s-input" id="cd-word" style="width:100%;margin-top:8px" autocomplete="off">' : '') +
      '<div class="actions"><button class="pill ghost" id="cd-cancel">Cancel</button><button class="pill danger" id="cd-ok"></button></div>';
    modal.querySelector('h3').textContent = title; modal.querySelector('p').textContent = text;
    modal.querySelector('#cd-ok').textContent = okLabel || 'Delete';
    var ok = modal.querySelector('#cd-ok');
    if (typeWord) { ok.disabled = true; ok.style.opacity = 0.5;
      modal.querySelector('#cd-word').addEventListener('input', function () { var good = this.value.trim() === typeWord; ok.disabled = !good; ok.style.opacity = good ? 1 : 0.5; }); }
    function done() { back.classList.remove('open'); back.style.zIndex = ''; modal.innerHTML = old; rebindDeleteModal(); }
    modal.querySelector('#cd-cancel').addEventListener('click', done);
    ok.addEventListener('click', function () { if (ok.disabled) return; done(); onOk(); });
    back.style.zIndex = '58';                      // above Gink's memory and the licenses list, which sit over Settings
    back.classList.add('open');
    setTimeout(function () { var w = modal.querySelector('#cd-word') || modal.querySelector('#cd-cancel'); if (w) w.focus(); }, 30);
  }
  // One question, once, for accounts without a birth year (older accounts, Google/Apple/... sign-ups).
  // Its own overlay, so it never disturbs the other dialogs. Python / bridge.js answer with
  // askBirthYear(message) again (a problem), askBirthYear(message, true) (under 13) or birthYearDone().
  function askBirthYear(message, blocked) {
    var back = document.getElementById('aby-back');
    if (!back) {
      back = document.createElement('div');
      back.id = 'aby-back';
      back.setAttribute('role', 'dialog'); back.setAttribute('aria-modal', 'true'); back.setAttribute('aria-labelledby', 'aby-title');
      back.style.cssText = 'position:fixed;top:0;right:0;bottom:0;left:0;z-index:60;background:rgba(28,33,29,0.28);display:flex;align-items:center;justify-content:center;padding:20px';
      document.body.appendChild(back);
    }
    back.innerHTML = '<div class="modal"><h3 id="aby-title"></h3><p class="sub" id="aby-msg" style="font-size:14.5px;color:var(--text-main)"></p>' +
      (blocked ? '' : '<input class="s-input" id="aby-year" inputmode="numeric" maxlength="4" autocomplete="bday-year" placeholder="Year you were born, e.g. 2001" style="width:100%;margin-top:8px" aria-label="Year you were born">') +
      '<div class="actions">' + (blocked ? '<button class="pill ghost" id="aby-out">Log out</button>'
                                        : '<button class="pill ghost" id="aby-ok" style="background:var(--accent);border-color:var(--accent);color:var(--on-accent)">Continue</button>') + '</div></div>';
    back.querySelector('#aby-title').textContent = blocked ? 'Sorry' : 'One quick question';
    back.querySelector('#aby-msg').textContent = message || 'Gink is for people 13 and older. What year were you born? It can\u2019t be changed later.';
    if (blocked) {
      back.querySelector('#aby-out').addEventListener('click', function () { ginkEmit('settings_action', {name: 'logout'}); });
      return;
    }
    var input = back.querySelector('#aby-year'), ok = back.querySelector('#aby-ok');
    function send() {
      var y = input.value.trim(), now = new Date().getFullYear();
      if (!/^\d{4}$/.test(y) || +y < 1900 || +y > now) { back.querySelector('#aby-msg').textContent = 'Enter the year you were born, like 2001.'; input.focus(); return; }
      ok.disabled = true; ok.style.opacity = 0.6;
      ginkEmit('birth_year', y);
    }
    ok.addEventListener('click', send);
    input.addEventListener('keydown', function (e) { if (e.key === 'Enter') send(); });
    setTimeout(function () { input.focus(); }, 30);
  }
  function birthYearDone() { var b = document.getElementById('aby-back'); if (b) b.remove(); }
  function rebindDeleteModal() {
    var c = document.getElementById('del-cancel'), o = document.getElementById('del-ok');
    if (c) c.addEventListener('click', closeDelete);
    if (o) o.addEventListener('click', function () {
      if (deleteFor) { ginkEmit('delete_session', deleteFor); sessions = sessions.filter(function (s) { return s.id !== deleteFor; }); renderRecents(); }
      closeDelete();
    });
  }
"""


def inject(page: str) -> str:
    """Adds the settings window + account menu to the chat page template."""
    import json as _json
    html = SETTINGS_HTML
    for name in ICONS:
        html = html.replace(f"__I_{name}__", icon(name))
    sicons = {k: icon(k) for k in ICONS}
    from ..services import memory_rules
    js = (SETTINGS_JS.replace("__SICONS__", _json.dumps(sicons))
          .replace("__MEM_IMPORT_PROMPT__", _json.dumps(memory_rules.IMPORT_PROMPT))
          .replace("__GINK_SITE__", _json.dumps(GINK_SITE))
          .replace("__POLICY_PAGES__", _json.dumps([list(p) for p in POLICY_PAGES]))
          .replace("__ICON_WORDS__", _json.dumps(ICON_WORDS))
          .replace("__LICENSES__", _json.dumps([list(x) for x in LICENSES])))
    # the page is already built (placeholders filled), so append to its style block
    assert "</style>" in page
    page = page.replace("</style>", SETTINGS_CSS + "</style>", 1)
    page = page.replace("<script>", html + "\n<script>", 1)
    i = page.rindex("</script>")
    return page[:i] + js + page[i:]
