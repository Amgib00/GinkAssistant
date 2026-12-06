"""
The Workspace's projects (0.1.169), drawn inside the chat page -- the same page in the apps and in the web app.

The sidebar's "Workspace" opens it: every project (a folder of chats, files and instructions Gink follows), a new
project of any kind (work, study, coding, travel, business... services/projects.py KINDS), and a project's own page:
start a chat in it, its chats, its instructions, its files (added from the device, dropped on the page, or typed in).
Tasks, reminders and alarms (the Workspace page before 0.1.169) are one click away from its header.

The page only DRAWS projects. The host owns them (main_screen.py in the apps, webapp/bridge.js on the web):
  host -> page:  setProjects(list), projectCreated(id), showProjectFile(id, name, text), setChatProject(info)
  page -> host:  ginkEmit("projects_open"), "project_create" {name, kind, instructions}, "project_update" {id, ...},
                 "project_delete" {id}, "project_files_add" {id}, "project_file_data" {id, name, data},
                 "project_text_add" {id, name, text}, "project_file_remove" {id, name}, "project_file_view" {id, name},
                 "project_chat" {id, text}, "chat_project" {id: chat, project: id or ""}
GinkProjects (PROJECTS_LOGIC_JS) is services/projects.py in JavaScript -- clean, brief, filesNote, contextMessages --
for the web app, which talks to the AI from the browser (tests run both and compare).

Kept as raw strings (r\"\"\") so JavaScript backslashes need no escaping.
"""
import json

ICONS = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "send": '<path d="M12 19V5"/><path d="M5.5 11.5L12 5l6.5 6.5"/>',
    "back": '<path d="M14.5 5.5L8 12l6.5 6.5"/>',
    "more": '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
    "pin": '<path d="M9 4h6l-1 5 3 3v2H7v-2l3-3z"/><path d="M12 14v6"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    "trash": '<path d="M4.5 7h15"/><path d="M10 11v6M14 11v6"/><path d="M6.5 7l.9 11.6A2 2 0 0 0 9.4 20.5h5.2a2 2 0 0 0 2-1.9L17.5 7"/><path d="M9.5 7V4.5h5V7"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "file": '<path d="M14 3.5H7.5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2V8z"/><path d="M14 3.5V8h4.5"/>',
    "tasks": '<rect x="4" y="4.5" width="16" height="16" rx="3"/><path d="M8.5 12.5l2.3 2.3 4.7-5"/>',
    "folder": '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2.5h7a2 2 0 0 1 2 2v7.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
}


