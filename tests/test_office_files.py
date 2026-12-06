"""Excel, PowerPoint and LibreOffice files (0.1.165): attached in the apps or the web app, linked in a message, or sent
to the API, Gink reads them -- every sheet row by row (dates as dates), every slide with its speaker notes, an
OpenDocument file's text -- straight from the files' own XML, with no extra library. Office files are zip archives:
each part's unpacked size is checked before it's read, so a "zip bomb" isn't opened, and the XML reader refuses
entity tricks. The files here are made by hand, the way Excel, PowerPoint and LibreOffice write them."""
import datetime
import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import pytest

from ginkassistant.services import attachments as att

SS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
PKG = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
ODF = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
       'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
       'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
       'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
       'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"')


def zipped(parts: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(name, data)
    return out.getvalue()


def serial(day: datetime.date) -> int:
    return (day - datetime.date(1899, 12, 30)).days


def workbook(sheet1: str, sheet2: str = "<row r=\"1\"><c r=\"A1\" t=\"inlineStr\"><is><t>Lagos and Accra trips</t></is></c></row>"
             "<row r=\"3\"><c r=\"C3\" t=\"inlineStr\"><is><t>far cell</t></is></c></row>") -> bytes:
    return zipped({
        "xl/workbook.xml": f'<workbook {SS} {R}><workbookPr/><sheets><sheet name="Budget 2027" sheetId="1" r:id="rId1"/>'
                           f'<sheet name="Notes" sheetId="2" r:id="rId2"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships {PKG}><Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="w"/>'
                                      f'<Relationship Id="rId2" Target="/xl/worksheets/sheet2.xml" Type="w"/></Relationships>',
        "xl/sharedStrings.xml": f'<sst {SS}><si><t>Item</t></si><si><r><t>Amount </t></r><r><t>(NGN)</t></r></si>'
                                f'<si><t>Due</t></si><si><t>School fees</t></si><si><t>東京</t><rPh><t>とうきょう</t></rPh></si></sst>',
        "xl/styles.xml": f'<styleSheet {SS}><numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts>'
                         '<cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="164"/><xf numFmtId="20"/><xf numFmtId="4"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": f"<worksheet {SS}><sheetData>{sheet1}</sheetData></worksheet>",
        "xl/worksheets/sheet2.xml": f"<worksheet {SS}><sheetData>{sheet2}</sheetData></worksheet>"})


BUDGET = (
    '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c><c r="D1" t="inlineStr"><is><t>Paid</t></is></c></row>'
    f'<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2" s="3"><v>250000</v></c><c r="C2" s="1"><v>{serial(datetime.date(2027, 1, 15))}</v></c><c r="D2" t="b"><v>1</v></c></row>'
    '<row r="3"><c r="A3" t="s"><v>4</v></c><c r="B3"><v>600000</v></c><c r="C3" s="2"><v>0.5</v></c><c r="D3" t="b"><v>0</v></c></row>'
    '<row r="4"><c r="A4" t="str"><f>"Total"</f><v>Total</v></c><c r="B4"><f>SUM(B2:B3)</f><v>850000</v></c></row>')


def test_excel_sheets_are_read_row_by_row_with_dates_as_dates():
    got = att.load_bytes(workbook(BUDGET), "budget.xlsx")
    assert got.kind == "text"
    assert got.text.split("\n") == [
        "[Sheet: Budget 2027]",
        "Item\tAmount (NGN)\tDue\tPaid",
        "School fees\t250000\t2027-01-15\tTRUE",
        "東京\t600000\t12:00\tFALSE",               # a phonetic guide isn't the text; a time is a time
        "Total\t850000",                                   # what a formula worked out
        "",
        "[Sheet: Notes]",
        "Lagos and Accra trips",
        "\t\tfar cell"]                                    # an empty column keeps its place
    assert att.load_bytes(workbook(BUDGET), "budget.xlsm").text == got.text


def test_a_big_sheet_stops_at_the_first_rows_and_a_zip_bomb_is_not_opened(monkeypatch):
    monkeypatch.setattr(att, "MAX_SHEET_ROWS", 3)
    rows = "".join(f'<row r="{i}"><c r="A{i}"><v>{i}</v></c></row>' for i in range(1, 50))
    text = att.xlsx_plain(workbook(rows))
    assert text.startswith("[Sheet: Budget 2027] (the first 3 rows)\n1\n2\n3\n\n[Sheet: Notes]")
    bomb = workbook(BUDGET.replace("Paid", "A" * (att.MAX_PART_BYTES + 10)))
    assert len(bomb) < 300_000                            # tiny when packed...
    with pytest.raises(att.AttachmentError, match="too big to read"):
        att.load_bytes(bomb, "budget.xlsx")                # ...40 MB when unpacked: not read


def test_entity_tricks_are_refused_not_expanded():
    laughs = ('<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">' +
              "".join(f'<!ENTITY lol{i} "{("&lol" + (str(i - 1) if i > 1 else "") + ";") * 10}">' for i in range(1, 10)) +
              f']><sst {SS}><si><t>&lol9;</t></si></sst>')
    book = zipped({"xl/workbook.xml": f"<workbook {SS}><sheets/></workbook>", "xl/sharedStrings.xml": laughs,
                   "xl/worksheets/sheet1.xml": f"<worksheet {SS}><sheetData/></worksheet>"})
    with pytest.raises(att.AttachmentError):
        att.load_bytes(book, "lol.xlsx")


def deck() -> bytes:
    def slide(*paras):
        body = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in paras)
        return f"<p:sld {P} {A}><p:cSld><p:spTree><p:sp><p:txBody>{body}</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    return zipped({
        "ppt/presentation.xml": f'<p:presentation {P} {R}><p:sldIdLst><p:sldId id="256" r:id="rId3"/>'
                                f'<p:sldId id="257" r:id="rId2"/></p:sldIdLst></p:presentation>',
        "ppt/_rels/presentation.xml.rels": f'<Relationships {PKG}><Relationship Id="rId2" Target="slides/slide1.xml" Type="s"/>'
                                          f'<Relationship Id="rId3" Target="slides/slide2.xml" Type="s"/></Relationships>',
        "ppt/slides/slide1.xml": slide("Budget", "Rice and water: 40,000 XOF"),
        "ppt/slides/slide2.xml": slide("Rainy season plan", "Clear the drains", "Stock rice and water"),
        "ppt/slides/_rels/slide2.xml.rels": f'<Relationships {PKG}><Relationship Id="rId1" Target="../notesSlides/notesSlide1.xml" '
                                            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"/></Relationships>',
        "ppt/notesSlides/notesSlide1.xml": f'<p:notes {P} {A}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Mention the '
                                           'Freetown flood map</a:t></a:r></a:p><a:p><a:fld type="slidenum"><a:t>1</a:t></a:fld></a:p>'
                                           '</p:txBody></p:sp></p:spTree></p:cSld></p:notes>'})


