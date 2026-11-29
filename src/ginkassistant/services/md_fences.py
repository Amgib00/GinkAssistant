"""
Fenced blocks in what the AI writes, read the way people meant them (0.1.166) -- and plain text without Markdown's
marks, for everything that isn't a formatted chat bubble (the voice, notifications, titles, the terminal).

No dependencies (Android and iOS use it too): the chat's renderer (markdown_render), the voice (voice_bridge), Gink's
server and the tests share it. The owner's recordings showed what went wrong before:

* A ```markdown block with a ```python example inside it ended at the example's closing ```, and everything after it
  -- "**Support & community**", a map's JSON -- became a grey code block full of ** and ```.
* An answer cut off in the middle of a block ("```html title=...", "```ask {...") had no closing ```, so it showed
  as raw text: the ``` and the code as paragraphs.

So: a block runs to its own closing fence -- blocks inside a Markdown, document or unlabelled block nest -- and a
block that never closes runs to the end of the answer (marked as cut off). JSON blocks the page turns into question
cards or maps (```ask, ```map, ```schedule) are mended when they were cut off (repair_json), so the card still shows.
"""
from __future__ import annotations

import json
import re
from typing import List, Tuple

# A fence's opening line: up to any indent (lists indent them), 3+ backticks or tildes, then the info string
# (language and, for artifacts, title="...").
_OPEN = re.compile(r"^([ \t]*)(`{3,}|~{3,})[ \t]*([^\n]*?)[ \t]*$")
_CLOSE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*$")
_LANG = re.compile(r"([\w+#.\-]*)(.*)$", re.S)
# Blocks whose content is itself Markdown: a ```python example inside one opens a block of its own (people -- and
# AIs -- write them that way, though strict CommonMark would end the outer block there).
NESTING = {"", "markdown", "md", "mdx", "text", "txt", "plaintext", "document", "readme", "rmd"}
WIDGET_LANGS = {"ask", "map", "schedule"}           # JSON the chat page turns into question cards, maps, task cards


class Fence(dict):
    """{"indent", "fence", "lang", "info", "code", "closed"}: one fenced block."""


def split_fences(text: str) -> List[Tuple[str, object]]:
    """The text in order: ("text", str) pieces and ("fence", Fence) blocks."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    parts: List[Tuple[str, object]] = []
    buf: List[str] = []
    i = 0
    while i < len(lines):
        m = _OPEN.match(lines[i])
        if not m or (m.group(2)[0] == "`" and "`" in m.group(3)):      # ``` with backticks after: inline code
            buf.append(lines[i])
            i += 1
            continue
        indent, fence, info = m.group(1), m.group(2), m.group(3)
        lm = _LANG.match(info)
        lang, rest = (lm.group(1), lm.group(2)) if lm else ("", info)
        nests = lang.lower() in NESTING
        depth, code, closed, j = 0, [], False, i + 1
        while j < len(lines):
            ln = lines[j]
            c = _CLOSE.match(ln)
            if c and c.group(1)[0] == fence[0] and len(c.group(1)) >= 3:
                if depth:
                    depth -= 1
                elif len(c.group(1)) >= len(fence):
                    closed = True
                    break
                code.append(ln)
                j += 1
                continue
            if nests:
                o = _OPEN.match(ln)
                if o and o.group(2)[0] == fence[0] and o.group(3).strip() and "`" not in o.group(3):
                    depth += 1                                       # ```python inside a ```markdown block
            code.append(ln)
            j += 1
        if buf:
            parts.append(("text", "\n".join(buf)))
            buf = []
        if indent:                                                   # a block indented in a list: its own indent off
            code = [ln[len(indent):] if ln.startswith(indent) else ln.lstrip(" \t") for ln in code]
        parts.append(("fence", Fence(indent=indent, fence=fence, lang=lang, info=rest.strip(), code="\n".join(code),
                                     closed=closed)))
        i = j + 1 if closed else j
    if buf:
        parts.append(("text", "\n".join(buf)))
    return parts


def open_fence_at(text: str) -> int:
    """Where the block the text ends inside starts (its opening line), or -1 -- so the voice can wait for it."""
    lines = (text or "").split("\n")
    offsets, pos = [], 0
    for ln in lines:
        offsets.append(pos)
        pos += len(ln) + 1
    i = 0
    while i < len(lines):
        m = _OPEN.match(lines[i])
        if not m or (m.group(2)[0] == "`" and "`" in m.group(3)):
            i += 1
            continue
        fence, lm = m.group(2), _LANG.match(m.group(3))
        nests = (lm.group(1) if lm else "").lower() in NESTING
        depth, j, closed = 0, i + 1, False
        while j < len(lines):
            c = _CLOSE.match(lines[j])
            if c and c.group(1)[0] == fence[0] and len(c.group(1)) >= 3:
                if depth:
                    depth -= 1
                elif len(c.group(1)) >= len(fence):
                    closed = True
                    break
            elif nests:
                o = _OPEN.match(lines[j])
                if o and o.group(2)[0] == fence[0] and o.group(3).strip() and "`" not in o.group(3):
                    depth += 1
            j += 1
        if not closed:
            return offsets[i]
        i = j + 1
    return -1


def code_said(text: str, said: str = "(code shown on screen)") -> str:
    """The text with each code block replaced by a few words (what the voice reads instead of code); question, map
    and task blocks dropped; a Markdown or document block's words kept."""
    out = []
    for kind, part in split_fences(text or ""):
        if kind == "text":
            out.append(str(part))
            continue
        lang = str(part["lang"]).lower()
        if lang in WIDGET_LANGS:
            continue
        out.append(str(part["code"]) if lang in ("markdown", "md", "document") else said + ".")
    return "\n".join(out)


