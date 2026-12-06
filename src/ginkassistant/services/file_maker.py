"""
Gink makes real files: "make this a PDF", "create a Word CV", "put the
budget in an Excel sheet".

    make_file(kind, title, content="", rows=None) -> MadeFile

kind: pdf | docx | pptx | xlsx | csv | md | html | txt | json
  * documents (pdf/docx/html/md/txt) take `content` written in Markdown
    (headings, **bold**, lists, tables)
  * slides (pptx, 0.1.170) take Markdown too: "# Title" is the first slide, each "## Heading" (or a line with ---)
    starts a slide, and its lines are its points
  * spreadsheets (xlsx/csv) take `rows` -- a list of lists, first row = headers
    (or a Markdown table in `content`)

Pure-Python libraries only, so it works on Android too: fpdf2 (PDF) and
openpyxl (Excel). Word files are written directly as Office Open XML (no
python-docx, which needs lxml). PDFs use a Unicode font found on the device
so accents and non-Latin scripts print; without one they fall back to a
built-in font with characters it can't show replaced.

Files go to the app's data folder (files/); the chat shows a card with
Open and Save as...
"""

import csv
import html as _html
import os
import re
import time
import zipfile
from dataclasses import dataclass
from typing import List, Optional

KINDS = {"pdf", "docx", "xlsx", "csv", "md", "html", "txt", "png", "jpg", "pptx", "json"}
MIME = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", "json": "application/json",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv",
        "md": "text/markdown", "html": "text/html", "txt": "text/plain", "png": "image/png", "jpg": "image/jpeg"}
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",          # macOS
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/system/fonts/NotoSans-Regular.ttf", "/system/fonts/Roboto-Regular.ttf",   # Android
    "C:\\Windows\\Fonts\\arial.ttf", "C:\\Windows\\Fonts\\segoeui.ttf",          # Windows
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",                            # Linux
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
]


class FileMakerError(Exception):
    pass


@dataclass
class MadeFile:
    path: str
    name: str
    kind: str
    size: int

    def card_markdown(self) -> str:
        """Markdown the chat page turns into a file card."""
        icon = {"pdf": "\U0001F4D5", "docx": "\U0001F4C4", "xlsx": "\U0001F4CA", "csv": "\U0001F4CA",
                "pptx": "\U0001F4FD\ufe0f", "png": "\U0001F5BC\ufe0f", "jpg": "\U0001F5BC\ufe0f"}.get(self.kind, "\U0001F4C3")
        from urllib.parse import quote
        return f"[{icon} {self.name} \u00b7 {human_size(self.size)}](gink://file/{quote(self.name)})"


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB"):
        if n < 1024 or unit == "MB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} MB"


def safe_name(title: str, kind: str) -> str:
    base = re.sub(r"[^\w\- ]+", "", title or "Gink file", flags=re.UNICODE).strip()[:60] or "Gink file"
    return f"{base}.{kind}"


def unique_path(folder: str, name: str) -> str:
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    return path


# ---------------------------------------------------------------- markdown helpers
def md_to_html_body(md: str) -> str:
    import markdown
    return markdown.markdown(md or "", extensions=["tables", "fenced_code", "sane_lists"])


def md_table_rows(md: str) -> List[List[str]]:
    rows = []
    for line in (md or "").splitlines():
        line = line.strip()
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            rows.append(cells)
    return rows


def _cell(v):
    """Numbers stay numbers in spreadsheets ("1 250" / "1,250.50" / "15%")."""
    if isinstance(v, (int, float)):
        return v
    s = str(v).strip()
    t = s.replace("\u202f", "").replace(" ", "").replace(",", "")
    try:
        if t.endswith("%"):
            return float(t[:-1]) / 100
        return int(t) if re.fullmatch(r"-?\d+", t) else float(t) if re.fullmatch(r"-?\d*\.\d+", t) else s
    except ValueError:
        return s


