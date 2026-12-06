"""
Maps, voice messages and screen view on the chat page (the apps' window and Gink on the web share it) -- 0.1.159,
real maps 0.1.160, the full map 0.1.174.

* Maps, by themselves: an answer about real places ends with a ```map block (the AI is asked for one: MAP_PROMPT in
  services/backend_server.py and the apps' / web app's system prompts). upgradeMaps(root) turns each block into a real
  street map drawn on the device (MapLibre GL, loaded from Gink's server only when a map appears: GINK_ICONS +
  /vendor/maplibre-gl.js) in Gink's own style (/vmap/style.json, services/map_style.py), light or dark like the app,
  from OpenStreetMap data through the server (/vmap/t/..., /vmap/fonts/...). Each place: a pill with its rating (when
  a source has one -- never made up) or its kind's picture, its name under it, and a card over the bottom of the map
  with its photo, rating and kind, and whether it's open now. The second tap on a card opens the place's details
  (hours, address, phone, website, directions and where it all comes from); photos of the places sit under the map
  with what to do there. All of it in one request (/places/details, services/places.py), kept in this browser; "open
  now" is worked out here from the place's hours. "Open the full map" opens /map (ui/full_map.py) with the places in
  the address after #. A device that can't draw the vector map (no WebGL, an old browser, an older server) gets the
  old map of picture squares (/tiles) with the same cards. Places without coordinates are looked up through the
  server too (/geo/search), never straight from the device.
* Voice messages: press and hold the microphone to record, let go to send (a quick tap still dictates into the box).
  The web app records in the page (window.ginkVoiceRecorder = 'page', MediaRecorder); the apps record with their own
  microphone code (page -> 'voice_message' {action: 'start' | 'stop' | 'cancel'}). The message shows as a voice bubble
  (markVoiceMessage) and Gink answers out loud by itself.
* Screen view: Live can look at your screen instead of the camera -- getDisplayMedia in browsers; in the apps the
  window asks the app for frames (page -> 'screen_view' {on}, app -> liveScreenFrame(dataUrl)). Saying "look at my
  screen" starts it by itself (openScreenView(question)).

Kept as raw strings (r\"\"\") so JavaScript backslashes need no escaping.
"""

