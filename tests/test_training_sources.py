"""Licensed sources for Gink's own model (0.1.172): tools/gink_model/build_sources.py takes books, code with its full
commit history, consented conversation and workflow records, and archives' captions and transcripts -- only when a
written licence allows training -- keeping each record's metadata and relations; build_mix.py adds them to the mix
with their provenance. Nothing here touches the internet: downloads are replaced, repositories made on the spot."""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "tools", "gink_model"))
import build_mix  # noqa: E402
import build_sources as bs  # noqa: E402


@pytest.fixture
def where(tmp_path, monkeypatch):
    """A register of its own: the real licences, a temporary folder."""
    base = tmp_path / "sources"
    shutil.copytree(os.path.join(bs.SOURCES_DIR, "licenses"), base / "licenses")
    monkeypatch.setattr(bs, "SOURCES_DIR", str(base))
    return base


def test_the_register_and_its_written_licences():
    reg = bs.load_registry()
    ids = [s["id"] for s in reg["sources"]]
    assert ids == ["gutenberg-classics", "flask-history", "owner-documents", "owner-workflows", "media-archive"]
    for s in reg["sources"]:
        assert os.path.isfile(os.path.join(bs.SOURCES_DIR, s["license_file"])), s["id"]
        assert s["kind"] in bs.KINDS
    template = open(os.path.join(bs.SOURCES_DIR, "licenses", "OWNER-DATA-LICENSE.md"), encoding="utf-8").read()
    for must in ("train, fine-tune and evaluate", "Personal data", "Never another AI provider's output", "Signatures"):
        assert must in template
    readme = open(os.path.join(bs.SOURCES_DIR, "README.md"), encoding="utf-8").read()
    assert "rights gate" in readme and "provenance.jsonl" in readme
    ignore = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
    assert "tools/gink_model/sources/owner/" in ignore                       # your own data is never published


def test_the_rights_gate(where):
    base = {"id": "x", "kind": "folder", "license_file": "licenses/CC0-1.0.md"}
    assert bs.rights(dict(base, license="CC0-1.0"), str(where))[0]
    ok, why = bs.rights(dict(base, license="CC-BY-4.0"), str(where))
    assert ok and "credit required" in why
    assert "share-alike" in bs.rights(dict(base, license="CC-BY-SA-4.0"), str(where))[1]
    assert bs.rights(dict(base, license="CC-BY-NC-4.0"), str(where)) == (False, "non-commercial licence: Gink is a commercial product")
    assert bs.rights(dict(base, license="CC-BY-NC-4.0"), str(where), allow_nc=True)[0]
    for lic in ("CC-BY-ND-4.0", "All-Rights-Reserved", "", "GPL-3.0"):
        assert not bs.rights(dict(base, license=lic), str(where))[0], lic
    assert bs.rights(dict(base, license="CC0-1.0", license_file="licenses/missing.md"), str(where)) == \
        (False, "no written licence (license_file) for it")
    assert not bs.rights(dict(base, license="CC0-1.0", generated_by="Claude"), str(where))[0]
    custom = dict(base, license="custom", license_file="licenses/OWNER-DATA-LICENSE.md", allows={"train": True})
    assert bs.rights(custom, str(where)) == (False, "its custom licence isn't signed yet (signed_by, signed_on)")
    assert bs.rights(dict(custom, signed_by="Amina Yusuf, Lagos Press", signed_on="2026-11-30"), str(where))[0]
    assert not bs.rights(dict(custom, allows={"train": False}, signed_by="a", signed_on="b"), str(where))[0]
    chat = dict(base, kind="jsonl-chat", license="CC0-1.0")
    assert "opt-in" in bs.rights(chat, str(where))[1] and bs.rights(dict(chat, consent="opt-in"), str(where))[0]
    assert not bs.rights(dict(base, license="per-item"), str(where))[0]
    assert bs.rights(dict(base, kind="media-manifest", license="per-item"), str(where))[0]


BOOK = ("The Project Gutenberg eBook of A Tale\n\n*** START OF THE PROJECT GUTENBERG EBOOK A TALE ***\n\n" +
        "\n\n".join(f"Paragraph {i}. " + "Words of the old story. " * 30 for i in range(12)) +
        "\n\n*** END OF THE PROJECT GUTENBERG EBOOK A TALE ***\nLicence and trademark text.")


