"""
Licensed sources for Gink's own model (0.1.172): professional-domain data -- books and edited writing, code with
its full commit history, conversation and workflow records, image/audio/video archives (their captions and
transcripts) -- taken only when a written licence lets Gink train on it. Each record keeps its metadata and its
relations (a book's subjects, a commit's parents, a file's path), so every training row can be traced back.

    python tools/gink_model/build_sources.py --check                  # the rights gate, source by source (nothing fetched)
    python tools/gink_model/build_sources.py                          # every enabled source the gate lets in
    python tools/gink_model/build_sources.py --only gutenberg-classics --max-docs 20
    python tools/gink_model/build_mix.py --sources tools/gink_model/out/sources/rows.jsonl --sources-share 0.3

Writes tools/gink_model/out/sources/: documents.jsonl (text + meta, for continued pre-training), rows.jsonl (chat
rows for build_mix.py), DATASHEET.md (what each source gave, its licence, what was left out and why) and
ATTRIBUTION.md (the credits the licences ask for). The register and the licences: sources/REGISTRY.json and
sources/licenses/ (sources/README.md says how they work).
"""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES_DIR = os.path.join(HERE, "sources")
REGISTRY = os.path.join(SOURCES_DIR, "REGISTRY.json")
OUT = os.path.join(HERE, "out", "sources")
UA = "GinkAssistant-training-sources/1.0 (+https://amgib00.github.io/GinkAssistant/)"

# what Gink may train on (SPDX ids, and a few plain names)
TRAINABLE = {"CC0-1.0", "PDDL-1.0", "Public-Domain", "Public-Domain-US", "CC-BY-4.0", "CC-BY-3.0", "CC-BY-SA-4.0", "MIT",
             "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Unlicense", "Zlib", "PSF-2.0"}
NEEDS_CREDIT = {"CC-BY-4.0", "CC-BY-3.0", "CC-BY-SA-4.0", "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC",
                "Zlib", "PSF-2.0"}
SHARE_ALIKE = {"CC-BY-SA-4.0"}
NONCOMMERCIAL = {"CC-BY-NC-4.0", "CC-BY-NC-SA-4.0", "CC-BY-NC-3.0"}
# item licences as archives write them (Openverse: "by", "cc0"...) -> SPDX
ITEM_LICENSES = {"cc0": "CC0-1.0", "pdm": "Public-Domain", "public domain": "Public-Domain", "by": "CC-BY-4.0",
                 "cc-by": "CC-BY-4.0", "cc by": "CC-BY-4.0", "cc-by-4.0": "CC-BY-4.0", "by-sa": "CC-BY-SA-4.0",
                 "cc-by-sa-4.0": "CC-BY-SA-4.0", "by-nc": "CC-BY-NC-4.0", "by-nd": "CC-BY-ND-4.0", "by-nc-sa": "CC-BY-NC-SA-4.0",
                 "by-nc-nd": "CC-BY-NC-ND-4.0", "cc0-1.0": "CC0-1.0"}
KINDS = ("gutenberg", "git", "folder", "jsonl-chat", "media-manifest")
AI_TERMS = re.compile(r"\b(claude|anthropic)\b", re.I)      # Anthropic's terms forbid training other models on its output
PASSAGE = 1800                                             # characters in a passage
DIFF_MAX = 6000                                            # characters of one commit's diff
TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".html", ".htm", ".csv", ".json", ".xml", ".tex"}
DOC_EXT = {".pdf", ".docx", ".odt", ".pptx", ".xlsx", ".epub", ".rtf"}


# ---------------------------------------------------------------- the register and the rights gate
def load_registry(path: str = REGISTRY) -> dict:
    with open(path, encoding="utf-8") as f:
        reg = json.load(f)
    if not isinstance(reg.get("sources"), list):
        raise ValueError("REGISTRY.json needs a \"sources\" list")
    ids = [s.get("id") for s in reg["sources"]]
    if len(ids) != len(set(ids)) or not all(ids):
        raise ValueError("every source needs its own id")
    return reg


def item_license(name) -> str:
    n = str(name or "").strip()
    return ITEM_LICENSES.get(n.lower(), n)