# ---------------------------------------------------------------- PDF
def _find_font() -> Optional[str]:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def _simple_pdf(path: str, title: str, md: str) -> None:
    """A plain PDF without fpdf2 (the 32-bit Android edition): title, headings, bullets,
    wrapped text and page breaks, in the built-in Helvetica fonts (Latin-1 text)."""
    import re
    import textwrap
    W, H, M = 595, 842, 56                                     # A4 in points, margins
    lines = []                                                  # (font, size, text)
    if title:
        lines += [("F2", 20, title), ("F1", 11, "")]
    for raw in (md or "").splitlines():
        t = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), raw.rstrip())
        t = re.sub(r"`([^`]*)`", r"\1", t)
        t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", t)
        h = re.match(r"^(#{1,6})\s+(.*)", t)
        if h:
            size = {1: 17, 2: 14}.get(len(h.group(1)), 12)
            lines += [("F1", 6, ""), ("F2", size, h.group(2))]
            continue
        b = re.match(r"^\s*([-*+]|\d+[.)])\s+(.*)", t)
        body, lead = (("\u2022 " if b.group(1) in "-*+" else b.group(1) + " ") + b.group(2), "   ") if b else (t, "")
        if not body.strip():
            lines.append(("F1", 11, "")); continue
        width = 92 if not lead else 88
        for i, part in enumerate(textwrap.wrap(body, width) or [""]):
            lines.append(("F1", 11, (lead if i else "") + part))
    pages, page, y = [], [], H - M
    for font, size, text in lines:
        step = size * 1.35
        if y - step < M:
            pages.append(page); page, y = [], H - M
        y -= step
        page.append((font, size, M, y, text))
    pages.append(page)

    def esc(s):
        s = s.replace("\u2022", "\x95").encode("latin-1", "replace").decode("latin-1")
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    for pg in pages:
        stream = "BT\n" + "".join(f"/{f} {s} Tf 1 0 0 1 {x:.1f} {yy:.1f} Tm ({esc(t)}) Tj\n" for f, s, x, yy, t in pg) + "ET"
        data = stream.encode("latin-1", "replace")
        objs.append(f"<< /Length {len(data)} >>\nstream\n" + data.decode("latin-1") + "\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Contents {len(objs)} 0 R "
                    f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    info = f"<< /Title ({esc(title or 'Gink document')}) /Creator (Gink Assistant) >>"
    objs.append(info)
    out, offsets = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1", "replace")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info {len(objs)} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    with open(path, "wb") as f:
        f.write(out)


def make_pdf(path: str, title: str, md: str) -> None:
    try:
        from fpdf import FPDF
    except ImportError:                         # 32-bit Android edition: no fpdf2 (it needs Pillow)
        return _simple_pdf(path, title, md)
    pdf = FPDF(format="A4")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, margin=18)
    pdf.set_title(title or "Gink document")
    pdf.set_creator("Gink Assistant")
    font = _find_font()
    family = "Helvetica"
    if font:
        try:
            pdf.add_font("GinkSans", "", font)
            pdf.add_font("GinkSans", "B", font)
            pdf.add_font("GinkSans", "I", font)
            pdf.add_font("GinkSans", "BI", font)
            family = "GinkSans"
        except Exception:
            family = "Helvetica"
    pdf.add_page()
    pdf.set_font(family, size=11)
    body = md_to_html_body(md)
    if title and not re.match(r"\s*<h1", body):
        body = f"<h1>{_html.escape(title)}</h1>" + body
    if family == "Helvetica":                  # built-in font: Latin-1 only
        body = (body.replace("\u2014", "-").replace("\u2013", "-").replace("\u2019", "'").replace("\u2018", "'")
                .replace("\u201c", '"').replace("\u201d", '"').replace("\u2026", "...").replace("\u2022", "-"))
        body = body.encode("latin-1", "replace").decode("latin-1")
    from fpdf.fonts import FontFace
    dark, green = (28, 33, 29), (63, 130, 18)
    styles = {"h1": FontFace(color=dark, size_pt=22, emphasis="BOLD"),
              "h2": FontFace(color=green, size_pt=15, emphasis="BOLD"),
              "h3": FontFace(color=dark, size_pt=12.5, emphasis="BOLD"),
              "a": FontFace(color=green), "code": FontFace(color=(90, 96, 90))}
    try:
        pdf.write_html(body, font_family=family, tag_styles=styles, li_prefix_color=green,
                       table_line_separators=True)
    except TypeError:                          # older fpdf2 without these options
        pdf.write_html(body, font_family=family)
    pdf.output(path)


