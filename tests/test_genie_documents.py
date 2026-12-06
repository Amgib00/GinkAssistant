"""Documents in Gink Genie and in agents' environments (0.1.165): a PDF, Word, Excel, PowerPoint or LibreOffice file
added to a project is kept exactly as it is (preview download, ZIP, GitHub) and read_file gives Genie and agents its
text -- read off the server's event loop, once. Since 0.1.170 a Word, Excel, PowerPoint or LibreOffice file's text for
the AI is its parts numbered, so edit_document can change it in its own format (tests/test_files_everywhere.py); the
Code tab shows the text people read. Documents are never written as text. The AI is simulated (tests/test_genie.py)."""
import asyncio
import base64
import io
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
from test_genie import SCRIPT, SEEN, call                          # the simulated AI (genie_srv: conftest.py)
from test_links_seen_and_read import tiny_pdf
from test_office_files import BUDGET, deck, workbook

ROOT = os.path.join(os.path.dirname(__file__), "..")
MENU = tiny_pdf("Jollof rice 2500 NGN, Thieboudienne 3000 XOF")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_documents_are_kept_as_they_are_and_read_as_text(genie_srv):
    b, c, h = genie_srv
    pid = c.post("/genie/projects", headers=h, json={"name": "Ama's shop"}).json()["project"]["id"]
    book = workbook(BUDGET)
    r = c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "prices.xlsx", "content_b64": _b64(book)})
    assert r.status_code == 200, r.text
    entry = [f for f in r.json()["files"] if f["path"] == "prices.xlsx"][0]
    assert entry["document"] is True and "picture" not in entry and entry["size"] == len(book)
    got = c.get(f"/genie/projects/{pid}/file", headers=h, params={"path": "prices.xlsx"}).json()
    assert got["document"] is True and got["mime"].endswith("spreadsheetml.sheet") and "content" not in got
    assert got["text"].startswith("[prices.xlsx -- a document: ask Genie to change it]")        # the Code tab: its text
    assert "School fees\t250000\t2027-01-15\tTRUE" in got["text"]
    assert "prices.xlsx (document, " in b._genie_tool(pid, "list_files", {}, [])
    read = b._genie_tool(pid, "read_file", {"path": "prices.xlsx"}, [])
    assert read.startswith("[prices.xlsx: an Excel workbook, sheets Budget 2027 (4 rows), Notes (2 rows).")
    assert "Budget 2027!A2 = School fees | B2 = 250000 | C2 = 2027-01-15 | D2 = TRUE" in read   # its cells, dates as dates
    assert "documents can be added and read, not written" in b._genie_tool(
        pid, "write_file", {"path": "prices.xlsx", "content": "x"}, [])
    assert c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "menu.pdf", "content": "%PDF-1.4"}).status_code == 422
    fake = c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "menu.pdf", "content_b64": _b64(b"<html>hi</html>")})
    assert fake.status_code == 422 and "isn't a real PDF file" in fake.json()["detail"]
    big = c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "huge.pdf", "content_b64": _b64(
        MENU + b"0" * b.GENIE_MAX_DOCUMENT)})
    assert big.status_code == 422 and "documents can be up to" in big.json()["detail"]
    assert c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "menu.pdf", "content_b64": _b64(MENU)}).status_code == 200
    pdf = c.get(f"/genie/projects/{pid}/file", headers=h, params={"path": "menu.pdf"}).json()
    assert pdf["text"].startswith("[menu.pdf, 1 page -- a document: ask Genie to change it]\n")
    assert b._genie_tool(pid, "read_file", {"path": "menu.pdf"}, []).startswith(
        "1| [menu.pdf, 1 page -- a document: edit_document removes, keeps or turns its pages")
    assert "Jollof rice 2500 NGN" in pdf["text"]
    # names: a document keeps its ending, and only documents can take one
    c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "notes.md", "content": "# Notes"})
    for old, new, status in (("prices.xlsx", "prices.csv", 422), ("notes.md", "notes.pdf", 422),
                             ("prices.xlsx", "data/prices.xlsx", 200)):
        r = c.patch(f"/genie/projects/{pid}/file", headers=h, json={"path": old, "new_path": new})
        assert r.status_code == status, (old, new, r.text)
    # the preview hands a document over as a download; the runner gets text only; the ZIP has the exact bytes
    url = c.get(f"/genie/projects/{pid}", headers=h).json()["project"]["preview_url"].replace("http://testserver", "")
    shown = c.get(url + "menu.pdf")
    assert shown.content == MENU and shown.headers["content-type"] == "application/pdf"
    assert shown.headers["content-disposition"] == 'attachment; filename="menu.pdf"' and "sandbox" in shown.headers["content-security-policy"]
    assert set(c.get(f"/genie/projects/{pid}/all", headers=h).json()["files"]) == {"notes.md"}
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/genie/projects/{pid}/zip", headers=h).content))
    assert z.read("data/prices.xlsx") == book and z.read("menu.pdf") == MENU


