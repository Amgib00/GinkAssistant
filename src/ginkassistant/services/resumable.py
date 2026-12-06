"""Gink on low internet (0.1.173) -- the server's side.

* LiveAnswers: an answer keeps being written when the device's connection drops, and the device picks it up again
  from the last piece it received (GET /ai/resume/{id}?from=N). A retry of the same answer joins it instead of
  starting a second one. Held in memory only: at most RESUME_TTL seconds after it ends.
* IdempotencyMiddleware: a request sent again after a dropped connection (the same Idempotency-Key, the same caller,
  the same request) gets the first answer instead of being done twice -- a sign-in code isn't refused, a file isn't
  changed twice, a long Genie fix isn't lost. Answers are kept in memory only, KEEP_SECONDS at most. Live streams
  (text/event-stream) pass straight through: answers and agents have their own way to continue.
* Uploads: large files go up in parts that continue after a drop. Each part is encrypted (AES-GCM) with a key that
  only this process's memory holds, so nothing readable is ever on disk; an upload is deleted when the device is done
  with it, after UPLOAD_TTL, or when the server restarts. Big files (0.1.175, 2 GB by default) are read in pieces
  (open() -> a file that seeks and decrypts only what it reads), never whole in memory.

Shared by backend_server.py (the server) and its tests; the apps' side is services/net.py."""
import asyncio
import codecs
import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import time
from typing import Optional

ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")             # an answer's or an upload's id
KEY_RE = re.compile(r"^[A-Za-z0-9_.:-]{8,128}$")         # an Idempotency-Key

# ---------------------------------------------------------------- answers that continue
RESUME_TTL = 15 * 60               # an answer is kept this long after it ends, for a device to pick it up
RESUME_MAX_SECONDS = 15 * 60       # the longest an answer is written for
RESUME_MAX_BYTES = 64 * 1024 * 1024        # every kept answer together (the oldest finished ones go first)
RESUME_PER_OWNER = 8               # answers kept per account at once
KEEPALIVE = 15.0                   # seconds of quiet before a ": keep-alive" comment (proxies keep the line open)
STOPPED = ("The answer stopped early because of a problem on Gink's server. Ask again to get the rest.")


def sse_data(event: str):
    """The data of one server-sent event ("data: ..." lines joined), or None (a comment, an empty event)."""
    lines = [line[5:].lstrip() for line in event.split("\n") if line.startswith("data:")]
    return "\n".join(lines) if lines else None


class LiveAnswer:
    """One answer, as the server-sent events the device receives -- each event one "data: ..." line."""

    def __init__(self, owner: str, rid: str):
        self.owner, self.rid = owner, rid
        self.events: list = []
        self.size = 0
        self.done = False
        self.cancelled = False
        self.created = time.time()
        self.ended = 0.0
        self.task = None
        self._wake = None

    def _signal(self):
        wake, self._wake = self._wake, None
        if wake is not None:
            wake.set()

    def add(self, event: str):
        if self.done:
            return
        if not event.endswith("\n\n"):
            event = event.rstrip("\n") + "\n\n"
        self.events.append(event)
        self.size += len(event)
        self._signal()

    def end(self):
        if self.done:
            return
        if not self.events or sse_data(self.events[-1]) != "[DONE]":
            self.events.append("data: [DONE]\n\n")       # every finished answer ends the standard way
            self.size += 14
        self.done, self.ended = True, time.time()
        self._signal()

    def fail(self, message: str, code: str = "stream_failed", status: int = 0):
        """The answer can't go on (or never started): a device that comes back reads why."""
        if self.done:
            return
        err = {"message": str(message or STOPPED), "code": code}
        if status:
            err["status"] = int(status)
        self.add("data: " + json.dumps({"error": err}) + "\n\n")
        self.end()

    def cancel(self):
        self.cancelled = True
        task = self.task
        if task is not None and not task.done():
            task.cancel()
        else:
            self.end()

    async def follow(self, start: int = 0, keepalive: float = KEEPALIVE):
        """The answer's events from `start` on -- the ones written so far, then each new one as it comes, until the
        end. A quiet spell sends a comment line (": keep-alive") that every server-sent-events reader skips."""
        i = max(0, int(start or 0))
        while True:
            if self._wake is None:
                self._wake = asyncio.Event()
            wake = self._wake
            while i < len(self.events):
                yield self.events[i]
                i += 1
            if self.done:
                return
            try:
                await asyncio.wait_for(wake.wait(), keepalive)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"


