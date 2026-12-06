"""
Turns a file you attach (+ menu, paste, or drag into the message box) into
something the AI can use:

* Photos (png, jpg, jpeg, webp, gif, heic*, bmp) -> resized JPEG data URL
  for a Groq vision model, plus a small thumbnail for the chip/bubble.
* PDF -> its text (pypdf). Scanned PDFs with no text layer say so.
* Word .docx -> its text (read straight from the file's XML, no extra library).
* Excel .xlsx/.xlsm -> each sheet's rows; PowerPoint .pptx -> each slide's text and speaker notes; OpenDocument
  .odt/.ods/.odp (LibreOffice) -> their text (0.1.165, the same way: the files' own XML, no extra library).
* Text and code (txt, md, csv, json, py, js, html, ...) -> the text.

Office files are zip archives: every part is checked for its unpacked size before it's read (a "zip bomb" isn't
opened), big sheets are read row by row, and every pattern stops at the next "<" or ">" -- whatever a file holds,
reading it takes time and memory in proportion to its size.

Only the AI request carries the content; chat history stores the file NAMES
(so history and sync stay small).

* HEIC needs pillow-heif; without it HEIC photos are refused politely.
"""

import base64
import json
import io
import os
import re
import zipfile
from dataclasses import dataclass, field
from typing import Optional

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_SIDE = 1568           # plenty for reading text in photos, keeps requests small
MAX_TEXT_CHARS = 60_000         # per document, before it reaches the prompt
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic", ".heif"}
# Videos (0.1.162): the chat page takes a few frames from the video (the browser engine decodes it: no extra library),
# and those go to the AI as pictures, in order, with a sentence saying what they are. The video itself never leaves.
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".3gp", ".avi", ".mkv"}
MAX_VIDEO_HANDOVER = 25 * 1024 * 1024   # the apps' file picker hands the file to the page (dragging has no limit)
MAX_PICTURES = 5                        # pictures in one question (Groq's vision models): photos first, then frames
OFFICE_EXT = {".docx", ".xlsx", ".xlsm", ".pptx", ".odt", ".ods", ".odp"}
DOC_EXT = {".pdf"} | OFFICE_EXT                 # documents whose text Gink reads (the + menu's file types)
MAX_PART_BYTES = 40 * 1024 * 1024               # one part of an Office file, unpacked
MAX_SHEET_ROWS = 2000                           # per sheet (the first ones: enough to understand a table)
MAX_SHEETS = 12
TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".ini", ".toml",
            ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".kt", ".c", ".h", ".cpp", ".cs", ".go", ".rs",
            ".rb", ".php", ".swift", ".sql", ".html", ".htm", ".css", ".sh", ".log", ".srt",
            # 0.1.170: more of what people keep as text
            ".vtt", ".tex", ".svg", ".ics", ".vcf", ".gpx", ".kml", ".cfg", ".conf", ".properties", ".gradle", ".kts",
            ".dart", ".scala", ".lua", ".r", ".pl", ".vue", ".svelte", ".scss", ".less", ".bat", ".ps1", ".zsh",
            ".bash", ".mjs", ".cjs", ".hpp", ".m"}
# Read since 0.1.170: RTF documents, e-books (EPUB), notebooks (Jupyter), saved emails (.eml) and ZIP archives (the
# files inside it that Gink reads, and the list of the rest).
MORE_EXT = {".rtf", ".epub", ".ipynb", ".eml", ".zip"}
# voice notes and audio files (0.1.172): what's said in them is heard by Gink's server (with times) before the answer;
# kept with the chat, so Gink can trim, cut, speed up, clean or convert them (services/audio_editor.py)
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".weba", ".amr", ".aif", ".aiff", ".wma"}
DOC_EXT = DOC_EXT | MORE_EXT
MAX_ZIP_FILES = 40                              # read from one archive (the rest are listed)


class AttachmentError(Exception):
    pass


class VideoFile(AttachmentError):
    """A video picked in the file dialog: the chat page takes its frames (main_screen hands it over)."""

    def __init__(self, path: str):
        super().__init__(os.path.basename(path))
        self.path = path


@dataclass
class Attachment:
    name: str
    kind: str                        # "image", "text", "video" or "audio" (0.1.172: its words in .text once heard)
    data_url: str = ""               # images: full-size (resized) JPEG for the AI
    thumb: str = ""                  # images and videos: small preview for the UI
    text: str = ""                   # documents: extracted text
    note: str = ""                   # e.g. "first 60,000 characters", "5 frames \u00b7 0:12"
    pages: Optional[int] = None
    frames: list = field(default_factory=list)     # videos: [{"at": seconds, "data": JPEG data URL}], in order
    duration: float = 0.0                          # videos: seconds
    raw: bytes = field(default=b"", repr=False)    # the file itself (0.1.170): kept with the chat, so Gink can edit it
    entries: list = field(default_factory=list, repr=False)   # an archive's files (0.1.175): [{"path", "size"}]
    path: str = ""                                 # where the file is on this device (0.1.175: big files stay there)
    size: int = 0                                  # its size in bytes (0.1.175)

    def chip(self) -> dict:
        return {"name": self.name, "kind": self.kind, "thumb": self.thumb,
                "note": f"{self.pages} pages" if self.pages else self.note}


def _mmss(seconds) -> str:
    t = int(max(0.0, float(seconds or 0)) + 0.5)          # halves round up, like JavaScript's Math.round
    return f"{t // 60}:{t % 60:02d}"


def video_attachment(name: str, duration, frames) -> Attachment:
    """A video as the chat page sent it: its frames (JPEG data URLs, in order) and its length."""
    name = os.path.basename(str(name or "video"))[:120] or "video"
    good = []
    for f in frames if isinstance(frames, list) else []:
        data = str((f or {}).get("data") or "") if isinstance(f, dict) else ""
        if re.match(r"data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$", data) and len(data) < 3_000_000:
            try:
                at = max(0.0, float(f.get("at") or 0))
            except (TypeError, ValueError):
                at = 0.0
            good.append({"at": round(at, 1), "data": data})
    if not good:
        raise AttachmentError(f"Gink couldn't read {name}. Try an .mp4 video, or send a photo of what you want to show.")
    try:
        length = max(0.0, float(duration or 0))
    except (TypeError, ValueError):
        length = 0.0
    good = sorted(good, key=lambda f: f["at"])[:MAX_PICTURES]
    try:
        thumb = _image_from_bytes(base64.b64decode(good[0]["data"].split(",", 1)[1]), name + ".jpg").thumb
    except Exception:
        thumb = good[0]["data"]
    return Attachment(name=name, kind="video", thumb=thumb, frames=good, duration=length,
                      note=f"{len(good)} frames \u00b7 {_mmss(length)}" if length else f"{len(good)} frames")


