"""Files everywhere (0.1.170): Gink sees, reads, writes and edits files of every kind -- Word, Excel, PowerPoint,
LibreOffice, CSV, text and code, PDF and pictures -- in their own format, keeping what isn't changed exactly as it was
(a bold word stays bold, a formula stays a formula, a slide keeps its layout); turns them into other formats and
makes new ones. One engine (services/file_editor.py) serves every part of Gink: the apps (a file attached in a chat,
or kept with it, changed when a message asks; the desktop agent's read_file / edit_file / convert_file), the web app
(POST /files/edit, /files/convert, /files/make), Gink Genie and the managed agents (edit_document, make_document,
convert_file, edit_picture, look_at_picture), the Developer API (/v1/files/...), the CLI (gink edit / convert / make)
and both SDKs. The AI that works out the edits is simulated: all it may do is give a list of edits, which the engine
makes exactly -- it never rewrites a file itself."""
import asyncio
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cli"))
import pytest

from ginkassistant.services import file_editor as fe
from test_genie import SCRIPT, SEEN, call                  # the simulated AI (genie_srv: conftest.py)
from test_office_files import PKG, odf, zipped

ROOT = os.path.join(os.path.dirname(__file__), "..")
W = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
     'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
REPORT = (
    '<w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr><w:r><w:t>Annual report 2025</w:t></w:r></w:p>'
    '<w:p><w:r><w:t xml:space="preserve">Our revenue grew by </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>12 percent</w:t></w:r>'
    '<w:r><w:t xml:space="preserve"> in 2025, thanks to customers in Accra and Lyon.</w:t></w:r></w:p>'
    '<w:p><w:pPr><w:pStyle w:val="ListBullet"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    '<w:r><w:t>First point</w:t></w:r></w:p>'
    '<w:p><w:pPr><w:pStyle w:val="ListBullet"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    '<w:r><w:t>Second point</w:t></w:r></w:p>'
    '<w:tbl><w:tblPr/><w:tr><w:tc><w:p><w:r><w:t>Region</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Sales</w:t></w:r></w:p></w:tc></w:tr>'
    '<w:tr><w:tc><w:p><w:r><w:t>West</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>4,500</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    '<w:p><w:r><w:t>Thank you for reading.</w:t></w:r></w:p>'
    '<w:sectPr><w:headerReference w:type="default" r:id="rId2"/><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>')
TYPES = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
         '<Default Extension="xml" ContentType="application/xml"/>'
         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
         'wordprocessingml.document.main+xml"/><Override PartName="/word/header1.xml" ContentType="application/'
         'vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/></Types>')


