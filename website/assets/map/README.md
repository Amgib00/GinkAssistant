# The home page's map

The map in the hero ("Saturday in Zurich") is a real vector map, drawn in the visitor's browser by MapLibre GL JS
(copied from `src/ginkassistant/services/web_app/vendor` into `_site/assets/vendor` when the site is built) in Gink's
own light style (`services/map_style.py`; `tools/build_website.py` writes `style.json` for these files). Everything
comes from this website, so it loads nothing from anyone else -- not even from Gink's server.

- `t/{z}/{x}/{y}.pbf`: vector tiles (OpenMapTiles schema) of central Zurich at zoom 13 and 14, cut down to what
  Gink's style draws. Map data &copy; OpenStreetMap contributors, available under the Open Database License
  (https://www.openstreetmap.org/copyright); OpenMapTiles schema, CC-BY 4.0 (https://openmaptiles.org).
- `fonts/{regular,bold,italic}/{range}.pbf`: the letters the area's labels use, from Noto Sans (SIL Open Font
  License 1.1, `OFL-Noto.txt`).

Made with `python tools/make_hero_map.py zurich.mbtiles fonts/` from an OpenMapTiles extract of Zurich (Planetiler)
and the glyphs of https://github.com/openmaptiles/fonts. The picture `assets/hero-map.png` is the same map; it shows
until this one is drawn, and stays for browsers that can't draw it (no WebGL 2) or visitors saving data.
