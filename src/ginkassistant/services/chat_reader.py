"""
Reading a long chat whole (0.1.170).

Before, Gink's apps and web app sent the AI only a chat's last 24 messages, and when even those didn't fit what the
model takes, the oldest turns were left out -- so in a long chat Gink lost what was said at the start (a budget, a
name, the requirement in the first message), or said "This chat has grown too long for Gink's AI to read in one go".

Now the whole chat goes along (up to WHOLE_CHAT messages) and, when it doesn't all fit, its older part is FOLDED into
one message instead of being left out (context_fit.fit). Every earlier message is still there:

* word for word: the person's own messages (their requests and requirements -- names, numbers, dates), and the
  messages, or the parts of long ones, that matter most for the newest message: its words, numbers and names, a
  phrase in quotes, "at the start", "message 12";
* the rest by how each one starts ("#14 Gink: Here's the plan for your 5 days ..."), and in a very long chat,
  stretches of it by what they were about ("#40-#88: 24 messages, shortened to fit -- about: hotel, metro, museums").

The newest turns follow in full, as before, and the newest version of each artifact stays whole while the model can
take it. The AI is told what it sees, and never to guess a detail that isn't shown.

Files attached in a chat stay with the chat on the device (FILES_HEAD): later messages get the parts of them that
matter, the way a project's files do (projects.files_note).

Pure Python, no other module: the server image copies it as it is, next to context_fit.py.
"""
from __future__ import annotations

import math
import re
from typing import List, Optional, Sequence, Tuple

WHOLE_CHAT = 2000              # messages of a chat its request carries: all of them (a chat longer than this is rare)
FOLD_HEAD = "Earlier in this chat"
FILES_HEAD = "Files in this chat"   # attached files kept with the chat (context_fit may shorten this message)
LINE_CHARS = (150, 96, 60)     # how much of a message's start the fold shows, longer first while it fits
FULL_MAX = 1800                # a longer message shows its parts that matter (and its start), not all of it
PART_CHARS = 700               # the parts a long message is cut into to find the ones that matter
PARTS_MAX = 2600               # at most this much of one long message
TOOL_RESULT_CHARS = 240        # what a tool said, in the fold
INDEX_SHARE = 0.4              # the list of every message takes at most this much of a fold; the rest: their words

_WORD = re.compile(r"[^\W\d_][^\W_]{2,}")
_NUM = re.compile(r"\d+(?:[.,:/'-]\d+)*")
_QUOTED = re.compile(r"[\"“”«»„]([^\"“”«»„\n]{3,80})[\"“”«»„]")
_MSG_REF = re.compile(r"(?:#|\b(?:message|msg|messages|n°|no\.?|numéro|mensaje|mensagem|nachricht)\s*#?)\s*(\d{1,4})\b", re.I)
_START_REF = re.compile(
    r"\b(first|start|started|beginning|began|originally|original|initial|earliest|at first|the top|"
    r"premier|premi[eè]re|d[ée]but|au d[ée]part|primer[oa]?|principio|inicio|in[ií]cio|come[cç]o|anfang|zuerst)\b", re.I)

STOP = frozenset((
    # English
    "the and for are but not you all any can had her was one our out has him his how its may new now old see two way "
    "who did get let put say she too use that this with have from they will what when your just like into than then "
    "them been were here only very also some more such each make made much many most over want need does done back "
    "about after again could would should there their which while where these those other still thing things please "
    "thanks thank yes okay sure really well know think give take tell said says something anything everything "
    "because before being both down even every first from going good great into keep last long look might must "
    "never next same show since sure them they this through under until upon used using want went what whom why "
    # French, Spanish, Portuguese, German (the most common short words)
    "les des une est pour avec dans sur pas qui que mais plus par son ses aux ont été être fait cette elle nous vous "
    "ils sont comme tout bien aussi très leur leurs donc alors ainsi "
    "los las del una por con para como más pero sus este esta esto ese eso hay muy también todo todos cuando donde "
    "uma com não para mais como dos das isso esta este você vocês quando onde também muito "
    "und der die das ist nicht mit sich auf für eine ein dem den des von zu wie auch noch nach wenn oder aber").split())


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for p in content:
            if isinstance(p, dict) and p.get("type") == "text":
                out.append(str(p.get("text") or ""))
            elif isinstance(p, dict) and p.get("type") in ("image_url", "input_image"):
                out.append("[a picture]")
        return " ".join(out)
    return "" if content is None else str(content)


