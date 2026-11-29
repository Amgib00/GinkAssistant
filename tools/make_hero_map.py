"""
Makes the pieces of the website's live hero map (0.1.166): vector tiles of central Zurich and the letters its labels
need, in website/assets/map/ -- from an OpenMapTiles .mbtiles file and the Noto Sans glyphs (openmaptiles/fonts):

    python tools/make_hero_map.py path/to/zurich.mbtiles path/to/fonts      # fonts: "Noto Sans Regular/0-255.pbf"...

Only what Gink's map style draws (services/map_style.py) is kept: the layers it uses, the fields it reads, the places
it would show, and of the letters only those in the area's labels. So the home page's map stays small and comes from
the website itself -- nothing from anyone else, not even Gink's server (privacy.html: the website loads nothing from
other companies). tools/build_website.py writes the style for these pieces (assets/map/style.json); the picture
(assets/hero-map.png) stays as the placeholder until the map is drawn, and for browsers that can't draw it.

Map data (c) OpenStreetMap contributors, ODbL; OpenMapTiles schema, CC-BY 4.0; letters from Noto Sans, SIL Open Font
License 1.1 (website/assets/map/OFL-Noto.txt).
"""
import gzip
import math
import os
import shutil
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from ginkassistant.services import map_style          # noqa: E402

OUT = os.path.join(ROOT, "website", "assets", "map")
AREA = (8.515, 47.360, 8.565, 47.385)          # west, south, east, north: the Kunsthaus to Haus Konstruktiv, and room to move
ZOOMS = (13, 14)                               # 13: the hero's own view (13.8); 14: closer (drawn up to 16.5)
FONTS = {"Noto Sans Regular": "regular", "Noto Sans Bold": "bold", "Noto Sans Italic": "italic"}
POI_RANK = 12                                  # places on the map from zoom 15: the better known ones in each part of town
LABEL_KEYS = ("name:en", "name_en", "name:latin", "name", "ref")


# ---------------------------------------------------------------- protocol buffers, just enough for tiles and glyphs
def _varint(b, i):
    out = shift = 0
    while True:
        c = b[i]
        i += 1
        out |= (c & 0x7F) << shift
        shift += 7
        if not c & 0x80:
            return out, i


def _fields(b):
    """(field number, wire type, value) for each field of a message: varints as ints, the rest as bytes."""
    i = 0
    while i < len(b):
        key, i = _varint(b, i)
        num, wire = key >> 3, key & 7
        if wire == 0:
            v, i = _varint(b, i)
        elif wire == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        elif wire == 5:
            v, i = b[i:i + 4], i + 4
        elif wire == 1:
            v, i = b[i:i + 8], i + 8
        else:
            raise ValueError(f"wire type {wire}")
        yield num, wire, v


def _enc_varint(n):
    out = bytearray()
    while True:
        c = n & 0x7F
        n >>= 7
        if n:
            out.append(c | 0x80)
        else:
            out.append(c)
            return bytes(out)


def _field(num, value):
    if isinstance(value, int):
        return _enc_varint(num << 3) + _enc_varint(value)
    return _enc_varint(num << 3 | 2) + _enc_varint(len(value)) + value


def _packed(nums):
    return b"".join(_enc_varint(n) for n in nums)


def _unpacked(b):
    out, i = [], 0
    while i < len(b):
        v, i = _varint(b, i)
        out.append(v)
    return out


def _value(raw):
    """A tile's Value message -> a Python value."""
    import struct
    for num, wire, v in _fields(raw):
        if num == 1:
            return v.decode("utf-8", "replace")
        if num == 2:
            return struct.unpack("<f", v)[0]
        if num == 3:
            return struct.unpack("<d", v)[0]
        if num == 4:
            return v - (1 << 64) if v >= 1 << 63 else v
        if num == 5:
            return v
        if num == 6:
            return (v >> 1) ^ -(v & 1)
        if num == 7:
            return bool(v)
    return None


# ---------------------------------------------------------------- what the style reads
def _style_needs():
    """The source layers Gink's style draws and the fields its expressions read."""
    st = map_style.style("light", "", "en")
    layers = {lay["source-layer"] for lay in st["layers"] if "source-layer" in lay}
    keys = set()

    def walk(x):
        if isinstance(x, list):
            if len(x) >= 2 and x[0] in ("get", "has", "!has") and isinstance(x[1], str):
                keys.add(x[1])
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            for y in x.values():
                walk(y)
    walk(st["layers"])
    return layers, keys


POI_HIDDEN = {"parking", "toilets", "atm", "drinking_water", "information", "entrance", "bicycle_parking",
              "bicycle_rental", "waste_basket", "bench", "fuel", "car", "post", "telephone"}


def _keep_feature(layer, props):
    if layer == "poi":
        if not props.get("name"):
            return False
        if props.get("class") == "railway":
            return True                                             # stations: their own layer, from zoom 12
        return props.get("class") not in POI_HIDDEN and (props.get("rank") or 99) <= POI_RANK
    return True