def has_open_fence(text: str) -> bool:
    """The text ends inside a fenced block (an answer still arriving, or cut off)."""
    return any(kind == "fence" and not part["closed"] for kind, part in split_fences(text))


# ---------------------------------------------------------------- JSON that was cut off
def repair_json(text: str):
    """The value in a JSON text, mended when it was cut off ('{"questions": [{"q": "Add what?", "options": ["A", "B'
    -> the questions with the options that were complete); None when nothing usable is in it."""
    s = (text or "").strip()
    if not s:
        return None
    try:
        return json.loads(s)
    except ValueError:
        pass
    stack, in_str, esc, safe = [], False, False, []
    for i, ch in enumerate(s):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
                safe.append((i + 1, tuple(stack)))
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            if not stack:
                break
            stack.pop()
            safe.append((i + 1, tuple(stack)))
        elif ch.isalnum() or ch in ".-+":
            nxt = s[i + 1:i + 2]
            if not (nxt.isalnum() or nxt in ".-+"):                  # a number, true, false or null just ended
                safe.append((i + 1, tuple(stack)))
    for end, opened in reversed(safe[-400:]):
        head = s[:end].rstrip()
        while head.endswith(","):
            head = head[:-1].rstrip()
        if head.endswith(":"):
            continue                                                 # a key without its value
        closers = "".join("}" if c == "{" else "]" for c in reversed(opened))
        try:
            value = json.loads(head + closers)
        except ValueError:
            continue
        if value not in ({}, [], None):
            return value
    return None


# ---------------------------------------------------------------- plain text
_BOLD = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", re.S)
_ITALIC_STAR = re.compile(r"(?<![*\w])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![*\w])")
_ITALIC_UNDER = re.compile(r"(?<![_\w])_(?=\S)([^_\n]+?)(?<=\S)_(?![_\w])")
_LINK = re.compile(r"!?\[([^\]\n]*)\]\((?:[^()\s]|\([^()\s]*\))+\)")
_HEADING = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+(.*?)[ \t]*#*[ \t]*$", re.M)
_BULLET = re.compile(r"^([ \t]*)[-*+][ \t]+", re.M)
_QUOTE = re.compile(r"^[ \t]{0,3}>[ \t]?", re.M)
_RULE = re.compile(r"^[ \t]{0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*(?:\n|$)", re.M)
_TABLE_RULE = re.compile(r"^[ \t]*\|?[ \t]*:?-{2,}:?[ \t]*(?:\|[ \t]*:?-{2,}:?[ \t]*)*\|?[ \t]*(?:\n|$)", re.M)


def clean_inline(text: str) -> str:
    """Markdown's emphasis and link marks off one stretch of text: **bold** -> bold, [label](url) -> label, `x` -> x;
    a lone ** or ``` left over (an answer cut off mid-word) goes too."""
    t = _LINK.sub(lambda m: m.group(1), text or "")
    t = _BOLD.sub(lambda m: m.group(2), t)
    t = _ITALIC_STAR.sub(lambda m: m.group(1), t)
    t = _ITALIC_UNDER.sub(lambda m: m.group(1), t)
    t = re.sub(r"`{1,2}([^`\n]+)`{1,2}", r"\1", t)
    t = t.replace("**", "").replace("```", "").replace("~~", "")
    return t


def plain(markdown_text: str, code: str = "keep", limit: int = 0, bullet: str = "• ") -> str:
    """Text without Markdown marks, for anything that isn't a formatted bubble: a notification, a title, the voice.
    code="keep" keeps code's lines (indented), code="" leaves code out, any other text stands in for it (the voice:
    "(code shown on screen)"). Question, map and task blocks never show as JSON. bullet: what a list item starts with."""
    out: List[str] = []
    for kind, part in split_fences(markdown_text or ""):
        if kind == "fence":
            lang = str(part["lang"]).lower()
            if lang in WIDGET_LANGS:
                continue
            if lang in ("markdown", "md", "document"):
                out.append(plain(part["code"], code, bullet=bullet))
            elif code == "keep":
                out.append("\n".join("    " + ln for ln in str(part["code"]).split("\n")))
            elif code:
                out.append(code)
            continue
        t = _RULE.sub("", str(part))
        t = _TABLE_RULE.sub("", t)
        t = _HEADING.sub(lambda m: m.group(1), t)
        t = _QUOTE.sub("", t)
        t = _BULLET.sub(lambda m: m.group(1) + bullet, t)
        t = "\n".join(ln.strip().strip("|").replace(" | ", ", ").strip() if ln.lstrip().startswith("|") else ln
                      for ln in t.split("\n"))
        out.append(clean_inline(t))
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    if limit and len(text) > limit:
        text = text[:limit - 1].rstrip() + "…"
    return text


def one_line(markdown_text: str, limit: int = 120) -> str:
    """A title or a notification's line: plain, on one line."""
    t = " ".join(plain(markdown_text, code="", bullet="").split())
    return t if len(t) <= limit else t[:limit - 1].rstrip() + "…"
