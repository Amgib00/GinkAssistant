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
            ".rb", ".php", ".swift", ".sql", ".html", ".htm", ".css", ".sh", ".log", ".srt"}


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
    kind: str                        # "image", "text" or "video"
    data_url: str = ""               # images: full-size (resized) JPEG for the AI
    thumb: str = ""                  # images and videos: small preview for the UI
    text: str = ""                   # documents: extracted text
    note: str = ""                   # e.g. "first 60,000 characters", "5 frames \u00b7 0:12"
    pages: Optional[int] = None
    frames: list = field(default_factory=list)     # videos: [{"at": seconds, "data": JPEG data URL}], in order
    duration: float = 0.0                          # videos: seconds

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


def load_bytes(raw: bytes, name: str) -> Attachment:
    if len(raw) > MAX_FILE_BYTES:
        raise AttachmentError(f"{name} is over {MAX_FILE_BYTES // (1024 * 1024)} MB.")
    ext = os.path.splitext(name.lower())[1]
    if ext in IMAGE_EXT:
        return _image_from_bytes(raw, name)
    if ext == ".pdf":
        return _pdf_text(raw, name)
    if ext == ".docx":
        return _docx_text(raw, name)
    if ext in OFFICE_EXT:
        return _office_text(raw, name)
    if ext in (".doc", ".xls", ".ppt"):
        raise AttachmentError(f"{name} is in an old Office format. Save it as {ext}x (File > Save As) and attach that.")
    if ext in VIDEO_EXT:
        raise AttachmentError(f"Drag {name} into the message box: Gink takes a few frames from a video there.")
    if ext in TEXT_EXT or not ext:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = raw.decode("latin-1")
            except Exception:
                raise AttachmentError(f"Couldn't read {name} as text.")
        if "\x00" in text[:2000]:
            raise AttachmentError(f"{name} isn't a text file.")
        return _text_attachment(name, text)
    raise AttachmentError(f"Gink can't read {ext} files yet. Try a photo, PDF, Word, Excel, PowerPoint or text file.")


def load_path(path: str) -> Attachment:
    path = str(path)
    if os.path.splitext(path.lower())[1] in VIDEO_EXT:
        raise VideoFile(path)                       # the chat page takes its frames (main_screen.hand_video)
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise AttachmentError(f"Couldn't open the file: {exc}")
    return load_bytes(raw, os.path.basename(path))


def load_data_url(data_url: str, name: str) -> Attachment:
    """From the chat page (pasted or dropped files)."""
    m = re.match(r"data:([^;,]*)(;base64)?,(.*)", data_url or "", re.S)
    if not m:
        raise AttachmentError("That file couldn't be read.")
    raw = base64.b64decode(m.group(3)) if m.group(2) else m.group(3).encode()
    if not os.path.splitext(name)[1] and m.group(1).startswith("image/"):
        name += "." + m.group(1).split("/")[1].replace("jpeg", "jpg")
    return load_bytes(raw, name)


def build_prompt_text(message: str, attachments) -> str:
    """User message + the text of any attached documents, for the AI."""
    docs = [a for a in attachments if a.kind == "text"]
    if not docs:
        return message
    blocks = []
    for a in docs:
        extra = f" ({a.note})" if a.note else ""
        blocks.append(f'<attached_file name="{a.name}"{extra}>\n{a.text}\n</attached_file>')
    ask = message or "Please read the attached file(s) and summarise the important points."
    return "\n\n".join(blocks) + "\n\n" + ask


def history_text(message: str, attachments) -> str:
    """What gets saved to chat history (names only, not contents)."""
    if not attachments:
        return message
    names = ", ".join(a.name for a in attachments)
    return (message + "\n\n" if message else "") + f"\U0001F4CE {names}"