def rights(src: dict, base: str = SOURCES_DIR, allow_nc: bool = False) -> tuple:
    """(may it be used?, why) -- the written licence decides, never a guess."""
    lic = str(src.get("license") or "")
    if src.get("kind") not in KINDS:
        return False, f"unknown kind {src.get('kind')!r} (one of {', '.join(KINDS)})"
    lf = src.get("license_file") or ""
    if not lf or not os.path.isfile(os.path.join(base, lf)):
        return False, "no written licence (license_file) for it"
    if AI_TERMS.search(str(src.get("generated_by") or "")):
        return False, "it's another AI's output whose terms forbid training other models on it"
    if src.get("kind") == "jsonl-chat" and src.get("consent") != "opt-in":
        return False, "conversation and workflow records need \"consent\": \"opt-in\" (people who agreed)"
    if lic == "per-item":
        if src.get("kind") != "media-manifest":
            return False, "only an archive's items can each carry their own licence"
        return True, "each item's own licence decides (CC0, public domain, CC BY)"
    if lic == "custom":
        allows = src.get("allows") or {}
        if not allows.get("train"):
            return False, "its custom licence doesn't allow training"
        if not (str(src.get("signed_by") or "").strip() and str(src.get("signed_on") or "").strip()):
            return False, "its custom licence isn't signed yet (signed_by, signed_on)"
        return True, f"custom licence signed by {src['signed_by']} on {src['signed_on']}"
    if lic in NONCOMMERCIAL:
        return (True, "non-commercial: a research build only, never shipped") if allow_nc else \
            (False, "non-commercial licence: Gink is a commercial product")
    if lic in TRAINABLE:
        return True, lic + (" (credit required)" if lic in NEEDS_CREDIT else "") + (
            " (share-alike: keep it in its own build if unsure)" if lic in SHARE_ALIKE else "")
    return False, f"its licence ({lic or 'none'}) doesn't allow training"


# ---------------------------------------------------------------- helpers
def fetch(url: str, timeout: float = 60) -> bytes:
    """One download (tests replace this)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:          # noqa: S310 -- https addresses from the register
        return r.read(50_000_000)


def passages(text: str, size: int = PASSAGE) -> list:
    """Text in passages of about `size` characters, cut between paragraphs."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", str(text or "")) if p.strip()]
    out, cur = [], ""
    for p in paras:
        p = " ".join(p.split())
        while len(p) > size * 1.5:                                  # a giant paragraph: cut at a sentence
            cut = p.rfind(". ", 0, size)
            cut = cut + 1 if cut > size // 3 else size
            out.append((cur + " " + p[:cut]).strip() if cur else p[:cut].strip())
            cur, p = "", p[cut:].strip()
        if cur and len(cur) + len(p) + 2 > size:
            out.append(cur)
            cur = p
        else:
            cur = (cur + "\n\n" + p) if cur else p
    if cur:
        out.append(cur)
    return out


def strip_gutenberg(text: str) -> str:
    """The book without Project Gutenberg's header and footer (its name is a trademark)."""
    t = text.replace("\r\n", "\n")
    start = re.search(r"\*\*\*\s*START OF (THE|THIS) PROJECT GUTENBERG[^\n]*\*\*\*", t, re.I)
    end = re.search(r"\*\*\*\s*END OF (THE|THIS) PROJECT GUTENBERG[^\n]*\*\*\*", t, re.I)
    return t[start.end() if start else 0:end.start() if end else len(t)].strip()


