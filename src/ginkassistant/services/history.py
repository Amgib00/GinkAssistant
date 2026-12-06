"""
Chat history storage -- a real implementation of the contract confirmed
against the actual GinkHistoryManager (core/history.py): get_history,
save_message, get_all_sessions, clear_history. Same sqlite3 + chat_history
table shape, but the database file lives under services/paths.py's
data_dir() instead of a __file__-relative guess.

Multiple sessions are supported (not just "default_session") so the
history sidebar (ui/history_sidebar.py) has something real to show --
GinkHistoryManager.get_all_sessions()'s shape (session_id -> {"messages",
"timestamp"}) is what ui/widgets/history_widget.py's HistoryWidget was
built to consume, so that's reproduced here too.
"""

import json
import sqlite3
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import toga

from .paths import data_dir

DB_NAME = "gink_history.db"


class HistoryStore:
    def __init__(self, app: toga.App):
        self.db_path = data_dir(app) / DB_NAME
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            # sync support (services/sync.py): last-changed time per chat,
            # and deleted=1 rows as tombstones so deletions sync too
            conn.execute(
                "CREATE TABLE IF NOT EXISTS chat_meta ("
                " session_id TEXT PRIMARY KEY, updated REAL NOT NULL, deleted INTEGER NOT NULL DEFAULT 0)"
            )
            cols = {r[1] for r in conn.execute("PRAGMA table_info(chat_meta)").fetchall()}
            if "title" not in cols:
                conn.execute("ALTER TABLE chat_meta ADD COLUMN title TEXT DEFAULT ''")
            if "pinned" not in cols:
                conn.execute("ALTER TABLE chat_meta ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
            if "archived" not in cols:
                conn.execute("ALTER TABLE chat_meta ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
            if "memory" not in cols:                     # each chat's own memory (services/chat_memory.py, 0.1.166)
                conn.execute("ALTER TABLE chat_meta ADD COLUMN memory TEXT DEFAULT ''")
            if "project" not in cols:                    # the Workspace project it belongs to (services/projects.py, 0.1.169)
                conn.execute("ALTER TABLE chat_meta ADD COLUMN project TEXT DEFAULT ''")
            conn.execute(
                "INSERT OR IGNORE INTO chat_meta (session_id, updated, deleted)"
                " SELECT DISTINCT session_id, ?, 0 FROM chat_history", (time.time(),)
            )
            # the files attached in a chat stay with it on this device (0.1.170): later messages read them, and Gink
            # edits them (the file itself, kept as it was). Never synced; deleted with the chat.
            conn.execute(
                "CREATE TABLE IF NOT EXISTS chat_files (session_id TEXT NOT NULL, name TEXT NOT NULL,"
                " text TEXT NOT NULL DEFAULT '', raw BLOB, size INTEGER NOT NULL DEFAULT 0, added REAL NOT NULL,"
                " PRIMARY KEY (session_id, name))"
            )
            conn.commit()

    # -- temporary chats ------------------------------------------------------
    # Ids starting with "tmp-" live only in memory: never written to the database, so never in
    # Recents, sync, export or backups, and gone when the app closes (or the chat is left).
    TEMP_PREFIX = "tmp-"

    @classmethod
    def is_temporary(cls, session_id) -> bool:
        return str(session_id or "").startswith(cls.TEMP_PREFIX)

    def _temp_store(self) -> Dict[str, List[Dict[str, str]]]:
        if not hasattr(self, "_temp"):
            self._temp = {}
        return self._temp

    def forget_temporary(self, session_id: str = None) -> None:
        """Drop one temporary chat (or all of them)."""
        if session_id is None:
            self._temp_store().clear()
        else:
            self._temp_store().pop(session_id, None)

    def save_message(self, session_id: str, role: str, content: str):
        # The same question twice in a row (sent again after the first got no answer -- a lost connection, a
        # limit) is kept once: opening the chat again showed "which device i'm using" twice (0.1.160).
        if self.is_temporary(session_id):
            kept = self._temp_store().setdefault(session_id, [])
            if role == "user" and kept and kept[-1] == {"role": "user", "content": content}:
                return
            kept.append({"role": role, "content": content})
            return
        if not content or not content.strip():
            return
        with self._connect() as conn:
            if role == "user":
                last = conn.execute("SELECT role, content FROM chat_history WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                                    (session_id,)).fetchone()
                if last and last[0] == "user" and last[1] == content.strip():
                    return
            conn.execute(
                "INSERT INTO chat_history (session_id, role, content) VALUES (?, ?, ?)",
                (session_id, role, content.strip()),
            )
            self._touch(conn, session_id)
            conn.commit()
        self._changed()

    def get_history(self, session_id: str, limit: int = 24) -> List[Dict[str, str]]:
        if self.is_temporary(session_id):
            return [dict(m) for m in self._temp_store().get(session_id, [])[-limit:]]
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content FROM chat_history WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        return [{"role": r[0], "content": r[1]} for r in reversed(rows)]

    def count_messages(self, session_id: str) -> int:
        if self.is_temporary(session_id):
            return len(self._temp_store().get(session_id, []))
        with self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM chat_history WHERE session_id = ?", (session_id,)).fetchone()[0])

    def get_all_sessions(self) -> Dict[str, Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT session_id, role, content, timestamp FROM chat_history ORDER BY id ASC"
            ).fetchall()

        sessions: Dict[str, Dict[str, Any]] = {}
        for session_id, role, content, timestamp_str in rows:
            entry = sessions.setdefault(session_id, {"messages": [], "timestamp": None})
            entry["messages"].append({"role": role, "content": content})
            try:
                entry["timestamp"] = datetime.strptime(timestamp_str, "%Y-%m-%d %H:%M:%S")
            except (TypeError, ValueError):
                pass
        return sessions

    def clear_history(self, session_id: str):
        if self.is_temporary(session_id):
            return self.forget_temporary(session_id)
        with self._connect() as conn:
            conn.execute("DELETE FROM chat_history WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM chat_files WHERE session_id = ?", (session_id,))
            self._touch(conn, session_id, deleted=True)
            conn.commit()
        self._changed()

    # -- the files attached in a chat (0.1.170) --------------------------------
    CHAT_FILES_MAX = 20                  # files kept per chat (the oldest go first)
    CHAT_FILE_TEXT_MAX = 300_000         # characters of a file's text
    CHAT_FILE_RAW_MAX = 15 * 1024 * 1024  # the file itself, kept for edits (bigger: its text only)

    def add_chat_file(self, session_id: str, name: str, text: str = "", raw: Optional[bytes] = None) -> bool:
        """Keep a file attached in a chat (the same name again: its newest version). A temporary chat keeps none."""
        name = str(name or "").strip().replace("\\", "/").split("/")[-1][:120]
        if not session_id or not name or self.is_temporary(session_id):
            return False
        if raw is not None and len(raw) > self.CHAT_FILE_RAW_MAX:
            raw = None
        text = str(text or "")[:self.CHAT_FILE_TEXT_MAX]
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO chat_files (session_id, name, text, raw, size, added) VALUES (?, ?, ?, ?, ?, ?)",
                         (session_id, name, text, sqlite3.Binary(raw) if raw is not None else None,
                          len(raw) if raw is not None else len(text.encode("utf-8")), time.time()))
            extra = conn.execute("SELECT name FROM chat_files WHERE session_id = ? ORDER BY added DESC LIMIT -1 OFFSET ?",
                                 (session_id, self.CHAT_FILES_MAX)).fetchall()
            for (old,) in extra:
                conn.execute("DELETE FROM chat_files WHERE session_id = ? AND name = ?", (session_id, old))
            conn.commit()
        return True

    def chat_files(self, session_id: str) -> List[Dict[str, Any]]:
        """The files kept with a chat, oldest first: [{"name", "text", "size", "added", "editable"}]."""
        if not session_id or self.is_temporary(session_id):
            return []
        with self._connect() as conn:
            rows = conn.execute("SELECT name, text, size, added, raw IS NOT NULL FROM chat_files WHERE session_id = ?"
                                " ORDER BY added", (session_id,)).fetchall()
        return [{"name": r[0], "text": r[1] or "", "size": int(r[2] or 0), "added": float(r[3] or 0),
                 "editable": bool(r[4])} for r in rows]

    def chat_file_raw(self, session_id: str, name: str) -> Optional[bytes]:
        """A kept file as it was attached (or as Gink last edited it) -- None when only its text was kept."""
        with self._connect() as conn:
            row = conn.execute("SELECT raw FROM chat_files WHERE session_id = ? AND name = ?", (session_id, name)).fetchone()
        return bytes(row[0]) if row and row[0] is not None else None

    def latest_session(self) -> Optional[str]:
        """The chat touched last that's still in Recents (not archived or deleted, with messages): Settings > General >
        "Open Gink with: My last chat" (0.1.167)."""
        with self._connect() as conn:
            meta = {sid: (upd or 0, bool(arch), bool(dele)) for sid, upd, arch, dele in
                    conn.execute("SELECT session_id, updated, archived, deleted FROM chat_meta").fetchall()}
            last = conn.execute("SELECT session_id, MAX(timestamp) FROM chat_history GROUP BY session_id").fetchall()
        best, when = None, -1.0
        for sid, ts in last:
            upd, archived, deleted = meta.get(sid, (0, False, False))
            if archived or deleted or self.is_temporary(sid):
                continue
            t = max(float(upd), self._ts(ts))
            if t > when:
                best, when = sid, t
        return best

    def delete_older_than(self, days: int, now: Optional[float] = None, keep=()) -> int:
        """Settings > Privacy > "Delete chats automatically" (0.1.167): every chat untouched for `days` days is deleted
        like one deleted by hand (it syncs, so it goes on every device). Pinned chats stay. -> how many went."""
        cutoff = (now or time.time()) - max(1, int(days)) * 86400
        with self._connect() as conn:
            meta = {sid: (upd or 0, bool(pin), bool(dele)) for sid, upd, pin, dele in
                    conn.execute("SELECT session_id, updated, pinned, deleted FROM chat_meta").fetchall()}
            gone = []
            for sid, ts in conn.execute("SELECT session_id, MAX(timestamp) FROM chat_history GROUP BY session_id").fetchall():
                upd, pinned, deleted = meta.get(sid, (0, False, False))
                if pinned or deleted or self.is_temporary(sid) or sid in keep:
                    continue
                if max(float(upd), self._ts(ts)) < cutoff:
                    gone.append(sid)
            for sid in gone:
                conn.execute("DELETE FROM chat_history WHERE session_id = ?", (sid,))
                conn.execute("DELETE FROM chat_files WHERE session_id = ?", (sid,))
                self._touch(conn, sid, deleted=True)
            conn.commit()
        if gone:
            self._changed()
        return len(gone)

    @staticmethod
    def _ts(text) -> float:
        try:
            return datetime.strptime(str(text), "%Y-%m-%d %H:%M:%S").timestamp()
        except (TypeError, ValueError):
            return 0.0

    def new_session_id(self, temporary: bool = False) -> str:
        # random suffix: two devices starting a chat in the same second
        # must not collide once they sync
        if temporary:
            return self.TEMP_PREFIX + uuid.uuid4().hex[:12]
        return datetime.now().strftime("session-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]

    # -- sync --------------------------------------------------------------
    on_change = None

    def _changed(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                pass

    @staticmethod
    def _touch(conn, session_id: str, deleted: bool = False):
        # keep a chat's title / pin when it changes (INSERT OR REPLACE would wipe them)
        conn.execute("INSERT INTO chat_meta (session_id, updated, deleted) VALUES (?, ?, ?)"
                     " ON CONFLICT(session_id) DO UPDATE SET updated=excluded.updated, deleted=excluded.deleted",
                     (session_id, time.time(), int(deleted)))
        if deleted:                                   # a deleted chat's memory goes with it (and it leaves its project)
            conn.execute("UPDATE chat_meta SET title='', pinned=0, memory='', project='' WHERE session_id=?", (session_id,))

    # -- rename / pin (sidebar chat menu) -----------------------------------
    def set_title(self, session_id: str, title: str) -> None:
        if self.is_temporary(session_id):
            return
        with self._connect() as conn:
            self._touch(conn, session_id)
            conn.execute("UPDATE chat_meta SET title=? WHERE session_id=?", ((title or "").strip()[:120], session_id))
            conn.commit()
        self._changed()

    def set_pinned(self, session_id: str, pinned: bool) -> None:
        if self.is_temporary(session_id):
            return
        with self._connect() as conn:
            self._touch(conn, session_id)
            conn.execute("UPDATE chat_meta SET pinned=? WHERE session_id=?", (int(bool(pinned)), session_id))
            conn.commit()
        self._changed()

    def set_archived(self, session_id: str, archived: bool) -> None:
        if self.is_temporary(session_id):
            return
        """Archived chats leave Recents but are kept (Settings > Privacy > Archived chats)."""
        with self._connect() as conn:
            self._touch(conn, session_id)
            conn.execute("UPDATE chat_meta SET archived=? WHERE session_id=?", (int(bool(archived)), session_id))
            conn.commit()
        self._changed()

    # -- each chat's own memory (0.1.166) ------------------------------------
    def get_chat_memory(self, session_id: str) -> Dict[str, Any]:
        from . import chat_memory
        if self.is_temporary(session_id):
            return chat_memory.empty()
        with self._connect() as conn:
            row = conn.execute("SELECT memory FROM chat_meta WHERE session_id=?", (session_id,)).fetchone()
        return chat_memory.normal(row[0] if row else "")

    def set_chat_memory(self, session_id: str, memory: Dict[str, Any]) -> None:
        """Saved with the chat (and synced with it: other devices and the web app get it too)."""
        from . import chat_memory
        if self.is_temporary(session_id):
            return
        with self._connect() as conn:
            self._touch(conn, session_id)
            conn.execute("UPDATE chat_meta SET memory=? WHERE session_id=?",
                         (json.dumps(chat_memory.normal(memory), ensure_ascii=False), session_id))
            conn.commit()
        self._changed()

    # -- projects (0.1.169): a chat belongs to one Workspace project, or to none ------------------------------
    def set_project(self, session_id: str, project_id: str) -> None:
        """Moves the chat into a project ("" = out of any). Synced with the chat."""
        if self.is_temporary(session_id):
            return
        with self._connect() as conn:
            self._touch(conn, session_id)
            conn.execute("UPDATE chat_meta SET project=? WHERE session_id=?", (str(project_id or "")[:40], session_id))
            conn.commit()
        self._changed()

    def get_project(self, session_id: str) -> str:
        if self.is_temporary(session_id):
            return ""
        with self._connect() as conn:
            row = conn.execute("SELECT project FROM chat_meta WHERE session_id=? AND deleted=0", (session_id,)).fetchone()
        return (row[0] or "") if row else ""

    def chats_in_project(self, project_id: str, exclude: str = "") -> List[Dict[str, Any]]:
        """The project's chats, newest first: [{"id", "title", "summary", "when"}] (summary: the chat's memory;
        when: seconds since 1970). A chat without a title gets its first question's words."""
        from . import chat_memory
        if not project_id:
            return []
        with self._connect() as conn:
            rows = conn.execute("SELECT session_id, updated, title, memory, archived FROM chat_meta "
                                "WHERE deleted=0 AND project=?", (project_id,)).fetchall()
            out = []
            for sid, updated, title, memory, archived in rows:
                if sid == exclude:
                    continue
                first = conn.execute("SELECT content FROM chat_history WHERE session_id=? AND role='user' ORDER BY id "
                                     "LIMIT 1", (sid,)).fetchone()
                if not first and not title:
                    continue                             # nothing in it yet
                name = " ".join(str(title or (first[0] if first else "")).split())[:80] or "A chat"
                out.append({"id": sid, "title": name, "summary": chat_memory.normal(memory or "")["summary"],
                            "when": float(updated or 0), "archived": bool(archived)})
        return sorted(out, key=lambda c: -c["when"])

    def clear_project(self, project_id: str) -> int:
        """A deleted project's chats go back to Recents (kept, never deleted with it). -> how many."""
        ids = [c["id"] for c in self.chats_in_project(project_id)]
        for sid in ids:
            self.set_project(sid, "")
        return len(ids)

    def archive_all(self) -> int:
        ids = [sid for sid, m in self.get_meta().items() if not m["archived"]]
        for sid in ids:
            self.set_archived(sid, True)
        return len(ids)

    def get_meta(self) -> Dict[str, Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT session_id, title, pinned, archived, project FROM chat_meta WHERE deleted=0").fetchall()
        return {sid: {"title": t or "", "pinned": bool(p), "archived": bool(a), "project": pr or ""}
                for sid, t, p, a, pr in rows}

    def changes_since(self, ts: float) -> List[Dict[str, Any]]:
        from . import chat_memory
        with self._connect() as conn:
            metas = conn.execute("SELECT session_id, updated, deleted, title, pinned, archived, memory, project FROM chat_meta "
                                 "WHERE updated > ?", (ts,)).fetchall()
            docs = []
            for sid, updated, deleted, title, pinned, archived, memory, project in metas:
                msgs = [] if deleted else [
                    {"role": r, "content": c, "ts": t} for r, c, t in conn.execute(
                        "SELECT role, content, timestamp FROM chat_history WHERE session_id = ? ORDER BY id",
                        (sid,)).fetchall()]
                payload = {"messages": msgs, "title": title or "", "pinned": bool(pinned), "archived": bool(archived),
                           "project": "" if deleted else (project or "")}
                if memory and not deleted:
                    payload["memory"] = chat_memory.normal(memory)
                docs.append({"id": sid, "updated": updated, "deleted": bool(deleted), "payload": payload})
        return docs

    TASK_PREFIX = "task-"            # a scheduled task's chat: Gink's server adds each result (0.1.161)

    def pop_task_news(self) -> List[Dict[str, Any]]:
        """Scheduled tasks' new results since the last call: [{"id", "title", "text"}] (for a notification)."""
        news, self._task_news = getattr(self, "_task_news", []), []
        return news

    def apply_remote(self, docs: List[Dict[str, Any]]) -> int:
        """Whole-chat last-writer-wins: a newer copy from another device
        replaces this device's copy of that chat."""
        applied = 0
        if not hasattr(self, "_task_news"):
            self._task_news = []
        with self._connect() as conn:
            for d in docs:
                row = conn.execute("SELECT updated, project FROM chat_meta WHERE session_id = ?", (d["id"],)).fetchone()
                if row and row[0] >= d["updated"]:
                    continue
                if str(d["id"]).startswith(self.TASK_PREFIX) and not d.get("deleted"):
                    msgs = (d.get("payload") or {}).get("messages") or []
                    had = conn.execute("SELECT COUNT(*) FROM chat_history WHERE session_id = ?", (d["id"],)).fetchone()[0]
                    if len(msgs) > max(had, 1) and msgs[-1].get("role") == "assistant":
                        self._task_news.append({"id": d["id"], "title": (d.get("payload") or {}).get("title") or "",
                                                "text": str(msgs[-1].get("content") or "")})
                conn.execute("DELETE FROM chat_history WHERE session_id = ?", (d["id"],))
                if d.get("deleted"):                         # deleted on another device: its files go here too
                    conn.execute("DELETE FROM chat_files WHERE session_id = ?", (d["id"],))
                if not d.get("deleted"):
                    for m in (d.get("payload") or {}).get("messages", []):
                        if m.get("content"):
                            conn.execute("INSERT INTO chat_history (session_id, role, content, timestamp)"
                                         " VALUES (?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))",
                                         (d["id"], m.get("role", "user"), m["content"], m.get("ts")))
                p = d.get("payload") or {}
                from . import chat_memory
                mem = "" if d.get("deleted") or not isinstance(p.get("memory"), dict) else \
                    json.dumps(chat_memory.normal(p["memory"]), ensure_ascii=False)
                # its project: as the newer copy says -- a copy from an older Gink doesn't say, so it stays (0.1.169)
                project = "" if d.get("deleted") else (str(p.get("project") or "")[:40] if "project" in p
                                                       else ((row[1] or "") if row else ""))
                conn.execute("INSERT OR REPLACE INTO chat_meta (session_id, updated, deleted, title, pinned, archived, memory,"
                             " project) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             (d["id"], d["updated"], int(bool(d.get("deleted"))), p.get("title") or "",
                              int(bool(p.get("pinned"))), int(bool(p.get("archived"))), mem, project))
                applied += 1
            conn.commit()
        if applied:
            self._changed()
        return applied