# ---------------------------------------------------------------- Word (.docx, written directly)
def _docx_runs(text: str) -> str:
    """**bold**, *italic*, `code` -> Word runs."""
    out = []
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)", text):
        if not part:
            continue
        props = ""
        if part.startswith("**") and part.endswith("**"):
            part, props = part[2:-2], "<w:b/>"
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            part, props = part[1:-1], "<w:i/>"
        elif part.startswith("`") and part.endswith("`"):
            part, props = part[1:-1], '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>'
        part = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", part)
        out.append(f'<w:r>{"<w:rPr>" + props + "</w:rPr>" if props else ""}'
                   f'<w:t xml:space="preserve">{_html.escape(part, quote=False)}</w:t></w:r>')
    return "".join(out)


def _docx_para(text: str, style: str = "") -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{_docx_runs(text)}</w:p>"


def _docx_table(rows: List[List[str]]) -> str:
    if not rows:
        return ""
    cols = max(len(r) for r in rows)
    grid = "".join('<w:gridCol w:w="%d"/>' % (9000 // cols) for _ in range(cols))
    body = []
    for i, r in enumerate(rows):
        cells = "".join(
            f'<w:tc><w:tcPr><w:tcW w:w="{9000 // cols}" w:type="dxa"/>'
            + ('<w:shd w:val="clear" w:color="auto" w:fill="E8F2DC"/>' if i == 0 else "")
            + f"</w:tcPr>{_docx_para(('**' + c + '**') if i == 0 and c else c)}</w:tc>"
            for c in (r + [""] * (cols - len(r))))
        body.append(f"<w:tr>{cells}</w:tr>")
    borders = "".join(f'<w:{b} w:val="single" w:sz="4" w:color="C9CFC6"/>'
                      for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
    return (f'<w:tbl><w:tblPr><w:tblW w:w="9000" w:type="dxa"/><w:tblBorders>{borders}</w:tblBorders></w:tblPr>'
            f"<w:tblGrid>{grid}</w:tblGrid>{''.join(body)}</w:tbl><w:p/>")


def make_docx(path: str, title: str, md: str) -> None:
    paras, table = [], []

    def flush_table():
        if table:
            paras.append(_docx_table(md_table_rows("\n".join(table))))
            table.clear()
    if title and not (md or "").lstrip().startswith("# "):
        paras.append(_docx_para(title, "Title"))
    in_code = False
    for raw in (md or "").splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            paras.append(f'<w:p><w:pPr><w:pStyle w:val="Code"/></w:pPr><w:r><w:t xml:space="preserve">'
                         f"{_html.escape(line, quote=False)}</w:t></w:r></w:p>")
            continue
        if line.strip().startswith("|"):
            table.append(line)
            continue
        flush_table()
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            paras.append(_docx_para(m.group(2), {1: "Heading1", 2: "Heading2", 3: "Heading3"}[len(m.group(1))]))
        elif re.match(r"^\s*[-*\u2022]\s+", line):
            paras.append(_docx_para("\u2022  " + re.sub(r"^\s*[-*\u2022]\s+", "", line), "ListParagraph"))
        elif re.match(r"^\s*\d+[.)]\s+", line):
            paras.append(_docx_para(line.strip(), "ListParagraph"))
        elif line.strip():
            paras.append(_docx_para(line.strip()))
    flush_table()
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W}><w:body>'
                + "".join(paras) +
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" '
                'w:left="1300" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>')

    def style(sid, name, size, bold=False, color="1C211D", before=0, after=120, font=None):
        rfont = f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}"/>' if font else ""
        default = ' w:default="1"' if sid == "Normal" else ""
        return (f'<w:style w:type="paragraph"{default} w:styleId="{sid}"><w:name w:val="{name}"/>'
                f'<w:pPr><w:spacing w:before="{before}" w:after="{after}"/></w:pPr>'
                f'<w:rPr>{rfont}{"<w:b/>" if bold else ""}<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr></w:style>')
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {W}>'
              '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Arial"/>'
              '<w:sz w:val="22"/></w:rPr></w:rPrDefault></w:docDefaults>'
              + style("Normal", "Normal", 22)
              + style("Title", "Title", 40, True, "1C211D", 0, 240)
              + style("Heading1", "heading 1", 32, True, "3F8212", 240, 120)
              + style("Heading2", "heading 2", 26, True, "1C211D", 200, 100)
              + style("Heading3", "heading 3", 23, True, "1C211D", 160, 80)
              + style("ListParagraph", "List Paragraph", 22, after=60)
              + style("Code", "Code", 19, after=0, font="Consolas")
              + "</w:styles>")
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                     '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                     '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                     '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '</Relationships>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                '</Relationships>')
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_html.escape(title or "")}</dc:title><dc:creator>Gink Assistant</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created></cp:coreProperties>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/_rels/document.xml.rels", doc_rels)
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", styles)
        z.writestr("docProps/core.xml", core)