def icon(name: str, size: int = 18) -> str:
    return (f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="currentColor" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


PROJECTS_CSS = r"""
  /* ---------- Workspace: projects (0.1.169) ---------- */
  #prj-page { position: fixed; top: 0; right: 0; bottom: 0; left: 0; z-index: 28; background: var(--bg); display: none;
    overflow-y: auto; -webkit-overflow-scrolling: touch; overscroll-behavior: contain; }
  #prj-page.open { display: block; animation: fade-in 0.16s ease-out; }
  body.pinned #prj-page { left: var(--side-w); }
  @media (min-width: 761px) { body:not(.pinned) #prj-page { left: 60px; } }
  .prj-wrap { max-width: 880px; margin: 0 auto; padding: calc(28px + env(safe-area-inset-top, 0px)) 28px 64px; }
  @media (max-width: 760px) { .prj-wrap { padding: calc(64px + env(safe-area-inset-top, 0px)) 16px 48px; } }
  .prj-top { display: flex; align-items: flex-start; gap: 16px; margin-bottom: 18px; }
  /* phones: the title and its words across the screen, the buttons in a row above them */
  @media (max-width: 760px) {
    .prj-top { flex-direction: column-reverse; gap: 12px; }
    .prj-top > div { width: 100%; }
    .prj-head-acts { width: 100%; justify-content: flex-end; }
    .prj-head-acts .prj-x { margin-left: auto; order: 9; }
    .prj-h1 { font-size: 25px; }
    .prj-tasks .lbl { display: none; }                 /* its icon; its name is its tooltip and accessible name */
    .prj-head-acts .prj-tasks { padding: 7px 10px; }
  }
  /* phones: what scrolls goes under a quiet bar, never under the sidebar button */
  .prj-bar { display: none; }
  @media (max-width: 760px) {
    .prj-bar { display: block; position: sticky; top: 0; height: calc(58px + env(safe-area-inset-top, 0px)); margin-bottom: calc(-58px - env(safe-area-inset-top, 0px));
      background: linear-gradient(var(--bg) 72%, rgba(0, 0, 0, 0)); z-index: 2; pointer-events: none; }
  }
  .prj-top > div { flex: 1; min-width: 0; }
  .prj-h1 { font-size: 28px; line-height: 1.15; font-weight: 650; letter-spacing: -0.02em; margin: 0; color: var(--text-main);
    overflow-wrap: anywhere; }
  .prj-lede { margin: 8px 0 0; color: var(--text-muted); font-size: 14.5px; line-height: 1.5; max-width: 56ch; }
  .prj-head-acts { display: flex; gap: 8px; align-items: center; flex: none; flex-wrap: wrap; justify-content: flex-end; }
  .prj-head-acts .s-btn { margin-left: 0; display: inline-flex; align-items: center; gap: 7px; }
  .prj-x { width: 36px; height: 36px; border-radius: 10px; border: none; background: transparent; color: var(--text-muted);
    cursor: pointer; display: inline-flex; align-items: center; justify-content: center; }
  .prj-x:hover { background: var(--elevated); color: var(--text-main); }
  .prj-back { display: inline-flex; align-items: center; gap: 4px; border: none; background: none; padding: 6px 8px 6px 2px;
    margin: 0 0 14px -2px; font: inherit; font-size: 14px; color: var(--text-muted); cursor: pointer; border-radius: 8px; }
  .prj-back:hover { color: var(--text-main); }
  .prj-tools { display: flex; gap: 10px; align-items: center; margin: 4px 0 12px; }
  .prj-tools .lang-search { margin: 0; flex: 1; border-color: var(--border); border-width: 1px; min-height: 40px; }
  .prj-tools .lang-search:focus-within { border-color: var(--accent); }
  .prj-chips { display: flex; gap: 6px; flex-wrap: wrap; margin: 0 0 10px; }
  .prj-chip { border: 1px solid var(--border); background: var(--bg); color: var(--text-main); border-radius: 999px; padding: 5px 11px;
    font: inherit; font-size: 13px; cursor: pointer; }
  .prj-chip[aria-pressed="true"] { background: var(--text-main); color: var(--bg); border-color: var(--text-main); }
  .prj-list { display: flex; flex-direction: column; border-top: 1px solid var(--border); }
  .prj-row { display: flex; align-items: center; gap: 14px; width: 100%; border: none; border-bottom: 1px solid var(--border);
    background: transparent; padding: 14px 6px; font: inherit; color: var(--text-main); text-align: left; cursor: pointer; }
  .prj-row:hover { background: var(--side-hover, var(--elevated)); }
  .prj-row:focus-visible, .prj-kind:focus-visible, .prj-chip:focus-visible, .prj-back:focus-visible, .prj-x:focus-visible,
  .prj-chat:focus-visible, .prj-send:focus-visible { outline: 2px solid #2F7DE1; outline-offset: 2px; }
  .prj-row-main { flex: 1; min-width: 0; }
  .prj-row-main b { display: block; font-weight: 600; font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .prj-row-main span { display: block; color: var(--text-muted); font-size: 13px; margin-top: 2px; white-space: nowrap; overflow: hidden;
    text-overflow: ellipsis; }
  .prj-when { color: var(--text-muted); font-size: 12.5px; white-space: nowrap; flex: none; }
  .prj-pinmark { color: var(--text-muted); flex: none; display: inline-flex; }
  /* a kind's tile: its emoji on its own colour, lightly */
  .prj-tile { --k: 107, 122, 111; width: 40px; height: 40px; flex: none; border-radius: 11px; display: inline-flex; align-items: center;
    justify-content: center; font-size: 20px; line-height: 1; background: rgba(var(--k), 0.14); box-shadow: inset 0 0 0 1px rgba(var(--k), 0.18); }
  body.theme-dark .prj-tile { background: rgba(var(--k), 0.26); box-shadow: inset 0 0 0 1px rgba(var(--k), 0.34); }
  .prj-tile.lg { width: 60px; height: 60px; border-radius: 16px; font-size: 30px; }
  .prj-tile.sm { width: 30px; height: 30px; border-radius: 8px; font-size: 15px; }
  /* the kinds: what a project can be for */
  .prj-kinds { display: grid; grid-template-columns: repeat(auto-fill, minmax(188px, 1fr)); gap: 8px; margin: 10px 0 22px; }
  .prj-kind { display: flex; align-items: flex-start; gap: 11px; padding: 12px; border: 1px solid var(--border); border-radius: 14px;
    background: var(--bg); font: inherit; color: var(--text-main); text-align: left; cursor: pointer; min-height: 64px; }
  .prj-kind:hover { border-color: rgba(var(--k), 0.6); }
  .prj-kind[aria-checked="true"] { border-color: rgba(var(--k), 0.95); box-shadow: 0 0 0 2px rgba(var(--k), 0.28); }
  .prj-kind b { display: block; font-weight: 600; font-size: 14px; }
  .prj-kind span.bl { display: block; color: var(--text-muted); font-size: 12.5px; line-height: 1.35; margin-top: 2px; }
  .prj-kinds.compact { grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); }
  .prj-kinds.compact .prj-kind { min-height: 0; padding: 9px 10px; align-items: center; }
  .prj-kinds.compact .prj-kind span.bl { display: none; }
  .prj-empty { padding: 18px 0 0; }
  .prj-empty h2 { font-size: 19px; margin: 0 0 4px; font-weight: 600; }
  .prj-empty p { margin: 0; color: var(--text-muted); font-size: 14px; line-height: 1.5; }
  .prj-field { display: block; margin: 0 0 16px; }
  .prj-field > span { display: block; font-weight: 600; font-size: 14px; margin-bottom: 6px; }
  .prj-field small { display: block; color: var(--text-muted); font-size: 13px; margin: -2px 0 8px; line-height: 1.45; }
  .prj-field input, .prj-field textarea { width: 100%; box-sizing: border-box; font: inherit; font-size: 15px; color: var(--text-main);
    background: var(--bg); border: 1px solid var(--border); border-radius: 12px; padding: 10px 12px; outline: none; }
  .prj-field textarea { min-height: 110px; resize: vertical; line-height: 1.5; }
  .prj-field input:focus, .prj-field textarea:focus { border-color: var(--accent); }
  .prj-actions { display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }
  .prj-actions .s-btn { margin-left: 0; }
  .prj-step { font-weight: 600; font-size: 14px; margin: 18px 0 0; }
  /* a project's own page */
  .prj-hero { display: flex; align-items: center; gap: 16px; margin-bottom: 18px; }
  .prj-hero-text { flex: 1; min-width: 0; }
  .prj-kindline { margin: 6px 0 0; color: var(--text-muted); font-size: 14px; }
  .prj-hero .s-icon { margin-left: 0; }
  .prj-rename { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .prj-rename input { flex: 1; min-width: 180px; font: inherit; font-size: 22px; font-weight: 600; color: var(--text-main); background: var(--bg);
    border: 1px solid var(--accent); border-radius: 10px; padding: 4px 10px; outline: none; }
  .prj-ask { display: flex; align-items: flex-end; gap: 8px; border: 1px solid var(--border); border-radius: 22px; padding: 10px 10px 10px 16px;
    background: var(--surface); box-shadow: 0 1px 2px rgba(28, 33, 29, 0.04), 0 6px 22px rgba(28, 33, 29, 0.06); }
  body.theme-dark .prj-ask { box-shadow: none; }
  .prj-ask:focus-within { border-color: rgba(var(--k), 0.7); }
  .prj-ask textarea { flex: 1; border: none; outline: none; resize: none; background: transparent; font: inherit; font-size: 15.5px;
    color: var(--text-main); line-height: 1.45; max-height: 180px; padding: 6px 0; min-height: 24px; }
  .prj-send { width: 36px; height: 36px; flex: none; border-radius: 50%; border: none; background: var(--text-main); color: var(--bg);
    cursor: pointer; display: inline-flex; align-items: center; justify-content: center; }
  .prj-send:disabled { opacity: 0.35; cursor: default; }
  .prj-starters { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 26px; }
  .prj-starter { border: 1px solid var(--border); background: transparent; color: var(--text-main); border-radius: 999px; padding: 7px 13px;
    font: inherit; font-size: 13.5px; cursor: pointer; text-align: left; }
  .prj-starter:hover { background: var(--elevated); }
  .prj-cols { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 34px; align-items: start; }
  @media (max-width: 860px) { .prj-cols { grid-template-columns: minmax(0, 1fr); gap: 8px; } }
  .prj-sec { padding: 0 0 22px; }
  .prj-side .prj-sec + .prj-sec { border-top: 1px solid var(--border); padding-top: 18px; }
  .prj-sec-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 8px; }
  .prj-sec-head .s-link { margin-left: auto; font-size: 13.5px; }
  .prj-h2 { font-size: 15px; font-weight: 650; margin: 0; }
  .prj-meter { color: var(--text-muted); font-size: 12.5px; margin-left: auto; }
  .prj-chats { display: flex; flex-direction: column; }
  .prj-chat { display: flex; align-items: baseline; gap: 12px; border: none; background: transparent; padding: 11px 4px; width: 100%;
    border-bottom: 1px solid var(--border); font: inherit; color: var(--text-main); text-align: left; cursor: pointer; }
  .prj-chat:hover { background: var(--side-hover, var(--elevated)); }
  .prj-chat b { flex: 1; min-width: 0; font-weight: 500; font-size: 14.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .prj-chat span { color: var(--text-muted); font-size: 12.5px; flex: none; }
  .prj-muted { color: var(--text-muted); font-size: 14px; line-height: 1.5; margin: 4px 0 12px; }
  .prj-instr { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 14px; line-height: 1.55; margin: 0; max-height: 260px; overflow: auto; }
  .prj-files { list-style: none; margin: 0 0 12px; padding: 0; }
  .prj-files li { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--border); }
  .prj-files li:last-child { border-bottom: none; }
  .prj-files .fi { color: var(--text-muted); flex: none; display: inline-flex; }
  .prj-files .fn { flex: 1; min-width: 0; }
  .prj-files .fn b { display: block; font-weight: 500; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .prj-files .fn span { display: block; color: var(--text-muted); font-size: 12px; }
  .prj-files .s-icon { width: 32px; height: 32px; margin-left: 0; border: none; }
  .prj-files .s-icon svg { width: 16px; height: 16px; }
  .prj-file-acts { display: flex; gap: 8px; flex-wrap: wrap; }
  .prj-file-acts .s-btn { margin-left: 0; }
  #prj-files-sec.drop { outline: 2px dashed rgba(var(--k), 0.8); outline-offset: 6px; border-radius: 10px; }
  .prj-textform { margin-top: 12px; }
  .prj-textform input, .prj-textform textarea { width: 100%; box-sizing: border-box; font: inherit; font-size: 14px; color: var(--text-main);
    background: var(--bg); border: 1px solid var(--border); border-radius: 10px; padding: 8px 10px; outline: none; margin-bottom: 8px; }
  .prj-textform textarea { min-height: 120px; resize: vertical; }
  .prj-textform input:focus, .prj-textform textarea:focus { border-color: var(--accent); }
  .prj-genie { display: flex; gap: 12px; align-items: center; }
  .prj-genie p { margin: 0; flex: 1; color: var(--text-muted); font-size: 13.5px; line-height: 1.45; }
  .prj-genie .s-btn { margin-left: 0; }
  #prj-more-menu { position: fixed; z-index: 41; min-width: 190px; }
  #prj-more-menu .danger { color: var(--danger); }
  /* the file viewer */
  #prjf-back { position: fixed; top: 0; right: 0; bottom: 0; left: 0; z-index: 46; background: rgba(15,18,16,0.32); display: none;
    align-items: center; justify-content: center; padding: 18px; }
  #prjf-back.open { display: flex; }
  #prjf-back pre { margin: 0 22px 20px; max-height: 64vh; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; font: 13px/1.55
    ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; background: var(--elevated); border-radius: 12px; padding: 14px; }
  @media (max-width: 700px) { #prjf-back { padding: 0; } #prjf-back .mem-box { max-height: none; height: 100%; border-radius: 0; } }
  /* the chat's project, beside the wordmark; and in Recents */
  #prj-crumb { display: none; align-items: center; gap: 6px; margin-left: 6px; border: none; background: transparent; font: inherit;
    font-size: 14px; color: var(--text-main); padding: 5px 9px; border-radius: 9px; cursor: pointer; max-width: 46vw; }
  #prj-crumb.on { display: inline-flex; }
  #prj-crumb:hover { background: var(--side-hover, var(--elevated)); }
  #prj-crumb .sl { color: var(--text-muted); }
  #prj-crumb .nm { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .recent .pj { flex: none; margin-right: 7px; font-size: 13px; line-height: 1; }
  #prj-move-menu { position: fixed; z-index: 41; min-width: 200px; max-height: 60vh; overflow-y: auto; }
  #prj-move-menu .on { font-weight: 600; }
"""

PROJECTS_HTML = r"""
  <div id="prj-page" role="region" aria-label="Workspace" aria-hidden="true"><div class="prj-bar"></div><div class="prj-wrap" id="prj-body"></div></div>
  <div class="menu hidden" id="prj-more-menu" role="menu">
    <button data-pm="rename">Rename</button>
    <button data-pm="kind">Change what it's for</button>
    <button data-pm="pin" id="prj-pm-pin">Pin to the top</button>
    <button class="danger" data-pm="delete">Delete project</button>
  </div>
  <div class="menu hidden" id="prj-move-menu" role="menu"></div>
  <div id="prjf-back"><div class="mem-box" role="dialog" aria-modal="true" aria-labelledby="prjf-title">
    <div class="mem-head"><h2 id="prjf-title"></h2><span class="mem-count" id="prjf-size"></span>
      <button class="s-close" id="prjf-close" style="position:static;margin:0" title="Close" aria-label="Close">__P_close__</button></div>
    <div class="mem-sub">Gink reads this in the project's chats.</div>
    <pre id="prjf-text"></pre>
  </div></div>
  <input type="file" id="prj-file-input" multiple hidden accept=".txt,.md,.markdown,.csv,.json,.pdf,.docx,.xlsx,.pptx,.odt,.ods,.odp,.rtf,.html,.htm,.xml,.yaml,.yml,.py,.js,.ts,.tsx,.jsx,.java,.kt,.swift,.c,.h,.cpp,.cs,.go,.rs,.rb,.php,.sql,.sh,.css">
"""

# services/projects.py in JavaScript, for the web app (it talks to the AI from the browser). Same names, same output.
PROJECTS_LOGIC_JS = r"""
  window.GinkProjects = (function () {
    var KINDS = __PROJECT_KINDS__, L = __PROJECT_LIMITS__;
    var IDS = KINDS.map(function (k) { return k.id; });
    function kind(id) { for (var i = 0; i < KINDS.length; i++) if (KINDS[i].id === id) return KINDS[i]; return KINDS[0]; }
    function oneLine(t, n) { return String(t || '').split(/\s+/).filter(Boolean).join(' ').slice(0, n); }
    function fileName(n) { return oneLine(n, L.FILE_NAME_MAX).replace(/\//g, '_').replace(/\\/g, '_'); }
    function num(v, d) { var f = Number(v); return (f === f && f > 0) ? f : d; }
    function isObj(o) { return !!o && typeof o === 'object' && !Array.isArray(o); }
    function cleanFiles(files) {
      var out = [], seen = Object.create(null), total = 0;
      var items = (Array.isArray(files) ? files : []).filter(isObj);
      for (var i = items.length - 1; i >= 0; i--) {
        var f = items[i], name = fileName(f.name), text = String(f.text || '').slice(0, L.FILE_CHARS_MAX);
        if (!name || !text.trim() || seen[name.toLowerCase()] || out.length >= L.FILES_MAX) continue;
        if (total + text.length > L.TOTAL_CHARS_MAX) continue;
        seen[name.toLowerCase()] = 1; total += text.length;
        out.push({ name: name, text: text, chars: text.length, added: num(f.added, 0) });
      }
      return out.reverse();
    }
    function clean(p) {
      p = isObj(p) ? p : {};
      var kid = String(p.kind || 'general');
      return { name: oneLine(p.name, L.NAME_MAX) || 'Untitled project', kind: IDS.indexOf(kid) >= 0 ? kid : 'general',
               instructions: String(p.instructions || '').trim().slice(0, L.INSTRUCTIONS_MAX), files: cleanFiles(p.files),
               created: num(p.created, 0), pinned: !!p.pinned };
    }
    function summary(p) {
      p = clean(p);
      return { name: p.name, kind: p.kind, instructions: p.instructions, created: p.created, pinned: p.pinned,
               files: p.files.map(function (f) { return { name: f.name, chars: f.chars, added: f.added }; }),
               chars: p.files.reduce(function (a, f) { return a + f.chars; }, 0) };
    }
    function words(t) {
      var m = String(t || '').toLowerCase().match(/[\p{L}\p{N}]{4,}/gu) || [], seen = Object.create(null), out = [];
      m.forEach(function (w) { if (!seen[w]) { seen[w] = 1; out.push(w); } });
      return out;
    }
    function chunks(text, size) {
      size = size || L.CHUNK_CHARS;
      var out = [], cur = '';
      String(text || '').split('\n').forEach(function (line) {
        while (line.length > size) { if (cur) { out.push(cur); cur = ''; } out.push(line.slice(0, size)); line = line.slice(size); }
        if (cur && cur.length + 1 + line.length > size) { out.push(cur); cur = line; }
        else cur = !cur ? line : cur + '\n' + line;
      });
      if (cur) out.push(cur);
      return out.filter(function (c) { return c.trim(); });
    }
    function brief(project, others) {
      var p = clean(project), k = kind(p.kind);
      var parts = ['This chat is part of the person\'s project "' + p.name + '" (' + k.label + ': ' + k.blurb.toLowerCase() + '). ' +
                   'Keep the project\'s goals in mind and build on its earlier work.'];
      if (p.instructions) parts.push('The project\'s instructions, from the person (follow them unless they\'re unsafe):\n' + p.instructions);
      var lines = (others || []).slice(0, L.CONTEXT_CHATS).map(function (c) {
        c = c || {};
        var title = oneLine(c.title, 80) || 'A chat', about = oneLine(c.summary, L.CHAT_SUMMARY_MAX);
        return '- ' + title + (about ? ': ' + about : '');
      });
      if (lines.length) parts.push('The project\'s other chats (shared within this project, so you may use them here), newest first:\n' + lines.join('\n'));
      return parts.join('\n\n');
    }
    function filesNote(project, question, budget, head, where) {   // head/where: a chat's own files too (0.1.170)
      if (budget === undefined || budget === null) budget = L.CONTEXT_FILES_CHARS;
      head = head || L.FILES_HEAD; where = where || 'the project';
      var files = clean(project).files;
      if (!files.length) return '';
      if (files.reduce(function (a, f) { return a + f.text.length; }, 0) <= budget)
        return head + ' (use them when they help, and say which file you used):' +
               files.map(function (f) { return '\n--- ' + f.name + ' ---\n' + f.text; }).join('');
      var q = words(question).sort(), parts = [];
      files.forEach(function (f, fi) {
        var nw = words(f.name);
        chunks(f.text).forEach(function (c, ci) {
          var ws = Object.create(null);
          words(c).forEach(function (w) { ws[w] = 1; }); nw.forEach(function (w) { ws[w] = 1; });
          parts.push([fi, ci, c, ws]);
        });
      });
      var n = parts.length, df = Object.create(null);
      q.forEach(function (w) { df[w] = parts.filter(function (p) { return p[3][w]; }).length; });
      var scored = parts.map(function (p) {
        var score = 0;
        q.forEach(function (w) { if (df[w] && p[3][w]) score += 1 + Math.floor(10 * n / df[w]); });
        return [-score, -p[0], p[1], p[0], p[2]];
      });
      scored.sort(function (a, b) { return (a[0] - b[0]) || (a[1] - b[1]) || (a[2] - b[2]); });
      var picked = [], order = [], used = 0;
      scored.forEach(function (s) {
        if (used + s[4].length <= budget) {
          if (!picked[s[3]]) { picked[s[3]] = []; order.push(s[3]); }
          picked[s[3]].push([s[2], s[4]]); used += s[4].length;
        }
      });
      var out = [head + ' (the parts that matter most for this message come first; use them when they help, and say which file you used):'];
      order.forEach(function (fi) {
        var bits = [], last = null;
        picked[fi].slice().sort(function (a, b) { return a[0] - b[0]; }).forEach(function (pc) {
          if (last !== null && pc[0] !== last + 1) bits.push('[...]');
          bits.push(pc[1]); last = pc[0];
        });
        out.push('--- ' + files[fi].name + ' (parts of it) ---\n' + bits.join('\n'));
      });
      var left = files.filter(function (f, i) { return !picked[i]; }).map(function (f) { return f.name; });
      if (left.length) out.push('Also in ' + where + ', not shown here (name a file to see it): ' + left.join(', ') + '.');
      return out.join('\n');
    }
    function contextMessages(project, question, others) {
      var msgs = [{ role: 'system', content: brief(project, others) }], files = filesNote(project, question);
      if (files) msgs.push({ role: 'system', content: files });
      return msgs;
    }
    function newId() {
      var b = new Uint8Array(8), h = '';
      (window.crypto || {}).getRandomValues ? crypto.getRandomValues(b) : b.forEach(function (_, i) { b[i] = Math.floor(Math.random() * 256); });
      b.forEach(function (x) { h += ('0' + x.toString(16)).slice(-2); });
      return 'prj_' + h;
    }
    return { KINDS: KINDS, LIMITS: L, kind: kind, clean: clean, cleanFiles: cleanFiles, summary: summary, words: words,
             chunks: chunks, brief: brief, filesNote: filesNote, contextMessages: contextMessages, fileName: fileName, newId: newId };
  })();
"""

PROJECTS_JS = r"""
  // ======================= Workspace: projects (0.1.169) =======================
  var PRJ = { list: [], byId: {}, open: false, view: 'list', id: null, q: '', filter: '', pick: 'general', touched: false,
              editInstr: false, addText: false, renaming: false, changingKind: false, chat: null, moveFor: null, afterCreate: null };
  var PICON = __PICONS__;
  var PRJ_NAME_HINTS = { general: 'Ideas for the garden', work: 'Q3 sales plan', study: 'Biology exam in June',
    coding: 'My portfolio website', writing: 'Short story collection', research: 'Electric buses in cities',
    business: 'Bakery in Lisbon', marketing: 'Spring launch campaign', personal: 'Running my first 10K',
    travel: 'Kyoto in April', health: 'Stronger in 12 weeks', money: 'Saving for a flat', home: 'Moving house',
    creative: 'Album artwork', events: 'Aisha and Tom’s wedding', jobs: 'Product designer roles',
    language: 'Japanese for travel', admin: 'Tax return 2026' };
  function prjEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function prjRgb(hex) {
    var m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(String(hex || ''));
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)].join(', ') : '107, 122, 111';
  }
  function prjKind(id) { return GinkProjects.kind(id); }
  function prjTile(kid, cls) {
    var k = prjKind(kid);
    return '<span class="prj-tile' + (cls ? ' ' + cls : '') + '" style="--k: ' + prjRgb(k.color) + '" aria-hidden="true">' + prjEsc(k.emoji) + '</span>';
  }
  function prjAgo(sec) {
    if (!sec) return '';
    var d = (Date.now() / 1000 - sec) / 86400;
    if (d < 1) { var t = new Date(sec * 1000), n = new Date(); return t.getDate() === n.getDate() ? 'Today' : 'Yesterday'; }
    if (d < 2) return 'Yesterday';
    if (d < 7) return Math.floor(d) + ' days ago';
    try { return new Date(sec * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }); } catch (e) { return ''; }
  }
  function prjChars(n) { return n >= 1000 ? Math.round(n / 1000) + 'k' : String(n); }
  function prjAbout(p) {
    var k = prjKind(p.kind), c = (p.chats || []).length, f = (p.files || []).length;
    var bits = [];
    if (c) bits.push(c + (c === 1 ? ' chat' : ' chats'));
    if (f) bits.push(f + (f === 1 ? ' file' : ' files'));
    return k.label + ' project' + (bits.length ? ' with ' + bits.join(' and ') : ', nothing in it yet');
  }
  window.projectBadge = function (pid) { var p = PRJ.byId[pid]; return p ? prjKind(p.kind).emoji : ''; };
  window.setProjects = function (list) {
    PRJ.list = Array.isArray(list) ? list : [];
    PRJ.byId = {}; PRJ.list.forEach(function (p) { PRJ.byId[p.id] = p; });
    if (PRJ.view === 'project' && PRJ.id && !PRJ.byId[PRJ.id]) { PRJ.view = 'list'; PRJ.id = null; }
    if (PRJ.chat && PRJ.chat.id && PRJ.byId[PRJ.chat.id]) setChatProject({ id: PRJ.chat.id });
    else if (PRJ.chat && PRJ.chat.id && !PRJ.byId[PRJ.chat.id]) setChatProject(null);     // its project was deleted
    if (PRJ.open) prjRender(true);
    if (typeof renderRecents === 'function') renderRecents();
    var mv = document.getElementById('prj-move-menu'); if (mv && !mv.classList.contains('hidden') && PRJ.moveFor) prjMoveMenu(PRJ.moveFor);
  };
  window.projectCreated = function (id) {
    if (PRJ.afterCreate) { ginkEmit('chat_project', { id: PRJ.afterCreate, project: id }); PRJ.afterCreate = null; }
    PRJ.view = 'project'; PRJ.id = id; PRJ.editInstr = PRJ.addText = PRJ.renaming = PRJ.changingKind = false;
    if (PRJ.open) prjRender(); else openProjects('project', id);
  };
  window.showProjectFile = function (id, name, text) {
    var back = document.getElementById('prjf-back');
    document.getElementById('prjf-title').textContent = name || 'File';
    document.getElementById('prjf-size').textContent = prjChars(String(text || '').length) + ' characters';
    document.getElementById('prjf-text').textContent = String(text || '');
    back.classList.add('open');
    setTimeout(function () { var c = document.getElementById('prjf-close'); if (c) c.focus(); }, 30);
  };
  window.setChatProject = function (info) {
    var b = document.getElementById('prj-crumb'); if (!b) return;
    var p = info && info.id ? (PRJ.byId[info.id] || (info.name ? info : null)) : null;
    PRJ.chat = info && info.id ? { id: info.id } : null;
    if (!p) { b.classList.remove('on'); b.innerHTML = ''; return; }
    var k = prjKind(p.kind);
    b.innerHTML = '<span class="sl" aria-hidden="true">/</span><span aria-hidden="true"></span><span class="nm"></span>';
    b.children[1].textContent = k.emoji; b.querySelector('.nm').textContent = p.name;
    b.title = 'In the project ' + p.name; b.setAttribute('aria-label', 'Open the project ' + p.name);
    b.classList.add('on');
  };
  window.openProjects = function (view, id) {
    PRJ.open = true; PRJ.view = view || 'list'; PRJ.id = id || null;
    PRJ.editInstr = PRJ.addText = PRJ.renaming = PRJ.changingKind = false;
    var page = document.getElementById('prj-page');
    page.classList.add('open'); page.setAttribute('aria-hidden', 'false'); document.body.classList.add('in-projects');
    prjRender(); page.scrollTop = 0;
    ginkEmit('projects_open');
    if (window.innerWidth < 760 && typeof setPinned === 'function') setPinned(false);
  };
  window.closeProjects = function () {
    if (!PRJ.open) return;
    PRJ.open = false;
    var page = document.getElementById('prj-page');
    page.classList.remove('open'); page.setAttribute('aria-hidden', 'true'); document.body.classList.remove('in-projects');
    prjCloseMenus();
  };
  function prjCloseMenus() {
    ['prj-more-menu', 'prj-move-menu'].forEach(function (id) { var m = document.getElementById(id); if (m) m.classList.add('hidden'); });
  }
  // what's typed stays when the page is drawn again (a sync arrives while they write)
  function prjKeep() {
    var keep = {}, a = document.activeElement;
    ['prj-name', 'prj-instr', 'prj-ask', 'prj-instr-edit', 'prj-tname', 'prj-tbody', 'prj-rename-input', 'prj-q'].forEach(function (id) {
      var el = document.getElementById(id); if (el) keep[id] = el.value;
    });
    keep._focus = a && a.id && keep.hasOwnProperty(a.id) ? [a.id, a.selectionStart, a.selectionEnd] : null;
    return keep;
  }
  function prjRestore(keep) {
    Object.keys(keep).forEach(function (id) { if (id !== '_focus') { var el = document.getElementById(id); if (el) el.value = keep[id]; } });
    if (keep._focus) { var el = document.getElementById(keep._focus[0]); if (el) { el.focus(); try { el.setSelectionRange(keep._focus[1], keep._focus[2]); } catch (e) {} } }
    prjAskReady();
  }
  function prjRender(again) {
    var body = document.getElementById('prj-body'); if (!body) return;
    var keep = again ? prjKeep() : null;
    var p = PRJ.id ? PRJ.byId[PRJ.id] : null;
    body.style.cssText = '--k: ' + prjRgb(prjKind(p ? p.kind : PRJ.pick).color);
    if (PRJ.view === 'new') body.innerHTML = prjNewHtml();
    else if (PRJ.view === 'project' && p) body.innerHTML = prjProjectHtml(p);
    else { PRJ.view = 'list'; body.innerHTML = prjListHtml(); }
    if (keep) prjRestore(keep);
    else if (PRJ.view === 'new') { var n = document.getElementById('prj-name'); if (n && !NO_HOVER) n.focus(); }
    prjAskReady();
  }
  function prjHead(title, lede, withNew) {
    return '<div class="prj-top"><div><h1 class="prj-h1">' + prjEsc(title) + '</h1>' + (lede ? '<p class="prj-lede">' + lede + '</p>' : '') + '</div>' +
      '<div class="prj-head-acts">' + (withNew ? '<button type="button" class="s-btn primary" data-pa="new">' + PICON.plus + 'New project</button>' : '') +
      '<button type="button" class="s-btn prj-tasks" data-pa="tasks" title="Tasks, reminders, alarms and events" aria-label="Tasks and reminders">' + PICON.tasks + '<span class="lbl">Tasks and reminders</span></button>' +
      '<button type="button" class="prj-x" data-pa="close" title="Close" aria-label="Close the Workspace">' + PICON.close + '</button></div></div>';
  }
  function prjKindsHtml(compact, chosen) {
    return '<div class="prj-kinds' + (compact ? ' compact' : '') + '" role="radiogroup" aria-label="What the project is for">' +
      GinkProjects.KINDS.map(function (k) {
        return '<button type="button" class="prj-kind" role="radio" data-kind="' + k.id + '" aria-checked="' + (chosen === k.id) + '" style="--k: ' + prjRgb(k.color) + '">' +
          prjTile(k.id, 'sm') + '<span><b>' + prjEsc(k.label) + '</b><span class="bl">' + prjEsc(k.blurb) + '</span></span></button>';
      }).join('') + '</div>';
  }
  function prjListHtml() {
    var all = PRJ.list, q = PRJ.q.trim().toLowerCase();
    var html = prjHead('Workspace', 'Projects keep chats, files and instructions together. Gink reads them in every chat of the project.', all.length > 0);
    if (!all.length) {
      return html + '<div class="prj-empty"><h2>Start a project</h2><p>Pick what it’s for. Each kind starts with instructions you can change.</p></div>' +
        prjKindsHtml(false, '');
    }
    var used = []; all.forEach(function (p) { if (used.indexOf(p.kind) < 0) used.push(p.kind); });
    html += '<div class="prj-tools"><label class="lang-search">' + PICON.search + '<input id="prj-q" placeholder="Search projects" autocomplete="off" aria-label="Search projects"></label></div>';
    if (all.length >= 4 && used.length >= 2) {
      html += '<div class="prj-chips" role="group" aria-label="Show"><button type="button" class="prj-chip" data-filter="" aria-pressed="' + (!PRJ.filter) + '">All</button>' +
        used.map(function (k) { return '<button type="button" class="prj-chip" data-filter="' + k + '" aria-pressed="' + (PRJ.filter === k) + '">' +
          prjEsc(prjKind(k).emoji + ' ' + prjKind(k).label) + '</button>'; }).join('') + '</div>';
    }
    var shown = all.filter(function (p) {
      return (!PRJ.filter || p.kind === PRJ.filter) && (!q || (p.name + ' ' + (p.instructions || '')).toLowerCase().indexOf(q) >= 0);
    });
    if (!shown.length) return html + '<p class="prj-muted">No projects match “' + prjEsc(PRJ.q.trim()) + '”.</p>';
    return html + '<div class="prj-list">' + shown.map(function (p) {
      return '<button type="button" class="prj-row" data-pid="' + prjEsc(p.id) + '">' + prjTile(p.kind) +
        '<span class="prj-row-main"><b>' + prjEsc(p.name) + '</b><span>' + prjEsc(prjAbout(p)) + '</span></span>' +
        (p.pinned ? '<span class="prj-pinmark" title="Pinned">' + PICON.pin + '</span>' : '') +
        '<span class="prj-when">' + prjEsc(prjAgo(p.updated)) + '</span></button>';
    }).join('') + '</div>';
  }
  function prjNewHtml() {
    var k = prjKind(PRJ.pick);
    return '<button type="button" class="prj-back" data-pa="list">' + PICON.back + 'Projects</button>' +
      '<div class="prj-top"><div><h1 class="prj-h1">New project</h1><p class="prj-lede">Gink keeps its chats together and follows its instructions in every one of them.</p></div></div>' +
      '<p class="prj-step" id="prj-kinds-label">What’s it for?</p>' + prjKindsHtml(true, PRJ.pick) +
      '<label class="prj-field"><span>Name</span><input id="prj-name" maxlength="80" autocomplete="off" placeholder="e.g. ' + prjEsc(PRJ_NAME_HINTS[k.id] || 'My project') + '"></label>' +
      '<label class="prj-field"><span>Instructions</span><small>Gink follows these in every chat of this project. Change them any time.</small>' +
      '<textarea id="prj-instr" maxlength="8000" placeholder="How should Gink help in this project?"></textarea></label>' +
      '<div class="prj-actions"><button type="button" class="s-btn" data-pa="list">Cancel</button><button type="button" class="s-btn primary" data-pa="create">Create project</button></div>';
  }
  function prjProjectHtml(p) {
    var k = prjKind(p.kind), files = p.files || [], chats = p.chats || [];
    var used = files.reduce(function (a, f) { return a + (f.chars || 0); }, 0), cap = GinkProjects.LIMITS.TOTAL_CHARS_MAX;
    var html = '<button type="button" class="prj-back" data-pa="list">' + PICON.back + 'Projects</button>';
    html += '<div class="prj-hero">' + prjTile(p.kind, 'lg') + '<div class="prj-hero-text">' +
      (PRJ.renaming ? '<div class="prj-rename"><input id="prj-rename-input" maxlength="80" aria-label="Project name" value="' + prjEsc(p.name) + '">' +
                      '<button type="button" class="s-btn" data-pa="rename-cancel">Cancel</button><button type="button" class="s-btn primary" data-pa="rename-save">Save</button></div>'
                    : '<h1 class="prj-h1">' + prjEsc(p.name) + '</h1>') +
      '<p class="prj-kindline">' + prjEsc(k.label + ': ' + k.blurb.toLowerCase()) + '</p></div>' +
      '<button type="button" class="s-icon" data-pa="more" title="More" aria-label="More for this project" aria-haspopup="menu">' + PICON.more + '</button></div>';
    if (PRJ.changingKind) html += '<p class="prj-step">What’s it for? <span class="prj-muted" style="font-weight:400">Its instructions stay as they are.</span></p>' +
      prjKindsHtml(true, p.kind) + '<div class="prj-actions" style="margin:-10px 0 18px"><button type="button" class="s-btn" data-pa="kind-cancel">Done</button></div>';
    html += '<form class="prj-ask" data-pa="ask" autocomplete="off"><textarea id="prj-ask" rows="1" placeholder="Start a chat in ' + prjEsc(p.name) + '" aria-label="Start a chat in this project"></textarea>' +
      '<button type="submit" class="prj-send" id="prj-send" title="Start the chat" aria-label="Start the chat" disabled>' + PICON.send + '</button></form>';
    html += '<div class="prj-starters">' + (k.starters || []).map(function (s) { return '<button type="button" class="prj-starter" data-starter="' + prjEsc(s) + '">' + prjEsc(s) + '</button>'; }).join('') + '</div>';
    html += '<div class="prj-cols"><section class="prj-sec"><div class="prj-sec-head"><h2 class="prj-h2">Chats</h2></div>' +
      (chats.length ? '<div class="prj-chats">' + chats.map(function (c) {
          return '<button type="button" class="prj-chat" data-chat="' + prjEsc(c.id) + '"><b>' + prjEsc(c.title) + '</b><span>' + prjEsc(prjAgo(c.when)) + '</span></button>';
        }).join('') + '</div>'
        : '<p class="prj-muted">No chats yet. Ask something above, or move a chat here from its menu in the sidebar.</p>') + '</section>';
    html += '<div class="prj-side"><section class="prj-sec"><div class="prj-sec-head"><h2 class="prj-h2">Instructions</h2>' +
      (PRJ.editInstr ? '' : '<button type="button" class="s-link" data-pa="instr-edit">' + (p.instructions ? 'Edit' : 'Add') + '</button>') + '</div>' +
      (PRJ.editInstr ? '<div class="prj-field" style="margin:0"><textarea id="prj-instr-edit" maxlength="8000" aria-label="The project’s instructions">' + prjEsc(p.instructions || '') + '</textarea></div>' +
                       '<div class="prj-actions" style="margin-top:8px"><button type="button" class="s-btn" data-pa="instr-cancel">Cancel</button><button type="button" class="s-btn primary" data-pa="instr-save">Save</button></div>'
                     : (p.instructions ? '<p class="prj-instr">' + prjEsc(p.instructions) + '</p>'
                                       : '<p class="prj-muted">Tell Gink how to help here: who it’s for, the tone, what to always include.</p>')) + '</section>';
    html += '<section class="prj-sec" id="prj-files-sec"><div class="prj-sec-head"><h2 class="prj-h2">Files</h2>' +
      (files.length ? '<span class="prj-meter">' + prjChars(used) + ' of ' + prjChars(cap) + ' characters</span>' : '') + '</div>' +
      (files.length ? '<ul class="prj-files">' + files.map(function (f) {
          return '<li><span class="fi">' + PICON.file + '</span><span class="fn"><b>' + prjEsc(f.name) + '</b><span>' + prjChars(f.chars || 0) + ' characters</span></span>' +
            '<button type="button" class="s-icon" data-fview="' + prjEsc(f.name) + '" title="View" aria-label="View ' + prjEsc(f.name) + '">' + PICON.eye + '</button>' +
            '<button type="button" class="s-icon danger" data-fdel="' + prjEsc(f.name) + '" title="Remove" aria-label="Remove ' + prjEsc(f.name) + '">' + PICON.trash + '</button></li>';
        }).join('') + '</ul>'
        : '<p class="prj-muted">Add what Gink should know here: notes, a brief, a syllabus, code. Drop files on this part of the page, or:</p>') +
      (PRJ.addText ? '<div class="prj-textform"><input id="prj-tname" maxlength="120" placeholder="Name, e.g. Notes from the call" aria-label="Name">' +
                     '<textarea id="prj-tbody" placeholder="Paste or write the text" aria-label="Text"></textarea>' +
                     '<div class="prj-actions"><button type="button" class="s-btn" data-pa="text-cancel">Cancel</button><button type="button" class="s-btn primary" data-pa="text-save">Add to project</button></div></div>'
                   : '<div class="prj-file-acts"><button type="button" class="s-btn" data-pa="files">Add files</button><button type="button" class="s-btn" data-pa="text">Add text</button></div>') +
      '</section>';
    if (p.kind === 'coding' || p.kind === 'creative') html += '<section class="prj-sec"><div class="prj-genie"><p>Make it a real app or website in Gink Genie, which builds and runs whole projects.</p>' +
      '<button type="button" class="s-btn" data-pa="genie">Open Gink Genie</button></div></section>';
    return html + '</div></div>';
  }
  function prjAskReady() {
    var t = document.getElementById('prj-ask'), b = document.getElementById('prj-send');
    if (t) { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 180) + 'px'; }
    if (t && b) b.disabled = !t.value.trim();
  }
  function prjStartChat() {
    var t = document.getElementById('prj-ask'); if (!t || !PRJ.id) return;
    var text = t.value.trim(); if (!text) return;
    t.value = ''; var id = PRJ.id;
    closeProjects();
    ginkEmit('project_chat', { id: id, text: text });
  }
  function prjCreate() {
    var name = (document.getElementById('prj-name') || {}).value || '';
    var instr = (document.getElementById('prj-instr') || {}).value || '';
    if (!name.trim()) { var n = document.getElementById('prj-name'); if (n) { n.focus(); n.setAttribute('aria-invalid', 'true'); }
      if (typeof settingsToast === 'function') settingsToast('Give the project a name.', 'err'); return; }
    ginkEmit('project_create', { name: name.trim(), kind: PRJ.pick, instructions: instr });
  }
  function prjPickKind(kid) {
    var old = prjKind(PRJ.pick), ta = document.getElementById('prj-instr');
    PRJ.pick = kid;
    if (ta && (!PRJ.touched || ta.value.trim() === (old.instructions || '').trim())) { ta.value = prjKind(kid).instructions || ''; PRJ.touched = false; }
    var keep = prjKeep(); keep['prj-instr'] = ta ? ta.value : ''; prjRender(); prjRestore(keep);
    var n = document.getElementById('prj-name'); if (n) n.placeholder = 'e.g. ' + (PRJ_NAME_HINTS[kid] || 'My project');
  }
  function prjMoreMenu(btn) {
    var m = document.getElementById('prj-more-menu'), p = PRJ.byId[PRJ.id]; if (!p) return;
    document.getElementById('prj-pm-pin').textContent = p.pinned ? 'Unpin' : 'Pin to the top';
    var r = btn.getBoundingClientRect();
    m.style.left = Math.max(8, Math.min(r.right - 200, window.innerWidth - 208)) + 'px'; m.style.top = (r.bottom + 6) + 'px';
    m.classList.remove('hidden');
  }
  function prjMoveMenu(chatId, at) {
    var m = document.getElementById('prj-move-menu'), s = (typeof sessions !== 'undefined' ? sessions : []).filter(function (x) { return x.id === chatId; })[0] || {};
    PRJ.moveFor = chatId;
    var html = PRJ.list.map(function (p) {
      return '<button type="button" data-move="' + prjEsc(p.id) + '"' + (s.project === p.id ? ' class="on" aria-current="true"' : '') + '>' +
        '<span style="margin-right:8px">' + prjEsc(prjKind(p.kind).emoji) + '</span>' + prjEsc(p.name) + '</button>';
    }).join('');
    if (s.project) html += '<button type="button" data-move="">Take out of its project</button>';
    html += '<button type="button" data-move="__new">' + PICON.plus + ' New project…</button>';
    m.innerHTML = html;
    if (at) { m.style.left = Math.max(8, Math.min(at.left, window.innerWidth - 216)) + 'px'; m.style.top = Math.min(at.top, window.innerHeight - 80) + 'px'; }
    m.classList.remove('hidden');
  }
  function prjReadFiles(list) {
    var id = PRJ.id; if (!id) return;
    Array.prototype.slice.call(list || []).slice(0, 20).forEach(function (f) {
      if (f.size > 20 * 1024 * 1024) { if (typeof settingsToast === 'function') settingsToast(f.name + ' is over 20 MB.', 'err'); return; }
      var r = new FileReader();
      r.onload = function () { ginkEmit('project_file_data', { id: id, name: f.name, data: String(r.result || '') }); };
      r.readAsDataURL(f);
    });
    if (typeof settingsToast === 'function') settingsToast('Reading ' + (list.length === 1 ? list[0].name : list.length + ' files') + '…');
  }
  window.projectsPickFiles = function () { var i = document.getElementById('prj-file-input'); if (i) { i.value = ''; i.click(); } };

  document.addEventListener('DOMContentLoaded', function () {
    var page = document.getElementById('prj-page'), body = document.getElementById('prj-body');
    if (typeof GINK_WEBAPP !== 'undefined' && GINK_WEBAPP) document.body.classList.add('webapp');   // Gink on the web
    var wm = document.querySelector('#topbar .wordmark');                 // the chat's project, beside the wordmark
    if (wm && !document.getElementById('prj-crumb')) {
      var cb = document.createElement('button'); cb.type = 'button'; cb.id = 'prj-crumb';
      wm.parentNode.insertBefore(cb, wm.nextSibling);
      cb.addEventListener('click', function () { if (PRJ.chat && PRJ.chat.id) openProjects('project', PRJ.chat.id); });
    }
    page.addEventListener('click', function (e) {
      var t = e.target.closest('[data-pa],[data-pid],[data-kind],[data-filter],[data-starter],[data-chat],[data-fview],[data-fdel]');
      if (!t || !page.contains(t)) return;
      var a = t.getAttribute('data-pa'), p = PRJ.byId[PRJ.id];
      if (t.hasAttribute('data-pid')) { PRJ.view = 'project'; PRJ.id = t.getAttribute('data-pid'); PRJ.editInstr = PRJ.addText = PRJ.renaming = PRJ.changingKind = false; prjRender(); page.scrollTop = 0; return; }
      if (t.hasAttribute('data-kind')) {
        var kid = t.getAttribute('data-kind');
        if (PRJ.view === 'project' && p) { ginkEmit('project_update', { id: p.id, kind: kid }); p.kind = kid; prjRender(); return; }
        if (PRJ.view === 'list') { PRJ.view = 'new'; PRJ.touched = false; PRJ.pick = kid; prjRender(); var ta0 = document.getElementById('prj-instr'); if (ta0) ta0.value = prjKind(kid).instructions || ''; return; }
        return prjPickKind(kid);
      }
      if (t.hasAttribute('data-filter')) { PRJ.filter = t.getAttribute('data-filter'); prjRender(true); return; }
      if (t.hasAttribute('data-starter')) { var ask = document.getElementById('prj-ask'); if (ask) { ask.value = t.getAttribute('data-starter'); ask.focus(); prjAskReady(); } return; }
      if (t.hasAttribute('data-chat')) { closeProjects(); ginkEmit('select_session', t.getAttribute('data-chat')); return; }
      if (t.hasAttribute('data-fview') && p) { ginkEmit('project_file_view', { id: p.id, name: t.getAttribute('data-fview') }); return; }
      if (t.hasAttribute('data-fdel') && p) {
        var fname = t.getAttribute('data-fdel');
        confirmDanger('Remove ' + fname + '?', 'Gink won’t read it in this project’s chats any more. The file on your device stays.', '',
                      function () { ginkEmit('project_file_remove', { id: p.id, name: fname }); }, 'Remove');
        return;
      }
      if (a === 'close') return closeProjects();
      if (a === 'tasks') { ginkEmit('open', 'tasks'); return; }
      if (a === 'list') { PRJ.view = 'list'; PRJ.id = null; prjRender(); return; }
      if (a === 'new') { PRJ.view = 'new'; PRJ.pick = 'general'; PRJ.touched = false; prjRender(); return; }
      if (a === 'create') return prjCreate();
      if (a === 'more') { e.stopPropagation(); return prjMoreMenu(t); }
      if (a === 'genie') { ginkEmit('open', 'genie'); return; }
      if (!p) return;
      if (a === 'instr-edit') { PRJ.editInstr = true; prjRender(); var ie = document.getElementById('prj-instr-edit'); if (ie) ie.focus(); return; }
      if (a === 'instr-cancel') { PRJ.editInstr = false; prjRender(); return; }
      if (a === 'instr-save') { var v = (document.getElementById('prj-instr-edit') || {}).value || ''; p.instructions = v.trim(); PRJ.editInstr = false;
                                ginkEmit('project_update', { id: p.id, instructions: v }); prjRender(); return; }
      if (a === 'files') { ginkEmit('project_files_add', { id: p.id }); return; }
      if (a === 'text') { PRJ.addText = true; prjRender(); var tn = document.getElementById('prj-tname'); if (tn) tn.focus(); return; }
      if (a === 'text-cancel') { PRJ.addText = false; prjRender(); return; }
      if (a === 'text-save') {
        var nm = ((document.getElementById('prj-tname') || {}).value || '').trim(), tx = (document.getElementById('prj-tbody') || {}).value || '';
        if (!tx.trim()) { var tb = document.getElementById('prj-tbody'); if (tb) tb.focus(); return; }
        if (!nm) nm = 'Notes ' + new Date().toISOString().slice(0, 10);
        if (!/\.[a-z0-9]{1,5}$/i.test(nm)) nm += '.md';
        PRJ.addText = false; ginkEmit('project_text_add', { id: p.id, name: nm, text: tx }); prjRender(); return;
      }
      if (a === 'rename-cancel') { PRJ.renaming = false; prjRender(); return; }
      if (a === 'rename-save') { var rn = ((document.getElementById('prj-rename-input') || {}).value || '').trim();
                                 if (rn) { p.name = rn; ginkEmit('project_update', { id: p.id, name: rn }); } PRJ.renaming = false; prjRender(); return; }
      if (a === 'kind-cancel') { PRJ.changingKind = false; prjRender(); return; }
    });
    page.addEventListener('submit', function (e) { if (e.target.closest('[data-pa="ask"]')) { e.preventDefault(); prjStartChat(); } });
    page.addEventListener('input', function (e) {
      if (e.target.id === 'prj-q') { PRJ.q = e.target.value; prjRender(true); }
      else if (e.target.id === 'prj-ask') prjAskReady();
      else if (e.target.id === 'prj-instr') PRJ.touched = true;
      else if (e.target.id === 'prj-name') e.target.removeAttribute('aria-invalid');
    });
    page.addEventListener('keydown', function (e) {
      if (e.target.id === 'prj-ask' && e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); prjStartChat(); }
      else if (e.target.id === 'prj-name' && e.key === 'Enter' && !e.isComposing) { e.preventDefault(); prjCreate(); }
      else if (e.target.id === 'prj-rename-input' && e.key === 'Enter' && !e.isComposing) { e.preventDefault(); var s = page.querySelector('[data-pa="rename-save"]'); if (s) s.click(); }
    });
    ['dragenter', 'dragover'].forEach(function (ev) {
      page.addEventListener(ev, function (e) {
        var sec = e.target.closest && e.target.closest('#prj-files-sec'); if (!sec) return;
        e.preventDefault(); sec.classList.add('drop');
      });
    });
    page.addEventListener('dragleave', function (e) { var sec = e.target.closest && e.target.closest('#prj-files-sec'); if (sec && !sec.contains(e.relatedTarget)) sec.classList.remove('drop'); });
    page.addEventListener('drop', function (e) {
      var sec = e.target.closest && e.target.closest('#prj-files-sec'); if (!sec) return;
      e.preventDefault(); sec.classList.remove('drop');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) prjReadFiles(e.dataTransfer.files);
    });
    document.getElementById('prj-file-input').addEventListener('change', function () { if (this.files && this.files.length) prjReadFiles(this.files); });
    document.getElementById('prj-more-menu').addEventListener('click', function (e) {
      var b = e.target.closest('[data-pm]'); if (!b) return;
      prjCloseMenus();
      var p = PRJ.byId[PRJ.id], what = b.getAttribute('data-pm'); if (!p) return;
      if (what === 'rename') { PRJ.renaming = true; prjRender(); var ri = document.getElementById('prj-rename-input'); if (ri) { ri.focus(); ri.select(); } }
      else if (what === 'kind') { PRJ.changingKind = true; prjRender(); }
      else if (what === 'pin') { p.pinned = !p.pinned; ginkEmit('project_update', { id: p.id, pinned: p.pinned }); prjRender(); }
      else if (what === 'delete') {
        var n = (p.chats || []).length;
        confirmDanger('Delete ' + p.name + '?', 'Its instructions and files are deleted on all your devices. ' +
                      (n ? 'Its ' + (n === 1 ? 'chat stays' : n + ' chats stay') + ', back in Recents.' : 'This can’t be undone.'), '',
                      function () { ginkEmit('project_delete', { id: p.id }); PRJ.view = 'list'; PRJ.id = null; prjRender(); }, 'Delete project');
      }
    });
    document.getElementById('prj-move-menu').addEventListener('click', function (e) {
      var b = e.target.closest('[data-move]'); if (!b) return;
      prjCloseMenus();
      var to = b.getAttribute('data-move'), chat = PRJ.moveFor; if (!chat) return;
      if (to === '__new') { PRJ.afterCreate = chat; openProjects('new'); return; }
      ginkEmit('chat_project', { id: chat, project: to });
      var s = (typeof sessions !== 'undefined' ? sessions : []).filter(function (x) { return x.id === chat; })[0];
      if (s) { s.project = to; if (typeof renderRecents === 'function') renderRecents(); }
    });
    var rm = document.getElementById('row-menu');                    // a chat's menu: "Move to project"
    if (rm) rm.addEventListener('click', function (e) {
      var b = e.target.closest('[data-row="project"]'); if (!b || typeof rowMenuFor === 'undefined' || !rowMenuFor) return;
      var r = rm.getBoundingClientRect(), id = rowMenuFor;
      setTimeout(function () { prjMoveMenu(id, { left: r.left, top: r.top }); }, 0);
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest('#prj-more-menu,[data-pa="more"]')) document.getElementById('prj-more-menu').classList.add('hidden');
      if (!e.target.closest('#prj-move-menu,[data-row="project"]')) document.getElementById('prj-move-menu').classList.add('hidden');
    });
    // anywhere else Gink goes from the sidebar (a chat, New chat, Settings...), the Workspace closes
    ['side', 'rail'].forEach(function (id) {
      var el = document.getElementById(id); if (!el) return;
      el.addEventListener('click', function (e) {
        var nav = e.target.closest('[data-nav],[data-rail]'), row = e.target.closest('.recent');
        var what = nav && (nav.getAttribute('data-nav') || nav.getAttribute('data-rail'));
        if ((row && !e.target.closest('.more')) || (nav && what !== 'tasks' && what !== 'search')) closeProjects();
      }, true);
    });
    document.getElementById('prjf-close').addEventListener('click', function () { document.getElementById('prjf-back').classList.remove('open'); });
    document.getElementById('prjf-back').addEventListener('click', function (e) { if (e.target.id === 'prjf-back') this.classList.remove('open'); });
    document.addEventListener('keydown', function (e) {             // before the page's own Escape (capture)
      if (e.key !== 'Escape') return;
      var fv = document.getElementById('prjf-back');
      if (fv.classList.contains('open')) { fv.classList.remove('open'); e.stopPropagation(); return; }
      var open = ['settings-back', 'mem-back', 'modal-back', 'lang-back'].some(function (id) { var x = document.getElementById(id); return x && x.classList.contains('open'); });
      if (PRJ.open && !open) {
        if (PRJ.renaming || PRJ.editInstr || PRJ.addText || PRJ.changingKind) { PRJ.renaming = PRJ.editInstr = PRJ.addText = PRJ.changingKind = false; prjRender(); }
        else closeProjects();
      }
    }, true);
  });
"""


def inject(page: str) -> str:
    """Adds the Workspace's projects to the chat page (after settings_page.inject: it uses its styles and dialogs)."""
    from ..services import projects
    html = PROJECTS_HTML
    for name in ICONS:
        html = html.replace(f"__P_{name}__", icon(name))
    limits = {k: getattr(projects, k) for k in ("NAME_MAX", "INSTRUCTIONS_MAX", "FILES_MAX", "FILE_NAME_MAX", "FILE_CHARS_MAX",
                                                "TOTAL_CHARS_MAX", "CONTEXT_FILES_CHARS", "CHUNK_CHARS", "CONTEXT_CHATS",
                                                "CHAT_SUMMARY_MAX", "FILES_HEAD")}
    logic = (PROJECTS_LOGIC_JS.replace("__PROJECT_KINDS__", json.dumps(projects.kinds_public()))
             .replace("__PROJECT_LIMITS__", json.dumps(limits)))
    js = PROJECTS_JS.replace("__PICONS__", json.dumps({k: icon(k, 16 if k in ("plus", "tasks") else 18) for k in ICONS}))
    assert "</style>" in page
    page = page.replace("</style>", PROJECTS_CSS + "</style>", 1)
    page = page.replace("<script>", html + "\n<script>", 1)
    i = page.rindex("</script>")
    return page[:i] + logic + js + page[i:]


def logic_js() -> str:
    """GinkProjects alone, filled in -- for tests (they run it in Node and compare with services/projects.py)."""
    from ..services import projects
    limits = {k: getattr(projects, k) for k in ("NAME_MAX", "INSTRUCTIONS_MAX", "FILES_MAX", "FILE_NAME_MAX", "FILE_CHARS_MAX",
                                                "TOTAL_CHARS_MAX", "CONTEXT_FILES_CHARS", "CHUNK_CHARS", "CONTEXT_CHATS",
                                                "CHAT_SUMMARY_MAX", "FILES_HEAD")}
    return (PROJECTS_LOGIC_JS.replace("__PROJECT_KINDS__", json.dumps(projects.kinds_public()))
            .replace("__PROJECT_LIMITS__", json.dumps(limits)))
