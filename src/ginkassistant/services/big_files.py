"""
Big files (0.1.175): any file up to 2 GB -- a ZIP of a whole project, a database, a long recording, a disk image --
read in pieces and never whole in memory: on the server (a file sent in parts: resumable.Uploads.open() gives a file
that seeks and decrypts only what it reads) and in the apps (a file on the device). What Gink takes from a big file
is what says most about it:

* ZIP (and every format that is a ZIP inside: JAR, APK, IPA, comic books...) and TAR (.tar, .tar.gz, .tgz, .tar.bz2,
  .tar.xz): how many files, folders and kinds, the top folders, the files that explain it read (READMEs,
  package.json, pyproject.toml, then code and documents near the top), and the list of the rest. Any file in it is
  read later by its path (read_entry), so "what does src/app.py do?" gets that file (mentioned()). Nothing is
  unpacked to disk, and a file that would unpack to far more than it takes packed (a "zip bomb") isn't read.
* Word, Excel, PowerPoint, LibreOffice and EPUB files made big by their pictures and videos: their text, without them.
* PDF: the text of its first pages, page by page.
* Text, CSV, logs, JSON: the start and the end, and how many lines.
* SQLite: its tables (read from a copy on disk when the file came from a device).
* Pictures: a smaller copy to look at, when it isn't enormous.
* Audio: kept for listening (the server shrinks it with ffmpeg first).
* Anything else: what kind of file it is, its size and the words inside it.

Files up to WHOLE are read whole, exactly as attachments.load_bytes always has.
"""
import io
import os
import posixpath
import re
import shutil
import tarfile
import tempfile
import threading
import time
import zipfile
from collections import Counter, OrderedDict

try:
    from . import attachments as A
except ImportError:                                    # the server image: modules side by side
    import attachments as A

KB, MB, GB = 1024, 1024 ** 2, 1024 ** 3
WHOLE = 25 * MB                 # files up to this are read whole (every format, as attachments.load_bytes reads them)
SNIFF = 64 * KB                 # what's read first, to tell what a file is
HEAD_TEXT = 48_000              # a big text file: the characters from its start...
TAIL_TEXT = 8_000               # ...and from its end
LIST_LINES = 300                # files listed in an archive's description (all of them through entries())
ENTRIES_MAX = 20_000            # entries() lists up to this many files
ENTRY_WHOLE = 64 * MB           # a file inside an archive is read whole up to this (bigger: into a temporary file)
PARTS_BUDGET = 45_000           # characters read from the files inside an archive, together
READ_ONE = 256 * KB             # bytes of one text file inside an archive read for its words
DOC_INSIDE = 20 * MB            # documents inside an archive (PDF, Word...) are read up to this
BOMB_RATIO = 200                # a file unpacking to over 200 times its packed size...
BOMB_MIN = 50 * MB              # ...and to over 50 MB isn't read (a "zip bomb")
TIME_LIMIT = 25.0               # seconds spent going through a compressed archive (it's read from its start) or a PDF
ONE_READ = 256 * MB             # no single read asks for more than this (a damaged PDF can try to read all of it)
PDF_PAGES = 400                 # pages read from a big PDF at most
PIXELS_MAX = 40_000_000         # a bigger picture is described, not shown (except JPEG: read at a smaller size)
SPACE_LEFT = 512 * MB           # a copy on disk (SQLite) must leave this free
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "env", ".idea", ".gradle", "dist", "build",
             "target", ".next", ".nuxt", "coverage", ".pytest_cache", ".mypy_cache", "Pods", "DerivedData",
             "__MACOSX", ".svn", ".hg", "bower_components", "vendor", ".tox", ".cache"}
MANIFESTS = {"package.json", "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "cargo.toml", "go.mod",
             "pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle", "composer.json", "gemfile",
             "dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yaml", "makefile", "cmakelists.txt",
             "androidmanifest.xml", "manifest.json", "pubspec.yaml", "mix.exs", "deno.json", "tsconfig.json",
             "app.json", "vite.config.js", "vite.config.ts", "next.config.js", "angular.json", "environment.yml",
             "index.html", "main.py", "app.py", "index.js", "main.js", "main.go", "main.rs", "program.cs"}
NO_EXT_TEXT = {"makefile", "dockerfile", "license", "licence", "readme", "procfile", "gemfile", "rakefile",
               "vagrantfile", "jenkinsfile", "changelog", "authors", "notice", "copying"}
ZIPPED_EXT = {".zip", ".jar", ".war", ".ear", ".apk", ".aab", ".ipa", ".xpi", ".whl", ".nupkg", ".vsix", ".cbz",
              ".kmz", ".3mf", ".appx", ".msix", ".crx", ".sketch", ".xd", ".key", ".pages", ".numbers", ".docm",
              ".pptm", ".xlsb", ".odg", ".usdz", ".epub"}
TAR_NAMES = {".tar": "", ".tar.gz": "gzip", ".tgz": "gzip", ".tar.bz2": "bzip2", ".tbz": "bzip2", ".tbz2": "bzip2",
             ".tar.xz": "xz", ".txz": "xz"}
OFFICE_KINDS = {".docx": "a Word document", ".docm": "a Word document", ".xlsx": "an Excel workbook",
                ".xlsm": "an Excel workbook", ".pptx": "a PowerPoint deck", ".pptm": "a PowerPoint deck",
                ".odt": "a LibreOffice document", ".ods": "a LibreOffice spreadsheet",
                ".odp": "a LibreOffice presentation", ".zip": "a ZIP archive"}