def video_problem(name: str, error: str) -> str:
    """Why the page couldn't take frames from a video, in plain words."""
    if error == "slow":
        return f"{name} took too long to open. Try a shorter clip."
    return f"Gink couldn't play {name} here (its format). Try an .mp4 video, or send a photo of what you want to show."


def video_note(a: Attachment, count: int) -> str:
    """The sentence that tells the AI what a video's pictures are."""
    times = ", ".join(_mmss(f["at"]) for f in a.frames[:count])
    length = f" ({_mmss(a.duration)} long)" if a.duration else ""
    return (f"The video \u201c{a.name}\u201d{length} is attached as {count} pictures: frames taken from it in order, at "
            f"{times}. Treat them as one moving scene and describe what happens across them.")


def picture_parts(text: str, attachments) -> list:
    """The message for a vision model: the text (with what any video frames are), then the pictures -- photos first,
    then each video's frames in order, MAX_PICTURES at most."""
    budget, urls, notes = MAX_PICTURES, [], []
    for a in attachments:
        if a.kind == "image" and a.data_url and budget:
            urls.append(a.data_url)
            budget -= 1
    for a in attachments:
        if a.kind == "video" and a.frames and budget:
            take = a.frames[:budget]
            budget -= len(take)
            notes.append(video_note(a, len(take)))
            urls += [f["data"] for f in take]
    photos = any(a.kind == "image" for a in attachments)
    asked = text or ("What happens in this video?" if notes and not photos else "What's in this image?")
    parts = [{"type": "text", "text": "\n\n".join(notes + [asked]) if notes else asked}]
    return parts + [{"type": "image_url", "image_url": {"url": u}} for u in urls]


_IMAGE_MAGIC = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF8", "image/gif"))


def _image_without_pillow(raw: bytes, name: str) -> Attachment:
    """No Pillow: the chat page already shrank the photo to a compact JPEG, so send it as it is."""
    mime = next((m for magic, m in _IMAGE_MAGIC if raw.startswith(magic)), None)
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        mime = "image/webp"
    if not mime:
        raise AttachmentError("Gink can't read this photo on this device. Try a JPEG or PNG.")
    if len(raw) > 6 * 1024 * 1024:
        raise AttachmentError("That photo is too large for this device. Try a smaller one.")
    url = f"data:{mime};base64," + base64.b64encode(raw).decode()
    return Attachment(name=name, kind="image", data_url=url, thumb=url)


def _image_from_bytes(raw: bytes, name: str) -> Attachment:
    try:
        from PIL import Image, ImageOps
    except ImportError:                         # e.g. the 32-bit Android edition (no Pillow there)
        return _image_without_pillow(raw, name)
    if name.lower().endswith((".heic", ".heif")):
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError:
            raise AttachmentError("HEIC photos aren't supported here yet \u2014 export it as JPEG first.")
    try:
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img)
    except Exception:
        raise AttachmentError(f"Couldn't open {name} as an image.")
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        try:
            bg.paste(img, mask=img.convert("RGBA").split()[-1])
        except Exception:
            bg.paste(img.convert("RGB"))
        img = bg
    img = img.convert("RGB")
    full = img.copy()
    full.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buf = io.BytesIO()
    full.save(buf, "JPEG", quality=85, optimize=True)
    thumb = img.copy()
    thumb.thumbnail((160, 160))
    tbuf = io.BytesIO()
    thumb.save(tbuf, "JPEG", quality=75)
    return Attachment(name=name, kind="image",
                      data_url="data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
                      thumb="data:image/jpeg;base64," + base64.b64encode(tbuf.getvalue()).decode())


def _pdf_text(raw: bytes, name: str) -> Attachment:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise AttachmentError("Reading PDFs needs the pypdf package (pip install pypdf).")
    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                raise AttachmentError(f"{name} is password-protected.")
        parts = []
        for i, page in enumerate(reader.pages):
            t = (page.extract_text() or "").strip()
            if t:
                parts.append(f"[Page {i + 1}]\n{t}")
        text = "\n\n".join(parts)
    except AttachmentError:
        raise
    except Exception as exc:
        raise AttachmentError(f"Couldn't read {name}: {exc}")
    if not text.strip():
        raise AttachmentError(f"{name} has no text layer (it's probably a scan). "
                              "Take a photo or screenshot of the page and attach that instead.")
    return _text_attachment(name, text, pages=len(reader.pages))


_TAGS = re.compile(r"<[^<>]*>")


def _xml():
    """The hardened XML reader (defusedxml: no entity tricks like "billion laughs") when it's installed -- it is on
    every platform and the server -- else the standard one (recent Python's expat limits expansion too)."""
    try:
        import defusedxml.ElementTree as safe
        return safe
    except ImportError:
        import xml.etree.ElementTree as ET
        return ET


def _part(z: zipfile.ZipFile, member: str, name: str) -> bytes:
    """One part of an Office file, unless it would unpack too big (a "zip bomb")."""
    info = z.getinfo(member)
    if info.file_size > MAX_PART_BYTES:
        raise AttachmentError(f"{name} is too big to read here ({info.file_size // 1_000_000} MB of text).")
    return z.read(member)


