"""
Places with their details (0.1.174) -- for Gink's maps, the API, the CLI and both SDKs.

What a place is (a bar, a pharmacy, a train station), whether it's open now and its hours, its address, phone and
website, and a photo with its credit -- from OpenStreetMap (Overpass), Wikimedia Commons, Wikipedia and Wikidata, all
free and open. Ratings, and more hours and photos, come from Foursquare when the server's owner sets
GINK_FOURSQUARE_KEY ("Powered by Foursquare" shows wherever they appear). Nothing is ever made up: a place with no
rating shows none, and hours Gink can't read are shown as they're written, never guessed.

  parse_hours("Mo-Fr 08:00-12:00,14:00-18:00; Sa 09:00-13:00")  -> a week (Monday first) of [start, end] minutes
  open_state(week, local_time)                                    -> open now? until when / from when
  kind_of(tags)                                                    -> ("bar", "Bar")
  match(name, lat, lon, elements)                                  -> the OpenStreetMap place with that name there
  await details(places, client)                                    -> each place with everything found about it
  await nearby(lat, lon, kind, client)                             -> real places of a kind around a point

Google's ratings can't be used: Google's terms allow its places data only on a Google map, and Gink's maps are its
own (OpenStreetMap). The server sends only place names and coordinates to these services -- never who's asking.
"""
from __future__ import annotations

import asyncio
import difflib
import math
import os
import re
import time
import unicodedata
import urllib.parse
from typing import Optional

UA = "Gink/1.0 (+https://amgib00.github.io/GinkAssistant/; maps in answers)"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
FSQ_URL = "https://places-api.foursquare.com"
FSQ_VERSION = "2025-06-17"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
TZ_URL = "https://api.open-meteo.com/v1/forecast"
MAX_PLACES = 10                   # one request: at most this many places
DETAILS_TTL = 7 * 86400           # what OpenStreetMap says about a place: a week
RATINGS_TTL = 86400               # Foursquare's: a day (in this server's memory only)
MISS_TTL = 900                    # nothing found (or a service didn't answer): asked again after 15 minutes
TIMEOUT = 12

DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
KINDS = ("food", "cafe", "bar", "shop", "museum", "sight", "park", "beach", "hotel", "transport", "health", "school",
         "worship", "other")


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def overpass_url() -> str:
    return _env("GINK_OVERPASS_URL") or OVERPASS_URL


def fsq_key() -> str:
    return _env("GINK_FOURSQUARE_KEY")


# =====================================================================================================================
# Opening hours (OpenStreetMap's opening_hours): the common forms, read exactly; anything else is "unknown"
# =====================================================================================================================
_UNSUPPORTED = re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|week|easter|sunrise|sunset|dawn|dusk|"
                          r"SH)\b|\b\d{4}\b|\[|\bunknown\b", re.I)
_TOKEN = re.compile(r"\s*(?:(?P<days>(?:mo|tu|we|th|fr|sa|su)(?:\s*-\s*(?:mo|tu|we|th|fr|sa|su))?)(?![a-z])|"
                    r"(?P<ph>ph)(?![a-z])|"
                    r"(?P<span>\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}(?P<plus>\+)?)|"
                    r"(?P<openend>\d{1,2}:\d{2}\+)|"
                    r"(?P<off>off|closed)(?![a-z])|(?P<on>open)(?![a-z])|(?P<all>24/7)|(?P<comma>,)|(?P<colon>:))", re.I)


def _normalise_hours(text: str) -> str:
    t = unicodedata.normalize("NFKC", str(text or "")).strip()
    t = re.sub(r"[‐-―−]", "-", t)                      # dashes of every kind
    t = re.sub(r'"[^"]*"', " ", t)                                     # comments
    t = re.sub(r"\b(\d{1,2})\s*[hH]\s*(\d{2})\b", r"\1:\2", t)        # 8h30 -> 8:30
    t = re.sub(r"\b(\d{1,2})\s*[hH](?![a-zA-Z])", r"\1:00", t)        # 8h -> 8:00
    t = re.sub(r"(?<=\d)\s*(?:to|à|a)\s*(?=\d)", "-", t)               # 8:00 to 18:00
    return " ".join(t.split())


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def parse_hours(text: str) -> Optional[list]:
    """OpenStreetMap opening hours -> [[[start, end], ...] for Monday ... Sunday] in minutes from midnight (an end past
    1440 runs into the next day: "18:00-02:00" is [1080, 1560]); None when it can't be read exactly. Rules separated by
    ";" replace earlier ones for the days they name; "," before a new day adds to them; public holidays (PH) are left
    out (no one knows today's holidays here)."""
    t = _normalise_hours(text)
    if not t or len(t) > 400:
        return None
    if re.fullmatch(r"24/7(?:\s*open)?", t, re.I):
        return [[[0, 1440]] for _ in range(7)]
    if _UNSUPPORTED.search(t):
        return None
    week: list = [[] for _ in range(7)]
    touched = False
    for rule in re.split(r";|\|\|", t):
        rule = rule.strip()
        if not rule:
            continue
        pos, days, ph, spans, mode, additive, prev = 0, None, False, [], None, False, ""

        def flush():
            nonlocal touched
            if ph and days is None:                      # a rule only for public holidays: left out
                return True
            chosen = list(range(7)) if days is None else sorted(days)
            if mode == "off":
                for d in chosen:
                    week[d] = []
            elif spans:
                for d in chosen:
                    week[d] = (week[d] + [list(s) for s in spans]) if additive else [list(s) for s in spans]
            elif mode == "open":
                for d in chosen:
                    week[d] = [[0, 1440]]
            else:
                return False                             # days with no hours: can't tell
            touched = True
            return True

        while pos < len(rule):
            m = _TOKEN.match(rule, pos)
            if not m or m.end() == pos:
                return None                              # something this reader doesn't know: unknown, not guessed
            pos = m.end()
            if m.group("days"):
                if prev == "comma" and (spans or mode):     # ", Sa 09:00-12:00": another rule, added to these days
                    if not flush():
                        return None
                    days, ph, spans, mode, additive = None, False, [], None, True
                a, _, b = m.group("days").replace(" ", "").partition("-")
                i = [x.lower() for x in DAYS].index(a.lower())
                j = [x.lower() for x in DAYS].index(b.lower()) if b else i
                days = set(days or ())
                k = i
                while True:
                    days.add(k)
                    if k == j:
                        break
                    k = (k + 1) % 7
                prev = "days"
            elif m.group("ph"):
                ph, prev = True, "days"
            elif m.group("span"):
                if m.group("plus"):
                    return None                          # "18:00-22:00+": open end, can't tell
                a, b = [x.strip() for x in m.group("span").split("-")]
                s, e = _minutes(a), _minutes(b)
                if s > 1440 or e > 2880 or int(a.split(":")[1]) > 59 or int(b.split(":")[1]) > 59:
                    return None
                if e <= s:
                    e += 1440                            # past midnight
                spans.append((s, e))
                prev = "span"
            elif m.group("openend"):
                return None
            elif m.group("off"):
                mode, prev = "off", "mode"
            elif m.group("on"):
                mode, prev = "open", "mode"
            elif m.group("all"):
                spans, prev = [(0, 1440)], "span"
            elif m.group("comma"):
                prev = "comma"
            elif m.group("colon"):
                prev = "colon"                           # "Mo-Fr: 08:00-17:00"
        if days is None and not spans and mode is None and not ph:
            return None
        if not flush():
            return None
    if not touched:
        return None
    return [sorted(d) for d in week]