# ---------------------------------------------------------------- slides (0.1.170)
_P_NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
         'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
_EMPTY_TREE = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm>'
               '<a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
_THEME = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><a:theme xmlns:a="http://schemas.openxmlformats.org/'
          'drawingml/2006/main" name="Gink"><a:themeElements><a:clrScheme name="Gink"><a:dk1><a:srgbClr val="1C211D"/>'
          '</a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F2A44"/></a:dk2><a:lt2><a:srgbClr '
          'val="F1F3EE"/></a:lt2><a:accent1><a:srgbClr val="3F8212"/></a:accent1><a:accent2><a:srgbClr val="A8F03C"/>'
          '</a:accent2><a:accent3><a:srgbClr val="2E6FD8"/></a:accent3><a:accent4><a:srgbClr val="E8A33D"/></a:accent4>'
          '<a:accent5><a:srgbClr val="C2410C"/></a:accent5><a:accent6><a:srgbClr val="6B7280"/></a:accent6><a:hlink>'
          '<a:srgbClr val="2E6FD8"/></a:hlink><a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink></a:clrScheme>'
          '<a:fontScheme name="Gink"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/>'
          '</a:majorFont><a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>'
          '</a:fontScheme><a:fmtScheme name="Gink"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
          '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
          '</a:fillStyleLst><a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
          '<a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="19050"><a:solidFill>'
          '<a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/>'
          '</a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle>'
          '</a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill>'
          '<a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
          '</a:bgFillStyleLst></a:fmtScheme></a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>')


def md_slides(title: str, md: str) -> List[dict]:
    """Markdown -> [{"title", "points"}]: "# Title" (and what follows it) is the first slide, each "## Heading" or
    a line with --- starts the next; its lines (bullets or not) are its points."""
    slides, cur = [], None
    for raw in (md or "").splitlines():
        line = raw.strip()
        if re.fullmatch(r"-{3,}|\*{3,}", line):
            cur = None
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            cur = {"title": m.group(2).strip(), "points": []}
            slides.append(cur)
            continue
        if not line or line.startswith("```") or re.fullmatch(r"\|?[\s:|-]+\|?", line):
            continue
        text = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", line)
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", text).strip("| ")
        if cur is None:
            cur = {"title": "" if slides else (title or ""), "points": []}
            slides.append(cur)
        if text:
            cur["points"].append(text.replace(" | ", " \u2013 "))
    if not slides:
        slides = [{"title": title or "Slides", "points": []}]
    if title and slides and not slides[0]["title"]:
        slides[0]["title"] = title
    return slides[:200]


