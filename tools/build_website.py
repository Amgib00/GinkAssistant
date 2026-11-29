"""
Builds the Gink website:  website/pages/*.html  ->  website/_site/

    python tools/build_website.py          # then open website/_site/index.html

Every page in website/pages/ holds only its own content plus a small header:

    <!--
    title: Features
    description: One sentence for search engines and link previews.
    -->
    ...page content...

The shared layout (head, menu, footer) lives here, so a menu change is one edit.
The snowflake (header, footer, the hero's "thinking" Gink) comes from the app's own
src/ginkassistant/ui/logo_svg.py. Placeholders in pages: {{SNOWFLAKE}} (big),
{{FLAKE}} (small, for a Gink avatar), {{REPO}}, {{YEAR}}, {{API}} (the server), {{RELEASE_NOTES}} (CHANGELOG.md).
No trackers or third-party requests: the one font (Lexend, SIL Open Font License)
is self-hosted in website/assets/fonts, so the site loads nothing from anyone else
(privacy.html says so).
GitHub Pages: .github/workflows/website.yml runs this and publishes website/_site.

Every page names this build's styles and scripts with a version (assets/styles.css?v=<build>, from their contents)
and says which build it is (<meta name="gink-build">). A browser that kept an older page (a tab brought back, the
back button) but fetched the new styles showed the old page half-styled -- light grey words on white, a crowded
menu (0.1.163). Now the new site.js sees the page is older than itself and loads the page fresh, once.

The home page's map is a real one (0.1.166): assets/hero-map.js draws it with MapLibre GL (copied here from the web
app's vendor folder into assets/vendor) in Gink's light style (written here as assets/map/style.json) from the
tiles and letters in website/assets/map (tools/make_hero_map.py) -- all from this website.
"""
import hashlib
import html
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "website")
OUT = os.path.join(SRC, "_site")
sys.path.insert(0, os.path.join(ROOT, "src"))
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(1, os.path.join(ROOT, "tools"))                  # make_hero_map (the hero map's area and fonts)
from ginkassistant.ui.logo_svg import logo_svg          # noqa: E402

VENDOR = os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "vendor")
MAP_VENDOR = ("maplibre-gl.js", "maplibre-gl.css", "MAPLIBRE-LICENSE.txt")       # -> assets/vendor (the hero's map)
MAP_STYLE = os.path.join(ROOT, "src", "ginkassistant", "services", "map_style.py")

SITE_NAME = "Gink"
YEAR = "2026"
NAV = [("features.html", "Features"), ("docs.html", "Docs"), ("pricing.html", "Pricing"), ("demo.html", "Demo"),
       ("developers.html", "Developers"), ("blog.html", "Blog"), ("contact.html", "Contact")]
FOOTER = [
    ("Product", [("features.html", "Features"), ("docs.html", "How to use Gink"), ("pricing.html", "Pricing"),
                 ("demo.html", "Try the demo"), ("download.html", "Download"), ("release-notes.html", "Release notes")]),
    ("Gink", [("vision.html", "Vision and mission"), ("blog.html", "Blog"), ("community.html", "Community"),
              ("developers.html", "Developers"), ("https://gink-server.onrender.com/developers#docs", "API reference"),
              ("contact.html", "Contact")]),
    ("Legal", [("privacy.html", "Privacy policy"), ("terms.html", "Terms of service: Consumer"),
               ("terms-commercial.html", "Terms of service: Commercial"), ("dpa.html", "Data Processing Agreement"),
               ("usage-policy.html", "Usage policy"), ("responsible-disclosure.html", "Responsible disclosure"),
               ("memory.html", "How memory works"), ("delete-account.html", "Delete your account")]),
]
REPO = "https://github.com/amgib00/ginkassistant"
API = "https://gink-server.onrender.com"
SITE_URL = "https://amgib00.github.io/GinkAssistant/"     # GitHub Pages (the apps link here: GINK_SITE)