TEXT_KINDS = {".csv": "a CSV table", ".tsv": "a TSV table", ".json": "a JSON file", ".log": "a log file",
              ".txt": "a text file", ".xml": "an XML file", ".sql": "an SQL file", ".md": "a Markdown file",
              ".jsonl": "a JSON Lines file", ".ndjson": "a JSON Lines file", ".srt": "subtitles",
              ".vtt": "subtitles", ".html": "a web page", ".htm": "a web page", ".geojson": "a GeoJSON map file"}
MORE_TEXT = {".jsonl", ".ndjson", ".geojson", ".out", ".err", ".trace", ".dump", ".lst", ".ldif", ".po", ".pot"}
_MEDIA = re.compile(r"(^|/)(media|Pictures|embeddings|images|fonts|thumbnails|ObjectReplacements)/|"
                    r"\.(png|jpe?g|gif|bmp|tiff?|emf|wmf|svg|mp4|mov|m4v|m4a|mp3|wav|avi|wmv|bin|ttf|otf|odttf|"
                    r"fntdata|webp|heic|wdp|jfif)$", re.I)


class TooBig(A.AttachmentError):
    """A file inside an archive bigger than what's asked to be read whole (its size: .size)."""

    def __init__(self, message: str, size: int):
        super().__init__(message)
        self.size = size


def size_words(n) -> str:
    """1536 -> "1.5 KB", 1.3e9 -> "1.2 GB"."""
    n = int(n or 0)
    if n >= GB:
        return f"{n / GB:.1f} GB"
    if n >= MB:
        return f"{n / MB:.1f} MB"
    if n >= KB:
        return f"{n / KB:.1f} KB"
    return f"{n} B"


def _ext(name: str) -> str:
    return os.path.splitext(str(name or "").lower())[1]


def _tar_suffix(name: str) -> str:
    low = str(name or "").lower()
    return next((s for s in sorted(TAR_NAMES, key=len, reverse=True) if low.endswith(s)), "")


class _Guard:
    """The file, refusing one read of more than ONE_READ bytes at once (a damaged PDF can ask for the whole file):
    whatever a file holds, reading it never takes more memory than that."""

    def __init__(self, f, size: int):
        self._f, self._size = f, size

    def read(self, n=-1):
        if n is None or n < 0 or n > ONE_READ:
            if self._size - self._f.tell() > ONE_READ:
                raise A.AttachmentError("too much to read at once")
        return self._f.read(n)

    def __getattr__(self, name):
        return getattr(self._f, name)


def _size_of(f, size) -> int:
    if size is None or int(size) < 0:
        size = f.seek(0, 2)
    f.seek(0)
    return int(size)


def kind_of(name: str, head: bytes = b"") -> str:
    """What a file is, in words: "a ZIP archive", "an Excel workbook", "a TAR archive (gzip)", "a log file"..."""
    ext, found = _ext(name), A.sniff(head) if head else ""
    tar = _tar_suffix(name)
    if tar or found == "tar":
        packed = TAR_NAMES.get(tar, "") or ("" if found in ("tar", "") else found)
        return "a TAR archive" + {"gzip": " (gzip)", "bzip2": " (bzip2)", "xz": " (XZ)"}.get(packed, "")
    kind = (OFFICE_KINDS.get(ext) or A.KINDS_BY_EXT.get(ext) or TEXT_KINDS.get(ext) or A._MAGIC_KINDS.get(found)
            or (f"a {ext[1:].upper()} file" if ext else "a file"))
    if found == "zip" and "archive" not in kind and ext not in OFFICE_KINDS and ext not in (".epub",):
        kind += " (a ZIP archive inside)"
    return kind


# ---------------------------------------------------------------- what's in a big file
def describe(f, name: str, size: int = -1, path: str = "", key: str = "") -> "A.Attachment":
    """A file (any file object that reads and seeks) as an attachment: its text, or what it is and what can be read
    from it, without reading more of it than that takes. path: where it is on this device (SQLite reads it there).
    key: an archive's list of files is remembered under it (an upload's id) for entries()."""
    name = os.path.basename(str(name or "file").replace("\\", "/"))[:200] or "file"
    size = _size_of(f, size)
    head = f.read(SNIFF)
    f.seek(0)
    found = A.sniff(head)
    if size <= WHOLE:
        att = A.load_bytes(f.read(), name, WHOLE)
    else:
        att = _big(_Guard(f, size), name, size, head, found, path)
    att.size, att.path = size, path or att.path
    if key and att.entries:
        _remember(key, ("zip" if found == "zip" else "tar", att.entries,
                        int(getattr(att, "entries_total", 0) or len(att.entries)), bool(getattr(att, "entries_stopped", 0))))
    return att


