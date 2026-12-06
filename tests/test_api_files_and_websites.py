"""Files and websites in the Developer API (0.1.165): POST /v1/files/read reads a file the way Gink's apps read
attachments (PDF, Word, Excel, PowerPoint, LibreOffice, text and code); /v1/websites makes, publishes, changes, lists,
shows and takes down the websites Gink hosts -- with the Python and JavaScript SDKs and the CLI on top. The AI that
writes websites is simulated."""
import base64
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cli"))
import httpx
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
PAGE = ("<!doctype html><html><head><title>Ama's Bakery, Accra</title></head><body><h1>Ama's Bakery</h1>"
        "<p>Open 7am to 7pm, Osu.</p><script src=\"https://evil.example/x.js\"></script>"
        "<input type=\"password\" name=\"p\"></body></html>")
ASKED = []


def _groq(request):
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": "openai/gpt-oss-120b"}]})
    body = json.loads(request.content)
    ASKED.append(body)
    said = PAGE.replace("Osu", "Osu, now with a green header") if "Change it:" in body["messages"][-1]["content"] else PAGE
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": f"```html\n{said}\n```"}}]})


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("GINK_DB_PATH", str(tmp_path / "g.db"))
    monkeypatch.setenv("GROQ_API_KEY", "g")
    real = httpx.AsyncClient

    class Mock(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(_groq)
            super().__init__(*a, **k)
    monkeypatch.setattr(httpx, "AsyncClient", Mock)
    from fastapi.testclient import TestClient
    from ginkassistant.services import backend_server as b
    b._groq_models.update(ids=set(), at=0.0)
    c = TestClient(b.app)
    b._upsert_user("kofi@example.org", "Kofi", None, "password")
    token = b._token_response("kofi@example.org", "Kofi")["token"]
    key = c.post("/account/api-keys", json={"name": "t"}, headers={"Authorization": f"Bearer {token}"}).json()["key"]
    ASKED.clear()
    yield b, c, {"Authorization": f"Bearer {key}"}, key
    b._groq_models.update(ids=set(), at=0.0)


def test_files_are_read_through_the_api_as_a_file_or_as_json(api):
    from test_office_files import deck, workbook, BUDGET
    b, c, h, _key = api
    r = c.post("/v1/files/read", headers=h, files={"file": ("plan.pptx", deck())})
    assert r.status_code == 200
    got = r.json()
    assert got["name"] == "plan.pptx" and got["slides"] == 2 and got["text"].startswith("[Slide 1]\nRainy season plan")
    assert got["characters"] == len(got["text"]) and got["note"] == "2 slides"
    r = c.post("/v1/files/read", headers=h, json={"name": "budget.xlsx",
                                                  "data": "data:application/octet-stream;base64," + base64.b64encode(workbook(BUDGET)).decode()})
    assert r.status_code == 200 and "School fees\t250000\t2027-01-15\tTRUE" in r.json()["text"]
    r = c.post("/v1/files/read", headers=h, json={"name": "notes.md", "base64": base64.b64encode("# Kumasi trip\nBring rain boots".encode()).decode()})
    assert r.json()["text"] == "# Kumasi trip\nBring rain boots" and r.json()["pages"] is None
    exe = c.post("/v1/files/read", headers=h, json={"name": "x.exe", "base64": "aGk="}).json()   # any file (0.1.173): described
    assert exe["kind"] == "text" and exe["text"].startswith("[x.exe: a Windows program, 2 B.")
    for body, status, code in (({"name": "x.md"}, 400, "invalid_file"), ({"name": "x.png", "base64": "aGk="}, 400, "unsupported_file"),
                               ({"name": "x.md", "base64": "%%%"}, 400, "invalid_file")):
        r = c.post("/v1/files/read", headers=h, json=body)
        assert (r.status_code, r.json()["error"]["code"]) == (status, code), body
    r = c.post("/v1/files/read", headers=h, files={"file": ("big.txt", b"a" * (20 * 1024 * 1024 + 1))})
    assert r.status_code == 413 and r.json()["error"]["code"] == "too_large"
    assert c.post("/v1/files/read", json={"name": "x.md", "base64": "aGk="}).status_code == 401


def test_websites_through_the_api(api):
    b, c, h, _key = api
    r = c.post("/v1/websites", headers=h, json={"prompt": "A one-page site for Ama's bakery in Osu, Accra, with hours"})
    assert r.status_code == 200
    site = r.json()
    assert site["title"] == "Ama's Bakery, Accra" and site["url"].endswith("/s/" + site["id"])
    assert ASKED and ASKED[-1]["messages"][-1]["content"].startswith("A one-page site for Ama's bakery")
    page = c.get(f"/s/{site['id']}").text
    assert "Open 7am to 7pm, Osu." in page and "evil.example" not in page and "password" not in page   # cleaned
    r = c.post(f"/v1/websites/{site['id']}/edit", headers=h, json={"instruction": "make the header green"})
    assert r.status_code == 200 and "green header" in c.get(f"/v1/websites/{site['id']}", headers=h).json()["html"]
    own = c.post("/v1/websites/publish", headers=h, json={"html": "<!doctype html><html><head></head><body><p>Hi</p></body></html>",
                                                          "title": "Kofi's notes"}).json()
    assert own["title"] == "Kofi's notes"
    listed = c.get("/v1/websites", headers=h).json()
    assert {s_["id"] for s_ in listed["sites"]} == {site["id"], own["id"]} and listed["limit"] == b.SITES_PER_ACCOUNT
    assert c.delete(f"/v1/websites/{own['id']}", headers=h).json() == {"ok": True}
    r = c.get(f"/v1/websites/{own['id']}", headers=h)
    assert r.status_code == 404 and r.json()["error"] == {"message": "That website wasn't found.", "type": "invalid_request_error",
                                                          "code": "not_found"}
    r = c.post("/v1/websites", headers=h, json={"prompt": "hi"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    assert c.get("/v1/websites").status_code == 401
    other = b._token_response("ama@example.org", "Ama")["token"]
    assert c.get(f"/sites/{site['id']}", headers={"Authorization": f"Bearer {other}"}).status_code == 404   # only yours


def test_python_sdk_reads_files_and_makes_websites(api, tmp_path):
    from test_office_files import workbook, BUDGET
    from gink import client as sdk
    b, c, h, key = api
    client = sdk.Client(api_key=key, base_url="http://testserver/v1", http=c)
    path = tmp_path / "budget.xlsx"
    path.write_bytes(workbook(BUDGET))
    assert "School fees\t250000" in client.read_file(str(path))
    assert client.files.read(b"Accra, Kumasi, Tamale", name="towns.txt").characters == 21
    site = client.websites.create("A page for Kofi's tailoring shop in Kumasi")
    assert site.url.endswith(site.id) and client.websites.get(site.id).html.startswith("<!doctype html>")
    assert client.websites.edit(site.id, "make the header green").id == site.id
    assert [s_.id for s_ in client.websites.list()] == [site.id]
    client.websites.delete(site.id)
    assert client.websites.list() == []
    with pytest.raises(sdk.GinkAPIError) as e:
        client.websites.get(site.id)
    assert e.value.status == 404


def test_cli_reads_files_and_makes_websites(api, tmp_path, monkeypatch, capsys):
    from test_office_files import deck
    from gink_cli import main as m
    b, c, h, key = api

    def call(key_, base, method, path, **kw):
        r = c.request(method, "/v1" + path, headers=h, **kw)
        if r.status_code != 200:
            raise m.GinkError(r.json()["error"]["message"])
        return r
    monkeypatch.setattr(m, "_env_call", call)
    sent = []
    monkeypatch.setattr(m, "stream_answer", lambda key_, base, messages, **kw: sent.append(messages) or "ok")
    plan = tmp_path / "plan.pptx"
    plan.write_bytes(deck())
    assert m.read_file_command(key, "x", str(plan)) == 0
    out = capsys.readouterr()
    assert out.out.startswith("[Slide 1]\nRainy season plan") and "(plan.pptx: 2 slides, 2 slides)" not in out.err
    assert "plan.pptx: 2 slides" in out.err
    assert m.read_file_command(key, "x", str(plan), "What's the first step?") == 0
    assert sent[-1][0]["content"].startswith('<attached_file name="plan.pptx" (2 slides)>\n[Slide 1]')
    assert sent[-1][0]["content"].endswith("</attached_file>\n\nWhat's the first step?")
    with pytest.raises(m.GinkError, match="there's no file"):
        m.read_file_command(key, "x", str(tmp_path / "missing.pdf"))
    assert m.site_command(key, "x", ["site", "A", "page", "for", "Kofi's", "shop"]) == 0
    made = capsys.readouterr().out.strip()
    assert made.startswith("Ama's Bakery, Accra: http://testserver/s/")
    site_id = made.rsplit("/", 1)[-1]
    page = tmp_path / "site.html"
    assert m.site_command(key, "x", ["site", "get", site_id, str(page)]) == 0 and "Ama's Bakery" in page.read_text()
    assert m.site_command(key, "x", ["sites"]) == 0 and site_id in capsys.readouterr().out
    assert m.site_command(key, "x", ["site", "publish", str(page), "My", "copy"]) == 0
    assert capsys.readouterr().out.startswith("Ama's Bakery, Accra: ")          # its own title wins over "My copy"
    assert m.site_command(key, "x", ["site", "rm", site_id]) == 0 and f"Took {site_id} down." in capsys.readouterr().out
    with pytest.raises(m.GinkError, match="gink site"):
        m.site_command(key, "x", ["site"])
    main = open(os.path.join(ROOT, "cli", "gink_cli", "main.py"), encoding="utf-8").read()
    assert 'gink read FILE ["question"]' in main and 'gink site "description"' in main


def test_js_sdk_reads_files_and_makes_websites():
    src = open(os.path.join(ROOT, "sdk", "js", "index.js"), encoding="utf-8").read()
    types_ = open(os.path.join(ROOT, "sdk", "js", "index.d.ts"), encoding="utf-8").read()
    assert "async readFile(file" in src and "export interface FileText" in types_ and "export interface Website" in types_
    if not shutil.which("node"):
        pytest.skip("node not installed")
    script = ("import { Gink } from " + json.dumps(os.path.join(ROOT, "sdk", "js", "index.js")) + ";\n"
              "const calls = [];\n"
              "const g = new Gink({ apiKey: 'gink_live_x', fetch: async (url, init) => { calls.push([init.method, url.split('/v1')[1],"
              " init.body instanceof FormData ? [...init.body.keys()].join(',') + ':' + init.body.get('file').name : init.body]);"
              " return new Response(JSON.stringify(url.endsWith('/websites') && init.method === 'GET' ? { sites: [{ id: 'a1' }] }"
              " : { id: 'a1', title: 'T', url: 'https://x/s/a1', text: 'hello' }), { status: 200,"
              " headers: { 'content-type': 'application/json' } }); } });\n"
              "const f = await g.readFile(new Uint8Array([104, 105]), { name: 'notes.txt' });\n"
              "await g.websites.create('A page for my shop');\n"
              "await g.websites.edit('a 1', 'greener');\n"
              "const list = await g.websites.list();\n"
              "await g.websites.delete('a1');\n"
              "console.log(JSON.stringify([f.text, list.length, calls]));")
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    text, count, calls = json.loads(r.stdout)
    assert text == "hello" and count == 1
    assert calls == [["POST", "/files/read", "file:notes.txt"], ["POST", "/websites", '{"prompt":"A page for my shop"}'],
                     ["POST", "/websites/a%201/edit", '{"instruction":"greener"}'], ["GET", "/websites", None],
                     ["DELETE", "/websites/a1", None]]