LAYOUT = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta name="theme-color" content="#151D23">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:type" content="website">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{site_url}assets/og-image.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Think. Talk. Create. Gink answering a voice message with a real street map of Zurich.">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{url}">
<link rel="icon" type="image/png" sizes="32x32" href="assets/icon-32.png">
<link rel="apple-touch-icon" href="assets/icon-180.png">
<link rel="manifest" href="assets/site.webmanifest">
<meta name="gink-build" content="{build}">
<link rel="preload" href="assets/fonts/lexend-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="assets/styles.css?v={build}">
</head>
<body class="page-{slug}">
<a class="skip" href="#content">Skip to content</a>
<header class="site-header night">
  <div class="wrap header-row">
    <a class="brand" href="index.html" aria-label="Gink home">
      {flake}
      <span>Gink</span>
    </a>
    <button class="menu-toggle" aria-expanded="false" aria-controls="site-nav">
      <span class="menu-bars" aria-hidden="true"></span><span class="sr">Menu</span>
    </button>
    <nav id="site-nav" class="site-nav" aria-label="Main">
{nav}
      <a class="button button-small" href="download.html"{download_current}>Download</a>
    </nav>
  </div>
</header>
<main id="content">
{body}
</main>
<footer class="site-footer night">
  <div class="wrap footer-grid">
    <div class="footer-brand">
      <a class="brand" href="index.html">{flake}<span>Gink</span></a>
      <p>Think. Talk. Create.</p>
    </div>
{footer}
  </div>
  <div class="wrap footer-base">
    <p>&copy; {year} Gink AI</p>
    <p><a href="{repo}">Gink on GitHub</a></p>
  </div>
</footer>
<script src="assets/site.js?v={build}"></script>{extra_scripts}
</body>
</html>
"""


def _inline(text: str) -> str:
    """A changelog line's Markdown -> HTML: `code`, **bold**, [links](https://...); everything else escaped."""
    t = html.escape(text, quote=False).replace(" -- ", " &mdash; ").replace("...", "&hellip;")
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s\"]+)\)", r'<a href="\2">\1</a>', t)


def release_notes(limit: int = 40) -> str:
    """The release notes page's content: CHANGELOG.md (the notes the apps show under What's new), newest first."""
    path = os.path.join(ROOT, "CHANGELOG.md")
    if not os.path.exists(path):
        return "<p>No release notes yet.</p>"
    with open(path, encoding="utf-8") as f:
        text = f.read()
    out = []
    for block in re.split(r"^## ", text, flags=re.M)[1:limit + 1]:
        head, _, body = block.partition("\n")
        m = re.match(r"(\S+)\s*(?:\((.*?)\))?", head.strip())
        version, when = m.group(1), (m.group(2) or "")
        items, cur = [], None
        for line in body.splitlines():
            if line.startswith("- "):
                cur = [line[2:].strip()]
                items.append(cur)
            elif line.startswith("  ") and line.strip() and cur is not None:
                cur.append(line.strip())
            elif line.strip():
                cur = [line.strip()]
                items.append(cur)
        anchor = "v" + re.sub(r"[^0-9a-z]+", "-", version.lower()).strip("-")
        listed = "".join(f"<li>{_inline(' '.join(i))}</li>" for i in items)
        out.append(f'    <article class="post release" id="{anchor}">\n      <time>{html.escape(when)}</time>\n'
                   f'      <h2>Gink {html.escape(version)}</h2>\n      <ul>{listed}</ul>\n    </article>')
    return "\n".join(out)


def parse_page(text):
    m = re.match(r"\s*<!--(.*?)-->\s*", text, re.S)
    meta = {}
    if m:
        for line in m.group(1).strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        text = text[m.end():]
    return meta, text


def hero_map_style():
    """The home page map's style: Gink's light style (services/map_style.py) for the tiles and letters in
    website/assets/map, or None without them. "GINK_MAP" stands for that folder's address: hero-map.js puts it in
    (tiles are fetched by the map's worker, so their addresses must be whole)."""
    import make_hero_map
    from ginkassistant.services import map_style
    tiles = os.path.join(SRC, "assets", "map", "t")
    zooms = sorted(int(z) for z in os.listdir(tiles) if z.isdigit()) if os.path.isdir(tiles) else []
    if not zooms:
        return None
    st = map_style.style("light", "", "en")
    st["sources"]["omt"].update(tiles=["GINK_MAP/t/{z}/{x}/{y}.pbf"], minzoom=zooms[0], maxzoom=zooms[-1],
                                bounds=list(make_hero_map.AREA))
    st["glyphs"] = "GINK_MAP/fonts/{fontstack}/{range}.pbf"
    for layer in st["layers"]:
        fonts = layer.get("layout", {}).get("text-font")
        if fonts:
            layer["layout"]["text-font"] = [make_hero_map.FONTS.get(f, f) for f in fonts]
    return st


