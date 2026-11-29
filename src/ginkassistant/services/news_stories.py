"""
Live News that shows what it says (0.1.166). The owner asked for the news video to match what Gink is reading --
"not some random video news from Al Jazeera or other channels on YouTube" -- from any source.

For each story Gink reads, the player shows THAT story's video:
  1. the newsroom's own video from the article (its video file, the player it publishes for previews -- og:video,
     twitter:player, JSON-LD VideoObject -- or the YouTube, Vimeo, Dailymotion, JW Player or Brightcove player in it)
  2. else a video of that same story on YouTube (official Data API, YOUTUBE_API_KEY), only when its title matches the
     headline closely and it's from the last few days
  3. else the article's own picture -- never an unrelated video.

Headlines come from newsrooms around the world (Europe, Africa, the Middle East, Asia, the Americas, Oceania), one or
two each, so no single country leads. Gink's server builds the list (web_reader's safety checks for every request),
keeps it for 10 minutes, and the apps, the web app and the API share it. No dependencies beyond httpx.
"""
from __future__ import annotations

import asyncio
import html as html_module
import json
import re
import time
from typing import Dict, List, Optional
from urllib.parse import quote, urljoin, urlsplit

try:
    from . import link_kinds as lk
    from . import web_reader as wr
except ImportError:                                   # the server image: modules side by side
    import link_kinds as lk
    import web_reader as wr

FEEDS = (                                             # (newsroom, RSS address) -- around the world
    ("BBC News", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("France 24", "https://www.france24.com/en/rss"),
    ("DW", "https://rss.dw.com/xml/rss-en-world"),
    ("Africanews", "https://www.africanews.com/feed/rss"),
    ("CNA", "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6311"),
    ("ABC News (Australia)", "https://www.abc.net.au/news/feed/2942460/rss.xml"),
    ("NPR", "https://feeds.npr.org/1004/rss.xml"),
    ("Euronews", "https://www.euronews.com/rss?level=theme&name=news"),
)
STORIES = 6
PER_FEED = 2
CACHE_SECONDS = 600
BUILD_SECONDS = 22                                    # the whole list, at most
MATCH = 0.4                                           # a YouTube video's title must share this much of the headline's words
FRESH_DAYS = 4
EMBED_HOSTS = ("www.youtube.com", "youtube.com", "www.youtube-nocookie.com", "youtube-nocookie.com", "player.vimeo.com",
               "www.dailymotion.com", "geo.dailymotion.com", "cdn.jwplayer.com", "content.jwplatform.com",
               "players.brightcove.net", "www.bbc.co.uk", "www.bbc.com", "embed.ted.com")
_CACHE: Dict[str, tuple] = {}
_STOP = set("a an the and or of in on at to for from by with as is are was were be been it its this that these those "
            "after over into about than amid says said say new news live video watch how why what who when where".split())


# ---------------------------------------------------------------- headlines
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_feed(data: bytes, source: str, limit: int = PER_FEED) -> List[dict]:
    """A feed's newest items: {"title", "link", "source", "summary", "image", "published"} -- RSS 2.0, RSS 1.0 (RDF)
    and Atom alike, whatever their namespaces."""
    try:
        from defusedxml.ElementTree import fromstring
    except ImportError:
        from xml.etree.ElementTree import fromstring
    try:
        root = fromstring(data)
    except Exception:
        return []
    out = []
    for item in root.iter():
        if _local(item.tag) not in ("item", "entry"):
            continue
        got = {"source": source, "title": "", "link": "", "summary": "", "image": "", "published": ""}
        for child in item:
            name, text = _local(child.tag), (child.text or "").strip()
            if name == "title" and text:
                got["title"] = text
            elif name == "link" and not got["link"]:
                got["link"] = text or child.attrib.get("href", "")
            elif name in ("description", "summary", "encoded") and text and not got["summary"]:
                got["summary"] = text
            elif name in ("pubdate", "published", "updated", "date") and text and not got["published"]:
                got["published"] = text
            elif name in ("thumbnail", "content") and child.attrib.get("url") and not got["image"]:
                if "image" in child.attrib.get("medium", "image") or child.attrib.get("url", "").lower().split("?")[0].endswith(
                        (".jpg", ".jpeg", ".png", ".webp")):
                    got["image"] = child.attrib["url"]
            elif name == "enclosure" and child.attrib.get("type", "").startswith("image/") and not got["image"]:
                got["image"] = child.attrib.get("url", "")
        got["title"] = _plain(got["title"])[:200]
        got["summary"] = _plain(got["summary"])[:400]
        if got["title"] and got["link"].startswith(("https://", "http://")):
            out.append(got)
        if len(out) >= limit:
            break
    return out


def _plain(text: str) -> str:
    t = re.sub(r"<[^<>]*>", " ", html_module.unescape(str(text or "")))
    return " ".join(html_module.unescape(t).split())


def words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9À-ɏ]+", str(text or "").lower()) if w not in _STOP and len(w) > 1}