def terms(text) -> dict:
    """The words (3 letters or more, not the commonest) and numbers in a text -> how often each comes."""
    low = str(text or "").lower()
    out = {}
    for w in _WORD.findall(low):
        if w not in STOP:
            out[w] = out.get(w, 0) + 1
    for n in _NUM.findall(low):
        n = n.strip(".,:/'-")
        if n:
            out[n] = out.get(n, 0) + 1
    return out


def _is_num(t: str) -> bool:
    return t[:1].isdigit()


def _one_line(text: str) -> str:
    return " ".join(str(text or "").split())


def chunks(text: str, size: int = PART_CHARS) -> List[str]:
    """A text in parts of about `size` characters, cut at line ends (a longer line where it must be)."""
    out, cur = [], ""
    for line in str(text or "").split("\n"):
        while len(line) > size:
            cut = line.rfind(" ", size // 2, size)
            cut = cut if cut > 0 else size
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:cut])
            line = line[cut:].lstrip()
        if cur and len(cur) + 1 + len(line) > size:
            out.append(cur)
            cur = line
        else:
            cur = line if not cur else cur + "\n" + line
    if cur:
        out.append(cur)
    return [c for c in out if c.strip()]


class _Query:
    """The newest message, as what the fold looks for."""

    def __init__(self, question: str):
        q = str(question or "")
        self.terms = terms(q)
        self.phrases = [p.strip().lower() for p in _QUOTED.findall(q) if len(p.strip()) >= 3]
        self.refs = {int(n) for n in _MSG_REF.findall(q)}
        self.start = bool(_START_REF.search(q))

    def match(self, found: dict, idf: dict) -> float:
        score = 0.0
        for t in self.terms:
            tf = found.get(t, 0)
            if tf:
                score += min(tf, 3) * idf.get(t, 1.0) * (2.0 if _is_num(t) else 1.0)
        return score