def fixed_zip(parts: dict) -> bytes:
    """A ZIP whose bytes are the same every time (its parts dated 1 January 2026)."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def docx_file(body: str = REPORT, header: str = "Acme Ltd -- Confidential 2025") -> bytes:
    """A Word document made by hand, the way Word writes one: a title, a sentence in three runs (one bold), a bulleted
    list, a table, a header."""
    return fixed_zip({
        "[Content_Types].xml": TYPES,
        "_rels/.rels": f'<Relationships {PKG}><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
                       'officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>",
        "word/_rels/document.xml.rels": f'<Relationships {PKG}><Relationship Id="rId2" Type="http://schemas.openxmlformats.'
                                        'org/officeDocument/2006/relationships/header" Target="header1.xml"/></Relationships>',
        "word/header1.xml": f"<w:hdr {W}><w:p><w:r><w:t>{header}</w:t></w:r></w:p></w:hdr>"})


def parts_parse(raw: bytes) -> dict:
    """Every XML part of an Office file, checked to parse -> {name: text}."""
    out = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for n in z.namelist():
            data = z.read(n)
            if n.endswith((".xml", ".rels")):
                ET.fromstring(data)
                out[n] = data.decode("utf-8")
    return out


def lines_of(raw: bytes, name: str) -> list:
    return fe.view_parts(raw, name)[1]


def made(kind: str, title: str, content: str = "", rows=None) -> bytes:
    import tempfile
    from ginkassistant.services import file_maker
    with tempfile.TemporaryDirectory() as tmp:
        m = file_maker.make_file(tmp, kind, title, content, rows)
        with open(m.path, "rb") as f:
            return f.read()


def workbook_with_a_table() -> bytes:
    import openpyxl
    from openpyxl.styles import Font
    from openpyxl.worksheet.table import Table
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Budget"
    ws.append(["Item", "Cost"])
    ws.append(["Hotel", 900])
    ws.append(["Food", 400])
    ws["A1"].font = Font(bold=True)
    ws["B2"].number_format = ws["B3"].number_format = "#,##0"
    ws.add_table(Table(displayName="Costs", ref="A1:B3"))
    ws["D1"], ws["E1"] = "Total", "=SUM(B2:B3)"
    wb.create_sheet("Notes")["A1"] = "Remember the passports"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf_file(pages: int = 4) -> bytes:
    from fpdf import FPDF
    pdf = FPDF()
    for i in range(1, pages + 1):
        pdf.add_page()
        pdf.set_font("helvetica", size=14)
        pdf.cell(0, 10, f"Page {i} of the contract")
    return bytes(pdf.output())


def png_file(size=(400, 300), colour=(200, 30, 30, 255)) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGBA", size, colour).save(buf, "PNG")
    return buf.getvalue()


# ---------------------------------------------------------------- the engine: Word
def test_word_documents_change_in_place_and_keep_their_look():
    raw = docx_file()
    head, parts = fe.view_parts(raw, "report.docx")
    assert head.startswith("report.docx: a Word document, 9 paragraphs.")
    assert parts == ["¶1 [Title] Annual report 2025",
                     "¶2 Our revenue grew by 12 percent in 2025, thanks to customers in Accra and Lyon.",
                     "¶3 [list] First point", "¶4 [list] Second point", "¶5 [table cell] Region", "¶6 [table cell] Sales",
                     "¶7 [table cell] West", "¶8 [table cell] 4,500", "¶9 Thank you for reading.",
                     "[header] Acme Ltd -- Confidential 2025"]
    out = fe.apply(raw, "report.docx", [
        {"op": "set", "at": "¶8", "text": "4,950"},                         # numbered against the file as it was
        {"op": "replace", "find": "12 percent in 2025", "with": "15 percent in 2026"},
        {"op": "insert_after", "at": "¶2", "text": "A new paragraph after the intro.\nAnd another one."},
        {"op": "delete", "at": "¶3"},
        {"op": "replace", "find": "2025", "with": "2026", "all": True},
        {"op": "set", "at": "¶4", "text": "Second point, now longer"},
        {"op": "append", "text": "Written by Gink."},
        {"op": "replace", "find": "Lagos office", "with": "x"},
        {"op": "set", "at": "¶40", "text": "x"}])
    assert out.changes == ['Replaced “12 percent in 2025” with “15 percent in 2026”',
                           'Replaced “2025” with “2026” (2 times)',            # the title and the header
                           "Rewrote ¶8", "Rewrote ¶4", "Deleted ¶3", "Added text after ¶2", "Added text at the end"]
    assert out.problems[0].startswith("replace: “Lagos office” isn't in the document.")
    assert out.problems[1] == "set: the document has 9 paragraphs: ¶40 isn't there"
    assert lines_of(out.raw, "report.docx") == [
        "¶1 [Title] Annual report 2026",
        "¶2 Our revenue grew by 15 percent in 2026, thanks to customers in Accra and Lyon.",
        "¶3 A new paragraph after the intro.", "¶4 And another one.", "¶5 [list] Second point, now longer",
        "¶6 [table cell] Region", "¶7 [table cell] Sales", "¶8 [table cell] West", "¶9 [table cell] 4,950",
        "¶10 Thank you for reading.", "¶11 Written by Gink.", "[header] Acme Ltd -- Confidential 2026"]
    xml = parts_parse(out.raw)                                             # every part still parses
    body = xml["word/document.xml"]
    assert "<w:r><w:rPr><w:b/></w:rPr><w:t>15 percent</w:t></w:r>" in body   # only "12" changed: still bold
    assert body.index("Written by Gink.") < body.index("<w:sectPr>")            # added before the page settings
    assert body.count("<w:numPr>") == 1                                     # the list paragraph kept its bullet
    assert xml["[Content_Types].xml"] == TYPES                              # the rest of the file as it was
    from ginkassistant.services.attachments import docx_plain
    assert "Our revenue grew by 15 percent in 2026" in docx_plain(out.raw)


def test_a_list_numbered_by_its_style_is_shown_as_a_list():
    body = ('<w:p><w:pPr><w:pStyle w:val="ListNumber"/></w:pPr><w:r><w:t>Bring water</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Costs</w:t></w:r></w:p><w:sectPr/>')
    assert lines_of(docx_file(body), "trip.docx") == ["¶1 [list] Bring water", "¶2 [Heading1] Costs",
                                                      "[header] Acme Ltd -- Confidential 2025"]


def test_new_lines_make_paragraphs_and_markdown_marks_never_show():
    out = fe.apply(docx_file(), "report.docx", [{"op": "set", "at": "¶9", "text": "**Thanks** for reading.\nSee you in 2027."},
                                                {"op": "delete", "at": "¶1"},
                                                {"op": "set", "at": "¶2", "text": "Shorter intro."}])
    assert out.problems == [] and out.changes == ["Rewrote ¶9", "Rewrote ¶2", "Deleted ¶1"]
    got = lines_of(out.raw, "report.docx")
    assert got[0] == "¶1 Shorter intro." and got[7:9] == ["¶8 Thanks for reading.", "¶9 See you in 2027."]
    assert len(got) == 10 and "**" not in parts_parse(out.raw)["word/document.xml"]
    nothing = fe.apply(docx_file(), "report.docx", [{"op": "replace", "find": "Mars", "with": "Venus"}])
    assert not nothing.changed and nothing.raw == docx_file() and nothing.public()["data"] == ""


# ---------------------------------------------------------------- PowerPoint
def test_powerpoint_decks_change_slide_by_slide():
    raw = made("pptx", "Harvest plan", "# Harvest plan 2025\n\n## Week 1\n- Clear the field\n- Fix the fence\n\n"
                                       "## Week 2\n- Plant maize\n\n## Week 3\n- Weed")
    head, parts = fe.view_parts(raw, "plan.pptx")
    assert head.startswith("plan.pptx: a PowerPoint deck, 4 slides.")
    assert parts[:6] == ["Slide 1:", "S1¶1 Harvest plan 2025", "Slide 2:", "S2¶1 Week 1", "S2¶2 Clear the field",
                         "S2¶3 Fix the fence"]
    out = fe.apply(raw, "plan.pptx", [
        {"op": "replace", "find": "2025", "with": "2026"},
        {"op": "set", "at": "S2¶2", "text": "Clear and burn the field"},
        {"op": "insert_after", "at": "S2¶3", "text": "Buy seed"},
        {"op": "add_slide", "after": 1, "title": "Why now", "text": "Rains start in May\nSeed is cheaper"},
        {"op": "delete_slide", "slide": 4},
        {"op": "set", "at": "S9¶1", "text": "x"}])
    assert out.changes == ['Replaced “2025” with “2026”', "Added text to slide 2 after ¶3", "Rewrote slide 2, ¶2",
                           "Deleted slide 4", 'Added a slide after slide 1: “Why now”']   # from the end: numbers stay right
    assert out.problems == ["set: the deck has 4 slides: slide 9 isn't there"]
    from ginkassistant.services.attachments import load_bytes
    text = load_bytes(out.raw, "plan.pptx").text
    assert text.split("\n\n") == [
        "[Slide 1]\nHarvest plan 2026", "[Slide 2]\nWhy now\nRains start in May\nSeed is cheaper",
        "[Slide 3]\nWeek 1\nClear and burn the field\nFix the fence\nBuy seed", "[Slide 4]\nWeek 2\nPlant maize"]
    xml = parts_parse(out.raw)
    assert "Why now" in xml["ppt/slides/slide4.xml"] and "ppt/slides/slide5.xml" not in xml   # the deleted one's place
    assert xml["[Content_Types].xml"].count('PartName="/ppt/slides/slide4.xml"') == 1    # listed where PowerPoint looks
    assert xml["ppt/presentation.xml"].count("<p:sldId ") == 4
    assert 'sz="3600" b="1"' in xml["ppt/slides/slide2.xml"] and "Buy seed" in xml["ppt/slides/slide2.xml"]   # its look kept


def test_speaker_notes_change_too_and_a_slide_copied_from_a_title_slide_gets_its_points():
    from test_office_files import deck
    out = fe.apply(deck(), "plan.pptx", [{"op": "replace", "find": "Freetown flood map", "with": "Bo flood map"},
                                         {"op": "add_slide", "after": 2, "title": "Costs", "text": "Rice: 40,000\nWater: 9,000"}])
    assert out.problems == [] and len(out.changes) == 2                      # the hand-made deck has no content types
    from ginkassistant.services.attachments import load_bytes
    text = load_bytes(out.raw, "plan.pptx").text
    assert "(Speaker notes: Mention the Bo flood map)" in text
    assert text.endswith("[Slide 3]\nCosts\nRice: 40,000\nWater: 9,000")         # points in a text box of their own
    title_only = made("pptx", "Kickoff", "# Kickoff")
    out = fe.apply(title_only, "k.pptx", [{"op": "add_slide", "after": 1, "title": "Agenda", "text": "Budget\nTeam"}])
    assert load_bytes(out.raw, "k.pptx").text.endswith("[Slide 2]\nAgenda\nBudget\nTeam")
    assert fe.apply(title_only, "k.pptx", [{"op": "delete_slide", "slide": 1}]).problems == [
        "delete_slide: a deck needs at least one slide"]


# ---------------------------------------------------------------- Excel
def test_excel_workbooks_keep_their_formulas_styles_and_tables():
    import openpyxl
    raw = workbook_with_a_table()
    view = fe.view(raw, "budget.xlsx")
    assert view.startswith("budget.xlsx: an Excel workbook, sheets Budget (3 rows), Notes (1 rows).")
    assert "Budget!A1 = Item | B1 = Cost | D1 = Total | E1 =  (=SUM(B2:B3))" in view
    out = fe.apply(raw, "budget.xlsx", [
        {"op": "set", "at": "Budget!B3", "value": "450"},
        {"op": "append", "sheet": "Budget", "row": ["Taxi", "35"]},
        {"op": "set", "at": "Budget!B1", "value": "Cost (GHS)"},
        {"op": "set", "at": "E2", "value": "=E1*0.15"},
        {"op": "replace", "find": "passports", "with": "passports and visas"},
        {"op": "clear", "at": "Budget!D1"},
        {"op": "set", "at": "Nope!A1", "value": "x"},
        {"op": "delete", "at": "row 2"}])
    assert out.changes == ['Replaced “passports” with “passports and visas”', "Set Budget!B3 to “450”",
                           "Added row 4 to Budget", "Set Budget!B1 to “Cost (GHS)”", "Set Budget!E2 to “=E1*0.15”",
                           "Cleared 1 cell in Budget"]
    assert out.problems == ["set: there's no sheet called “Nope” (the sheets: Budget, Notes)",
                            "delete: an Excel workbook can't take “delete” (clear the row's cells instead)"]
    parts_parse(out.raw)
    wb = openpyxl.load_workbook(io.BytesIO(out.raw))
    ws = wb["Budget"]
    assert ws["B3"].value == 450 and ws["B3"].number_format == "#,##0"        # its style kept
    assert (ws["A4"].value, ws["B4"].value) == ("Taxi", 35)
    assert ws["B1"].value == "Cost (GHS)" and ws["A1"].font.bold                  # the header's look too
    table = ws.tables["Costs"]
    assert table.ref == "A1:B4" and [c.name for c in table.tableColumns] == ["Item", "Cost (GHS)"]   # Excel insists
    assert ws["E1"].value == "=SUM(B2:B3)" and ws["E2"].value == "=E1*0.15" and ws["D1"].value is None
    assert wb["Notes"]["A1"].value == "Remember the passports and visas"
    assert wb.calculation.fullCalcOnLoad                                           # worked out again when it opens


def test_dates_in_a_workbook_are_read_and_set_as_dates():
    from test_office_files import BUDGET, workbook
    raw = workbook(BUDGET)                                 # C2: a date (dd/mm/yyyy), C3: a time
    assert "Budget 2027!A2 = School fees | B2 = 250000 | C2 = 2027-01-15 | D2 = TRUE" in fe.view(raw, "b.xlsx")
    assert "C3 = 12:00" in fe.view(raw, "b.xlsx")
    out = fe.apply(raw, "b.xlsx", [{"op": "set", "at": "Budget 2027!C2", "value": "2027-02-01"},
                                   {"op": "set", "at": "Budget 2027!C3", "value": "09:30"}])
    sheet = parts_parse(out.raw)["xl/worksheets/sheet1.xml"]
    assert '<c r="C2" s="1"><v>46419</v></c>' in sheet                   # a date stays a date, its look kept
    assert '<c r="C3" s="2"><v>0.3958333333</v></c>' in sheet
    assert "C2 = 2027-02-01" in fe.view(out.raw, "b.xlsx") and "C3 = 09:30" in fe.view(out.raw, "b.xlsx")
    assert fe.table_rows(raw, "b.xlsx")[1] == ["School fees", "250000", "2027-01-15", "TRUE"]   # conversions too


# ---------------------------------------------------------------- LibreOffice, CSV, text and code
def test_libreoffice_files():
    odt = odf("text", '<text:h text:outline-level="1">Minutes 2025</text:h><text:p>Attendees: Ama and Kofi</text:p>'
                      "<text:p>Budget: 1,200 GHS</text:p>")
    out = fe.apply(odt, "minutes.odt", [{"op": "replace", "find": "2025", "with": "2026"},
                                        {"op": "set", "at": "¶2", "text": "Attendees: Ama, Kofi and Efua"},
                                        {"op": "insert_after", "at": "¶3", "text": "Next meeting: Friday"},
                                        {"op": "append", "text": "End of minutes."}])
    assert out.problems == []
    assert lines_of(out.raw, "minutes.odt") == ["¶1 Minutes 2026", "¶2 Attendees: Ama, Kofi and Efua",
                                                "¶3 Budget: 1,200 GHS", "¶4 Next meeting: Friday", "¶5 End of minutes."]
    assert fe.to_markdown(out.raw, "minutes.odt").startswith("## Minutes 2026")        # still a heading
    ods = odf("spreadsheet", '<table:table table:name="Market"><table:table-row><table:table-cell><text:p>Yam</text:p>'
                             "</table:table-cell></table:table-row></table:table>")
    out = fe.apply(ods, "market.ods", [{"op": "replace", "find": "Yam", "with": "Cassava"}, {"op": "set", "at": "¶1", "text": "x"}])
    assert out.changes == ['Replaced “Yam” with “Cassava”']
    assert out.problems == ["set: a LibreOffice spreadsheet can take only replace here"]
    odp = odf("presentation", "<draw:page><draw:frame><draw:text-box><text:p>Harvest 2025</text:p></draw:text-box>"
                              "</draw:frame></draw:page>")
    out = fe.apply(odp, "deck.odp", [{"op": "set", "at": "¶1", "text": "Harvest 2026"}, {"op": "add_slide", "title": "x"}])
    assert lines_of(out.raw, "deck.odp") == ["¶1 Harvest 2026"]
    assert out.problems == ["add_slide: a LibreOffice presentation can take only replace, set here"]


def test_tables_text_and_code_keep_their_own_way_of_writing():
    menu = "﻿name;price\r\nJollof;4500\r\nFufu;3000\r\n".encode("utf-8")
    assert lines_of(menu, "menu.csv") == ["R1: name | price", "R2: Jollof | 4500", "R3: Fufu | 3000"]
    out = fe.apply(menu, "menu.csv", [{"op": "append", "row": ["Suya", "2500"]}, {"op": "set", "at": "B2", "value": "4800"},
                                      {"op": "delete", "at": "row 3"}, {"op": "insert_after", "at": "row 1", "row": ["Kenkey", "2000"]}])
    assert out.changes == ["Deleted row 3", "Set B2 to “4800”", "Added a row after row 1", "Added row 4"]
    assert out.raw == "﻿name;price\r\nKenkey;2000\r\nJollof;4800\r\nSuya;2500\r\n".encode("utf-8")   # ; CRLF BOM kept
    notes = b"line one\nline two\nline three\n"
    out = fe.apply(notes, "notes.md", [{"op": "set", "at": "L2", "text": "LINE TWO"},
                                       {"op": "insert_after", "at": "L3", "text": "line four"},
                                       {"op": "replace", "find": "one", "with": "1"}])
    assert out.raw == b"line 1\nLINE TWO\nline three\nline four\n" and out.problems == []
    assert fe.apply(b"x\r\ny\r\n", "app.py", [{"op": "set", "at": "L1", "text": "X"}]).raw == b"X\r\ny\r\n"
    twice = fe.apply(b"a = 1\nb = 1\n", "app.py", [{"op": "replace", "find": "1", "with": "2"}])
    assert not twice.changed and "is in the file 2 times" in twice.problems[0]
    assert fe.apply(b"a = 1\nb = 1\n", "app.py", [{"op": "replace", "find": "1", "with": "2", "all": True}]).raw == b"a = 2\nb = 2\n"
    with pytest.raises(fe.FileEditError, match="isn't valid JSON any more"):
        fe.apply(b'{"a": 1}', "settings.json", [{"op": "replace", "find": "1}", "with": "1"}])
    assert lines_of(b"print('hi')\n", "Dockerfile")[0] == "L1| print('hi')"            # files known by their name


# ---------------------------------------------------------------- PDF and pictures
def test_pdfs_pages_forms_and_details():
    from pypdf import PdfReader
    raw = pdf_file()
    head, pages = fe.view_parts(raw, "contract.pdf")
    assert head == ("contract.pdf: a PDF, 4 pages. It has no form to fill in. Its words can't be changed in place "
                    "(only its pages, its form and its details).") and pages[1] == "Page 2: Page 2 of the contract"
    out = fe.apply(raw, "contract.pdf", [{"op": "delete_pages", "pages": "2,4"}, {"op": "rotate", "degrees": 90, "pages": "1"},
                                         {"op": "set_info", "title": "Signed contract"},
                                         {"op": "replace", "find": "contract", "with": "deal"},
                                         {"op": "fill", "fields": {"Name": "Ama"}}, {"op": "rotate", "degrees": "ninety"}])
    assert out.changes == ["Deleted pages 2,4", "Turned pages 1 by 90°", "Changed the document's details"]
    assert out.problems == ["replace: a PDF's words can't be changed in place -- convert it to Word, change that, and make "
                            "it a PDF again", "fill: contract.pdf has no form to fill in", "rotate: its numbers aren't right"]
    r = PdfReader(io.BytesIO(out.raw))
    assert [p.extract_text().strip() for p in r.pages] == ["Page 1 of the contract", "Page 3 of the contract"]
    assert r.pages[0].rotation == 90 and r.pages[1].rotation == 0 and r.metadata.title == "Signed contract"
    kept = fe.apply(raw, "contract.pdf", [{"op": "keep_pages", "pages": "3-last"}])
    assert len(PdfReader(io.BytesIO(kept.raw)).pages) == 2 and kept.changes == ["Kept only pages 3-last"]
    bad = fe.apply(raw, "contract.pdf", [{"op": "delete_pages", "pages": "1-4"}, {"op": "delete_pages", "pages": "two"},
                                         {"op": "keep_pages", "pages": "9"}])
    assert bad.problems == ["delete_pages: a PDF needs at least one page",
                            "delete_pages: “two” isn't a page or a range of pages (like 2 or 3-5).",
                            "keep_pages: The file has 4 pages: 9 isn't there."] and not bad.changed


def test_pictures_are_cropped_resized_turned_and_change_format():
    from PIL import Image
    out = fe.apply(png_file(), "logo.png", [{"op": "crop", "box": [0, 0, 200, 300]}, {"op": "resize", "width": 100},
                                            {"op": "rotate", "degrees": 90}, {"op": "format", "to": "jpg"},
                                            {"op": "crop", "box": [0, 0, 900, 900]}, {"op": "format", "to": "svg"},
                                            {"op": "resize"}, {"op": "sparkle"}])
    assert out.name == "logo.jpg" and out.changes == ["Cropped it to 200 × 300", "Resized it to 100 × 150",
                                                      "Turned it 90° clockwise", "Made it a JPG"]
    assert out.problems == ["crop: the picture is 150 × 100: that box is outside it",
                            "format: pictures can be PNG, JPG, WebP, GIF, BMP or TIFF",
                            "resize: give a width or a height (in pixels)", "sparkle: a picture can't take “sparkle”"]
    img = Image.open(io.BytesIO(out.raw))
    assert img.format == "JPEG" and img.size == (150, 100) and img.mode == "RGB"
    assert all(abs(a - b) < 20 for a, b in zip(img.getpixel((75, 50)), (200, 30, 30)))      # still red, never black
    small = fe.apply(png_file(), "logo.png", [{"op": "grayscale"}, {"op": "flip"}, {"op": "compress", "quality": 60}])
    assert small.name == "logo.jpg" and Image.open(io.BytesIO(small.raw)).mode == "L"
    exif = Image.Exif()
    exif[0x0112] = 6                                                                      # a phone photo, held upright
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), (0, 90, 200)).save(buf, "JPEG", exif=exif)
    upright = fe.apply(buf.getvalue(), "phone.jpg", [{"op": "grayscale"}])
    assert Image.open(io.BytesIO(upright.raw)).size == (20, 40)                           # the way it was taken
    assert fe.view(png_file(), "logo.png").startswith("logo.png: a picture, 400 × 300 PNG")


def test_damaged_unknown_and_huge_files_are_refused_in_plain_words(monkeypatch):
    for raw, name, said in ((b"hello", "virus.exe", "Gink can't change .exe files yet."),
                            (b"", "x.docx", "x.docx is empty."),
                            (b"not a zip at all", "x.docx", "x.docx isn't a real DOCX file"),
                            (b"PK\x03\x04broken", "x.xlsx", "Couldn't open x.xlsx: it looks damaged."),
                            (zipped({"a.txt": "x"}), "x.docx", "x.docx isn't a Word document inside"),
                            (b"%PDF-1.4 nothing else", "x.pdf", "Couldn't open x.pdf as a PDF."),
                            (b"GIF89a", "x.png", "Couldn't open x.png as a picture.")):
        with pytest.raises(fe.FileEditError) as e:
            fe.apply(raw, name, [{"op": "replace", "find": "a", "with": "b"}])
        assert str(e.value).startswith(said), (name, str(e.value))
    with pytest.raises(fe.FileEditError, match="Say what to change"):
        fe.apply(docx_file(), "x.docx", [])
    monkeypatch.setattr(fe, "MAX_PART_BYTES", 100)
    with pytest.raises(fe.FileEditError, match="too big to change here"):
        fe.apply(docx_file(), "x.docx", [{"op": "replace", "find": "a", "with": "b"}])
    monkeypatch.setattr(fe, "MAX_FILE_BYTES", 10)
    with pytest.raises(fe.FileEditError, match="is over 0 MB"):
        fe.apply(b"0123456789AB", "x.txt", [{"op": "append", "text": "x"}])


# ---------------------------------------------------------------- the AI works out the edits; the engine makes them
def test_the_ai_gives_edits_and_fixes_the_ones_that_did_not_work():
    answers = ['```json\n{"edits": [{"op": "replace", "find": "12 percent", "with": "15 percent"}, '
               '{"op": "replace", "find": "the Lagos team", "with": "x"}], "summary": "Raised the growth figure."}\n```',
               json.dumps({"edits": [{"op": "set", "at": "¶9", "text": "Thank you, Accra team."}], "summary": "Thanked the team."})]
    seen = []

    async def complete(messages, max_tokens):
        seen.append((messages, max_tokens))
        return answers.pop(0)
    out = asyncio.run(fe.edit_with_ai(docx_file(), "report.docx", "Make it 15 percent and thank the Accra team", complete,
                                      context="Person: the report is for the board", max_tokens=3000))
    assert out.changes == ['Replaced “12 percent” with “15 percent”', "Rewrote ¶9"] and out.problems == []
    assert out.summary == "Raised the growth figure. Thanked the team."
    system, ask = seen[0][0][0]["content"], seen[0][0][1]["content"]
    assert system.startswith("You change one file for Gink") and fe.OP_HELP["set_para"] in system
    assert fe.OP_HELP["set_cell"] not in system                                    # only the edits a Word file takes
    assert ask.startswith("The person's request: Make it 15 percent and thank the Accra team")
    assert "Earlier in their chat (for context): Person: the report is for the board" in ask
    assert "¶2 Our revenue grew by 12 percent in 2025" in ask and seen[0][1] == 3000
    retry = seen[1][0][1]["content"]
    assert "These didn't work:\n- replace: “the Lagos team” isn't in the document." in retry
    assert "¶2 Our revenue grew by 15 percent in 2025" in retry                    # the file as it is now
    assert lines_of(out.raw, "report.docx")[8] == "¶9 Thank you, Accra team."

    async def answers_a_question(messages, max_tokens):
        return '{"edits": [], "answer": "It has 9 paragraphs and one table."}'
    asked = asyncio.run(fe.edit_with_ai(docx_file(), "report.docx", "how long is it?", answers_a_question))
    assert not asked.changed and asked.answer == "It has 9 paragraphs and one table." and asked.problems == []

    async def chats(messages, max_tokens):
        return "Sure! I'll change it now."
    lost = asyncio.run(fe.edit_with_ai(docx_file(), "report.docx", "tidy it", chats))
    assert not lost.changed and lost.problems[0].startswith("Gink couldn't work out what to change.")
    with pytest.raises(fe.FileEditError, match="Say what to change"):
        asyncio.run(fe.edit_with_ai(docx_file(), "report.docx", "  ", chats))


def test_a_long_file_is_read_in_windows_the_request_points_at():
    text = "\n".join(f"Line {i}: " + ("Kumasi market" if i == 4500 else "nothing special here") for i in range(1, 6001))
    parts = fe.windows(text.encode(), "log.txt", 20000)
    assert len(parts) > 6 and all(p.startswith("log.txt: a text file, 6000 lines.") for p in parts)
    assert "(Part 1 of" in parts[0] and sum("L4500| Line 4500: Kumasi market" in p for p in parts) == 1
    chosen = fe._pick_windows(parts, "change Kumasi to Tamale")
    assert len(chosen) == 2 and any("Kumasi" in parts[k] for k in chosen)            # the part it talks about
    assert fe._pick_windows(parts, "translate the whole file into French") == list(range(fe.MAX_WINDOWS))
    calls = []

    async def complete(messages, max_tokens):
        calls.append(messages[1]["content"])
        return '{"edits": []}'
    asyncio.run(fe.edit_with_ai(text.encode(), "log.txt", "fix every typo", complete, window_chars=20000))
    assert len(calls) == fe.MAX_WINDOWS                                            # every part, up to the limit
    assert fe.view(text.encode(), "log.txt", 3000).endswith("more parts not shown]")


# ---------------------------------------------------------------- does a message ask for a change? (apps = web app)
EDIT_ASKS = ["Replace 2025 with 2026 everywhere", "Translate this into French", "fix the typos", "make it smaller",
             "Can you add a row for transport?", "Corrige les fautes", "Übersetze das bitte ins Deutsche",
             "añade una fila para el taxi", "Please crop the photo to a square", "rotate it 90 degrees",
             "delete slide 3", "put Ama's name on the first page"]
NOT_EDITS = ["What does this document say?", "How much is the total?", "summarise this", "Add it up",
             "Is the budget right?", "", "thanks!", "Who wrote this?", "how do I change the font in Word?"]
KEPT_ASKS = [("change the heading in the document", True), ("fix the second paragraph", True),
             ("change the title", False), ("update the budget sheet", True), ("translate my essay", False)]
CONVERTS = [("make it a PDF", "pdf"), ("convert this to Word", "docx"), ("save as Excel", "xlsx"),
            ("turn the slides into a PDF", "pdf"), ("give me this as a web page", "html"), ("export to csv", "csv"),
            ("Can you turn it into a PowerPoint?", "pptx"), ("what is a pdf", ""), ("make it shorter", ""),
            ("save it as a png", "png")]
NAMED = [("report.docx", "update report.docx please", True), ("report.docx", "fix the report", True),
         ("report.docx", "fix the reports", False), ("ab.csv", "ab", False), ("Plan 2026.xlsx", "add a row to plan 2026", True),
         ("Écoles.pdf", "les écoles", True), ("menu.pdf", "the menus", False)]
PICTURE_ASKS = [("crop it square", True), ("fix this", False), ("make it black and white", True),
                ("what's in this photo?", False), ("correct the spelling in this photo", False), ("turn it 90 degrees", True),
                ("please rotate the picture", True), ("recadre la photo", True), ("solve this for me", False),
                ("make it smaller for email", True), ("add up these receipts", False)]
REFERS = [("report.docx", "in the report, add a line", True), ("report.docx", "write a report on solar energy", False),
          ("budget.xlsx", "update budget.xlsx", True), ("informe.docx", "corrige el informe", True),
          ("Plan 2026.xlsx", "my plan 2026 needs a taxi row", True), ("Écoles.pdf", "dans les écoles", True),
          ("menu.pdf", "a menu for Friday", False)]


def test_which_messages_ask_for_a_change_or_another_format():
    for t in EDIT_ASKS:
        assert fe.wants_edit(t), t
    for t in NOT_EDITS:
        assert not fe.wants_edit(t), t
    for t, want in KEPT_ASKS:
        assert fe.wants_edit(t, attached_now=False) is want, t
    for t, want in CONVERTS:
        assert fe.wants_convert(t) == want, t
    for name, t, want in NAMED:
        assert fe.named_in(name, t) is want, (name, t)
    for name, t, want in REFERS:
        assert fe.refers_to(name, t) is want, (name, t)
    for t, want in PICTURE_ASKS:                         # a photo of homework with "fix this" wants an answer
        assert fe.wants_edit(t, True, picture=True) is want, t


# ---------------------------------------------------------------- another format; new files
def test_files_turn_into_other_formats():
    import openpyxl
    from pypdf import PdfReader
    from PIL import Image
    from ginkassistant.services.attachments import docx_plain, load_bytes
    doc = docx_file()
    md, name = fe.convert(doc, "report.docx", "markdown")
    md = md.decode()
    assert name == "report.md" and md.startswith("# Annual report 2025\n\n")
    assert "- First point\n\n- Second point" in md and "| Region | Sales |\n|---|---|\n| West | 4,500 |" in md
    pdf, name = fe.convert(doc, "report.docx", "pdf")
    assert name == "report.pdf" and "Annual report 2025" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    deck, _ = fe.convert(doc, "report.docx", "pptx")
    assert load_bytes(deck, "report.pptx").text.startswith("[Slide 1]\nAnnual report 2025")
    sheet, name = fe.convert(doc, "report.docx", "excel")                 # its first table
    ws = openpyxl.load_workbook(io.BytesIO(sheet)).active
    assert name == "report.xlsx" and [[c.value for c in r] for r in ws.iter_rows()][:2] == [["Region", "Sales"], ["West", 4500]]
    notes, name = fe.convert(workbook_with_a_table(), "budget.xlsx", "csv", sheet="Notes")
    assert name == "budget.csv" and notes.decode("utf-8-sig").strip() == "Remember the passports"
    back, _ = fe.convert(b"Item,Cost\nHotel,900\n", "costs.csv", "xlsx")
    assert [[c.value for c in r] for r in openpyxl.load_workbook(io.BytesIO(back)).active.iter_rows()][:2][0] == ["Item", "Cost"]
    slides = made("pptx", "Plan", "# Plan\n## Week 1\n- Clear the field")
    word, _ = fe.convert(slides, "plan.pptx", "docx")
    assert "Week 1" in docx_plain(word) and "Clear the field" in docx_plain(word)
    page, _ = fe.convert(doc, "report.docx", "html")
    assert b"<h1>Annual report 2025</h1>" in page
    again, _ = fe.convert(pdf_file(2), "contract.pdf", "docx")
    assert "Page 2 of the contract" in docx_plain(again)
    photo_pdf, name = fe.convert(png_file(), "logo.png", "pdf")
    assert name == "logo.pdf" and photo_pdf.startswith(b"%PDF-")
    webp, name = fe.convert(png_file(), "logo.png", "webp")
    assert name == "logo.webp" and Image.open(io.BytesIO(webp)).format == "WEBP"
    assert fe.convert(doc, "report.docx", "docx") == (doc, "report.docx")        # already that format
    for raw, nm, to, said in ((doc, "report.docx", "exe", "Gink can turn files into PDF, DOCX"),
                              (doc, "report.docx", "png", "only pictures become pictures here"),
                              (png_file(), "logo.png", "docx", "a picture can become PNG, JPG, WebP, GIF, BMP or a PDF"),
                              (b"just words", "notes.txt", "xlsx", "notes.txt has no table to put in a spreadsheet.")):
        with pytest.raises(fe.FileEditError, match=said):
            fe.convert(raw, nm, to)


def test_new_files_are_made_in_every_format_and_decks_from_markdown():
    from ginkassistant.services import file_maker
    deck = made("powerpoint", "Rainy season", "# Rainy season\n\n## Before\n- Clear the drains\n- **Stock** rice\n\n## After\n- Dry the rugs")
    parts_parse(deck)
    from ginkassistant.services.attachments import load_bytes
    assert load_bytes(deck, "d.pptx").text.split("\n\n") == ["[Slide 1]\nRainy season", "[Slide 2]\nBefore\nClear the drains\nStock rice",
                                                             "[Slide 3]\nAfter\nDry the rugs"]
    assert json.loads(made("json", "Data", '{"a": [1, 2]}')) == {"a": [1, 2]}
    for kind in ("pptx", "json"):
        assert kind in file_maker.KINDS
    with pytest.raises(file_maker.FileMakerError):
        made("odg", "Drawing", "x")


def test_more_kinds_of_files_are_read():
    from ginkassistant.services.attachments import load_bytes
    rtf = load_bytes(rb"{\rtf1\ansi{\b Accra} and Lom\u233?\'e9 \par Second line}", "notes.rtf").text
    assert "Accra and Lomé" in rtf and "Second line" in rtf and "\\" not in rtf
    nb = json.dumps({"cells": [{"cell_type": "markdown", "source": ["# Rainfall"]},
                               {"cell_type": "code", "source": ["print(sum([12, 30]))"], "outputs": [{"text": ["42"]}]}]})
    got = load_bytes(nb.encode(), "rain.ipynb").text
    assert "# Rainfall" in got and "print(sum([12, 30]))" in got
    mail = (b"From: Ama <ama@example.org>\r\nTo: kofi@example.org\r\nSubject: Harvest dates\r\nContent-Type: text/plain\r\n\r\n"
            b"We start on 3 June.\r\n")
    got = load_bytes(mail, "dates.eml").text
    assert "Subject: Harvest dates" in got and "We start on 3 June." in got
    box = zipped({"plan/notes.md": "# Plan\nBuy seed", "plan/costs.csv": "seed,40\n", "plan/photo.bin": "\x00\x01"})
    got = load_bytes(box, "plan.zip").text
    assert "plan/notes.md" in got and "Buy seed" in got and "seed,40" in got


# ---------------------------------------------------------------- the server, the web app's way (a signed-in session)
def edit_answer(*edits, summary="Done the changes."):
    return {"content": json.dumps({"edits": list(edits), "summary": summary})}


def data_url(raw: bytes, mime: str = "application/octet-stream") -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def test_the_server_changes_converts_and_makes_files(genie_srv):
    b, c, h = genie_srv
    doc = docx_file()
    r = c.post("/files/edit", headers=h, json={"name": "report.docx", "data": data_url(doc),
                                               "edits": [{"op": "replace", "find": "2025", "with": "2026", "all": True}]})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["edited"] and got["name"] == "report.docx" and got["changes"] == ['Replaced “2025” with “2026” (3 times)']
    assert got["mime"] == fe.MIME["docx"] and got["size"] == len(base64.b64decode(got["data"]))
    assert "Annual report 2026" in got["text"] and SEEN == []                     # exact edits: no AI at all
    SCRIPT[:] = [edit_answer({"op": "set", "at": "¶9", "text": "Thank you, Lyon."}, summary="Changed the last line.")]
    r = c.post("/files/edit", headers=h, json={"name": "report.docx", "data": data_url(doc), "instruction": "thank Lyon at the end",
                                               "context": "Person: it's for the board"})
    got = r.json()
    assert got["summary"] == "Changed the last line." and got["changes"] == ["Rewrote ¶9"]
    assert "¶1 [Title] Annual report 2025" in SEEN[-1]["messages"][1]["content"]   # the AI saw the numbered file
    assert SEEN[-1]["max_tokens"] == b.FILES_EDIT_MAX_TOKENS
    SCRIPT[:] = [{"content": '{"edits": [], "answer": "It thanks the readers."}'}]
    got = c.post("/files/edit", headers=h, json={"name": "report.docx", "data": data_url(doc), "instruction": "what does it end with?"}).json()
    assert got["edited"] is False and got["answer"] == "It thanks the readers." and got["data"] == ""
    for body, status, said in (({"data": data_url(doc), "edits": [{}]}, 400, "Give the file's name"),
                               ({"name": "r.docx", "data": "data:x;base64,%%%", "edits": [{}]}, 400, "data: URL"),
                               ({"name": "r.docx", "data": data_url(doc)}, 400, "Say what to change"),
                               ({"name": "r.exe", "data": data_url(b"MZ"), "edits": [{"op": "replace"}]}, 422, "can't change .exe")):
        r = c.post("/files/edit", headers=h, json=body)
        assert r.status_code == status and said in r.json()["detail"], (body, r.text)
    r = c.post("/files/convert", headers=h, json={"name": "report.docx", "data": data_url(doc), "to": "pdf"})
    assert r.status_code == 200 and r.json()["name"] == "report.pdf" and base64.b64decode(r.json()["data"]).startswith(b"%PDF-")
    assert c.post("/files/convert", headers=h, json={"name": "report.docx", "data": data_url(doc), "to": "dwg"}).status_code == 422
    r = c.post("/files/make", headers=h, json={"format": "pptx", "title": "Q3 review", "content": "## Sales\n- Up 12%"})
    assert r.status_code == 200 and r.json()["name"] == "Q3 review.pptx" and r.json()["mime"] == fe.MIME["pptx"]
    r = c.post("/files/make", headers=h, json={"format": "xlsx", "title": "Costs", "rows": [["Item", "Cost"], ["Taxi", 35]]})
    assert r.status_code == 200 and r.json()["name"] == "Costs.xlsx"
    assert c.post("/files/make", headers=h, json={"format": "odg", "title": "x", "content": "x"}).status_code == 422
    for path in ("/files/edit", "/files/convert", "/files/make"):
        assert c.post(path, json={}).status_code == 401                            # signed in only


# ---------------------------------------------------------------- the Developer API, the CLI and the SDKs
@pytest.fixture
def dev(genie_srv):
    b, c, h = genie_srv
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    key = b._create_api_key("ib@example.com", "test")["key"]
    return b, c, {"Authorization": f"Bearer {key}"}, key


def test_the_developer_api_reads_changes_converts_and_makes_files(dev):
    b, c, k, _key = dev
    doc = docx_file()
    r = c.post("/v1/files/read", headers=k, files={"file": ("report.docx", doc)})
    assert r.status_code == 200 and r.json()["view"].startswith("report.docx: a Word document, 9 paragraphs.")
    assert "¶8 [table cell] 4,500" in r.json()["view"]
    r = c.post("/v1/files/edit", headers=k, files={"file": ("report.docx", doc)},
               data={"edits": json.dumps([{"op": "set", "at": "¶8", "text": "4,950"}])})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["object"] == "file" and got["changes"] == ["Rewrote ¶8"]
    assert "¶8 [table cell] 4,950" in fe.view(base64.b64decode(got["data"]), "report.docx")
    SCRIPT[:] = [edit_answer({"op": "replace", "find": "Lyon", "with": "Dakar"})]
    r = c.post("/v1/files/edit", headers=k, json={"name": "report.docx", "base64": base64.b64encode(doc).decode(),
                                                  "instruction": "Dakar, not Lyon"})
    assert r.json()["changes"] == ['Replaced “Lyon” with “Dakar”']
    r = c.post("/v1/files/convert", headers=k, files={"file": ("costs.csv", b"Item,Cost\nTaxi,35\n")}, data={"to": "xlsx"})
    assert r.status_code == 200 and r.json()["name"] == "costs.xlsx" and r.json()["object"] == "file"
    r = c.post("/v1/files/make", headers=k, json={"format": "docx", "title": "Minutes", "content": "# Minutes\n- Ama joined"})
    assert r.status_code == 200 and r.json()["name"] == "Minutes.docx"
    for path, kw, status, code in (("/v1/files/edit", {"files": {"file": ("r.docx", doc)}, "data": {"edits": "[nope"}}, 400, "invalid_request"),
                                   ("/v1/files/edit", {"json": {"name": "r.docx", "base64": base64.b64encode(doc).decode()}}, 400, "missing_edits"),
                                   ("/v1/files/edit", {"json": {"name": "r.bin", "base64": "aGk=", "edits": [{"op": "x"}]}}, 422, "file_error"),
                                   ("/v1/files/convert", {"json": {"name": "r.docx"}}, 400, "invalid_file"),
                                   ("/v1/files/make", {"json": {"format": "dwg", "title": "x", "content": "x"}}, 422, "file_error")):
        r = c.post(path, headers=k, **kw)
        assert (r.status_code, r.json()["error"]["code"]) == (status, code), (path, r.text)
    assert c.post("/v1/files/edit", json={"name": "x.txt", "base64": "aGk=", "edits": []}).status_code == 401
    spec = c.get("/v1/openapi.json").json()
    for path, op in (("/files/edit", "editFile"), ("/files/convert", "convertFile"), ("/files/make", "makeFile")):
        assert spec["paths"][path]["post"]["operationId"] == op
    assert {"EditedFile", "MadeFile"} <= set(spec["components"]["schemas"]) and "view" in spec["components"]["schemas"]["FileText"]["properties"]


def test_the_cli_edits_converts_and_makes_files(dev, tmp_path, monkeypatch, capsys):
    from gink_cli import main as m
    b, c, k, key = dev

    def api(key_, base, method, path, **kw):
        r = c.request(method, "/v1" + path, headers=k, **kw)
        if r.status_code != 200:
            raise m.GinkError(r.json()["error"]["message"])
        return r
    monkeypatch.setattr(m, "_env_call", api)
    report = tmp_path / "report.docx"
    report.write_bytes(docx_file())
    SCRIPT[:] = [edit_answer({"op": "replace", "find": "2025", "with": "2026", "all": True}, summary="Made it 2026.")]
    assert m.edit_file_command(key, "x", [str(report), "change", "every", "2025", "to", "2026"]) == 0
    out = capsys.readouterr().out
    edited = tmp_path / "report (edited).docx"
    assert out.startswith("Made it 2026.\n  - Replaced “2025” with “2026” (3 times)\n") and f"Saved {edited}" in out
    assert "Annual report 2026" in fe.view(edited.read_bytes(), "report.docx") and report.read_bytes() == docx_file()
    assert SEEN[-1]["messages"][1]["content"].startswith("The person's request: change every 2025 to 2026")
    edits = tmp_path / "edits.json"
    edits.write_text(json.dumps([{"op": "set", "at": "¶9", "text": "Bye."}]))
    assert m.edit_file_command(key, "x", [str(report), "--edits", str(edits), "-o", str(tmp_path / "bye.docx")]) == 0
    assert "¶9 Bye." in fe.view((tmp_path / "bye.docx").read_bytes(), "bye.docx")
    assert m.edit_file_command(key, "x", [str(report), "--edits", str(edits)]) == 0
    assert (tmp_path / "report (edited) (2).docx").exists()                        # never over a file
    capsys.readouterr()
    SCRIPT[:] = [{"content": '{"edits": [], "answer": "Nine paragraphs."}'}]
    assert m.edit_file_command(key, "x", [str(report), "how", "long", "is", "it?"]) == 0
    assert capsys.readouterr().out.strip() == "Nine paragraphs."
    assert m.convert_file_command(key, "x", [str(report), "PDF"]) == 0
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF-")
    notes = tmp_path / "plan.md"
    notes.write_text("# Plan\n## Week 1\n- Clear the field\n")
    assert m.make_file_command(key, "x", ["pptx", "Harvest plan", str(notes), "-o", str(tmp_path / "plan.pptx")]) == 0
    assert fe.view_parts((tmp_path / "plan.pptx").read_bytes(), "plan.pptx")[0].startswith("plan.pptx: a PowerPoint deck, 2 slides.")
    rows = tmp_path / "costs.csv"
    rows.write_text("Item,Cost\nTaxi,35\n")
    monkeypatch.chdir(tmp_path)
    assert m.make_file_command(key, "x", ["xlsx", "Costs", str(rows)]) == 0 and (tmp_path / "Costs.xlsx").exists()
    for argv, said in (([], "gink edit FILE"), ([str(tmp_path / "missing.docx"), "x"], "there's no file"),
                       ([str(report)], "say what to change")):
        with pytest.raises(m.GinkError, match=said):
            m.edit_file_command(key, "x", argv)
    main = open(os.path.join(ROOT, "cli", "gink_cli", "main.py"), encoding="utf-8").read()
    assert 'if argv[:1] == ["edit"]' in main and 'gink edit FILE "change"' in main and 'gink make FORMAT "title"' in main


def test_the_python_sdk_changes_converts_and_makes_files(dev, tmp_path):
    from gink import client as sdk
    b, c, k, key = dev
    client = sdk.Client(api_key=key, base_url="http://testserver/v1", http=c)
    path = tmp_path / "report.docx"
    path.write_bytes(docx_file())
    assert "¶2 Our revenue grew by 12 percent" in client.files.read(str(path)).view
    SCRIPT[:] = [edit_answer({"op": "replace", "find": "12 percent", "with": "15 percent"}, summary="Now 15 percent.")]
    got = client.files.edit(str(path), "make it 15 percent")
    assert got.summary == "Now 15 percent." and got.changes == ['Replaced “12 percent” with “15 percent”']
    saved = got.save(str(tmp_path / "new.docx"))
    assert "15 percent" in fe.view(open(saved, "rb").read(), "new.docx")
    exact = client.files.edit(docx_file(), edits=[{"op": "delete", "at": "¶3"}], name="report.docx")
    assert exact.changes == ["Deleted ¶3"] and exact.bytes.startswith(b"PK")
    assert client.files.convert(str(path), "md").bytes.decode().startswith("# Annual report 2025")
    deck = client.files.make("pptx", "Harvest", "## Week 1\n- Plant")
    assert deck.name == "Harvest.pptx" and deck.save(str(tmp_path / "h.pptx")).endswith("h.pptx")
    sheet = client.files.make("csv", "Costs", rows=[["Item", "Cost"], ["Taxi", 35]])
    assert sheet.bytes.decode("utf-8-sig").splitlines() == ["Item,Cost", "Taxi,35"]
    with pytest.raises(sdk.GinkAPIError) as e:
        client.files.edit(docx_file(), name="report.docx")
    assert e.value.status == 400 and e.value.code == "missing_edits"


def test_the_js_sdk_changes_converts_and_makes_files():
    src = open(os.path.join(ROOT, "sdk", "js", "index.js"), encoding="utf-8").read()
    types_ = open(os.path.join(ROOT, "sdk", "js", "index.d.ts"), encoding="utf-8").read()
    assert "export interface GinkFile" in types_ and "export type FileEdit" in types_ and "view?: string" in types_
    assert "edit: async (file, { instruction, edits, name, context } = {})" in src and "function withBytes(file)" in src
    if not shutil.which("node"):
        pytest.skip("node not installed")
    script = ("import { Gink } from " + json.dumps(os.path.join(ROOT, "sdk", "js", "index.js")) + ";\n"
              "const calls = [];\n"
              "const g = new Gink({ apiKey: 'gink_live_x', fetch: async (url, init) => {\n"
              "  const b = init.body instanceof FormData ? Object.fromEntries([...init.body.keys()].map(k => [k, k === 'file' ?"
              " init.body.get(k).name : init.body.get(k)])) : JSON.parse(init.body);\n"
              "  calls.push([url.split('/v1')[1], b]);\n"
              "  return new Response(JSON.stringify({ object: 'file', name: 'out.bin', mime: 'text/plain', size: 2, data: 'aGk=',"
              " changes: ['Rewrote ¶9'] }), { status: 200, headers: { 'content-type': 'application/json' } }); } });\n"
              "const a = await g.files.edit(new Uint8Array([1, 2]), { name: 'report.docx', instruction: 'thank Lyon' });\n"
              "const e = await g.files.edit(new Uint8Array([1]), { name: 'r.docx', edits: [{ op: 'set', at: '¶9', text: 'Bye' }] });\n"
              "const v = await g.files.convert(new Uint8Array([1]), 'pdf', { name: 'r.docx', sheet: '' });\n"
              "const m = await g.files.make('pptx', 'Plan', { content: '## Week 1' });\n"
              "const f = await g.editFile(new Uint8Array([1]), 'shorter', { name: 'n.md' });\n"
              "console.log(JSON.stringify([new TextDecoder().decode(a.bytes()), a.changes, await m.blob().text(),"
              " Object.keys(e).includes('bytes'), calls]));")
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    text, changes, blob, enumerable, calls = json.loads(r.stdout)
    assert text == "hi" and changes == ["Rewrote ¶9"] and blob == "hi" and enumerable is False
    assert calls == [["/files/edit", {"file": "report.docx", "instruction": "thank Lyon"}],
                     ["/files/edit", {"file": "r.docx", "edits": '[{"op":"set","at":"¶9","text":"Bye"}]'}],
                     ["/files/convert", {"file": "r.docx", "to": "pdf"}],
                     ["/files/make", {"format": "pptx", "title": "Plan", "content": "## Week 1"}],
                     ["/files/edit", {"file": "n.md", "instruction": "shorter"}]]


# ---------------------------------------------------------------- Gink Genie and the managed agents
def test_genie_changes_documents_and_pictures_in_their_own_format(genie_srv, monkeypatch):
    b, c, h = genie_srv
    pid = c.post("/genie/projects", headers=h, json={"name": "Board pack"}).json()["project"]["id"]
    assert c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "docs/report.docx",
                                                                 "content_b64": base64.b64encode(docx_file()).decode()}).status_code == 200
    assert c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "logo.png",
                                                                 "content_b64": base64.b64encode(png_file()).decode()}).status_code == 200
    looked = []

    async def see(data_url_, what, prompt="", ask="", max_tokens=400):
        looked.append((data_url_[:22], what, ask))
        return "A red square with no words in it."
    monkeypatch.setattr(b, "_see_link_picture", see)
    SCRIPT[:] = [
        {"content": "", "tool_calls": [call("read_file", path="docs/report.docx"), call("look_at_picture", path="logo.png",
                                                                                         question="any words?")]},
        {"content": "", "tool_calls": [call("edit_document", path="docs/report.docx",
                                            edits=[{"op": "replace", "find": "2025", "with": "2026", "all": True},
                                                   {"op": "set", "at": "¶8", "text": "4,950"}]),
                                       call("convert_file", path="docs/report.docx", to="pdf"),
                                       call("make_document", path="slides/summary.pptx", title="Summary",
                                            content="# Summary\n## Growth\n- 15 percent"),
                                       call("edit_picture", path="logo.png", edits=[{"op": "resize", "width": 100},
                                                                                    {"op": "format", "to": "webp"}]),
                                       call("edit_document", path="logo.png", edits=[]),
                                       call("edit_document", path="docs/report.docx", edits=[{"op": "set", "at": "¶99", "text": "x"}])]},
        {"content": "Updated the report, made a PDF and a summary deck, and a smaller logo."}]
    r = c.post(f"/genie/projects/{pid}/ask", headers=h, json={"instruction": "update the report to 2026 and make the pack"})
    assert r.status_code == 200, r.text
    res = r.json()
    tools = {t["function"]["name"] for t in SEEN[0]["tools"]}
    assert {"edit_document", "make_document", "convert_file", "edit_picture", "look_at_picture"} <= tools
    answers = [m_["content"] for m_ in SEEN[1]["messages"] if m_["role"] == "tool"]
    assert answers[0].startswith("[report.docx: a Word document, 9 paragraphs.") and "Change it with edit_document.]" in answers[0]
    assert "¶8 [table cell] 4,500" in answers[0] and "1| " not in answers[0]          # its own numbers, not line numbers
    assert answers[1] == "A red square with no words in it." and looked[0][0] == "data:image/png;base64,"
    assert "Question: any words?" in looked[0][2]
    done = [m_["content"] for m_ in SEEN[2]["messages"] if m_["role"] == "tool"][2:]          # after the first two
    assert done[0] == 'Saved docs/report.docx: Replaced “2025” with “2026” (3 times); Rewrote ¶8.'
    assert done[1].startswith("Saved docs/report.pdf (") and done[1].endswith("made from docs/report.docx.")
    assert done[2].startswith("Made slides/summary.pptx (")
    assert done[3] == "Saved logo.webp: Resized it to 100 × 75; Made it a WEBP. (logo.png is still there.)"
    assert done[4] == "Error: logo.png is a picture: use edit_picture."
    assert done[5] == "Not done: set: the document has 9 paragraphs: ¶99 isn't there"
    assert sorted((x["path"], x["action"]) for x in res["changes"]) == [
        ("docs/report.docx", "changed"), ("docs/report.pdf", "created"), ("logo.webp", "created"),
        ("slides/summary.pptx", "created")]
    got = c.get(f"/genie/projects/{pid}/file", headers=h, params={"path": "docs/report.docx"}).json()
    assert got["document"] and got["text"].startswith("[report.docx -- a document: ask Genie to change it]")
    assert "Annual report 2026" in got["text"] and "4,950" in got["text"]                    # the Code tab: its new text
    assert "¶8 [table cell] 4,950" in b._genie_tool(pid, "read_file", {"path": "docs/report.docx"}, [])
    files = {f["path"]: f for f in c.get(f"/genie/projects/{pid}", headers=h).json()["files"]}
    assert files["docs/report.pdf"].get("document") and files["logo.webp"].get("picture")
    assert "edit_document" not in b.GENIE_READ_ONLY and "look_at_picture" in b.GENIE_READ_ONLY   # plan mode only looks


def test_managed_agents_change_files_in_their_environment(dev):
    b, c, k, _key = dev
    env = c.post("/v1/environments", headers=k, json={"name": "finance"}).json()["id"]
    assert c.put(f"/v1/environments/{env}/files/budget.xlsx", headers=k, content=workbook_with_a_table()).status_code == 200
    SCRIPT[:] = [{"content": "", "tool_calls": [call("read_file", path="budget.xlsx")]},
                 {"content": "", "tool_calls": [call("edit_document", path="budget.xlsx",
                                                     edits=[{"op": "append", "sheet": "Budget", "row": ["Taxi", "35"]}]),
                                                call("convert_file", path="budget.xlsx", to="csv")]},
                 {"content": "Added the taxi and saved a CSV copy."}]
    it = c.post("/v1/interactions", headers=k, json={"input": "Add a taxi row (35) to the budget and give me a CSV",
                                                     "environment": env}).json()
    assert it["status"] == "completed" and sorted(it["files_changed"]) == ["budget.csv", "budget.xlsx"]
    assert "Budget!A1 = Item | B1 = Cost" in json.dumps(SEEN[1]["messages"], ensure_ascii=False)
    work = [s for s in it["steps"] if s["tool"] in ("edit_document", "convert_file")]
    assert [(s["tool"], s["path"], s["changed"]) for s in work] == [("edit_document", "budget.xlsx", True),
                                                                  ("convert_file", "budget.csv", True)]   # the file it made
    csv_text = c.get(f"/v1/environments/{env}/files/budget.csv", headers=k).text
    assert "Taxi,35" in csv_text.replace("\r", "")
    import openpyxl
    xlsx = c.get(f"/v1/environments/{env}/files/budget.xlsx", headers=k).content
    assert openpyxl.load_workbook(io.BytesIO(xlsx))["Budget"]["A4"].value == "Taxi"
    names = {t["function"]["name"] for t in b._agent_file_tools()}
    assert {"edit_document", "make_document", "convert_file", "edit_picture", "look_at_picture"} <= names
    assert "run_command" not in names


# ---------------------------------------------------------------- the apps: a file in the chat, and on this computer
class _FakeAI:
    """Groq's client, as the apps use it: the answers it gives, the requests it got."""
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []
        outer = self

        class _Completions:
            async def create(self, **kw):
                outer.asked.append(kw)
                text = outer.answers.pop(0)

                class _R:
                    choices = [type("C", (), {"message": type("M", (), {"content": text})()})()]
                return _R()
        self.chat = type("Chat", (), {"completions": _Completions()})()