def similar(headline: str, title: str) -> float:
    """How much of the headline's words a video's title has (0..1)."""
    a, b = words(headline), words(title)
    return len(a & b) / len(a) if a else 0.0


def _interleave(lists: List[List[dict]], limit: int) -> List[dict]:
    """One story from each newsroom in turn (no single country leads), the same story told twice kept once."""
    out, seen = [], []
    for i in range(max((len(x) for x in lists), default=0)):
        for lst in lists:
            if i < len(lst) and len(out) < limit:
                w = words(lst[i]["title"])
                if all(len(w & s) < max(3, len(w) * 0.6) for s in seen):
                    out.append(lst[i])
                    seen.append(w)
    return out


async def headlines(client, feeds=FEEDS, limit: int = STORIES) -> List[dict]:
    async def one(source, url):
        got = await wr._within(wr.get(client, url, "application/rss+xml,application/xml,text/xml;q=0.9,*/*;q=0.5"), 8)
        return parse_feed(got["data"], source) if got and got.get("data") else []
    lists = await asyncio.gather(*(one(s, u) for s, u in feeds))
    return _interleave([x for x in lists if x], limit)


# ---------------------------------------------------------------- the story's own video
_IFRAME = re.compile(r"<iframe\b[^<>]*>", re.I)
_SRC = re.compile(r"""\b(?:data-)?src\s*=\s*(?:"([^"]+)"|'([^']+)')""", re.I)
_YT = re.compile(r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|shorts/)|youtu\.be/)([\w-]{11})")


def video_of(kind: str, url: str) -> Optional[dict]:
    """{"kind": "youtube", "id"} | {"kind": "file", "url"} | {"kind": "embed", "url"} -- what the player can show."""
    url = html_module.unescape(str(url or "")).strip()
    if url.startswith("//"):
        url = "https:" + url
    if not url.startswith("https://"):
        return None                                   # the player page is https: only https videos play in it
    m = _YT.search(url)
    if m:
        return {"kind": "youtube", "id": m.group(1)}
    host = urlsplit(url).netloc.lower()
    if kind == "file" or re.search(r"\.(mp4|m4v|webm|mov)(\?|$)", urlsplit(url).path + "?", re.I):
        return {"kind": "file", "url": url}
    if host in EMBED_HOSTS or kind == "player":
        return {"kind": "embed", "url": url}
    return None


def find_video(raw: str, base: str) -> Optional[dict]:
    """The article's own video: its file, the player it publishes for previews, or the player in its page."""
    meta = lk.page_meta(raw)
    ld = lk.page_ld(raw)
    found = lk.preview(meta, ld)
    file_url = lk.page_video(meta, found, base)
    if file_url:
        v = video_of("file", file_url)
        if v:
            return v
    for key in ("twitter:player", "og:video:secure_url", "og:video:url", "og:video"):
        if meta.get(key):
            v = video_of("player" if key == "twitter:player" or "html" in str(meta.get("og:video:type") or "") else "",
                         urljoin(base, meta[key]))
            if v:
                return v
    for obj in ld:
        if isinstance(obj, dict) and re.search(r"VideoObject", str(obj.get("@type") or "")):
            for key, kind in (("contentUrl", "file"), ("embedUrl", "player")):
                v = video_of(kind, urljoin(base, str(obj.get(key) or ""))) if obj.get(key) else None
                if v:
                    return v
    for tag in _IFRAME.findall(raw[:1_500_000]):
        m = _SRC.search(tag)
        src = (m.group(1) or m.group(2)) if m else ""
        if src:
            v = video_of("", urljoin(base, src))
            if v and (v["kind"] == "youtube" or urlsplit(v.get("url", "")).netloc.lower() in EMBED_HOSTS):
                return v
    return None


async def article(client, story: dict) -> dict:
    """The article: its own video, picture and description."""
    got = await wr._within(wr.get(client, story["link"]), 8)
    if not got or not got.get("data") or "html" not in str(got.get("type") or "html"):
        return {}
    raw = wr._decode(got)
    meta = lk.page_meta(raw)
    out = {"video": find_video(raw, got.get("url") or story["link"])}
    image = meta.get("og:image") or meta.get("twitter:image")
    if image:
        out["image"] = urljoin(got.get("url") or story["link"], image)
    desc = meta.get("og:description") or meta.get("description")
    if desc:
        out["summary"] = _plain(desc)[:400]
    return {k: v for k, v in out.items() if v}