def _slide_xml(s: dict, first: bool) -> str:
    def txt(t: str) -> str:
        return _html.escape(t, quote=False)
    title_y, title_h = (2286000, 1371600) if first and not s["points"] else (457200, 1143000)
    shapes = [f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>'
              f'<a:xfrm><a:off x="609600" y="{title_y}"/><a:ext cx="10972800" cy="{title_h}"/></a:xfrm>'
              f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr wrap="square" anchor="b">'
              f'<a:normAutofit/></a:bodyPr><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="{4400 if first else 3600}" b="1" '
              f'dirty="0"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill></a:rPr><a:t>{txt(s["title"])}</a:t></a:r>'
              f'</a:p></p:txBody></p:sp>']
    if s["points"]:
        paras = "".join(f'<a:p><a:pPr marL="342900" indent="-342900"><a:buClr><a:schemeClr val="accent1"/></a:buClr>'
                        f'<a:buFont typeface="Arial"/><a:buChar char="\u2022"/></a:pPr><a:r><a:rPr lang="en-US" sz="2400" '
                        f'dirty="0"/><a:t>{txt(p)}</a:t></a:r></a:p>' for p in s["points"][:20])
        shapes.append(f'<p:sp><p:nvSpPr><p:cNvPr id="3" name="Points"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>'
                      f'<a:xfrm><a:off x="609600" y="1828800"/><a:ext cx="10972800" cy="4572000"/></a:xfrm>'
                      f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr wrap="square">'
                      f'<a:normAutofit/></a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>')
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sld {_P_NS}><p:cSld><p:spTree>{_EMPTY_TREE}'
            + "".join(shapes) + '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def make_pptx(path: str, title: str, md: str) -> None:
    """A PowerPoint deck from Markdown (md_slides), written as Office Open XML -- no python-pptx (it needs lxml)."""
    slides = md_slides(title, md)
    rel_t = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    ct_p = "application/vnd.openxmlformats-officedocument.presentationml."
    rels_head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    master = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldMaster {_P_NS}><p:cSld><p:bg><p:bgPr>'
              '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>'
              f'{_EMPTY_TREE}</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" '
              'accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" '
              'folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
              '</p:sldMaster>')
    layout = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldLayout {_P_NS} type="blank" preserve="1">'
              f'<p:cSld name="Blank"><p:spTree>{_EMPTY_TREE}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/>'
              '</p:clrMapOvr></p:sldLayout>')
    pres = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentation {_P_NS} saveSubsetFonts="1">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'
            + "".join(f'<p:sldId id="{256 + i}" r:id="rId{i + 3}"/>' for i in range(len(slides))) +
            '</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    pres_rels = (rels_head + f'<Relationship Id="rId1" Type="{rel_t}slideMaster" Target="slideMasters/slideMaster1.xml"/>'
                 f'<Relationship Id="rId2" Type="{rel_t}theme" Target="theme/theme1.xml"/>'
                 + "".join(f'<Relationship Id="rId{i + 3}" Type="{rel_t}slide" Target="slides/slide{i + 1}.xml"/>'
                           for i in range(len(slides))) + "</Relationships>")
    types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/'
             'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
             'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
             f'<Override PartName="/ppt/presentation.xml" ContentType="{ct_p}presentation.main+xml"/>'
             f'<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{ct_p}slideMaster+xml"/>'
             f'<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{ct_p}slideLayout+xml"/>'
             '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
             + "".join(f'<Override PartName="/ppt/slides/slide{i + 1}.xml" ContentType="{ct_p}slide+xml"/>'
                       for i in range(len(slides))) +
             '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
             "</Types>")
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_html.escape(title or "")}</dc:title><dc:creator>Gink Assistant</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created></cp:coreProperties>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels_head + f'<Relationship Id="rId1" Type="{rel_t}officeDocument" Target="ppt/'
                   'presentation.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/'
                   'relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
        z.writestr("docProps/core.xml", core)
        z.writestr("ppt/presentation.xml", pres)
        z.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        z.writestr("ppt/slideMasters/slideMaster1.xml", master)
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", rels_head +
                   f'<Relationship Id="rId1" Type="{rel_t}slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                   f'<Relationship Id="rId2" Type="{rel_t}theme" Target="../theme/theme1.xml"/></Relationships>')
        z.writestr("ppt/slideLayouts/slideLayout1.xml", layout)
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", rels_head +
                   f'<Relationship Id="rId1" Type="{rel_t}slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>')
        z.writestr("ppt/theme/theme1.xml", _THEME)
        for i, s in enumerate(slides):
            z.writestr(f"ppt/slides/slide{i + 1}.xml", _slide_xml(s, i == 0))
            z.writestr(f"ppt/slides/_rels/slide{i + 1}.xml.rels", rels_head +
                       f'<Relationship Id="rId1" Type="{rel_t}slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>')