def build_id() -> str:
    """This build's version: from the contents of the assets and the pages (the same files, the same id)."""
    h = hashlib.sha256()
    for folder in ("assets", "pages"):
        base = os.path.join(SRC, folder)
        for root, dirs, files in sorted(os.walk(base)):
            dirs.sort()
            for name in sorted(files):
                path = os.path.join(root, name)
                h.update(os.path.relpath(path, SRC).encode())
                with open(path, "rb") as f:
                    h.update(f.read())
    for path in [os.path.join(VENDOR, n) for n in MAP_VENDOR] + [MAP_STYLE]:     # the map's library and style
        if os.path.exists(path):
            with open(path, "rb") as f:
                h.update(f.read())
    h.update(LAYOUT.encode())
    changelog = os.path.join(ROOT, "CHANGELOG.md")                # the release notes page comes from it
    if os.path.exists(changelog):
        with open(changelog, "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:10]


def build():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    shutil.copytree(os.path.join(SRC, "assets"), os.path.join(OUT, "assets"))
    os.makedirs(os.path.join(OUT, "assets", "vendor"))
    for name in MAP_VENDOR:                                       # the hero's map library, from this website
        shutil.copy2(os.path.join(VENDOR, name), os.path.join(OUT, "assets", "vendor", name))
    style = hero_map_style()
    if style:
        with open(os.path.join(OUT, "assets", "map", "style.json"), "w", encoding="utf-8") as f:
            json.dump(style, f, ensure_ascii=False, separators=(",", ":"))
    version = build_id()
    site_js = os.path.join(OUT, "assets", "site.js")             # the script knows its build (an older page: fresh)
    with open(site_js, encoding="utf-8") as f:
        js = f.read()
    with open(site_js, "w", encoding="utf-8") as f:
        f.write(js.replace("__GINK_BUILD__", version))
    snowflake = logo_svg(320, cls="hero-flake")
    flake = logo_svg(30, cls="brand-flake")
    small = logo_svg(22, cls="avatar-flake")
    pages = sorted(f for f in os.listdir(os.path.join(SRC, "pages")) if f.endswith(".html"))
    for name in pages:
        meta, body = parse_page(open(os.path.join(SRC, "pages", name), encoding="utf-8").read())
        slug = name[:-5]
        title = meta.get("title", SITE_NAME)
        full_title = f"{title} | {SITE_NAME}" if slug != "index" else f"{SITE_NAME}: {title}"
        current = ' aria-current="page"'                 # (no backslashes inside f-strings: Python 3.11 can't)
        nav = "\n".join(
            f'      <a href="{href}"{current if href == name else ""}>{label}</a>' for href, label in NAV)
        footer = "\n".join(
            f'    <div class="footer-col"><h2>{head}</h2><ul>'
            + "".join(f'<li><a href="{h}">{l}</a></li>' for h, l in links) + "</ul></div>" for head, links in FOOTER)
        extra = "".join(f'\n<script src="assets/{s.strip()}?v={version}"></script>' for s in meta.get("scripts", "").split(",") if s.strip())
        body = (body.replace("{{SNOWFLAKE}}", snowflake).replace("{{FLAKE}}", small).replace("{{REPO}}", REPO)
                .replace("{{API}}", API).replace("{{YEAR}}", YEAR))
        if "{{RELEASE_NOTES}}" in body:
            body = body.replace("{{RELEASE_NOTES}}", release_notes())
        page = LAYOUT.format(title=html.escape(full_title), description=html.escape(meta.get("description", "")),
                             slug=slug, nav=nav, body=body, flake=flake, site_url=SITE_URL,
                             url=SITE_URL + ("" if name == "index.html" else name),
                             download_current=current if name == "download.html" else "",
                             footer=footer, year=YEAR, repo=REPO, extra_scripts=extra, build=version)
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(page)
    print(f"built {len(pages)} pages -> {os.path.relpath(OUT, ROOT)}/")
    return pages


if __name__ == "__main__":
    build()
