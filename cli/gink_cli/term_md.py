"""Answers in the terminal without Markdown's marks (0.1.166): **bold** in bold, # headings in bold, code blocks set apart
with their language instead of ``` lines, [links](...) as "label (address)" -- line by line, as the answer streams.

Only when the answer goes to a terminal: piped into a file (gink ask ... > notes.md) the Markdown stays as written.
GINK_RAW=1 keeps the Markdown in a terminal too.
"""
from __future__ import annotations

import os
import re

_OPEN = re.compile(r"^([ \t]*)(`{3,}|~{3,})[ \t]*([\w+#.\-]*)[^\n]*$")
_CLOSE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*$")
_HEADING = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+(.*?)[ \t]*#*[ \t]*$")
_BOLD = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
_LINK = re.compile(r"!?\[([^\]\n]*)\]\(([^)\s]+)\)")
_NEST = {"", "markdown", "md", "text", "txt", "document"}
WIDGETS = {"ask", "map", "schedule"}


def wanted(out) -> bool:
    """Format for this output? Only a terminal, and not with GINK_RAW=1."""
    try:
        return bool(out.isatty()) and os.environ.get("GINK_RAW", "") not in ("1", "true", "yes")
    except Exception:
        return False


class TermMarkdown:
    """feed(piece) -> what to print now (whole lines); finish() -> the rest."""

    def __init__(self, color: bool = True):
        self.color, self.buf, self.fence, self.depth, self.lang = color, "", "", 0, ""

    def _b(self, text: str) -> str:
        return f"\033[1m{text}\033[0m" if self.color else text

    def _dim(self, text: str) -> str:
        return f"\033[2m{text}\033[0m" if self.color else text

    def _inline(self, line: str) -> str:
        line = _LINK.sub(lambda m: m.group(1) + (f" ({m.group(2)})" if m.group(2) != m.group(1) else ""), line)
        line = _BOLD.sub(lambda m: self._b(m.group(2)), line)
        line = re.sub(r"`([^`\n]+)`", lambda m: m.group(1), line)
        return line.replace("**", "").replace("```", "")

    def _line(self, line: str) -> str:
        if self.fence:
            c = _CLOSE.match(line)
            if c and c.group(1)[0] == self.fence[0]:
                if self.depth:
                    self.depth -= 1
                else:
                    self.fence, self.lang = "", ""
                    return None                                      # the closing line: nothing to print
            elif self.lang in _NEST:
                o = _OPEN.match(line)
                if o and o.group(2)[0] == self.fence[0] and o.group(3):
                    self.depth += 1
            if self.lang in WIDGETS:
                return None                                          # a question card's or a map's JSON
            return "    " + self._dim(line) if self.lang not in ("markdown", "md", "document") else self._inline(line)
        o = _OPEN.match(line)
        if o:
            self.fence, self.lang, self.depth = o.group(2), o.group(3).lower(), 0
            if self.lang in WIDGETS or self.lang in ("markdown", "md", "document"):
                return None
            return self._dim("  " + (o.group(3) or "code") + ":")
        h = _HEADING.match(line)
        if h:
            return self._b(self._inline(h.group(1)))
        return self._inline(line)

    def feed(self, piece: str) -> str:
        self.buf += piece or ""
        if "\n" not in self.buf:
            return ""
        lines, self.buf = self.buf.split("\n")[:-1], self.buf.split("\n")[-1]
        shown = [x for x in (self._line(ln) for ln in lines) if x is not None]
        return "".join(x + "\n" for x in shown)

    def finish(self) -> str:
        rest, self.buf = self.buf, ""
        if not rest:
            return ""
        x = self._line(rest)
        return x if x is not None else ""
