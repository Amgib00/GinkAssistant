"""
Each chat's own memory (0.1.166): what Gink keeps about ONE conversation in the sidebar -- what it is about, what was
decided, what was made and what is still open -- so a long chat keeps its thread after its older messages no longer
fit what the AI can read, and "continue" means this chat's work, never another chat's.

It is separate from Gink's memory about the person (services/memory.py, Settings > Memory): that one is about you and
goes everywhere; this one is about one chat and goes nowhere else. It is updated every few messages by a small, fast
model (Gink's server for Gink Cloud, Groq directly with your own key), shown and edited in the chat's menu (Chat
memory), synced with the chat, and gone when the chat is deleted. A temporary chat has none.

0.1.170: it keeps more (MAX_FACTS) and keeps it exactly -- names, numbers, amounts, dates and choices as they were
written, each with the number of the message it came from (#12), because a long chat is now read whole (its older
turns folded, services/chat_reader.py) and the memory is what ties it together.

No dependencies: the apps, the web app's server, the CLI's tests and Gink's server share it.
"""
from __future__ import annotations

import json
import re
import time
from typing import List, Optional

EVERY = 6                 # messages between updates (each update reads only the messages since the last one)
FIRST_AT = 6              # a chat gets a memory once it has this many messages
MAX_FACTS = 24            # 0.1.170: twice as many (it was 12)
SUMMARY_MAX = 800
FACT_MAX = 260
READ_MAX = 3000           # characters of each message the update reads (0.1.170: it was 1500)
TRANSCRIPT_MAX = 16000    # all of what one update reads (a small, fast model)

SYSTEM = (
    "You keep the memory of ONE chat between a person and Gink, an AI assistant, so Gink can keep its thread after "
    "the older messages are gone. You get the chat's current memory (maybe empty) and its newest messages. Answer "
    "with JSON only: {\"summary\": \"...\", \"facts\": [\"...\"]}.\n"
    "summary: one or two sentences -- what this chat is about and where it stands now.\n"
    "facts: short lines worth keeping for the rest of THIS chat: what the person asked for and their requirements "
    "(names, numbers, amounts, dates, choices, style), what was decided, what Gink made (with its title and version), "
    "the files in the chat and what's in them, and what is still to do. Copy every name, number, amount, date and "
    "choice EXACTLY as it was written -- never round, convert or reword them -- and end each fact with the number of "
    "the message it came from, like (#12). Keep the earlier facts that still hold, update the ones that changed "
    "(say what it was before), drop the ones that no longer matter. At most " + str(MAX_FACTS) + ", newest last.\n"
    "Never include passwords, codes, card or account numbers, or health details. Don't invent anything that isn't in "
    "the messages. Write in the language the chat is in.")


def empty() -> dict:
    return {"summary": "", "facts": [], "upto": 0, "updated": 0.0, "off": False}


def normal(mem) -> dict:
    """A memory as stored: missing parts filled, sizes capped, never ** or ``` (they'd show in the chat's menu)."""
    out = empty()
    if isinstance(mem, str):
        try:
            mem = json.loads(mem)
        except ValueError:
            mem = {}
    if not isinstance(mem, dict):
        return out
    out["summary"] = _clean(mem.get("summary"))[:SUMMARY_MAX]
    facts = mem.get("facts") if isinstance(mem.get("facts"), list) else []
    seen, kept = set(), []
    for f in facts:
        t = _clean(f)[:FACT_MAX]
        if t and t.lower() not in seen:
            seen.add(t.lower())
            kept.append(t)
    out["facts"] = kept[-MAX_FACTS:]
    try:
        out["upto"] = max(0, int(mem.get("upto") or 0))
    except (TypeError, ValueError):
        out["upto"] = 0
    try:
        out["updated"] = float(mem.get("updated") or 0)
    except (TypeError, ValueError):
        out["updated"] = 0.0
    out["off"] = mem.get("off") is True
    return out


def _clean(text) -> str:
    t = " ".join(str(text or "").split())
    t = re.sub(r"\*\*|__|```|`", "", t)
    return t.strip(" -•")


def has(mem) -> bool:
    m = normal(mem)
    return not m["off"] and bool(m["summary"] or m["facts"])


def due(count: int, mem) -> bool:
    """A chat with `count` messages: is its memory due an update?"""
    m = normal(mem)
    if m["off"] or count < FIRST_AT:
        return False
    return count - min(m["upto"], count) >= (EVERY if m["upto"] else FIRST_AT)


def _text_of(content) -> str:
    if isinstance(content, list):                      # a message with photos or files: its words
        content = " ".join(str(p.get("text") or "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return " ".join(str(content or "").split())


def transcript(messages: List[dict], title: str = "", memory=None, first: int = 0) -> str:
    """What the update reads: the chat's title, its memory so far and the new messages (each at most READ_MAX),
    numbered from `first` (their number in the chat) when it's known."""
    m = normal(memory)
    lines = [f"Chat: {title.strip()[:120]}" if title and title.strip() else "Chat: (untitled)"]
    if m["summary"] or m["facts"]:
        lines.append("Current memory:\n" + json.dumps({"summary": m["summary"], "facts": m["facts"]}, ensure_ascii=False))
    else:
        lines.append("Current memory: (empty)")
    lines.append("Newest messages:")
    n = int(first or 0)
    for msg in messages or []:
        if not isinstance(msg, dict) or msg.get("role") not in ("user", "assistant"):
            continue
        number = f"#{n} " if n > 0 else ""
        n = n + 1 if n > 0 else 0
        text = _text_of(msg.get("content"))
        if not text:
            continue
        if len(text) > READ_MAX:
            text = text[:READ_MAX - 300] + " ... " + text[-260:]
        lines.append(number + ("Person: " if msg["role"] == "user" else "Gink: ") + text)
    head, body = "\n".join(lines[:3]), "\n".join(lines[3:])
    if len(head) + len(body) <= TRANSCRIPT_MAX:
        return "\n".join(lines)
    return head + "\n" + body[-max(2000, TRANSCRIPT_MAX - len(head)):]     # the chat and its memory always stay


def parse(answer: str, before=None, upto: int = 0) -> Optional[dict]:
    """The AI's answer as a memory (None when it isn't usable -- the old memory stays)."""
    found = re.search(r"\{.*\}", str(answer or ""), re.S)
    if not found:
        return None
    try:
        data = json.loads(found.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict) or not (data.get("summary") or data.get("facts")):
        return None
    m = normal(data)
    m["upto"], m["updated"], m["off"] = int(upto), time.time(), normal(before)["off"]
    return m


def forget(mem, index: Optional[int] = None) -> dict:
    """One fact forgotten (index), or all of it (None) -- the chat's next messages are read from there on."""
    m = normal(mem)
    if index is None:
        keep_upto = m["upto"]
        m = empty()
        m["upto"], m["updated"] = keep_upto, time.time()
        return m
    if 0 <= index < len(m["facts"]):
        m["facts"].pop(index)
    elif index == -1:
        m["summary"] = ""
    m["updated"] = time.time()
    return m


def note(mem) -> str:
    """The system message that gives the AI this chat's memory ("" when there's none)."""
    m = normal(mem)
    if m["off"] or not (m["summary"] or m["facts"]):
        return ""
    parts = ["What you remember about THIS chat (from its earlier messages -- some may no longer be shown below; "
             "it belongs to this chat only, so never bring other chats into it unless the person asks):"]
    if m["summary"]:
        parts.append("About: " + m["summary"])
    parts += ["- " + f for f in m["facts"]]
    return "\n".join(parts)