def _brain(tmp_path, ai):
    from test_sync_attach_memory_briefing import _Hist
    from ginkassistant.services.groq_worker import GroqBrain
    w = GroqBrain.__new__(GroqBrain)
    w.history, w.session_id, w.client, w.preferred_model = _Hist(tmp_path / "h.db"), "c1", ai, "openai/gpt-oss-120b"
    w.files_dir = str(tmp_path / "files")

    async def model(requested):
        return requested
    w.resolve_model = model
    return w


def test_the_apps_change_a_file_attached_in_the_chat_and_keep_the_newest_version(tmp_path):
    from ginkassistant.services.attachments import load_bytes
    ai = _FakeAI(json.dumps({"edits": [{"op": "replace", "find": "2025", "with": "2026", "all": True}],
                             "summary": "Moved the report to 2026."}),
                 json.dumps({"edits": [{"op": "set", "at": "¶9", "text": "Thank you, Accra."}], "summary": "Thanked Accra."}),
                 '{"edits": [], "answer": "It has one table."}')
    w = _brain(tmp_path, ai)
    att = load_bytes(docx_file(), "report.docx")
    assert w.file_target("what's in this report?", [att], "c1") is None                    # a question: the usual answer
    assert w.file_target("replace 2025 with 2026 everywhere", [att], "c1") == (att.raw, "report.docx")
    shown, status = [], []

    async def on_token(t):
        shown.append(t)
    reply = asyncio.run(w._cloud_reply("replace 2025 with 2026 everywhere", on_token, "system", [att], on_status=status.append))
    assert status == ["Changing report.docx…"]
    assert reply.startswith("Moved the report to 2026.\n- Replaced “2025” with “2026” (3 times)")
    assert "(gink://file/report.docx)" in reply and shown == [reply]
    made_file = tmp_path / "files" / "report.docx"
    assert "Annual report 2026" in fe.view(made_file.read_bytes(), "report.docx")
    assert ai.asked[0]["max_tokens"] == 6000 and "X-Gink-Turn" in ai.asked[0]["extra_headers"]
    assert [m_["role"] for m_ in w.history.get_history("c1")] == ["user", "assistant"]          # the turn is in the chat
    kept = w.history.chat_file_raw("c1", "report.docx")
    assert "Annual report 2026" in fe.view(kept, "report.docx")                            # the chat keeps the newest
    assert "Annual report 2026" in w.history.chat_files("c1")[0]["text"]
    # later, with nothing attached: the kept file is named -- the change builds on the newest version
    assert w.file_target("in the report, add a thank-you to Accra at the end", [], "c1") == (kept, "report.docx")
    assert w.file_target("write a report on solar energy", [], "c1") is None              # a new report: not this one
    reply = asyncio.run(w._cloud_reply("in the report, add a thank-you to Accra at the end", None, "system", []))
    assert reply.startswith("Thanked Accra.\n- Rewrote ¶9") and "report (2).docx" in reply  # a new name, never over one
    again = w.history.chat_file_raw("c1", "report.docx")
    assert lines_of(again, "report.docx")[0] == "¶1 [Title] Annual report 2026" and "Thank you, Accra." in fe.view(again, "report.docx")
    asked_file = asyncio.run(w._file_reply("can you fix the table if it's wrong?", (again, "report.docx"), "c1", [], None, None))
    assert asked_file is None and ai.answers == []                                # the AI answered: the chat goes on
    assert asyncio.run(w._file_reply("in the report, what's the table about?", (again, "report.docx"), "c1", [], None, None)) is None
    assert w.file_target("change the title", [], "c1") is None                              # no file named, no kind said
    photo = load_bytes(png_file(), "homework.png")
    assert w.file_target("fix this", [photo], "c1") is None                                  # a photo of homework: answered
    assert w.file_target("crop it square", [photo], "c1") == (photo.raw, "homework.png")
    assert w.file_target("delete the second paragraph of the document", [], "c1") == (again, "report.docx")