def test_a_zip_brings_its_documents_and_says_what_it_skipped(genie_srv):
    b, c, h = genie_srv
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as up:
        up.writestr("site/index.html", "<a href=plan.pptx>Our plan</a>")
        up.writestr("site/plan.pptx", deck())
        up.writestr("site/old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00\xff" * 50)     # an old Word file
        up.writestr("site/broken.xlsx", b"this is not a workbook")
    pid = c.post("/genie/projects", headers=h, json={"name": "Plan"}).json()["project"]["id"]
    imp = c.post(f"/genie/projects/{pid}/import", headers=h, json={"zip_b64": _b64(buf.getvalue())}).json()
    assert sorted(imp["imported"]) == ["index.html", "plan.pptx"]
    assert "old.doc (not a text file, picture or document)" in imp["skipped"]
    assert any(s.startswith("broken.xlsx (broken.xlsx isn't a real XLSX file") for s in imp["skipped"]), imp["skipped"]
    read = b._genie_tool(pid, "read_file", {"path": "plan.pptx"}, [])
    assert "Slide 2:" in read and "S1¶1 Rainy season plan" in read and "S2¶2 Rice and water: 40,000 XOF" in read


def test_genie_reads_a_document_off_the_event_loop_when_asked(genie_srv, monkeypatch):
    b, c, h = genie_srv
    pid = c.post("/genie/projects", headers=h, json={"name": "Prices"}).json()["project"]["id"]
    c.put(f"/genie/projects/{pid}/file", headers=h, json={"path": "prices.xlsx", "content_b64": _b64(workbook(BUDGET))})
    b.GENIE_DOC_TEXT.clear()
    where = []
    real = b._genie_document_text

    def watched(content, path):
        try:
            asyncio.get_running_loop()
            where.append("event loop")
        except RuntimeError:
            where.append("thread")
        return real(content, path)
    monkeypatch.setattr(b, "_genie_document_text", watched)
    SCRIPT[:] = [{"content": "", "tool_calls": [call("read_file", path="prices.xlsx")]},
                 {"content": "", "tool_calls": [call("write_file", path="index.html", content="<p>School fees: 250,000</p>")]},
                 {"content": "I built a price page from prices.xlsx."}]
    r = c.post(f"/genie/projects/{pid}/ask", headers=h, json={"instruction": "Build a price page from prices.xlsx"}).json()
    assert r["reply"] == "I built a price page from prices.xlsx." and r["changes"] == [{"path": "index.html", "action": "created"}]
    assert where[0] == "thread"                                               # the slow first read: in a thread
    tool = [m for m in SEEN[1]["messages"] if m["role"] == "tool"][-1]["content"]
    assert "Budget 2027!A2 = School fees | B2 = 250000 | C2 = 2027-01-15 | D2 = TRUE" in tool
    assert "Documents (marked “document”" in SEEN[0]["messages"][0]["content"]
    assert "for a document" in [t for t in SEEN[0]["tools"] if t["function"]["name"] == "read_file"][0]["function"]["description"]


def test_agents_read_documents_uploaded_through_the_api(genie_srv, monkeypatch, capsys):
    b, c, h = genie_srv
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    k = {"Authorization": "Bearer " + b._create_api_key("ib@example.com", "test")["key"]}
    env = c.post("/v1/environments", headers=k, json={"name": "Menu"}).json()["id"]
    assert MENU.decode("ascii")                                               # a plain-ASCII PDF still goes up as a PDF
    r = c.put(f"/v1/environments/{env}/files/menu.pdf", headers=k, content=MENU)
    assert r.status_code == 200 and {"path": "menu.pdf", "size": len(MENU), "kind": "document"} in r.json()["files"]
    down = c.get(f"/v1/environments/{env}/files/menu.pdf", headers=k)
    assert down.content == MENU and down.headers["content-type"] == "application/pdf"
    bad = c.put(f"/v1/environments/{env}/files/fake.xlsx", headers=k, content=b"just words")
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_file"
    b.GENIE_DOC_TEXT.clear()
    SCRIPT[:] = [{"content": "", "tool_calls": [call("read_file", path="menu.pdf")]},
                 {"content": "Jollof rice is 2500 NGN."}]
    it = c.post("/v1/interactions", headers=k, json={"input": "How much is jollof rice?", "environment": env}).json()
    assert it["status"] == "completed" and it["output_text"] == "Jollof rice is 2500 NGN."
    assert "Jollof rice 2500 NGN" in json.dumps(SEEN[1]["messages"])                # the agent read the PDF's text
    schema = c.get("/v1/openapi.json").json()["components"]["schemas"]["Environment"]["properties"]["files"]["items"]
    assert schema["properties"]["kind"]["enum"] == ["picture", "document"]
    sys.path.insert(0, os.path.join(ROOT, "cli"))
    from gink_cli import main as m                                            # gink env files ENV
    monkeypatch.setattr(m, "_env_call", lambda key_, base, method, path, **kw: c.request(method, "/v1" + path, headers=k, **kw))
    assert m.env_command("k", "x", ["files", env]) == 0
    assert f"{len(MENU):>9}  menu.pdf  (document)" in capsys.readouterr().out


def test_the_genie_page_adds_and_shows_documents():
    page = open(os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "genie.html"), encoding="utf-8").read()
    assert "png|jpe?g|gif|webp|ico|pdf|docx|xlsx|xlsm|pptx|odt|ods|odp" in page and "function showDocument(j)" in page
    assert "if (j.document) return showDocument(j);" in page and '$("code").readOnly = true' in page
    assert 'if (e.key === "Tab" && !this.readOnly)' in page                 # Tab never changes a document's text
    assert "an old Office file: save it as ." in page
