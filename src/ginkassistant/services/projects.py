"""
Projects (0.1.169): the Workspace's folders for your work. A project has a name, a kind (work, study, coding,
travel, a business...), instructions Gink follows in every chat of the project, files it reads, and its chats.

- In the apps: ProjectStore (projects.db in the app's folder), synced to your account as kind "projects" like
  memories (services/sync.py). A chat belongs to a project through its own "project" field (services/history.py).
- On the web: webapp/bridge.js keeps W.projects with the same rules (KINDS, clean, brief, files_note) -- tests run
  both on the same projects and compare.
- On Gink's server: the Developer API's /v1/projects, and a project's context for /v1/chat/completions and agents.

What the AI gets in a project's chat (context_messages): a brief -- the project's name and kind, its instructions,
what its other chats are about (their chat memory) -- and its files. When the files are longer than one chat can
read, the parts that matter most for this message go (files split into parts, ranked by the words they share with
the message, rarer words counting more), then the names of the rest. The files message starts with FILES_HEAD, so
context_fit can shorten it further when a model's limit is small (its most relevant parts stay: they come first).

No dependencies: shared by the apps, the web app's server and the server image.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from typing import Iterable, List, Optional

# id, label, emoji, colour, what it's for, instructions to start from, three things to ask
KINDS = [
    ("general", "General", "\U0001F4C1", "#6B7A6F", "Anything you want to keep together",
     "", ["Summarise what we have so far", "What should I do next?", "Make a checklist for this"]),
    ("work", "Work", "\U0001F4BC", "#3B5BDB", "Meetings, plans, reports and emails",
     "Help me with my work in this project. Be clear and practical, use short bullet points for plans and summaries, "
     "and keep a professional tone.",
     ["Draft an agenda for our next meeting", "Turn my notes into a short report", "Write a polite follow-up email"]),
    ("study", "School and study", "\U0001F393", "#7048E8", "Courses, revision and homework help",
     "I'm studying in this project. Explain step by step with simple examples, check my understanding with one "
     "question at the end, and make revision notes when I ask.",
     ["Explain the main ideas simply", "Make a two-week revision plan", "Quiz me on what we covered"]),
    ("coding", "Coding", "\U0001F4BB", "#0C8599", "Apps, websites, scripts and bugs",
     "Help me build software in this project. Give complete, working code with the file name on top, explain your "
     "choices briefly, and say how to run and test it.",
     ["Plan the structure of the app", "Why does this code fail?", "Write tests for this function"]),
    ("writing", "Writing", "✍️", "#C2255C", "Stories, articles, posts and editing",
     "Help me write in this project. Keep my voice and style, suggest concrete improvements, and show changes "
     "clearly when you edit my text.",
     ["Give me five title ideas", "Edit this paragraph for clarity", "Outline the next piece"]),
    ("research", "Research", "\U0001F52C", "#1971C2", "Questions, sources and findings",
     "Research carefully in this project: use several reliable sources, say where each fact comes from, separate "
     "what's certain from what isn't, and keep a running list of findings.",
     ["Find the latest data on this topic", "Compare these two studies", "Summarise the findings so far"]),
    ("business", "Business", "\U0001F4C8", "#2F9E44", "A shop, a startup, clients and plans",
     "Help me run my business in this project. Think about customers, costs and next steps, use numbers where you "
     "can, and keep advice practical for a small business.",
     ["Write a one-page business plan", "Help me price what I sell", "Draft a message to a new client"]),
    ("marketing", "Marketing and social", "\U0001F4E3", "#E8590C", "Posts, campaigns and your brand",
     "Help me with marketing in this project. Match my brand's voice, keep posts short and lively, and suggest the "
     "best time and place to share them.",
     ["Write a week of Instagram posts", "Ideas for a launch campaign", "Make my product description catchier"]),
    ("personal", "Personal", "\U0001F331", "#5C940D", "Goals, habits and life plans",
     "Help me with this personal project. Be warm and encouraging, keep plans realistic, and break big goals into "
     "small steps.", ["Help me set three goals for this month", "Build a morning routine", "Track my progress"]),
    ("travel", "Travel", "✈️", "#0B7285", "Trips, bookings and things to see",
     "Help me plan travel in this project. Suggest real places with practical details (times, costs, how to get "
     "there), and keep the plan easy to follow day by day.",
     ["Plan the days of this trip", "What should I pack?", "Make a budget for this trip"]),
    ("health", "Health and fitness", "\U0001F4AA", "#D6336C", "Workouts, meals and sleep",
     "Help me with health and fitness in this project. Give safe, realistic advice, suggest small steps, and remind "
     "me to see a doctor for anything medical.",
     ["Make a 20-minute home workout", "Plan healthy meals for a week", "Help me sleep better"]),
    ("money", "Money and budget", "\U0001F4B0", "#F08C00", "Budgets, savings and spending",
     "Help me with money in this project. Use clear numbers and tables, explain choices simply, and say when I "
     "should ask a financial adviser.",
     ["Make a monthly budget", "How can I save 10% more?", "Compare two options for me"]),
    ("home", "Home and family", "\U0001F3E0", "#AE3EC9", "Family plans, chores and the house",
     "Help me with home and family life in this project. Keep plans simple and fair for everyone, and make "
     "checklists I can share.", ["Plan the family's week", "Make a chores rota for the kids", "Ideas for a birthday party at home"]),
    ("creative", "Creative and design", "\U0001F3A8", "#9C36B5", "Art, music, video and design ideas",
     "Be a creative partner in this project. Offer bold, varied ideas, build on mine, and describe visuals "
     "precisely.", ["Give me ideas for a poster", "Write a chorus for a song", "Plan a short video"]),
    ("events", "Events", "\U0001F389", "#F03E3E", "Weddings, parties, meetings and trips together",
     "Help me organise an event in this project. Keep a timeline, a guest list and a budget, and remind me what's "
     "still open.", ["Make a timeline for the day", "Make a guest list", "Plan the budget"]),
    ("jobs", "Job search", "\U0001F9ED", "#1098AD", "CVs, applications and interviews",
     "Help me find a job in this project. Tailor my CV and letters to each role, keep them honest and concise, and "
     "prepare me for interviews.", ["Improve my CV for this job", "Write a cover letter", "Practise interview questions with me"]),
    ("language", "Language learning", "\U0001F5E3️", "#4263EB", "Practice, vocabulary and conversation",
     "Help me learn a language in this project. Speak simply, correct my mistakes gently with the right version, and "
     "give me a few new words each time.",
     ["Teach me 10 useful phrases", "Correct my paragraph", "Let's practise a conversation"]),
    ("admin", "Admin and paperwork", "\U0001F4C4", "#495057", "Forms, letters, deadlines and documents",
     "Help me with paperwork in this project. Explain forms in plain words, draft clear letters, and keep track of "
     "deadlines and documents I need.", ["Explain this form", "Write a letter to my landlord", "List the documents I need"]),
]
KIND_IDS = [k[0] for k in KINDS]

NAME_MAX = 80
INSTRUCTIONS_MAX = 8000
FILES_MAX = 40
FILE_NAME_MAX = 120
FILE_CHARS_MAX = 300_000              # one file's text
TOTAL_CHARS_MAX = 600_000             # all of a project's files (the synced project stays under the server's 2 MB)
CONTEXT_FILES_CHARS = 24_000          # how much of the files one message's AI reads (context_fit may give less)
CHUNK_CHARS = 1500                    # the parts files are split into when they don't all fit
CONTEXT_CHATS = 8                     # other chats of the project the AI hears about
CHAT_SUMMARY_MAX = 300
FILES_HEAD = "Files in the project"   # context_fit.PROJECT_FILES_HEAD: the message it may shorten

ID_RE = re.compile(r"^prj_[0-9a-f]{16}$")


def kind(kid: str) -> dict:
    for k in KINDS:
        if k[0] == kid:
            return {"id": k[0], "label": k[1], "emoji": k[2], "color": k[3], "blurb": k[4], "instructions": k[5],
                    "starters": list(k[6])}
    return kind("general")


def kinds_public() -> List[dict]:
    return [kind(k) for k in KIND_IDS]


def new_id() -> str:
    return "prj_" + uuid.uuid4().hex[:16]


def _one_line(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def file_name(name) -> str:
    return _one_line(name, FILE_NAME_MAX).replace("/", "_").replace("\\", "_")


def _num(v, default: float) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if f == f and f > 0 else default            # NaN and 0 -> the default


def clean_files(files) -> List[dict]:
    """[{"name", "text", "chars", "added"}]: names unique (a later file of the same name replaces the earlier one),
    each file and all of them together within the limits (files that don't fit are left out, newest kept first)."""
    out, seen, total = [], set(), 0
    items = [f for f in (files if isinstance(files, list) else []) if isinstance(f, dict)]
    for f in reversed(items):
        name, text = file_name(f.get("name")), str(f.get("text") or "")[:FILE_CHARS_MAX]
        if not name or not text.strip() or name.lower() in seen or len(out) >= FILES_MAX:
            continue
        if total + len(text) > TOTAL_CHARS_MAX:
            continue
        seen.add(name.lower())
        total += len(text)
        out.append({"name": name, "text": text, "chars": len(text), "added": _num(f.get("added"), 0.0)})
    return out[::-1]


def clean(payload) -> dict:
    """A project as it's stored and synced: every field, in its limits."""
    p = payload if isinstance(payload, dict) else {}
    kid = str(p.get("kind") or "general")
    return {"name": _one_line(p.get("name"), NAME_MAX) or "Untitled project",
            "kind": kid if kid in KIND_IDS else "general",
            "instructions": str(p.get("instructions") or "").strip()[:INSTRUCTIONS_MAX],
            "files": clean_files(p.get("files")),
            "created": _num(p.get("created"), 0.0), "pinned": bool(p.get("pinned"))}


def summary(project: dict) -> dict:
    """A project without its files' text (lists, the page, the API's list): what's in it and how big."""
    p = clean(project)
    return {"name": p["name"], "kind": p["kind"], "instructions": p["instructions"], "created": p["created"],
            "pinned": p["pinned"], "files": [{"name": f["name"], "chars": f["chars"], "added": f["added"]} for f in p["files"]],
            "chars": sum(f["chars"] for f in p["files"])}


# ------------------------------------------------------------------ what the AI reads
def words(text) -> set:
    """Words of four letters or more, lower case (the web app: /[\\p{L}\\p{N}]{4,}/gu)."""
    return set(re.findall(r"[^\W_]{4,}", str(text or "").lower()))


def chunks(text: str, size: int = CHUNK_CHARS) -> List[str]:
    """A file in parts of about `size` characters, cut at line ends (a longer line is cut where it must be)."""
    out, cur = [], ""
    for line in str(text or "").split("\n"):
        while len(line) > size:
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:size])
            line = line[size:]
        if cur and len(cur) + 1 + len(line) > size:
            out.append(cur)
            cur = line
        else:
            cur = line if not cur else cur + "\n" + line
    if cur:
        out.append(cur)
    return [c for c in out if c.strip()]