def test_the_apps_turn_a_kept_file_into_another_format(tmp_path):
    from ginkassistant.services.attachments import load_bytes
    w = _brain(tmp_path, _FakeAI())
    att = load_bytes(docx_file(), "report.docx")
    w.keep_chat_files("c1", [att])
    reply = asyncio.run(w._cloud_reply("make the report a PDF", None, "system", []))
    assert reply.startswith("Here it is as PDF.") and "(gink://file/report.pdf)" in reply
    assert (tmp_path / "files" / "report.pdf").read_bytes().startswith(b"%PDF-")
    w.files_dir = None
    assert "there's nowhere to keep it here" in asyncio.run(w._cloud_reply("convert the report to markdown", None, "s", []))


def test_the_desktop_agent_reads_changes_and_converts_files_on_this_computer(tmp_path, monkeypatch):
    from ginkassistant.services.actions import ToolRunner
    from test_actions import FakeDevice, store
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    docs = tmp_path / "Documents"
    docs.mkdir()
    (docs / "report.docx").write_bytes(docx_file())
    (docs / "logo.png").write_bytes(png_file())
    r = ToolRunner(store(), FakeDevice())
    r.files_dir = str(tmp_path / "gink-files")
    seen = []

    async def see(url, question):
        seen.append((url[:11], question))
        return "a red square"
    r.see_picture = see
    from ginkassistant.services.actions.tools import TOOL_SPECS
    names = {t["function"]["name"] for t in TOOL_SPECS}
    assert {"read_file", "edit_file", "convert_file"} <= names
    got = asyncio.run(r.execute("read_file", {"which": "~/Documents/report.docx"}))
    assert got["ok"] and "a Word document, 9 paragraphs." in got["message"] and "¶8 [table cell] 4,500" in got["message"]
    pic = asyncio.run(r.execute("read_file", {"which": str(docs / "logo.png"), "question": "colour?"}))
    assert pic["ok"] and pic["message"].endswith("What it shows: a red square") and "picture" not in pic
    assert seen == [("data:image/", "colour?")]                                       # made small enough to look at
    done = asyncio.run(r.execute("edit_file", {"which": "~/Documents/report.docx",
                                               "edits": [{"op": "replace", "find": "2025", "with": "2026", "all": True}]}))
    assert done["ok"] and done["message"].startswith("Changed report.docx: Replaced “2025” with “2026” (3 times).")
    assert os.path.isfile(done["backup"]) and open(done["backup"], "rb").read() == docx_file()    # the old one is kept
    assert "Annual report 2026" in fe.view((docs / "report.docx").read_bytes(), "report.docx")
    conv = asyncio.run(r.execute("convert_file", {"which": "~/Documents/report.docx", "to": "pdf"}))
    assert conv["ok"] and (docs / "report.pdf").read_bytes().startswith(b"%PDF-")
    nothing = asyncio.run(r.execute("edit_file", {"which": "~/Documents/report.docx",
                                                  "edits": [{"op": "replace", "find": "Mars", "with": "x"}]}))
    assert not nothing["ok"] and nothing["message"].startswith("Nothing was changed: replace: “Mars” isn't in the document.")
    hidden = tmp_path / ".config"
    hidden.mkdir()
    (hidden / "s.csv").write_text("a,b\n")
    refused = asyncio.run(r.execute("edit_file", {"which": str(hidden / "s.csv"), "edits": [{"op": "append", "row": ["c"]}]}))
    assert not refused["ok"] and "hidden or system files" in refused["message"]
    assert not asyncio.run(r.execute("read_file", {"which": "~/Documents/missing.docx"}))["ok"]


