## Why

The owner showed Gink a full map: each place a pin with its rating, cards over the map with a photo, rating, kind and
whether the place is open now, and a grid of photos with what to do there -- and asked for "the full map,
cross-platform". Gink's maps today show numbered markers and cards under the map with a Wikipedia photo; answers about
"bars near Pikine" use places the AI remembers, which may be wrong or gone, and nothing says whether a place is open.

## What Changes

- Places with their details: what each place is, open now and its hours, address, phone, website and a photo with
  its credit -- from OpenStreetMap (Overpass), Wikimedia Commons, Wikipedia and Wikidata, in one request per map.
  Ratings only from a ratings source the server's owner sets up (Foursquare); never made up. Google's ratings can't
  be used: Google's terms allow its places data only on a Google map.
- The chat's map (apps and web app): rating or kind pins with names, cards over the map, a place's details on a
  second tap, a photo grid with what to do there, a night-blue dark map; "open now" worked out on the device from the
  place's hours and time zone, kept for offline and slow connections; Data saver leaves out the photos.
- The full map's own page (/map): the places after the # (never sent to a server), a search bar and chips that find
  real places around the middle of the map; ?embed=1 for frames (Genie's pages, the console).
- Real places in answers: "bars near Pikine", "pharmacie à Guédiawaye", "near me" -- found on OpenStreetMap before
  the AI answers, with their exact names and coordinates; "near me" uses the device's city or the saved home place,
  and asks where when Location metadata is off.
- Genie and the console show maps; Genie's pages can show Gink's map in a frame.
- Developers: /v1/places/nearby and /v1/places/details; the CLI (gink places, gink map --open) and both SDKs 0.3.28.

## Out of scope

- Google Places data (its terms) and routing inside Gink (Directions open the device's own maps app).
- Reviews and opening hours written by Gink's users.

## Impact

- New: services/places.py, ui/full_map.py, web_app/map.html (built), tests/test_full_map.py,
  tests/test_web_174_browser.py.
- Changed: backend_server.py (endpoints, chat, OpenAPI, the photo proxy, Genie's prompt), ui/live_media.py,
  map_style.py (dark palette), groq_worker and bridge.js (MAP_PROMPT, about), console.html, genie.html, the CLI and
  both SDKs, Dockerfile (places.py), website pages, privacy policy (6 December 2026).