CSS = r"""
  /* ---------- maps in answers (0.1.159; the full map 0.1.174: rated pins, place cards over the map, a place's
     details, a photo grid) ---------- */
  .gmap { position: relative; margin: 10px 0 6px; border: 1px solid var(--border); border-radius: 18px; overflow: hidden;
          background: var(--elevated); max-width: 760px; }
  .gmap-view { position: relative; height: 380px; overflow: hidden; background: #F5F4F0; }
  body.theme-dark .gmap-view { background: #0F1A2B; }
  .gmap-view > .gm-canvas { position: absolute; left: 0; top: 0; right: 0; bottom: 0; overflow: hidden; }  /* beats .maplibregl-map */
  .gm-canvas.raster { background: #dfe7dc; cursor: grab; touch-action: none; -webkit-user-select: none; user-select: none; }
  body.theme-dark .gm-canvas.raster { background: #1B2636; }
  .gm-canvas.raster.drag { cursor: grabbing; }
  .gmap img.tile { position: absolute; width: 256px; height: 256px; max-width: none; pointer-events: none; }
  body.theme-dark .gmap img.tile { filter: brightness(.7) contrast(1.08) saturate(.7) hue-rotate(-8deg); }
  .gm-chip { position: absolute; left: 10px; top: 10px; z-index: 5; max-width: calc(100% - 70px); display: flex;
             align-items: center; padding: 6px 11px 6px 9px; border-radius: 999px; background: var(--bg); color: var(--text-main);
             font-size: 13px; font-weight: 600; box-shadow: 0 1px 4px rgba(0,0,0,.16), 0 0 0 1px rgba(0,0,0,.04);
             pointer-events: none; }
  .gm-chip svg { flex: none; margin-right: 6px; color: #2F6B1F; }
  body.theme-dark .gm-chip { background: rgba(11,15,21,.92); color: #F3F5F8; box-shadow: 0 1px 4px rgba(0,0,0,.5), 0 0 0 1px rgba(255,255,255,.08); }
  body.theme-dark .gm-chip svg { color: #8BC34A; }
  .gm-chip span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .gm-tools { position: absolute; right: 10px; top: 80px; z-index: 5; display: flex; flex-direction: column; }
  .gm-tools > * + * { margin-top: 6px; }
  .gm-bigbtn, .gm-fullbtn { width: 30px; height: 30px; border: 0; border-radius: 8px; background: var(--bg); color: var(--text-main);
                            display: flex; align-items: center; justify-content: center; cursor: pointer; padding: 0;
                            box-shadow: 0 1px 4px rgba(0,0,0,.16), 0 0 0 1px rgba(0,0,0,.04); }
  .gm-bigbtn:hover, .gm-fullbtn:hover { background: var(--elevated); }
  body.theme-dark .gm-bigbtn, body.theme-dark .gm-fullbtn { background: #0B0F15; color: #E9EDF2; box-shadow: 0 1px 4px rgba(0,0,0,.5), 0 0 0 1px rgba(255,255,255,.1); }
  .gm-bigbtn:focus-visible, .gm-fullbtn:focus-visible, .gm-card:focus-visible, .gm-mk:focus-visible, .gm-dir:focus-visible,
  .gm-tile:focus-visible, .gm-sh-x:focus-visible, .gm-sh-act:focus-visible, .gm-sh-more:focus-visible {
    outline: 2px solid #2F6B1F; outline-offset: 2px; }
  body.theme-dark .gm-card:focus-visible, body.theme-dark .gm-mk:focus-visible, body.theme-dark .gm-tile:focus-visible { outline-color: #8BC34A; }
  /* the vector map (MapLibre): controls and credits in Gink's look */
  .gmap .maplibregl-ctrl-group { border-radius: 8px; box-shadow: 0 1px 4px rgba(0,0,0,.16), 0 0 0 1px rgba(0,0,0,.04); }
  .gm-foot { position: absolute; left: 0; right: 0; bottom: 0; z-index: 5; pointer-events: none; }
  .gm-foot > * { pointer-events: auto; }
  .gm-attr { display: block; margin: 0 0 6px auto; width: max-content; max-width: calc(100% - 12px); padding: 1px 7px 2px;
             border-radius: 7px 0 0 7px; background: rgba(255,255,255,.8); color: #4A4E54; font: 10.5px/1.5 system-ui, sans-serif;
             white-space: nowrap; overflow: hidden; text-overflow: ellipsis; box-sizing: border-box; }
  .gm-foot.bare .gm-attr { margin-bottom: 0; border-radius: 7px 0 0 0; }
  .gmap a[href]::after { content: none; }                    /* no "↗" from the chat's links on the map's own */
  .gmap a[href] { border-bottom: 0; }
  .gm-attr a { color: inherit; text-decoration: none; margin-left: 5px; }
  .gm-attr a:first-child { margin-left: 0; }
  .gm-attr a:hover { text-decoration: underline; }
  body.theme-dark .gm-attr { background: rgba(11,15,21,.78); color: #B7BEC8; }
  body.theme-dark .gmap .maplibregl-ctrl-group { background: #0B0F15; }
  body.theme-dark .gmap .maplibregl-ctrl-group button + button { border-top-color: #283244; }
  body.theme-dark .gmap .maplibregl-ctrl button .maplibregl-ctrl-icon { filter: invert(1) brightness(.92); }
  .gmap .maplibregl-cooperative-gesture-screen { font-size: 15px; }
  /* places on the map: a pill with the place's rating (or what kind of place it is), its name under it */
  .gm-mk { position: relative; display: block; padding: 0; border: 0; background: none; cursor: pointer; color: inherit; }
  .gm-pill { display: flex; align-items: center; justify-content: center; height: 26px; min-width: 26px; padding: 0 9px 0 7px;
             box-sizing: border-box; border-radius: 13px; background: #FFFFFF; color: #16181B; white-space: nowrap;
             font: 700 12.5px/1 system-ui, -apple-system, "Segoe UI", sans-serif; font-variant-numeric: tabular-nums;
             box-shadow: 0 1px 4px rgba(0,0,0,.28), 0 0 0 1px rgba(0,0,0,.05); transition: transform .15s ease; }
  .gm-pill > * + * { margin-left: 3px; }
  .gm-pill.ic { width: 26px; padding: 0; color: var(--c, #2F6B1F); }
  .gm-star { flex: none; color: #E8A317; }
  .gm-sc { flex: none; display: inline-block; width: 8px; height: 8px; border-radius: 50%; }
  .gm-mk:hover .gm-pill { transform: scale(1.06); }
  .gm-mk.on { z-index: 4; }
  .gm-mk.on .gm-pill { background: var(--c, #2F6B1F); color: #fff; transform: scale(1.14);
                       box-shadow: 0 0 0 3px var(--ring, rgba(47,107,31,.26)), 0 3px 9px rgba(0,0,0,.36); }
  .gm-mk.on .gm-star, .gm-mk.on .gm-pill.ic { color: #fff; }
  .gm-mk .gm-lbl { position: absolute; left: 50%; top: 100%; margin-top: 4px; transform: translateX(-50%); max-width: 160px;
                   overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: center;
                   font: 650 12px/1.25 system-ui, -apple-system, "Segoe UI", sans-serif; color: #1F2225;
                   text-shadow: 0 0 2px #fff, 0 0 2px #fff, 0 0 3px #fff, 0 0 4px #fff; pointer-events: none; }
  .gm-mk.nolbl .gm-lbl { visibility: hidden; }
  .gm-mk.on .gm-lbl { visibility: visible; font-weight: 750; }
  body.theme-dark .gm-pill { background: #0B0F15; color: #F3F5F8; box-shadow: 0 1px 4px rgba(0,0,0,.6), 0 0 0 1px rgba(255,255,255,.11); }
  body.theme-dark .gm-pill.ic { color: #E9EDF2; }
  body.theme-dark .gm-mk.on .gm-pill { color: #fff; }
  body.theme-dark .gm-mk .gm-lbl { color: #EEF1F5; text-shadow: 0 0 2px #0F1A2B, 0 0 2px #0F1A2B, 0 0 3px #0F1A2B, 0 0 4px #0F1A2B; }
  .gmap-pin { position: absolute; z-index: 2; transform: translate(-50%, -50%); }   /* the old map's places */
  .gmap-zoom { position: absolute; right: 10px; top: 10px; z-index: 4; display: flex; flex-direction: column; }
  .gmap-zoom button { width: 30px; height: 30px; border: 1px solid var(--border); background: var(--bg); color: var(--text-main);
                      font: 600 17px/1 system-ui, sans-serif; cursor: pointer; padding: 0; }
  .gmap-zoom button:first-child { border-radius: 8px 8px 0 0; } .gmap-zoom button:last-child { border-radius: 0 0 8px 8px; margin-top: -1px; }
  .gmap-pin.on { z-index: 3; }
  /* the places, over the bottom of the map: photo, name, rating and kind, open now */
  .gm-cards { display: flex; overflow-x: auto; padding: 0 12px 12px; scroll-snap-type: x mandatory; scroll-padding: 0 12px;
              scrollbar-width: none; -webkit-overflow-scrolling: touch; overscroll-behavior-x: contain; }
  .gm-cards::-webkit-scrollbar { display: none; }
  .gm-cards > * + * { margin-left: 10px; }
  .gm-card { position: relative; flex: 0 0 auto; width: 300px; max-width: calc(100% - 44px); display: flex; align-items: center;
             padding: 10px 12px 10px 10px; box-sizing: border-box; border-radius: 16px; border: 1px solid rgba(0,0,0,.07);
             background: #FFFFFF; color: #16181B; cursor: pointer; scroll-snap-align: start; text-align: left;
             box-shadow: 0 4px 16px rgba(0,0,0,.16); }
  .gm-cards.one .gm-card { flex: 1 1 auto; width: auto; max-width: 440px; }
  body.theme-dark .gm-card { background: #0B0F15; color: #F3F5F8; border-color: rgba(255,255,255,.09);
                             box-shadow: 0 4px 18px rgba(0,0,0,.45); }
  .gm-card:hover { border-color: rgba(0,0,0,.18); }
  body.theme-dark .gm-card:hover { border-color: rgba(255,255,255,.22); }
  .gm-card.on { box-shadow: 0 0 0 2px var(--c, #2F6B1F), 0 4px 16px rgba(0,0,0,.18); }
  .gm-ph { position: relative; flex: none; width: 64px; height: 64px; margin-right: 12px; border-radius: 11px; overflow: hidden;
           background: rgba(127,127,127,.14); display: flex; align-items: center; justify-content: center; color: var(--c, #2F6B1F); }
  body.theme-dark .gm-ph { background: rgba(255,255,255,.08); color: #E9EDF2; }
  .gm-ph img { position: absolute; left: 0; top: 0; width: 100%; height: 100%; object-fit: cover; }
  .gm-tx { min-width: 0; flex: 1; display: flex; flex-direction: column; padding-right: 24px; }
  .gm-tx > * + * { margin-top: 2px; }
  .gm-nm { font-size: 15px; font-weight: 650; line-height: 1.3; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .gm-meta, .gm-open { display: flex; align-items: center; font-size: 13px; line-height: 1.35; white-space: nowrap; overflow: hidden; }
  .gm-meta { color: #5B6068; }
  .gm-meta > * + *, .gm-open > * + * { margin-left: 4px; }
  .gm-meta .gm-rt { display: inline-flex; align-items: center; color: #16181B; font-weight: 600; }
  .gm-meta .gm-rt > * + * { margin-left: 3px; }
  .gm-meta .gm-ct, .gm-open .gm-nt { overflow: hidden; text-overflow: ellipsis; }
  .gm-open { color: #5B6068; }
  .gm-open .yes { color: #138A43; font-weight: 650; }
  .gm-open .no { color: #D93036; font-weight: 650; }
  body.theme-dark .gm-meta, body.theme-dark .gm-open { color: #AEB5BF; }
  body.theme-dark .gm-meta .gm-rt { color: #F3F5F8; }
  body.theme-dark .gm-open .yes { color: #3DD68C; }
  body.theme-dark .gm-open .no { color: #FF6B6B; }
  .gm-dir { position: absolute; right: 8px; top: 8px; width: 28px; height: 28px; border-radius: 50%; border: 1px solid rgba(0,0,0,.12);
            display: flex; align-items: center; justify-content: center; color: inherit; background: transparent; }
  .gm-dir:hover { background: rgba(127,127,127,.14); }
  body.theme-dark .gm-dir { border-color: rgba(255,255,255,.16); }
  .gmap-note { padding: 0 14px 10px; font-size: 12.5px; color: var(--text-muted); }
  .gmap-view + .gmap-note, .gm-grid + .gmap-note { padding-top: 10px; }
  /* a place's details, over the map */
  .gm-sheet { position: absolute; z-index: 8; left: 0; top: 0; bottom: 0; width: 380px; max-width: 100%; display: flex;
              flex-direction: column; background: var(--bg); color: var(--text-main); box-shadow: 6px 0 28px rgba(0,0,0,.22);
              overflow-y: auto; overscroll-behavior: contain; visibility: hidden; transform: translateX(-104%);
              transition: transform .22s ease, visibility 0s linear .22s; }
  .gm-sheet.on { visibility: visible; transform: none; transition: transform .22s ease; }
  body.theme-dark .gm-sheet { background: #0E131B; color: #F3F5F8; }
  .gm-sh-ph { position: relative; flex: none; height: 168px; background: rgba(127,127,127,.15) center / cover no-repeat;
              display: flex; align-items: center; justify-content: center; color: var(--c, #2F6B1F); }
  .gm-sh-ph.none { height: 76px; }
  .gm-sh-x { position: absolute; right: 10px; top: 10px; width: 32px; height: 32px; border-radius: 50%; border: 0; cursor: pointer;
             background: rgba(0,0,0,.56); color: #fff; display: flex; align-items: center; justify-content: center; padding: 0; }
  .gm-sh-ph.none .gm-sh-x { background: rgba(127,127,127,.22); color: inherit; }
  .gm-sh-cr { position: absolute; left: 10px; bottom: 7px; right: 50px; font-size: 10.5px; line-height: 1.3; color: #fff;
              text-shadow: 0 1px 3px rgba(0,0,0,.85); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .gm-sh-cr a { color: #fff; text-decoration: underline; }
  .gm-sh-body { padding: 14px 16px 18px; }
  .gm-sh-body > * + * { margin-top: 10px; }
  .gm-sh-nm { margin: 0; font-size: 19px; font-weight: 700; line-height: 1.25; overflow-wrap: anywhere; }
  .gm-sh-meta { font-size: 13.5px; color: var(--text-muted); display: flex; flex-wrap: wrap; align-items: center; }
  .gm-sh-meta > * { margin-right: 6px; }
  .gm-sh-meta .gm-rt { display: inline-flex; align-items: center; color: var(--text-main); font-weight: 650; }
  .gm-sh-meta .gm-rt > * + * { margin-left: 3px; }
  .gm-sh-open { font-size: 14px; }
  .gm-sh-open > * + * { margin-left: 4px; }
  .gm-sh-open .yes { color: #138A43; font-weight: 650; }
  .gm-sh-open .no { color: #D93036; font-weight: 650; }
  body.theme-dark .gm-sh-open .yes { color: #3DD68C; }
  body.theme-dark .gm-sh-open .no { color: #FF6B6B; }
  .gm-sh-more { margin-left: 6px; border: 0; background: none; padding: 0; color: var(--text-muted); font: inherit; cursor: pointer;
                text-decoration: underline; }
  .gm-sh-hours { display: none; font-size: 13px; line-height: 1.7; color: var(--text-muted); font-variant-numeric: tabular-nums; }
  .gm-sh-hours.on { display: block; }
  .gm-sh-hours div { display: flex; justify-content: space-between; }
  .gm-sh-hours div.today { color: var(--text-main); font-weight: 650; }
  .gm-sh-hours span + span { text-align: right; margin-left: 12px; }
  .gm-sh-acts { display: flex; flex-wrap: wrap; margin: 2px -6px -6px 0; }
  .gm-sh-act { display: inline-flex; align-items: center; margin: 0 6px 6px 0; padding: 7px 13px; border-radius: 999px;
               border: 1px solid var(--border); background: transparent; color: var(--text-main); font: inherit; font-size: 13px;
               font-weight: 600; text-decoration: none; cursor: pointer; }
  .gm-sh-act svg { margin-right: 6px; flex: none; }
  .gm-sh-act.go { background: var(--c, #2F6B1F); border-color: transparent; color: #fff; }
  .gm-sh-act:hover { border-color: var(--text-muted); }
  .gm-sh-rows { font-size: 14px; line-height: 1.45; }
  .gm-sh-rows > div { display: flex; align-items: flex-start; padding: 7px 0; border-top: 1px solid var(--border); }
  .gm-sh-rows svg { flex: none; margin: 2px 10px 0 0; color: var(--text-muted); }
  .gm-sh-rows a { color: inherit; overflow-wrap: anywhere; }
  .gm-sh-tip { font-size: 14px; line-height: 1.5; }
  .gm-sh-src { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
  .gm-sh-src a { color: inherit; }
  /* photos of the places, under the map: what to do there */
  .gm-grid { display: grid; grid-template-columns: repeat(3, 1fr); grid-gap: 8px; gap: 8px; padding: 10px; }
  .gm-grid.two { grid-template-columns: repeat(2, 1fr); }
  .gm-tile { position: relative; display: block; aspect-ratio: 4 / 5; border: 0; padding: 0; border-radius: 14px; overflow: hidden;
             cursor: pointer; background: rgba(127,127,127,.15); color: #fff; text-align: left; font: inherit; }
  @supports not (aspect-ratio: 1) { .gm-tile { height: 230px; } }
  .gm-tile img { position: absolute; left: 0; top: 0; width: 100%; height: 100%; object-fit: cover; transition: transform .35s ease; }
  .gm-tile:hover img { transform: scale(1.035); }
  .gm-cap { position: absolute; left: 0; right: 0; bottom: 0; z-index: 1; padding: 34px 12px 11px; isolation: isolate;
            background: linear-gradient(to top, rgba(0,0,0,.74), rgba(0,0,0,.42) 58%, rgba(0,0,0,0)); }
  @supports ((-webkit-backdrop-filter: blur(1px)) or (backdrop-filter: blur(1px))) {
    .gm-cap::before { content: ''; position: absolute; left: 0; right: 0; top: 0; bottom: 0; z-index: -1;
                      -webkit-backdrop-filter: blur(9px); backdrop-filter: blur(9px);
                      -webkit-mask-image: linear-gradient(to top, #000 52%, transparent); mask-image: linear-gradient(to top, #000 52%, transparent); } }
  .gm-cap b { display: block; font-size: 14px; font-weight: 650; line-height: 1.3; }
  .gm-cap span { display: block; margin-top: 2px; font-size: 12px; opacity: .82; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  /* a bigger map, over the chat */
  .gmap-overlay { position: fixed; left: 0; top: 0; right: 0; bottom: 0; z-index: 90; display: flex; align-items: center;
                  justify-content: center; padding: 3vh 3vw; background: rgba(0,0,0,.45); }
  .gmap-overlay .gmap { margin: 0; width: 100%; max-width: 1200px; height: 100%; display: flex; flex-direction: column;
                        box-shadow: 0 18px 60px rgba(0,0,0,.35); }
  .gmap-overlay .gmap-view, .gmap.full .gmap-view { flex: 1; height: auto; min-height: 0; }
  .gmap-overlay .gm-grid { display: none; }
  .gmap.full { margin: 0; max-width: none; height: 100%; border: 0; border-radius: 0; display: flex; flex-direction: column; }
  .gmap.full .gm-grid { display: none; }
  .gmap-hold { margin: 10px 0 6px; border: 1px dashed var(--border); border-radius: 18px; max-width: 760px; }
  @media (max-width: 560px) {
    .gmap-view { height: 340px; } .gmap-overlay { padding: 0; } .gmap-overlay .gmap { border-radius: 0; }
    .gm-card { width: 280px; } .gm-sheet { width: 100%; } .gm-grid { grid-template-columns: repeat(2, 1fr); }
  }
  @media (prefers-reduced-motion: reduce) { .gm-pill, .gm-sheet, .gm-tile img { transition: none; } }

  /* ---------- voice messages ---------- */
  #vm-bar { position: absolute; left: 10px; right: 10px; bottom: 10px; z-index: 6; display: none; align-items: center;
            padding: 10px 14px; border-radius: 14px; background: var(--elevated); border: 1px solid var(--border);
            color: var(--text-main); font-size: 14px; box-shadow: 0 6px 20px rgba(0,0,0,.14); }
  #vm-bar.on { display: flex; }
  #vm-bar .dot { width: 10px; height: 10px; border-radius: 50%; background: #DC2626; margin-right: 10px; animation: vmPulse 1.1s infinite; }
  #vm-bar .tm { font-variant-numeric: tabular-nums; font-weight: 650; margin-right: 10px; }
  #vm-bar .hint { color: var(--text-muted); }
  @keyframes vmPulse { 50% { opacity: .35; } }
  #mic.vm-rec { background: #DC2626 !important; color: #fff !important; }
  .row.user .vmsg { display: flex; align-items: center; justify-content: flex-end; margin: 0 0 4px; font-size: 12.5px; color: var(--text-muted); }
  .row.user .vmsg audio { height: 32px; max-width: 240px; margin-left: 8px; }
  @media (prefers-reduced-motion: reduce) { #vm-bar .dot { animation: none; } }

  /* ---------- voice notes (0.1.172): a player like a messaging app's -- play, a waveform that fills as it plays
     (tap or arrow keys to move), the time, 1x / 1.5x / 2x, download ---------- */
  .gvn { display: inline-flex; align-items: center; gap: 10px; margin: 4px 0 8px; padding: 8px 12px 8px 8px; max-width: 100%;
         border-radius: 999px; background: var(--surface); border: 1px solid var(--border); color: var(--text-main);
         font-size: 13px; box-sizing: border-box; }
  .row.user .gvn { background: var(--accent-soft, rgba(127,127,127,.12)); }
  .gvn-play { flex: none; width: 36px; height: 36px; border-radius: 50%; border: 0; display: grid; place-items: center;
              background: var(--accent); color: var(--on-accent); cursor: pointer; padding: 0; }
  .gvn-play svg { width: 16px; height: 16px; }
  .gvn-play:focus-visible, .gvn-speed:focus-visible, .gvn-dl:focus-visible, .gvn-wave:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .gvn-wave { flex: 1 1 auto; display: flex; align-items: center; gap: 2px; height: 30px; min-width: 120px; width: 200px;
              max-width: 46vw; cursor: pointer; touch-action: none; }
  .gvn-wave i { flex: 1 1 0; min-width: 2px; border-radius: 2px; background: var(--text-muted); opacity: .38; transition: opacity .12s; }
  .gvn-wave i.on { background: var(--accent); opacity: 1; }
  .gvn-time { flex: none; font-variant-numeric: tabular-nums; color: var(--text-muted); min-width: 34px; }
  .gvn-speed { flex: none; border: 1px solid var(--border); background: transparent; color: var(--text-main); border-radius: 999px;
               padding: 2px 8px; font: inherit; font-size: 12px; font-weight: 650; cursor: pointer; }
  .gvn-dl { flex: none; display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; color: var(--text-muted);
            border: 0 !important; }
  .gvn-dl:hover { color: var(--accent); background: var(--elevated, rgba(127,127,127,.12)); }
  .gvn-dl svg { width: 16px; height: 16px; }
  .gvn.busy .gvn-play { opacity: .6; cursor: progress; }
  .gvn-note { display: block; margin: 2px 0 8px; font-size: 12.5px; color: var(--text-muted); }
  @media (max-width: 560px) { .gvn-wave { width: 140px; min-width: 90px; } }

  /* ---------- screen view (Live) ---------- */
  #live-cam.screen video, #live-cam img.live-shot { flex: 1; min-height: 0; width: 100%; object-fit: contain; background: #000; }
"""

