"""Big files on Gink's chat page, in a real browser (0.1.175): a 60 MB archive dropped on the chat goes up in parts that
grow on a fast line, its chip says how much is up and how long is left, the same file carries its fingerprint (dropped
again it carries on), removing it while it goes up stops it and deletes what's up -- and a message that names a file
inside the archive gets that file read and sent with it. Set GINK_SHOTS=DIR to keep screenshots."""
import json
import os
import re
import sys
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("TOGA_BACKEND", "toga_dummy")
import pytest

from test_web_app_complete import WebApp, _browser            # Playwright's sync_playwright

OUT = os.environ.get("GINK_SHOTS", "")
UID = "upl_harbour00000001"
ROUTES = "def routes():\n    return ['Lagos Island', 'Ikorodu']\n"


class App175(WebApp):
    """The web app with uploads in parts, an archive's files and the chat simulated; parts can be held back (a slow line)."""

    def __init__(self, *a, hold=False, **k):
        self.puts, self.reads, self.chats, self.looks, self.deleted, self.starts = [], [], [], [], [], []
        self.hold, self.held, self.up = hold, [], {}
        super().__init__(*a, **k)

    def _put(self, route):
        req = route.request
        at = int(parse_qs(urlparse(req.url).query)["offset"][0])
        part = req.post_data_buffer or b""
        if at == self.up["received"]:
            self.up["received"] += len(part)
        route.fulfill(json={"id": UID, "received": self.up["received"], "complete": self.up["received"] >= self.up["size"]})

    def release(self, n=1):
        """The line answers the parts held back (n of them)."""
        for _ in range(min(n, len(self.held))):
            self._put(self.held.pop(0))

    def api(self, route):
        req = route.request
        path = urlparse(req.url.split("gink.test", 1)[1]).path
        binary = req.method == "PUT" and path.startswith("/uploads/")
        try:
            data = {} if binary else json.loads(req.post_data or "{}")
        except ValueError:
            data = {}
        if path == "/uploads" and req.method == "POST":
            self.starts.append(data)
            self.up = {"size": data["size"], "received": 0}
            return route.fulfill(json={"id": UID, "object": "upload", "received": 0, "size": data["size"],
                                       "chunk_size": 524288, "max_chunk": 8388608, "max_size": 2147483648})
        if binary:
            self.puts.append((int(parse_qs(urlparse(req.url).query)["offset"][0]), len(req.post_data_buffer or b"")))
            if self.hold:
                self.held.append(route)
                return None
            return self._put(route)
        if path == f"/uploads/{UID}" and req.method == "DELETE":
            self.deleted.append(UID)
            return route.fulfill(json={"id": UID, "deleted": True})
        if path == f"/uploads/{UID}/entries":
            self.looks.append(("entries", data))
            hit = [{"path": "harbour/src/routes.py", "size": 60}] if "routes.py" in data.get("mentioned", "") else []
            return route.fulfill(json={"object": "list", "format": "zip", "data": hit, "total": len(hit)})
        if path == f"/uploads/{UID}/entry":
            self.looks.append(("entry", data))
            return route.fulfill(json={"object": "entry", "name": "harbour.zip: " + data["path"], "path": data["path"],
                                       "kind": "text", "text": ROUTES, "note": ""})
        if path == "/attachments/read":
            self.reads.append(data)
            return route.fulfill(json={
                "name": "harbour.zip", "kind": "text", "note": "60.0 MB · 7 files", "upload_id": data.get("upload_id"),
                "text": "[harbour.zip: a ZIP archive, 60.0 MB, 7 files. Gink read the files that say most about it below.]\n"
                        "--- harbour/README.md ---\n# Harbour Tracker", "entries": ["harbour/README.md", "harbour/src/routes.py"],
                "entries_total": 7, "size": 62914560})
        if path == "/ai/openai/v1/chat/completions" and data.get("stream"):
            self.chats.append(data)
            return route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                 body='data: {"choices": [{"index": 0, "delta": {"content": "It lists two stops."}}]}\n\n'
                                      "data: [DONE]\n\n")
        return super().api(route)