async def youtube_match(client, story: dict, key: str) -> Optional[dict]:
    """The same story on YouTube (official Data API): a recent news video whose title matches the headline."""
    if not key:
        return None
    after = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - FRESH_DAYS * 86400))
    url = ("https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&videoEmbeddable=true&maxResults=6"
           "&order=relevance&videoCategoryId=25&publishedAfter=" + quote(after) + "&q=" + quote(story["title"][:120])
           + "&key=" + quote(key, safe=""))
    data = await wr._within(wr.get_json(client, url), 8)
    best, best_score = None, 0.0
    for item in (data or {}).get("items") or []:
        vid = ((item.get("id") or {}).get("videoId") or "")
        snip = item.get("snippet") or {}
        if not re.fullmatch(r"[\w-]{11}", vid) or snip.get("liveBroadcastContent") == "live":
            continue                                    # a 24-hour live channel isn't this story
        score = similar(story["title"], html_module.unescape(str(snip.get("title") or "")))
        if score > best_score:
            best, best_score = {"kind": "youtube", "id": vid, "title": html_module.unescape(str(snip.get("title") or "")),
                                "channel": str(snip.get("channelTitle") or "")}, score
    return best if best and best_score >= MATCH else None


async def build(keys: Optional[dict] = None, feeds=FEEDS, limit: int = STORIES) -> List[dict]:
    """Today's stories, each with what the player shows for it. Kept for 10 minutes (the same for everyone)."""
    keys = keys or {}
    hit = _CACHE.get("stories")
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return [dict(s) for s in hit[1]]
    import httpx
    async with httpx.AsyncClient(timeout=httpx.Timeout(10, connect=5), follow_redirects=False) as client:
        stories = await headlines(client, feeds, limit)

        async def fill(s):
            found = await article(client, s)
            s.update({k: v for k, v in found.items() if k != "summary" or not s.get("summary")})
            if not s.get("video"):
                yt = await youtube_match(client, s, keys.get("youtube", ""))
                if yt:
                    s["video"] = yt
            return s
        done = await wr._within(asyncio.gather(*(fill(s) for s in stories)), BUILD_SECONDS)
        stories = done if done else stories
    for i, s in enumerate(stories):
        s["spoken"] = spoken(s, i, len(stories))
    if stories:
        _CACHE["stories"] = (time.time(), [dict(s) for s in stories])
    return stories


def spoken(story: dict, i: int, n: int) -> str:
    """What Gink says for one story while its video plays."""
    lead = "First" if i == 0 else "And finally" if i == n - 1 and n > 1 else "Next"
    summary = story.get("summary") or ""
    if summary and words(summary) <= words(story["title"]):
        summary = ""                                     # the summary only says the headline again
    first = re.split(r"(?<=[.!?])\s+", summary)[0][:240] if summary else ""
    return f"{lead}, from {story.get('source', 'the news')}: {story['title'].rstrip('.')}." + (f" {first}" if first else "")


def markdown(stories: List[dict]) -> str:
    """The stories as the chat keeps them: headlines with links (and which have video)."""
    lines = ["**Today's stories** — the video follows each one as Gink reads it."]
    for i, s in enumerate(stories, 1):
        tag = " ▶" if s.get("video") else ""
        lines.append(f"{i}. [{s['title']}]({s['link']}) — {s.get('source', '')}{tag}")
    return "\n".join(lines)


def public(stories: List[dict]) -> List[dict]:
    """The stories as the player and the API give them."""
    keep = ("title", "link", "source", "summary", "image", "published", "video", "spoken")
    return [{k: s[k] for k in keep if s.get(k)} for s in stories]


def player_page(stories: List[dict], origin: str) -> str:
    """The player: the story being read, its video playing muted (Gink is speaking) -- tap for sound -- or its
    picture; every story below it. The apps call newsShow(i) as Gink reads; the web app posts {gink: "news", show: i}."""
    data = json.dumps(public(stories), ensure_ascii=False).replace("</", "<\\/")
    return PLAYER.replace("__STORIES__", data).replace("__ORIGIN__", json.dumps(origin))


