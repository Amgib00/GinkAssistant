## 1. Places data
- [x] 1.1 Opening hours read exactly (or not at all), open now at the place's own time
- [x] 1.2 OpenStreetMap's tags to kinds and labels; the right place by name and distance
- [x] 1.3 One Overpass query per map; photos from Commons, Wikidata and Wikipedia with their credits
- [x] 1.4 Foursquare's ratings, hours and photos only with GINK_FOURSQUARE_KEY ("Powered by Foursquare")
- [x] 1.5 /places/details, /v1/places/details, /places/nearby, /v1/places/nearby, /map; OpenAPI; Dockerfile

## 2. Answers
- [x] 2.1 Real places before the AI answers ("bars near Pikine", "near me"), the web search skipped when found
- [x] 2.2 MAP_PROMPT: a tip for each place, refs copied, never an invented rating -- the same in every client

## 3. The map
- [x] 3.1 Rating and kind pins with names; cards over the map; details; the photo grid; Data saver
- [x] 3.2 The full map's page: search, chips, frames; the night-blue dark style
- [x] 3.3 Genie and the console show maps; Genie's pages can show Gink's map

## 4. Developers, docs, release
- [x] 4.1 CLI gink places / gink map --open; Python and JavaScript SDKs 0.3.28
- [x] 4.2 Website, privacy policy, changelog, INTEGRATION.md; version 0.1.174
- [x] 4.3 Tests: server, browser (real tiles), CLI and SDKs