# ---------------------------------------------------------------- spreadsheets
def make_xlsx(path: str, title: str, rows: List[List]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]:*?/\\]", "", title or "Sheet")[:31] or "Sheet"
    for r in rows:
        ws.append([_cell(v) for v in r])
    if rows:
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="3F8212")
            c.alignment = Alignment(vertical="center")
        ws.freeze_panes = "A2"
        for i in range(1, max(len(r) for r in rows) + 1):
            width = max(len(str(r[i - 1])) if i - 1 < len(r) else 0 for r in rows)
            ws.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 50)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value, float) and 0 < abs(c.value) < 1 and "%" in str(rows[c.row - 1][c.column - 1]):
                    c.number_format = "0%"
                elif isinstance(c.value, (int, float)):
                    c.number_format = "#,##0.##"
    wb.save(path)


def make_csv(path: str, rows: List[List]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:      # BOM: Excel opens accents correctly
        csv.writer(f).writerows(rows)


# ---------------------------------------------------------------- html / md / txt
HTML_PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{title}</title><style>body{{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:760px;margin:40px auto;
padding:0 20px;line-height:1.6;color:#1C211D}}h1,h2{{color:#1C211D}}h1{{border-bottom:3px solid #A8F03C;padding-bottom:6px}}
table{{border-collapse:collapse}}th,td{{border:1px solid #C9CFC6;padding:6px 10px}}th{{background:#E8F2DC}}
code,pre{{background:#F1F3EE;border-radius:6px}}pre{{padding:12px;overflow:auto}}</style></head><body>{body}
<p style="color:#888;font-size:12px;margin-top:40px">Made with Gink Assistant</p></body></html>"""


def make_file(folder: str, kind: str, title: str, content: str = "", rows: Optional[List[List]] = None) -> MadeFile:
    kind = (kind or "").lower().lstrip(".")
    kind = {"word": "docx", "doc": "docx", "excel": "xlsx", "xls": "xlsx", "markdown": "md", "text": "txt",
            "spreadsheet": "xlsx", "sheet": "xlsx"}.get(kind, kind)
    kind = {"powerpoint": "pptx", "ppt": "pptx", "slides": "pptx", "deck": "pptx", "presentation": "pptx"}.get(kind, kind)
    if kind not in KINDS - {"png", "jpg"}:
        raise FileMakerError(f"I can't make .{kind} files yet. I can make PDF, Word, PowerPoint, Excel, CSV, Markdown, "
                             "HTML, JSON or text.")
    if kind in ("xlsx", "csv"):
        rows = rows or md_table_rows(content)
        if not rows:
            raise FileMakerError("A spreadsheet needs a table \u2014 give me the rows and columns.")
    elif not (content or "").strip():
        raise FileMakerError("There's nothing to put in the file yet.")
    path = unique_path(folder, safe_name(title, kind))
    try:
        if kind == "pdf":
            make_pdf(path, title, content)
        elif kind == "docx":
            make_docx(path, title, content)
        elif kind == "pptx":
            make_pptx(path, title, content)
        elif kind == "xlsx":
            make_xlsx(path, title, rows)
        elif kind == "csv":
            make_csv(path, rows)
        elif kind == "html":
            with open(path, "w", encoding="utf-8") as f:
                f.write(HTML_PAGE.format(title=_html.escape(title or "Gink"), body=md_to_html_body(content)))
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write((f"# {title}\n\n" if kind == "md" and title and not content.lstrip().startswith("#") else "") + content)
    except FileMakerError:
        raise
    except Exception as exc:
        if os.path.exists(path):
            os.remove(path)
        raise FileMakerError(f"Couldn't make the {kind.upper()} file ({exc.__class__.__name__}).")
    return MadeFile(path=path, name=os.path.basename(path), kind=kind, size=os.path.getsize(path))


def save_image(folder: str, title: str, data: bytes, mime: str = "image/png") -> MadeFile:
    kind = "jpg" if "jpeg" in (mime or "") else "png"
    path = unique_path(folder, safe_name(title, kind))
    with open(path, "wb") as f:
        f.write(data)
    return MadeFile(path=path, name=os.path.basename(path), kind=kind, size=len(data))