def _fmt(minutes: int) -> str:
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def open_state(week: list, local) -> dict:
    """Open now? local: the place's own local time (a datetime). -> {"open": bool, "closes": "22:00" | None (open
    around the clock), "opens": "08:00", "opens_day": 0-6 (Monday first) | None, "text": "Open · closes 22:00"}."""
    if not week or len(week) != 7:
        return {"open": None, "text": ""}
    d, now = local.weekday(), local.hour * 60 + local.minute
    ends = None
    for s, e in week[d]:
        if s <= now < e:
            ends = e
    for s, e in week[(d - 1) % 7]:
        if e > 1440 and now < e - 1440:
            ends = max(ends or 0, e - 1440)
    if ends is not None:
        day, end, hops = d, ends, 0
        while end >= 1440 and hops < 7:              # open past midnight into the next day's hours: keep going
            nxt = (day + 1) % 7
            more = [e2 for s2, e2 in week[nxt] if s2 <= end - 1440]
            if not more:
                break
            day, end, hops = nxt, max(more), hops + 1
        if hops >= 7:
            return {"open": True, "closes": None, "opens": None, "opens_day": None, "text": "Open 24 hours"}
        return {"open": True, "closes": _fmt(end), "opens": None, "opens_day": None, "text": f"Open · closes {_fmt(end)}"}
    for k in range(8):
        day = (d + k) % 7
        for s, _e in sorted(week[day]):
            if k == 0 and s <= now:
                continue
            when = _fmt(s) if k == 0 else f"{DAY_NAMES[day][:3]} {_fmt(s)}"
            if k == 1:
                when = f"tomorrow {_fmt(s)}"
            return {"open": False, "closes": None, "opens": _fmt(s), "opens_day": day, "text": f"Closed · opens {when}"}
    return {"open": False, "closes": None, "opens": None, "opens_day": None, "text": "Closed"}


def hours_lines(week: list) -> list:
    """["Monday: 08:00–12:00, 14:00–18:00", "Sunday: Closed", ...] for a place's details."""
    out = []
    for i, spans in enumerate(week or []):
        if spans == [[0, 1440]]:
            out.append(f"{DAY_NAMES[i]}: Open 24 hours")
        elif spans:
            out.append(f"{DAY_NAMES[i]}: " + ", ".join(f"{_fmt(s)}–{_fmt(e)}" for s, e in spans))
        else:
            out.append(f"{DAY_NAMES[i]}: Closed")
    return out


# =====================================================================================================================
# What kind of place (OpenStreetMap's tags -> Gink's kinds, and a word people use)
# =====================================================================================================================
_TAG_KINDS = (
    ("amenity", {"restaurant": ("food", "Restaurant"), "fast_food": ("food", "Fast food"), "food_court": ("food", "Food court"),
                 "cafe": ("cafe", "Café"), "ice_cream": ("cafe", "Ice cream"), "bar": ("bar", "Bar"), "pub": ("bar", "Pub"),
                 "biergarten": ("bar", "Beer garden"), "nightclub": ("bar", "Nightclub"), "hospital": ("health", "Hospital"),
                 "clinic": ("health", "Clinic"), "doctors": ("health", "Doctor"), "dentist": ("health", "Dentist"),
                 "pharmacy": ("health", "Pharmacy"), "school": ("school", "School"), "university": ("school", "University"),
                 "college": ("school", "College"), "kindergarten": ("school", "Kindergarten"), "library": ("school", "Library"),
                 "place_of_worship": ("worship", "Place of worship"), "bus_station": ("transport", "Bus station"),
                 "ferry_terminal": ("transport", "Ferry terminal"), "taxi": ("transport", "Taxi stand"),
                 "marketplace": ("shop", "Market"), "bank": ("other", "Bank"), "atm": ("other", "ATM"),
                 "bureau_de_change": ("other", "Currency exchange"), "money_transfer": ("other", "Money transfer"),
                 "fuel": ("other", "Fuel station"), "cinema": ("sight", "Cinema"), "theatre": ("sight", "Theatre"),
                 "arts_centre": ("museum", "Arts centre"), "post_office": ("other", "Post office"), "townhall": ("sight", "Town hall"),
                 "police": ("other", "Police")}),
    ("tourism", {"hotel": ("hotel", "Hotel"), "guest_house": ("hotel", "Guest house"), "hostel": ("hotel", "Hostel"),
                 "motel": ("hotel", "Motel"), "apartment": ("hotel", "Apartment"), "camp_site": ("hotel", "Campsite"),
                 "museum": ("museum", "Museum"), "gallery": ("museum", "Gallery"), "aquarium": ("museum", "Aquarium"),
                 "attraction": ("sight", "Attraction"), "viewpoint": ("sight", "Viewpoint"), "artwork": ("sight", "Artwork"),
                 "zoo": ("park", "Zoo"), "theme_park": ("park", "Theme park"), "information": ("other", "Tourist information")}),
    ("shop", {"supermarket": ("shop", "Supermarket"), "convenience": ("shop", "Convenience store"), "bakery": ("cafe", "Bakery"),
              "pastry": ("cafe", "Pastry shop"), "coffee": ("cafe", "Coffee shop"), "clothes": ("shop", "Clothes shop"),
              "mall": ("shop", "Shopping mall"), "department_store": ("shop", "Department store"),
              "mobile_phone": ("shop", "Phone shop"), "hairdresser": ("shop", "Hairdresser"), "beauty": ("shop", "Beauty salon"),
              "butcher": ("shop", "Butcher"), "greengrocer": ("shop", "Greengrocer"), "books": ("shop", "Bookshop"),
              "electronics": ("shop", "Electronics shop"), "hardware": ("shop", "Hardware shop"), "tailor": ("shop", "Tailor"),
              "general": ("shop", "General store"), "variety_store": ("shop", "Variety store")}),
    ("leisure", {"park": ("park", "Park"), "garden": ("park", "Garden"), "nature_reserve": ("park", "Nature reserve"),
                 "beach_resort": ("beach", "Beach resort"), "stadium": ("sight", "Stadium"), "playground": ("park", "Playground"),
                 "sports_centre": ("other", "Sports centre"), "fitness_centre": ("other", "Gym")}),
    ("natural", {"beach": ("beach", "Beach")}),
    ("historic", {"monument": ("sight", "Monument"), "memorial": ("sight", "Memorial"), "castle": ("sight", "Castle"),
                  "fort": ("sight", "Fort"), "ruins": ("sight", "Ruins")}),
    ("railway", {"station": ("transport", "Train station"), "halt": ("transport", "Train stop")}),
    ("public_transport", {"station": ("transport", "Station")}),
    ("aeroway", {"aerodrome": ("transport", "Airport"), "terminal": ("transport", "Airport terminal")}),
)
_ANY_VALUE = {"shop": ("shop", "Shop"), "historic": ("sight", "Historic site"), "healthcare": ("health", "Health care"),
              "craft": ("shop", "Workshop"), "office": ("other", "Office"), "tourism": ("sight", "Place to visit"),
              "amenity": ("other", "")}