def _meta(src: dict, **kw) -> dict:
    m = {"source": src["id"], "source_name": src.get("name", ""), "kind": src["kind"], "license": src.get("license", ""),
         "license_file": src.get("license_file", ""), "attribution": src.get("attribution", ""),
         "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    m.update({k: v for k, v in kw.items() if v not in (None, "", [], {})})
    return m


def continuation_rows(doc_text: str, meta: dict, header: str) -> list:
    """Chat rows from a document: one passage, then the next -- the model learns the writing itself."""
    ps = passages(doc_text)
    rows = []
    for i in range(len(ps) - 1):
        rows.append({"messages": [{"role": "system", "content": header},
                                  {"role": "user", "content": "Continue this text:\n\n" + ps[i]},
                                  {"role": "assistant", "content": ps[i + 1]}],
                     "tools": [], "meta": dict(meta, part=i + 1, parts=len(ps))})
    return rows


# ---------------------------------------------------------------- the kinds of source
def build_gutenberg(src: dict, max_docs: int = 0) -> tuple:
    docs, rows, notes = [], [], []
    for book_id in (src.get("ids") or [])[:max_docs or None]:
        try:
            info = json.loads(fetch(f"https://gutendex.com/books/{int(book_id)}").decode("utf-8"))
        except Exception as exc:
            notes.append(f"book {book_id}: its catalogue entry couldn't be read ({type(exc).__name__})")
            continue
        if info.get("copyright"):
            notes.append(f"book {book_id}: still under copyright -- left out")
            continue
        fm = info.get("formats") or {}
        url = next((u for k, u in fm.items() if k.startswith("text/plain") and not u.endswith(".zip")), "")
        if not url:
            notes.append(f"book {book_id}: no plain-text edition")
            continue
        try:
            text = strip_gutenberg(fetch(url).decode("utf-8", "replace"))
        except Exception as exc:
            notes.append(f"book {book_id}: couldn't be downloaded ({type(exc).__name__})")
            continue
        authors = [a.get("name") for a in info.get("authors") or [] if a.get("name")]
        meta = _meta(src, title=info.get("title"), authors=authors, url=f"https://www.gutenberg.org/ebooks/{book_id}",
                     ids={"gutenberg": str(book_id)},
                     relations={"subjects": (info.get("subjects") or [])[:8], "languages": info.get("languages") or [],
                                "bookshelves": (info.get("bookshelves") or [])[:5]})
        docs.append({"text": text, "meta": meta})
        rows += continuation_rows(text, meta, f"A passage from “{info.get('title')}” by {', '.join(authors) or 'unknown'} "
                                              f"(public domain, Project Gutenberg #{book_id}).")
    return docs, rows, notes


def _git(args: list, cwd: str, timeout: int = 300) -> str:
    p = subprocess.run(["git"] + args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or b"").decode("utf-8", "replace").strip()[:300] or "git failed")
    return p.stdout.decode("utf-8", "replace")


LICENSE_HINTS = (("MIT", r"Permission is hereby granted, free of charge"), ("Apache-2.0", r"Apache License,?\s+Version 2\.0"),
                 ("BSD-3-Clause", r"Neither the name of"), ("BSD-2-Clause", r"Redistributions in binary form must reproduce"),
                 ("ISC", r"Permission to use, copy, modify, and/or distribute this software for any purpose"),
                 ("Unlicense", r"This is free and unencumbered software released into the public domain"))


def detect_license(repo: str) -> str:
    """The licence a repository's own LICENSE file says (to check the register), or ""."""
    for name in ("LICENSE", "LICENSE.txt", "LICENSE.md", "LICENSE.rst", "COPYING", "LICENCE"):
        p = os.path.join(repo, name)
        if os.path.isfile(p):
            text = open(p, encoding="utf-8", errors="replace").read()
            for spdx, pat in LICENSE_HINTS:
                if re.search(pat, text, re.I):
                    return "BSD-2-Clause" if spdx == "BSD-3-Clause" and not re.search(r"Neither the name", text) else spdx
            return "other"
    return ""