def docx_plain(raw: bytes, name: str = "the file") -> str:
    """A Word document's text (paragraphs, tabs and line breaks kept)."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            xml = _part(z, "word/document.xml", name).decode("utf-8", "ignore")
    except AttachmentError:
        raise
    except Exception:
        raise AttachmentError(f"Couldn't open {name} as a Word document.")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    xml = re.sub(r"<w:br/>", "\n", xml)
    text = _TAGS.sub("", xml)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'")):
        text = text.replace(a, b)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _rel_id(elem) -> str:
    """The r:id of a sheet or slide entry (namespaced -- a slide's plain id="256" is something else)."""
    return next((v for k, v in elem.attrib.items() if k.startswith("{") and _local(k) == "id"), "")


def _col(ref: str) -> int:
    """"C12" -> 2 (the column, from 0)."""
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + (ord(ch.upper()) - 64)
    return n - 1


def _runs(elem) -> str:
    """The text of a shared or inline string (plain <t>, or rich text runs <r><t>; never the phonetic guide <rPh>)."""
    out = []
    for ch in elem:
        tag = _local(ch.tag)
        if tag == "t":
            out.append(ch.text or "")
        elif tag == "r":
            out.append("".join(t.text or "" for t in ch if _local(t.tag) == "t"))
    return "".join(out)


_DATE_FORMATS = set(range(14, 23)) | {45, 46, 47}           # Excel's own date and time formats


def _date_styles(z: zipfile.ZipFile, names: set, name: str) -> dict:
    """{style index: "date" | "datetime" | "time"} -- which cells hold dates, from the workbook's number formats."""
    ET = _xml()
    if "xl/styles.xml" not in names:
        return {}
    try:
        root = ET.fromstring(_part(z, "xl/styles.xml", name))
    except ET.ParseError:
        return {}
    custom = {e.get("numFmtId"): e.get("formatCode", "") for e in root.iter() if _local(e.tag) == "numFmt"}
    xfs = next((e for e in root if _local(e.tag) == "cellXfs"), None)
    out = {}
    for i, xf in enumerate(x for x in (xfs if xfs is not None else []) if _local(x.tag) == "xf"):
        fid = xf.get("numFmtId", "0")
        code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", custom.get(fid, "")).lower()
        if fid.isdigit() and int(fid) in _DATE_FORMATS:
            out[i] = "time" if int(fid) in (18, 19, 20, 21, 45, 46, 47) else "datetime" if int(fid) == 22 else "date"
        elif re.search(r"[dy]", code):
            out[i] = "datetime" if "h" in code else "date"
        elif "h" in code and ("m" in code or "s" in code):
            out[i] = "time"
    return out


def _excel_date(serial: str, kind: str, base_1904: bool) -> str:
    import datetime as _dt
    try:
        days = float(serial)
    except ValueError:
        return serial
    if kind == "time" and 0 <= days < 1:
        secs = round(days * 86400)
        return f"{secs // 3600:02d}:{secs // 60 % 60:02d}"
    try:
        when = (_dt.datetime(1904, 1, 1) if base_1904 else _dt.datetime(1899, 12, 30)) + _dt.timedelta(days=days)
    except OverflowError:
        return serial
    return when.strftime("%Y-%m-%d %H:%M" if kind == "datetime" and (when.hour or when.minute) else "%Y-%m-%d")


def xlsx_plain(raw: bytes, name: str = "the file") -> str:
    """An Excel workbook's sheets, row by row (cells separated by tabs), in the workbook's order."""
    ET = _xml()
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except Exception:
        raise AttachmentError(f"Couldn't open {name} as an Excel workbook.")
    with z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            _part(z, "xl/sharedStrings.xml", name)                 # size checked; read as a stream below
            for _ev, el in ET.iterparse(z.open("xl/sharedStrings.xml"), events=("end",)):
                if _local(el.tag) == "si":
                    shared.append(_runs(el))
                    el.clear()
        sheets, base_1904 = [], False                              # (title, part) in the workbook's order
        dates = _date_styles(z, names, name)
        try:
            book = ET.fromstring(_part(z, "xl/workbook.xml", name))
            base_1904 = any(_local(e.tag) == "workbookPr" and e.get("date1904", "") in ("1", "true") for e in book.iter())
            rels = ET.fromstring(_part(z, "xl/_rels/workbook.xml.rels", name))
            target = {r.get("Id"): r.get("Target", "") for r in rels if _local(r.tag) == "Relationship"}
            for sh in (e for e in book.iter() if _local(e.tag) == "sheet"):
                rid = _rel_id(sh)
                path = target.get(rid, "").lstrip("/")
                path = path if path.startswith("xl/") else "xl/" + path
                if path in names:
                    sheets.append((sh.get("name") or path, path))
        except (KeyError, ET.ParseError):
            pass
        if not sheets:
            found = sorted((n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml$", n)),
                           key=lambda n: int(re.findall(r"\d+", n)[-1]))
            sheets = [(f"Sheet {i}", n) for i, n in enumerate(found, 1)]
        out = []
        for title, path in sheets[:MAX_SHEETS]:
            _part(z, path, name)
            rows, more = [], False
            for _ev, el in ET.iterparse(z.open(path), events=("end",)):
                if _local(el.tag) != "row":
                    continue
                if len(rows) >= MAX_SHEET_ROWS:
                    more = True
                    break
                cells = {}
                for c in el:
                    if _local(c.tag) != "c":
                        continue
                    kind, value = c.get("t", ""), ""
                    v = next((x for x in c if _local(x.tag) == "v"), None)
                    if kind == "s" and v is not None and (v.text or "").strip().isdigit():
                        i = int(v.text)
                        value = shared[i] if i < len(shared) else ""
                    elif kind == "inlineStr":
                        value = "".join(_runs(x) for x in c if _local(x.tag) == "is")
                    elif kind == "b" and v is not None:
                        value = "TRUE" if (v.text or "").strip() == "1" else "FALSE"
                    elif v is not None:
                        value = v.text or ""
                        style = c.get("s", "")
                        if kind in ("", "n") and style.isdigit() and int(style) in dates and value:
                            value = _excel_date(value, dates[int(style)], base_1904)   # 46353 -> 2026-11-27
                    ref = c.get("r", "")
                    cells[_col(ref) if ref else len(cells)] = " ".join(value.split())
                el.clear()
                if any(cells.values()):
                    width = max(cells) + 1
                    rows.append("\t".join(cells.get(i, "") for i in range(min(width, 200))).rstrip("\t"))
            if rows:
                out.append(f"[Sheet: {title}]" + (f" (the first {MAX_SHEET_ROWS:,} rows)" if more else "") + "\n"
                           + "\n".join(rows))
        if len(sheets) > MAX_SHEETS:
            out.append(f"(and {len(sheets) - MAX_SHEETS} more sheets)")
    return "\n\n".join(out).strip()


def pptx_plain(raw: bytes, name: str = "the file") -> str:
    """A PowerPoint deck: each slide's text in order, with its speaker notes."""
    ET = _xml()
    import posixpath
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except Exception:
        raise AttachmentError(f"Couldn't open {name} as a PowerPoint deck.")

    def paragraphs(xml: bytes) -> str:
        root = ET.fromstring(xml)
        lines = []
        for p in (e for e in root.iter() if _local(e.tag) == "p"):
            line = "".join(t.text or "" for t in p.iter() if _local(t.tag) == "t").strip()
            if line:
                lines.append(line)
        return "\n".join(lines)
    with z:
        names = set(z.namelist())
        order = []
        try:
            pres = ET.fromstring(_part(z, "ppt/presentation.xml", name))
            rels = ET.fromstring(_part(z, "ppt/_rels/presentation.xml.rels", name))
            target = {r.get("Id"): r.get("Target", "") for r in rels if _local(r.tag) == "Relationship"}
            for sid in (e for e in pres.iter() if _local(e.tag) == "sldId"):
                rid = _rel_id(sid)
                path = posixpath.normpath(posixpath.join("ppt", target.get(rid, "")))
                if path in names:
                    order.append(path)
        except (KeyError, ET.ParseError):
            pass
        if not order:
            order = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                           key=lambda n: int(re.findall(r"\d+", n)[-1]))
        out = []
        for i, path in enumerate(order[:300], 1):
            try:
                text = paragraphs(_part(z, path, name))
            except ET.ParseError:
                continue
            notes = ""
            rel = posixpath.join(posixpath.dirname(path), "_rels", posixpath.basename(path) + ".rels")
            if rel in names:
                try:
                    for r in ET.fromstring(_part(z, rel, name)):
                        if r.get("Type", "").endswith("/notesSlide"):
                            npath = posixpath.normpath(posixpath.join(posixpath.dirname(path), r.get("Target", "")))
                            if npath in names:
                                notes = paragraphs(_part(z, npath, name))
                except ET.ParseError:
                    pass
            notes = "\n".join(line for line in notes.splitlines() if not line.isdigit())   # the slide number
            if text or notes:
                out.append(f"[Slide {i}]\n{text}" + (f"\n(Speaker notes: {notes})" if notes else ""))
    return "\n\n".join(out).strip()


def odf_plain(raw: bytes, name: str = "the file") -> str:
    """An OpenDocument file (LibreOffice: .odt, .ods, .odp): paragraphs, table rows (cells by tabs), slides."""
    ET = _xml()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            xml = _part(z, "content.xml", name)
    except AttachmentError:
        raise
    except Exception:
        raise AttachmentError(f"Couldn't open {name} as an OpenDocument file.")
    out, slide = [], 0
    fields = ("page-number", "page-count", "date", "time")       # a footer's "<number>": not the content

    def text_of(e) -> str:
        parts = [e.text or ""]
        for ch in e:
            tag = _local(ch.tag)
            parts.append("\t" if tag == "tab" else " " if tag == "s" else "\n" if tag == "line-break" else
                         "" if tag in fields else text_of(ch))
            parts.append(ch.tail or "")
        return "".join(parts)

    def walk(e, out):
        nonlocal slide
        for ch in e:
            tag = _local(ch.tag)
            role = next((v for k, v in ch.attrib.items() if _local(k) == "class"), "")
            if tag == "frame" and role in ("page-number", "date-time", "footer", "header"):
                continue
            if tag == "page":                                     # a slide
                slide += 1
                out.append(f"[Slide {slide}]")
                walk(ch, out)
            elif tag == "notes":                                  # its speaker notes
                said = []
                walk(ch, said)
                if said:
                    out.append("(Speaker notes: " + " ".join(said) + ")")
            elif tag == "table-row":
                cells = []
                for c in ch:
                    if _local(c.tag) == "table-cell":
                        cells.append(" ".join(text_of(c).split()))
                        rep = next((v for k, v in c.attrib.items() if _local(k) == "number-columns-repeated"), "1")
                        if rep.isdigit() and int(rep) > 1:          # empty columns between cells, kept in place
                            cells += [cells[-1]] * max(0, min(int(rep), 200 - len(cells)) - 1)
                row = "\t".join(cells).rstrip("\t")
                if row.strip():
                    out.append(row)
            elif tag in ("p", "h"):
                line = text_of(ch).strip()
                if line:
                    out.append(line)
            elif tag == "table":
                title = next((v for k, v in ch.attrib.items() if _local(k) == "name"), "")
                if title and xml_kind == "spreadsheet":
                    out.append(f"[Sheet: {title}]")
                walk(ch, out)
            else:
                walk(ch, out)
    root = None
    try:
        root = ET.fromstring(xml)
        body = next((e for e in root.iter() if _local(e.tag) == "body"), root)
        xml_kind = next((_local(e.tag) for e in body), "text")
        walk(body, out)
    except ET.ParseError:
        raise AttachmentError(f"Couldn't read {name}: it looks damaged.")
    return "\n".join(out[:20000]).strip()


def office_plain(raw: bytes, name: str) -> str:
    """Any Office or OpenDocument file's text, by its extension."""
    ext = os.path.splitext(name.lower())[1]
    if ext == ".docx":
        return docx_plain(raw, name)
    if ext in (".xlsx", ".xlsm"):
        return xlsx_plain(raw, name)
    if ext == ".pptx":
        return pptx_plain(raw, name)
    if ext in (".odt", ".ods", ".odp"):
        return odf_plain(raw, name)
    raise AttachmentError(f"Gink can't read {ext} files yet.")


def _office_text(raw: bytes, name: str) -> Attachment:
    try:
        text = office_plain(raw, name)
    except AttachmentError:
        raise
    except Exception:
        raise AttachmentError(f"Couldn't read {name}: it looks damaged.")
    if not text:
        raise AttachmentError(f"{name} looks empty.")
    slides = text.count("[Slide ")
    out = _text_attachment(name, text)
    if slides and not out.note:
        out.note = f"{slides} slide{'s' if slides != 1 else ''}"
    return out


def _docx_text(raw: bytes, name: str) -> Attachment:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            xml = _part(z, "word/document.xml", name).decode("utf-8", "ignore")
    except AttachmentError:
        raise
    except Exception:
        raise AttachmentError(f"Couldn't open {name} as a Word document.")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    xml = re.sub(r"<w:br/>", "\n", xml)
    text = _TAGS.sub("", xml)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'")):
        text = text.replace(a, b)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise AttachmentError(f"{name} looks empty.")
    return _text_attachment(name, text)


def _text_attachment(name: str, text: str, pages: Optional[int] = None) -> Attachment:
    note = ""
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
        note = f"first {MAX_TEXT_CHARS:,} characters"
    return Attachment(name=name, kind="text", text=text, note=note, pages=pages)


def _big_files():
    """services/big_files.py (0.1.175) -- in the server's image the modules sit side by side."""
    try:
        from . import big_files
    except ImportError:
        import big_files
    return big_files


def load_bytes(raw: bytes, name: str, max_bytes: int = 0) -> Attachment:
    """max_bytes: a larger limit than MAX_FILE_BYTES (the server reads files sent in parts, 0.1.173)."""
    att = _load_bytes(raw, name, max_bytes)
    att.raw = bytes(raw)                            # the file itself, for edits (0.1.170)
    att.size = len(raw)
    ext = os.path.splitext(name.lower())[1]
    if att.kind == "text" and ext not in OFFICE_EXT and ext not in (".epub", ".docm", ".pptm") and \
            sniff(raw[:600]) in ("zip", "tar", "gzip", "bzip2", "xz"):
        try:                                        # an archive: its files, so any of them can be read by name (0.1.175)
            att.entries = _big_files().entries(io.BytesIO(raw), name)["entries"]
        except Exception:                           # noqa: BLE001 -- not an archive after all
            pass
    return att


def _load_bytes(raw: bytes, name: str, max_bytes: int = 0) -> Attachment:
    if len(raw) > (max_bytes or MAX_FILE_BYTES):
        raise AttachmentError(f"{name} is over {(max_bytes or MAX_FILE_BYTES) // (1024 * 1024)} MB.")
    ext = os.path.splitext(name.lower())[1]
    if ext in IMAGE_EXT or ext in MORE_IMAGE_EXT:
        try:
            return _image_from_bytes(raw, name)
        except AttachmentError as exc:
            if ext in IMAGE_EXT - {".heic", ".heif"}:
                raise
            return describe_any(raw, name, str(exc))          # (0.1.173) still attached, with what it is
    if ext == ".pdf":
        return _pdf_text(raw, name)
    if ext == ".docx":
        return _docx_text(raw, name)
    if ext in OFFICE_EXT:
        return _office_text(raw, name)
    if ext in MORE_EXT:
        return _text_attachment(name, _more_text(raw, name, ext))
    if ext in (".doc", ".xls", ".ppt"):                 # (0.1.173) the words inside it, and how to get the rest
        return describe_any(raw, name, f"it's in an old Office format: for everything in it, save it as {ext}x "
                                       f"(File > Save As) and attach that")
    if ext in AUDIO_EXT:
        return audio_attachment(raw, name)
    if ext in VIDEO_EXT:
        raise AttachmentError(f"Drag {name} into the message box: Gink takes a few frames from a video there.")
    if ext in TEXT_EXT or not ext:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = raw.decode("latin-1")
            except Exception:
                return describe_any(raw, name)
        if "\x00" in text[:2000]:
            return describe_any(raw, name)              # not text after all: what it is
        return _text_attachment(name, text)
    return describe_any(raw, name)                      # (0.1.173) any file: attached, with what it is and holds


# ---------------------------------------------------------------- any file (0.1.173)
# Dropped or attached files Gink can't fully read are still attached: what kind of file it is (from its first bytes,
# then its name), its size, and what can be read from it -- an archive's list of files (and the text ones inside), a
# database's tables and first rows, the words inside an old Office file or another binary file. Photos in formats a
# browser can't show (TIFF, BMP, PSD, ICO...) become JPEG pictures when Pillow is here.
MORE_IMAGE_EXT = {".tif", ".tiff", ".ico", ".psd", ".tga", ".ppm", ".pgm", ".pbm", ".jfif", ".dib", ".icns", ".avif"}
KINDS_BY_EXT = {
    ".apk": "an Android app", ".aab": "an Android app bundle", ".ipa": "an iPhone app", ".exe": "a Windows program",
    ".msi": "a Windows installer", ".dll": "a Windows library", ".dmg": "a Mac disk image", ".pkg": "a Mac installer",
    ".app": "a Mac app", ".deb": "a Linux package", ".rpm": "a Linux package", ".appimage": "a Linux app",
    ".iso": "a disk image", ".img": "a disk image", ".psd": "a Photoshop image", ".ai": "an Illustrator drawing",
    ".sketch": "a Sketch design", ".fig": "a Figma file", ".xd": "an Adobe XD design", ".indd": "an InDesign layout",
    ".dwg": "an AutoCAD drawing", ".dxf": "a CAD drawing", ".skp": "a SketchUp model", ".blend": "a Blender scene",
    ".stl": "a 3D model", ".obj": "a 3D model", ".fbx": "a 3D model", ".glb": "a 3D model", ".gltf": "a 3D model",
    ".3mf": "a 3D printing model", ".ttf": "a font", ".otf": "a font", ".woff": "a web font", ".woff2": "a web font",
    ".db": "a database", ".sqlite": "a database", ".sqlite3": "a database", ".mdb": "an Access database",
    ".accdb": "an Access database", ".bak": "a backup", ".bin": "binary data", ".dat": "a data file",
    ".torrent": "a torrent file", ".key": "a Keynote presentation", ".pages": "a Pages document",
    ".numbers": "a Numbers spreadsheet", ".heic": "an iPhone photo (HEIC)", ".heif": "a HEIF photo",
    ".raw": "a camera RAW photo", ".cr2": "a Canon RAW photo", ".nef": "a Nikon RAW photo", ".arw": "a Sony RAW photo",
    ".dng": "a RAW photo", ".jar": "a Java program", ".class": "a Java class", ".pyc": "compiled Python",
    ".wasm": "WebAssembly code", ".so": "a Linux library", ".dylib": "a Mac library", ".msg": "an Outlook email",
    ".pst": "an Outlook mailbox", ".vsdx": "a Visio diagram", ".mpp": "a Project plan", ".pub": "a Publisher document",
    ".doc": "a Word document (old format)", ".xls": "an Excel workbook (old format)",
    ".ppt": "a PowerPoint deck (old format)", ".7z": "a 7-Zip archive", ".rar": "a RAR archive", ".tar": "a TAR archive",
    ".gz": "a gzip file", ".tgz": "a TAR archive (gzip)", ".bz2": "a bzip2 file", ".xz": "an XZ file",
    ".parquet": "a Parquet table", ".avro": "an Avro data file", ".npy": "a NumPy array", ".pkl": "a Python pickle",
    ".h5": "an HDF5 data file", ".mat": "a MATLAB data file", ".sav": "an SPSS data file", ".dta": "a Stata data file",
    ".swf": "a Flash file", ".epub": "an e-book", ".mobi": "an e-book (Kindle)", ".azw3": "an e-book (Kindle)",
    ".cbz": "a comic book", ".cbr": "a comic book", ".kmz": "a Google Earth map", ".shp": "a map shapefile",
    ".gpkg": "a map database", ".mid": "a MIDI song", ".midi": "a MIDI song",
}
_MAGIC = ((b"PK\x03\x04", "zip"), (b"PK\x05\x06", "zip"), (b"\x1f\x8b", "gzip"), (b"7z\xbc\xaf\x27\x1c", "7z"),
          (b"Rar!\x1a\x07", "rar"), (b"BZh", "bzip2"), (b"\xfd7zXZ\x00", "xz"), (b"SQLite format 3\x00", "sqlite"),
          (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "ole"), (b"\x7fELF", "elf"), (b"MZ", "exe"), (b"8BPS", "psd"),
          (b"%PDF", "pdf"), (b"{\\rtf", "rtf"), (b"\xcf\xfa\xed\xfe", "macho"), (b"\xce\xfa\xed\xfe", "macho"),
          (b"\xca\xfe\xba\xbe", "macho"), (b"wOFF", "font"), (b"wOF2", "font"), (b"OTTO", "font"),
          (b"\x00\x01\x00\x00\x00", "font"), (b"\x00asm", "wasm"), (b"PAR1", "parquet"), (b"\x93NUMPY", "npy"),
          (b"OggS", "ogg"), (b"fLaC", "flac"), (b"ID3", "mp3"), (b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpeg"),
          (b"GIF8", "gif"), (b"BM", "bmp"), (b"II*\x00", "tiff"), (b"MM\x00*", "tiff"))
_MAGIC_KINDS = {"zip": "a ZIP archive", "gzip": "a gzip file", "7z": "a 7-Zip archive", "rar": "a RAR archive",
                "bzip2": "a bzip2 file", "xz": "an XZ file", "sqlite": "an SQLite database",
                "ole": "an old Microsoft Office file", "elf": "a Linux program", "exe": "a Windows program",
                "psd": "a Photoshop image", "pdf": "a PDF", "rtf": "an RTF document", "macho": "a Mac program",
                "font": "a font", "wasm": "WebAssembly code", "parquet": "a Parquet table", "npy": "a NumPy array",
                "ogg": "Ogg audio", "flac": "FLAC audio", "mp3": "MP3 audio", "png": "a PNG picture",
                "jpeg": "a JPEG picture", "gif": "a GIF picture", "bmp": "a BMP picture", "tiff": "a TIFF picture",
                "tar": "a TAR archive", "mp4": "an MP4 video or audio file", "wav": "WAV audio", "avi": "an AVI video",
                "webp": "a WebP picture", "text": "a text file"}
DESCRIBE_CHARS = 20_000                         # the most text taken from a file Gink can't fully read


def sniff(raw: bytes) -> str:
    """What a file is by its first bytes: "zip", "sqlite", "ole", "exe", "text"... or ""."""
    head = raw[:64]
    for magic, kind in _MAGIC:
        if head.startswith(magic):
            return kind
    if len(raw) > 262 and raw[257:262] == b"ustar":
        return "tar"
    if head[4:8] == b"ftyp":
        return "mp4"
    if head[:4] == b"RIFF":
        return {b"WAVE": "wav", b"AVI ": "avi", b"WEBP": "webp"}.get(head[8:12], "")
    sample = raw[:4096]
    if sample and b"\x00" not in sample:
        try:
            sample.decode("utf-8")
            return "text"
        except UnicodeDecodeError:
            pass
    return ""


def words_in(raw: bytes, limit: int = DESCRIBE_CHARS) -> str:
    """The readable words inside a binary file (runs of letters in its bytes, and in UTF-16 -- old Office files keep
    their text that way), in order, without repeats of the same run."""
    runs, seen, total = [], set(), 0
    for m in re.finditer(rb"(?:[\x20-\x7e\xc0-\xff][\x20-\x7e\x80-\xff]{5,})|(?:(?:[\x20-\x7e]\x00){6,})", raw[:40_000_000]):
        piece = m.group(0)
        text = piece.decode("utf-16-le", "ignore") if piece[1:2] == b"\x00" else piece.decode("utf-8", "ignore") or \
            piece.decode("latin-1", "ignore")
        text = " ".join(text.split())
        letters = sum(ch.isalpha() for ch in text)
        if len(text) < 6 or letters < len(text) * 0.6 or text in seen:
            continue
        seen.add(text)
        runs.append(text)
        total += len(text) + 1
        if total >= limit:
            break
    return "\n".join(runs)[:limit]


def _tar_list(raw: bytes, name: str) -> str:
    import tarfile
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as t:
        members = [m for m in t.getmembers() if m.isfile()]
        out, used = [f"{len(members)} file{'' if len(members) == 1 else 's'}:"], 0
        for m in members[:400]:
            out.append(f"- {m.name} ({human_size(m.size)})")
        if len(members) > 400:
            out.append(f"... and {len(members) - 400} more")
        for m in members:                                  # the small text files inside, read
            if used > MAX_TEXT_CHARS or m.size > 200_000 or os.path.splitext(m.name.lower())[1] not in TEXT_EXT:
                continue
            f = t.extractfile(m)
            if f is None:
                continue
            piece = f.read(200_000).decode("utf-8", "replace")[:20000]
            out.append(f"--- {m.name} ---\n{piece}")
            used += len(piece)
    return "\n".join(out)


def _sqlite_summary(raw: bytes) -> str:
    """A database's tables: their columns, how many rows, and the first few rows."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "db.sqlite")
        with open(path, "wb") as f:
            f.write(raw)
        return sqlite_summary_path(path)


def sqlite_summary_path(path: str, seconds: float = 20.0) -> str:
    """A database file's tables (read-only, never changed): their columns, how many rows (counting stops after a few
    seconds in a huge table: "many rows"), and the first few rows."""
    import sqlite3
    import time as _time
    from pathlib import Path
    con = sqlite3.connect(Path(path).absolute().as_uri() + "?mode=ro&immutable=1", uri=True)
    deadline = [0.0]
    con.set_progress_handler(lambda: 1 if deadline[0] and _time.monotonic() > deadline[0] else 0, 20000)
    try:
        out = []
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()]
        started = _time.monotonic()
        for table in tables[:30]:
            q = '"' + table.replace('"', '""') + '"'
            cols = [r[1] for r in con.execute(f"PRAGMA table_info({q})").fetchall()]
            deadline[0] = _time.monotonic() + max(1.0, seconds - (_time.monotonic() - started)) / 2
            try:
                count = con.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0]
                many = f"{count:,} row{'' if count == 1 else 's'}"
            except sqlite3.OperationalError:            # a huge table: counting it would take too long
                many = "many rows"
            deadline[0] = _time.monotonic() + 5
            try:
                rows = con.execute(f"SELECT * FROM {q} LIMIT 5").fetchall()
            except sqlite3.OperationalError:
                rows = []
            deadline[0] = 0.0
            out.append(f"Table {table} ({many}): " + ", ".join(cols))
            out += ["  " + " | ".join(f"[{len(v):,} bytes]" if isinstance(v, (bytes, bytearray, memoryview))
                                      else str(v)[:60] for v in row) for row in rows]
        if len(tables) > 30:
            out.append(f"... and {len(tables) - 30} more tables")
        return "\n".join(out) or "No tables."
    finally:
        con.close()


def describe_any(raw: bytes, name: str, why: str = "") -> Attachment:
    """A file Gink can't fully read, attached anyway: what it is, its size and whatever can be read from it."""
    ext = os.path.splitext(name.lower())[1]
    found = sniff(raw)
    kind = KINDS_BY_EXT.get(ext) or _MAGIC_KINDS.get(found) or (f"a {ext[1:].upper()} file" if ext else "a file")
    if found == "zip" and kind != _MAGIC_KINDS["zip"] and "archive" not in kind:
        kind += " (a ZIP archive inside)"
    size = human_size(len(raw))
    inside, how = "", ""
    try:
        if found == "zip":
            inside, how = _zip_text(raw, name), "What's in it"
        elif found == "tar" or (found in ("gzip", "bzip2", "xz") and ext in (".tgz", ".tar", ".gz", ".bz2", ".xz")
                                and _is_tar(raw)):
            inside, how = _tar_list(raw, name), "What's in it"
            kind = "a TAR archive" + ({"gzip": " (gzip)", "bzip2": " (bzip2)", "xz": " (XZ)"}.get(found, ""))
        elif found == "gzip":
            import gzip
            data = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(MAX_TEXT_CHARS * 4)
            if sniff(data) == "text":
                inside, how = data.decode("utf-8", "replace")[:MAX_TEXT_CHARS], "What's in it (unpacked)"
        elif found == "sqlite":
            inside, how = _sqlite_summary(raw), "Its tables"
        elif found == "rtf":
            inside, how = rtf_plain(raw)[:MAX_TEXT_CHARS], "Its words"
        elif found == "text":
            inside, how = raw.decode("utf-8", "replace")[:MAX_TEXT_CHARS], "Its text"
    except Exception:                                    # noqa: BLE001 -- a damaged archive: its words, below
        inside = ""
    if not inside and found not in ("png", "jpeg", "gif", "mp3", "ogg", "flac", "wav", "mp4", "avi", "webp"):
        inside = words_in(raw)
        how = "Words found inside it" if inside else ""
    head = f"[{name}: {kind}, {size}. Gink can't open everything in this kind of file"
    head += f" -- {why.rstrip('.')}.]" if why else ", so here is what it could read.]" if inside else \
        "; it is attached so you can talk about it.]"
    text = head + (f"\n{how}:\n{inside}" if inside else "")
    short = kind[2:] if kind.startswith("a ") else kind[3:] if kind.startswith("an ") else kind
    return Attachment(name=name, kind="text", text=text[:MAX_TEXT_CHARS + 600], note=f"{size} · {short}")


def _is_tar(raw: bytes) -> bool:
    import tarfile
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as t:
            return t.next() is not None
    except Exception:                                    # noqa: BLE001
        return False


# ---------------------------------------------------------------- more formats (0.1.170)
def rtf_plain(raw: bytes) -> str:
    """An RTF document's words: its groups of fonts, colours, styles and pictures left out, \\par a new line,
    \\'e9 and \\u233 the letters they stand for."""
    text = raw.decode("latin-1", "replace")
    out, stack, skip, i, n = [], [], False, 0, len(text)
    uc_skip = 1
    destinations = ("fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer", "themedata",
                    "datastore", "latentstyles", "listtable", "listoverridetable", "rsidtbl", "generator", "xmlnstbl",
                    "mmathPr", "fldinst", "filetbl", "revtbl", "pgdsctbl", "colorschememapping")
    while i < n:
        ch = text[i]
        if ch == "{":
            stack.append(skip)
            i += 1
            if text.startswith("\\*", i):
                skip = True
            continue
        if ch == "}":
            skip = stack.pop() if stack else False
            i += 1
            continue
        if ch == "\\":
            m = re.match(r"\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\(.)", text[i:i + 40])
            if not m:
                i += 1
                continue
            word, arg, hexa, other = m.group(1), m.group(2), m.group(3), m.group(4)
            i += m.end()
            if skip:
                continue
            if hexa:
                try:
                    out.append(bytes([int(hexa, 16)]).decode("cp1252"))
                except UnicodeDecodeError:
                    pass
            elif other is not None:
                out.append({"~": "\u00a0", "-": "", "_": "-", "\n": "\n", "\r": "\n"}.get(other, other))
            elif word in destinations:
                skip = True
            elif word in ("par", "line", "row", "sect", "page"):
                out.append("\n")
            elif word == "tab" or word == "cell":
                out.append("\t")
            elif word == "uc" and arg:
                uc_skip = int(arg)
            elif word == "u" and arg:
                code = int(arg)
                out.append(chr(code + 65536 if code < 0 else code))
                for _ in range(uc_skip):                      # the stand-in letter(s) after it: a \\'hh is one
                    if text.startswith("\\'", i):
                        i += 4
                    elif i < n and text[i] not in "\\{}":
                        i += 1
            elif word in ("emdash", "endash"):
                out.append("\u2014" if word == "emdash" else "\u2013")
            elif word in ("lquote", "rquote"):
                out.append("\u2019" if word == "rquote" else "\u2018")
            elif word in ("ldblquote", "rdblquote"):
                out.append("\u201c" if word == "ldblquote" else "\u201d")
            elif word == "bullet":
                out.append("\u2022")
            continue
        if not skip and ch not in "\r\n":
            out.append(ch)
        i += 1
    return re.sub(r"\n{3,}", "\n\n", "".join(out)).strip()


def _html_plain(markup: str) -> str:
    t = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", "", markup)
    t = re.sub(r"(?i)<(br|/p|/div|/li|/tr|/h\d|/title)[^>]*>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    import html as _h
    return re.sub(r"\n\s*\n+", "\n\n", _h.unescape(t)).strip()


def _more_text(raw: bytes, name: str, ext: str) -> str:
    try:
        if ext == ".rtf":
            text = rtf_plain(raw)
        elif ext == ".epub":
            text = _epub_text(raw, name)
        elif ext == ".ipynb":
            text = _notebook_text(raw)
        elif ext == ".eml":
            text = _email_text(raw)
        else:
            text = _zip_text(raw, name)
    except AttachmentError:
        raise
    except Exception as exc:
        raise AttachmentError(f"Couldn't read {name} ({exc.__class__.__name__}).")
    if not text.strip():
        raise AttachmentError(f"{name} has no text Gink can read.")
    return text


def _epub_text(raw: bytes, name: str) -> str:
    """An e-book's chapters, in reading order."""
    import posixpath
    z = zipfile.ZipFile(io.BytesIO(raw))
    _check_zip(z, name)
    container = z.read("META-INF/container.xml").decode("utf-8", "replace")
    opf_path = re.search(r'full-path="([^"]+)"', container).group(1)
    opf = z.read(opf_path).decode("utf-8", "replace")
    items = {m.group(1): m.group(2) for m in re.finditer(r'<item\b[^>]*?id="([^"]+)"[^>]*?href="([^"]+)"', opf)}
    items.update({m.group(2): m.group(1) for m in re.finditer(r'<item\b[^>]*?href="([^"]+)"[^>]*?id="([^"]+)"', opf)})
    title = re.search(r"<dc:title[^>]*>([^<]+)</dc:title>", opf)
    out = [f"Book: {title.group(1).strip()}"] if title else []
    base = posixpath.dirname(opf_path)
    total = 0
    for idref in re.findall(r'<itemref\b[^>]*?idref="([^"]+)"', opf):
        href = items.get(idref)
        if not href:
            continue
        part = posixpath.normpath(posixpath.join(base, href))
        try:
            text = _html_plain(z.read(part).decode("utf-8", "replace"))
        except KeyError:
            continue
        if text:
            out.append(text)
            total += len(text)
        if total > MAX_TEXT_CHARS * 2:
            break
    return "\n\n".join(out)


def _notebook_text(raw: bytes) -> str:
    nb = json.loads(raw.decode("utf-8"))
    lang = ((nb.get("metadata") or {}).get("kernelspec") or {}).get("language") or "python"
    out = []
    for i, cell in enumerate(nb.get("cells") or [], 1):
        src = "".join(cell.get("source") or []) if isinstance(cell.get("source"), list) else str(cell.get("source") or "")
        if cell.get("cell_type") == "code":
            out.append(f"[cell {i}, code]\n```{lang}\n{src}\n```")
            for o in cell.get("outputs") or []:
                said = o.get("text") or (o.get("data") or {}).get("text/plain") or ""
                said = "".join(said) if isinstance(said, list) else str(said)
                if said.strip():
                    out.append("[output]\n" + said.strip()[:3000])
                if (o.get("data") or {}).get("image/png"):
                    out.append("[output: a picture]")
        else:
            out.append(f"[cell {i}, {cell.get('cell_type') or 'text'}]\n{src}")
    return "\n\n".join(out)


def _email_text(raw: bytes) -> str:
    """A saved email: who sent it to whom, when, its subject, its words and the names of its attachments."""
    from email import policy
    from email.parser import BytesParser
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    head = [f"{k}: {msg[k]}" for k in ("From", "To", "Cc", "Date", "Subject") if msg[k]]
    body = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if body is not None:
        text = body.get_content()
        if body.get_content_type() == "text/html":
            text = _html_plain(text)
    files = [p.get_filename() for p in msg.iter_attachments() if p.get_filename()]
    if files:
        head.append("Attachments: " + ", ".join(files))
    return "\n".join(head) + "\n\n" + str(text or "").strip()


def _check_zip(z, name: str) -> None:
    total = 0
    for info in z.infolist():
        if info.file_size > MAX_PART_BYTES:
            raise AttachmentError(f"{name} holds a file too big to read here.")
        total += info.file_size
    if total > 8 * MAX_PART_BYTES:
        raise AttachmentError(f"{name} is too big to read here.")


def _zip_text(raw: bytes, name: str) -> str:
    """An archive: the files in it Gink reads (their text, each in its part), then the list of the others."""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise AttachmentError(f"Couldn't open {name}: it looks damaged.")
    _check_zip(z, name)
    files = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith(("__MACOSX/", "."))
             and "/." not in i.filename]
    readable = TEXT_EXT | (DOC_EXT - {".zip"})
    out, others, used, n = [f"Archive {name}: {len(files)} files."], [], 0, 0
    for info in files:
        ext = os.path.splitext(info.filename.lower())[1]
        if ext not in readable or n >= MAX_ZIP_FILES or used > MAX_TEXT_CHARS * 2:
            others.append(f"{info.filename} ({human_size(info.file_size)})")
            continue
        try:
            att = _load_bytes(z.read(info), os.path.basename(info.filename))
        except Exception:
            others.append(f"{info.filename} ({human_size(info.file_size)})")
            continue
        piece = att.text[:20000]
        out.append(f"--- {info.filename} ---\n{piece}")
        used += len(piece)
        n += 1
    if others:
        out.append("Also in it: " + ", ".join(others[:200]) + (" ..." if len(others) > 200 else ""))
    return "\n\n".join(out)


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB"):
        if n < 1024 or unit == "MB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} MB"


def load_path(path: str) -> Attachment:
    """A file on this device. A big one (0.1.175: any size) is read in pieces where it is -- an archive's list and
    the files that explain it, a document's text, the start and end of a long text (services/big_files.py)."""
    path = str(path)
    if os.path.splitext(path.lower())[1] in VIDEO_EXT:
        raise VideoFile(path)                       # the chat page takes its frames (main_screen.hand_video)
    try:
        size = os.path.getsize(path)
        if size > MAX_FILE_BYTES:
            with open(path, "rb") as f:
                return _big_files().describe(f, os.path.basename(path), size, path=path)
        with open(path, "rb") as f:
            raw = f.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise AttachmentError(f"Couldn't open the file: {exc}")
    att = load_bytes(raw, os.path.basename(path))
    att.path = path
    return att


def archive_parts(att: Attachment, message: str, limit: int = 3) -> list:
    """The files inside an attached archive that a message names ("what does src/app.py do?") -> attachments of
    their own, read from the archive on this device (its path, or the file itself when it's small). (0.1.175)"""
    if not getattr(att, "entries", None) or not message:
        return []
    try:
        big_files = _big_files()
        paths = [e.get("path", "") for e in att.entries if e.get("path")]
        out = []
        for p in big_files.mentioned(paths, message, limit):
            try:
                if att.path and os.path.isfile(att.path):
                    with open(att.path, "rb") as f:
                        out.append(big_files.describe_entry(f, att.name, p))
                elif att.raw:
                    out.append(big_files.describe_entry(io.BytesIO(att.raw), att.name, p))
            except AttachmentError:
                continue
        return out
    except Exception:                               # noqa: BLE001 -- the message still goes, without them
        return []


def load_data_url(data_url: str, name: str) -> Attachment:
    """From the chat page (pasted or dropped files)."""
    m = re.match(r"data:([^;,]*)(;base64)?,(.*)", data_url or "", re.S)
    if not m:
        raise AttachmentError("That file couldn't be read.")
    raw = base64.b64decode(m.group(3)) if m.group(2) else m.group(3).encode()
    if not os.path.splitext(name)[1] and m.group(1).startswith("image/"):
        name += "." + m.group(1).split("/")[1].replace("jpeg", "jpg")
    return load_bytes(raw, name)


def audio_attachment(raw: bytes, name: str) -> Attachment:
    """A voice note or audio file: its length when this device can tell; what's said is heard later (by the server)."""
    note = "audio"
    try:
        from . import audio_editor
        if audio_editor.available():
            secs = audio_editor.info(raw, name).get("seconds") or 0
            if secs:
                note = f"audio \u00b7 {_mmss(secs)}"
    except Exception:
        pass
    return Attachment(name=os.path.basename(name)[:120] or "audio", kind="audio", note=note)


def build_prompt_text(message: str, attachments) -> str:
    """User message + the text of any attached documents (and what's said in attached audio), for the AI -- and
    (0.1.175) the files inside an attached archive that the message names."""
    docs = [a for a in attachments if a.kind in ("text", "audio")]
    if not docs:
        return message
    blocks = []
    for a in docs:
        extra = f" ({a.note})" if a.note else ""
        if a.kind == "audio":
            heard = a.text or "(An audio file. What's said in it couldn't be heard here.)"
            blocks.append(f'<attached_audio name="{a.name}"{extra}>\n{heard}\n</attached_audio>')
            continue
        blocks.append(f'<attached_file name="{a.name}"{extra}>\n{a.text}\n</attached_file>')
        for part in archive_parts(a, message):
            if part.kind == "text" and part.text:
                more = f" ({part.note})" if part.note else ""
                blocks.append(f'<attached_file name="{part.name}"{more}>\n{part.text}\n</attached_file>')
    ask = message or "Please read the attached file(s) and summarise the important points."
    return "\n\n".join(blocks) + "\n\n" + ask


def history_text(message: str, attachments) -> str:
    """What gets saved to chat history (names only, not contents)."""
    if not attachments:
        return message
    names = ", ".join(a.name for a in attachments)
    return (message + "\n\n" if message else "") + f"\U0001F4CE {names}"