def passages(text: str, question: str = "", chars: int = PARTS_MAX, keep_start: bool = True,
             keep_end: int = 0) -> str:
    """The parts of a long text that matter most for the question, in their order, "[...]" where some are left out
    (its start first when keep_start; its last `keep_end` characters always). The whole text when it fits."""
    text = str(text or "")
    if len(text) <= chars:
        return text
    tail = ""
    if keep_end > 0:
        keep_end = min(keep_end, chars // 2)
        tail, text = text[-keep_end:], text[:-keep_end]
        chars -= len(tail) + 7
    parts = chunks(text)
    if not parts:
        return tail
    q = _Query(question)
    found = [terms(p) for p in parts]
    df = {}
    for f in found:
        for t in f:
            df[t] = df.get(t, 0) + 1
    idf = {t: math.log(1 + len(parts) / df[t]) for t in q.terms if df.get(t)}
    order = sorted(range(len(parts)), key=lambda i: (-(q.match(found[i], idf) + sum(
        4.0 for ph in q.phrases if ph in parts[i].lower())), i))
    if keep_start:
        order = [0] + [i for i in order if i]
    picked, used = set(), 0
    for i in order:
        cost = len(parts[i]) + 7
        if used + cost <= chars:
            picked.add(i)
            used += cost
        elif not picked and chars > 40:                       # not even one part fits: the start of the best one
            picked.add(i)
            parts[i] = parts[i][:max(20, chars - 10)]
            break
    bits, last = [], None
    for i in sorted(picked):
        if last is None and i > 0 or last is not None and i != last + 1:
            bits.append("[...]")
        bits.append(parts[i])
        last = i
    if last is not None and last < len(parts) - 1 and not tail:
        bits.append("[...]")
    if tail:
        bits.append("[...]")
        bits.append(tail)
    return "\n".join(bits)


# ---------------------------------------------------------------- the fold
def _entries(items: Sequence[Tuple[int, dict]]) -> List[dict]:
    """[(number, message)] -> the fold's entries: one per message from the person or Gink (what a tool said goes
    with the message that used it)."""
    out: List[dict] = []
    for n, m in items:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        if role == "tool":
            if out and out[-1]["role"] == "assistant":
                said = _one_line(text_of(m.get("content")))
                if said:
                    cut = said[:TOOL_RESULT_CHARS] + (" ..." if len(said) > TOOL_RESULT_CHARS else "")
                    out[-1]["text"] += ("\n" if out[-1]["text"] else "") + "[what the tool said: " + cut + "]"
            continue
        if role not in ("user", "assistant"):
            continue
        text = re.sub(r"\n{3,}", "\n\n", text_of(m.get("content")).strip())
        calls = []
        for c in m.get("tool_calls") or []:
            fn = (c or {}).get("function") or {}
            args = _one_line(str(fn.get("arguments") or ""))
            calls.append(f"{fn.get('name') or 'a tool'}({args[:100]}{' ...' if len(args) > 100 else ''})")
        if calls:
            text += ("\n" if text else "") + "[used: " + ", ".join(calls) + "]"
        if not text:
            continue
        out.append({"n": int(n), "role": role, "text": text})
    return out


def _who(e: dict) -> str:
    return "Person" if e["role"] == "user" else "Gink"


def _line(e: dict, chars: int) -> str:
    flat = _one_line(e["text"])
    if len(flat) > chars:
        cut = flat.rfind(" ", chars // 2, chars)
        flat = flat[:cut if cut > 0 else chars].rstrip(" ,;:") + " ..."
    return f"#{e['n']} {_who(e)}: {flat}"


def _full(e: dict) -> str:
    return f"#{e['n']} {_who(e)}: {e['text']}"


def _range(run: List[dict], idf: dict) -> str:
    counts = {}
    for e in run:
        for t, c in e["terms"].items():
            if not _is_num(t) and len(t) >= 4:
                counts[t] = counts.get(t, 0) + c
    top = sorted(counts, key=lambda t: (-counts[t] * idf.get(t, 1.0), t))[:6]
    people = sum(1 for e in run if e["role"] == "user")
    about = (" -- about: " + ", ".join(top)) if top else ""
    return (f"#{run[0]['n']}-#{run[-1]['n']}: {len(run)} messages ({people} from the person), shortened to fit{about}")


def _header(first: int, last: int, total: Optional[int], more: bool, short: bool = False) -> str:
    of = f" of {total}" if total and total > last else ""
    if short:                                                  # a small fold: the gist of the rules
        return (f"{FOLD_HEAD} (messages #{first}-#{last}{of}, shortened to fit what you can read at once; never guess "
                "a detail that isn't shown):")
    after = (f" The messages after #{last} follow in full." if more else "")
    return (f"{FOLD_HEAD} -- messages #{first} to #{last}{of}, folded to fit what you can read at once. A message shown "
            "whole is word for word; one ending with \"...\", or with \"[...]\" where parts are left out, is shortened. "
            "The person's own words and what matters for their newest message come first." + after +
            " Use these details exactly; never guess one that isn't shown -- say what you need and ask for it.")


def fold(items: Sequence[Tuple[int, dict]], question: str = "", chars: int = 6000, total: Optional[int] = None,
         more_after: bool = True) -> str:
    """The older part of a chat, folded into about `chars` characters: [(number, message)] in chat order -> the
    message that stands in for them (it starts with FOLD_HEAD)."""
    entries = _entries(items)
    if not entries:
        return ""
    header = _header(entries[0]["n"], entries[-1]["n"], total, more_after, short=int(chars) < 1400)
    if len(header) > int(chars):
        return ""
    body_room = max(0, int(chars) - len(header) - 1)
    q = _Query(question)
    for e in entries:
        e["terms"] = terms(e["text"])
    df = {}
    for e in entries:
        for t in e["terms"]:
            df[t] = df.get(t, 0) + 1
    n = len(entries)
    idf = {t: math.log(1 + n / c) for t, c in df.items()}
    first_person = next((e["n"] for e in entries if e["role"] == "user"), None)
    early = {e["n"] for e in entries[:6]}
    for i, e in enumerate(entries):
        s = q.match(e["terms"], idf)
        low = e["text"].lower()
        s += sum(6.0 for ph in q.phrases if ph in low)
        if e["role"] == "user":
            s += 2.0 + (3.0 if e["n"] == first_person else 0.0)
        if e["n"] in q.refs:
            s += 12.0
        if q.start and e["n"] in early:
            s += 5.0
        s += i / max(1, n - 1)                                 # newer: a little more (for questions with no words)
        e["score"] = s
    best = sorted(range(n), key=lambda i: (-entries[i]["score"], -i))

    def size(levels) -> int:
        return len(render(levels))

    def render(levels) -> str:
        lines, run = [], []
        for i, e in enumerate(entries):
            lv = levels[i]
            if lv is None:
                run.append(e)
                continue
            if run:
                lines.append(_range(run, idf) if len(run) > 1 else _line(run[0], LINE_CHARS[-1]))
                run = []
            lines.append(lv)
        if run:
            lines.append(_range(run, idf) if len(run) > 1 else _line(run[0], LINE_CHARS[-1]))
        return "\n".join(lines)

    def index(room: int):
        for width in LINE_CHARS:                               # every message by its start, as long as it fits
            trial = [_line(e, width) for e in entries]
            if size(trial) <= room:
                return trial
        lo, hi, keep = 0, n, None                              # a very long chat: stretches of it by what they're about
        while lo <= hi:
            k = (lo + hi) // 2
            chosen = set(best[:k])
            trial = [_line(e, LINE_CHARS[-1]) if i in chosen else None for i, e in enumerate(entries)]
            if size(trial) <= room:
                keep, lo = trial, k + 1
            else:
                hi = k - 1
        return keep

    # the list of every message takes at most INDEX_SHARE of the room, so the rest can go to their words
    levels = index(int(body_room * INDEX_SHARE)) or index(body_room)
    if levels is None:                                         # not even one line: what they were about, if that fits
        gist = header + "\n" + _range(entries, idf)
        return gist if len(gist) <= int(chars) else header
    used = size(levels)
    for i in best:                                             # then word for word, what matters most first
        if levels[i] is None:
            continue
        e = entries[i]
        whole = _full(e)
        if len(e["text"]) <= FULL_MAX:
            grow = len(whole) - len(levels[i])
            if grow <= 0 or used + grow <= body_room:
                used += max(0, grow)
                levels[i] = whole
                continue
        room = min(PARTS_MAX, body_room - used + len(levels[i]))
        if room < 160:
            continue
        head = f"#{e['n']} {_who(e)}: "
        some = head + passages(e["text"], question, room - len(head))
        grow = len(some) - len(levels[i])
        if grow > 0 and used + grow <= body_room:
            used += grow
            levels[i] = some
    return header + "\n" + render(levels)


def newest_parts(text: str, chars: int) -> str:
    """The person's newest message when even it is too long for the model (a long document attached or pasted): the
    words they typed whole, and the parts of the rest that matter most for them."""
    text = str(text or "")
    if len(text) <= chars:
        return text
    end = text.rfind("</attached_file>")
    if end >= 0:                                    # files first, then what they typed (attachments.build_prompt_text)
        ask = text[end + len("</attached_file>"):].strip()
        keep = min(len(ask) + 2, max(400, chars // 4))
    else:                                           # a long paste: its question is usually at its start or its end
        ask = text[:600] + "\n" + text[-600:]
        keep = min(1200, max(300, chars // 5))
    note = ("\n[Only the parts of this message that matter most for the question are shown; the rest is left out to "
            "fit what you can read at once. Say so if you need a part that isn't shown.]")
    return passages(text, ask, max(200, chars - len(note)), keep_start=True, keep_end=keep) + note