def build_git(src: dict, max_docs: int = 0, workdir: str = "") -> tuple:
    """A repository and its history: each commit (its message, author, date and parents) with its diff -- how the code
    was really changed -- as chat rows; the newest version of each text file as a document."""
    notes = []
    tmp = workdir or tempfile.mkdtemp(prefix="gink-src-")
    repo = src.get("path") and os.path.join(SOURCES_DIR, src["path"])
    if not repo or not os.path.isdir(repo):
        repo = os.path.join(tmp, "repo")
        if not os.path.isdir(repo):
            _git(["clone", "--quiet", "--no-tags", str(src["url"]), repo], tmp, timeout=900)
    found = detect_license(repo)
    if found and found != "other" and found != src.get("license"):
        return [], [], [f"its LICENSE file says {found}, the register says {src.get('license')}: left out until they agree"]
    if not found:
        return [], [], ["no LICENSE file in the repository: left out (no licence means all rights reserved)"]
    name = src.get("name") or src["id"]
    n = int(src.get("max_commits") or 300)
    log = _git(["log", "--no-merges", f"-n{n}", "--format=%H%x1f%P%x1f%an%x1f%aI%x1f%s%x1f%b%x1e"], repo)
    rows, docs = [], []
    for rec in [r for r in log.split("\x1e") if r.strip()]:
        sha, parents, author, date, subject, body = (rec.strip("\n").split("\x1f") + [""] * 6)[:6]
        try:
            diff = _git(["show", "--format=", "--patch", "--no-color", "--stat", sha], repo)
        except RuntimeError as exc:
            notes.append(f"commit {sha[:10]}: {exc}")
            continue
        if not diff.strip() or "\x00" in diff:
            continue
        files = re.findall(r"^diff --git a/(\S+) b/", diff, re.M)
        meta = _meta(src, title=subject, authors=[author], date=date[:10], url=(str(src.get("url") or "").rstrip("/") +
                     f"/commit/{sha}") if src.get("url") else "", ids={"sha": sha},
                     relations={"parents": parents.split(), "files": files[:30], "repository": name})
        shown = diff if len(diff) <= DIFF_MAX else diff[:DIFF_MAX] + "\n[... the rest of the diff is left out]"
        rows.append({"messages": [
            {"role": "system", "content": f"Repository: {name} ({src.get('license')}). You change real code the way its "
                                          "maintainers did, in small, reviewed steps."},
            {"role": "user", "content": f"Commit {sha[:10]} (after {', '.join(p[:10] for p in parents.split()) or 'the first commit'}), "
                                        f"{date[:10]}. Make this change: {subject}" + (f"\n\n{body.strip()}" if body.strip() else "") +
                                        (f"\n\nFiles: {', '.join(files[:20])}" if files else "")},
            {"role": "assistant", "content": shown}], "tools": [], "meta": meta})
        if max_docs and len(rows) >= max_docs:
            break
    for path in _git(["ls-files"], repo).splitlines():
        if os.path.splitext(path)[1].lower() not in TEXT_EXT | {".py", ".js", ".ts", ".go", ".rs", ".java", ".c", ".h", ".rb"}:
            continue
        full = os.path.join(repo, path)
        if os.path.getsize(full) > 200_000:
            continue
        text = open(full, encoding="utf-8", errors="replace").read()
        if "\x00" in text or not text.strip():
            continue
        docs.append({"text": text, "meta": _meta(src, title=path, url=(str(src.get("url") or "").rstrip("/") + "/blob/HEAD/" + path)
                                                 if src.get("url") else "", relations={"repository": name, "path": path})})
        if max_docs and len(docs) >= max_docs:
            break
    return docs, rows, notes


def _read_document(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in TEXT_EXT:
        return open(path, encoding="utf-8", errors="replace").read()
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))
    from ginkassistant.services.attachments import load_bytes        # Gink's own readers: PDF, Word, Excel...
    with open(path, "rb") as f:
        return load_bytes(f.read(), os.path.basename(path)).text


def build_folder(src: dict, max_docs: int = 0) -> tuple:
    """Your own documents (books, articles, reports, manuals), each with its file's details."""
    root = os.path.join(SOURCES_DIR, str(src.get("path") or ""))
    if not os.path.isdir(root):
        return [], [], [f"{src.get('path')} isn't there yet"]
    docs, rows, notes = [], [], []
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            p = os.path.join(dirpath, name)
            if os.path.splitext(name)[1].lower() not in TEXT_EXT | DOC_EXT:
                continue
            try:
                text = _read_document(p)
            except Exception as exc:
                notes.append(f"{name}: couldn't be read ({type(exc).__name__})")
                continue
            if not text.strip():
                continue
            rel = os.path.relpath(p, root)
            meta = _meta(src, title=os.path.splitext(name)[0], date=time.strftime("%Y-%m-%d", time.gmtime(os.path.getmtime(p))),
                         relations={"path": rel, "folder": os.path.dirname(rel)})
            docs.append({"text": text, "meta": meta})
            rows += continuation_rows(text, meta, f"A passage from “{meta['title']}” ({src.get('name')}).")
            if max_docs and len(docs) >= max_docs:
                return docs, rows, notes
    return docs, rows, notes