_WORSHIP = {"muslim": "Mosque", "christian": "Church", "jewish": "Synagogue", "buddhist": "Temple", "hindu": "Temple"}
POI_KEYS = ("amenity", "shop", "tourism", "leisure", "historic", "railway", "public_transport", "aeroway", "healthcare",
            "office", "craft", "natural")


def _humanise(value: str) -> str:
    v = str(value or "").split(";")[0].strip().replace("_", " ")
    return v[:1].upper() + v[1:] if re.fullmatch(r"[A-Za-z ]{2,30}", v) else ""


def kind_of(tags: dict) -> tuple:
    """("bar", "Bar") from OpenStreetMap's tags; ("other", "") when it isn't a place people visit."""
    tags = tags or {}
    for key, table in _TAG_KINDS:
        v = str(tags.get(key) or "")
        if v in table:
            kind, label = table[v]
            if v == "place_of_worship":
                label = _WORSHIP.get(str(tags.get("religion") or ""), label)
            return kind, label
    for key, (kind, label) in _ANY_VALUE.items():
        v = str(tags.get(key) or "")
        if v and v not in ("no", "yes" if key != "historic" else "\0"):
            word = _humanise(v)
            if key == "shop" and word:
                return kind, word if word.lower().endswith(("shop", "store", "market")) else f"{word} shop"
            if key == "amenity":
                return ("other", word) if word else ("other", "")
            return kind, label if not word or key in ("historic", "healthcare", "office", "craft", "tourism") else word
    return "other", ""


def _address(tags: dict) -> str:
    t = tags or {}
    if t.get("addr:full"):
        return str(t["addr:full"])[:200]
    street = " ".join(x for x in (str(t.get("addr:housenumber") or "").strip(), str(t.get("addr:street") or "").strip()) if x)
    place = str(t.get("addr:suburb") or t.get("addr:city") or t.get("addr:place") or "").strip()
    return ", ".join(x for x in (street, place) if x)[:200]


def _url(value) -> str:
    v = str(value or "").strip().split(";")[0].strip()
    if v and not re.match(r"https?://", v, re.I) and re.fullmatch(r"(www\.)?[\w-]+(\.[\w-]+)+(/\S*)?", v):
        v = "https://" + v
    return v[:300] if re.match(r"https?://[^\s<>\"']+$", v, re.I) else ""


def _phone(value) -> str:
    v = str(value or "").split(";")[0].strip()
    return v[:40] if re.fullmatch(r"[+()\d][\d\s().-]{5,38}", v) else ""


def from_osm(el: dict) -> dict:
    """One OpenStreetMap element (from Overpass) -> the details Gink shows."""
    tags = el.get("tags") or {}
    kind, label = kind_of(tags)
    c = el.get("center") or {}
    lat, lon = el.get("lat", c.get("lat")), el.get("lon", c.get("lon"))
    hours_text = str(tags.get("opening_hours") or "").strip()[:300]
    out = {"name": str(tags.get("name") or "").strip()[:120], "kind": kind, "label": label,
           "osm": f"{el.get('type', 'node')}/{el.get('id')}", "address": _address(tags),
           "phone": _phone(tags.get("phone") or tags.get("contact:phone")),
           "website": _url(tags.get("website") or tags.get("contact:website") or tags.get("url")),
           "hours": hours_text, "week": parse_hours(hours_text) if hours_text else None,
           "cuisine": ", ".join(_humanise(c) for c in str(tags.get("cuisine") or "").split(";") if _humanise(c))[:120],
           "wheelchair": str(tags.get("wheelchair") or "") if tags.get("wheelchair") in ("yes", "limited", "no") else "",
           "wikidata": str(tags.get("wikidata") or "") if re.fullmatch(r"Q\d{1,12}", str(tags.get("wikidata") or "")) else "",
           "commons": _commons_file(tags.get("wikimedia_commons")) or _commons_file(tags.get("image"))}
    if lat is not None and lon is not None:
        out["lat"], out["lon"] = round(float(lat), 6), round(float(lon), 6)
    return out


def _commons_file(value) -> str:
    """"File:Pikine station.jpg" from a wikimedia_commons or image tag (a Commons file only, never a category)."""
    v = urllib.parse.unquote(str(value or "").strip())
    m = re.search(r"(?:^|/wiki/|commons\.wikimedia\.org/wiki/)(File:[^#?|]{3,240}\.(?:jpe?g|png|webp|tiff?|gif))", v, re.I)
    if m:
        return m.group(1).replace("_", " ")
    m = re.search(r"upload\.wikimedia\.org/wikipedia/commons/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/?#]{3,240}\.(?:jpe?g|png|webp))", v, re.I)
    return ("File:" + m.group(1).replace("_", " ")) if m else ""


# =====================================================================================================================
# Which place is it: the name, near the spot
# =====================================================================================================================
_GENERIC = {"restaurant", "resto", "bar", "cafe", "the", "le", "la", "les", "l", "chez", "de", "du", "des", "d", "et", "and",
            "of", "snack", "hotel", "maquis", "dibiterie", "boutique", "shop", "store", "station"}


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    return " ".join(re.findall(r"[a-z0-9]+", t))


def similar(a: str, b: str) -> float:
    """0..1: how alike two place names are ("Chez VAM" ~ "Chez Vam", "Gare de Pikine" ~ "Pikine station")."""
    x, y = _norm(a), _norm(b)
    if not x or not y:
        return 0.0
    if x == y:
        return 1.0
    wx, wy = set(x.split()), set(y.split())
    cx, cy = (wx - _GENERIC) or wx, (wy - _GENERIC) or wy
    jaccard = len(cx & cy) / len(cx | cy)
    ratio = difflib.SequenceMatcher(None, x, y).ratio()
    inside = 0.9 if (len(x) >= 4 and f" {x} " in f" {y} ") or (len(y) >= 4 and f" {y} " in f" {x} ") else 0.0
    return max(jaccard, ratio, inside)


def distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Metres between two points."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371000 * 2 * math.asin(min(1.0, math.sqrt(a)))


def match(name: str, lat: float, lon: float, elements: list, radius: float = 250) -> Optional[dict]:
    """The element named like this place within `radius` metres (the most alike, then the nearest) -- or None."""
    best = None
    for el in elements or []:
        tags = el.get("tags") or {}
        c = el.get("center") or {}
        elat, elon = el.get("lat", c.get("lat")), el.get("lon", c.get("lon"))
        if elat is None or elon is None:
            continue
        far = distance(lat, lon, float(elat), float(elon))
        if far > radius:
            continue
        names = [tags.get("name")] + [v for k, v in tags.items() if k.startswith(("name:", "alt_name", "old_name", "brand"))]
        score = max((similar(name, n) for n in names if n), default=0.0)
        if score >= 0.72 or (score >= 0.6 and far <= 60):
            rank = (round(score, 2), -far)
            if best is None or rank > best[0]:
                best = (rank, el)
    return best[1] if best else None