def _big(f, name: str, size: int, head: bytes, found: str, path: str) -> "A.Attachment":
    ext, kind = _ext(name), kind_of(name, head)
    try:
        if ext in A.AUDIO_EXT or (found in ("mp3", "ogg", "flac", "wav") and ext not in A.VIDEO_EXT):
            return A.Attachment(name=name, kind="audio", note=f"audio · {size_words(size)}")
        if ext in A.VIDEO_EXT or found in ("mp4", "avi"):
            return _plain(name, kind, size, "Gink looks at a video through a few of its frames: drag it into the "
                                            "message box in the chat")
        if ext in A.IMAGE_EXT or ext in A.MORE_IMAGE_EXT or found in ("png", "jpeg", "gif", "bmp", "tiff", "webp", "psd"):
            return _picture(f, name, size, kind, found)
        if ext == ".pdf" or found == "pdf":
            return _pdf(f, name, size)
        if found == "zip" or (ext in ZIPPED_EXT | A.OFFICE_EXT and not found):
            try:
                z = zipfile.ZipFile(f)
            except (zipfile.BadZipFile, OSError, ValueError, EOFError):
                return _binary(f, name, size, kind, found, "it looks damaged")
            with z:
                why = ""
                if ext in A.OFFICE_EXT or ext == ".epub":
                    try:
                        return _office(z, name, size, ext, kind)
                    except A.AttachmentError as exc:
                        why = str(exc).rstrip(".")
                        why = why[:1].upper() + why[1:] + (
                            " (to read a sheet this big, save it as CSV -- any size -- and attach that)"
                            if ext in (".xlsx", ".xlsm", ".ods") else "") + ". Here is what's in it instead"
                return _zip(z, name, size, kind, why)
        if found == "tar" or (_tar_suffix(name) and found in ("gzip", "bzip2", "xz", "")):
            try:
                return _tar(f, name, size, found, kind)
            except tarfile.TarError:
                f.seek(0)
        if found in ("gzip", "bzip2", "xz"):
            return _packed(f, name, size, found, kind)
        if found == "sqlite":
            return _sqlite(f, name, size, kind, path)
        if found == "text" or ext in A.TEXT_EXT or ext in MORE_TEXT or (not ext and name.lower() in NO_EXT_TEXT):
            if found in ("", "text") and b"\x00" not in head[:4096]:
                return _text(f, name, size, kind, ext)
        if found in ("7z", "rar"):
            return _plain(name, kind, size, "Gink can't unpack this kind of archive here: unpack it on your device "
                                            "and attach the files, or make it a ZIP")
        return _binary(f, name, size, kind, found)
    except A.AttachmentError:
        raise
    except Exception:                                    # noqa: BLE001 -- a damaged file: what it is, and its words
        f.seek(0)
        return _binary(f, name, size, kind, found, "it looks damaged")


def _plain(name: str, kind: str, size: int, why: str = "") -> "A.Attachment":
    text = f"[{name}: {kind}, {size_words(size)}." + (f" {why}.]" if why else "]")
    return A.Attachment(name=name, kind="text", text=text, note=f"{size_words(size)} · {_short(kind)}")


def _short(kind: str) -> str:
    return kind[2:] if kind.startswith("a ") else kind[3:] if kind.startswith("an ") else kind


def _binary(f, name: str, size: int, kind: str, found: str = "", why: str = "") -> "A.Attachment":
    words = ""
    if found not in ("png", "jpeg", "gif", "mp3", "ogg", "flac", "wav", "mp4", "avi", "webp", "7z", "rar", "gzip",
                     "bzip2", "xz", "zip"):
        try:
            f.seek(0)
            words = _clean_words(A.words_in(f.read(4 * MB), 600_000))
        except Exception:                                # noqa: BLE001
            words = ""
    head = f"[{name}: {kind}, {size_words(size)}. Gink can't open everything in this kind of file"
    head += f" -- {why}.]" if why else ", so here is what it could read from its start.]" if words else \
        "; it is attached so you can talk about it.]"
    return A.Attachment(name=name, kind="text", text=head + (f"\nWords found inside it:\n{words}" if words else ""),
                        note=f"{size_words(size)} · {_short(kind)}")


_JUNK = re.compile(r"[^\w\s]{3,}")
_WORD = re.compile(r"[A-Z]?[a-z]*(?:[A-Z][a-z]+)*|[A-Z]{2,}")   # (no nested repeats: never slow)


def _natural(line: str) -> bool:
    """Words as people write them ("Firmware for the weather station", "ConfigurationManager"), not the noise that
    runs of letters in binary data make ("xjWHLABg=M{d", "SLSU BNE^xon")."""
    letters = [c for c in line if c.isalpha()]
    if len(line) < 8 or len(letters) < 8 or len(letters) < 0.75 * len(line.replace(" ", "")) or \
            len(re.findall(r"[^\w\s.,;:'\"!?()\-/&]", line)) > len(line) // 20:
        return False
    vowels = sum(c in "aeiouyAEIOUY" for c in letters) / len(letters)
    tokens = re.findall(r"[A-Za-z]+", line)
    natural = [t for t in tokens if _WORD.fullmatch(t)]
    if not 0.25 <= vowels <= 0.65 or sum(len(t) for t in natural) < 0.85 * len(letters):
        return False
    if " " in line:
        return len(tokens) >= 2 and any(re.fullmatch(r"[A-Z]?[a-z]{3,}", t) for t in tokens)
    word = tokens[0] if len(tokens) == 1 else ""
    return len(word) >= 8 and sum(c.islower() for c in word) >= 0.6 * len(word) and vowels >= 0.32


def _clean_words(text: str, limit: int = A.DESCRIBE_CHARS) -> str:
    """Only the runs of real words (in a big binary file most runs of letters are noise)."""
    keep, total = [], 0
    for line in text.split("\n"):
        line = line.strip()
        if not line or not re.fullmatch(r"[\x20-\x7e]+", line) or _JUNK.search(line) or not _natural(line):
            continue
        keep.append(line)
        total += len(line) + 1
        if total >= limit:
            break
    return "\n".join(keep)[:limit]