def build_chat_records(src: dict, max_docs: int = 0) -> tuple:
    """Conversation and workflow records in chat format: only those whose people opted in, never another AI's output."""
    sys.path.insert(0, HERE)
    from build_mix import valid
    path = os.path.join(SOURCES_DIR, str(src.get("path") or ""))
    if not os.path.isfile(path):
        return [], [], [f"{src.get('path')} isn't there yet"]
    rows, notes, left = [], [], {"no consent": 0, "invalid": 0, "another AI": 0}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                left["invalid"] += 1
                continue
            if rec.get("consent") is not True:
                left["no consent"] += 1
                continue
            if AI_TERMS.search(str(rec.get("generated_by") or "")):
                left["another AI"] += 1
                continue
            if not valid(rec):
                left["invalid"] += 1
                continue
            meta = _meta(src, **{k: v for k, v in (rec.get("meta") or {}).items() if k in ("title", "date", "workflow", "domain",
                                                                                           "relations", "ids")})
            rows.append({"messages": rec["messages"], **({"tools": rec["tools"]} if "tools" in rec else {}), "meta": meta})
            if max_docs and len(rows) >= max_docs:
                break
    notes += [f"{n} records left out: {why}" for why, n in left.items() if n]
    return [], rows, notes


def build_media(src: dict, max_docs: int = 0) -> tuple:
    """An archive's captions and transcripts, each item under its own licence (CC0, public domain, CC BY only)."""
    path = os.path.join(SOURCES_DIR, str(src.get("path") or ""))
    if not os.path.isfile(path):
        return [], [], [f"{src.get('path')} isn't there yet"]
    items = []
    if path.endswith(".csv"):
        with open(path, encoding="utf-8", newline="") as f:
            items = list(csv.DictReader(f))
    else:
        with open(path, encoding="utf-8") as f:
            items = [json.loads(line) for line in f if line.strip()]
    docs, left = [], {}
    for it in items:
        lic = item_license(it.get("license"))
        if lic not in TRAINABLE:
            left[lic or "no licence"] = left.get(lic or "no licence", 0) + 1
            continue
        text = "\n\n".join(x for x in (str(it.get("caption") or "").strip(), str(it.get("transcript") or "").strip()) if x)
        if not text:
            continue
        docs.append({"text": text, "meta": _meta(src, title=it.get("title"), authors=[it.get("creator")] if it.get("creator") else [],
                                                 url=it.get("url") or it.get("file") or "", license=lic,
                                                 attribution=it.get("attribution") or (f"“{it.get('title')}” by {it.get('creator')}, {lic}"
                                                                                       if lic in NEEDS_CREDIT else ""),
                                                 relations={"media": it.get("kind") or it.get("type") or "",
                                                            "collection": it.get("collection") or ""})})
        if max_docs and len(docs) >= max_docs:
            break
    notes = [f"{n} items left out: their licence is {lic}" for lic, n in left.items()]
    return docs, [], notes


BUILDERS = {"gutenberg": build_gutenberg, "git": build_git, "folder": build_folder, "jsonl-chat": build_chat_records,
            "media-manifest": build_media}