class LiveAnswers:
    """The answers this server is writing (or wrote in the last RESUME_TTL seconds), by (account, id)."""

    def __init__(self, ttl: float = RESUME_TTL, max_bytes: int = RESUME_MAX_BYTES, per_owner: int = RESUME_PER_OWNER,
                 max_seconds: float = RESUME_MAX_SECONDS):
        self.ttl, self.max_bytes, self.per_owner, self.max_seconds = ttl, max_bytes, per_owner, max_seconds
        self._all: dict = {}

    def __len__(self):
        return len(self._all)

    def prune(self):
        now = time.time()
        for key, a in list(self._all.items()):
            if (a.done and now - a.ended > self.ttl) or now - a.created > self.max_seconds + self.ttl:
                self._all.pop(key, None)
                if not a.done:
                    a.cancel()
        total = sum(a.size for a in self._all.values())
        if total > self.max_bytes:                      # too much held: the oldest finished answers go first
            for key, a in sorted(self._all.items(), key=lambda kv: kv[1].ended or float("inf")):
                if total <= self.max_bytes or not a.done:
                    break
                total -= a.size
                self._all.pop(key, None)

    def get(self, owner: str, rid: str) -> Optional[LiveAnswer]:
        self.prune()
        return self._all.get((owner, rid))

    def start(self, owner: str, rid: str) -> LiveAnswer:
        self.prune()
        mine = sorted((a for a in self._all.values() if a.owner == owner), key=lambda a: a.created)
        while len(mine) >= self.per_owner:              # this account's oldest answer makes room
            old = mine.pop(0)
            self._all.pop((owner, old.rid), None)
            if not old.done:
                old.cancel()
        a = LiveAnswer(owner, rid)
        self._all[(owner, rid)] = a
        return a

    def forget(self, a: LiveAnswer):
        if self._all.get((a.owner, a.rid)) is a:
            self._all.pop((a.owner, a.rid), None)

    def attach(self, a: LiveAnswer, body) -> None:
        """The answer's stream is written into `a` by a task of its own, so it goes on when the device leaves."""
        a.task = asyncio.get_running_loop().create_task(self._produce(a, body))

    async def _produce(self, a: LiveAnswer, body):
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        buf = ""
        try:
            async for chunk in body:
                text = dec.decode(bytes(chunk)) if isinstance(chunk, (bytes, bytearray, memoryview)) else str(chunk)
                buf += text.replace("\r\n", "\n")
                while "\n\n" in buf:
                    event, buf = buf.split("\n\n", 1)
                    if sse_data(event) is not None:
                        a.add(event + "\n\n")
                if a.cancelled:
                    break
                if time.time() - a.created > self.max_seconds:
                    a.fail("The answer took too long and was stopped. Ask again for the rest.", "too_long")
                    break
            buf += dec.decode(b"", final=True)
            if buf.strip() and sse_data(buf) is not None:
                a.add(buf)
        except asyncio.CancelledError:
            pass                                          # stopped (DELETE .../resume/{id}): nothing more is written
        except Exception:                                 # noqa: BLE001 -- the device reads a plain sentence instead
            a.fail(STOPPED)
        finally:
            close = getattr(body, "aclose", None)
            if close is not None:
                try:
                    await close()                         # the AI provider's stream closes too
                except BaseException:                     # noqa: BLE001
                    pass
            a.end()