# =====================================================================================================================
# Asking OpenStreetMap (Overpass)
# =====================================================================================================================
_POI_FILTER = '[~"^(' + "|".join(POI_KEYS) + ')$"~"."]'
_REF = re.compile(r"^(?:osm:)?(node|way|relation)/(\d{1,12})$")


def details_query(places: list, radius: int = 250) -> str:
    """One Overpass query for a whole map: the places Gink knows by id, and the named places around the others."""
    ids = {"node": [], "way": [], "relation": []}
    parts = []
    for p in places:
        m = _REF.match(str(p.get("ref") or p.get("osm") or ""))
        if m:
            ids[m.group(1)].append(m.group(2))
        else:
            parts.append(f'nwr(around:{int(radius)},{float(p["lat"]):.6f},{float(p["lon"]):.6f})["name"]{_POI_FILTER};')
    for kind, numbers in ids.items():
        if numbers:
            parts.append(f"{kind}(id:{','.join(sorted(set(numbers)))});")
    return f"[out:json][timeout:15];({''.join(parts)});out tags center 500;"


NEARBY = {
    "food": (("amenity", "restaurant|fast_food|food_court"),),
    "cafe": (("amenity", "cafe|ice_cream"), ("shop", "bakery|pastry|coffee")),
    "bar": (("amenity", "bar|pub|nightclub|biergarten"),),
    "shop": (("shop", "supermarket|convenience|mall|department_store|general|variety_store|clothes"), ("amenity", "marketplace")),
    "market": (("amenity", "marketplace"), ("shop", "supermarket|greengrocer")),
    "museum": (("tourism", "museum|gallery|aquarium"), ("amenity", "arts_centre")),
    "sight": (("tourism", "attraction|viewpoint|artwork|museum"), ("historic", "monument|memorial|castle|fort|ruins|building")),
    "park": (("leisure", "park|garden|nature_reserve"), ("tourism", "zoo|theme_park")),
    "beach": (("natural", "beach"), ("leisure", "beach_resort")),
    "hotel": (("tourism", "hotel|guest_house|hostel|motel|apartment"),),
    "transport": (("railway", "station|halt"), ("public_transport", "station"), ("amenity", "bus_station|ferry_terminal"),
                  ("aeroway", "aerodrome")),
    "health": (("amenity", "hospital|clinic|doctors|dentist|pharmacy"),),
    "pharmacy": (("amenity", "pharmacy"), ("healthcare", "pharmacy")),
    "hospital": (("amenity", "hospital|clinic"), ("healthcare", "hospital|clinic")),
    "school": (("amenity", "school|university|college|kindergarten"),),
    "worship": (("amenity", "place_of_worship"),),
    "money": (("amenity", "bank|atm|bureau_de_change|money_transfer"),),
    "fuel": (("amenity", "fuel"),),
}


def nearby_query(lat: float, lon: float, kind: str, radius: int = 1500, most: int = 120) -> str:
    filters = NEARBY.get(kind) or NEARBY["sight"]
    parts = "".join(f'nwr(around:{int(radius)},{lat:.6f},{lon:.6f})["name"]["{k}"~"^({v})$"];' for k, v in filters)
    return f"[out:json][timeout:15];({parts});out tags center {int(most)};"


async def overpass(client, query: str) -> Optional[list]:
    """The elements Overpass found -- or None when it didn't answer (busy, slow, offline)."""
    try:
        r = await client.post(overpass_url(), data={"data": query}, headers={"User-Agent": UA}, timeout=TIMEOUT)
        if r.status_code != 200:
            return None
        return list((r.json() or {}).get("elements") or [])
    except Exception:
        return None


# =====================================================================================================================
# Foursquare (only when the server's owner set GINK_FOURSQUARE_KEY): ratings, hours and photos
# =====================================================================================================================
FSQ_FIELDS = "fsq_place_id,name,latitude,longitude,categories,location,tel,website,rating,stats,hours,photos,link"
_FSQ_PHOTO = re.compile(r"^https://fastly\.4sqi\.net/img/general/$")
_FSQ_SUFFIX = re.compile(r"^/[A-Za-z0-9_.-]{4,200}\.(?:jpg|jpeg|png)$")


def _fsq_headers(key: str) -> dict:
    return {"Authorization": f"Bearer {key}", "X-Places-Api-Version": FSQ_VERSION, "Accept": "application/json",
            "User-Agent": UA}


def fsq_week(regular: list) -> Optional[list]:
    """Foursquare's hours ([{"day": 1-7, "open": "0900", "close": "1800"}]) -> the same week as parse_hours."""
    week: list = [[] for _ in range(7)]
    seen = False
    for r in regular or []:
        try:
            d, a, b = int(r.get("day")) - 1, str(r.get("open") or ""), str(r.get("close") or "").lstrip("+")
            s, e = int(a[:2]) * 60 + int(a[2:4]), int(b[:2]) * 60 + int(b[2:4])
        except (TypeError, ValueError):
            continue
        if not 0 <= d <= 6:
            continue
        if e <= s:
            e += 1440
        week[d].append([s, e])
        seen = True
    return [sorted(x) for x in week] if seen else None


def from_fsq(p: dict) -> dict:
    cats = p.get("categories") or []
    label = str((cats[0] or {}).get("name") or "")[:60] if cats else ""
    photo = ""
    for ph in p.get("photos") or []:
        prefix, suffix = str(ph.get("prefix") or ""), str(ph.get("suffix") or "")
        if _FSQ_PHOTO.match(prefix) and _FSQ_SUFFIX.match(suffix):
            photo = prefix + "400x400" + suffix
            break
    rating = p.get("rating")
    hours = p.get("hours") or {}
    out = {"name": str(p.get("name") or "")[:120], "label": label, "fsq": str(p.get("fsq_place_id") or "")[:40],
           "address": str((p.get("location") or {}).get("formatted_address") or "")[:200], "phone": _phone(p.get("tel")),
           "website": _url(p.get("website")), "photo_url": photo,
           "rating": round(float(rating), 1) if isinstance(rating, (int, float)) and 0 <= rating <= 10 else None,
           "ratings": int((p.get("stats") or {}).get("total_ratings") or 0) or None,
           "open_now": hours.get("open_now") if isinstance(hours.get("open_now"), bool) else None,
           "hours": str(hours.get("display") or "")[:200], "week": fsq_week(hours.get("regular"))}
    if p.get("latitude") is not None and p.get("longitude") is not None:
        out["lat"], out["lon"] = round(float(p["latitude"]), 6), round(float(p["longitude"]), 6)
    if out["fsq"]:
        out["link"] = "https://foursquare.com/v/" + urllib.parse.quote(out["fsq"])
    return out