def brief(project: dict, other_chats: Iterable[dict] = ()) -> str:
    """The project's name, kind and instructions, and its other chats: [{"title", "summary"}], newest first."""
    p = clean(project)
    k = kind(p["kind"])
    parts = [f"This chat is part of the person's project \"{p['name']}\" ({k['label']}: {k['blurb'].lower()}). "
             "Keep the project's goals in mind and build on its earlier work."]
    if p["instructions"]:
        parts.append("The project's instructions, from the person (follow them unless they're unsafe):\n" + p["instructions"])
    lines = []
    for c in list(other_chats)[:CONTEXT_CHATS]:
        title = _one_line((c or {}).get("title"), 80) or "A chat"
        about = _one_line((c or {}).get("summary"), CHAT_SUMMARY_MAX)
        lines.append(f"- {title}" + (f": {about}" if about else ""))
    if lines:
        parts.append("The project's other chats (shared within this project, so you may use them here), newest first:\n"
                     + "\n".join(lines))
    return "\n\n".join(parts)


def files_note(project: dict, question: str = "", budget: int = CONTEXT_FILES_CHARS, head: str = FILES_HEAD,
               where: str = "the project") -> str:
    """The project's files for this message ("" when it has none): whole when they fit, else the parts that matter
    most for the question (see the module's docstring). Starts with `head` (FILES_HEAD). The files kept with a chat
    use it too (0.1.170: head chat_reader.FILES_HEAD, where "this chat")."""
    files = clean(project)["files"]
    if not files:
        return ""
    if sum(len(f["text"]) for f in files) <= budget:
        return (head + " (use them when they help, and say which file you used):" +
                "".join(f"\n--- {f['name']} ---\n{f['text']}" for f in files))
    q = sorted(words(question))
    parts = []                                   # (file index, part index, text, its words)
    for fi, f in enumerate(files):
        name_words = words(f["name"])
        for ci, c in enumerate(chunks(f["text"])):
            parts.append((fi, ci, c, words(c) | name_words))
    n = len(parts)
    df = {w: sum(1 for p in parts if w in p[3]) for w in q}
    scored = []
    for fi, ci, c, ws in parts:
        score = sum(1 + (10 * n) // df[w] for w in q if df[w] and w in ws)
        scored.append((-score, -fi, ci, fi, c))
    scored.sort(key=lambda s: (s[0], s[1], s[2]))
    picked, order, used = {}, [], 0
    for _s, _f, ci, fi, c in scored:
        if used + len(c) <= budget:
            if fi not in picked:
                picked[fi] = []
                order.append(fi)
            picked[fi].append((ci, c))
            used += len(c)
    out = [head + " (the parts that matter most for this message come first; use them when they help, and say "
           "which file you used):"]
    for fi in order:
        bits, last = [], None
        for ci, c in sorted(picked[fi], key=lambda x: x[0]):
            if last is not None and ci != last + 1:
                bits.append("[...]")
            bits.append(c)
            last = ci
        out.append(f"--- {files[fi]['name']} (parts of it) ---\n" + "\n".join(bits))
    left = [f["name"] for i, f in enumerate(files) if i not in picked]
    if left:
        out.append(f"Also in {where}, not shown here (name a file to see it): " + ", ".join(left) + ".")
    return "\n".join(out)


def context_messages(project: dict, question: str = "", other_chats: Iterable[dict] = ()) -> List[dict]:
    """The system messages a project's chat starts with: the brief, then the files (when it has any)."""
    msgs = [{"role": "system", "content": brief(project, other_chats)}]
    files = files_note(project, question)
    if files:
        msgs.append({"role": "system", "content": files})
    return msgs


# ------------------------------------------------------------------ the apps' store
class ProjectStore:
    """The apps' projects: a row each (the project as JSON), tombstones for deletions so they sync."""

    def __init__(self, db_path):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        with self._lock:
            self._db.execute("CREATE TABLE IF NOT EXISTS projects (uid TEXT PRIMARY KEY, data TEXT NOT NULL,"
                             " updated REAL NOT NULL, deleted INTEGER NOT NULL DEFAULT 0)")
            self._db.commit()
        self.on_change = None

    def _changed(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                pass

    def _put(self, uid: str, data: Optional[dict]) -> Optional[dict]:
        now = time.time()
        with self._lock:
            cur = self._db.execute("SELECT updated FROM projects WHERE uid=?", (uid,)).fetchone()
            if cur and now <= cur[0]:
                now = cur[0] + 0.001                     # always newer than what was there, so it syncs
            self._db.execute("INSERT OR REPLACE INTO projects (uid, data, updated, deleted) VALUES (?,?,?,?)",
                             (uid, "{}" if data is None else json.dumps(data, ensure_ascii=False), now, int(data is None)))
            self._db.commit()
        self._changed()
        return None if data is None else dict(data, id=uid, updated=now)

    def get(self, uid: str) -> Optional[dict]:
        with self._lock:
            row = self._db.execute("SELECT data, updated FROM projects WHERE uid=? AND deleted=0", (str(uid),)).fetchone()
        return dict(clean(json.loads(row[0])), id=uid, updated=row[1]) if row else None

    def list(self) -> List[dict]:
        with self._lock:
            rows = self._db.execute("SELECT uid, data, updated FROM projects WHERE deleted=0").fetchall()
        items = [dict(clean(json.loads(d)), id=u, updated=t) for u, d, t in rows]
        return sorted(items, key=lambda p: (not p["pinned"], -p["updated"]))

    def _need(self, uid: str) -> dict:
        cur = self.get(uid)
        if not cur:
            raise ValueError("That project isn't here any more.")
        return {k: cur[k] for k in ("name", "kind", "instructions", "files", "created", "pinned")}

    def create(self, name: str, kind_id: str = "general", instructions: Optional[str] = None) -> dict:
        k = kind(kind_id)
        return self._put(new_id(), clean({"name": name, "kind": k["id"], "created": time.time(),
                                          "instructions": k["instructions"] if instructions is None else instructions}))

    def update(self, uid: str, **fields) -> dict:
        data = self._need(uid)
        for key in ("name", "kind", "instructions", "pinned"):
            if fields.get(key) is not None:
                data[key] = fields[key]
        return self._put(uid, clean(data))

    def add_file(self, uid: str, name: str, text: str) -> dict:
        data = self._need(uid)
        name, text = file_name(name), str(text or "")
        if not name:
            raise ValueError("A file needs a name.")
        if not text.strip():
            raise ValueError(f"There's no text in {name}.")
        if len(text) > FILE_CHARS_MAX:
            raise ValueError(f"{name} is too long for a project ({FILE_CHARS_MAX // 1000:,}k characters at most). "
                             "Add the part you need.")
        others = [f for f in data["files"] if f["name"].lower() != name.lower()]
        if len(others) >= FILES_MAX:
            raise ValueError(f"A project holds up to {FILES_MAX} files. Remove one first.")
        if sum(f["chars"] for f in others) + len(text) > TOTAL_CHARS_MAX:
            raise ValueError(f"{name} doesn't fit: a project's files hold up to {TOTAL_CHARS_MAX // 1000:,}k characters "
                             "together. Remove a file, or add the part you need.")
        data["files"] = others + [{"name": name, "text": text, "added": time.time()}]
        return self._put(uid, clean(data))

    def file_text(self, uid: str, name: str) -> Optional[str]:
        for f in (self.get(uid) or {}).get("files", []):
            if f["name"] == name:
                return f["text"]
        return None

    def remove_file(self, uid: str, name: str) -> dict:
        data = self._need(uid)
        data["files"] = [f for f in data["files"] if f["name"] != name]
        return self._put(uid, clean(data))

    def delete(self, uid: str) -> None:
        self._put(str(uid), None)

    # -- sync (services/sync.py) --------------------------------------------
    def changes_since(self, ts: float) -> List[dict]:
        with self._lock:
            rows = self._db.execute("SELECT uid, data, updated, deleted FROM projects WHERE updated > ?", (ts,)).fetchall()
        return [{"id": u, "updated": t, "deleted": bool(d), "payload": {} if d else json.loads(data)}
                for u, data, t, d in rows]

    def apply_remote(self, docs: List[dict]) -> int:
        applied = 0
        with self._lock:
            for d in docs:
                uid = str(d.get("id") or "")
                if not ID_RE.match(uid):
                    continue
                updated = _num(d.get("updated"), 0.0)
                cur = self._db.execute("SELECT updated FROM projects WHERE uid=?", (uid,)).fetchone()
                if cur and cur[0] >= updated:
                    continue
                deleted = bool(d.get("deleted"))
                data = "{}" if deleted else json.dumps(clean(d.get("payload") or {}), ensure_ascii=False)
                self._db.execute("INSERT OR REPLACE INTO projects (uid, data, updated, deleted) VALUES (?,?,?,?)",
                                 (uid, data, updated, int(deleted)))
                applied += 1
            self._db.commit()
        if applied:
            self._changed()
        return applied
