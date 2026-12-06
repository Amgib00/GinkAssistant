"""
The full map (0.1.174): Gink's map in a page of its own -- /map on Gink's server (built into web_app/map.html by
tools/build_web_app.py, from the chat page's own map: ui/live_media.py).

Opened from a map in a chat ("Open the full map"), from the CLI (gink places ... --open), from the SDKs (map_url) and
in the developer console; Gink Genie's pages can show it in a frame (?embed=1). The places come in the address after
the # -- which browsers never send to a server -- as base64url JSON {"title", "places": [{"name", "lat", "lon",
"ref"?, "category"?, "note"?, "tip"?}]}; or ?place=Name|lat|lon (one or more, for a hand-written link); or ?q=bars near
Westlands, Nairobi (real places, looked up through the server). The search bar finds places by what they are and where
("pharmacies near Yaba, Lagos") and the chips find them around the middle of the map. Light or dark like the device, or ?theme=.
"""

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<meta name="color-scheme" content="light dark">
<title>Gink map</title>
<style>
  :root { --bg: #FFFFFF; --surface: #F6F7F5; --elevated: #F1F2EF; --border: #E2E4E0; --text-main: #16181B; --text-muted: #5B6068;
          --accent: #2F6B1F; --on-accent: #FFFFFF; }
  body.theme-dark { --bg: #0E131B; --surface: #111823; --elevated: #151D29; --border: #243042; --text-main: #F3F5F8;
                    --text-muted: #A3ACB8; --accent: #8BC34A; --on-accent: #0E131B; }
  html, body { height: 100%; margin: 0; }
  body { font: 15px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text-main);
         -webkit-font-smoothing: antialiased; overflow: hidden; }
  #map { position: fixed; left: 0; top: 0; right: 0; bottom: 0; }
  #map .gmap.full .gm-chip { display: none; }
  #map .gmap.full .maplibregl-ctrl-top-right { top: 112px; }
  body.embed #map .gmap.full .maplibregl-ctrl-top-right { top: 0; }
  body.embed #map .gmap.full .gm-chip { display: flex; }
  #top { position: fixed; left: 12px; right: 12px; top: 12px; z-index: 20; max-width: 640px; pointer-events: none; }
  #top > * { pointer-events: auto; }
  body.embed #top { display: none; }
  body.sheet-on #top { display: none; }                    /* a place's details: they have the top */
  @media (min-width: 900px) { body.sheet-on #top { display: block; left: 396px; } }
  #find { display: flex; align-items: center; height: 46px; padding: 0 6px 0 14px; border-radius: 23px; background: var(--bg);
          box-shadow: 0 2px 10px rgba(0,0,0,.18), 0 0 0 1px rgba(0,0,0,.05); }
  body.theme-dark #find { background: #0B0F15; box-shadow: 0 2px 12px rgba(0,0,0,.55), 0 0 0 1px rgba(255,255,255,.1); }
  #find svg { flex: none; color: var(--text-muted); }
  #find input { flex: 1; min-width: 0; height: 100%; margin: 0 8px; border: 0; outline: 0; background: transparent; color: inherit;
                font: inherit; font-size: 16px; }
  #find button { flex: none; height: 34px; padding: 0 14px; border: 0; border-radius: 17px; background: var(--accent);
                 color: var(--on-accent); font: inherit; font-weight: 650; cursor: pointer; }
  #find:focus-within { box-shadow: 0 0 0 2px var(--accent), 0 2px 10px rgba(0,0,0,.18); }
  #chips { display: flex; margin-top: 10px; overflow-x: auto; scrollbar-width: none; padding-bottom: 2px; }
  #chips::-webkit-scrollbar { display: none; }
  #chips button { flex: none; margin-right: 8px; height: 34px; padding: 0 14px; border: 0; border-radius: 17px; background: var(--bg);
                  color: var(--text-main); font: inherit; font-size: 14px; font-weight: 600; cursor: pointer;
                  box-shadow: 0 1px 6px rgba(0,0,0,.16), 0 0 0 1px rgba(0,0,0,.05); }
  body.theme-dark #chips button { background: #0B0F15; box-shadow: 0 1px 6px rgba(0,0,0,.5), 0 0 0 1px rgba(255,255,255,.1); }
  #chips button[aria-pressed="true"] { background: var(--accent); color: var(--on-accent); }
  #chips button:focus-visible, #find button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  #say { margin-top: 10px; display: none; padding: 9px 14px; border-radius: 12px; background: var(--bg); color: var(--text-main);
         font-size: 14px; box-shadow: 0 1px 6px rgba(0,0,0,.16); width: max-content; max-width: 100%; box-sizing: border-box; }
  #say.on { display: block; }
  body.theme-dark #say { background: #0B0F15; }
  #empty { position: fixed; left: 0; right: 0; top: 50%; transform: translateY(-50%); text-align: center; padding: 0 24px;
           color: var(--text-muted); }
  #empty h1 { margin: 0 0 6px; font-size: 22px; color: var(--text-main); }
  #empty[hidden] { display: none; }
  #brand { position: fixed; left: 12px; bottom: 10px; z-index: 4; font-size: 12px; color: var(--text-muted); display: none; }
  @media (max-width: 560px) { #top { left: 8px; right: 8px; top: 8px; } #find { height: 44px; } }
/*__MAP_CSS__*/
</style>
</head>
<body>
<div id="map"></div>
<div id="top" role="search">
  <form id="find" action="#" autocomplete="off">
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
    <input id="q" type="search" enterkeyhint="search" aria-label="Search for places" placeholder="Pharmacies near Yaba, cafés in Accra…">
    <button type="submit">Search</button>
  </form>
  <div id="chips" role="group" aria-label="Find around the middle of the map"></div>
  <div id="say" role="status" aria-live="polite"></div>
</div>
<div id="empty" hidden><h1>Find places</h1><p>Search for what you need and where &mdash; or open a map from a chat with Gink.</p></div>
<script>
function ginkEmit() {}
/*__MAP_JS__*/
(function () {
  var params = new URLSearchParams(location.search), embed = params.get('embed') === '1';
  var dark = params.get('theme') === 'dark' || (params.get('theme') !== 'light' && window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
  document.body.classList.toggle('theme-dark', !!dark);
  document.body.classList.toggle('embed', embed);
  window.GINK_ICONS = '';
  var host = document.getElementById('map'), say = document.getElementById('say'), q = document.getElementById('q');
  var empty = document.getElementById('empty'), chips = document.getElementById('chips'), last = null;
  var KINDS = [['food', 'Restaurants'], ['cafe', 'Cafés'], ['bar', 'Bars'], ['hotel', 'Hotels'], ['pharmacy', 'Pharmacies'],
               ['money', 'Banks & ATMs'], ['market', 'Markets'], ['sight', 'Things to see']];
  function tell(text) { say.textContent = text || ''; say.classList.toggle('on', !!text); }
  function valid(p) { return p && p.name && isFinite(p.lat) && isFinite(p.lon) && Math.abs(p.lat) <= 90 && Math.abs(p.lon) <= 180; }
  function show(data) {
    var places = ((data && data.places) || []).filter(valid).slice(0, 10);
    host.innerHTML = '';
    empty.hidden = !!places.length;
    if (!places.length) return false;
    var block = document.createElement('div'); block.className = 'code-block'; block.setAttribute('data-lang', 'map');
    block.setAttribute('data-full', '');
    var code = document.createElement('code'); code.textContent = JSON.stringify({ title: data.title || '', places: places });
    block.appendChild(code); host.appendChild(block);
    window.upgradeMaps(host);
    document.title = (data.title ? data.title + ' — ' : '') + 'Gink map';
    last = places;
    return true;
  }
  function fromHash() {
    var h = location.hash.slice(1); if (!h) return null;
    try { var b = h.replace(/-/g, '+').replace(/_/g, '/'); while (b.length % 4) b += '='; return JSON.parse(decodeURIComponent(escape(atob(b)))); }
    catch (e) { try { return JSON.parse(decodeURIComponent(h)); } catch (e2) { return null; } }
  }
  function fromQuery() {
    var ps = params.getAll('place'); if (!ps.length) return null;
    return { title: params.get('title') || '', places: ps.map(function (s) {
      var a = s.split('|'); return { name: a[0], lat: parseFloat(a[1]), lon: parseFloat(a[2]), category: a[3] || '', note: a[4] || '' };
    }) };
  }
  function far(m) { return m == null ? '' : m < 1000 ? m + ' m' : (m / 1000).toFixed(1) + ' km'; }
  function asMap(j) {
    return { title: j.title || '', places: (j.places || []).map(function (p) {
      return { name: p.name, lat: p.lat, lon: p.lon, category: p.kind, ref: p.ref || '',
               note: [p.label, far(p.distance)].filter(Boolean).join(' · ') };
    }) };
  }
  function nearby(url, what) {
    tell('Looking for ' + what + '…');
    return fetch(url).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) {
        if (!x.ok) { tell((x.j && (x.j.detail || x.j.error)) || 'That didn’t work. Please try again.'); return; }
        if (!show(asMap(x.j))) { tell('No ' + what + ' found here on ' + (x.j.source || 'OpenStreetMap') + '.'); return; }
        tell(x.j.places.length + ' ' + what + ' · from ' + (x.j.source || 'OpenStreetMap'));
        setTimeout(function () { tell(''); }, 4000);
      }).catch(function () { tell('You’re offline. Try again when you’re back online.'); });
  }
  function search(text) {
    text = String(text || '').trim(); if (!text) return;
    Array.prototype.forEach.call(chips.children, function (c) { c.setAttribute('aria-pressed', 'false'); });
    tell('Looking…');
    var c = window.ginkMapCenter(host.querySelector('.gmap')), at = c ? '&lat=' + c.lat.toFixed(5) + '&lon=' + c.lon.toFixed(5) : '';
    fetch('/places/nearby?limit=10&q=' + encodeURIComponent(text) + at).then(function (r) {
      if (r.status === 422) {                          // not "a kind of place somewhere": the place itself
        return fetch('/geo/search?limit=5&q=' + encodeURIComponent(text)).then(function (r2) { return r2.json(); }).then(function (j) {
          var ps = (j.places || []).map(function (p) { return { name: p.name || text, lat: p.lat, lon: p.lon, note: p.display || '',
                                                                 ref: p.osm ? 'osm:' + p.osm : '' }; });
          if (!show({ title: text, places: ps })) tell('Nothing found for “' + text + '”.'); else tell('');
        });
      }
      return r.json().then(function (j) {
        if (!r.ok) { tell(j.detail || 'That didn’t work. Please try again.'); return; }
        if (!show(asMap(j))) tell('No places found for “' + text + '” on ' + (j.source || 'OpenStreetMap') + '.');
        else { tell(j.places.length + ' places · from ' + (j.source || 'OpenStreetMap')); setTimeout(function () { tell(''); }, 4000); }
      });
    }).catch(function () { tell('You’re offline. Try again when you’re back online.'); });
  }
  KINDS.forEach(function (k) {
    var b = document.createElement('button'); b.type = 'button'; b.textContent = k[1]; b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', function () {
      var box = host.querySelector('.gmap'), c = window.ginkMapCenter(box);
      if (!c && last && last.length) c = { lat: last[0].lat, lon: last[0].lon };
      if (!c) { q.focus(); tell('Search for a place first, like “' + k[1].toLowerCase() + ' near Yaba, Lagos”.'); return; }
      Array.prototype.forEach.call(chips.children, function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      nearby('/places/nearby?limit=10&kind=' + k[0] + '&lat=' + c.lat.toFixed(5) + '&lon=' + c.lon.toFixed(5), k[1].toLowerCase());
    });
    chips.appendChild(b);
  });
  document.getElementById('find').addEventListener('submit', function (e) { e.preventDefault(); search(q.value); });
  window.addEventListener('hashchange', function () { var d = fromHash(); if (d) show(d); });
  if (window.MutationObserver) new MutationObserver(function () {
    document.body.classList.toggle('sheet-on', !!host.querySelector('.gm-sheet.on'));
  }).observe(host, { subtree: true, attributes: true, attributeFilter: ['class'] });
  var start = fromHash() || fromQuery();
  if (start && show(start)) { if (start.title) q.placeholder = start.title; }
  else if (params.get('q')) { q.value = params.get('q'); search(params.get('q')); }
  else empty.hidden = false;
})();
</script>
</body>
</html>
"""


def page() -> str:
    """The page, with the chat page's own map in it."""
    from .live_media import MAP_CSS, MAP_JS
    return PAGE.replace("/*__MAP_CSS__*/", MAP_CSS, 1).replace("/*__MAP_JS__*/", MAP_JS, 1)