def test_powerpoint_slides_in_the_decks_order_with_speaker_notes():
    got = att.load_bytes(deck(), "plan.pptx")
    assert got.note == "2 slides"
    assert got.text == ("[Slide 1]\nRainy season plan\nClear the drains\nStock rice and water\n"
                        "(Speaker notes: Mention the Freetown flood map)\n\n[Slide 2]\nBudget\nRice and water: 40,000 XOF")


def odf(kind: str, body: str) -> bytes:
    return zipped({"mimetype": f"application/vnd.oasis.opendocument.{kind}",
                   "content.xml": f"<office:document-content {ODF}><office:body><office:{kind}>{body}</office:{kind}>"
                                  "</office:body></office:document-content>"})


def test_libreoffice_documents_spreadsheets_and_presentations():
    text = att.load_bytes(odf("text", "<text:h>Minutes</text:h><text:p>Attendees:<text:tab/>Ama<text:s/>and Kofi</text:p>"
                                       "<text:p>Page <text:page-number>3</text:page-number></text:p>"), "minutes.odt").text
    assert text == "Minutes\nAttendees:\tAma and Kofi\nPage"            # a footer's page number isn't content
    sheet = att.load_bytes(odf("spreadsheet", '<table:table table:name="Market"><table:table-row><table:table-cell>'
                                              "<text:p>Yam</text:p></table:table-cell><table:table-cell "
                                              'table:number-columns-repeated="2"/><table:table-cell><text:p>1,200</text:p>'
                                              "</table:table-cell><table:table-cell table:number-columns-repeated=\"16000\"/>"
                                              "</table:table-row></table:table>"), "market.ods").text
    assert sheet == "[Sheet: Market]\nYam\t\t\t1,200"                    # 16,000 empty columns: not 16,000 tabs
    slides = att.load_bytes(odf("presentation", "<draw:page><draw:frame><draw:text-box><text:p>Harvest</text:p>"
                                                "</draw:text-box></draw:frame><presentation:notes><draw:frame "
                                                'presentation:class="notes"><draw:text-box><text:p>Thank the farmers</text:p>'
                                                '</draw:text-box></draw:frame><draw:frame presentation:class="page-number">'
                                                "<draw:text-box><text:p>&lt;number&gt;</text:p></draw:text-box></draw:frame>"
                                                "</presentation:notes></draw:page>"), "talk.odp")
    assert slides.text == "[Slide 1]\nHarvest\n(Speaker notes: Thank the farmers)" and slides.note == "1 slide"


