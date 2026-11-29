"""
Async port of voice_app.py's WorldNewsEngineWorker -- fetches a handful of
world headlines from a couple of RSS feeds and returns a short summary plus
the raw headline/link list. Pure XML-over-HTTP, no platform-specific
dependencies, so this one should work the same on every Briefcase target.
"""

import re
import xml.etree.ElementTree as ET
from typing import List, Tuple

import httpx

# "What's the news?" -- the whole message asks for today's news (0.1.166; webapp/bridge.js has the same). A question
# about one topic ("news about the Lagos floods") is a web search, and "write a news article" is writing: neither is
# read as the news any more ("news" anywhere in a message used to open it).
NEWS_ASK = re.compile(
    r"^(?:hey gink[, ]*)?(?:(?:what'?s|whats|what is|what are|tell me|give me|show me|read me|play|get me|catch me up on)\s+)?"
    r"(?:the\s+)?(?:(?:latest|today'?s|todays|world|top|breaking|live|morning|evening|main)\s+)*(?:news|headlines|stories)"
    r"(?:\s+(?:today|now|please|for today|this morning|tonight|from around the world|around the world))*$"
    r"|^(?:hey gink[, ]*)?what'?s\s+(?:going on|happening)(?:\s+in\s+the\s+world)?(?:\s+today)?$", re.I)


def asks_for_news(text: str) -> bool:
    return bool(NEWS_ASK.match(re.sub(r"[\s.!?\u2019]+$", "", str(text or "").strip().replace("\u2019", "'"))))

NEWS_SOURCES = [
    "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en",
    "https://feeds.bbci.co.uk/news/world/rss.xml",
]



def _parse_xml(data: bytes):
    """News feeds come from the internet: use the hardened reader (defusedxml: no entity expansion
    attacks) when it's installed, else the standard one (recent Python's expat limits expansion too)."""
    try:
        from defusedxml.ElementTree import fromstring
    except ImportError:
        fromstring = ET.fromstring
    return fromstring(data)

async def fetch_world_news() -> Tuple[str, List[dict]]:
    """Returns (summary_text, headlines). Raises RuntimeError if every
    source fails, same as the original emitting error_occurred."""
    headlines: List[dict] = []
    failures: List[str] = []

    async with httpx.AsyncClient(timeout=5, headers={"User-Agent": "Mozilla/5.0"}) as client:
        for feed_url in NEWS_SOURCES:
            if len(headlines) >= 5:
                break
            try:
                resp = await client.get(feed_url)
                resp.raise_for_status()
                root = _parse_xml(resp.content)
                for item in root.findall(".//item")[:3]:
                    title_el = item.find("title")
                    link_el = item.find("link")
                    title = title_el.text if title_el is not None and title_el.text else "Untitled"
                    link = link_el.text if link_el is not None and link_el.text else ""
                    headlines.append({"title": title, "link": link})
            except Exception as e:
                failures.append(f"{feed_url}: {e}")
                continue

    if not headlines:
        detail = "; ".join(failures) if failures else "no sources returned results."
        raise RuntimeError(f"Failed to fetch live global news: {detail}")

    summary_text = "Here are top breaking stories from around the world:\n"
    for idx, h in enumerate(headlines[:5], 1):
        summary_text += f"{idx}. {h['title']}\n"

    return summary_text, headlines[:5]