# ---------------------------------------------------------------- requests done once
KEEP_SECONDS = 10 * 60             # a request's answer is kept this long for a retry
KEEP_BYTES = 48 * 1024 * 1024      # all kept answers together
KEEP_ONE = 12 * 1024 * 1024        # the largest answer kept (a bigger one only reaches the retries already waiting)
WAIT_SECONDS = 30 * 60             # the longest a retry waits for the first try to finish
STREAMING_TYPES = ("text/event-stream", "application/x-ndjson")
NOT_KEPT = (408, 425, 429)         # answers a retry shouldn't get again (with 5xx: the retry runs the request again)


class _Kept:
    __slots__ = ("digest", "status", "headers", "body", "done", "streaming", "event", "at", "size")

    def __init__(self, digest: str):
        self.digest = digest
        self.status, self.headers, self.body = 0, [], None
        self.done, self.streaming = False, False
        self.event = asyncio.Event()
        self.at = time.time()
        self.size = 0


def _header(scope, name: bytes) -> bytes:
    for k, v in scope.get("headers") or []:
        if k.lower() == name:
            return v
    return b""


class IdempotencyMiddleware:
    """POST, PUT, PATCH and DELETE with an Idempotency-Key are done once per caller: a retry gets the first answer."""

    def __init__(self, app, keep_seconds: float = KEEP_SECONDS, keep_bytes: int = KEEP_BYTES, keep_one: int = KEEP_ONE):
        self.app = app
        self.keep_seconds, self.keep_bytes, self.keep_one = keep_seconds, keep_bytes, keep_one
        self._all: dict = {}
        self.replays = 0

    def prune(self):
        now = time.time()
        for key, k in list(self._all.items()):
            if (k.done and now - k.at > self.keep_seconds) or (not k.done and now - k.at > WAIT_SECONDS):
                self._all.pop(key, None)
        total = sum(k.size for k in self._all.values())
        if total > self.keep_bytes:
            for key, k in sorted(self._all.items(), key=lambda kv: kv[1].at):
                if total <= self.keep_bytes:
                    break
                if k.done:
                    total -= k.size
                    self._all.pop(key, None)

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or scope.get("method") not in ("POST", "PUT", "PATCH", "DELETE"):
            return await self.app(scope, receive, send)
        key = _header(scope, b"idempotency-key").decode("latin-1").strip()
        if not KEY_RE.match(key):
            return await self.app(scope, receive, send)
        chunks, more = [], True
        while more:                                       # the request itself, whole (the app reads it from here)
            message = await receive()
            if message.get("type") == "http.disconnect":
                return
            chunks.append(message.get("body", b""))
            more = bool(message.get("more_body"))
        body = b"".join(chunks)
        auth = _header(scope, b"authorization")
        who = hashlib.sha256(auth).hexdigest()[:32] if auth else "anyone"
        ident = (who, scope.get("method"), scope.get("path"), key)
        digest = hashlib.sha256(body + b"\x00" + (scope.get("query_string") or b"")).hexdigest()
        self.prune()
        kept = self._all.get(ident)
        if kept is not None:
            if kept.digest != digest:
                return await _send_json(send, 422, {"error": {
                    "message": "This Idempotency-Key was already used for a different request. Use a new key.",
                    "code": "idempotency_key_reused", "type": "gink_idempotency_key_reused"},
                    "detail": "This Idempotency-Key was already used for a different request. Use a new key."})
            if not kept.done:
                try:
                    await asyncio.wait_for(asyncio.shield(kept.event.wait()), WAIT_SECONDS)
                except asyncio.TimeoutError:
                    pass
            if kept.done and kept.body is not None and not kept.streaming:
                self.replays += 1
                return await _replay(send, kept)
            return await self.app(scope, _once(body, receive), send)     # a stream, or a first try that failed
        kept = _Kept(digest)
        self._all[ident] = kept
        task = asyncio.ensure_future(self._first(scope, body, receive, send, kept, ident))
        await asyncio.shield(task)                       # a caller that goes away never stops the request itself

    async def _first(self, scope, body, receive, send, kept, ident):
        start, parts = None, []

        async def capture(message):
            nonlocal start
            kind = message.get("type")
            if kind == "http.response.start":
                ctype = ""
                for k, v in message.get("headers") or []:
                    if k.lower() == b"content-type":
                        ctype = v.decode("latin-1").lower()
                if ctype.startswith(STREAMING_TYPES):     # live: straight to the device, never kept
                    kept.streaming = True
                    await _quietly(send, message)
                else:
                    start = message
            elif kind == "http.response.body":
                if kept.streaming:
                    await _quietly(send, message)
                else:
                    parts.append(message.get("body", b""))

        try:
            await self.app(scope, _once(body, receive), capture)
        except BaseException:
            self._all.pop(ident, None)                   # it failed: a retry runs it again
            kept.done = True
            kept.event.set()
            raise
        kept.done = True
        if kept.streaming or start is None:
            kept.event.set()
            return
        kept.status, kept.headers = int(start.get("status") or 200), list(start.get("headers") or [])
        kept.body = b"".join(parts)
        kept.size = len(kept.body)
        kept.at = time.time()
        if kept.status >= 500 or kept.status in NOT_KEPT:
            self._all.pop(ident, None)                   # the waiting retries get it; a later one tries again
        elif kept.size > self.keep_one:
            asyncio.get_running_loop().call_later(30, self._all.pop, ident, None)
        kept.event.set()
        await _replay(send, kept, replayed=False)