def _bbox(geom):
    """A feature's extent in tile units, from its drawing commands (MoveTo, LineTo, ClosePath)."""
    nums, i, x, y = _unpacked(geom), 0, 0, 0
    xs, ys = [], []
    while i < len(nums):
        cmd, count = nums[i] & 7, nums[i] >> 3
        i += 1
        if cmd in (1, 2):
            for _ in range(count):
                dx, dy = nums[i], nums[i + 1]
                x += (dx >> 1) ^ -(dx & 1)
                y += (dy >> 1) ^ -(dy & 1)
                xs.append(x)
                ys.append(y)
                i += 2
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def area_box(z, x, y, extent=4096, area=AREA, margin=0.02):
    """AREA in a tile's own units (a little more, for labels at its edge)."""
    west, south, east, north = area
    n = 2 ** z

    def px(lon, lat):
        lat_r = math.radians(lat)
        gx = (lon + 180) / 360 * n
        gy = (1 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2 * n
        return (gx - x) * extent, (gy - y) * extent
    x0, y0 = px(west, north)
    x1, y1 = px(east, south)
    pad = margin * extent
    return x0 - pad, y0 - pad, x1 + pad, y1 + pad


def slim_tile(raw, layers_used, keys_used, letters, box=None):
    """One vector tile with only what the style draws (and, given `box` in tile units, only what reaches it); the
    label letters it holds go into `letters`."""
    out = []
    for num, _, layer in _fields(raw):
        if num != 3:
            continue
        name, version, extent, feats, keys, values = "", 2, 4096, [], [], []
        for n2, _, v in _fields(layer):
            if n2 == 1:
                name = v.decode()
            elif n2 == 2:
                feats.append(v)
            elif n2 == 3:
                keys.append(v.decode())
            elif n2 == 4:
                values.append(v)
            elif n2 == 5:
                extent = v
            elif n2 == 15:
                version = v
        if name not in layers_used:
            continue
        new_keys, new_vals, kpos, vpos, kept = [], [], {}, {}, []
        for f in feats:
            fid, tags, gtype, geom = None, [], 0, b""
            for n3, _, v in _fields(f):
                if n3 == 1:
                    fid = v
                elif n3 == 2:
                    tags = _unpacked(v)
                elif n3 == 3:
                    gtype = v
                elif n3 == 4:
                    geom = v
            if box is not None:
                bb = _bbox(geom)
                if bb is None or bb[2] < box[0] or bb[0] > box[2] or bb[3] < box[1] or bb[1] > box[3]:
                    continue
            pairs = [(keys[tags[i]], values[tags[i + 1]]) for i in range(0, len(tags) - 1, 2)]
            props = {k: _value(v) for k, v in pairs}
            if not _keep_feature(name, props):
                continue
            new_tags = []
            for k, v in pairs:
                if k not in keys_used:
                    continue
                if k in LABEL_KEYS and isinstance(props[k], str):
                    letters.update(props[k])
                    letters.update(props[k].upper())
                if k not in kpos:
                    kpos[k] = len(new_keys)
                    new_keys.append(k)
                if v not in vpos:
                    vpos[v] = len(new_vals)
                    new_vals.append(v)
                new_tags += [kpos[k], vpos[v]]
            body = (_field(1, fid) if fid is not None else b"") + (_field(2, _packed(new_tags)) if new_tags else b"")
            kept.append(body + _field(3, gtype) + _field(4, geom))
        if not kept:
            continue
        lay = (_field(15, version) + _field(1, name.encode()) + b"".join(_field(2, f) for f in kept)
               + b"".join(_field(3, k.encode()) for k in new_keys) + b"".join(_field(4, v) for v in new_vals)
               + _field(5, extent))
        out.append(_field(3, lay))
    return b"".join(out)


def slim_glyphs(raw, wanted):
    """A glyph range (.pbf) with only the letters in `wanted` (code points)."""
    stacks = []
    for num, _, stack in _fields(raw):
        if num != 1:
            continue
        head, glyphs = b"", []
        for n2, _, v in _fields(stack):
            if n2 in (1, 2):
                head += _field(n2, v)
            elif n2 == 3:
                gid = next((g for n3, _, g in _fields(v) if n3 == 1), -1)
                if gid in wanted:
                    glyphs.append(_field(3, v))
        stacks.append(_field(1, head + b"".join(glyphs)))
    return b"".join(stacks)


# ---------------------------------------------------------------- the area's tiles
def tile_xy(lon, lat, z):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    lat_r = math.radians(lat)
    y = int((1 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2 * n)
    return x, y


def area_tiles(z, area=AREA):
    west, south, east, north = area
    x0, y0 = tile_xy(west, north, z)
    x1, y1 = tile_xy(east, south, z)
    return [(z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def main(mbtiles, fonts):
    layers_used, keys_used = _style_needs()
    db = sqlite3.connect(mbtiles)
    if os.path.isdir(os.path.join(OUT, "t")):
        shutil.rmtree(os.path.join(OUT, "t"))
    if os.path.isdir(os.path.join(OUT, "fonts")):
        shutil.rmtree(os.path.join(OUT, "fonts"))
    letters, total = set(" "), 0
    for z in ZOOMS:
        for z_, x, y in area_tiles(z):
            row = db.execute("SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
                             (z, x, (1 << z) - 1 - y)).fetchone()
            if not row:
                continue
            raw = row[0]
            raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
            data = slim_tile(raw, layers_used, keys_used, letters, area_box(z, x, y))
            path = os.path.join(OUT, "t", str(z), str(x), f"{y}.pbf")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            total += len(data)
            print(f"t/{z}/{x}/{y}.pbf  {len(raw):>8} -> {len(data):>7} bytes")
    wanted = {ord(c) for c in letters}
    for font, slug in FONTS.items():
        for start in sorted({cp // 256 * 256 for cp in wanted}):
            rng = f"{start}-{start + 255}"
            src = os.path.join(fonts, font, f"{rng}.pbf")
            if not os.path.exists(src):
                continue
            with open(src, "rb") as f:
                raw = f.read()
            raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
            data = slim_glyphs(raw, wanted)
            path = os.path.join(OUT, "fonts", slug, f"{rng}.pbf")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            total += len(data)
            print(f"fonts/{slug}/{rng}.pbf  {len(raw):>8} -> {len(data):>7} bytes")
    print(f"{len(wanted)} letters; {total} bytes in all -> {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