def test_public_domain_books_with_their_metadata(where, monkeypatch):
    def fetch(url, timeout=60):
        if url == "https://gutendex.com/books/408":
            return json.dumps({"id": 408, "title": "The Souls of Black Folk", "authors": [{"name": "Du Bois, W. E. B."}],
                               "subjects": ["African Americans"], "languages": ["en"], "copyright": False,
                               "formats": {"text/plain; charset=us-ascii": "https://www.gutenberg.org/ebooks/408.txt.utf-8"}}).encode()
        if url == "https://gutendex.com/books/999":
            return json.dumps({"id": 999, "title": "Still protected", "copyright": True, "formats": {}}).encode()
        if url.endswith("408.txt.utf-8"):
            return BOOK.encode()
        raise OSError("not here")
    monkeypatch.setattr(bs, "fetch", fetch)
    src = {"id": "pd", "name": "Books", "kind": "gutenberg", "ids": [408, 999, 5], "license": "Public-Domain-US",
           "license_file": "licenses/Public-Domain-US.md", "attribution": "Project Gutenberg texts, public domain in the USA."}
    docs, rows, notes = bs.build_gutenberg(src)
    assert len(docs) == 1 and "PROJECT GUTENBERG" not in docs[0]["text"] and docs[0]["text"].startswith("Paragraph 0.")
    m = docs[0]["meta"]
    assert m["title"] == "The Souls of Black Folk" and m["authors"] == ["Du Bois, W. E. B."] and m["license"] == "Public-Domain-US"
    assert m["relations"]["subjects"] == ["African Americans"] and m["url"] == "https://www.gutenberg.org/ebooks/408"
    assert rows and rows[0]["messages"][1]["content"].startswith("Continue this text:") and rows[0]["tools"] == []
    assert rows[0]["meta"]["part"] == 1 and all(build_mix.valid(r) for r in rows)
    assert notes == ["book 999: still under copyright -- left out", "book 5: its catalogue entry couldn't be read (OSError)"]


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=Ama Mensah", "-c", "user.email=ama@example.org", *args], cwd=repo, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
def test_code_with_its_whole_history(where):
    repo = where / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "LICENSE").write_text("MIT License\n\nPermission is hereby granted, free of charge, to any person obtaining a copy...")
    (repo / "app.py").write_text("def total(xs):\n    return sum(xs)\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "First version")
    (repo / "app.py").write_text("def total(xs):\n    \"\"\"The sum, 0 for nothing.\"\"\"\n    return sum(xs or [])\n")
    _git(repo, "commit", "-q", "-am", "Handle no numbers", "-m", "total(None) crashed.")
    src = {"id": "code", "name": "Tiny app", "kind": "git", "path": "repo", "license": "MIT", "license_file": "licenses/MIT.md",
           "url": "https://github.com/example/tiny", "max_commits": 10, "attribution": "Tiny app, MIT."}
    docs, rows, notes = bs.build_git(src)
    assert [r["meta"]["title"] for r in rows] == ["Handle no numbers", "First version"]
    newest = rows[0]
    assert len(newest["meta"]["relations"]["parents"]) == 1 and newest["meta"]["relations"]["files"] == ["app.py"]
    assert "Make this change: Handle no numbers\n\ntotal(None) crashed." in newest["messages"][1]["content"]
    assert "+    return sum(xs or [])" in newest["messages"][2]["content"] and newest["meta"]["authors"] == ["Ama Mensah"]
    assert newest["meta"]["url"].startswith("https://github.com/example/tiny/commit/")
    assert {d["meta"]["title"] for d in docs} == {"app.py"}
    # the repository's own licence must agree with the register; no licence: never
    assert bs.build_git(dict(src, license="Apache-2.0"))[2][0].startswith("its LICENSE file says MIT")
    (repo / "LICENSE").unlink()
    _git(repo, "commit", "-q", "-am", "Remove the licence")
    assert bs.build_git(src)[2] == ["no LICENSE file in the repository: left out (no licence means all rights reserved)"]


def test_records_media_and_the_whole_build(where):
    (where / "owner").mkdir()
    (where / "owner" / "docs").mkdir()
    (where / "owner" / "docs" / "manual.md").write_text("# Field manual\n\n" + "\n\n".join("Step %d: check the pump." % i * 40 for i in range(4)))
    good = {"messages": [{"role": "user", "content": "Reorder the clinic's gloves"}, {"role": "assistant", "content": "Done: 20 boxes."}],
            "consent": True, "meta": {"workflow": "stock", "date": "2026-10-01"}}
    lines = [good, dict(good, consent=False), dict(good, generated_by="claude-opus"), {"messages": [{"role": "user", "content": "x"}], "consent": True}]
    (where / "owner" / "work.jsonl").write_text("\n".join(json.dumps(x) for x in lines))
    media = [{"title": "Baobab at dawn", "creator": "Fatou Ndiaye", "license": "by", "caption": "A baobab tree at dawn near Thiès."},
             {"title": "Market song", "creator": "Kofi", "license": "cc0", "transcript": "[0:00] Fresh tomatoes!"},
             {"title": "Private clip", "creator": "X", "license": "by-nc", "caption": "No."},
             {"title": "Unknown", "caption": "No licence."}]
    (where / "owner" / "media.jsonl").write_text("\n".join(json.dumps(x) for x in media))
    signed = {"license": "custom", "license_file": "licenses/OWNER-DATA-LICENSE.md", "allows": {"train": True},
              "signed_by": "Amina Yusuf", "signed_on": "2026-11-30"}
    reg = {"sources": [
        dict({"id": "docs", "name": "Manuals", "kind": "folder", "enabled": True, "path": "owner/docs",
              "attribution": "Manuals, Lagos Water Board"}, **signed),
        dict({"id": "work", "name": "Workflows", "kind": "jsonl-chat", "enabled": True, "path": "owner/work.jsonl", "consent": "opt-in"},
             **signed),
        {"id": "media", "name": "Archive", "kind": "media-manifest", "enabled": True, "path": "owner/media.jsonl",
         "license": "per-item", "license_file": "licenses/CC-BY-4.0.md"},
        {"id": "nc", "name": "NC texts", "kind": "folder", "enabled": True, "path": "owner/docs", "license": "CC-BY-NC-4.0",
         "license_file": "licenses/CC-BY-4.0.md"},
        {"id": "off", "name": "Off", "kind": "folder", "enabled": False, "path": "owner/docs", "license": "CC0-1.0",
         "license_file": "licenses/CC0-1.0.md"}]}
    out = where / "out"
    got = bs.build(reg, str(out))
    by = {e["id"]: e for e in got["sources"]}
    assert by["docs"]["allowed"] and by["docs"]["documents"] == 1 and by["docs"]["rows"] >= 1
    assert by["work"]["rows"] == 1 and "1 records left out: no consent" in by["work"]["notes"]
    assert "1 records left out: another AI" in by["work"]["notes"] and "1 records left out: invalid" in by["work"]["notes"]
    assert by["media"]["documents"] == 2 and sorted(by["media"]["notes"]) == ["1 items left out: their licence is CC-BY-NC-4.0",
                                                                               "1 items left out: their licence is no licence"]
    assert not by["nc"]["allowed"] and by["off"]["why"] == "turned off in the register (\"enabled\": false)"
    docs = [json.loads(line) for line in open(out / "documents.jsonl", encoding="utf-8")]
    assert all(len(d["meta"]["sha256"]) == 64 for d in docs)
    baobab = [d for d in docs if d["meta"].get("title") == "Baobab at dawn"][0]
    assert baobab["meta"]["license"] == "CC-BY-4.0" and "by Fatou Ndiaye" in baobab["meta"]["attribution"]
    sheet = open(out / "DATASHEET.md", encoding="utf-8").read()
    assert "| Manuals (`docs`) | folder | custom | yes | 1 |" in sheet and "non-commercial licence" in sheet
    assert "written licence: `sources/licenses/OWNER-DATA-LICENSE.md`" in sheet
    credits = open(out / "ATTRIBUTION.md", encoding="utf-8").read()
    assert "“Baobab at dawn” by Fatou Ndiaye, CC-BY-4.0" in credits and "Manuals, Lagos Water Board" in credits
    # into the mix: no tools on these rows, their metadata in provenance.jsonl
    data = where / "data"
    data.mkdir()
    chat = [{"messages": [{"role": "user", "content": f"Set an alarm for {h}"}, {"role": "assistant", "content": "Set."}]} for h in range(6, 12)]
    (data / "train.jsonl").write_text("\n".join(json.dumps(x) for x in chat))
    (data / "eval.jsonl").write_text(json.dumps(chat[0]))
    (data / "tools.json").write_text(json.dumps([{"type": "function", "function": {"name": "set_alarm", "parameters": {}}}]))
    mix = where / "mix"
    build_mix.main(["--data", str(data), "--sources", str(out / "rows.jsonl"), "--sources-share", "0.5", "--out", str(mix)])
    rows = [json.loads(line) for line in open(mix / "train.jsonl", encoding="utf-8")]
    prov = [json.loads(line) for line in open(mix / "provenance.jsonl", encoding="utf-8")]
    passages = [r for r in rows if r["tools"] == []]                         # passages carry no tools
    assert passages and all("meta" not in r for r in rows) and len(prov) == len(passages) + 1   # + the workflow record
    assert {p["meta"]["source"] for p in prov} == {"docs", "work"} and all(len(p["row"]) == 64 for p in prov)
    assert all(r["tools"] for r in rows if r not in passages)                # chat and workflow rows keep Gink's tools


def test_the_check_command(capsys):
    assert bs.main(["--check"]) == 0
    out = capsys.readouterr().out
    assert "[IN ] gutenberg-classics" in out and "[OUT] owner-documents" in out and "isn't signed yet" in out