PLAYER = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Gink News</title>
<style>
  :root { --bg: #0f1210; --panel: #181c19; --line: #2a302b; --text: #eef2ec; --muted: #a2aba0; --accent: #8fd14a; }
  * { box-sizing: border-box; }
  html, body { margin: 0; height: 100%; background: var(--bg); color: var(--text);
    font: 15px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
  .wrap { display: flex; flex-direction: column; height: 100%; }
  .stage { position: relative; background: #000; aspect-ratio: 16 / 9; max-height: 62vh; width: 100%; }
  .stage iframe, .stage video, .stage img { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; object-fit: contain; }
  .stage img { object-fit: cover; }
  .sound { position: absolute; right: 12px; bottom: 12px; z-index: 2; border: 0; border-radius: 999px; padding: 8px 14px;
    background: rgba(0, 0, 0, .66); color: #fff; font: inherit; font-size: 13px; cursor: pointer; }
  .sound:focus-visible, .row:focus-visible, .open:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .now { padding: 14px 16px 10px; border-bottom: 1px solid var(--line); }
  .src { color: var(--accent); font-size: 12.5px; font-weight: 600; }
  .now h1 { margin: 4px 0 6px; font-size: 19px; line-height: 1.3; }
  .now p { margin: 0; color: var(--muted); font-size: 14px; }
  .open { display: inline-block; margin-top: 8px; color: var(--text); font-size: 13px; }
  .list { flex: 1; overflow-y: auto; padding: 6px 8px 12px; }
  .row { display: flex; gap: 10px; align-items: center; width: 100%; padding: 8px; border: 0; border-radius: 10px;
    background: transparent; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .row:hover { background: var(--panel); }
  .row.on { background: var(--panel); box-shadow: inset 3px 0 0 var(--accent); }
  .row .n { flex: none; width: 22px; color: var(--muted); font-size: 13px; text-align: center; }
  .row .t { flex: 1; min-width: 0; font-size: 14px; }
  .row .k { flex: none; color: var(--muted); font-size: 12px; }
  .none { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; color: var(--muted); }
</style></head><body><div class="wrap">
<div class="stage" id="stage"><div class="none">Gink News</div></div>
<div class="now"><div class="src" id="src"></div><h1 id="title"></h1><p id="sum"></p>
  <a class="open" id="open" target="_blank" rel="noopener noreferrer">Read the article</a></div>
<div class="list" id="list"></div></div>
<script>
(function () {
  var STORIES = __STORIES__, ORIGIN = __ORIGIN__, current = -1, muted = true;
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; }
  function stageFor(s) {
    var stage = document.getElementById('stage'), v = s.video; stage.innerHTML = '';
    if (v && v.kind === 'youtube') {
      var f = el('iframe'); f.allow = 'autoplay; encrypted-media; picture-in-picture'; f.allowFullscreen = true;
      f.src = 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(v.id) + '?autoplay=1&playsinline=1&rel=0&cc_load_policy=1' +
              '&mute=' + (muted ? 1 : 0) + '&origin=' + encodeURIComponent(ORIGIN);
      f.title = s.title; stage.appendChild(f);
    } else if (v && v.kind === 'file') {
      var m = el('video'); m.src = v.url; m.autoplay = true; m.muted = muted; m.playsInline = true; m.controls = true;
      m.setAttribute('playsinline', ''); stage.appendChild(m); try { m.play(); } catch (e) {}
    } else if (v && v.kind === 'embed') {
      var e2 = el('iframe'); e2.allow = 'autoplay; encrypted-media; fullscreen'; e2.allowFullscreen = true; e2.src = v.url;
      e2.title = s.title; stage.appendChild(e2);
    } else if (s.image) {
      var im = el('img'); im.alt = ''; im.onerror = function () { stage.innerHTML = ''; stage.appendChild(el('div', 'none', s.source || 'Gink News')); };
      im.src = s.image; stage.appendChild(im);
    } else { stage.appendChild(el('div', 'none', s.source || 'Gink News')); }
    if (v && v.kind !== 'embed') {
      var b = el('button', 'sound', muted ? 'Tap for sound' : 'Sound on'); b.type = 'button';
      b.addEventListener('click', function () { muted = !muted; stageFor(STORIES[current]); }); stage.appendChild(b);
    }
  }
  function show(i) {
    i = Math.max(0, Math.min(STORIES.length - 1, i | 0)); if (i === current || !STORIES.length) return;
    current = i; var s = STORIES[i];
    stageFor(s);
    document.getElementById('src').textContent = (i + 1) + ' of ' + STORIES.length + ' · ' + (s.source || '');
    document.getElementById('title').textContent = s.title;
    document.getElementById('sum').textContent = s.summary || '';
    var a = document.getElementById('open'); a.href = /^https?:\/\//.test(s.link) ? s.link : '#';
    Array.prototype.forEach.call(document.querySelectorAll('.row'), function (r, k) { r.classList.toggle('on', k === i); });
  }
  window.newsShow = show;
  window.newsStories = function () { return STORIES; };
  window.addEventListener('message', function (e) {
    if (e.origin !== location.origin || !e.data || e.data.gink !== 'news') return;
    if (typeof e.data.show === 'number') show(e.data.show);
  });
  var list = document.getElementById('list');
  STORIES.forEach(function (s, i) {
    var r = el('button', 'row'); r.type = 'button';
    r.appendChild(el('span', 'n', String(i + 1))); r.appendChild(el('span', 't', s.title));
    r.appendChild(el('span', 'k', s.video ? '▶ video' : 'picture'));
    r.addEventListener('click', function () { muted = false; current = -1; show(i); });
    list.appendChild(r);
  });
  show(0);
})();
</script></body></html>"""