DROP = """([name, mb]) => {
    const one = new Uint8Array(1024 * 1024); for (let i = 0; i < one.length; i += 997) one[i] = i % 251;
    const dt = new DataTransfer();
    dt.items.add(new File(Array(mb).fill(one), name, {type: 'application/zip', lastModified: 1764979200000}));
    document.body.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
}"""


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_a_big_archive_goes_up_with_its_progress_and_named_files_are_read(tmp_path):
    with _browser()() as p:
        app = App175(p, tmp_path, hold=True)
        pg = app.pg
        pg.evaluate(DROP, ["harbour.zip", 60])
        assert app.wait(lambda: len(app.held) == 1, 15000)
        start = app.starts[0]
        assert start["size"] == 60 * 1024 * 1024 and start["fingerprint"] == "harbour.zip|62914560|1764979200000"
        seen = ""
        for _ in range(80):                                       # a line that answers every 0.35 s
            if app.up["received"] >= app.up["size"]:
                break
            pg.wait_for_timeout(350)
            app.release()
            pg.wait_for_timeout(50)
            chip = pg.inner_text("#atts")
            if "left" in chip and not seen:
                seen = chip
                if OUT:
                    pg.screenshot(path=os.path.join(OUT, "gink-0.1.175-big-file-uploading.png"))
        assert re.search(r"\d+ of 60 MB \u00b7 (under a minute|\d+ min) left", seen), seen      # one line on the chip
        sizes = [n for at, n in app.puts]
        assert sizes[0] == 524288 and max(sizes) == 8 * 1024 * 1024 and sum(sizes) == 60 * 1024 * 1024   # grew, each once
        assert app.wait(lambda: len(app.reads) == 1, 15000) and app.reads[0]["upload_id"] == UID
        assert app.wait(lambda: "7 files" in pg.inner_text("#atts"))
        if OUT:
            pg.screenshot(path=os.path.join(OUT, "gink-0.1.175-big-archive-attached.png"))
        pg.evaluate("ginkEmit('send', 'What does routes.py return?')")
        assert app.wait(lambda: len(app.chats) == 1, 15000), app.looks
        assert app.looks == [("entries", {"mentioned": "What does routes.py return?", "limit": 3}),
                             ("entry", {"path": "harbour/src/routes.py"})]
        said = app.chats[0]["messages"][-1]["content"]
        assert '<attached_file name="harbour.zip" (60.0 MB · 7 files)>' in said
        assert '<attached_file name="harbour.zip: harbour/src/routes.py">' in said and "Lagos Island" in said
        assert app.wait(lambda: "two stops" in pg.locator("#feed .assistant-text").last.inner_text())
        # a later message naming no file: nothing more is looked up
        pg.evaluate("ginkEmit('send', 'Thanks, that helps')")
        assert app.wait(lambda: len(app.chats) == 2, 15000) and len(app.looks) == 2
        assert app.errors == []
        app.br.close()


@pytest.mark.skipif(_browser() is None, reason="needs Playwright with Chromium")
def test_removing_a_file_while_it_goes_up_stops_it_and_deletes_it(tmp_path):
    with _browser()() as p:
        app = App175(p, tmp_path, hold=True)
        pg = app.pg
        pg.evaluate(DROP, ["site-backup.zip", 20])
        assert app.wait(lambda: len(app.held) == 1, 15000)
        assert app.wait(lambda: "Uploading" in pg.inner_text("#atts"))
        pg.evaluate("ginkEmit('remove_attachment', 0)")
        assert app.wait(lambda: app.deleted == [UID])                 # what was up is deleted at once
        app.release()
        pg.wait_for_timeout(800)
        assert len(app.puts) == 1 and app.reads == []                 # no more parts, nothing read
        assert "site-backup.zip" not in pg.inner_text("#atts") and app.errors == []
        app.br.close()