# ---------------------------------------------------------------- all together
def build(registry: dict, out: str = OUT, only: list = None, max_docs: int = 0, allow_nc: bool = False,
          include_disabled: bool = False) -> dict:
    os.makedirs(out, exist_ok=True)
    report, all_docs, all_rows, seen = [], [], [], set()
    for src in registry["sources"]:
        if only and src["id"] not in only:
            continue
        ok, why = rights(src, SOURCES_DIR, allow_nc)
        entry = {"id": src["id"], "name": src.get("name", ""), "kind": src.get("kind"), "license": src.get("license"),
                 "license_file": src.get("license_file", ""), "allowed": ok, "why": why, "documents": 0, "rows": 0, "notes": []}
        if not src.get("enabled") and not include_disabled and not only:
            entry.update(allowed=False, why="turned off in the register (\"enabled\": false)")
        elif ok:
            try:
                docs, rows, notes = BUILDERS[src["kind"]](src, max_docs)
            except Exception as exc:
                docs, rows, notes = [], [], [f"it couldn't be built ({type(exc).__name__}: {str(exc)[:200]})"]
            for d in docs:
                d["meta"]["sha256"] = hashlib.sha256(d["text"].encode("utf-8")).hexdigest()
            fresh = []
            for r in rows:
                key = hashlib.sha256(json.dumps(r["messages"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                if key not in seen:
                    seen.add(key)
                    fresh.append(r)
            all_docs += docs
            all_rows += fresh
            entry.update(documents=len(docs), rows=len(fresh), notes=notes)
        report.append(entry)
    with open(os.path.join(out, "documents.jsonl"), "w", encoding="utf-8") as f:
        for d in all_docs:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    with open(os.path.join(out, "rows.jsonl"), "w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_datasheet(report, out)
    write_attribution(all_docs + all_rows, out)
    return {"sources": report, "documents": len(all_docs), "rows": len(all_rows), "out": out}


def write_datasheet(report: list, out: str):
    lines = ["# Datasheet: licensed sources", "", f"Built {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} by "
             "tools/gink_model/build_sources.py from sources/REGISTRY.json.", "",
             "| Source | Kind | Licence | Used | Documents | Chat rows |", "|---|---|---|---|---:|---:|"]
    for e in report:
        lines.append(f"| {e['name'] or e['id']} (`{e['id']}`) | {e['kind']} | {e['license']} | "
                     f"{'yes' if e['allowed'] else 'no'} | {e['documents']} | {e['rows']} |")
    lines += ["", "## Why each source is in or out", ""]
    for e in report:
        lines.append(f"- **{e['id']}**: {e['why']}" + (f" -- written licence: `sources/{e['license_file']}`" if e["license_file"] else ""))
        lines += [f"  - {n}" for n in e["notes"]]
    lines += ["", "Every record keeps its metadata in `meta`: source, title, authors, date, URL, licence and relations "
              "(a book's subjects, a commit's parents, a file's path). build_mix.py writes it to provenance.jsonl.", ""]
    with open(os.path.join(out, "DATASHEET.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def write_attribution(records: list, out: str):
    credits = {}
    for r in records:
        m = r.get("meta") or {}
        lic = m.get("license") or ""
        line = m.get("attribution") or ""
        if line and (lic in NEEDS_CREDIT or lic in ("custom", "Public-Domain-US")):
            credits.setdefault(line, lic)
    lines = ["# Attribution", "", "The licences of the sources Gink's model learned from ask for these credits.", ""]
    lines += [f"- {c} ({lic})" for c, lic in sorted(credits.items())] or ["- (none needed)"]
    with open(os.path.join(out, "ATTRIBUTION.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", default=REGISTRY)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--only", action="append", default=[], help="build only this source (its id); repeat for more")
    ap.add_argument("--max-docs", type=int, default=0, help="at most this many documents (or commits) per source")
    ap.add_argument("--allow-noncommercial", action="store_true", help="research builds only: never ship the result")
    ap.add_argument("--check", action="store_true", help="the rights gate for each source; nothing is fetched")
    a = ap.parse_args(argv)
    reg = load_registry(a.registry)
    if a.check:
        for src in reg["sources"]:
            ok, why = rights(src, SOURCES_DIR, a.allow_noncommercial)
            state = "IN " if ok and src.get("enabled") else "off" if ok else "OUT"
            print(f"[{state}] {src['id']:<22} {src.get('license', ''):<18} {why}")
        return 0
    got = build(reg, a.out, a.only or None, a.max_docs, a.allow_noncommercial)
    for e in got["sources"]:
        print(f"{'+' if e['allowed'] else '-'} {e['id']:<22} {e['documents']:>6} documents {e['rows']:>7} rows  {e['why']}")
        for n in e["notes"][:5]:
            print(f"      {n}")
    print(f"\n{got['documents']} documents and {got['rows']} chat rows -> {got['out']} (DATASHEET.md, ATTRIBUTION.md)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
