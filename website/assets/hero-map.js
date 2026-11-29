// The home page's map is a real one (0.1.166): the vector map the apps draw -- MapLibre GL, Gink's light style,
// OpenStreetMap data -- from this website's own files (assets/vendor, assets/map: nothing from anyone else). The picture
// under it (assets/hero-map.png, the same map) shows until the map is drawn, and stays when it can't be: no WebGL 2,
// a visitor saving data, or the pieces didn't load. Drag the map; zoom with two fingers, or Ctrl/Cmd and scroll -- a
// plain scroll still scrolls the page.
(function () {
  var box = document.querySelector("[data-hero-map]");
  if (!box || !window.fetch || !window.JSON || !document.createElement("canvas").getContext) return;
  var conn = navigator.connection || {};
  if (conn.saveData || /(^|-)2g$/.test(conn.effectiveType || "")) return;
  try { if (window.matchMedia && matchMedia("(prefers-reduced-data: reduce)").matches) return; } catch (e) { /* older engines */ }
  try { if (!document.createElement("canvas").getContext("webgl2")) return; } catch (e) { return; }
  var meta = document.querySelector('meta[name="gink-build"]'), v = meta ? meta.getAttribute("content") : "";
  var pins = Array.prototype.map.call(box.querySelectorAll(".pin[data-at]"), function (el) {
    var at = el.getAttribute("data-at").split(",");
    return { el: el, lnglat: [parseFloat(at[1]), parseFloat(at[0])] };
  });
  if (!pins.length) return;
  var WIDTH = 400, PAD = { top: 70, bottom: 26, left: 46, right: 46 };     // the picture's own framing (400 x 176)

  function padding() {                                     // the same framing at this card's width
    var k = (box.clientWidth || WIDTH) / WIDTH, out = {};
    for (var side in PAD) out[side] = Math.round(PAD[side] * k);
    return out;
  }

  function draw() {
    var ml = window.maplibregl;
    if (!ml || !ml.Map) return;
    fetch("assets/map/style.json?v=" + v).then(function (r) {
      if (!r.ok) throw new Error("no map style");
      return r.text();
    }).then(function (text) {
      var base = new URL("assets/map", document.baseURI).href;  // whole addresses: the map's worker fetches the tiles
      var style = JSON.parse(text.split("GINK_MAP").join(base)), src = style.sources.omt, area = src.bounds;
      var ink = style.metadata || {}, live = document.createElement("div"), shown = false, failed = false, moved = false;
      var bounds = new ml.LngLatBounds();
      pins.forEach(function (p) { bounds.extend(p.lnglat); });
      live.className = "map-live";
      box.insertBefore(live, box.querySelector(".pin"));
      var map = new ml.Map({
        container: live, style: style, bounds: bounds, fitBoundsOptions: { padding: padding() },
        minZoom: src.minzoom, maxZoom: 16.5, maxBounds: [[area[0], area[1]], [area[2], area[3]]],
        attributionControl: false, cooperativeGestures: true, keyboard: false, boxZoom: false, dragRotate: false,
        pitchWithRotate: false, touchPitch: false, renderWorldCopies: false, fadeDuration: 0
      });
      if (map.touchZoomRotate) map.touchZoomRotate.disableRotation();
      map.getCanvas().setAttribute("tabindex", "-1");     // part of the picture of a chat: not a stop for the Tab key

      function place() {
        pins.forEach(function (p) {
          var q = map.project(p.lnglat);
          p.el.style.left = q.x + "px";
          p.el.style.top = q.y + "px";
        });
      }
      function quit() {
        try { map.remove(); } catch (e) { /* already gone */ }
        if (live.parentNode) live.parentNode.removeChild(live);
      }
      map.once("style.load", function () {                    // room for the pins: the map's own labels keep clear of them
        map.addImage("gink-pin-room", { width: 40, height: 40, data: new Uint8Array(40 * 40 * 4) });
        map.addSource("gink-pins", { type: "geojson", data: { type: "FeatureCollection", features: pins.map(function (p) {
          return { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: p.lnglat } };
        }) } });
        map.addLayer({ id: "gink-pins", type: "symbol", source: "gink-pins",
                       layout: { "icon-image": "gink-pin-room", "icon-allow-overlap": true }, paint: { "icon-opacity": 0 } });
      });
      var giveUp = setTimeout(function () { if (!shown) quit(); }, 30000);
      map.on("error", function () { if (!shown) failed = true; });
      map.on("styleimagemissing", function (e) {            // the style's two drawn images: road numbers, place dots
        var id = e.id, pr = 2, cv = document.createElement("canvas"), g;
        if (map.hasImage(id)) return;
        if (id === "gink-shield") {
          var sh = ink["gink:shield"] || ["#FFFFFF", "#C9C5BC"];
          cv.width = cv.height = 20 * pr; g = cv.getContext("2d"); g.scale(pr, pr);
          g.beginPath(); g.moveTo(5, 1); g.lineTo(15, 1); g.quadraticCurveTo(19, 1, 19, 5); g.lineTo(19, 15);
          g.quadraticCurveTo(19, 19, 15, 19); g.lineTo(5, 19); g.quadraticCurveTo(1, 19, 1, 15); g.lineTo(1, 5);
          g.quadraticCurveTo(1, 1, 5, 1); g.closePath();
          g.fillStyle = sh[0]; g.fill(); g.lineWidth = 1; g.strokeStyle = sh[1]; g.stroke();
          map.addImage(id, g.getImageData(0, 0, cv.width, cv.height), { pixelRatio: pr, stretchX: [[6 * pr, 14 * pr]],
                       stretchY: [[6 * pr, 14 * pr]], content: [4 * pr, 3 * pr, 16 * pr, 17 * pr] });
        } else if (id.indexOf("gink-poi-") === 0) {
          var dots = ink["gink:poi"] || {};
          cv.width = cv.height = 14 * pr; g = cv.getContext("2d"); g.scale(pr, pr);
          g.beginPath(); g.arc(7, 7, 6.2, 0, 2 * Math.PI); g.fillStyle = ink["gink:halo"] || "#FFFFFF"; g.fill();
          g.beginPath(); g.arc(7, 7, 4.5, 0, 2 * Math.PI); g.fillStyle = dots[id.slice(9)] || dots.other || "#868E96"; g.fill();
          map.addImage(id, g.getImageData(0, 0, cv.width, cv.height), { pixelRatio: pr });
        }
      });
      map.once("idle", function () {                          // drawn: over the picture, with the pins on their places
        clearTimeout(giveUp);
        if (failed || !map.querySourceFeatures("omt", { sourceLayer: "transportation" }).length) return quit();
        shown = true;
        place();
        box.classList.add("is-live");
        map.on("move", place);
      });
      map.on("dragstart", function () { moved = true; });
      map.on("zoomstart", function (e) { if (e.originalEvent) moved = true; });
      map.on("resize", function () {                        // a wider or narrower card: the same view, until it's moved
        if (!moved) map.fitBounds(bounds, { padding: padding(), duration: 0 });
        if (shown) place();
      });
    }).catch(function () { /* the picture stays */ });
  }

  function load() {
    var css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "assets/vendor/maplibre-gl.css?v=" + v;
    document.head.appendChild(css);
    var js = document.createElement("script");
    js.src = "assets/vendor/maplibre-gl.js?v=" + v;
    js.async = true;
    js.onload = draw;
    document.head.appendChild(js);
  }

  function soon() {                                          // after the page, when the map is (nearly) on screen
    var go = function () { (window.requestIdleCallback || function (f) { setTimeout(f, 200); })(load, { timeout: 1500 }); };
    if (!window.IntersectionObserver) return go();
    var seen = new IntersectionObserver(function (entries) {
      if (entries.some(function (e) { return e.isIntersecting; })) { seen.disconnect(); go(); }
    }, { rootMargin: "300px" });
    seen.observe(box);
  }
  if (document.readyState === "complete") soon();
  else window.addEventListener("load", soon);
})();