# ---------------------------------------------------------------- archives
class _Tally:
    """What an archive holds, counted as its list goes by (a list of a million files isn't kept whole)."""

    def __init__(self):
        self.n, self.unpacked, self.kinds, self.tops = 0, 0, Counter(), Counter()
        self.folders, self.listed, self.entries = set(), [], []

    def add(self, path: str, size: int, packed: int = -1):
        self.n += 1
        self.unpacked += max(0, int(size or 0))
        self.kinds[_ext(path) or "(no extension)"] += 1
        parts = path.strip("/").split("/")
        self.tops[parts[0] + "/" if len(parts) > 1 else "(top level)"] += 1
        if len(self.folders) < 200_000:
            for i in range(1, len(parts)):
                self.folders.add("/".join(parts[:i]))
        if len(self.listed) < LIST_LINES:
            self.listed.append((path, size))
        if len(self.entries) < ENTRIES_MAX:
            e = {"path": path, "size": int(size or 0)}
            if packed >= 0:
                e["packed"] = int(packed)
            self.entries.append(e)

    def lines(self) -> list:
        out = [f"{self.n:,} file{'' if self.n == 1 else 's'} in {len(self.folders):,} folder"
               f"{'' if len(self.folders) == 1 else 's'}."]
        if self.kinds:
            out.append("Kinds: " + ", ".join(f"{k} ({c:,})" for k, c in self.kinds.most_common(10)) +
                       (" and more" if len(self.kinds) > 10 else "") + ".")
        tops = [t for t in self.tops if t != "(top level)"]
        if len(tops) == 1 and self.tops["(top level)"] == 0:
            inner = Counter()
            for p, _s in self.listed:
                bits = p.strip("/").split("/")
                if len(bits) > 2:
                    inner[bits[1] + "/"] += 1
            out.append(f"Everything is in the folder {tops[0]}" +
                       (" (inside it: " + ", ".join(t for t, _c in inner.most_common(12)) + ")." if inner else "."))
        elif tops:
            out.append("Top folders: " + ", ".join(f"{t} ({c:,} files)" for t, c in self.tops.most_common(12)
                                                   if t != "(top level)") + ".")
        return out


def _root(paths) -> str:
    """The one folder everything is in ("project/"), or ""."""
    tops = {p.split("/")[0] for p in paths}
    return (tops.pop() + "/") if len(tops) == 1 and all("/" in p for p in paths) else ""


def _rank(path: str, root: str = ""):
    """How much a file inside an archive says about it (lower first), or None when it isn't worth reading."""
    p = path[len(root):] if root and path.startswith(root) else path
    parts = p.split("/")
    base, low = parts[-1].lower(), p.lower()
    if not base or base.startswith("._") or any(x in SKIP_DIRS or (x.startswith(".") and x not in (".github",))
                                                for x in parts[:-1]):
        return None
    ext, depth = _ext(base), len(parts) - 1
    if base.startswith("readme"):
        return (0, depth, len(low))
    if base in MANIFESTS:
        return (1, depth, len(low))
    if base.startswith(("license", "licence", "copying", "changelog", "package-lock", "yarn.lock", "pnpm-lock")):
        return (6, depth, len(low))
    if ext in A.TEXT_EXT or ext in MORE_TEXT or base in NO_EXT_TEXT:
        if base.endswith((".min.js", ".min.css", ".map", ".lock")):
            return None
        return (2 if depth <= 1 else 3 if depth <= 3 else 4, depth, len(low))
    if ext in (A.DOC_EXT - {".zip"}):
        return (3 if depth <= 1 else 5, depth, len(low))
    return None


def _budget(rank) -> int:
    return 20_000 if rank[0] == 0 else 6_000 if rank[0] == 1 else 4_000


def _text_of(raw: bytes, base: str) -> str:
    """The words of one file from inside an archive ("" when it isn't text or a document Gink reads)."""
    ext = _ext(base)
    if ext in A.TEXT_EXT or ext in MORE_TEXT or base.lower() in NO_EXT_TEXT:
        if b"\x00" in raw[:2000]:
            return ""
        return raw.decode("utf-8", "replace")
    try:
        return A._load_bytes(raw, base).text
    except Exception:                                    # noqa: BLE001 -- a damaged document inside: left out
        return ""


def _bomb(size: int, packed: int) -> bool:
    return size > BOMB_MIN and size > BOMB_RATIO * max(1, packed)