async def fsq_search(client, key: str, lat: float, lon: float, query: str = "", radius: int = 300, limit: int = 5,
                     sort: str = "") -> Optional[list]:
    params = {"ll": f"{lat:.6f},{lon:.6f}", "radius": int(radius), "limit": int(limit), "fields": FSQ_FIELDS}
    if query:
        params["query"] = query[:80]
    if sort:
        params["sort"] = sort
    try:
        r = await client.get(FSQ_URL + "/places/search", params=params, headers=_fsq_headers(key), timeout=TIMEOUT)
        if r.status_code != 200:
            return None
        return [from_fsq(p) for p in (r.json() or {}).get("results") or []]
    except Exception:
        return None


# =====================================================================================================================
# Photos: Wikimedia Commons (the file the place's own tags name, its Wikidata picture, or one taken right there)
# =====================================================================================================================
def _plain(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", str(html or "")).split())[:120]


async def commons_info(client, files: list) -> dict:
    """{"File:X.jpg": {"thumb", "page", "credit"}} -- each file's picture (640 px wide) and who to thank, with its licence."""
    files = [f for f in dict.fromkeys(files) if f][:20]
    if not files:
        return {}
    out = {}
    try:
        r = await client.get(COMMONS_API, params={"action": "query", "format": "json", "formatversion": 2,
                                                  "titles": "|".join(files), "prop": "imageinfo",
                                                  "iiprop": "url|extmetadata", "iiurlwidth": 640,
                                                  "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl"},
                             headers={"User-Agent": UA}, timeout=TIMEOUT)
        pages = ((r.json() or {}).get("query") or {}).get("pages") or [] if r.status_code == 200 else []
    except Exception:
        return {}
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        thumb = str(info.get("thumburl") or "")
        if not thumb.startswith("https://upload.wikimedia.org/"):
            continue
        meta = info.get("extmetadata") or {}
        artist = _plain((meta.get("Artist") or {}).get("value"))
        licence = _plain((meta.get("LicenseShortName") or {}).get("value"))
        out[str(p.get("title") or "")] = {"thumb": thumb, "page": str(info.get("descriptionurl") or "")[:400],
                                          "credit": ", ".join(x for x in (artist, licence) if x) or "Wikimedia Commons",
                                          "licence_url": str((meta.get("LicenseUrl") or {}).get("value") or "")[:200]}
    return out


async def wikidata_files(client, qids: list) -> dict:
    """{"Q123": "File:X.jpg"}: each item's own picture (Wikidata's "image", P18)."""
    qids = [q for q in dict.fromkeys(qids) if re.fullmatch(r"Q\d{1,12}", q or "")][:20]
    if not qids:
        return {}
    try:
        r = await client.get(WIKIDATA_API, params={"action": "wbgetentities", "ids": "|".join(qids), "props": "claims",
                                                   "format": "json"}, headers={"User-Agent": UA}, timeout=TIMEOUT)
        ents = (r.json() or {}).get("entities") or {} if r.status_code == 200 else {}
    except Exception:
        return {}
    out = {}
    for q, e in ents.items():
        for claim in ((e or {}).get("claims") or {}).get("P18") or []:
            v = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
            if isinstance(v, str) and v:
                out[q] = "File:" + v
                break
    return out


async def commons_near(client, name: str, lat: float, lon: float, radius: int = 150) -> str:
    """A photo taken right at this place whose file name has the place's name in it ("File:Gare de Pikine.jpg")."""
    try:
        r = await client.get(COMMONS_API, params={"action": "query", "format": "json", "list": "geosearch",
                                                  "gscoord": f"{lat}|{lon}", "gsradius": int(radius), "gslimit": 30,
                                                  "gsnamespace": 6}, headers={"User-Agent": UA}, timeout=TIMEOUT)
        hits = ((r.json() or {}).get("query") or {}).get("geosearch") or [] if r.status_code == 200 else []
    except Exception:
        return ""
    want = set(_norm(name).split()) - _GENERIC
    best = None
    for h in hits:
        title = str(h.get("title") or "")
        if not re.search(r"\.(jpe?g|png|webp)$", title, re.I):
            continue
        words = set(_norm(re.sub(r"^File:|\.\w+$", "", title)).split())
        both = len(want & words)
        if want and both and both / len(want) >= 0.5:
            rank = (both, -float(h.get("dist") or 0))
            if best is None or rank > best[0]:
                best = (rank, title)
    return best[1] if best else ""


# =====================================================================================================================
# The place's local time (for "open now"): Open-Meteo knows the time zone of any point
# =====================================================================================================================
_TZ_CACHE: dict = {}


async def utc_offset(client, lat: float, lon: float) -> Optional[int]:
    """Minutes ahead of UTC at this point right now; None when it couldn't be found out."""
    key = (round(lat, 1), round(lon, 1))
    hit = _TZ_CACHE.get(key)
    if hit and time.time() - hit[1] < 30 * 86400:
        return hit[0]
    try:
        r = await client.get(TZ_URL, params={"latitude": f"{lat:.3f}", "longitude": f"{lon:.3f}", "timezone": "auto",
                                             "forecast_days": 1, "current": "is_day"}, timeout=8)
        j = r.json() if r.status_code == 200 else {}
        tz = str(j.get("timezone") or "")
        if tz:
            try:
                from zoneinfo import ZoneInfo
                import datetime as _dt
                off = int(_dt.datetime.now(ZoneInfo(tz)).utcoffset().total_seconds() // 60)
            except Exception:
                off = int(j.get("utc_offset_seconds") or 0) // 60
        elif "utc_offset_seconds" in j:
            off = int(j["utc_offset_seconds"]) // 60
        else:
            return None
    except Exception:
        return None
    _TZ_CACHE[key] = (off, time.time())
    while len(_TZ_CACHE) > 4000:
        _TZ_CACHE.pop(next(iter(_TZ_CACHE)))
    return off


def local_time(offset_minutes: int, now: Optional[float] = None):
    import datetime as _dt
    t = _dt.datetime.fromtimestamp(now if now is not None else time.time(), _dt.timezone.utc)
    return (t + _dt.timedelta(minutes=offset_minutes)).replace(tzinfo=None)


# =====================================================================================================================
# Everything about a map's places, in one go
# =====================================================================================================================
_DETAILS: dict = {}        # key -> (result, time, ttl)


def _key(p: dict) -> tuple:
    return (_norm(p.get("name"))[:80], round(float(p["lat"]), 4), round(float(p["lon"]), 4), str(p.get("ref") or ""))


def _remember(key, value, ttl):
    _DETAILS[key] = (value, time.time(), ttl)
    while len(_DETAILS) > 6000:
        _DETAILS.pop(next(iter(_DETAILS)))


def clean_places(raw) -> list:
    """The places asked about: {"name", "lat", "lon", "ref"?, "category"?} (at most MAX_PLACES; the rest left out)."""
    out = []
    for p in raw if isinstance(raw, list) else []:
        if not isinstance(p, dict):
            continue
        name = " ".join(str(p.get("name") or "").split())[:120]
        try:
            lat, lon = float(p.get("lat")), float(p.get("lon", p.get("lng")))
        except (TypeError, ValueError):
            continue
        if len(name) < 2 or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        ref = str(p.get("ref") or p.get("osm") or p.get("fsq") or "").strip()[:60]
        if ref and not (_REF.match(ref) or re.fullmatch(r"fsq:[A-Za-z0-9]{8,40}", ref)):
            ref = ""
        out.append({"name": name, "lat": lat, "lon": lon, "ref": ref,
                    "category": str(p.get("category") or "")[:20]})
        if len(out) >= MAX_PLACES:
            break
    return out


async def details(places: list, client, photo_key=None, wikipedia=None, now: Optional[float] = None) -> list:
    """Everything found about each place (in the same order). photo_key(thumb_url) -> the key Gink's server shows
    the picture by (/place/img/{key}); wikipedia(name, lat, lon) -> {"file"?, "key", "page"} or None (the article's
    picture). Each result: {"name", "found", "kind", "label", "lat"?, "lon"? (where OpenStreetMap has it), "rating",
    "rating_scale", "ratings", "rating_source", "hours", "week", "utc_offset", "open_now", "open_text", "address",
    "phone", "website", "cuisine", "photo", "photo_credit", "photo_page", "links": {"osm", "foursquare"}, "sources"}."""
    places = clean_places(places)
    results: list = [None] * len(places)
    todo = []
    for i, p in enumerate(places):
        hit = _DETAILS.get(_key(p))
        if hit and time.time() - hit[1] < hit[2]:
            results[i] = dict(hit[0])
        else:
            todo.append(i)
    if todo:
        found = await _look_up([places[i] for i in todo], client, photo_key, wikipedia)
        for i, r in zip(todo, found):
            results[i] = r
            ttl = (RATINGS_TTL if r.get("rating_source") else DETAILS_TTL) if r.get("found") else MISS_TTL
            _remember(_key(places[i]), dict(r), ttl)
    for r in results:                                   # "open now" is worked out at the moment of asking
        if r.get("week") and r.get("utc_offset") is not None:
            st = open_state(r["week"], local_time(r["utc_offset"], now))
            r["open_now"], r["open_text"] = st["open"], st["text"]
        elif r.get("fsq_open") is not None:
            r["open_now"], r["open_text"] = r["fsq_open"], "Open now" if r["fsq_open"] else "Closed now"
        else:
            r.setdefault("open_now", None)
            r.setdefault("open_text", "")
    return results


async def _look_up(places: list, client, photo_key, wikipedia) -> list:
    out = [{"name": p["name"], "found": False, "kind": "", "label": "", "rating": None, "rating_scale": None, "ratings": None,
            "rating_source": "", "hours": "", "week": None, "utc_offset": None, "address": "", "phone": "", "website": "",
            "cuisine": "", "photo": "", "photo_credit": "", "photo_page": "", "links": {}, "sources": []} for p in places]
    elements = await overpass(client, details_query(places))
    osm_ok = elements is not None
    for i, p in enumerate(places):
        el = None
        m = _REF.match(p["ref"]) if p["ref"] else None
        if m and elements:
            el = next((e for e in elements if e.get("type") == m.group(1) and str(e.get("id")) == m.group(2)), None)
        if el is None and elements:
            el = match(p["name"], p["lat"], p["lon"], elements)
        if el is None:
            continue
        d = from_osm(el)
        r = out[i]
        r.update({k: d[k] for k in ("kind", "label", "address", "phone", "website", "hours", "week", "cuisine") if d.get(k)})
        r["wheelchair"] = d.get("wheelchair", "")
        if "lat" in d:
            r["lat"], r["lon"] = d["lat"], d["lon"]
        r["links"]["osm"] = "https://www.openstreetmap.org/" + d["osm"]
        r["osm"] = d["osm"]
        r["found"] = True
        r["sources"].append("OpenStreetMap")
        r["_commons"], r["_wikidata"] = d.get("commons", ""), d.get("wikidata", "")
    key = fsq_key()
    if key:                                             # ratings, hours and photos -- the owner's own key
        async def one(i, p):
            hits = await fsq_search(client, key, p["lat"], p["lon"], p["name"], radius=300, limit=5)
            best = None
            for h in hits or []:
                if "lat" not in h:
                    continue
                score, far = similar(p["name"], h["name"]), distance(p["lat"], p["lon"], h["lat"], h["lon"])
                if score >= 0.72 and far <= 300 and (best is None or (score, -far) > best[0]):
                    best = ((score, -far), h)
            if not best:
                return
            h, r = best[1], out[i]
            if h["rating"] is not None:
                r.update(rating=h["rating"], rating_scale=10, ratings=h["ratings"], rating_source="Foursquare")
            for k in ("address", "phone", "website"):
                if h.get(k) and not r.get(k):
                    r[k] = h[k]
            if not r.get("label") and h.get("label"):
                r["label"] = h["label"]
            if h.get("week") and not r.get("week"):
                r["week"], r["hours"] = h["week"], h.get("hours") or r.get("hours", "")
            if h.get("open_now") is not None:
                r["fsq_open"] = h["open_now"]
            if h.get("photo_url"):
                r["_fsq_photo"] = h["photo_url"]
            if h.get("link"):
                r["links"]["foursquare"] = h["link"]
            r["found"] = True
            r["sources"].append("Foursquare")
        await asyncio.gather(*(one(i, p) for i, p in enumerate(places)))
    # photos: Foursquare's; else the file the place's tags name; else its Wikidata picture; else Wikipedia's article
    # picture; else a photo taken right there with its name
    qfiles = await wikidata_files(client, [r.get("_wikidata", "") for r in out if not r.get("_commons")])
    for r in out:
        if not r.get("_commons") and r.get("_wikidata") in qfiles:
            r["_commons"] = qfiles[r["_wikidata"]]
    if wikipedia is not None:
        async def article(i, p):
            r = out[i]
            if r.get("_commons") or r.get("_fsq_photo"):
                return
            try:
                info = await wikipedia(p["name"], p["lat"], p["lon"])
            except Exception:
                info = None
            if info:
                r["_wikipedia"] = info
                if info.get("file"):
                    r["_commons"] = info["file"]
        await asyncio.gather(*(article(i, p) for i, p in enumerate(places)))

    async def near(i, p):
        r = out[i]
        if r.get("_commons") or r.get("_fsq_photo") or r.get("_wikipedia"):
            return
        r["_commons"] = await commons_near(client, p["name"], r.get("lat", p["lat"]), r.get("lon", p["lon"]))
    await asyncio.gather(*(near(i, p) for i, p in enumerate(places)))
    infos = await commons_info(client, [r["_commons"] for r in out if r.get("_commons")])
    for r in out:
        info = infos.get(r.get("_commons", ""))
        if r.get("_fsq_photo"):
            r["photo"], r["photo_credit"] = r["_fsq_photo"], "Foursquare"
            r["photo_page"] = r["links"].get("foursquare", "")
        elif info and photo_key:
            k = photo_key(info["thumb"])
            if k:
                r["photo"], r["photo_credit"], r["photo_page"] = k, info["credit"], info["page"]
                r["sources"].append("Wikimedia Commons")
        elif r.get("_wikipedia") and r["_wikipedia"].get("key"):
            r["photo"], r["photo_credit"], r["photo_page"] = r["_wikipedia"]["key"], "Wikipedia", r["_wikipedia"].get("page", "")
            r["sources"].append("Wikipedia")
        if r["photo"]:
            r["found"] = True
    # the local time where the hours are
    need = [i for i, r in enumerate(out) if r.get("week")]
    if need:
        offs = await asyncio.gather(*(utc_offset(client, out[i].get("lat", places[i]["lat"]), out[i].get("lon", places[i]["lon"]))
                                      for i in need))
        for i, off in zip(need, offs):
            out[i]["utc_offset"] = off
    for r in out:
        for k in [k for k in r if k.startswith("_")]:
            r.pop(k, None)
        r["sources"] = list(dict.fromkeys(r["sources"]))
        if not osm_ok and not r["found"]:
            r["unavailable"] = True                      # OpenStreetMap didn't answer: asked again soon
    return out


# =====================================================================================================================
# Real places of a kind around a point
# =====================================================================================================================
def _notable(tags: dict) -> int:
    return (3 if tags.get("wikidata") else 0) + sum(1 for k in ("website", "contact:website", "opening_hours", "phone",
                                                                 "contact:phone", "cuisine", "addr:street") if tags.get(k))


async def nearby(lat: float, lon: float, kind: str, client, radius: int = 1500, limit: int = 8, order: str = "near",
                 words: str = "", now: Optional[float] = None) -> dict:
    """{"places": [{"name", "lat", "lon", "kind", "label", "ref", "distance", "address", "hours", "open_now", "open_text",
    "rating"?, ...}], "source": "OpenStreetMap" | "Foursquare", "radius"}. order: "near" (nearest first) or "notable"
    (the best-known first: in a whole town). Foursquare (when set up) ranks by its ratings."""
    kind = kind if kind in NEARBY else "sight"
    limit = max(1, min(int(limit or 8), MAX_PLACES))
    key = fsq_key()
    if key:
        found = await fsq_search(client, key, lat, lon, words or KIND_QUERY.get(kind, kind), radius=radius, limit=limit,
                                 sort="RATING" if order == "notable" else "RELEVANCE")
        if found:
            places = []
            for h in found:
                if "lat" not in h:
                    continue
                st = {"open": h.get("open_now"), "text": ""}
                if h.get("open_now") is not None:
                    st["text"] = "Open now" if h["open_now"] else "Closed now"
                places.append({"name": h["name"], "lat": h["lat"], "lon": h["lon"], "kind": MAP_KIND.get(kind, kind if kind in KINDS else "other"),
                               "label": h.get("label") or "", "ref": f"fsq:{h['fsq']}" if h.get("fsq") else "",
                               "distance": round(distance(lat, lon, h["lat"], h["lon"])), "address": h.get("address", ""),
                               "hours": h.get("hours", ""), "open_now": st["open"], "open_text": st["text"],
                               "rating": h.get("rating"), "rating_scale": 10 if h.get("rating") is not None else None,
                               "ratings": h.get("ratings"), "rating_source": "Foursquare" if h.get("rating") is not None else "",
                               "link": h.get("link", "")})
            return {"places": places[:limit], "source": "Foursquare", "radius": radius}
    elements = None
    for r in (radius, radius * 3):                       # few places this close: look a little further
        elements = await overpass(client, nearby_query(lat, lon, kind, r))
        if elements is None:
            return {"places": [], "source": "OpenStreetMap", "radius": r, "unavailable": True}
        if len([e for e in elements if (e.get("tags") or {}).get("name")]) >= 3 or r >= 8000:
            radius = r
            break
        radius = r
    seen, places = set(), []
    for el in elements or []:
        d = from_osm(el)
        if not d.get("name") or "lat" not in d:
            continue
        sig = (_norm(d["name"]), round(d["lat"], 3), round(d["lon"], 3))
        if sig in seen:
            continue
        seen.add(sig)
        far = distance(lat, lon, d["lat"], d["lon"])
        places.append((far, _notable(el.get("tags") or {}), d))
    if order == "notable":
        places.sort(key=lambda x: (-x[1], x[0]))
    else:
        places.sort(key=lambda x: x[0])
    out = []
    offset = None
    for far, _n, d in places[:limit]:
        item = {"name": d["name"], "lat": d["lat"], "lon": d["lon"], "kind": d["kind"], "label": d["label"],
                "ref": "osm:" + d["osm"], "distance": round(far), "address": d["address"], "hours": d["hours"],
                "phone": d["phone"], "website": d["website"], "cuisine": d["cuisine"], "open_now": None, "open_text": ""}
        if d.get("week"):
            if offset is None:
                offset = await utc_offset(client, lat, lon)
            if offset is not None:
                st = open_state(d["week"], local_time(offset, now))
                item["open_now"], item["open_text"] = st["open"], st["text"]
        out.append(item)
    return {"places": out, "source": "OpenStreetMap", "radius": radius}


# =====================================================================================================================
# "Bars near Pikine", "pharmacie à Guédiawaye", "where can I eat near me": what kind, and where
# =====================================================================================================================
_ASK_KINDS = (
    ("pharmacy", r"pharmac(?:y|ies|ie|ies)|chemists?|drugstores?"),
    ("hospital", r"hospitals?|h[oô]pitals?|clinics?|cliniques?|emergency rooms?|urgences"),
    ("bar", r"bars?|pubs?|night ?clubs?|nightlife|bo[iî]tes? de nuit|maquis|lounges?"),
    ("cafe", r"caf[eé]s?|coffee(?: shops?)?|bakery|bakeries|boulangeries?|p[aâ]tisseries?|tea ?rooms?"),
    ("food", r"restaurants?|places to eat|where (?:can i |to |do i )?eat|food|eateries|dibiteries?|fast ?food|restos?|"
             r"o[uù] manger|lunch|dinner|breakfast|brunch"),
    ("hotel", r"hotels?|h[oô]tels?|hostels?|guest ?houses?|places to stay|where to stay|auberges?|lodging|accommodation|"
              r"h[ée]bergements?|o[uù] dormir"),
    ("money", r"atms?|cash machines?|banks?|banques?|bureaux? de change|money (?:transfer|exchange)|distributeurs?"),
    ("fuel", r"(?:gas|petrol|fuel) stations?|stations?[- ]service|stations? essence"),
    ("market", r"markets?|march[ée]s?|supermarkets?|supermarch[ée]s?|grocer(?:y|ies)"),
    ("shop", r"shops?|stores?|shopping|malls?|boutiques?"),
    ("museum", r"museums?|mus[ée]es?|galler(?:y|ies)|galeries?"),
    ("park", r"parks?|parcs?|gardens?|jardins?|zoos?"),
    ("beach", r"beach(?:es)?|plages?"),
    ("worship", r"mosques?|mosqu[ée]es?|churches|church|[ée]glises?|temples?|cathedrals?|cath[ée]drales?"),
    ("school", r"schools?|[ée]coles?|universit(?:y|ies|[ée]s?)|lyc[ée]es?|colleges?"),
    ("transport", r"bus stations?|train stations?|gares?(?: routi[eè]res?)?|airports?|a[ée]roports?|ferr(?:y|ies)"),
    ("sight", r"things to (?:do|see)|sights?|attractions?|landmarks?|monuments?|places to (?:visit|see|go)|"
              r"what to (?:see|visit)|[àa] (?:voir|visiter)|tourist spots?"),
)
_ASK_KIND = [(k, re.compile(r"\b(?:" + rx + r")\b", re.I)) for k, rx in _ASK_KINDS]
_ASK_KIND_ANY = re.compile(r"(?:" + "|".join(rx for _k, rx in _ASK_KINDS) + r")", re.I)
KIND_WORDS = {"pharmacy": "pharmacies", "hospital": "hospitals and clinics", "bar": "bars", "cafe": "cafés and bakeries",
              "food": "places to eat", "hotel": "places to stay", "money": "banks and ATMs", "fuel": "fuel stations",
              "market": "markets and supermarkets", "shop": "shops", "museum": "museums and galleries", "park": "parks",
              "beach": "beaches", "worship": "places of worship", "school": "schools", "transport": "stations",
              "sight": "places to visit", "health": "health care"}
KIND_QUERY = {"pharmacy": "pharmacy", "hospital": "hospital", "bar": "bar", "cafe": "cafe", "food": "restaurant",
              "hotel": "hotel", "money": "bank", "fuel": "gas station", "market": "market", "shop": "shop",
              "museum": "museum", "park": "park", "beach": "beach", "worship": "place of worship", "school": "school",
              "transport": "station", "sight": "tourist attraction", "health": "clinic"}
# the kinds the map knows (its pins' colours and pictures) for each kind asked about
MAP_KIND = {"pharmacy": "health", "hospital": "health", "money": "other", "fuel": "other", "market": "shop"}
_NEAR_ME = re.compile(r"\b(?:near (?:me|here|us)|nearby|close (?:to me|by)|around (?:me|here)|in my (?:area|neighbou?rhood)|"
                      r"pr[eè]s de (?:moi|chez moi|nous)|[àa] proximit[ée]|autour de moi|dans (?:le|mon) quartier|"
                      r"(?:near|close to) (?:my )?(?:home|house|place))\b", re.I)
_NEAR_PLACE = re.compile(r"(?:\b(?:near|around|close to|in|at|within|nearest to|next to|pr[eè]s de|autour de|dans|vers|"
                         r"du c[oô]t[ée] de)|(?<![\w])[àÀ])\s+([^?!.;:\n]{2,80})", re.I)
_STOP_AT = re.compile(r"\s+(?:for|with|that|which|where|who|open|tonight|today|tomorrow|now|right now|please|this|these|"
                      r"pour|avec|qui|ce soir|aujourd'hui|maintenant|stp|svp)\b.*$", re.I)
_NOT_PLACES = {"i", "me", "my", "the", "a", "an", "gink", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
               "sunday", "today", "tomorrow", "tonight", "english", "french", "wolof", "town", "city", "the city", "the town",
               "centre", "center", "the centre", "the center", "area", "the area", "general", "time", "morning", "evening",
               "night", "the morning", "the evening", "the world", "world", "my area", "this area", "it", "there", "here",
               "case", "mind", "advance", "fact", "order", "total", "particular", "front", "person", "public", "detail",
               "the fridge", "fridge", "the house", "house", "home", "the kitchen", "kitchen", "bed", "school", "work"}
_BEST = re.compile(r"\b(best|top|good|great|nicest|famous|popular|recommend\w*|meilleur[es]*|bons?|bonnes?)\b", re.I)


def asked_for(text: str) -> Optional[dict]:
    """What a message asks for, when it's real places of a kind somewhere: {"kind", "where" (a place's name, or "" for
    near me), "near_me": bool, "best": bool, "words": the kind as said} -- or None."""
    t = " ".join(str(text or "").split())[:600]
    if len(t) < 5:
        return None
    kind, said = None, ""
    for k, rx in _ASK_KIND:
        m = rx.search(t)
        if m:
            kind, said = k, m.group(0)
            break
    if not kind:
        return None
    if _NEAR_ME.search(t):
        return {"kind": kind, "where": "", "near_me": True, "best": bool(_BEST.search(t)), "words": KIND_WORDS.get(kind, said)}
    for m in _NEAR_PLACE.finditer(t):
        where = _STOP_AT.sub("", m.group(1)).strip(" ,.-'\"")
        where = re.sub(r"^(?:the|de|du|des|la|le|les|d'|l')\s+", "", where, flags=re.I).strip(" ,")
        words = where.split()
        if not words or len(words) > 6 or where.lower() in _NOT_PLACES or words[0].lower() in _NOT_PLACES:
            continue
        if not re.search(r"[^\W\d_]", where) or _ASK_KIND_ANY.fullmatch(where):
            continue
        return {"kind": kind, "where": where[:80], "near_me": False, "best": bool(_BEST.search(t)),
                "words": KIND_WORDS.get(kind, said)}
    return None


def facts_note(found: dict, where: str, kind_words: str) -> str:
    """For the AI: the real places found, with what it must use from them."""
    places = found.get("places") or []
    src = found.get("source") or "OpenStreetMap"
    if not places:
        return (f"Gink looked for {kind_words} near {where} on {src} just now and found none listed there. Say so "
                "plainly; you may suggest how to find some (asking locally, a nearby bigger town), but don't make up "
                "places, names or addresses.")
    lines = []
    for i, p in enumerate(places, 1):
        bits = [p["name"], p.get("label") or p.get("kind") or "", f"lat {p['lat']:.6f}, lon {p['lon']:.6f}"]
        if p.get("ref"):
            bits.append(f'ref "{p["ref"]}"')
        if p.get("distance") is not None:
            far = p["distance"]
            bits.append(f"{far} m away" if far < 1000 else f"{far / 1000:.1f} km away")
        if p.get("rating") is not None:
            bits.append(f"rated {p['rating']}/10 on Foursquare ({p.get('ratings') or 'some'} ratings)")
        if p.get("open_text"):
            bits.append(p["open_text"] + (f" ({p['hours']})" if p.get("hours") else ""))
        elif p.get("hours"):
            bits.append(f"hours: {p['hours']}")
        for k in ("address", "cuisine", "phone"):
            if p.get(k):
                bits.append(f"{k}: {p[k]}")
        lines.append(f"{i}. " + " -- ".join(b for b in bits if b))
    return (f"Real places found just now on {src} -- {kind_words} near {where}, "
            f"{'best-known' if found.get('order') == 'notable' else 'nearest'} first. Use these: answer with them "
            "(you may add a short note on each from what's listed), and put them in the ```map block with their exact "
            "names, lat, lon and \"ref\". Don't add places that aren't listed unless you're sure they exist there, and "
            "never give a rating, opening hours or a phone number that isn't listed. Say the list comes from "
            f"{src} and may not include every place.\n" + "\n".join(lines))