def _once(body: bytes, receive):
    """The request's body once, then the real connection's messages (its disconnect, for streams)."""
    given = {"done": False}

    async def again():
        if not given["done"]:
            given["done"] = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await receive()
    return again


async def _quietly(send, message):
    try:
        await send(message)
    except Exception:                                     # noqa: BLE001 -- the device left: the work still finishes
        pass


async def _replay(send, kept: _Kept, replayed: bool = True):
    headers = [(k, v) for k, v in kept.headers if k.lower() != b"idempotent-replayed"]
    if replayed:
        headers.append((b"idempotent-replayed", b"true"))
    await _quietly(send, {"type": "http.response.start", "status": kept.status, "headers": headers})
    await _quietly(send, {"type": "http.response.body", "body": kept.body or b"", "more_body": False})


async def _send_json(send, status: int, payload: dict):
    raw = json.dumps(payload).encode()
    await _quietly(send, {"type": "http.response.start", "status": status,
                          "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode())]})
    await _quietly(send, {"type": "http.response.body", "body": raw, "more_body": False})


# ---------------------------------------------------------------- uploads in parts
# 0.1.175: big files -- 2 GB by default (GINK_UPLOAD_MAX_MB), read in pieces (open() gives a file that seeks, decrypting
# only the parts it reads), never whole in memory. GINK_UPLOAD_DIR puts them on a bigger disk (a Render disk); an upload
# that wouldn't leave GINK_UPLOAD_FREE_MB free on it is refused, so the server never runs out of room.
CHUNK = 512 * 1024                 # the size of each part the apps start with (any size up to MAX_CHUNK is taken)
MAX_CHUNK = 8 * 1024 * 1024        # a fast connection sends bigger parts (fewer requests for a big file)
UPLOAD_TTL = 60 * 60               # an upload nobody used for an hour is deleted
UPLOADS_PER_OWNER = 8
READ_WHOLE = 100 * 1024 * 1024     # read() gives a file whole only up to this; bigger ones are read in pieces (open())


def _mb(name: str, default: int) -> int:
    try:
        return max(1, int(float(os.environ.get(name) or default))) * 1024 * 1024
    except ValueError:
        return default * 1024 * 1024


def upload_max() -> int:
    """The biggest file one upload takes (GINK_UPLOAD_MAX_MB, 2048 by default)."""
    return _mb("GINK_UPLOAD_MAX_MB", 2048)


def owner_max() -> int:
    """One account's uploads together (GINK_UPLOADS_PER_ACCOUNT_MB, 4096 by default -- at least one biggest file)."""
    return max(_mb("GINK_UPLOADS_PER_ACCOUNT_MB", 4096), upload_max())


def disk_reserve() -> int:
    """What every upload leaves free on the uploads' disk (GINK_UPLOAD_FREE_MB, 512 by default)."""
    return _mb("GINK_UPLOAD_FREE_MB", 512)


UPLOAD_MAX = upload_max()          # (the default, for anything that reads it as a constant)
OWNER_BYTES = owner_max()


class UploadError(Exception):
    def __init__(self, status: int, message: str, code: str, **extra):
        super().__init__(message)
        self.status, self.code, self.extra = status, code, extra


def _size_words(n: int) -> str:
    return f"{n / (1024 ** 3):.1f} GB" if n >= 1024 ** 3 else f"{max(1, round(n / (1024 ** 2)))} MB"


class _Upload:
    __slots__ = ("id", "owner", "name", "mime", "size", "received", "path", "key", "created", "touched", "parts",
                 "index", "fingerprint")

    def __init__(self, uid, owner, name, mime, size, path, fingerprint=""):
        self.id, self.owner, self.name, self.mime, self.size = uid, owner, name, mime, size
        self.received, self.path = 0, path
        self.key = secrets.token_bytes(32)               # in this process's memory only
        self.created = self.touched = time.time()
        self.parts = 0
        self.index = []                                  # (plain offset, plain length, where its record starts on disk)
        self.fingerprint = fingerprint

    def public(self) -> dict:
        return {"id": self.id, "object": "upload", "name": self.name, "mime": self.mime, "size": self.size,
                "received": self.received, "complete": self.received >= self.size, "chunk_size": CHUNK,
                "max_chunk": MAX_CHUNK, "max_size": upload_max(), "expires": int(self.touched + UPLOAD_TTL)}


def _aead(key: bytes):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(key)
    except Exception:                                     # noqa: BLE001 -- no cryptography here: kept in memory
        return None


class UploadFile:
    """A complete upload as a file that reads and seeks (zipfile, tarfile, pypdf, PIL take it): each part is
    decrypted only when it's read, and the last few are kept -- a 2 GB archive is listed without 2 GB in memory."""

    KEEP = 4                                             # decrypted parts kept for reads that go back and forth

    def __init__(self, upload: _Upload, aead, memory: Optional[bytearray] = None):
        self.u, self.aead, self.memory = upload, aead, memory
        self.pos, self.closed = 0, False
        self._cache: dict = {}
        self._order: list = []
        self._fh = None if memory is not None else open(upload.path, "rb")
        self.name = upload.name

    # the file-object protocol
    def readable(self):
        return True

    def seekable(self):
        return True

    def writable(self):
        return False

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        if whence == 0:
            self.pos = int(offset)
        elif whence == 1:
            self.pos += int(offset)
        elif whence == 2:
            self.pos = self.u.size + int(offset)
        self.pos = max(0, self.pos)
        return self.pos

    def _part(self, i: int) -> bytes:
        if i in self._cache:
            return self._cache[i]
        start, length, at = self.u.index[i]
        self._fh.seek(at)
        n = int.from_bytes(self._fh.read(4), "big")
        nonce, sealed = self._fh.read(12), self._fh.read(n)
        plain = self.aead.decrypt(nonce, sealed, f"{self.u.id}:{start}".encode())
        self._cache[i] = plain
        self._order.append(i)
        while len(self._order) > self.KEEP:
            self._cache.pop(self._order.pop(0), None)
        return plain

    def read(self, n=-1):
        if self.closed:
            raise ValueError("I/O operation on closed file.")
        size = self.u.size
        if n is None or n < 0:
            n = size - self.pos
        n = max(0, min(n, size - self.pos))
        if not n:
            return b""
        if self.memory is not None:
            out = bytes(self.memory[self.pos:self.pos + n])
            self.pos += len(out)
            return out
        out, want = bytearray(), n
        i = self._find(self.pos)
        while want > 0 and i < len(self.u.index):
            start, length, _at = self.u.index[i]
            piece = self._part(i)[self.pos - start:self.pos - start + want]
            out += piece
            self.pos += len(piece)
            want -= len(piece)
            i += 1
        return bytes(out)

    def _find(self, pos: int) -> int:
        idx = self.u.index
        lo, hi = 0, len(idx) - 1
        while lo <= hi:                                  # the part that holds this position (binary search)
            mid = (lo + hi) // 2
            start, length, _at = idx[mid]
            if pos < start:
                hi = mid - 1
            elif pos >= start + length:
                lo = mid + 1
            else:
                return mid
        return len(idx)

    def readinto(self, b):
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)

    def close(self):
        self.closed = True
        self._cache.clear()
        if self._fh is not None:
            self._fh.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Uploads:
    """Files sent in parts. Each part is written encrypted; open() reads a complete upload in pieces, read() whole."""

    def __init__(self, folder: Optional[str] = None):
        self._folder = folder
        self._all: dict = {}
        self._memory: dict = {}                          # (only without the cryptography package) id -> bytearray

    def folder(self) -> str:
        if not self._folder:
            base = os.environ.get("GINK_UPLOAD_DIR") or tempfile.gettempdir()
            os.makedirs(base, exist_ok=True)
            for old in os.listdir(base):                 # what an earlier run left (its keys are gone with it)
                if old.startswith("gink-uploads-"):
                    shutil.rmtree(os.path.join(base, old), ignore_errors=True)
            self._folder = tempfile.mkdtemp(prefix="gink-uploads-", dir=base)
        os.makedirs(self._folder, exist_ok=True)
        return self._folder

    def prune(self):
        now = time.time()
        for uid, u in list(self._all.items()):
            if now - u.touched > UPLOAD_TTL:
                self.delete(u.owner, uid)

    def _mine(self, owner: str, uid: str) -> _Upload:
        self.prune()
        u = self._all.get(str(uid or ""))
        if u is None or u.owner != owner:
            raise UploadError(404, "That upload isn't on the server any more: send the file again.", "upload_gone")
        u.touched = time.time()
        return u

    def free_space(self) -> int:
        """Bytes the uploads' disk can still take: its free space, less what started uploads will still need and
        what's always kept free."""
        try:
            free = shutil.disk_usage(self.folder()).free
        except OSError:
            return 0
        coming = sum(max(0, u.size - u.received) for u in self._all.values() if u.id not in self._memory)
        return free - coming - disk_reserve()

    def start(self, owner: str, name: str, size, mime: str = "", fingerprint: str = "") -> dict:
        """A new upload -- or, for the same file (the same fingerprint and size: a device sending it again after a
        reload), the one already started, so it carries on from what arrived."""
        self.prune()
        name = os.path.basename(str(name or "").replace("\\", "/"))[:200] or "file"
        fingerprint = str(fingerprint or "")[:200]
        try:
            size = int(size)
        except (TypeError, ValueError):
            raise UploadError(400, "Give the file's size in bytes.", "invalid_size")
        if size <= 0:
            raise UploadError(400, "That file is empty.", "invalid_size")
        if size > upload_max():
            raise UploadError(413, f"That file is over {_size_words(upload_max())}, the most Gink takes in one file.",
                              "too_large", max=upload_max())
        if fingerprint:
            same = [u for u in self._all.values() if u.owner == owner and u.fingerprint == fingerprint and u.size == size]
            if same:
                same[0].touched = time.time()
                return same[0].public()
        mine = sorted((u for u in self._all.values() if u.owner == owner), key=lambda u: u.touched)
        while mine and (len(mine) >= UPLOADS_PER_OWNER or sum(u.size for u in mine) + size > owner_max()):
            old = mine.pop(0)                             # this account's oldest upload makes room
            self.delete(owner, old.id)
        uid = "upl_" + secrets.token_hex(12)
        path = os.path.join(self.folder(), uid + ".part")
        u = _Upload(uid, owner, name, str(mime or "")[:120], size, path, fingerprint)
        if _aead(u.key) is None:
            if size > READ_WHOLE:
                raise UploadError(503, "This server can't take files this big right now.", "no_room")
            self._memory[uid] = bytearray()
        else:
            room = self.free_space()
            if size > room:                               # the disk would fill: refused before a byte is sent
                raise UploadError(507, f"Gink's server doesn't have room for a file this big right now "
                                       f"({_size_words(max(0, room))} free). Please try again later, or send a smaller file.",
                                  "no_room", free=max(0, room))
            open(path, "wb").close()
        self._all[uid] = u
        return u.public()

    def put(self, owner: str, uid: str, offset, data: bytes) -> dict:
        u = self._mine(owner, uid)
        try:
            offset = int(offset)
        except (TypeError, ValueError):
            raise UploadError(400, "Give the part's offset (where it starts, in bytes).", "invalid_offset")
        data = bytes(data or b"")
        if len(data) > MAX_CHUNK:
            raise UploadError(413, f"Send parts of at most {MAX_CHUNK // (1024 * 1024)} MB.", "chunk_too_large")
        if offset > u.received:
            raise UploadError(409, f"The server has the first {u.received} bytes: send the part from there.",
                              "wrong_offset", received=u.received)
        if offset + len(data) <= u.received:              # a part sent again (its answer was lost): already here
            return u.public()
        data = data[u.received - offset:]                 # the part overlaps what's here: only the new bytes
        if u.received + len(data) > u.size:
            raise UploadError(400, "That's more than the size this upload was started with.", "too_much")
        aead = _aead(u.key)
        if aead is None:
            self._memory[uid].extend(data)
        else:
            nonce = secrets.token_bytes(12)
            sealed = aead.encrypt(nonce, data, f"{uid}:{u.received}".encode())
            with open(u.path, "ab") as f:
                at = f.tell()
                f.write(len(sealed).to_bytes(4, "big") + nonce + sealed)
            u.index.append((u.received, len(data), at))
        u.received += len(data)
        u.parts += 1
        return u.public()

    def info(self, owner: str, uid: str) -> dict:
        return self._mine(owner, uid).public()

    def _complete(self, owner: str, uid: str) -> _Upload:
        u = self._mine(owner, uid)
        if u.received < u.size:
            raise UploadError(409, f"Only {u.received} of {u.size} bytes have arrived: send the rest first.",
                              "upload_incomplete", received=u.received)
        return u

    def open(self, owner: str, uid: str) -> UploadFile:
        """A complete upload as a file to read in pieces (call close(), or use it in a with)."""
        u = self._complete(owner, uid)
        aead = _aead(u.key)
        return UploadFile(u, aead, self._memory.get(uid) if aead is None else None)

    def describe(self, owner: str, uid: str) -> tuple:
        """(name, mime, size) of a complete upload."""
        u = self._complete(owner, uid)
        return u.name, u.mime, u.size

    def read(self, owner: str, uid: str, limit: int = READ_WHOLE) -> tuple:
        """(bytes, name, mime) of a complete upload, whole -- only up to `limit` bytes (bigger: open())."""
        u = self._complete(owner, uid)
        if u.size > limit:
            raise UploadError(413, f"{u.name} is {_size_words(u.size)}: Gink reads files this big in pieces, and this can "
                                   f"only use files up to {_size_words(limit)}.", "too_large_here", max=limit)
        with self.open(owner, uid) as f:
            return f.read(), u.name, u.mime

    def copy_to(self, owner: str, uid: str, path: str) -> str:
        """A complete upload decrypted into a file (for tools that need one: ffmpeg, SQLite) -- piece by piece."""
        with self.open(owner, uid) as f, open(path, "wb") as out:
            while True:
                block = f.read(4 * 1024 * 1024)
                if not block:
                    break
                out.write(block)
        return path

    def delete(self, owner: str, uid: str) -> bool:
        u = self._all.get(str(uid or ""))
        if u is None or u.owner != owner:
            return False
        self._all.pop(u.id, None)
        self._memory.pop(u.id, None)
        try:
            os.remove(u.path)
        except OSError:
            pass
        return True