def _read_member(z: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    if info.flag_bits & 0x1:
        raise A.AttachmentError(f"{info.filename} is password-protected.")
    if _bomb(info.file_size, info.compress_size):
        raise A.AttachmentError(f"{info.filename} would unpack to {size_words(info.file_size)}: too big to read here.")
    if info.file_size > limit:
        raise TooBig(f"{info.filename} is {size_words(info.file_size)}.", info.file_size)
    with z.open(info) as m:
        data = m.read(limit + 1)
    if len(data) > limit:                                # its header said less than it holds
        raise TooBig(f"{info.filename} is over {size_words(limit)}.", len(data))
    return data


def _zip_words(z: zipfile.ZipFile, info: zipfile.ZipInfo) -> str:
    base = posixpath.basename(info.filename)
    if info.flag_bits & 0x1 or _bomb(info.file_size, info.compress_size):
        return ""
    if _ext(base) in A.TEXT_EXT or _ext(base) in MORE_TEXT or base.lower() in NO_EXT_TEXT:
        with z.open(info) as m:
            return _text_of(m.read(READ_ONE), base)
    if info.file_size > DOC_INSIDE:
        return ""
    return _text_of(_read_member(z, info, DOC_INSIDE), base)


def _read_parts(pick, words_of) -> list:
    """The files that say most about an archive, read (pick: [(rank, path, handle)]), within PARTS_BUDGET."""
    parts, used, n = [], 0, 0
    for rank, path, handle in sorted(pick, key=lambda x: x[0]):
        if used >= PARTS_BUDGET or n >= A.MAX_ZIP_FILES:
            break
        try:
            text = (words_of(handle) or "").strip()
        except Exception:                                # noqa: BLE001 -- one unreadable file: the others still are
            continue
        if not text:
            continue
        text = text[:min(_budget(rank), PARTS_BUDGET - used)]
        parts.append(f"--- {path} ---\n{text}")
        used += len(text)
        n += 1
    return parts


def _archive(name: str, kind: str, size: int, tally: _Tally, parts: list, why: str = "", stopped: bool = False):
    head = f"[{name}: {kind}, {size_words(size)}"
    if tally.unpacked:
        head += f" ({size_words(tally.unpacked)} unpacked)"
    head += f", {tally.n:,}{'+' if stopped else ''} file{'' if tally.n == 1 else 's'}."
    if why:
        head += f" {why}."
    head += (" Gink read the files that say most about it below; ask about any other file in it by its name or path "
             "and Gink reads that one.]")
    text = [head, "What's in it:"] + ["- " + line for line in tally.lines()]
    if stopped:
        text.append(f"- (The list stops at the first {tally.n:,} files: going through more of it would take too long.)")
    text += [""] + parts if parts else []
    more = f" (the first {len(tally.listed):,} of {tally.n:,})" if tally.n > len(tally.listed) else ""
    text += ["", f"Files in it{more}:"] + [f"{p} ({size_words(s)})" for p, s in tally.listed]
    att = A.Attachment(name=name, kind="text", text="\n".join(text),
                       note=f"{size_words(size)} · {tally.n:,}{'+' if stopped else ''} files")
    att.entries = tally.entries
    att.entries_total, att.entries_stopped = tally.n, stopped
    return att


def _zip(z: zipfile.ZipFile, name: str, size: int, kind: str, why: str = "") -> "A.Attachment":
    files = [i for i in z.infolist() if not i.is_dir()]
    tally = _Tally()
    for i in files:
        tally.add(i.filename, i.file_size, i.compress_size)
    root = _root([i.filename for i in files[:5000]])
    pick = [(r, i.filename, i) for i in files for r in [_rank(i.filename, root)] if r is not None]
    return _archive(name, kind, size, tally, _read_parts(pick, lambda i: _zip_words(z, i)), why)


def _office(z: zipfile.ZipFile, name: str, size: int, ext: str, kind: str) -> "A.Attachment":
    """A Word, Excel, PowerPoint, LibreOffice or EPUB file made big by its pictures: its text, read from a copy
    without them (in memory: only its text parts, each checked for its unpacked size first)."""
    buf, left_out, total = io.BytesIO(), 0, 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for info in z.infolist():
            if info.is_dir():
                continue
            if _MEDIA.search(info.filename):
                left_out += 1
                continue
            if info.file_size > A.MAX_PART_BYTES or _bomb(info.file_size, info.compress_size):
                raise A.AttachmentError(f"its text ({posixpath.basename(info.filename)}) is too big to read here")
            total += info.file_size
            if total > 8 * A.MAX_PART_BYTES:
                raise A.AttachmentError("its text is too big to read here")
            out.writestr(info.filename, _read_member(z, info, A.MAX_PART_BYTES))
    att = A._load_bytes(buf.getvalue(), name, 8 * A.MAX_PART_BYTES)
    media = f"; its {left_out:,} pictures and other media aren't read" if left_out else ""
    att.text = f"[{name}: {kind}, {size_words(size)}. Its text is below{media}.]\n" + att.text
    att.note = att.note or f"{size_words(size)} · text only"
    return att


def _tar_open(f, found: str):
    """A TAR archive: read with seeks when it isn't compressed, else as a stream from its start."""
    return tarfile.open(fileobj=f, mode="r:" if found == "tar" else "r|*")


def _tar_walk(t):
    """The archive's members one by one (the list TarFile keeps of them is emptied as it goes: a TAR of a million
    files doesn't fill the memory)."""
    n = 0
    while True:
        m = t.next()
        if m is None:
            return
        n += 1
        if n % 1000 == 0:
            t.members = []
        yield m


def _tar(f, name: str, size: int, found: str, kind: str) -> "A.Attachment":
    f.seek(0)
    tally, picks, used, started, stopped = _Tally(), [], 0, time.monotonic(), False
    root = ""
    with _tar_open(f, found) as t:
        for m in _tar_walk(t):
            if time.monotonic() - started > TIME_LIMIT:
                stopped = True
                break
            if not m.isfile():
                continue
            tally.add(m.name, m.size)
            if tally.n == 1:
                root = m.name.split("/")[0] + "/" if "/" in m.name else ""
            elif root and not m.name.startswith(root):
                root = ""
            rank = _rank(m.name, root)
            # a stream can't go back: the files that explain it are read as they go by (READMEs and manifests
            # always, other files while there's room)
            if rank is None or used >= PARTS_BUDGET or len(picks) >= A.MAX_ZIP_FILES or (rank[0] >= 2 and used > PARTS_BUDGET // 2):
                continue
            base = posixpath.basename(m.name)
            is_text = _ext(base) in A.TEXT_EXT or _ext(base) in MORE_TEXT or base.lower() in NO_EXT_TEXT
            if not is_text and m.size > DOC_INSIDE:
                continue
            src = t.extractfile(m)
            if src is None:
                continue
            raw = src.read(READ_ONE if is_text else DOC_INSIDE)
            text = _text_of(raw, base).strip()
            if text:
                picks.append((rank, m.name, text))
                used += min(len(text), _budget(rank))
    parts = _read_parts(picks, lambda text: text)
    return _archive(name, kind, size, tally, parts, stopped=stopped)


def _packed(f, name: str, size: int, found: str, kind: str) -> "A.Attachment":
    """One file packed with gzip, bzip2 or XZ (not a TAR): what it is unpacked, and its start when it's text."""
    import bz2
    import gzip
    import lzma
    f.seek(0)
    src = {"gzip": lambda: gzip.GzipFile(fileobj=f), "bzip2": lambda: bz2.BZ2File(f),
           "xz": lambda: lzma.LZMAFile(f)}[found]()
    with src:
        data = src.read(256 * KB)
    inner = re.sub(r"\.(gz|gzip|bz2|xz)$", "", name, flags=re.I)
    if A.sniff(data) == "tar":
        f.seek(0)
        return _tar(f, name, size, found, "a TAR archive" + {"gzip": " (gzip)", "bzip2": " (bzip2)", "xz": " (XZ)"}[found])
    if A.sniff(data) == "text":
        text = data.decode("utf-8", "replace")[:HEAD_TEXT]
        return A.Attachment(name=name, kind="text", note=f"{size_words(size)} · {_short(kind)}",
                            text=f"[{name}: {kind}, {size_words(size)}. Unpacked, it's a text file ({inner}); here is "
                                 f"its start.]\n{text}")
    return _plain(name, kind, size, f"Unpacked, it's {kind_of(inner, data)}")


# ---------------------------------------------------------------- other big files
def _count_lines(f, size: int) -> tuple:
    """(lines, exact): every line counted while it's quick, else an estimate from the part counted."""
    f.seek(0)
    count, read, started, last_nl = 0, 0, time.monotonic(), True
    while True:
        block = f.read(8 * MB)
        if not block:
            return count + (1 if read and not last_nl else 0), True
        count += block.count(b"\n")
        read += len(block)
        last_nl = block.endswith(b"\n")
        if time.monotonic() - started > TIME_LIMIT and read < size:
            return int(count * size / max(1, read)), False


def _text(f, name: str, size: int, kind: str, ext: str) -> "A.Attachment":
    f.seek(0)
    raw = f.read(256 * KB)
    enc = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8"
    start = raw.decode(enc, "replace")[:HEAD_TEXT]
    if "\n" in start[1000:]:
        start = start[:start.rfind("\n")]
    f.seek(max(0, size - 64 * KB))
    end = f.read().decode(enc, "replace")
    end = end[end.find("\n") + 1:] if "\n" in end[:-1] else end
    end = end[-TAIL_TEXT:]
    lines, exact = _count_lines(f, size)
    count = f"{lines:,} lines" if exact else f"about {lines:,} lines"
    cols = ""
    if ext in (".csv", ".tsv"):
        first = start.split("\n", 1)[0]
        cols = "\nColumns: " + ", ".join(c.strip().strip('"') for c in first.split("\t" if ext == ".tsv" or
                                                                                   first.count("\t") > first.count(",") else ","))[:3000]
    text = (f"[{name}: {kind}, {size_words(size)}, {count}. It's too long to read whole: here are its start and its "
            f"end.]{cols}\n--- the start ---\n{start}\n--- the end ---\n{end}")
    return A.Attachment(name=name, kind="text", text=text, note=f"{size_words(size)} · {count}")


def _picture(f, name: str, size: int, kind: str, found: str) -> "A.Attachment":
    try:
        from PIL import Image
    except ImportError:
        return _plain(name, kind, size)
    import base64
    try:
        f.seek(0)
        img = Image.open(f)
        w, h = img.size
        if w * h > PIXELS_MAX and img.format != "JPEG":
            return _plain(name, kind, size, f"It's {w:,} × {h:,} pixels: too big to look at here. Save a smaller "
                                            f"copy (a JPEG or PNG under 20 MB) and attach that")
        if img.format == "JPEG":
            img.draft("RGB", (A.MAX_IMAGE_SIDE, A.MAX_IMAGE_SIDE))      # read at a smaller size straight away
        img = img.convert("RGB")
        full = img.copy()
        full.thumbnail((A.MAX_IMAGE_SIDE, A.MAX_IMAGE_SIDE))
        buf = io.BytesIO()
        full.save(buf, "JPEG", quality=85, optimize=True)
        img.thumbnail((160, 160))
        tbuf = io.BytesIO()
        img.save(tbuf, "JPEG", quality=75)
    except Exception:                                    # noqa: BLE001 -- a format Pillow can't read: described
        return _plain(name, kind, size)
    return A.Attachment(name=name, kind="image",
                        data_url="data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
                        thumb="data:image/jpeg;base64," + base64.b64encode(tbuf.getvalue()).decode(),
                        note=f"{w:,} × {h:,} · {size_words(size)}")


def _pdf(f, name: str, size: int) -> "A.Attachment":
    try:
        from pypdf import PdfReader
    except ImportError:
        return _binary(f, name, size, "a PDF", "pdf")
    started = time.monotonic()
    f.seek(0)
    try:
        reader = PdfReader(f)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:                            # noqa: BLE001
                return _plain(name, "a PDF", size, "It's password-protected")
        total = len(reader.pages)
        parts, used, n = [], 0, 0
        for i in range(total):
            if used > A.MAX_TEXT_CHARS or i >= PDF_PAGES or time.monotonic() - started > TIME_LIMIT:
                break
            t = (reader.pages[i].extract_text() or "").strip()
            n = i + 1
            if t:
                parts.append(f"[Page {i + 1}]\n{t}")
                used += len(t)
    except Exception:                                    # noqa: BLE001 -- too damaged to read in pieces
        f.seek(0)
        return _binary(f, name, size, "a PDF", "pdf", "it looks damaged")
    if not parts:
        return _plain(name, "a PDF", size, f"It has {total:,} pages, and its first {n:,} have no text layer (it's "
                                           f"probably a scan): take a photo or screenshot of a page and attach that")
    head = f"[{name}: a PDF, {size_words(size)}, {total:,} pages." + (
        f" Here is the text of its first {n:,} pages.]" if n < total else "]")
    att = A._text_attachment(name, head + "\n" + "\n\n".join(parts), pages=total)
    return att


def _free(folder: str) -> int:
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return 0


def _sqlite(f, name: str, size: int, kind: str, path: str) -> "A.Attachment":
    """A database's tables: read where it is on this device, else from a copy on disk (if there's room)."""
    tmp = ""
    try:
        if not (path and os.path.isfile(path)):
            folder = tempfile.gettempdir()
            if _free(folder) - size < SPACE_LEFT:
                return _plain(name, kind, size, "There isn't room on this server to open a database this big right "
                                                "now. Send a smaller copy, or export the tables you need as CSV")
            fd, tmp = tempfile.mkstemp(suffix=".sqlite", prefix="gink-db-")
            with os.fdopen(fd, "wb") as out:
                f.seek(0)
                shutil.copyfileobj(f, out, 4 * MB)
        summary = A.sqlite_summary_path(tmp or path)
    except Exception:                                    # noqa: BLE001
        return _binary(f, name, size, kind, "sqlite", "it looks damaged")
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
    return A.Attachment(name=name, kind="text", note=f"{size_words(size)} · database",
                        text=f"[{name}: {kind}, {size_words(size)}.]\nIts tables:\n{summary}"[:A.MAX_TEXT_CHARS])


# ---------------------------------------------------------------- the files inside an archive
_LISTS: "OrderedDict" = OrderedDict()                  # key -> (format, entries, total, stopped): the last few listed
_LISTS_LOCK = threading.Lock()                         # (read from the server's worker threads)


def _remember(key: str, value: tuple) -> None:
    with _LISTS_LOCK:
        _LISTS[key] = value
        _LISTS.move_to_end(key)
        while len(_LISTS) > 8:
            _LISTS.popitem(last=False)


def archive_format(f, name: str) -> str:
    """"zip", "tar" (with its packing: "tar:gzip"...) or "" -- what entries() and read_entry() can open."""
    f.seek(0)
    head = f.read(SNIFF)
    f.seek(0)
    found = A.sniff(head)
    if found == "zip":
        return "zip"
    if found == "tar":
        return "tar"
    if found in ("gzip", "bzip2", "xz"):
        if _tar_suffix(name):
            return "tar:" + found
        try:                                             # a .gz that is a TAR inside, whatever it's called
            import bz2
            import gzip
            import lzma
            src = {"gzip": lambda: gzip.GzipFile(fileobj=f), "bzip2": lambda: bz2.BZ2File(f),
                   "xz": lambda: lzma.LZMAFile(f)}[found]()
            with src:
                inner = src.read(SNIFF)
            return "tar:" + found if A.sniff(inner) == "tar" else ""
        except Exception:                                # noqa: BLE001
            return ""
        finally:
            f.seek(0)
    return ""


def entries(f, name: str, size: int = -1, key: str = "") -> dict:
    """{"format": "zip" | "tar", "entries": [{"path", "size", "packed"?}], "total", "truncated"}: the files in an
    archive (up to ENTRIES_MAX; a compressed TAR's list stops after TIME_LIMIT seconds). key: remembers the list (an
    upload's id), so asking again doesn't go through the archive again."""
    with _LISTS_LOCK:
        known = _LISTS.get(key) if key else None
    if known:
        fmt, items, total, stopped = known
        return {"format": fmt, "entries": items, "total": total, "truncated": stopped or total > len(items)}
    size = _size_of(f, size)
    fmt = archive_format(f, name)
    if not fmt:
        raise A.AttachmentError(f"{name} isn't an archive Gink can open (ZIP or TAR).")
    g, tally, stopped = _Guard(f, size), _Tally(), False
    if fmt == "zip":
        with zipfile.ZipFile(g) as z:
            for i in z.infolist():
                if not i.is_dir():
                    tally.add(i.filename, i.file_size, i.compress_size)
    else:
        started = time.monotonic()
        with _tar_open(g, "tar" if fmt == "tar" else fmt.split(":")[1]) as t:
            for m in _tar_walk(t):
                if time.monotonic() - started > TIME_LIMIT:
                    stopped = True
                    break
                if m.isfile():
                    tally.add(m.name, m.size)
    fmt = fmt.split(":")[0]
    if key:
        _remember(key, (fmt, tally.entries, tally.n, stopped))
    return {"format": fmt, "entries": tally.entries, "total": tally.n, "truncated": stopped or tally.n > len(tally.entries)}


def forget(key: str) -> None:
    """An upload is gone: its remembered list too."""
    with _LISTS_LOCK:
        _LISTS.pop(key, None)


def _norm(path: str) -> str:
    return str(path or "").replace("\\", "/").lstrip("/")


def iter_entry(f, name: str, path: str, size: int = -1, limit: int = 0):
    """One file from inside an archive, in blocks (a generator: what's wrong -- it isn't there, it can't be read, it's
    over `limit` bytes -- is raised when the first block is asked for, as AttachmentError / TooBig)."""
    size = _size_of(f, size)
    fmt, want = archive_format(f, name), _norm(path)
    if not fmt:
        raise A.AttachmentError(f"{name} isn't an archive Gink can open (ZIP or TAR).")
    g = _Guard(f, size)
    if fmt == "zip":
        with zipfile.ZipFile(g) as z:
            try:
                info = z.getinfo(want)
            except KeyError:
                raise A.AttachmentError(f"There's no {want} in {name}.")
            if info.flag_bits & 0x1:
                raise A.AttachmentError(f"{want} is password-protected.")
            if _bomb(info.file_size, info.compress_size):
                raise A.AttachmentError(f"{want} would unpack to {size_words(info.file_size)}: too big to read here.")
            if limit and info.file_size > limit:
                raise TooBig(f"{want} is {size_words(info.file_size)}.", info.file_size)
            with z.open(info) as src:
                yield from _blocks(src, limit or info.file_size + MB, want)
        return
    started = time.monotonic()
    with _tar_open(g, "tar" if fmt == "tar" else fmt.split(":")[1]) as t:
        for m in _tar_walk(t):
            if m.name.lstrip("./") != want.lstrip("./") and m.name != want:
                if time.monotonic() - started > 6 * TIME_LIMIT:
                    break
                continue
            if not m.isfile():
                raise A.AttachmentError(f"{want} isn't a file.")
            if limit and m.size > limit:
                raise TooBig(f"{want} is {size_words(m.size)}.", m.size)
            yield from _blocks(t.extractfile(m), limit or m.size + MB, want)
            return
    raise A.AttachmentError(f"There's no {want} in {name}.")


def iter_file(f, block: int = MB):
    """A whole file, in blocks, from its start."""
    f.seek(0)
    while True:
        data = f.read(block)
        if not data:
            return
        yield data


def _blocks(src, limit: int, label: str):
    n = 0
    while True:
        block = src.read(MB)
        if not block:
            return
        n += len(block)
        if n > limit:                                    # its header said less than it holds
            raise TooBig(f"{label} is over {size_words(limit)}.", n)
        yield block


def copy_entry(f, name: str, path: str, out, size: int = -1, limit: int = 0) -> int:
    """One file from inside an archive, written to `out` (a file open for writing) piece by piece -> its size.
    limit: refuse it when it's bigger (0: no limit). AttachmentError when it isn't there or can't be read."""
    n = 0
    for block in iter_entry(f, name, path, size, limit):
        out.write(block)
        n += len(block)
    return n


def read_entry(f, name: str, path: str, size: int = -1, limit: int = ENTRY_WHOLE) -> bytes:
    """One file from inside an archive, whole (up to `limit`: bigger raises TooBig -- copy_entry() it instead)."""
    buf = io.BytesIO()
    copy_entry(f, name, path, buf, size, limit)
    return buf.getvalue()


def describe_entry(f, name: str, path: str, size: int = -1, folder: str = "") -> "A.Attachment":
    """One file from inside an archive as an attachment, the way Gink reads any file -- a big one through a
    temporary copy (in `folder`), read in pieces."""
    want = _norm(path)
    try:
        raw = read_entry(f, name, want, size, WHOLE)
        att = A.load_bytes(raw, posixpath.basename(want) or "file")
        att.size = len(raw)
    except TooBig as exc:
        folder = folder or tempfile.gettempdir()
        if _free(folder) - exc.size < SPACE_LEFT:
            raise A.AttachmentError(f"{want} is {size_words(exc.size)}: there isn't room to open it here right now.")
        fd, tmp = tempfile.mkstemp(prefix="gink-entry-", dir=folder)
        try:
            with os.fdopen(fd, "w+b") as out:
                copy_entry(f, name, want, out, size)
                out.flush()
                out.seek(0)
                att = describe(out, posixpath.basename(want) or "file")
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    att.name = f"{name}: {want}"[:200]
    return att


def mentioned(paths, text: str, limit: int = 3) -> list:
    """The files in an archive a message names -- by their path ("src/app/main.py", or its end: "app/main.py") or by
    their file name when it has an extension ("main.py": the one nearest the top when several have it)."""
    text = str(text or "")
    if not text or not paths:
        return []
    names = {}
    for p in paths:
        names.setdefault(posixpath.basename(p).lower(), []).append(p)
    found = []
    for token in re.findall(r"[\w@.\-/]*[\w\-]\.[A-Za-z0-9]{1,8}\b|[\w\-]+(?:/[\w@.\-]+)+", text):
        token = token.strip("./").lower()
        if not token or len(token) < 3:
            continue
        if "/" in token:
            hits = [p for p in paths if p.lower() == token or p.lower().endswith("/" + token)]
        else:
            hits = names.get(token, [])
        if not hits:
            continue
        best = min(hits, key=lambda p: (p.count("/"), len(p)))
        if best not in found:
            found.append(best)
        if len(found) >= limit:
            break
    return found