def test_old_formats_and_damaged_files_are_said_plainly():
    old = att.load_bytes(b"\xd0\xcf\x11\xe0" + b"\x00" * 100, "accounts.xls")       # attached anyway (0.1.173), with the way out
    assert old.kind == "text" and "old Office format: for everything in it, save it as .xlsx" in old.text
    with pytest.raises(att.AttachmentError, match="Couldn't open notes.pptx as a PowerPoint deck"):
        att.load_bytes(b"not a zip", "notes.pptx")
    with pytest.raises(att.AttachmentError, match="looks empty"):
        att.load_bytes(odf("text", ""), "empty.odt")
    assert {".xlsx", ".pptx", ".odt", ".ods", ".odp", ".docx", ".pdf"} <= att.DOC_EXT
    main = open(os.path.join(os.path.dirname(__file__), "..", "src", "ginkassistant", "ui", "main_screen.py"),
                encoding="utf-8").read()
    assert "exts = None" in main and "file_types=exts" in main    # the apps' file picker offers them -- any file (0.1.175)


def test_the_web_app_and_links_read_office_files_too(tmp_path, monkeypatch):
    import asyncio
    import base64
    import httpx
    from ginkassistant.services import web_reader as wr
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "g.db"))
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    c = TestClient(b.app)
    b._upsert_user("ama@example.org", "Ama", None, "password")
    h = {"Authorization": "Bearer " + b._token_response("ama@example.org", "Ama")["token"]}
    data = "data:application/octet-stream;base64," + base64.b64encode(deck()).decode()
    r = c.post("/attachments/read", headers=h, json={"name": "plan.pptx", "data": data})
    assert r.status_code == 200 and r.json()["text"].startswith("[Slide 1]\nRainy season plan") and r.json()["note"] == "2 slides"

    def site(request):
        if request.url.path == "/budget.xlsx":                  # many servers say "some bytes": the name says what
            return httpx.Response(200, headers={"content-type": "application/octet-stream"}, content=workbook(BUDGET))
        return httpx.Response(200, headers={"content-type": "application/vnd.openxmlformats-officedocument."
                                                             "presentationml.presentation"}, content=deck())
    real = httpx.AsyncClient

    class Mock(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(site)
            super().__init__(*a, **k)
    monkeypatch.setattr(httpx, "AsyncClient", Mock)
    monkeypatch.setattr(wr, "_resolve", lambda host: ["93.184.216.34"])
    wr._CACHE.clear()
    sheet = asyncio.run(wr.fetch_link("https://files.example.org/budget.xlsx"))
    assert sheet["kind"] == "spreadsheet" and "School fees\t250000\t2027-01-15\tTRUE" in sheet["body"]
    slides = asyncio.run(wr.fetch_link("https://files.example.org/download?id=7"))
    assert slides["kind"] == "slide deck" and slides["slides"] == 2
    note = wr.context_note([sheet, slides], code="c0de")
    assert "[Link 1] A spreadsheet · https://files.example.org/budget.xlsx" in note
    assert "(A slide deck of 2 slides; each slide's text follows, with its speaker notes.)" in note
    wr._CACHE.clear()