# ---------------------------------------------------------------- the web app (Chromium)
def _browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_the_web_app_changes_an_attached_file_converts_it_and_makes_files(tmp_path):
    html = open(os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "index.html"), encoding="utf-8").read()
    token = "x." + base64.urlsafe_b64encode(json.dumps({"name": "Ibrahim"}).encode()).decode().rstrip("=") + ".y"
    doc = docx_file()
    new_doc = fe.apply(doc, "report.docx", [{"op": "replace", "find": "2025", "with": "2026", "all": True}]).raw
    sent = {"edit": [], "convert": [], "make": [], "chat": 0}

    def api(route):
        url = route.request.url
        body = json.loads(route.request.post_data or "{}") if route.request.method == "POST" else {}
        if url.rstrip("/").endswith("/app"):
            return route.fulfill(body=html, content_type="text/html")
        if url.endswith("/sync"):
            return route.fulfill(json={"changes": {}, "now": time.time()})
        if url.endswith("/attachments/read"):
            return route.fulfill(json={"name": "report.docx", "kind": "text", "text": "Annual report 2025", "note": ""})
        if "/render" in url:
            from ginkassistant.services.markdown_render import render_markdown_body
            if "markdown" in body:
                return route.fulfill(json={"html": render_markdown_body(body["markdown"])})
            return route.fulfill(json={"html": [render_markdown_body(x) for x in body.get("items") or []]})
        if url.endswith("/files/edit"):
            sent["edit"].append(body)
            return route.fulfill(json={"name": "report.docx", "kind": "docx", "mime": fe.MIME["docx"], "size": len(new_doc),
                                       "data": base64.b64encode(new_doc).decode(), "edited": True,
                                       "changes": ['Replaced “2025” with “2026” (3 times)'], "problems": [],
                                       "summary": "Moved the report to 2026.", "answer": "", "text": "Annual report 2026"})
        if url.endswith("/files/convert"):
            sent["convert"].append(body)
            return route.fulfill(json={"name": "report.pdf", "mime": "application/pdf", "size": 9,
                                       "data": base64.b64encode(b"%PDF-1.4\n").decode()})
        if url.endswith("/files/make"):
            sent["make"].append(body)
            return route.fulfill(json={"name": "Notes.docx", "mime": fe.MIME["docx"], "size": 2, "data": "UEs="})
        if url.endswith("/ai/openai/v1/chat/completions"):
            sent["chat"] += 1
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                 body='data: {"choices": [{"delta": {"content": "It is a report."}}]}\n\ndata: [DONE]\n\n')
        return route.fulfill(json={})

    def wait(cond, ms=15000):                   # a busy machine (the whole suite at once) is slower
        end = time.time() + ms / 1000
        while time.time() < end:
            if cond():
                return True
            pg.wait_for_timeout(100)
        return False
    with _browser()() as p:
        try:
            br = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium here ({type(exc).__name__})")
        errors = []
        ctx = br.new_context(viewport={"width": 1200, "height": 850}, accept_downloads=True)
        ctx.route("http://gink.test/**", api)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://gink.test/app")
        pg.evaluate("""([t]) => { localStorage.setItem('gink_token', t); localStorage.setItem('gink_email', 'ib@example.org');
            localStorage.setItem('gink_sessions', JSON.stringify({f1: {id: 'f1', title: 'Report', messages: [],
                                                                        updated: Date.now() / 1000}})); }""", [token])
        pg.goto("http://gink.test/app")
        pg.wait_for_function("() => window.ginkStarted === true", timeout=20000)   # started: it won't open a new chat
        pg.evaluate("ginkEmit('select_session', 'f1')")
        # the rules are the apps' rules, word for word
        rules = pg.evaluate("""([edits, nots, kept, converts, named, refers, pics]) => [
            edits.map(t => ginkFileRules.wantsEdit(t, true)), nots.map(t => ginkFileRules.wantsEdit(t, true)),
            kept.map(k => ginkFileRules.wantsEdit(k[0], false)), converts.map(c => ginkFileRules.wantsConvert(c[0])),
            named.map(n => ginkFileRules.namedIn(n[0], n[1])), refers.map(n => ginkFileRules.refersTo(n[0], n[1])),
            pics.map(c => ginkFileRules.wantsEdit(c[0], true, true))]""",
                            [EDIT_ASKS, NOT_EDITS, KEPT_ASKS, CONVERTS, NAMED, REFERS, PICTURE_ASKS])
        assert rules == [[fe.wants_edit(t) for t in EDIT_ASKS], [fe.wants_edit(t) for t in NOT_EDITS],
                         [fe.wants_edit(t, False) for t, _ in KEPT_ASKS], [fe.wants_convert(t) for t, _ in CONVERTS],
                         [fe.named_in(n, t) for n, t, _ in NAMED], [fe.refers_to(n, t) for n, t, _ in REFERS],
                         [fe.wants_edit(t, True, picture=True) for t, _ in PICTURE_ASKS]]
        pg.evaluate("([d]) => ginkEmit('attach_data', {name: 'report.docx', data: d})", [data_url(doc, fe.MIME["docx"])])
        pg.wait_for_timeout(300)
        pg.evaluate("ginkEmit('send', 'Replace 2025 with 2026 everywhere')")
        assert wait(lambda: len(sent["edit"]) == 1), "the file was never sent to be changed"
        assert sent["edit"][0]["name"] == "report.docx" and sent["edit"][0]["instruction"] == "Replace 2025 with 2026 everywhere"
        assert base64.b64decode(sent["edit"][0]["data"].split(",", 1)[1]) == doc and sent["chat"] == 0
        assert wait(lambda: "Moved the report to 2026." in pg.inner_text("#feed"))
        feed = pg.inner_text("#feed")
        assert "Replaced “2025” with “2026” (3 times)" in feed and "report.docx" in feed
        newest = [["report.docx", base64.b64encode(new_doc).decode(), "Annual report 2026"]]
        kept = lambda: pg.evaluate("ginkChatFiles('f1').then(f => f.map(x => [x.name, x.data.split(',')[1], x.text]))")
        assert kept() == newest                                          # the newest version, kept before the answer shows
        pg.wait_for_timeout(300)
        pg.evaluate("ginkEmit('send', 'make it a PDF')")                 # nothing attached: the file kept with the chat
        assert wait(lambda: len(sent["convert"]) == 1)
        assert sent["convert"][0]["to"] == "pdf" and base64.b64decode(sent["convert"][0]["data"].split(",", 1)[1]) == new_doc
        assert wait(lambda: "Here it is as PDF." in pg.inner_text("#feed"))
        with pg.expect_download() as dl:
            pg.evaluate("ginkEmit('file_save', 'report.pdf')")
        path = tmp_path / "got.pdf"
        dl.value.save_as(str(path))
        assert dl.value.suggested_filename == "report.pdf" and path.read_bytes() == b"%PDF-1.4\n"
        with pg.expect_download() as dl2:
            pg.evaluate("ginkEmit('make_file', {format: 'docx', title: 'Notes', content: '# Notes'})")
        assert dl2.value.suggested_filename == "Notes.docx"
        assert sent["make"] == [{"format": "docx", "title": "Notes", "content": "# Notes"}]
        pg.wait_for_timeout(300)
        pg.evaluate("ginkEmit('send', 'What is this report about?')")      # a question: the usual answer
        assert wait(lambda: sent["chat"] == 1) and len(sent["edit"]) == 1
        br.close()
    assert not errors, errors