JS = r"""
  function lmSay(text) {                            // a short notice (or the status line under the message box)
    if (window.ginkNotify) ginkNotify({ id: 'live-media', title: text, timeout: 4500, system: false });
    else if (typeof setStatus === 'function') setStatus(text);
  }
  window.lmSay = lmSay;

  // ============================ maps in answers ============================
  // A real, vector map (MapLibre GL, drawn on the device from OpenStreetMap data: Gink's server /vmap/...) with the
  // places on it -- each a pill with its rating (or what kind of place it is) and its name -- and a card for each over
  // the bottom of the map: its photo, rating and kind, and whether it's open now. A card opens the place's details
  // (hours, address, phone, website, directions, where it all comes from); photos of the places sit under the map with
  // what to do there. Everything about the places comes in one request (/places/details, 0.1.174) and is kept in this
  // browser, so a slow connection waits once -- and "open now" is worked out here, from the place's hours. Devices
  // that can't draw the vector map (no WebGL, an old browser, an older Gink server) get the old map of picture squares
  // (/tiles) -- the same places, the same cards.
  var GMAP = { tile: 256, minZ: 2, maxZ: 18 };
  var MAPLIBRE_VERSION = '5.24.1', MAPLIBRE_LEGACY_VERSION = '1.15.3';
  function gmServer() { return typeof window.GINK_ICONS === 'string' ? window.GINK_ICONS : ''; }
  function gmProject(lat, lon, z) {                  // world pixels at zoom z (Web Mercator)
    var s = GMAP.tile * Math.pow(2, z), r = Math.max(-85.05, Math.min(85.05, lat)) * Math.PI / 180;
    return { x: (lon + 180) / 360 * s, y: (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * s };
  }
  function gmUnproject(x, y, z) {
    var s = GMAP.tile * Math.pow(2, z), n = Math.PI - 2 * Math.PI * y / s;
    return { lat: 180 / Math.PI * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n))), lon: x / s * 360 - 180 };
  }
  function gmStore(name) { try { return JSON.parse(localStorage.getItem(name) || '{}') || {}; } catch (e) { return {}; } }
  function gmKeep(name, key, value) {
    try { var c = gmStore(name), ks = Object.keys(c); if (ks.length > 300) delete c[ks[0]]; c[key] = value; localStorage.setItem(name, JSON.stringify(c)); } catch (e) {}
  }
  function gmGeoCache() { return gmStore('gink_geo'); }
  function gmGeocode(q) {                             // through Gink's server; remembered in this browser
    var key = String(q || '').toLowerCase().trim(), cache = gmGeoCache();
    if (!key) return Promise.resolve(null);
    if (cache[key]) return Promise.resolve(cache[key]);
    return fetch(gmServer() + '/geo/search?limit=1&q=' + encodeURIComponent(q)).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        var p = j && j.places && j.places[0]; if (!p) return null;
        var hit = { lat: p.lat, lon: p.lon, display: p.display || '', ref: p.osm ? 'osm:' + p.osm : '' };
        gmKeep('gink_geo', key, hit);
        return hit;
      }).catch(function () { return null; });
  }
  function gmOsm(p) { return 'https://www.openstreetmap.org/?mlat=' + p.lat + '&mlon=' + p.lon + '#map=17/' + p.lat + '/' + p.lon; }
  function gmApple() { return /Mac|iPhone|iPad|iPod/.test(navigator.platform || '') || /iPhone|iPad|Macintosh/.test(navigator.userAgent || ''); }
  function gmDirections(p) {                         // the device's own maps app: Apple Maps on Apple devices, else Google Maps
    if (gmApple()) return 'https://maps.apple.com/?daddr=' + p.lat + ',' + p.lon + '&q=' + encodeURIComponent(p.name);
    return 'https://www.google.com/maps/dir/?api=1&destination=' + p.lat + ',' + p.lon;
  }
  function gmFit(points, w, h) {                     // the zoom and centre that show every place
    if (!points.length) return { z: 2, lat: 20, lon: 0 };
    if (points.length === 1) return { z: 15, lat: points[0].lat, lon: points[0].lon };
    for (var z = 17; z >= GMAP.minZ; z--) {
      var xs = [], ys = [];
      points.forEach(function (p) { var q = gmProject(p.lat, p.lon, z); xs.push(q.x); ys.push(q.y); });
      var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs), minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
      if (maxX - minX <= w - 90 && maxY - minY <= h - 190) {
        var c = gmUnproject((minX + maxX) / 2, (minY + maxY) / 2 + 40, z);    // a little lower: the cards cover the bottom
        return { z: z, lat: c.lat, lon: c.lon };
      }
    }
    return { z: GMAP.minZ, lat: points[0].lat, lon: points[0].lon };
  }
  function gmText(s) { var d = document.createElement('div'); d.textContent = String(s == null ? '' : s); return d.innerHTML; }
  function gmSaver() { try { return !!(window.ginkDataSaver && window.ginkDataSaver()); } catch (e) { return false; } }

  // ---- what kind of place: its colour, its picture, its name ----
  var GM_ICON = {
    food: '<path d="M7 3v7M4.5 3v4.5a2.5 2.5 0 0 0 5 0V3M7 10v11M17.5 3c-2 1.4-3 3.8-3 6.5V13h3v8"/>',
    cafe: '<path d="M4 9h12v4.5A5.5 5.5 0 0 1 10.5 19h-1A5.5 5.5 0 0 1 4 13.5zM16 10.5h1.5a2.5 2.5 0 0 1 0 5H16M8 3.5v2.5M12 3.5v2.5"/>',
    bar: '<path d="M5 4h14l-7 8zM12 12v8M8 20h8"/>',
    shop: '<path d="M5.5 8h13l-1 12.5h-11zM9 8V6.5a3 3 0 0 1 6 0V8"/>',
    museum: '<path d="M3 9.5L12 4l9 5.5M5.5 11v7M10 11v7M14 11v7M18.5 11v7M3.5 20.5h17"/>',
    sight: '<path d="M4 8.5h3.2L9 6h6l1.8 2.5H20V19H4z"/><circle cx="12" cy="13.3" r="3.3"/>',
    park: '<path d="M12 3l5 7h-3l4 6H6l4-6H7zM12 16v5"/>',
    beach: '<path d="M3 19c2.2 0 2.2-1.4 4.5-1.4s2.3 1.4 4.5 1.4 2.2-1.4 4.5-1.4 2.3 1.4 4.5 1.4M4.5 12a7.5 7.5 0 0 1 15 0zM12 12v5"/>',
    hotel: '<path d="M3 18.5V6.5M3 14h18v4.5M21 14v-2.5a3 3 0 0 0-3-3h-7V14"/><circle cx="7" cy="10.7" r="1.7"/>',
    transport: '<path d="M8 3.5h8a3 3 0 0 1 3 3V14a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V6.5a3 3 0 0 1 3-3zM5 10h14M8.5 21l2-4M15.5 21l-2-4"/>',
    health: '<path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z"/>',
    school: '<path d="M2.5 9.5L12 5l9.5 4.5L12 14zM6.5 11.5v4.8c3 2 8 2 11 0v-4.8"/>',
    worship: '<path d="M12 2.5v4M10 4.5h4M6 21v-8.5l6-4.5 6 4.5V21M10 21v-3.5a2 2 0 0 1 4 0V21M3.5 21h17"/>',
    other: '<path d="M4 21V9l8-5 8 5v12M9 21v-6h6v6M3 21h18"/>'
  };
  var GM_KIND = {                                     // colours dark enough for white on them
    food: ['#C2410C', 'Restaurant'], cafe: ['#8A5A2B', 'Café'], bar: ['#6741D9', 'Bar'], shop: ['#3B5BDB', 'Shop'],
    museum: ['#7048E8', 'Museum'], sight: ['#0B7285', 'Sight'], park: ['#2A7D3A', 'Park'], beach: ['#0C7489', 'Beach'],
    hotel: ['#A61E4D', 'Hotel'], transport: ['#1864AB', 'Transport'], health: ['#C92A2A', 'Health'],
    school: ['#9C4A00', 'School'], worship: ['#495057', 'Place of worship'], other: ['#2F6B1F', 'Place']
  };
  var GM_SAME = { restaurant: 'food', eat: 'food', dining: 'food', coffee: 'cafe', 'café': 'cafe', bakery: 'cafe', pub: 'bar',
    nightlife: 'bar', club: 'bar', market: 'shop', shopping: 'shop', store: 'shop', gallery: 'museum', art: 'museum',
    attraction: 'sight', landmark: 'sight', monument: 'sight', viewpoint: 'sight', nature: 'park', garden: 'park', zoo: 'park',
    hike: 'park', lodging: 'hotel', stay: 'hotel', hostel: 'hotel', station: 'transport', airport: 'transport',
    hospital: 'health', pharmacy: 'health', clinic: 'health', university: 'school', education: 'school', church: 'worship',
    mosque: 'worship', temple: 'worship', synagogue: 'worship', religion: 'worship' };
  var GM_GUESS = [                                    // matched on the words without accents: "café" -> "cafe"
    ['cafe', /\b(cafes?|coffee|espresso|tea ?room|bakery|patisserie|boulangerie|konditorei|confiserie)\b/],
    ['bar', /\b(bar|pub|brewery|brewpub|wine|cocktails?|taproom|biergarten|speakeasy)\b/],
    ['museum', /\b(museum|musee|museo|gallery|galerie|kunsthaus|kunsthalle|art (centre|center)|exhibition)\b/],
    ['food', /\b(restaurants?|bistro|trattoria|osteria|pizzeria|brasserie|eatery|diner|grill|kitchen|sushi|ramen|taqueria|noodles?|steakhouse|burgers?|street food|food|dibiterie)\b/],
    ['hotel', /\b(hotel|hostel|inn|resort|lodge|guest ?house|b&b|motel|auberge)\b/],
    ['beach', /\b(beach|plage|playa|praia|strand)\b/],
    ['park', /\b(park|parc|parque|garden|gardens|jardin|forest|nature reserve|zoo|botanical|national park|trail)\b/],
    ['transport', /\b(station|airport|terminal|harbou?r|ferry|metro|railway|bus stop|hauptbahnhof|gare)\b/],
    ['health', /\b(hospital|clinic|pharmacy|pharmacie|doctor|dentist|medical)\b/],
    ['school', /\b(school|university|college|campus|academy|institute|ecole|lycee)\b/],
    ['worship', /\b(church|cathedral|mosque|mosquee|temple|synagogue|shrine|basilica|chapel|monastery|pagoda|abbey)\b/],
    ['shop', /\b(shop|store|market|marche|mall|boutique|bazaar|souk|department)\b/],
    ['sight', /\b(tower|castle|palace|monument|square|bridge|old town|landmark|viewpoint|lookout|statue|fort|fortress|ruins|memorial|opera|theatre|theater)\b/]
  ];
  function gmKind(p) {
    var k = String(p.category || p.kind || p.type || '').toLowerCase().trim();
    k = GM_SAME[k] || k;
    if (GM_KIND[k]) return k;
    var text = ((p.name || '') + ' ' + (p.note || '')).toLowerCase();
    try { text = text.normalize('NFD').replace(/[̀-ͯ]/g, ''); } catch (e) {}
    for (var i = 0; i < GM_GUESS.length; i++) if (GM_GUESS[i][1].test(text)) return GM_GUESS[i][0];
    return 'other';
  }
  function gmRgba(hex, a) {
    var n = parseInt(String(hex).slice(1), 16);
    return 'rgba(' + (n >> 16 & 255) + ',' + (n >> 8 & 255) + ',' + (n & 255) + ',' + a + ')';
  }
  function gmSvg(kind, size) {
    return '<svg width="' + size + '" height="' + size + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
           'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (GM_ICON[kind] || GM_ICON.other) + '</svg>';
  }
  var GM_STAR = '<svg class="gm-star" width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2.8l2.83 5.74 6.33.92-4.58 4.47 1.08 6.3L12 17.27l-5.66 2.96 1.08-6.3L2.84 9.46l6.33-.92z"/></svg>';
  function gmLine(d, size) {
    return '<svg width="' + (size || 16) + '" height="' + (size || 16) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
           'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + '</svg>';
  }
  var GM_I = {
    pin: '<path d="M12 21s-7-6.2-7-12a7 7 0 0 1 14 0c0 5.8-7 12-7 12z"/><circle cx="12" cy="9" r="2.5"/>',
    phone: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
    web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    food: '<path d="M7 3v7M4.5 3v4.5a2.5 2.5 0 0 0 5 0V3M7 10v11M17.5 3c-2 1.4-3 3.8-3 6.5V13h3v8"/>',
    access: '<circle cx="12" cy="4.5" r="1.8"/><path d="M8 8.5h8M12 8.5V14l-3 6M12 14l3 6"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>', go: '<path d="M12 2.8l9.2 9.2-9.2 9.2L2.8 12z"/><path d="M8.5 14v-2.5a1.5 1.5 0 0 1 1.5-1.5h5M13 7.8l2.2 2.2-2.2 2.2"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>'
  };

  // ---- ratings, as each source gives them: Foursquare's out of 10, others out of 5 -- never made up ----
  function gmScore(v) { return v >= 9 ? '#00B551' : v >= 8 ? '#73CF42' : v >= 7 ? '#C5DE35' : v >= 6 ? '#FFC800' : '#FF9600'; }
  function gmRatingHtml(info, long) {
    if (!info || info.rating == null || !isFinite(info.rating)) return '';
    var v = Number(info.rating), scale = Number(info.rating_scale || 5);
    var mark = scale === 5 ? GM_STAR : '<i class="gm-sc" style="background:' + gmScore(v) + '"></i>';
    var text = v.toFixed(1) + (long && scale !== 5 ? '/' + scale : '');
    if (long && info.ratings) text += ' (' + Number(info.ratings).toLocaleString() + ')';
    return mark + '<span>' + gmText(text) + '</span>';
  }

  // ---- open now? Worked out here from the place's own hours and time zone, so it's right whenever the map is seen ----
  function gmDayName(d, long) {                       // 0 = Monday, in the device's language
    try { return new Date(Date.UTC(2024, 0, 1 + d)).toLocaleDateString([], { weekday: long ? 'long' : 'short', timeZone: 'UTC' }); }
    catch (e) { return ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][d]; }
  }
  var GM_H12 = (function () { try { return !!new Intl.DateTimeFormat([], { hour: 'numeric' }).resolvedOptions().hour12; } catch (e) { return false; } })();
  function gmClock(min) {                             // "8 AM", "6:30 PM" -- or "08:00", "18:30" where clocks go to 24
    min = ((min % 1440) + 1440) % 1440;
    var h = Math.floor(min / 60), m = min % 60;
    if (GM_H12) return ((h % 12) || 12) + (m ? ':' + ('0' + m).slice(-2) : '') + (h < 12 ? ' AM' : ' PM');
    return ('0' + h).slice(-2) + ':' + ('0' + m).slice(-2);
  }
  function gmOpenNow(info, at) {                      // -> { open: true | false | null, text: 'Closes 22:00' }
    if (!info) return { open: null, text: '' };
    var w = info.week;
    if (w && w.length === 7 && info.utc_offset != null) {
      var now = at || new Date(), local = new Date(now.getTime() + Number(info.utc_offset) * 60000);
      var d = (local.getUTCDay() + 6) % 7, m = local.getUTCHours() * 60 + local.getUTCMinutes(), end = -1;
      w[d].forEach(function (s) { if (s[0] <= m && m < s[1]) end = Math.max(end, s[1]); });
      w[(d + 6) % 7].forEach(function (s) { if (s[1] > 1440 && m < s[1] - 1440) end = Math.max(end, s[1] - 1440); });
      if (end >= 0) {
        var day = d, hops = 0;
        while (end >= 1440 && hops < 7) {
          var nx = (day + 1) % 7, more = w[nx].filter(function (s) { return s[0] <= end - 1440; }).map(function (s) { return s[1]; });
          if (!more.length) break;
          end = Math.max.apply(null, more); day = nx; hops++;
        }
        return hops >= 7 ? { open: true, text: 'Open 24 hours' } : { open: true, text: 'Closes ' + gmClock(end) };
      }
      for (var k = 0; k < 8; k++) {
        var dd = (d + k) % 7, spans = w[dd].slice().sort(function (a, b) { return a[0] - b[0]; });
        for (var j = 0; j < spans.length; j++) {
          if (k === 0 && spans[j][0] <= m) continue;
          // later today, or the next time the clock shows that hour (tomorrow morning): the hour alone; else its day too
          return { open: false, text: 'Opens ' + gmClock(spans[j][0]) + (k === 0 || (k === 1 && spans[j][0] <= m) ? '' : ' ' + gmDayName(dd)) };
        }
      }
      return { open: false, text: '' };
    }
    if (info.open_now === true || info.open_now === false) return { open: info.open_now, text: '' };
    return { open: null, text: '' };
  }
  function gmOpenHtml(info) {
    var st = gmOpenNow(info);
    if (st.open === null) return '';
    return '<span class="' + (st.open ? 'yes' : 'no') + '">' + (st.open && st.text === 'Open 24 hours' ? 'Open 24 hours' : st.open ? 'Open' : 'Closed') +
           '</span>' + (st.text && st.text !== 'Open 24 hours' ? '<span>· ' + gmText(st.text) + '</span>' : '');
  }

  // ---- everything about the map's places: one request for the whole map, kept here (a day for ratings, a week for
  // the rest; a place nothing was found about is asked about again after a few hours) ----
  function gmInfoKey(p) { return (p.name + '|' + p.lat.toFixed(4) + '|' + p.lon.toFixed(4) + '|' + (p.ref || '')).toLowerCase(); }
  function gmInfoKept(p) {
    var c = gmStore('gink_place_info')[gmInfoKey(p)]; if (!c || !c.v) return null;
    var age = Date.now() - c.t, ttl = c.v.rating_source ? 864e5 : c.v.found ? 7 * 864e5 : 6 * 36e5;
    return age < ttl ? c.v : null;
  }
  function gmPhoto(p) {                               // an older Gink server: the picture alone (Wikipedia's)
    return fetch(gmServer() + '/place/photo?name=' + encodeURIComponent(p.name) + '&lat=' + p.lat + '&lon=' + p.lon)
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (j) { return (j && typeof j.image === 'string' && /^https?:\/\//.test(j.image)) ? { photo: j.image, photo_credit: j.credit || '', photo_page: j.page || '' } : null; })
      .catch(function () { return null; });
  }
  function gmDetails(places) {
    var out = places.map(gmInfoKept), need = [];
    out.forEach(function (v, i) { if (!v) need.push(i); });
    if (!need.length) return Promise.resolve(out);
    var ask = need.map(function (i) {
      var p = places[i], q = { name: p.name, lat: +p.lat.toFixed(6), lon: +p.lon.toFixed(6) };
      if (p.ref) q.ref = p.ref;
      return q;
    });
    return fetch(gmServer() + '/places/details?p=' + encodeURIComponent(JSON.stringify(ask)))
      .then(function (r) { return r.ok ? r.json() : (r.status === 404 || r.status === 405 ? 'older' : null); })
      .then(function (j) {
        if (j === 'older') {                          // a server from before 0.1.174: just the photos
          return Promise.all(need.map(function (i) { return gmPhoto(places[i]); })).then(function (ph) {
            ph.forEach(function (v, k) { if (v) out[need[k]] = v; }); return out;
          });
        }
        ((j && j.places) || []).forEach(function (info, k) {
          var i = need[k]; if (i == null || !info) return;
          out[i] = info;
          if (!info.unavailable) gmKeep('gink_place_info', gmInfoKey(places[i]), { v: info, t: Date.now() });
        });
        return out;
      }).catch(function () { return out; });
  }
  function gmAbsUrl(u) { return u && u.charAt(0) === '/' ? gmAbs(gmServer() + u) : u; }

  // ---- the vector map ----
  // Which MapLibre this device can run (0.1.166): the current one needs WebGL 2 and a 2022 JavaScript engine; an older
  // engine (a Mac on Catalina with Safari 14, an older Android WebView) gets MapLibre 1.15 (WebGL 1) -- still a real
  // vector map; only a device with no WebGL at all gets the picture squares.
  var GM_LIB = null, GM_VECTOR = { broken: '', lib: '' };
  function gmCanVector() {
    if (window.ginkVectorMaps === false || GM_VECTOR.broken) return false;
    if (!window.Worker || !window.Blob || !window.URL || !URL.createObjectURL) return false;
    if (navigator.deviceMemory && navigator.deviceMemory < 2) return false;     // a phone with very little memory: squares
    if (GM_VECTOR.gl == null) {
      try {
        var cv = document.createElement('canvas'), gl2 = cv.getContext('webgl2'), gl = gl2 || cv.getContext('webgl');
        GM_VECTOR.gl = gl2 ? 2 : gl ? 1 : 0;
        var lose = gl && gl.getExtension('WEBGL_lose_context'); if (lose) lose.loseContext();
      } catch (e) { GM_VECTOR.gl = 0; }
      GM_VECTOR.lib = GM_VECTOR.gl === 2 && Object.hasOwn && Array.prototype.at && window.structuredClone ? 'modern'
                    : GM_VECTOR.gl ? 'legacy' : '';
    }
    return !!GM_VECTOR.lib;
  }
  function gmLib() {                                  // MapLibre, from Gink's server, only once a map is needed
    if (window.maplibregl && window.maplibregl.Map) return Promise.resolve(window.maplibregl);
    if (GM_LIB) return GM_LIB;
    GM_LIB = new Promise(function (ok, fail) {
      var legacy = GM_VECTOR.lib === 'legacy';
      var base = gmServer() + '/vendor/maplibre-gl' + (legacy ? '-legacy' : ''),
          v = '?v=' + (legacy ? MAPLIBRE_LEGACY_VERSION : MAPLIBRE_VERSION), amd = window.define;
      if (!document.querySelector('link[data-gink-maplibre]')) {
        var css = document.createElement('link'); css.rel = 'stylesheet'; css.href = base + '.css' + v;
        css.setAttribute('data-gink-maplibre', '1'); document.head.appendChild(css);
      }
      var s = document.createElement('script'); s.src = base + '.js' + v; s.async = true;
      var timer = setTimeout(function () { fail(new Error('timeout')); }, 25000);
      function done() { clearTimeout(timer); if (amd) window.define = amd; }
      if (amd && amd.amd) window.define = undefined;  // a page with an AMD loader: still make the global
      s.onload = function () { done(); if (window.maplibregl && window.maplibregl.Map) ok(window.maplibregl); else fail(new Error('no maplibre')); };
      s.onerror = function () { done(); fail(new Error('load')); };
      document.head.appendChild(s);
    });
    GM_LIB.catch(function () { GM_LIB = null; });
    return GM_LIB;
  }
  function gmTheme() { return document.body.classList.contains('theme-dark') ? 'dark' : 'light'; }
  function gmLang() {
    var l = String(document.documentElement.lang || navigator.language || 'en').slice(0, 2).toLowerCase();
    return /^[a-z]{2}$/.test(l) ? l : 'en';
  }
  function gmAbs(u) { try { return new URL(u, location.href).href; } catch (e) { return u; } }
  function gmStyleUrl(theme) { return gmAbs(gmServer() + '/vmap/style.json?theme=' + theme + '&lang=' + gmLang()); }
  var GM_INK = {                                      // the style's own pictures, drawn here (no sprite file)
    light: { halo: '#FFFFFF', shield: ['#FFFFFF', '#C9C5BC'] }, dark: { halo: '#0F1A2B', shield: ['#1E2C42', '#33465F'] },
    poi: { food: '#F76707', shop: '#4C6EF5', culture: '#7950F2', nature: '#37B24D', health: '#F03E3E', transport: '#1C7ED6',
           lodging: '#BE4BDB', other: '#868E96' }
  };
  function gmImages(map, theme) {
    map.on('styleimagemissing', function (e) {
      var id = e.id, ink = GM_INK[map._ginkTheme || theme] || GM_INK.light, pr = 2, cv = document.createElement('canvas'), g;
      if (map.hasImage(id)) return;
      if (id === 'gink-shield') {
        cv.width = cv.height = 20 * pr; g = cv.getContext('2d'); g.scale(pr, pr);
        g.beginPath(); g.moveTo(5, 1); g.lineTo(15, 1); g.quadraticCurveTo(19, 1, 19, 5); g.lineTo(19, 15); g.quadraticCurveTo(19, 19, 15, 19);
        g.lineTo(5, 19); g.quadraticCurveTo(1, 19, 1, 15); g.lineTo(1, 5); g.quadraticCurveTo(1, 1, 5, 1); g.closePath();
        g.fillStyle = ink.shield[0]; g.fill(); g.lineWidth = 1; g.strokeStyle = ink.shield[1]; g.stroke();
        map.addImage(id, g.getImageData(0, 0, cv.width, cv.height), { pixelRatio: pr, stretchX: [[6 * pr, 14 * pr]],
                     stretchY: [[6 * pr, 14 * pr]], content: [4 * pr, 3 * pr, 16 * pr, 17 * pr] });
      } else if (id.indexOf('gink-poi-') === 0) {
        cv.width = cv.height = 14 * pr; g = cv.getContext('2d'); g.scale(pr, pr);
        g.beginPath(); g.arc(7, 7, 6.2, 0, 2 * Math.PI); g.fillStyle = ink.halo; g.fill();
        g.beginPath(); g.arc(7, 7, 4.5, 0, 2 * Math.PI); g.fillStyle = GM_INK.poi[id.slice(9)] || GM_INK.poi.other; g.fill();
        map.addImage(id, g.getImageData(0, 0, cv.width, cv.height), { pixelRatio: pr });
      }
    });
  }
  // a place on the map: its pill (rating, or its kind's picture) and its name under it
  function gmMarkerEl(p, i, onClick) {
    var el = document.createElement('button'); el.type = 'button'; el.className = 'gm-mk';
    el.style.setProperty('--c', GM_KIND[p.kind][0]); el.style.setProperty('--ring', gmRgba(GM_KIND[p.kind][0], 0.28));
    el.innerHTML = '<span class="gm-pill"></span><span class="gm-lbl"></span>';
    el.lastChild.textContent = p.name;
    gmPill(el, p, i);
    el.addEventListener('click', function (e) { e.stopPropagation(); onClick(i); });
    return el;
  }
  function gmPill(el, p, i) {
    var pill = el.firstChild, rated = gmRatingHtml(p.info);
    el.style.setProperty('--c', GM_KIND[p.kind][0]); el.style.setProperty('--ring', gmRgba(GM_KIND[p.kind][0], 0.28));
    pill.className = 'gm-pill' + (rated ? '' : ' ic');
    pill.innerHTML = rated || gmSvg(p.kind, 15);
    var label = (p.info && p.info.label) || GM_KIND[p.kind][1];
    el.setAttribute('aria-label', (i + 1) + '. ' + p.name + ', ' + label +
      (p.info && p.info.rating != null ? ', rated ' + p.info.rating + ' out of ' + (p.info.rating_scale || 5) : ''));
  }
  function gmVector(canvas, places, opts) {          // -> a promise of { pick, refresh, resize, sleep, big, ... }
    return gmLib().then(function (ml) {
      return new Promise(function (ok, fail) {
        var theme = gmTheme(), map, mks = [], sel = -1, settled = false, tilesOk = 0, tilesBad = 0, styleOk = false;
        var o = { container: canvas, style: gmStyleUrl(theme), attributionControl: false, cooperativeGestures: !opts.full,
                  dragRotate: false, pitchWithRotate: false, touchPitch: false, maxZoom: 18.5, minZoom: 1, fadeDuration: 120,
                  maxTileCacheSize: 120 };
        var roomy = opts.full && !document.body.classList.contains('embed');   // the full map: its search bar on top
        var pad = { top: roomy ? 168 : 64, bottom: opts.cards ? 128 : 46, left: 46, right: 58 };
        if (opts.cam) { o.center = opts.cam.center; o.zoom = opts.cam.zoom; }
        else if (places.length === 1) { o.center = [places[0].lon, places[0].lat]; o.zoom = 15; }
        else {
          var b = new ml.LngLatBounds();
          places.forEach(function (p) { b.extend([p.lon, p.lat]); });
          o.bounds = b; o.fitBoundsOptions = { padding: pad, maxZoom: 15.5 };
        }
        var ctrl = null;
        var give = function (err) {                     // settle once: the map works -- or it goes, and the old one comes
          if (settled) return; settled = true;
          if (err) { try { map.remove(); } catch (e) {} fail(err); } else ok(ctrl);
        };
        try { map = new ml.Map(o); } catch (e) { fail(e); return; }
        canvas._ginkMap = map;                          // for support and tests: the map itself
        try {
          map._ginkTheme = theme;
          map.touchZoomRotate.disableRotation();
          map.keyboard.disableRotation && map.keyboard.disableRotation();
          map.addControl(new ml.NavigationControl({ showCompass: false }), 'top-right');
          gmImages(map, theme);
          map.on('error', function (e) {                  // the style itself failed: the old map; map pieces failing: count
            if (!styleOk) { give(new Error('style ' + ((e && e.error && e.error.status) || ''))); return; }
            if (e && (e.tile || e.sourceId === 'omt')) { tilesBad++; if (tilesBad >= 6 && !tilesOk) give(new Error('tiles')); }
          });
          map.on('sourcedata', function (e) { if (e.sourceId === 'omt' && e.tile) tilesOk++; });
          map.on('style.load', function () {              // room for our places: the map's own names step aside for them
            styleOk = true;
            try {
              map.addSource('gink-places', { type: 'geojson', data: { type: 'FeatureCollection', features: places.map(function (p) {
                return { type: 'Feature', properties: { name: p.name }, geometry: { type: 'Point', coordinates: [p.lon, p.lat] } }; }) } });
              if (!map.hasImage('gink-hole')) map.addImage('gink-hole', { width: 40, height: 40, data: new Uint8Array(40 * 40 * 4) });
              map.addLayer({ id: 'gink-places', type: 'symbol', source: 'gink-places',
                layout: { 'icon-image': 'gink-hole', 'icon-allow-overlap': true, 'text-field': ['get', 'name'],
                          'text-font': ['Noto Sans Bold'], 'text-size': 12, 'text-anchor': 'top', 'text-offset': [0, 1.4],
                          'text-allow-overlap': true, 'text-max-width': 14 },
                paint: { 'icon-opacity': 0, 'text-opacity': 0 } });
            } catch (e) {}
          });
          map.on('load', function () { map._ginkLoaded = true; declutter(); setTimeout(function () { if (!tilesBad || tilesOk) give(); }, 0); });
          setTimeout(function () { if (!settled) give(styleOk ? null : new Error('slow')); }, 30000);   // a slow network: still the real map once it has its style
          places.forEach(function (p, i) {
            var el = gmMarkerEl(p, i, function (j) { pick(j, true); });
            mks.push({ el: el, w: 0, m: new ml.Marker({ element: el, anchor: 'center' }).setLngLat([p.lon, p.lat]).addTo(map) });
          });
          var raf = 0;
          function declutter() {                          // a name that would cover another place or name hides (the
            raf = 0; if (!map) return;                    // chosen place's name goes first)
            var W = canvas.clientWidth, order = places.map(function (_, i) { return i; });
            var pts = places.map(function (p) { return map.project([p.lon, p.lat]); });
            var boxes = pts.map(function (q, i) {         // every pill
              var w = mks[i].el.firstChild.offsetWidth || 26; return { x: q.x - w / 2 - 2, y: q.y - 15, w: w + 4, h: 30 };
            });
            var at = canvas.getBoundingClientRect();      // and what floats over the map: title, buttons, cards, credits
            Array.prototype.forEach.call(canvas.parentNode.querySelectorAll('.gm-chip, .gm-tools, .gm-attr, .gm-card, .maplibregl-ctrl-group, .gm-sheet.on'), function (el) {
              var r = el.getBoundingClientRect(); if (r.width) boxes.push({ x: r.left - at.left - 4, y: r.top - at.top - 4, w: r.width + 8, h: r.height + 8 });
            });
            if (sel >= 0) order.sort(function (a, b2) { return (b2 === sel) - (a === sel); });
            function free(r) {
              if (r.x < 2 || r.x + r.w > W - 2) return false;
              return !boxes.some(function (t) { return r.x < t.x + t.w && t.x < r.x + r.w && r.y < t.y + t.h && t.y < r.y + r.h; });
            }
            order.forEach(function (i) {
              var mk = mks[i], q = pts[i]; if (!mk.w) mk.w = Math.min(160, mk.el.lastChild.offsetWidth || 0);
              var box = { x: q.x - mk.w / 2, y: q.y + 17, w: mk.w, h: 16 }, ok2 = i === sel || free(box);
              mk.el.classList.toggle('nolbl', !ok2);
              if (ok2) boxes.push(box);
            });
          }
          map.on('move', function () { if (!raf) raf = requestAnimationFrame(declutter); });
          map.on('resize', declutter);
          function pick(i, fromMap) {
            var again = sel === i;
            sel = i;
            mks.forEach(function (mk, j) { mk.el.classList.toggle('on', j === i); });
            if (!fromMap) {
              var p = places[i], still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
              map.easeTo({ center: [p.lon, p.lat], zoom: Math.max(map.getZoom(), 14.5), offset: [0, opts.cards ? -40 : 0], duration: still ? 0 : 650 });
            }
            declutter();
            if (fromMap && opts.onPick) opts.onPick(i, again);
          }
          ctrl = {
            kind: 'vector',
            pick: function (i) { pick(i, false); },
            refresh: function (i) {                       // what's known about a place came in: its pill, and where it is
              var p = places[i], mk = mks[i]; if (!p || !mk) return;
              gmPill(mk.el, p, i); mk.m.setLngLat([p.lon, p.lat]); mk.w = 0;
              try { map.getSource('gink-places').setData({ type: 'FeatureCollection', features: places.map(function (q) {
                return { type: 'Feature', properties: { name: q.name }, geometry: { type: 'Point', coordinates: [q.lon, q.lat] } }; }) }); } catch (e) {}
              if (!raf) raf = requestAnimationFrame(declutter);
            },
            declutter: function () { if (!raf) raf = requestAnimationFrame(declutter); },
            reveal: function (i, dx) {                    // a place's details open over the map: the place beside them
              var p = places[i], still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches; if (!p) return;
              map.easeTo({ center: [p.lon, p.lat], offset: [Math.round((dx || 0) / 2), opts.cards ? -40 : 0], duration: still ? 0 : 500 });
            },
            resize: function () { map.resize(); declutter(); },
            big: function (on) {
              if (map.cooperativeGestures && !opts.full) { if (on) map.cooperativeGestures.disable(); else map.cooperativeGestures.enable(); }
              map.resize(); declutter();
            },
            theme: function (t) {                         // the app switched light / dark
              if (map._ginkTheme === t) return;
              map._ginkTheme = t;
              ['gink-shield'].concat(Object.keys(GM_INK.poi).map(function (k) { return 'gink-poi-' + k; }))
                .forEach(function (id) { if (map.hasImage(id)) map.removeImage(id); });
              map.setStyle(gmStyleUrl(t), { diff: false });
            },
            center: function () { var c = map.getCenter(); return { lat: c.lat, lon: c.lng, zoom: map.getZoom() }; },
            cam: function () { var c = map.getCenter(); return { center: [c.lng, c.lat], zoom: map.getZoom() }; },
            sleep: function () { try { map.remove(); } catch (e) {} map = null; }
          };
        } catch (e) { give(e); }
      });
    });
  }

  // ---- the old map: picture squares (no WebGL) ----
  function gmMap(view, places, onPick) {
    var st = { z: 2, cx: 0, cy: 0, tiles: {}, pins: [] };
    var layer = document.createElement('div'); layer.style.cssText = 'position:absolute;left:0;top:0;right:0;bottom:0';
    view.appendChild(layer);
    function size() { return { w: view.clientWidth || 600, h: view.clientHeight || 280 }; }
    function draw() {
      var sz = size(), n = Math.pow(2, st.z), left = st.cx - sz.w / 2, top = st.cy - sz.h / 2, want = {};
      for (var tx = Math.floor(left / GMAP.tile); tx <= Math.floor((left + sz.w) / GMAP.tile); tx++) {
        for (var ty = Math.floor(top / GMAP.tile); ty <= Math.floor((top + sz.h) / GMAP.tile); ty++) {
          if (ty < 0 || ty >= n) continue;
          var wx = ((tx % n) + n) % n, key = st.z + '/' + wx + '/' + ty + '@' + tx, img = st.tiles[key];
          if (!img) {
            img = document.createElement('img'); img.className = 'tile'; img.alt = ''; img.draggable = false;
            img.src = gmServer() + '/tiles/' + st.z + '/' + wx + '/' + ty + '.png';
            img.onerror = function () { this.style.visibility = 'hidden'; };
            layer.appendChild(img); st.tiles[key] = img;
          }
          img.style.left = Math.round(tx * GMAP.tile - left) + 'px'; img.style.top = Math.round(ty * GMAP.tile - top) + 'px';
          want[key] = 1;
        }
      }
      Object.keys(st.tiles).forEach(function (k) { if (!want[k]) { st.tiles[k].remove(); delete st.tiles[k]; } });
      st.pins.forEach(function (pin) {
        var q = gmProject(pin.place.lat, pin.place.lon, st.z);
        pin.el.style.left = Math.round(q.x - left) + 'px'; pin.el.style.top = Math.round(q.y - top) + 'px';
      });
    }
    function setView(lat, lon, z) {
      st.z = Math.max(GMAP.minZ, Math.min(GMAP.maxZ, z));
      var c = gmProject(lat, lon, st.z); st.cx = c.x; st.cy = c.y; draw();
    }
    function zoomAt(dz, px, py) {                     // zoom keeping the point under the cursor in place
      var sz = size(), z2 = Math.max(GMAP.minZ, Math.min(GMAP.maxZ, st.z + dz)); if (z2 === st.z) return;
      if (px == null) { px = sz.w / 2; py = sz.h / 2; }
      var at = gmUnproject(st.cx - sz.w / 2 + px, st.cy - sz.h / 2 + py, st.z), k = Math.pow(2, z2 - st.z);
      var p = gmProject(at.lat, at.lon, z2);
      st.z = z2; st.cx = p.x - (px - sz.w / 2); st.cy = p.y - (py - sz.h / 2);
      Object.keys(st.tiles).forEach(function (k2) { st.tiles[k2].remove(); }); st.tiles = {}; draw();
      return k;
    }
    var sel = -1;
    function pick(i, fromMap) {
      var again = sel === i; sel = i;
      st.pins.forEach(function (p, j) { p.el.classList.toggle('on', j === i); });
      draw();
      if (fromMap && onPick) onPick(i, again);
    }
    places.forEach(function (pl, i) {
      var el = gmMarkerEl(pl, i, function (j) { pick(j, true); }); el.classList.add('gmap-pin');
      view.appendChild(el); st.pins.push({ el: el, place: pl });
    });
    // drag, wheel, double-click and pinch
    var ptrs = {}, last = null, pinch = 0;
    view.addEventListener('pointerdown', function (e) {
      if (e.target.closest('.gmap-zoom, .gmap-attr, .gmap-pin')) return;
      ptrs[e.pointerId] = { x: e.clientX, y: e.clientY }; try { view.setPointerCapture(e.pointerId); } catch (err) {}
      last = { x: e.clientX, y: e.clientY }; view.classList.add('drag');
    });
    view.addEventListener('pointermove', function (e) {
      if (!ptrs[e.pointerId]) return;
      ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
      var ids = Object.keys(ptrs);
      if (ids.length === 2) {
        var a = ptrs[ids[0]], b = ptrs[ids[1]], d = Math.hypot(a.x - b.x, a.y - b.y);
        if (pinch && Math.abs(Math.log(d / pinch) / Math.LN2) >= 0.6) {
          var r = view.getBoundingClientRect(); zoomAt(d > pinch ? 1 : -1, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top); pinch = d;
        } else if (!pinch) pinch = d;
        return;
      }
      if (last) { st.cx -= e.clientX - last.x; st.cy -= e.clientY - last.y; last = { x: e.clientX, y: e.clientY }; draw(); }
    });
    function up(e) { delete ptrs[e.pointerId]; if (!Object.keys(ptrs).length) { last = null; pinch = 0; view.classList.remove('drag'); } }
    view.addEventListener('pointerup', up); view.addEventListener('pointercancel', up);
    view.addEventListener('wheel', function (e) {
      if (!view.closest('.gmap-overlay') && !view.closest('.gmap.full') && !(e.ctrlKey || e.metaKey)) return;      // like the vector map: ⌘/Ctrl + scroll
      e.preventDefault(); var r = view.getBoundingClientRect();
      if (Math.abs(e.deltaY) > 2) zoomAt(e.deltaY < 0 ? 1 : -1, e.clientX - r.left, e.clientY - r.top);
    }, { passive: false });
    view.addEventListener('dblclick', function (e) { var r = view.getBoundingClientRect(); zoomAt(1, e.clientX - r.left, e.clientY - r.top); });
    var zoom = document.createElement('div'); zoom.className = 'gmap-zoom';
    zoom.innerHTML = '<button type="button" aria-label="Zoom in">+</button><button type="button" aria-label="Zoom out">−</button>';
    zoom.firstChild.onclick = function () { zoomAt(1); }; zoom.lastChild.onclick = function () { zoomAt(-1); };
    view.appendChild(zoom);
    var fit = gmFit(places, size().w, size().h); setView(fit.lat, fit.lon, fit.z);
    if (window.ResizeObserver) new ResizeObserver(function () { draw(); }).observe(view);
    return { kind: 'raster', pick: function (i) { var p = places[i]; if (p) { setView(p.lat, p.lon, Math.max(st.z, 15)); pick(i, false); } },
             refresh: function (i) { var pin = st.pins[i]; if (pin) { gmPill(pin.el, places[i], i); draw(); } },
             declutter: function () {}, setView: setView, resize: draw, big: draw, theme: function () {}, sleep: function () {},
             center: function () { var c = gmUnproject(st.cx, st.cy, st.z); return { lat: c.lat, lon: c.lon, zoom: st.z }; } };
  }

  // ---- one map in an answer: wakes up when it scrolls into sight, sleeps when far away (few WebGL maps at once) ----
  var GM_LIVE = [];
  var GM_SEEN = window.IntersectionObserver ? new IntersectionObserver(function (es) {
    es.forEach(function (e) { var box = e.target; if (!box._gm) return; box._gm.seen = e.isIntersecting; if (e.isIntersecting) gmWake(box); });
  }, { rootMargin: '400px 0px' }) : null;
  function gmWake(box) {
    var g = box._gm; if (!g || g.ctrl || g.starting) return;
    g.starting = true;
    var canvas = g.canvas;
    function raster() {
      canvas.innerHTML = ''; canvas.className = 'gm-canvas raster';
      g.ctrl = gmMap(canvas, g.places, g.onPick); g.starting = false;
      if (g.sel >= 0) g.ctrl.pick(g.sel);
    }
    if (g.mode === 'raster' || !gmCanVector()) { g.mode = 'raster'; raster(); return; }
    gmVector(canvas, g.places, { cam: g.cam, onPick: g.onPick, cards: true, full: box.classList.contains('full') }).then(function (ctrl) {
      g.ctrl = ctrl; g.starting = false; g.mode = 'vector';
      if (g.sel >= 0) ctrl.pick(g.sel);
      GM_LIVE = GM_LIVE.filter(function (b) { return b !== box; }).concat([box]);
      while (GM_LIVE.length > 4) {                    // too many: the ones out of sight sleep
        var far = GM_LIVE.filter(function (b) { return !b._gm.seen && b !== box; })[0]; if (!far) break;
        gmSleep(far);
      }
    }, function (err) {
      var why = String((err && err.message) || err || '');
      window.ginkMapProblem = why;                    // for support: why this map is the old one
      if (/^(load|no maplibre)/.test(why) && GM_VECTOR.lib === 'modern') {
        GM_VECTOR.lib = 'legacy'; GM_LIB = null;      // this engine couldn't run the current MapLibre: the older one
        g.starting = false; gmWake(box); return;
      }
      if (/^(load|no maplibre|style 404)/.test(why)) GM_VECTOR.broken = why;   // this server or device can't: stop trying
      try { ginkEmit('map_problem', (GM_VECTOR.lib || 'none') + ': ' + why); } catch (e) {}   // the owner sees why
      g.mode = 'raster'; raster();
    });
  }
  function gmSleep(box) {
    var g = box._gm; if (!g || !g.ctrl || g.ctrl.kind !== 'vector' || box.closest('.gmap-overlay') || box.classList.contains('full')) return;
    g.cam = g.ctrl.cam(); g.ctrl.sleep(); g.ctrl = null; g.canvas.innerHTML = '';
    GM_LIVE = GM_LIVE.filter(function (b) { return b !== box; });
  }
  if (window.MutationObserver) new MutationObserver(function () {          // light / dark: the maps follow
    var t = gmTheme();
    GM_LIVE.forEach(function (b) { if (b._gm && b._gm.ctrl) b._gm.ctrl.theme(t); });
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  function gmBig(box, on) {                           // the map over the chat, bigger (Esc or the button: back)
    var g = box._gm; if (!g) return;
    if (on && !g.hold) {
      g.hold = document.createElement('div'); g.hold.className = 'gmap-hold'; g.hold.style.height = box.offsetHeight + 'px';
      box.parentNode.insertBefore(g.hold, box);
      var ov = document.createElement('div'); ov.className = 'gmap-overlay';
      ov.addEventListener('click', function (e) { if (e.target === ov) gmBig(box, false); });
      ov.appendChild(box); document.body.appendChild(ov);
      g.btn.setAttribute('aria-label', 'Smaller map'); g.btn.title = 'Smaller map'; g.btn.innerHTML = GM_SMALL;
      g.btn.focus();
    } else if (!on && g.hold) {
      var ov2 = box.parentNode; g.hold.parentNode.replaceChild(box, g.hold); g.hold = null; if (ov2) ov2.remove();
      g.btn.setAttribute('aria-label', 'Bigger map'); g.btn.title = 'Bigger map'; g.btn.innerHTML = GM_BIG;
    } else return;
    if (g.ctrl) setTimeout(function () { g.ctrl.big(on); }, 0);
  }
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    var sheet = document.querySelector('.gm-sheet.on');
    if (sheet) { e.stopPropagation(); var b0 = sheet.closest('.gmap'); if (b0) gmSheetClose(b0); return; }
    var ov = document.querySelector('.gmap-overlay .gmap'); if (ov) { e.stopPropagation(); gmBig(ov, false); }
  }, true);
  var GM_BIG = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/></svg>';
  var GM_SMALL = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/></svg>';
  var GM_OUT = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>';
  var GM_DIR = gmLine(GM_I.go, 15);

  // ---- the full map in its own page (/map): the places in the address after # (never sent to the server) ----
  function gmB64(s) {
    var b = btoa(unescape(encodeURIComponent(s)));
    return b.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  function gmFullUrl(title, places) {
    var data = { title: title, places: places.map(function (p) {
      var q = { name: p.name, lat: +p.lat.toFixed(6), lon: +p.lon.toFixed(6), category: p.kind };
      if (p.ref) q.ref = p.ref; if (p.note) q.note = p.note; if (p.tip) q.tip = p.tip;
      return q; }) };
    return gmAbs(gmServer() + '/map') + '#' + gmB64(JSON.stringify(data));
  }
  window.ginkMapUrl = gmFullUrl;

  // ---- the places over the bottom of the map ----
  function gmCards(box) {
    var g = box._gm, places = g.places, strip = g.strip;
    strip.className = 'gm-cards' + (places.length === 1 ? ' one' : '');
    strip.setAttribute('role', 'list');
    strip.innerHTML = '';
    places.forEach(function (p, i) {
      var k = GM_KIND[p.kind], card = document.createElement('div');
      card.className = 'gm-card'; card.tabIndex = 0; card.setAttribute('role', 'listitem'); card.style.setProperty('--c', k[0]);
      card.innerHTML = '<div class="gm-ph">' + gmSvg(p.kind, 26) + '</div>' +
        '<div class="gm-tx"><span class="gm-nm"></span><span class="gm-meta"></span><span class="gm-open"></span></div>' +
        '<a class="gm-dir" target="_blank" rel="noopener">' + GM_DIR + '</a>';
      card.querySelector('.gm-nm').textContent = p.name; card.querySelector('.gm-nm').title = p.name;
      var dir = card.querySelector('.gm-dir'); dir.href = gmDirections(p);
      dir.setAttribute('aria-label', 'Directions to ' + p.name); dir.title = 'Directions';
      card.addEventListener('click', function (e) { if (e.target.closest('a')) return; gmChoose(box, i, true); });
      card.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); gmChoose(box, i, true); } });
      strip.appendChild(card);
      gmCard(box, i);
    });
  }
  function gmCard(box, i) {                           // a card's words and photo, from what's known about the place
    var g = box._gm, p = g.places[i], card = g.strip.children[i]; if (!card) return;
    var info = p.info || {}, label = info.label || GM_KIND[p.kind][1], rated = gmRatingHtml(info, false);
    var meta = card.querySelector('.gm-meta');
    meta.innerHTML = (rated ? '<span class="gm-rt">' + rated + '</span><span aria-hidden="true">·</span>' : '') + '<span class="gm-ct"></span>';
    meta.querySelector('.gm-ct').textContent = label + (info.cuisine ? ' · ' + info.cuisine : '');
    var open = card.querySelector('.gm-open'), html = gmOpenHtml(info);
    if (html) open.innerHTML = html;
    else if (p.note) { open.innerHTML = '<span class="gm-nt"></span>'; open.firstChild.textContent = p.note; }
    else open.innerHTML = '';
    card.setAttribute('aria-label', (i + 1) + '. ' + p.name + ', ' + label + (info.rating != null ? ', rated ' + info.rating + ' out of ' + (info.rating_scale || 5) : '') +
      (html ? ', ' + open.textContent : p.note ? '. ' + p.note : ''));
    var ph = card.querySelector('.gm-ph');
    if (info.photo && !gmSaver() && !ph.querySelector('img')) {
      var im = new Image(); im.alt = ''; im.decoding = 'async'; im.referrerPolicy = 'no-referrer';
      im.onload = function () { ph.appendChild(im); var ic = ph.querySelector('svg'); if (ic) ic.remove(); };
      im.src = gmAbsUrl(info.photo);
    }
  }
  function gmChoose(box, i, fromCard) {               // a card: the place on the map; that card again: its details
    var g = box._gm, again = g.sel === i;
    gmSelect(box, i, !fromCard);
    if (g.ctrl) g.ctrl.pick(i); else gmWake(box);
    if (again || (g.sheet && g.sheet.classList.contains('on'))) gmSheet(box, i);
  }
  function gmSelect(box, i, scroll) {
    var g = box._gm; if (!g) return; g.sel = i;
    var cards = g.strip.children;
    Array.prototype.forEach.call(cards, function (c, j) { c.classList.toggle('on', j === i); });
    var c = cards[i];
    if (scroll && c) {                                // only the strip moves, never the chat
      var left = c.offsetLeft - 12, view = [g.strip.scrollLeft, g.strip.scrollLeft + g.strip.clientWidth];
      if (c.offsetLeft < view[0] || c.offsetLeft + c.offsetWidth > view[1]) g.strip.scrollTo({ left: Math.max(0, left), behavior: 'smooth' });
    }
  }

  // ---- a place's details, over the map ----
  function gmSheetClose(box) {
    var g = box._gm; if (!g || !g.sheet) return;
    g.sheet.classList.remove('on'); g.sheet.setAttribute('aria-hidden', 'true');
    var c = g.strip.children[g.sel]; if (c) c.focus();
    if (g.ctrl) g.ctrl.declutter();
  }
  function gmSheet(box, i) {
    var g = box._gm, p = g.places[i]; if (!p) return;
    var info = p.info || {}, k = GM_KIND[p.kind], sh = g.sheet;
    if (!sh) {
      sh = g.sheet = document.createElement('div'); sh.className = 'gm-sheet'; sh.setAttribute('role', 'dialog');
      g.view.appendChild(sh);
    }
    sh.style.setProperty('--c', k[0]);
    sh.setAttribute('aria-label', p.name); sh.removeAttribute('aria-hidden');
    var photo = info.photo ? gmAbsUrl(info.photo) : '', label = info.label || k[1], rated = gmRatingHtml(info, true);
    var h = '<div class="gm-sh-ph' + (photo ? '' : ' none') + '">' + (photo ? '' : gmSvg(p.kind, 28)) +
            '<button type="button" class="gm-sh-x" aria-label="Close">' + gmLine(GM_I.close, 16) + '</button>' +
            (photo && info.photo_credit ? '<span class="gm-sh-cr"></span>' : '') + '</div>' +
            '<div class="gm-sh-body"><h3 class="gm-sh-nm"></h3><div class="gm-sh-meta">' +
            (rated ? '<span class="gm-rt">' + rated + '</span>' : '') + '<span class="gm-sh-kind"></span></div>';
    var open = gmOpenHtml(info);
    if (open || info.hours) {
      h += '<div class="gm-sh-open">' + (open || '') + (info.week ? '<button type="button" class="gm-sh-more" aria-expanded="false">Hours</button>' : '') + '</div>';
      if (info.week) {
        var today = (function () { var at = new Date(Date.now() + Number(info.utc_offset || 0) * 60000); return (at.getUTCDay() + 6) % 7; })();
        h += '<div class="gm-sh-hours">' + info.week.map(function (spans, d) {
          var t = !spans.length ? 'Closed' : (spans.length === 1 && spans[0][0] === 0 && spans[0][1] === 1440) ? 'Open 24 hours' :
                  spans.map(function (s) { return gmClock(s[0]) + '–' + gmClock(s[1]); }).join(', ');
          return '<div' + (d === today && info.utc_offset != null ? ' class="today"' : '') + '><span>' + gmText(gmDayName(d, true)) + '</span><span>' + gmText(t) + '</span></div>';
        }).join('') + '</div>';
      }
    }
    h += '<div class="gm-sh-acts"><a class="gm-sh-act go" target="_blank" rel="noopener" data-a="dir">' + gmLine(GM_I.go, 15) + 'Directions</a>' +
         (info.phone ? '<a class="gm-sh-act" data-a="tel">' + gmLine(GM_I.phone, 15) + 'Call</a>' : '') +
         (info.website ? '<a class="gm-sh-act" target="_blank" rel="noopener" data-a="web">' + gmLine(GM_I.web, 15) + 'Website</a>' : '') +
         '</div>';
    var rows = [];
    if (info.address) rows.push(['pin', 'address']);
    if (info.phone) rows.push(['phone', 'phone']);
    if (info.website) rows.push(['web', 'website']);
    if (!open && info.hours && !info.week) rows.push(['clock', 'hours']);
    if (info.wheelchair) rows.push(['access', 'wheelchair']);
    if (rows.length) h += '<div class="gm-sh-rows">' + rows.map(function (r) { return '<div data-r="' + r[1] + '">' + gmLine(GM_I[r[0]], 16) + '<span></span></div>'; }).join('') + '</div>';
    if (p.tip || p.note) h += '<div class="gm-sh-tip"></div>';
    h += '<div class="gm-sh-src"></div></div>';
    sh.innerHTML = h;
    sh.querySelector('.gm-sh-nm').textContent = p.name;
    sh.querySelector('.gm-sh-kind').textContent = label + (info.cuisine ? ' · ' + info.cuisine : '');
    if (photo) {
      sh.firstChild.style.backgroundImage = 'url("' + photo.replace(/["\\]/g, '') + '")';
      var cr = sh.querySelector('.gm-sh-cr');
      if (cr) {
        if (info.photo_page) { var a0 = document.createElement('a'); a0.href = info.photo_page; a0.target = '_blank'; a0.rel = 'noopener'; a0.textContent = 'Photo: ' + info.photo_credit; cr.appendChild(a0); }
        else cr.textContent = 'Photo: ' + info.photo_credit;
      }
    }
    var dir = sh.querySelector('[data-a="dir"]'); dir.href = gmDirections(p); dir.setAttribute('aria-label', 'Directions to ' + p.name);
    var tel = sh.querySelector('[data-a="tel"]'); if (tel) tel.href = 'tel:' + String(info.phone).replace(/[^\d+]/g, '');
    var web = sh.querySelector('[data-a="web"]'); if (web) web.href = info.website;
    Array.prototype.forEach.call(sh.querySelectorAll('.gm-sh-rows > div'), function (row) {
      var r = row.getAttribute('data-r'), span = row.lastChild;
      if (r === 'address') span.textContent = info.address;
      else if (r === 'phone') { var t2 = document.createElement('a'); t2.href = 'tel:' + String(info.phone).replace(/[^\d+]/g, ''); t2.textContent = info.phone; span.appendChild(t2); }
      else if (r === 'website') { var w2 = document.createElement('a'); w2.href = info.website; w2.target = '_blank'; w2.rel = 'noopener'; w2.textContent = info.website.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, ''); span.appendChild(w2); }
      else if (r === 'hours') span.textContent = info.hours;
      else if (r === 'wheelchair') span.textContent = info.wheelchair === 'yes' ? 'Wheelchair accessible' : info.wheelchair === 'limited' ? 'Partly wheelchair accessible' : 'Not wheelchair accessible';
    });
    var tip = sh.querySelector('.gm-sh-tip'); if (tip) tip.textContent = [p.tip, p.note].filter(Boolean).join(' — ');
    var src = sh.querySelector('.gm-sh-src'), bits = [];
    function link(text, href) { var a = document.createElement('a'); a.href = href; a.target = '_blank'; a.rel = 'noopener'; a.textContent = text; return a; }
    if (info.links && info.links.osm) bits.push(link('OpenStreetMap', info.links.osm));
    if (info.links && info.links.foursquare) bits.push(link('Powered by Foursquare', info.links.foursquare));
    if (!bits.length) bits.push(link('OpenStreetMap', gmOsm(p)));
    src.appendChild(document.createTextNode(info.found ? 'From ' : 'See it on '));
    bits.forEach(function (b, j) { if (j) src.appendChild(document.createTextNode(' · ')); src.appendChild(b); });
    if (!info.found) src.appendChild(document.createTextNode('. Nothing more is known about this place yet.'));
    var more = sh.querySelector('.gm-sh-more');
    if (more) more.onclick = function () {
      var list = sh.querySelector('.gm-sh-hours'), on = !list.classList.contains('on');
      list.classList.toggle('on', on); more.setAttribute('aria-expanded', on ? 'true' : 'false');
    };
    sh.querySelector('.gm-sh-x').onclick = function () { gmSheetClose(box); };
    sh.scrollTop = 0;
    sh.classList.add('on');
    setTimeout(function () { var x = sh.querySelector('.gm-sh-x'); if (x) x.focus({ preventScroll: true }); }, 30);
    if (g.ctrl) {
      g.ctrl.declutter();
      var wide = sh.offsetWidth && sh.offsetWidth < g.view.clientWidth - 120;
      if (g.ctrl.reveal) g.ctrl.reveal(i, wide ? sh.offsetWidth : 0);
    }
  }

  // ---- photos of the places, under the map: what to do there (two or more; not with Data saver) ----
  function gmGrid(box) {
    var g = box._gm, items = [];
    g.places.forEach(function (p, i) { if (p.info && p.info.photo) items.push(i); });
    if (gmSaver() || items.length < 2 || box.classList.contains('full')) { if (g.grid) { g.grid.remove(); g.grid = null; } return; }
    var grid = g.grid;
    if (!grid) { grid = g.grid = document.createElement('div'); box.insertBefore(grid, g.view.nextSibling); }
    items = items.slice(0, 6);
    grid.className = 'gm-grid' + (items.length === 2 || items.length === 4 ? ' two' : '');
    grid.innerHTML = '';
    items.forEach(function (i) {
      var p = g.places[i], info = p.info, t = document.createElement('button');
      t.type = 'button'; t.className = 'gm-tile'; t.style.setProperty('--c', GM_KIND[p.kind][0]);
      var cap = p.tip || p.name;
      t.setAttribute('aria-label', cap + (p.tip ? ', ' + p.name : '') + (info.photo_credit ? '. Photo: ' + info.photo_credit : ''));
      if (info.photo_credit) t.title = 'Photo: ' + info.photo_credit;
      t.innerHTML = '<img alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"><span class="gm-cap"><b></b>' + (p.tip ? '<span></span>' : '') + '</span>';
      t.querySelector('img').src = gmAbsUrl(info.photo);
      t.querySelector('img').onerror = function () { t.remove(); };
      t.querySelector('b').textContent = cap;
      if (p.tip) t.querySelector('.gm-cap span').textContent = p.name;
      t.addEventListener('click', function () { gmChoose(box, i, false); gmSheet(box, i); });
      grid.appendChild(t);
    });
  }
  function gmCredits(box) {                           // always in sight, one line: the map's data -- and Foursquare's
    var g = box._gm, fsq = g.places.some(function (p) { return p.info && p.info.rating_source === 'Foursquare'; });
    g.attr.innerHTML = '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap</a>' +
      '<a href="https://openmaptiles.org/" target="_blank" rel="noopener">© OpenMapTiles</a>' +
      '<a href="https://openfreemap.org/" target="_blank" rel="noopener">OpenFreeMap</a>' +
      (fsq ? '<a href="https://foursquare.com/" target="_blank" rel="noopener">Powered by Foursquare</a>' : '');
  }
  function gmApply(box, infos) {                      // what's known about the places came in
    var g = box._gm;
    infos.forEach(function (info, i) {
      var p = g.places[i]; if (!p || !info) return;
      p.info = info;
      if (info.label && p.kind === 'other' && info.kind && GM_KIND[info.kind]) p.kind = info.kind;
      // OpenStreetMap knows exactly where it is (a few hundred metres at most from where the answer put it)
      if (isFinite(info.lat) && isFinite(info.lon) && Math.abs(info.lat - p.lat) < 0.003 && Math.abs(info.lon - p.lon) < 0.003) {
        p.lat = info.lat; p.lon = info.lon;
      }
      var card = g.strip.children[i]; if (card) card.style.setProperty('--c', GM_KIND[p.kind][0]);
      gmCard(box, i);
      if (g.ctrl && g.ctrl.refresh) g.ctrl.refresh(i);
    });
    gmGrid(box); gmCredits(box);
    if (g.sheet && g.sheet.classList.contains('on') && g.sel >= 0) gmSheet(box, g.sel);
  }

  window.upgradeMaps = function (root) {             // ```map blocks -> live maps, by themselves
    Array.prototype.slice.call((root || document).querySelectorAll('.code-block')).forEach(function (block) {
      var label = block.querySelector('.code-block-label');
      var lang = (block.getAttribute('data-lang') || (label ? label.textContent : '')).trim().toLowerCase();
      if (lang !== 'map') return;
      var data; try { data = JSON.parse((block.querySelector('code') || block).textContent); } catch (e) { return; }
      var raw = (data && (data.places || data.markers)) || [];
      raw = raw.filter(function (p) { return p && (p.name || p.query); }).slice(0, 10);
      if (!raw.length) return;
      var title = String(data.title || (raw.length === 1 ? raw[0].name || raw[0].query : raw.length + ' places')).slice(0, 120);
      var full = block.hasAttribute('data-full');
      var box = document.createElement('div'); box.className = 'gmap' + (full ? ' full' : '');
      var view = document.createElement('div'); view.className = 'gmap-view'; view.setAttribute('role', 'region');
      view.setAttribute('aria-label', 'Map: ' + title);
      var canvas = document.createElement('div'); canvas.className = 'gm-canvas';
      var chip = document.createElement('div'); chip.className = 'gm-chip';
      chip.innerHTML = gmSvg('other', 15) + '<span></span>'; chip.lastChild.textContent = title;
      var tools = document.createElement('div'); tools.className = 'gm-tools';
      var btn = document.createElement('button'); btn.type = 'button'; btn.className = 'gm-bigbtn';
      btn.setAttribute('aria-label', 'Bigger map'); btn.title = 'Bigger map'; btn.innerHTML = GM_BIG;
      btn.addEventListener('click', function () { gmBig(box, !box._gm.hold); });
      var out = document.createElement('a'); out.className = 'gm-fullbtn'; out.target = '_blank'; out.rel = 'noopener';
      out.setAttribute('aria-label', 'Open the full map'); out.title = 'Open the full map'; out.innerHTML = GM_OUT;
      if (!full) { tools.appendChild(btn); tools.appendChild(out); }
      var foot = document.createElement('div'); foot.className = 'gm-foot';
      var attr = document.createElement('div'); attr.className = 'gm-attr';
      var strip = document.createElement('div');
      foot.appendChild(attr); foot.appendChild(strip);
      view.appendChild(canvas); view.appendChild(chip); view.appendChild(tools); view.appendChild(foot);
      box.appendChild(view);
      block.parentNode.replaceChild(box, block);
      box._gm = { canvas: canvas, view: view, strip: strip, attr: attr, btn: btn, places: [], sel: -1, ctrl: null, seen: false,
                  onPick: function (i, again) { gmSelect(box, i, true); if (again || (box._gm.sheet && box._gm.sheet.classList.contains('on'))) gmSheet(box, i); } };
      gmCredits(box);
      Promise.all(raw.map(function (p) {              // coordinates given, or looked up by name / address
        var lat = parseFloat(p.lat), lon = parseFloat(p.lon != null ? p.lon : p.lng);
        var place = { name: String(p.name || p.query).slice(0, 120), note: String(p.note || '').slice(0, 240),
                      tip: String(p.tip || '').slice(0, 80), category: p.category, kind: '', lat: lat, lon: lon,
                      ref: /^(osm:(node|way|relation)\/\d+|fsq:[A-Za-z0-9]{8,40})$/.test(String(p.ref || '')) ? String(p.ref) : '' };
        place.kind = gmKind({ category: p.category || p.kind || p.type, name: place.name, note: place.note });
        if (isFinite(lat) && isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180 && !(lat === 0 && lon === 0))
          return Promise.resolve(place);
        return gmGeocode(p.query || p.name).then(function (g) {
          if (!g) return null; place.lat = g.lat; place.lon = g.lon; if (!place.ref && g.ref) place.ref = g.ref; return place;
        });
      })).then(function (found) {
        var places = found.filter(Boolean);
        box._gm.places = places;
        if (!places.length) {
          view.remove(); var n = document.createElement('div'); n.className = 'gmap-note';
          n.textContent = 'Couldn’t find these places on the map.'; box.appendChild(n); return;
        }
        out.href = gmFullUrl(title, places);
        gmCards(box);
        if (raw.length > places.length) {
          var miss = document.createElement('div'); miss.className = 'gmap-note';
          miss.textContent = (raw.length - places.length) + ' place' + (raw.length - places.length === 1 ? '' : 's') + ' couldn’t be found on the map.';
          box.appendChild(miss);
        }
        if (GM_SEEN && !full) GM_SEEN.observe(box); else gmWake(box);
        gmDetails(places).then(function (infos) { gmApply(box, infos); out.href = gmFullUrl(title, places); });
      });
    });
  };
  window.ginkMapCenter = function (box) { var g = box && box._gm; return g && g.ctrl && g.ctrl.center ? g.ctrl.center() : null; };

  // ============================ voice messages ============================
  // Press and hold the microphone: record; let go: send. A quick tap still dictates into the box.
  var VM = { timer: 0, on: false, rec: null, chunks: [], start: 0, tick: 0, stream: null, swallow: false, cancel: false };
  function vmBar() {
    var bar = document.getElementById('vm-bar');
    if (!bar) {
      bar = document.createElement('div'); bar.id = 'vm-bar'; bar.setAttribute('role', 'status');
      bar.innerHTML = '<span class="dot"></span><span class="tm">0:00</span><span class="hint"></span>';
      var wrap = document.getElementById('composer') || document.getElementById('composer-wrap') || document.body;
      if (getComputedStyle(wrap).position === 'static') wrap.style.position = 'relative';
      wrap.appendChild(bar);
    }
    return bar;
  }
  function vmShow(on, hint) {
    var bar = vmBar(), mic = document.getElementById('mic');
    bar.classList.toggle('on', on); if (mic) mic.classList.toggle('vm-rec', on);
    if (hint) bar.querySelector('.hint').textContent = hint;
    clearInterval(VM.tick);
    if (on) {
      VM.start = Date.now(); bar.querySelector('.tm').textContent = '0:00';
      VM.tick = setInterval(function () {
        var s = Math.floor((Date.now() - VM.start) / 1000);
        bar.querySelector('.tm').textContent = Math.floor(s / 60) + ':' + ('0' + s % 60).slice(-2);
        if (s >= 120) vmStop(false);                    // two minutes at most
      }, 250);
    }
  }
  function vmPageRecorder() { return window.ginkVoiceRecorder === 'page' && window.MediaRecorder && navigator.mediaDevices; }
  function vmStart() {
    if (VM.on) return;
    VM.on = true; VM.swallow = true; VM.cancel = false;
    if (!vmPageRecorder()) {                          // the apps: their own microphone code records
      vmShow(true, 'Listening… speak, then pause · Esc to cancel');
      ginkEmit('voice_message', { action: 'start' });
      return;
    }
    vmShow(true, 'Recording · let go to send · Esc to cancel');
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      if (!VM.on) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
      VM.stream = stream; VM.chunks = [];
      var type = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'].filter(function (t) {
        try { return MediaRecorder.isTypeSupported(t); } catch (e) { return false; } })[0];
      var rec = type ? new MediaRecorder(stream, { mimeType: type }) : new MediaRecorder(stream);
      VM.rec = rec;
      rec.ondataavailable = function (e) { if (e.data && e.data.size) VM.chunks.push(e.data); };
      rec.onstop = function () {
        stream.getTracks().forEach(function (t) { t.stop(); });
        var secs = Math.round((Date.now() - VM.start) / 1000), blob = new Blob(VM.chunks, { type: rec.mimeType || type || 'audio/webm' });
        VM.rec = null; VM.stream = null;
        if (VM.cancel || secs < 1 || !blob.size) return;
        var fmt = /mp4/.test(blob.type) ? 'm4a' : /ogg/.test(blob.type) ? 'ogg' : 'webm', r = new FileReader();
        r.onload = function () {
          ginkEmit('voice_message', { action: 'done', data: String(r.result).split(',')[1] || '', format: fmt, secs: secs,
                                      url: URL.createObjectURL(blob) });
        };
        r.readAsDataURL(blob);
      };
      rec.start();
    }).catch(function () {
      VM.on = false; vmShow(false);
      lmSay('Allow the microphone to send voice messages.');
    });
  }
  function vmStop(cancel) {
    clearTimeout(VM.timer);
    if (!VM.on) return;
    VM.on = false; VM.cancel = !!cancel; vmShow(false);
    if (VM.rec) { try { VM.rec.stop(); } catch (e) {} }
    else if (VM.stream) VM.stream.getTracks().forEach(function (t) { t.stop(); });
    if (!vmPageRecorder()) ginkEmit('voice_message', { action: cancel ? 'cancel' : 'stop' });
  }
  window.voiceMessageDone = function () { if (VM.on) { VM.on = false; vmShow(false); } };   // the apps: listening ended
  window.markVoiceMessage = function (url, secs, text) {   // the message you just sent was a voice message
    var rows = Array.prototype.slice.call(document.querySelectorAll('#feed .row.user')).reverse(), row = rows[0];
    if (text) row = rows.filter(function (r) { var b = r.querySelector('.bubble'); return b && b.innerText.trim() === String(text).trim(); })[0];
    if (!row || row.querySelector('.vmsg')) return;
    var v = document.createElement('div'); v.className = 'vmsg';
    if (url) { v.appendChild(window.makeVoiceNote(url, { secs: secs, name: 'Voice message.' + (/mp4/.test(url) ? 'm4a' : 'webm') })); }
    else {
      var label = document.createElement('span'); label.textContent = '🎤 Voice message' + (secs ? ' · ' + Math.floor(secs / 60) + ':' + ('0' + secs % 60).slice(-2) : '');
      v.appendChild(label);
    }
    row.insertBefore(v, row.firstChild);
  };

  // ============================ voice notes (0.1.172) ============================
  // Voice messages and Gink's spoken replies as a player like a messaging app's. makeVoiceNote(src, opts) -> the
  // element; addVoiceNote(messageId, src, opts) puts one in a reply (opts.autoplay plays it at once).
  var VN_ICONS = {
    play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>',
    pause: '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6.5" y="5" width="4" height="14" rx="1.2"/><rect x="13.5" y="5" width="4" height="14" rx="1.2"/></svg>',
    down: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11M7 10.5l5 5 5-5M5 19.5h14"/></svg>'
  };
  var VN = { playing: null, speeds: [1, 1.5, 2] };
  function vnTime(s) { s = Math.max(0, Math.round(s || 0)); return Math.floor(s / 60) + ':' + ('0' + s % 60).slice(-2); }
  function vnSeedBars(n, seed) {                     // a calm, even shape until the real one is known
    var out = [], x = (seed | 0) || 7;
    for (var i = 0; i < n; i++) { x = (x * 1103515245 + 12345) & 0x7fffffff; out.push(0.25 + 0.55 * ((x % 1000) / 1000) * (0.6 + 0.4 * Math.sin(i / 3))); }
    return out;
  }
  function vnPeaks(src, n, done) {                   // the real waveform, from the sound itself (when the browser can)
    var AC = window.AudioContext || window.webkitAudioContext; if (!AC || !window.fetch) return;
    fetch(src).then(function (r) { return r.arrayBuffer(); }).then(function (buf) {
      var ctx = new AC();
      return new Promise(function (ok, no) {
        var pr = ctx.decodeAudioData(buf, ok, no);                   // newer browsers also return a promise:
        if (pr && pr.catch) pr.catch(function () {});                 // its failure is handled by no() already
      }).then(function (audio) {
        var data = audio.getChannelData(0), step = Math.max(1, Math.floor(data.length / n)), peaks = [], top = 0;
        for (var i = 0; i < n; i++) {
          var m = 0; for (var j = i * step, e = Math.min(data.length, j + step); j < e; j += 16) { var v = Math.abs(data[j]); if (v > m) m = v; }
          peaks.push(m); if (m > top) top = m;
        }
        if (ctx.close) ctx.close();
        done(peaks.map(function (p) { return top ? Math.max(0.12, p / top) : 0.12; }), audio.duration);
      }, function () { if (ctx.close) ctx.close(); });
    }).catch(function () {});
  }
  window.makeVoiceNote = function (src, opts) {
    opts = opts || {};
    var n = 36, box = document.createElement('div'); box.className = 'gvn'; box.setAttribute('role', 'group');
    box.setAttribute('aria-label', opts.from === 'gink' ? 'Gink\u2019s voice note' : 'Voice message');
    var audio = document.createElement('audio'); audio.preload = 'metadata'; audio.src = src;
    var play = document.createElement('button'); play.type = 'button'; play.className = 'gvn-play'; play.innerHTML = VN_ICONS.play;
    play.setAttribute('aria-label', 'Play');
    var wave = document.createElement('div'); wave.className = 'gvn-wave'; wave.tabIndex = 0; wave.setAttribute('role', 'slider');
    wave.setAttribute('aria-label', 'Position'); wave.setAttribute('aria-valuemin', '0');
    var bars = vnSeedBars(n, String(src).length);
    wave.innerHTML = bars.map(function (h) { return '<i style="height:' + Math.round(h * 100) + '%"></i>'; }).join('');
    var time = document.createElement('span'); time.className = 'gvn-time'; time.textContent = opts.secs ? vnTime(opts.secs) : '0:00';
    var speed = document.createElement('button'); speed.type = 'button'; speed.className = 'gvn-speed'; speed.textContent = '1\u00d7';
    speed.setAttribute('aria-label', 'Playback speed');
    var dl = document.createElement('a'); dl.className = 'gvn-dl'; dl.href = src; dl.download = opts.name || 'Gink voice note.wav';
    dl.setAttribute('aria-label', 'Download'); dl.title = 'Download'; dl.innerHTML = VN_ICONS.down;
    box.appendChild(play); box.appendChild(wave); box.appendChild(time); box.appendChild(speed); box.appendChild(dl); box.appendChild(audio);
    function paint() {
      var d = audio.duration && isFinite(audio.duration) ? audio.duration : (opts.secs || 0), at = audio.currentTime || 0;
      var lit = d ? Math.round(n * at / d) : 0;
      Array.prototype.forEach.call(wave.children, function (b, i) { b.classList.toggle('on', i < lit); });
      time.textContent = vnTime(audio.paused && !at ? d : at);
      wave.setAttribute('aria-valuemax', String(Math.round(d))); wave.setAttribute('aria-valuenow', String(Math.round(at)));
      wave.setAttribute('aria-valuetext', vnTime(at) + ' of ' + vnTime(d));
    }
    function setPlaying(on) { play.innerHTML = on ? VN_ICONS.pause : VN_ICONS.play; play.setAttribute('aria-label', on ? 'Pause' : 'Play'); }
    box.play = function () {
      if (VN.playing && VN.playing !== audio) VN.playing.pause();         // one voice at a time
      VN.playing = audio; var p = audio.play(); if (p && p.catch) p.catch(function () { setPlaying(false); });
    };
    play.addEventListener('click', function () { if (audio.paused) box.play(); else audio.pause(); });
    audio.addEventListener('play', function () { setPlaying(true); });
    audio.addEventListener('pause', function () { setPlaying(false); paint(); });
    audio.addEventListener('ended', function () { setPlaying(false); audio.currentTime = 0; paint(); });
    audio.addEventListener('timeupdate', paint);
    audio.addEventListener('loadedmetadata', paint);
    function seekTo(x) {
      var r = wave.getBoundingClientRect(), d = audio.duration;
      if (!d || !isFinite(d) || !r.width) return;
      audio.currentTime = Math.max(0, Math.min(d, d * (x - r.left) / r.width)); paint();
    }
    wave.addEventListener('pointerdown', function (e) { seekTo(e.clientX); });
    wave.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault(); audio.currentTime = Math.max(0, (audio.currentTime || 0) + (e.key === 'ArrowRight' ? 5 : -5)); paint();
      } else if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); play.click(); }
    });
    speed.addEventListener('click', function () {
      var i = (VN.speeds.indexOf(audio.playbackRate) + 1) % VN.speeds.length;
      audio.playbackRate = VN.speeds[i]; speed.textContent = String(VN.speeds[i]) + '\u00d7';
    });
    vnPeaks(src, n, function (peaks) {
      Array.prototype.forEach.call(wave.children, function (b, i) { b.style.height = Math.round(peaks[i] * 100) + '%'; });
      paint();
    });
    return box;
  };
  window.voiceNotePlaying = function () { return !!(VN.playing && !VN.playing.paused && !VN.playing.ended); };
  window.addVoiceNote = function (id, src, opts) {
    var el = document.getElementById(id); if (!el || !src) return null;
    opts = opts || {};
    var old = el.querySelector('.gvn, .gvn-note'); if (old) old.parentNode.removeChild(old);
    var vn = window.makeVoiceNote(src, { name: opts.name || 'Gink voice note.wav', from: 'gink', secs: opts.secs });
    var bar = el.querySelector('.gactions');
    el.insertBefore(vn, bar || null);
    if (opts.autoplay) vn.play();
    return vn;
  };
  window.voiceNoteBusy = function (id, on, why) {    // while the voice is made; why: it couldn't be
    var el = document.getElementById(id); if (!el) return;
    var note = el.querySelector('.gvn-note');
    if (on) {
      if (!note) { note = document.createElement('span'); note.className = 'gvn-note'; el.insertBefore(note, el.querySelector('.gactions') || null); }
      note.textContent = 'Making a voice note\u2026';
    } else if (note) {
      if (why) { note.textContent = String(why); setTimeout(function () { if (note.parentNode) note.parentNode.removeChild(note); }, 6000); }
      else note.parentNode.removeChild(note);
    }
  };
  document.addEventListener('pointerdown', function (e) {
    var mic = e.target.closest && e.target.closest('#mic'); if (!mic || mic.disabled || e.button > 0) return;
    VM.swallow = false; clearTimeout(VM.timer);
    VM.timer = setTimeout(vmStart, 380);                // held: a voice message
  });
  document.addEventListener('pointerup', function () { clearTimeout(VM.timer); if (VM.on && vmPageRecorder()) vmStop(false); });
  document.addEventListener('pointercancel', function () { clearTimeout(VM.timer); if (VM.on) vmStop(true); });
  document.addEventListener('click', function (e) {    // after holding, the release isn't a tap (no dictation)
    if (VM.swallow && e.target.closest && e.target.closest('#mic')) { e.preventDefault(); e.stopImmediatePropagation(); VM.swallow = false; }
  }, true);
  document.addEventListener('contextmenu', function (e) { if (e.target.closest && e.target.closest('#mic')) e.preventDefault(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && VM.on) vmStop(true); });

  // ============================ screen view ============================
  // Live with the screen instead of the camera. Browsers share a screen, window or tab (getDisplayMedia); the apps
  // send frames themselves (liveScreenFrame). openScreenView(question) starts it -- and asks -- by itself.
  window.GINK_SCREEN_RE = /\b(?:look at|see|check|read|watch|what'?s on|whats on|what is on|help me with|explain|share)\b[^.?!\n]{0,40}\bmy (?:screen|display|monitor)\b|\bscreen ?shar(?:e|ing)\b|\bshare (?:my |the )?screen\b/i;
  window.screenViewAvailable = function () {
    return !!(window.GINK_NATIVE_SCREEN || (navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia));
  };
  window.liveScreenFrame = function (dataUrl) {      // the apps: the newest picture of the screen
    if (!LIVE || !LIVE.screen || LIVE.stream) return;
    var img = LIVE.el.querySelector('img.live-shot'); if (!img) return;
    img.onload = function () { if (LIVE && LIVE.pendingQ && LIVE.ask) { var q = LIVE.pendingQ; LIVE.pendingQ = ''; LIVE.ask(q); } };
    img.src = dataUrl;
  };
  window.openScreenView = function (question) {
    if (!window.screenViewAvailable()) { lmSay('Screen view isn’t available here: use the Gink app or a computer browser.'); return false; }
    window.LIVE_PENDING = String(question || '');
    if (window.openLive) openLive('screen');
    return true;
  };
"""


def inject(page: str) -> str:
    """Adds the maps, voice messages and screen view to the chat page."""
    i = page.index("</style>")
    page = page[:i] + CSS + page[i:]
    i = page.rindex("</script>")
    return page[:i] + JS + page[i:]


# The map alone (0.1.174): for the full map's own page (ui/full_map.py -> /map)
MAP_CSS = CSS[CSS.index("  /* ---------- maps in answers"):CSS.index("  /* ---------- voice messages")]
MAP_JS = JS[:JS.index("  // ============================ maps in answers")].split("window.lmSay = lmSay;")[0] + \
    "window.lmSay = lmSay;\n" + JS[JS.index("  // ============================ maps in answers"):JS.index("  // ============================ voice messages")]
