/* Gink on the web -- the "bridge".
   The desktop app's chat page sends events (ginkEmit) to Python. On the web, this
   script handles them in the browser and talks ONLY to the Gink server that served
   the page (sign-in, AI, formatting, sync, images, voices).
   Chats are stored in the same format the desktop app syncs, so they appear on both. */
(function () {
  "use strict";
  var LS = window.localStorage;
  window.GINK_ICONS = "";              // the sources' real logos: this server's /icon/{host} (same site)
  function load(k, d) { try { var v = JSON.parse(LS.getItem(k)); return v == null ? d : v; } catch (e) { return d; } }
  function save(k, v) { try { LS.setItem(k, JSON.stringify(v)); } catch (e) {} }
  function tokenName(t) {             // the account's name rides in the sign-in token (for "Hi Ibrahim")
    try { var p = String(t || "").split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
          return String(JSON.parse(decodeURIComponent(escape(atob(p + "===".slice((p.length + 3) % 4))))).name || ""); } catch (e) { return ""; }
  }

  var W = {
    // "Remember me" off keeps the sign-in in sessionStorage (until the browser closes): read both
    token: LS.getItem("gink_token") || sessionStorage.getItem("gink_token") || "",
    email: LS.getItem("gink_email") || sessionStorage.getItem("gink_email") || "",
    name: LS.getItem("gink_name") || sessionStorage.getItem("gink_name") ||
          tokenName(LS.getItem("gink_token") || sessionStorage.getItem("gink_token")),
    model: LS.getItem("gink_model") || "", models: [],
    sessions: load("gink_sessions", {}), dirty: load("gink_dirty", {}), since: parseFloat(LS.getItem("gink_since") || "0"),
    prefs: Object.assign({ theme: "system", chat_font: "sans", motion: "system", read_aloud: false, voice: "Female (Jenny)", reply_language: "auto",
                           style_base: "default", style_warmth: "default", style_enthusiasm: "default", style_emoji: "default", style_headers: "default",
                           // 0.1.167: the rest of Settings (the same defaults as the apps' services/prefs.py)
                           text_size: "default", chat_width: "default", spellcheck: true, notify_sound: false, open_with: "new",
                           follow_answer: true, code_wrap: false, notify_answers: true, notify_tasks: true, quiet_on: false,
                           quiet_from: "22:00", quiet_to: "07:00", voice_sounds: true, voice_captions: true, auto_delete: "never",
                           read_links: true, watch_videos: true, maps: true, artifacts: true, run_code: true, chat_memory: true,
                           about_me: "", units: "auto", temp_unit: "auto", time_format: "auto", home_place: "", work_place: "",
                           briefing_days: "every", briefing_weather: true, briefing_plans: true, briefing_news: true, effort: "medium",
                           data_saver: "auto" },
                         load("gink_prefs", {})),      // defaults first, so new settings show their real value
    current: null, busy: null, pendingCode: null, syncing: false,
    // the Workspace's projects (0.1.169): {id: {id, updated, deleted, payload}}, synced like chats (kind "projects")
    projects: load("gink_projects", {}), pdirty: load("gink_pdirty", {}), pendingProject: ""
  };
  if (load("gink_projects_partial", false)) W.since = 0;   // the projects didn't all fit here last time: all of them again
  var DESKTOP_ONLY = "That\u2019s available in the Gink app on your computer or phone.";
  var PRICING = "https://amgib00.github.io/GinkAssistant/pricing.html";      // the website's plans page

  // ---------------------------------------------------------------- server
  function utcOffset() {                         // "+01:00": the clock only, no time zone name or region
    var m = -new Date().getTimezoneOffset(), a = Math.abs(m);
    return (m >= 0 ? "+" : "-") + ("0" + Math.floor(a / 60)).slice(-2) + ":" + ("0" + a % 60).slice(-2);
  }
  function placeHeaders(h) {                     // the device's time zone + language: answers fit their own country
    if (W.prefs.location_metadata === false) {   // Settings > Privacy > Location metadata off: the clock only
      h["X-Gink-Location"] = "off"; h["X-Gink-UTC-Offset"] = utcOffset(); return h;
    }
    try { var tz = Intl.DateTimeFormat().resolvedOptions().timeZone; if (tz) h["X-Gink-TZ"] = tz; } catch (e) {}
    try { var lang = (navigator.languages && navigator.languages[0]) || navigator.language; if (lang) h["X-Gink-Locale"] = lang; } catch (e) {}
    return h;
  }
  // ---------------------------------------------------------------- low internet (0.1.173)
  // Every request is tried again by itself after a dropped connection or a server that is restarting (502, 504, and a
  // 503 that isn't Gink's own answer), with an Idempotency-Key so that the server does it once. Waiting for the
  // connection is quiet: the page's connection line says "Offline" or "Reconnecting", and a request a person is
  // waiting for (opts.patient) waits up to 15 minutes; others give up after about 45 seconds.
  var NET = { trouble: 0, since: 0, waiters: [], slow: false, rtt: [], probe: null };
  function netSay(state, text) { if (window.setConnection) { try { setConnection(state, text || ""); } catch (e) {} } }
  function netFine(ms) {
    if (ms) { NET.rtt.push(ms); if (NET.rtt.length > 8) NET.rtt.shift(); }
    var avg = NET.rtt.length >= 3 ? NET.rtt.reduce(function (a, b) { return a + b; }, 0) / NET.rtt.length : 0;
    NET.slow = avg > 2500;                                   // three answers or more, 2.5 s each on average: slow
    if (NET.trouble) {
      NET.trouble = 0; NET.since = 0; netSay("online");
      var w = NET.waiters; NET.waiters = []; w.forEach(function (f) { f(); });
      setTimeout(function () { if (typeof sync === "function") sync(); }, 300);   // what changed meanwhile goes now
    }
  }
  function netTrouble() {
    if (!NET.trouble) NET.since = Date.now();
    NET.trouble++;
    netSay(navigator.onLine === false ? "offline" : "reconnecting");
    if (!NET.probe) NET.probe = setTimeout(netProbe, 1500);
  }
  function netProbe() {                                      // is the server reachable again? (navigator.onLine can't tell)
    NET.probe = null;
    if (!NET.trouble) return;
    if (navigator.onLine === false) { NET.probe = setTimeout(netProbe, 5000); return; }
    var t0 = Date.now();
    fetch("/health", { cache: "no-store" }).then(function (r) {
      if (r.ok || r.status < 500) return netFine(Date.now() - t0);
      NET.probe = setTimeout(netProbe, Math.min(20000, 3000 + NET.trouble * 1500));
    }, function () { NET.probe = setTimeout(netProbe, Math.min(20000, 3000 + NET.trouble * 1500)); });
  }
  window.addEventListener("online", function () { if (NET.trouble) netProbe(); });
  window.addEventListener("offline", function () { netTrouble(); });
  function netWait(signal) {                                 // until the server can be reached again (or Stop)
    if (!NET.trouble && navigator.onLine !== false) return Promise.resolve();
    if (!NET.trouble) netTrouble();
    return new Promise(function (resolve, reject) {
      NET.waiters.push(resolve);
      if (signal) signal.addEventListener("abort", function () { var e = new Error("Stopped."); e.name = "AbortError"; reject(e); });
    });
  }
  function netSleep(ms, signal) {
    return new Promise(function (resolve, reject) {
      var t = setTimeout(resolve, ms);
      if (signal) signal.addEventListener("abort", function () { clearTimeout(t); var e = new Error("Stopped."); e.name = "AbortError"; reject(e); });
    });
  }
  function netBackoff(n) { return Math.min(20000, 800 * Math.pow(2, Math.min(n, 5))) * (0.75 + Math.random() * 0.5); }
  function retryStatus(r) {                                   // the server restarting or waking up -- not Gink saying no
    if (r.status === 502 || r.status === 504) return true;
    if (r.status !== 503) return false;
    if (r.headers.get("x-should-retry") === "false") return false;
    return (r.headers.get("content-type") || "").indexOf("json") < 0;      // Render's page, not Gink's own 503
  }
  function dataSaver() {                                     // Settings > General > Data saver: Auto / On / Off
    var p = (W.prefs || {}).data_saver || "auto";
    if (p === "on") return true;
    if (p === "off") return false;
    var c = navigator.connection || {};
    return !!c.saveData || /(^|-)2g$/.test(String(c.effectiveType || "")) || NET.slow;
  }
  window.ginkDataSaver = dataSaver;
  function api(path, body, opts) {
    opts = opts || {};
    var method = opts.method || (body === undefined ? "GET" : "POST");
    var key = method !== "GET" && opts.idem !== false ? (opts.key || uid()) : "";
    var started = Date.now(), tries = 0, outer = opts.signal;
    var budget = opts.retry === false ? 0 : opts.budget || (opts.patient ? 15 * 60000 : 45000);
    var limit = opts.timeout === undefined ? (method === "GET" ? 30000 : 90000) * (dataSaver() ? 2 : 1) : opts.timeout;
    function retryable() { return (method === "GET" || !!key) && Date.now() - started < budget && !(outer && outer.aborted); }
    function pause() {
      tries++;
      return (navigator.onLine === false ? netWait(outer) : Promise.resolve()).then(function () { return netSleep(netBackoff(tries - 1), outer); });
    }
    function attempt() {
      var h = placeHeaders({ "Content-Type": "application/json" });
      if (W.token) h.Authorization = "Bearer " + W.token;
      if (key) h["Idempotency-Key"] = key;
      if (opts.headers) Object.keys(opts.headers).forEach(function (k) { h[k] = opts.headers[k]; });
      var ctrl = new AbortController(), t0 = Date.now(), timer = 0;
      if (outer) { if (outer.aborted) ctrl.abort(); else outer.addEventListener("abort", function () { ctrl.abort(); }); }
      if (limit) timer = setTimeout(function () { ctrl.abort(); }, limit);
      var sent = body === undefined ? undefined : (opts.raw ? body : JSON.stringify(body));
      if (opts.raw) delete h["Content-Type"];
      return fetch(path, { method: method, headers: h, body: sent, signal: ctrl.signal }).then(function (r) {
        clearTimeout(timer);
        if (r.status === 401 && W.token && !opts.noLogout) { signOut("Your session has ended. Please log in again."); throw new Error("signed out"); }
        if (retryStatus(r) && retryable()) { netTrouble(); return pause().then(attempt); }
        netFine(Date.now() - t0);
        return r;
      }, function (e) {
        clearTimeout(timer);
        if (outer && outer.aborted) throw e;                 // Stop: as before
        netTrouble();
        if (!retryable()) throw (e && e.name === "AbortError" ? new TypeError("The connection timed out.") : e);   // not a Stop
        return pause().then(attempt);
      });
    }
    return attempt();
  }
  window.ginkApi = api;                                       // (Genie and the console have their own; tests)
  // ---- passkeys (WebAuthn): the browser works with bytes, the server with base64url JSON
  var WA = {
    toBuf: function (s) { s = String(s).replace(/-/g, "+").replace(/_/g, "/"); while (s.length % 4) s += "=";
      var b = atob(s), a = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) a[i] = b.charCodeAt(i); return a.buffer; },
    toStr: function (buf) { if (!buf) return null; var b = new Uint8Array(buf), s = "";
      for (var i = 0; i < b.length; i++) s += String.fromCharCode(b[i]); return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); },
    create: function (o) {
      o.challenge = WA.toBuf(o.challenge); o.user.id = WA.toBuf(o.user.id);
      (o.excludeCredentials || []).forEach(function (c) { c.id = WA.toBuf(c.id); });
      return navigator.credentials.create({ publicKey: o }).then(function (c) {
        return { id: c.id, rawId: WA.toStr(c.rawId), type: c.type, authenticatorAttachment: c.authenticatorAttachment || undefined,
                 clientExtensionResults: c.getClientExtensionResults ? c.getClientExtensionResults() : {},
                 response: { clientDataJSON: WA.toStr(c.response.clientDataJSON), attestationObject: WA.toStr(c.response.attestationObject),
                             transports: c.response.getTransports ? c.response.getTransports() : [] } };
      });
    },
    get: function (o) {
      o.challenge = WA.toBuf(o.challenge);
      (o.allowCredentials || []).forEach(function (c) { c.id = WA.toBuf(c.id); });
      return navigator.credentials.get({ publicKey: o }).then(function (c) {
        return { id: c.id, rawId: WA.toStr(c.rawId), type: c.type, authenticatorAttachment: c.authenticatorAttachment || undefined,
                 clientExtensionResults: c.getClientExtensionResults ? c.getClientExtensionResults() : {},
                 response: { clientDataJSON: WA.toStr(c.response.clientDataJSON), authenticatorData: WA.toStr(c.response.authenticatorData),
                             signature: WA.toStr(c.response.signature), userHandle: WA.toStr(c.response.userHandle) } };
      });
    },
    supported: function () { return !!(window.PublicKeyCredential && navigator.credentials); },
    cancelled: function (e) { return e && (e.name === "NotAllowedError" || e.name === "AbortError"); }
  };

  // ---- usage limit: the reset time in the person's own time, and a notice when it has reset
  function localReset(at) {
    var d = new Date(at * 1000), t = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    var today = new Date(), tomorrow = new Date(today.getTime() + 86400000);
    var day = d.toDateString() === today.toDateString() ? "today" : d.toDateString() === tomorrow.toDateString() ? "tomorrow"
            : d.toLocaleDateString([], { weekday: "long" });
    return t + " " + day;
  }
  function notice(text) {
    var old = document.getElementById("gink-notice"); if (old) old.remove();
    var box = document.createElement("div"); box.id = "gink-notice"; box.setAttribute("role", "status");
    box.style.cssText = "position:fixed;right:18px;bottom:18px;z-index:9999;max-width:340px;display:flex;gap:12px;align-items:flex-start;" +
      "padding:14px 16px;border-radius:14px;background:var(--surface, #fff);color:var(--text, #151D23);" +
      "border:1px solid var(--border, rgba(0,0,0,.12));box-shadow:0 8px 28px rgba(0,0,0,.18);font:14px/1.45 system-ui,sans-serif";
    var msg = document.createElement("div"); msg.textContent = text; msg.style.flex = "1";
    var x = document.createElement("button"); x.textContent = "\u00d7"; x.setAttribute("aria-label", "Close");
    x.style.cssText = "border:0;background:none;color:inherit;font-size:18px;line-height:1;cursor:pointer;padding:0 2px";
    x.onclick = function () { box.remove(); };
    box.appendChild(msg); box.appendChild(x); document.body.appendChild(box);
  }
  function watchReset(at) {
    try { LS.setItem("gink_limit_reset", String(at)); } catch (e) {}
    var wait = at * 1000 - Date.now();
    if (wait <= 0) {
      try { LS.removeItem("gink_limit_reset"); } catch (e) {}
      return notice("Your usage limit has reset \u2014 you can send new messages. Pick up where you left off?");
    }
    if (wait < 2147483647) setTimeout(function () { watchReset(at); }, wait + 1500);
  }
  (function () { var at = Number(LS.getItem("gink_limit_reset") || 0); if (at) watchReset(at); })();

  function errorText(r) {
    return r.json().then(function (j) {
      var e = j.error || {};
      if (e.code === "daily_limit" && e.resets_at) {
        watchReset(e.resets_at);
        return String(e.message || "").replace(/at midnight \(UTC\)|midnight \(UTC\)/, "at " + localReset(e.resets_at));
      }
      var msg = (j.error && (j.error.message || j.error)) || j.detail || ("Something went wrong (" + r.status + ").");
      // the server says it in plain words (0.1.163); an older one passed the AI provider's own message on -- never
      // shown ("... in organization org_... Upgrade to Dev Tier")
      if (/\borg_[A-Za-z0-9]{6,}|Need more tokens|service tier/.test(String(msg)))
        return r.status === 413 ? "This message is too long for Gink’s AI to read at once, even with the chat’s earlier messages folded. Send a shorter part of it (or the part you’re asking about), or pick a model that reads more."
          : r.status === 429 ? "Gink’s AI is busy right now. Please try again in a little while."
          : "The AI service had a problem. Please try again in a moment.";
      if (r.status === 429 && e.code !== "daily_limit" && e.code !== "turn_limit" && e.code !== "busy")
        return "Gink’s AI is busy right now. Please try again in a little while.";
      return msg;
    }).catch(function () { return "Something went wrong (" + r.status + ")."; });
  }

  // ---------------------------------------------------------------- sign in
  var $ = function (id) { return document.getElementById(id); };
  function showSignIn(message) {
    // The full sign-in page (/login): log in, create account, codes, reset, two-step, Google...
    if (location.pathname.indexOf("/app") === 0) {
      location.replace("/login?next=" + encodeURIComponent(location.pathname + location.hash) + (message ? "&reason=ended" : ""));
      return;
    }
    $("web-signin").classList.add("open");
    if ($("ws-signup").hidden) tab("login");          // always start from a usable form (not a finished code step)
    $("ws-err").textContent = message || "";
    setTimeout(function () { ($("ws-login").hidden ? $("ws-semail") : $("ws-email")).focus(); }, 30);
  }
  function tab(which) {
    $("ws-tab-login").setAttribute("aria-selected", which === "login" ? "true" : "false");
    $("ws-tab-signup").setAttribute("aria-selected", which === "signup" ? "true" : "false");
    $("ws-login").hidden = which !== "login"; $("ws-signup").hidden = which !== "signup"; $("ws-code").hidden = true;
    $("ws-twofa").hidden = true; W.ticket = null;
    $("ws-err").textContent = "";
  }
  function busyForm(form, on) { var b = form.querySelector(".ws-go"); if (b) b.disabled = on; }
  function signedIn(res) {
    if (res && res.twofa_required) {                 // two-step sign-in: the authenticator code comes next
      W.ticket = res.ticket; W.email = res.email || W.email;
      ["ws-login", "ws-signup", "ws-code"].forEach(function (id) { $(id).hidden = true; });
      $("ws-twofa").hidden = false; $("ws-tfcode").value = ""; $("ws-tfcode").focus();
      $("ws-err").textContent = "";
      return;
    }
    var before = String(LS.getItem("gink_email") || "").toLowerCase(), after = String(res.email || W.email || "").toLowerCase();
    if (before && after && before !== after) {        // another account in this browser: only its own chats and projects
      // (and, 0.1.171, its own memories, profile, tasks and media -- never the last account's)
      ["gink_sessions", "gink_dirty", "gink_since", "gink_projects", "gink_pdirty", "gink_projects_partial", "gink_memories",
       "gink_profile", "gink_items", "gink_idirty", "gink_briefing_last"].forEach(function (k) { LS.removeItem(k); });
      W.sessions = {}; W.dirty = {}; W.projects = {}; W.pdirty = {}; W.since = 0; W.current = null; chatFilesForget();
      W.memories = null; W.profile = { updated: 0, payload: {}, dirty: false }; W.items = {}; W.idirty = {};
    }
    W.token = res.token; W.email = res.email || W.email; W.name = res.name || W.name || "";
    LS.setItem("gink_token", W.token); LS.setItem("gink_email", W.email); LS.setItem("gink_name", W.name);
    $("web-signin").classList.remove("open");
    start();
  }
  function wireSignIn() {
    socialButtons(); wireTwoStep();
    $("ws-tab-login").onclick = function () { tab("login"); };
    $("ws-tab-signup").onclick = function () { tab("signup"); };
    $("ws-login").onsubmit = function (e) {
      e.preventDefault(); var f = e.target; busyForm(f, true); $("ws-err").textContent = "";
      W.email = $("ws-email").value.trim();
      api("/auth/login", { email: W.email, password: $("ws-pass").value }, { noLogout: true, patient: true }).then(function (r) {
        return r.ok ? r.json().then(signedIn) : errorText(r).then(function (t) { $("ws-err").textContent = t; });
      }).catch(function () { $("ws-err").textContent = "Can't reach the Gink server."; }).then(function () { busyForm(f, false); });
    };
    $("ws-signup").onsubmit = function (e) {
      e.preventDefault(); var f = e.target; busyForm(f, true); $("ws-err").textContent = "";
      W.email = $("ws-semail").value.trim(); W.name = $("ws-name").value.trim();
      api("/auth/register", { email: W.email, name: W.name, password: $("ws-spass").value }, { noLogout: true, patient: true }).then(function (r) {
        if (!r.ok) return errorText(r).then(function (t) { $("ws-err").textContent = t; });
        $("ws-signup").hidden = true; $("ws-code").hidden = false; $("ws-codein").focus();
      }).catch(function () { $("ws-err").textContent = "Can't reach the Gink server."; }).then(function () { busyForm(f, false); });
    };
    $("ws-code").onsubmit = function (e) {
      e.preventDefault(); var f = e.target; busyForm(f, true); $("ws-err").textContent = "";
      api("/auth/register/verify", { email: W.email, code: $("ws-codein").value.trim() }, { noLogout: true, patient: true }).then(function (r) {
        return r.ok ? r.json().then(signedIn) : errorText(r).then(function (t) { $("ws-err").textContent = t; });
      }).catch(function () { $("ws-err").textContent = "Can't reach the Gink server."; }).then(function () { busyForm(f, false); });
    };
  }
  function wireTwoStep() {
    $("ws-twofa").onsubmit = function (e) {
      e.preventDefault(); var f = e.target; busyForm(f, true); $("ws-err").textContent = "";
      api("/auth/2fa", { ticket: W.ticket, code: $("ws-tfcode").value.trim() }, { noLogout: true, patient: true }).then(function (r) {
        return r.ok ? r.json().then(signedIn) : errorText(r).then(function (t) { $("ws-err").textContent = t; });
      }).catch(function () { $("ws-err").textContent = "Can't reach the Gink server."; }).then(function () { busyForm(f, false); });
    };
  }
  // ---- Google / GitHub / Microsoft / Apple: the server's own sign-in flow
  //      (begin -> provider page in a pop-up -> the page asks /auth/poll until it's done)
  function socialButtons() {
    api("/auth/providers", undefined, { noLogout: true }).then(function (r) { return r.ok ? r.json() : {}; }).then(function (all) {
      var box = $("ws-social"); box.innerHTML = "";
      Object.keys(all || {}).forEach(function (key) {
        if (!all[key].enabled) return;
        var b = document.createElement("button"); b.type = "button";
        b.textContent = "Continue with " + all[key].label;
        b.onclick = function () { socialSignIn(key, b); };
        box.appendChild(b);
      });
      $("ws-social-wrap").hidden = !box.children.length;
    }).catch(function () {});
  }
  function socialSignIn(provider, btn) {
    var bytes = new Uint8Array(24); crypto.getRandomValues(bytes);
    var state = Array.prototype.map.call(bytes, function (x) { return ("0" + x.toString(16)).slice(-2); }).join("");
    // open the window NOW (inside the click), so pop-up blockers allow it
    var win = window.open("", "gink_signin", "width=520,height=700");
    if (!win) { $("ws-err").textContent = "Allow pop-ups for this page, then try again."; return; }
    btn.disabled = true; $("ws-err").textContent = "Finish signing in in the window that opened\u2026";
    api("/auth/" + provider + "/begin", { state: state }, { noLogout: true }).then(function (r) {
      if (!r.ok) return errorText(r).then(function (t) { throw new Error(t); });
      win.location.href = "/auth/" + provider + "/start?state=" + encodeURIComponent(state);
      var started = Date.now(), closedAt = 0;
      return new Promise(function (resolve, reject) {
        (function check() {
          if (Date.now() - started > 5 * 60 * 1000) return reject(new Error("Sign-in timed out. Try again."));
          // The pop-up was closed: check a few more seconds (it may have just finished), then stop waiting
          if (win.closed && !closedAt) closedAt = Date.now();
          if (closedAt && Date.now() - closedAt > 4000) {
            return reject(new Error("The sign-in window was closed before it finished. Try again."));
          }
          api("/auth/poll?state=" + state, undefined, { noLogout: true }).then(function (r) {
            if (r.status === 200) return r.json().then(function (j) { j.status === "pending" ? setTimeout(check, 1500) : resolve(j); });
            return errorText(r).then(function (t) { reject(new Error(t)); });
          }).catch(function () { setTimeout(check, 3000); });
        })();
      });
    }).then(function (res) {
      try { win.close(); } catch (e) {}
      $("ws-err").textContent = ""; signedIn(res);
    }).catch(function (e) {
      try { win.close(); } catch (x) {}
      $("ws-err").textContent = (e && e.message) || "Sign-in didn't finish. Try again.";
    }).then(function () { btn.disabled = false; });
  }
  function signOut(message) {
    W.token = ""; LS.removeItem("gink_token"); try { sessionStorage.removeItem("gink_token"); } catch (e) {}
    if (W.busy && W.busy.abort) W.busy.abort();
    showSignIn(message);
  }

  // ---------------------------------------------------------------- chats (desktop sync format)
  function now() { return Date.now() / 1000; }
  function stamp() { return new Date().toISOString().replace("T", " ").slice(0, 19); }
  function uid() { return (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2)); }
  function persist() {                                   // temporary chats are never stored (nor synced)
    var keep = {}; Object.keys(W.sessions).forEach(function (k) { if (!W.sessions[k].temporary) keep[k] = W.sessions[k]; });
    save("gink_sessions", keep); save("gink_dirty", W.dirty);
  }
  function touch(id) { var s = W.sessions[id]; if (!s) return; s.updated = now(); if (!s.temporary) W.dirty[id] = true; persist(); }
  function leaveTemporary() {                            // a temporary chat is gone once you leave it
    var s = W.current && W.sessions[W.current];
    if (s && s.temporary) { delete W.sessions[W.current]; delete W.dirty[W.current]; }
    W.tempMode = false; setTemporary(false);
  }
  function titleOf(s) {                       // plain words: never ** or ``` in the sidebar (0.1.166)
    var first = (s.messages || []).filter(function (m) { return m.role === "user"; })[0];
    var t = s.title || (first && typeof first.content === "string" ? first.content : "");
    t = (window.plainText ? plainText(t, "") : String(t).replace(/[*`#>_~]+/g, "")).replace(/\s+/g, " ").trim();
    return t ? (t.length > 60 ? t.slice(0, 60) + "\u2026" : t) : "New chat";
  }
  function refreshSidebar() {
    var list = Object.keys(W.sessions).map(function (k) { return W.sessions[k]; })
      .filter(function (s) { return !s.deleted && !s.archived && !s.temporary && (s.messages || []).length; })
      .sort(function (a, b) { return (b.pinned - a.pinned) || (b.updated - a.updated); })
      .map(function (s) { return { id: s.id, title: titleOf(s), current: s.id === W.current, pinned: !!s.pinned,
                                   when: Math.round((s.updated || 0) * 1000), project: s.project || "" }; });   // grouped by day
    setSessions(list);
    pushProjects();
  }
  setTimeout(function () { setPrompts(myPrompts()); syncPrompts(); }, 0);   // the "/" menu knows your prompts
  function newChat() {
    leaveTemporary();
    W.current = null; clearFeed();
    W.pendingProject = ""; if (window.setChatProject) setChatProject(null);
    var first = (W.name || W.email || "").split(/[\s@]/)[0];
    var endings = ["what\u2019s on your mind?", "how can I help today?", "what shall we work on?",
                   "what would you like to explore?", "ready when you are."];
    var ending = endings[Math.floor(Math.random() * endings.length)];
    if (/\d{3,}/.test(first) || first === (W.email || "").split("@")[0]) first = "";    // never a name made from the email
    showWelcome(first ? "Hi " + first : "Hi there", ending.charAt(0).toUpperCase() + ending.slice(1));   // like the designs
    setComposerText(load("gink_draft_new", "") || "");
    refreshSidebar();
  }
  // An answer's text -> the server's formatting, for this visit: a chat opened again shows formatted at once (0.1.163)
  var RENDERED = typeof Map === "function" ? new Map() : null;
  function remember(text, html) {
    if (!RENDERED || typeof html !== "string") return;
    RENDERED.delete(text); RENDERED.set(text, html);
    if (RENDERED.size > 400) RENDERED.delete(RENDERED.keys().next().value);
  }
  function openSession(id) {
    window.__sentAt = 0;                                     // an old chat: its code never opens by itself
    if (id !== W.current) leaveTemporary();
    var s = W.sessions[id]; if (!s || s.deleted) return newChat();
    W.current = id; clearFeed(); hideWelcome();
    W.pendingProject = ""; if (window.setChatProject) setChatProject(projectChatInfo(s.project));   // its project (0.1.169)
    var msgs = s.messages || [], answers = [], after = {}, waiting = [];
    msgs.forEach(function (m, i) {
      if (m.role === "user") {
        addUserMessage(m.content);
        waiting.forEach(function (aid) { after[aid] = m.content; }); waiting = [];       // the reply to those answers
      } else { var aid = "w" + i + "-" + uid().slice(0, 8); addAssistantMessage(aid); answers.push([aid, m.content]); waiting.push(aid); }
    });
    // An answer formatted: as history (no task made again), and its question cards closed with what came next -- the
    // web app formats after the chat is drawn, so they stayed open and blank before (0.1.163)
    function show(aid, html) {
      (window.finalizeOld || finalizeMessage)(aid, html);
      if (after[aid] != null && window.closeQuestionCards) closeQuestionCards(after[aid], document.getElementById(aid));
    }
    var todo = [];
    answers.forEach(function (a) {
      var known = RENDERED && RENDERED.get(a[1] || "");
      if (typeof known === "string") show(a[0], known);
      else {
        // Saved answers show at once, already readable (never "Thinking...", never **raw** Markdown or an artifact's
        // code), then get the server's formatting when it arrives -- /render can be slow or not answer at all.
        (window.setQuickHtml || setPlainText)(a[0], a[1] || ""); todo.push(a);
      }
    });
    if (answers.length) { if (window.glideToEnd) glideToEnd(); }     // glide to the end of the opened chat
    if (todo.length) {
      var opened = id;
      var slow = new Promise(function (_, reject) { setTimeout(function () { reject(new Error("slow")); }, 10000); });
      Promise.race([api("/render", { items: todo.map(function (a) { return a[1] || ""; }) }), slow])
        .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("render " + r.status)); })
        .then(function (j) {
          if (!j || !Array.isArray(j.html)) return;
          todo.forEach(function (a, i) { remember(a[1] || "", j.html[i]); });
          if (W.current !== opened) return;                    // another chat is open now
          todo.forEach(function (a, i) { if (typeof j.html[i] === "string") show(a[0], j.html[i]); });
          if (window.ginkScrollEnd) ginkScrollEnd(true);   // formatted answers can be taller
        }).catch(function () { /* the quick formatting stays: still readable */ });
    }
    setComposerText((load("gink_drafts", {}))[id] || "");
    refreshSidebar();
    setTimeout(function () { if (W.current === id) pickUpInflight(id); }, 0);   // an answer still coming (0.1.173)
  }

  // ---------------------------------------------------------------- talking to the AI
  function niceModel(id) {             // "openai/gpt-oss-120b" -> "GPT-OSS 120B", "claude-sonnet-5-5" -> "Claude Sonnet 5.5"
    var GINK = { "gink-search": "Gink Search \u00b7 Free \u00b7 searches the web",
                 "openai/gpt-oss-20b": "Gink Flake \u00b7 Free \u00b7 GPT-OSS",            // Gink's names
                 "openai/gpt-oss-120b": "Gink Crystal \u00b7 Free \u00b7 GPT-OSS",
                 "qwen/qwen3.8-27b": "Gink Prism \u00b7 Free \u00b7 Qwen",
                 "claude-haiku-5-5": "Gink Flurry \u00b7 Pro \u00b7 Claude", "claude-sonnet-5-5": "Gink Frost \u00b7 Pro \u00b7 Claude",
                 "claude-opus-5-5": "Gink Glacier \u00b7 Pro \u00b7 Claude", "claude-fable-5-1": "Gink Aurora \u00b7 Pro \u00b7 Claude" };
    if (GINK[id]) return GINK[id];
    if (/^gink-/.test(String(id)))                    // Gink's own model (tools/gink_model): "gink-1" -> "Gink 1"
      return "Gink " + String(id).slice(5).split("-").map(function (w) { return w.charAt(0).toUpperCase() + w.slice(1); }).join(" ");
    var c = /^claude-([a-z]+)-(\d+)-(\d+)$/.exec(String(id));
    if (c) return "Claude " + c[1].charAt(0).toUpperCase() + c[1].slice(1) + " " + c[2] + "." + c[3] + " \u00b7 Pro";
    var n = String(id).split("/").pop().replace(/[-_]/g, " ");
    n = n.replace(/\b(\d+(?:\.\d+)?)([bkm])\b/gi, function (m, a, b) { return a + b.toUpperCase(); })
         .replace(/\bgpt oss\b/i, "GPT-OSS").replace(/\b(gpt|llm|ai)\b/gi, function (m) { return m.toUpperCase(); })
         .replace(/\b([a-z])/g, function (m) { return m.toUpperCase(); });
    return n;
  }
  function narrow(t) { return String(t).replace(/[\u202f\u2009\u200a\u2006\u2005\u2007]/g, " "); }
  // Settings > Personalization (mirrors services/personality.py)
  var STYLE_NOTES = { professional: "Write in a polished, professional tone.", friendly: "Write in a warm, friendly, conversational tone.",
    concise: "Be brief and to the point: short answers, no filler.", candid: "Be direct and candid: say plainly what you think, including disagreement.",
    playful: "Be playful and lighthearted where it fits, without getting in the way of the answer." };
  var LEVEL_NOTES = {
    style_warmth: { less: "Keep a neutral, matter-of-fact warmth.", more: "Be especially warm, encouraging and kind." },
    style_enthusiasm: { less: "Keep enthusiasm low-key; avoid exclamation marks.", more: "Be upbeat and enthusiastic." },
    style_emoji: { less: "Don't use emoji.", more: "Use a few fitting emoji." },
    style_headers: { less: "Prefer flowing paragraphs; avoid headers and bullet lists unless asked.", more: "Use headers and lists to structure longer answers." } };
  // Settings > Personalization > Units and formats (0.1.167): the same words as services/personality.py FORMATS
  var FORMAT_NOTES = {
    units: { metric: "Use metric units (kilometres, metres, kilograms, litres) unless asked otherwise.",
             imperial: "Use imperial units (miles, feet, pounds, gallons) unless asked otherwise." },
    temp_unit: { c: "Give temperatures in degrees Celsius.", f: "Give temperatures in degrees Fahrenheit." },
    time_format: { "24": "Write times in 24-hour form, like 18:30.", "12": "Write times in 12-hour form, like 6:30 PM." } };
  function personalityNote() {
    var parts = [STYLE_NOTES[W.prefs.style_base] || ""];
    Object.keys(LEVEL_NOTES).forEach(function (k) { parts.push(LEVEL_NOTES[k][W.prefs[k]] || ""); });
    Object.keys(FORMAT_NOTES).forEach(function (k) { parts.push(FORMAT_NOTES[k][String(W.prefs[k] || "auto")] || ""); });
    var text = parts.filter(Boolean).join(" ");
    return (text ? " How to write (the user's personalization): " + text : "") + aboutNote();
  }
  // Settings > Personalization > About you, and Settings > Location > Saved places (services/personality.py about_note)
  function aboutNote() {
    var bits = [], about = String(W.prefs.about_me || "").replace(/\s+/g, " ").trim().slice(0, 2000);
    if (about) bits.push("What the person told Gink about themselves (use it when it helps; don't repeat it back): " + about);
    var places = [["Home", "home_place"], ["Work or school", "work_place"]].filter(function (x) { return String(W.prefs[x[1]] || "").trim(); })
      .map(function (x) { return x[0] + ": " + String(W.prefs[x[1]]).replace(/\s+/g, " ").trim().slice(0, 200); });
    if (places.length) bits.push('Their saved places (for directions, travel times, "at home" or "near work"): ' + places.join("; ") + ".");
    return bits.length ? "\n\n" + bits.join("\n") : "";
  }
  function systemPrompt(voice) {
    var lang = W.prefs.reply_language && W.prefs.reply_language !== "auto" ? " Always answer in this language: " + W.prefs.reply_language + "." :
      " Reply in the same language the user writes in (for example French to French, Wolof to Wolof). If they mix languages, use the main one.";
    var who = W.name ? " The user's name is " + W.name.split(" ")[0] + "." : "";
    return "You are Gink, a warm, capable AI assistant. Answer clearly and helpfully, using Markdown for structure when it helps. " +
           "Close every code block you open, never open one inside another, and never put an ordinary answer, guide or list " +
           "inside a ```markdown block: write it as normal text. " +
           "It is now " + new Date().toLocaleString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric",
           hour: "2-digit", minute: "2-digit" }) + " in the user's time zone (" +
           (Intl.DateTimeFormat().resolvedOptions().timeZone || "unknown") + "). Use this for any question about the time or date." +
           (myCity() ? " The user's location: " + myCity().slice(0, 120) + "." : "") +
           who + lang + personalityNote() +
           " Gink can build and edit websites for the user: never say you can't change their website. If they ask to" +
           " change it, tell them to say what to change (for example \u201cchange my website: add a photo gallery\u201d) and Gink will update it." +
           " When you have web search results, use them and keep the facts accurate." +
           " You're running in a web browser: you can't set alarms or timers or control the user's computer here (the Gink app can);" +
           " a reminder or anything on a repeat is a scheduled task (below), and their tasks and reminders are in the + menu > Tasks & reminders." +
           deviceNote() + " " + ABOUT_GINK +
           (voice ? " You're in a live voice conversation: reply in one to three short, natural spoken sentences, " +
                    "with no lists, headings, code, links or emojis." : "") +
           (W.prefs.instructions ? "\n\nThe person's own instructions for you (follow them unless they're unsafe): " +
                                  String(W.prefs.instructions).slice(0, 2000) : "") + profileNote() + memoryNote() +
           (voice ? "" : " " + (W.prefs.maps === false ? "" : MAP_PROMPT + " ") + (W.prefs.artifacts === false ? "" : ARTIFACT_PROMPT + " ") + SCHEDULE_PROMPT) +
           (voice ? "" : " " + ASK_PROMPT);
  }
  // What Gink knows about itself: the same words as services/about_gink.py (a test keeps them equal)
  var ABOUT_GINK = "About you: you are Gink, an AI assistant made by Gink AI (developer: Amgib00), with apps for Mac, Windows, Linux and Android, a web app and Gink Genie for building apps and websites. Your website is https://amgib00.github.io/GinkAssistant/ (downloads at https://amgib00.github.io/GinkAssistant/download.html), your source code is on GitHub at https://github.com/Amgib00/GinkAssistant, the developer platform (API keys, docs) is https://gink-server.onrender.com/developers and support is gink@ginkaisupport.com. When asked about Gink, its website, repository, download or support, give these exact links -- never a placeholder. What you can do now (0.1.167): scheduled tasks -- Gink's server does a task later or on a repeat by itself and the result arrives in its own chat (made from a chat or Settings > Scheduled tasks; Free has 3, Gink Pro 25 and hourly ones); artifacts -- pages, small apps, React apps, charts, tables (CSV), slides, SVGs, diagrams, documents and code files open beside the chat with their versions, a preview, Copy and Download; long chats are read whole (0.1.170): what doesn't fit at once is folded, never dropped -- people's own words and the details that matter stay word for word -- and each chat keeps its own chat memory (what it's about, what was decided, what's still to do, with names and numbers exactly as written), used in that chat only -- people see it, forget lines or turn it off from the chat's menu in the sidebar (Chat memory); you open the links people share, by yourself -- pages, PDFs, pictures, and social media posts and reels (Facebook, Instagram, TikTok, YouTube, X...): who posted it, its caption, what its picture shows; a reel attached as a video file you watch whole; a link to a video file, or to a page with its own video (a news site, Dropbox, Google Drive), you watch whole by yourself -- moments from start to end and what's said in the first 30 minutes; each link you opened shows as a card above your answer -- and search the web when an answer needs it; you read files people attach or link: PDFs, Word, Excel (every sheet), PowerPoint (every slide and its notes), LibreOffice files, RTF, e-books, notebooks, emails and ZIP archives, and a file attached once stays with its chat on the device; you change files in their own format (0.1.170) -- a Word, Excel, PowerPoint, LibreOffice, CSV, text or code file, a PDF (its pages, form and details) or a picture, attached or already in the chat, is changed when people say what to change (“replace 2025 with 2026 everywhere”), keeping its look, and comes back as a file card with what changed; “make it a PDF” or “turn it into Word” gives another format; you make PowerPoint decks, and an artifact downloads as Word, PDF, Excel or PowerPoint; Gink Genie reads, changes and makes the documents in a project (“build a price page from prices.xlsx”); you read GitHub repositories, and on a computer you can work on code projects and run their tests, and read, change and convert any file in the home folder (a backup kept first); code in your answers has Run (Python and JavaScript, run on the person's device) and Preview (HTML and SVG); asked for the news, Gink shows the top stories from newsrooms around the world, each with its own video or picture, and reads them one by one; you watch videos people attach (a few frames, in order); in the Gink apps, something to do on the device -- a check of the camera, microphone or the whole device, an alarm, an app to open -- goes to Gink's own tools by itself, and Gink's notifications also show in the device's notifications. Gink on the web (0.1.171) has everything in its menus too: Media Studio, Tasks & reminders that sync with the apps, the morning briefing, Identify a song and adding photos and files from the + menu. New in 0.1.172: when a question needs it you look beyond the open web by yourself -- scholarly papers (OpenAlex, arXiv, PubMed), books (Open Library, Project Gutenberg), a GitHub repository's commit history, openly licensed pictures and sounds, country data (World Bank) and public figures' profiles (Wikidata, Wikipedia) -- each record with its source and licence, and the steps you took show above your answer; a YouTube link is watched whole, from start to end with what's said; voice notes and audio files are heard with their times, changed (trim, cut, speed, volume, fade, less noise, another format) and made in your voice (“make an MP3 saying...”), and any reply can become a voice note to play or download; in Live you can keep watching the screen or camera and speak up when it changes. You never say who someone is from their face: a name only when the picture itself shows it, and public figures people name can be looked up. New in 0.1.173: you work on slow or patchy internet -- when the connection drops while you're answering, you keep writing on Gink's server and the device picks the answer up where it stopped once it's back (a reload too); a message sent offline waits and goes when the connection returns; sign-in, files, Genie's long fixes, tasks and agents are tried again by themselves and done once; agents keep going while the device is offline and carry on after a server restart; Settings > General > Data saver sends smaller photos; Gink on the web opens without internet; and any file or folder can be dropped on the chat -- the ones you can't fully read are still attached, with what they are and hold. New in 0.1.174: the full map -- asked for places of a kind somewhere (“cafés in Osu, Accra”, “pharmacies near me”), you get real ones from OpenStreetMap first and use their exact names and places; the map shows each place as a pin with its rating (when the server has a ratings source -- you never make one up) or its kind, a card with its photo, kind and whether it's open now, its details (hours, address, phone, website, directions) and photos with what to do there; “Open the full map” opens it in a page of its own, with search. New in 0.1.175: big files -- any file up to 2 GB (a ZIP or TAR of a whole project, a database, a long log or recording, a disk image) goes up in parts that carry on after a dropped connection, with how much is up and how long is left, and is read in pieces, never whole: an archive's list of files and the ones that explain it (a README, package.json...), a long text's start and end, a database's tables; when a message names a file inside an attached archive (“what does src/app.py do?”), that file is read and given to you too. The apps take files of any size from the + menu or dropped on the window, and Gink Genie unpacks a big ZIP into a project. In Settings, people see, search, add to, edit or forget everything you remember (Memory > Gink's memory, the eye button) and import memory from another AI assistant (the link button); Settings also has quiet hours, text size and chat width, units and time formats, deleting old chats automatically, a receipt for each payment (Billing), each of the last 30 days' messages (Usage), saved places for home and work, and Reset all settings (Advanced). The Workspace in the sidebar keeps people's projects (0.1.169): a project of any kind -- work, study, coding, writing, research, a business, marketing, travel, health, money, home, an event, a job search, a language, paperwork -- keeps its chats together, with instructions you follow in every chat of it and files you read there, so a project's chat starts knowing the project and its other chats; people add files, write instructions and move chats in from the chat's menu (Move to project). Gink's managed agents (the developer API) plan, research several sources, check facts, work out every number exactly and review their answer before they give it. Your logo: a lime-green snowflake with six rounded arms on a dark navy rounded square -- the same snowflake turns while you work and marks the end of your answers. A picture of it is Gink's logo (you), not Snowflake Inc.'s (theirs is a light-blue snowflake).";
  // Which device the person is on, from their browser -- "which device am I using?" gets an answer, not a question
  function deviceNote() {
    var ua = navigator.userAgent || "", touch = (navigator.maxTouchPoints || 0) > 1;
    var os = /Android/.test(ua) ? "an Android phone or tablet" : /iPhone|iPod/.test(ua) ? "an iPhone" :
             /iPad/.test(ua) || (/Macintosh/.test(ua) && touch) ? "an iPad" : /Mac OS X|Macintosh/.test(ua) ? "a Mac" :
             /Windows/.test(ua) ? "a Windows PC" : /CrOS/.test(ua) ? "a Chromebook" : /Linux/.test(ua) ? "a Linux computer" : "";
    var br = /Edg\//.test(ua) ? "Edge" : /OPR\//.test(ua) ? "Opera" : /Firefox\//.test(ua) ? "Firefox" :
             /Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "a web browser";
    return os ? " The person is using Gink on the web, in " + br + " on " + os + " (from their browser). If they ask which " +
                "device or system they're using, tell them -- never ask which operating system they have. If they ask you to " +
                "check their device, say the Gink app does a full check by itself (" + "https://amgib00.github.io/GinkAssistant/download.html" + ")." : "";
  }
  // automatic (0.1.163): open requests are made, not questioned; question cards only for what only the person knows.
  // The same words as the apps' ASK_PROMPT (services/groq_worker.py; a test keeps them equal)
  var ASK_PROMPT = "Be automatic: when a request is open or leaves details to you -- \"make me anything\", \"surprise me\", \"add more to it\", \"continue\", \"improve it\", \"make it better\" -- don't ask what they want: choose something good yourself and make it, complete, then say in one short line what you chose and offer an idea or two for next. Only when you truly can't do a good job without something only they know (their own situation, their details, a date) ask 1 to 3 short questions as tappable choices: write one short sentence, then a fenced code block with the language ask containing JSON like {\"questions\": [{\"q\": \"Your question?\", \"options\": [\"Choice 1\", \"Choice 2\", \"Choice 3\"]}]} (2 to 4 short options each, never an \"Other\" option: the person can always type their own answer). Their reply starts with \"My answers:\" and lists each question with what they chose: those are answers about them and their situation, so carry on with what they asked for, without asking again. Never ask about style, colours or features you can choose well yourself, and don't ask for simple questions, facts, or when they already said what they want.";
  // automatic artifacts (0.1.161): the same words as the server's and the apps' ARTIFACT_PROMPT
  var ARTIFACT_PROMPT = "When you make something complete the person will keep or use -- a web page or small app (one HTML file with its CSS and JavaScript inside), a React component (jsx), an SVG image or logo, a diagram (Mermaid), a chart (chart: Chart.js JSON), a table of data (csv), slides (Markdown, one slide per part, parts split by a line with ---), a document written to keep (a letter, report, plan, essay, CV) or a code file longer than about 20 lines -- put it in ONE fenced block whose first line has its language and a short title, like ```html title=\"Pomodoro timer\", ```jsx title=\"Habit tracker\", ```svg title=\"Logo\", ```mermaid title=\"Sign-up flow\", ```chart title=\"Sales by month\", ```csv title=\"Budget\", ```slides title=\"Pitch\", ```document title=\"Cover letter\" (Markdown inside) or ```python title=\"invoice.py\". Gink shows it as an artifact the person can open, preview, copy and download -- never tell them to save, copy or paste it into a file. Make it excellent and finished: real content (no lorem ipsum, no \"...\" or placeholders), a clean modern design that works on a phone and in dark mode with readable colours, and everything working inside that one block (libraries only from cdnjs.cloudflare.com, cdn.jsdelivr.net or unpkg.com). Introduce it in a sentence and don't repeat it in your text. When they ask for changes or more, write the whole new version in a block with the same title, keeping everything that was there unless they asked to remove it. Short snippets and commands stay normal code blocks, with no title.";
  // maps in answers (the page draws them by itself): the same words as the server's and the apps' MAP_PROMPT
  var SCHEDULE_PROMPT = "When the person asks you to do something at a later time or on a repeat -- \"every morning at 8, give me the top news\", \"remind me on Friday at 5pm to call Sam\", \"each Monday, plan my week\" -- Gink can schedule it: say in one short sentence what will happen and when, then add a fenced code block with the language schedule containing JSON like {\"title\": \"Morning news\", \"task\": \"Give me the three biggest news stories of the day, with sources.\", \"every\": \"daily\", \"at\": \"08:00\"} (every is once, daily, weekdays, weekly, monthly or hourly; at is their local time, 24-hour; add \"day\" -- monday to sunday -- for weekly, \"day\" -- 1 to 31 -- for monthly, \"date\" -- YYYY-MM-DD -- for once). Write task as the complete instruction to carry out each time: it runs by itself later, with web search, and the result arrives in its own chat. The app shows the schedule by itself: don't mention the block. Only for things to do later or regularly -- never for a question to answer now.";
  var MAP_PROMPT = "When your answer is about real places someone could find on a map -- where something is, places to visit, eat or stay, an address, a route between towns, a list of locations -- add a map after your text: a fenced code block with the language map containing JSON like {\"title\": \"Short title\", \"places\": [{\"name\": \"Place name\", \"query\": \"Place name, street, city, country\", \"lat\": 0.0, \"lon\": 0.0, \"category\": \"museum\", \"note\": \"a few words\", \"tip\": \"what to do there, in 3 to 6 words\"}]} (1 to 10 places; category is one of food, cafe, bar, shop, museum, sight, park, beach, hotel, transport, health, school, worship, other; give lat and lon only when you know them precisely, and always a query precise enough to find the place; when real places were found for you, use their exact names, lat and lon, and copy each one's \"ref\"). The map appears by itself and adds each place's real rating, hours and photo when they're known: don't mention the block, and never invent a rating, opening hours or a photo. Don't add a map for general knowledge with no particular place, and never for a private person's home.";
  // questions that need the internet search the web on their own, whatever model is picked
  var WEB_RE = /\b(search|look up|google|find out|latest|news|headlines|today'?s|this week|right now|currently|price of|cost of|how much (is|are|does)|exchange rate|who won|score|results? of|release date|weather|recherche|cherche|actualit\u00e9s?|derni\u00e8res? nouvelles|prix d|aujourd'hui|cette semaine)\b/i;
  var IMAGE_RE = /^\s*(please\s+)?(create|make|draw|generate|paint|design)\s+(me\s+)?(an?\s+)?(image|picture|photo|drawing|illustration|logo|poster)\b/i;
  var LINK_RE = /https?:\/\/[^\s<>()\[\]{}"'`]+/gi;

  // ---- links (0.1.164): the server opens every link in a message -- a reel, a post, a video, a PDF, a page -- and
  // the chat says so while it does ("Looking at the reel..."). Same words as services/link_kinds.busy_label.
  var LINK_SITES = [
    [/(^|\.)fb\.watch$/, [], "video"],
    [/(^|\.)(facebook\.com|fb\.com|fb\.me)$/, [[/^\/reels?\/|^\/share\/r\//, "reel"], [/\/videos?\/|^\/watch\b|^\/share\/v\//, "video"],
      [/\/posts\/|\/permalink|story\.php|^\/share\/p\/|\/photos?\/|photo\.php/, "post"], [/^\/events\//, "event"], [/^\/groups\//, "group"]], "page"],
    [/(^|\.)(instagram\.com|instagr\.am)$/, [[/^\/reels?\//, "reel"], [/^\/p\//, "post"], [/^\/tv\//, "video"], [/^\/stories\//, "story"]], "profile"],
    [/(^|\.)(youtube\.com|youtu\.be|youtube-nocookie\.com)$/, [[/^\/shorts\//, "short video"], [/^\/playlist/, "playlist"],
      [/^\/(@|c\/|channel\/|user\/)/, "channel"]], "video"],
    [/(^|\.)tiktok\.com$/, [[/\/video\/\d+/, "video"], [/\/photo\/\d+/, "photo post"], [/^\/@[^\/]+\/?$/, "profile"]], "video"],
    [/(^|\.)(x\.com|twitter\.com)$/, [[/\/status(es)?\/\d+/, "post"]], "profile"],
    [/(^|\.)(threads\.net|threads\.com|bsky\.app)$/, [[/\/post\//, "post"]], "profile"],
    [/(^|\.)(linkedin\.com|lnkd\.in)$/, [[/^\/posts\/|\/feed\/update\/|^\/pulse\//, "post"], [/^\/in\//, "profile"], [/^\/jobs\//, "job"]], "page"],
    [/(^|\.)(reddit\.com|redd\.it)$/, [[/\/comments\//, "post"]], "page"],
    [/(^|\.)(vimeo\.com|dailymotion\.com|dai\.ly)$/, [], "video"],
    [/(^|\.)twitch\.tv$/, [[/clip/, "clip"], [/\/videos\//, "video"]], "channel"],
    [/(^|\.)(open\.spotify\.com|spotify\.link)$/, [[/\/track\//, "song"], [/\/album\//, "album"], [/\/playlist\//, "playlist"],
      [/\/episode\//, "podcast episode"], [/\/show\//, "podcast"], [/\/artist\//, "artist"]], "music"],
    [/(^|\.)soundcloud\.com$/, [], "track"],
    [/(^|\.)(pinterest\.com|pin\.it)$/, [[/\/pin\//, "pin"]], "page"],
    [/(^|\.)medium\.com$/, [], "article"]
  ];
  function linkKind(url) {
    var parts = url.split("/"), host = (parts[2] || "").toLowerCase().replace(/:\d+$/, "").replace(/\.$/, ""),
        path = "/" + parts.slice(3).join("/").split(/[?#]/)[0], i, j;
    for (i = 0; i < LINK_SITES.length; i++) {
      if (!LINK_SITES[i][0].test(host)) continue;
      for (j = 0; j < LINK_SITES[i][1].length; j++) if (LINK_SITES[i][1][j][0].test(path)) return LINK_SITES[i][1][j][1];
      return LINK_SITES[i][2];
    }
    var last = path.split("/").pop(), ext = last.indexOf(".") >= 0 ? last.split(".").pop().toLowerCase() : "";
    var files = { docx: "Word document", odt: "document", xlsx: "spreadsheet", xlsm: "spreadsheet", ods: "spreadsheet",
                  pptx: "slide deck", odp: "slide deck" };
    return ext === "pdf" ? "PDF" : /^(jpe?g|png|gif|webp|avif|heic)$/.test(ext) ? "picture" :
           /^(mp4|mov|webm|m4v)$/.test(ext) ? "video" : /^(mp3|m4a|wav|ogg|flac|aac)$/.test(ext) ? "audio" :
           files.hasOwnProperty(ext) ? files[ext] : "page";
  }
  function linkLabel(text) {
    var urls = [], found = String(text || "").match(LINK_RE) || [], i, u, host;
    for (i = 0; i < found.length; i++) {
      u = found[i].replace(/[.,;:!?)"']+$/, "");
      host = (u.split("/")[2] || "").toLowerCase();
      if (host !== "github.com" && host !== "www.github.com" && urls.indexOf(u) < 0) urls.push(u);
    }
    if (!urls.length) return "";
    if (urls.length > 1) return "Opening the links\u2026";
    var kind = linkKind(urls[0]);
    if (/^(reel|video|short video|clip|story|picture)$/.test(kind)) return "Looking at the " + kind + "\u2026";
    if (/^(PDF|page|article|Word document|document|spreadsheet|slide deck)$/.test(kind)) return "Reading the " + kind + "\u2026";
    if (kind === "audio") return "Listening to the audio\u2026";
    return "Opening the " + kind + "\u2026";
  }

  var WHOLE_CHAT = 2000;                          // services/chat_reader.py WHOLE_CHAT: a chat's messages a request carries
  // ---- the files attached in a chat stay with it in this browser (0.1.170): later messages read the parts of them
  // that matter (like a project's files), and Gink edits them. Kept in IndexedDB -- never synced, gone with the chat,
  // and when another account signs in here. A temporary chat keeps none.
  var CF = { db: null, mem: {}, chain: {}, gen: {}, genAll: 0 }, CHAT_FILES_CHARS = 16000, CHAT_FILES_MAX = 20,
      CHAT_FILE_DATA_MAX = 14 * 1024 * 1024;
  var CHAT_FILES_HEAD = "Files in this chat";       // services/chat_reader.py FILES_HEAD
  function cfDb() {
    if (CF.db) return CF.db;
    CF.db = new Promise(function (ok) {
      try {
        var req = indexedDB.open("gink", 1);
        req.onupgradeneeded = function () { try { req.result.createObjectStore("chatfiles"); } catch (e) {} };
        req.onsuccess = function () { ok(req.result); };
        req.onerror = function () { ok(null); };
        req.onblocked = function () { ok(null); };
      } catch (e) { ok(null); }
    });
    return CF.db;
  }
  function cfStore(db, mode, fn) {
    return new Promise(function (ok) {
      try {
        var tx = db.transaction("chatfiles", mode), out = fn(tx.objectStore("chatfiles"));
        tx.oncomplete = function () { ok(out && out.result); }; tx.onerror = function () { ok(undefined); }; tx.onabort = function () { ok(undefined); };
      } catch (e) { ok(undefined); }
    });
  }
  function chatFiles(sid) {
    if (!sid || /^tmp-/.test(sid)) return Promise.resolve([]);
    if (CF.mem[sid]) return Promise.resolve(CF.mem[sid]);
    return cfDb().then(function (db) {
      if (!db) return CF.mem[sid] || [];
      return cfStore(db, "readonly", function (st) { return st.get(sid); }).then(function (got) {
        CF.mem[sid] = Array.isArray(got) ? got : (CF.mem[sid] || []); return CF.mem[sid];
      });
    });
  }
  function chatFilesSave(sid, files) {
    CF.mem[sid] = files;
    return cfDb().then(function (db) { if (db) return cfStore(db, "readwrite", function (st) { return files.length ? st.put(files, sid) : st.delete(sid); }); });
  }
  function chatFilesForget(sid) {                  // a keep still on its way doesn't bring the files back
    if (!sid) { CF.genAll++; CF.mem = {}; CF.made = {}; return cfDb().then(function (db) { if (db) return cfStore(db, "readwrite", function (st) { return st.clear(); }); }); }
    CF.gen[sid] = (CF.gen[sid] || 0) + 1;
    madeSave(sid, []);
    return chatFilesSave(sid, []);
  }
  // ---- the files Gink changed, converted or made in a chat (0.1.170): kept with it here, so their cards open and save
  CF.made = {};
  function madeFiles(sid) {
    if (!sid) return Promise.resolve([]);
    if (CF.made[sid] || /^tmp-/.test(sid)) return Promise.resolve(CF.made[sid] || []);
    return cfDb().then(function (db) {
      if (!db) return CF.made[sid] || [];
      return cfStore(db, "readonly", function (st) { return st.get("made:" + sid); }).then(function (got) {
        CF.made[sid] = Array.isArray(got) ? got : (CF.made[sid] || []); return CF.made[sid];
      });
    });
  }
  function madeSave(sid, list) {
    CF.made[sid] = list;
    if (/^tmp-/.test(sid)) return Promise.resolve();
    return cfDb().then(function (db) { if (db) return cfStore(db, "readwrite", function (st) { return list.length ? st.put(list, "made:" + sid) : st.delete("made:" + sid); }); });
  }
  function madeFile(sid, f) {                      // -> {name, size}: a name of its own ("report (2).docx" when taken)
    return madeFiles(sid).then(function (list) {
      var taken = list.map(function (x) { return x.name; }), name = f.name, n = 2, m = /^(.*?)(\.[^.]+)?$/.exec(f.name);
      while (taken.indexOf(name) >= 0) { name = m[1] + " (" + n + ")" + (m[2] || ""); n++; }
      var size = f.size || Math.floor(String(f.data || "").replace(/^data:[^,]*,/, "").length * 3 / 4);
      return madeSave(sid, list.concat([{ name: name, data: f.data, size: size, added: now() }]).slice(-40)).then(function () {
        return { name: name, size: size };
      });
    });
  }
  function fileData(name) {                         // a card's file: one Gink made here, or one kept with the chat
    var sid = W.current;
    return madeFiles(sid).then(function (made) {
      var hit = made.filter(function (x) { return x.name === name; }).slice(-1)[0];
      if (hit) return hit;
      return chatFiles(sid).then(function (kept) { return kept.filter(function (x) { return x.name === name && x.data; }).slice(-1)[0] || null; });
    });
  }
  function downloadData(name, dataUrl) {
    return fetch(dataUrl).then(function (r) { return r.blob(); }).then(function (b) {
      var a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = name;
      document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
    });
  }
  function humanSize(n) { n = +n || 0; return n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB"; }
  function fileIcon(name) {
    var e = String(name).split(".").pop().toLowerCase();
    return e === "pdf" ? "\ud83d\udcd5" : /^(docx|odt|rtf)$/.test(e) ? "\ud83d\udcc4" : /^(xlsx|csv|ods)$/.test(e) ? "\ud83d\udcca" :
           /^(pptx|odp)$/.test(e) ? "\ud83d\udcfd\ufe0f" : /^(png|jpe?g|webp|gif)$/.test(e) ? "\ud83d\uddbc\ufe0f" : "\ud83d\udcc3";
  }

  // ---- does a message ask to change a file? The rules of services/file_editor.py (wants_edit, wants_convert,
  // named_in), word for word -- \b made Unicode-aware, as Python's is
  function wordRe(src, flags) {
    return new RegExp(src.replace(/\\b/g, "(?:(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])|(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_]))"), (flags || "") + "u");
  }
  var FE = {
    edit: wordRe("\\b(edit|change|changes|modify|fix|correct|update|replace|rename|translate|rewrite|reword|rephrase|proofread|" +
      "reformat|format|add|insert|append|remove|delete|cut|shorten|lengthen|expand|resize|crop|rotate|compress|flip|" +
      "mirror|shrink|recadre[rz]?|redimensionne[rz]?|pivote[rz]?|recorta[rn]?|redimensiona[rn]?|gira[rn]?|" +
      "zuschneiden|drehen|verkleinern|" +
      "fill (?:in|out)|sort|redact|anonymi[sz]e|capitali[sz]e|clean up|tidy|turn|put|write|set|mark|highlight|" +
      "trim|speed (?:it |this |that )?up|slow (?:it |this |that )?down|louder|quieter|boost|amplify|denoise|normali[sz]e|fade|" +
      "make (?:it|this|them|the [\\p{L}\\p{N}_]+) (?:smaller|bigger|larger|shorter|longer|black and white|gr[ae]y(?:scale)?|square)|" +
      "modifie[rz]?|corrige[rz]?|tradui[st]|traduire|ajoute[rz]?|supprime[rz]?|remplace[rz]?|change[rz]|" +
      "cambia|corrige|traduce|añade|agrega|elimina|borra|reemplaza|altera|corrija|traduza|adicione|remova|substitua|" +
      "ändere|korrigiere|übersetze|füge|lösche|ersetze)\\b", "i"),
    file: wordRe("\\b(file|document|doc|docx|word|sheet|spreadsheet|excel|workbook|csv|deck|slides?|" +
      "powerpoint|presentation|pdf|picture|photo|image|fichier|documento|archivo|planilha|tableur|" +
      "datei|cells?|rows?|columns?|paragraphs?|pages?|headings?|audio|recording|voice ?note|" +
      "voice message|song|podcast|mp3)\\b", "i"),
    audio: wordRe("\\b(trim|cut|shorten|speed (?:it |this |that )?up|slow (?:it |this |that )?down|faster|slower|louder|quieter|" +
      "volume|boost|amplify|denoise|background noise|noise|normali[sz]e|fade(?: in| out)?|mono|" +
      "clean (?:it |this |that )?up|clearer|raccourci[rs]?|coupe[rz]?|acc[ée]l[èe]re[rz]?|ralenti[rs]?|plus fort|" +
      "recorta[rn]?|acelera[rn]?|más alto|lauter|leiser|kürzen)\\b", "i"),
    question: wordRe("^\\s*(what|why|how|who|when|where|which|whose|is|are|was|were|does|do|did|explain|summari[sz]e|" +
      "tell me|describe|list|show me|qu[e']|pourquoi|comment|qui|quand|o[uù]|qué|por qué|cómo|" +
      "quién|cuándo|dónde|o que|por que|como|was|warum|wie|wer|wann|wo)\\b", "i"),
    askTo: wordRe("\\b(can|could|would|will) you\\b|\\bplease\\b|\\bpls\\b|\\bkindly\\b|\\bs'il (te|vous) pla[iî]t\\b|" +
      "\\bpor favor\\b|\\bbitte\\b", "i"),
    picture: wordRe("\\b(resize|crop|rotate|flip|mirror|compress|shrink|black and white|gr[ae]y ?scale|upside down|" +
      "make (?:it|this|them|the [\\p{L}\\p{N}_]+) (?:smaller|bigger|larger|lighter|square|black and white|gr[ae]y)|" +
      "turn (?:it|this|them|the [\\p{L}\\p{N}_]+) (?:\\d+|left|right|upside down|around|sideways)|" +
      "recadre[rz]?|redimensionne[rz]?|pivote[rz]?|recorta[rn]?|redimensiona[rn]?|gira[rn]?|zuschneiden|drehen|" +
      "verkleinern)\\b", "i"),
    notEdit: wordRe("\\badd(ing)? (it |them |these |those |everything |all )?up\\b|\\bhow much\\b|\\bhow many\\b|" +
      "\\bwhat would\\b|\\bshould i\\b|\\bhow (do|can|could|should) i\\b", "i"),
    convert: wordRe("\\b(?:convert|turn|make|save|export|change|transform|give)\\b[^.?!\\n]{0,40}?\\b(?:in(?:to)?|to|as|a|an)\\s+" +
      "(?:an?\\s+)?(pdf|word|docx|excel|xlsx|spreadsheet|csv|powerpoint|pptx|slides?|markdown|md|text|txt|html|" +
      "web ?page|png|jpe?g|webp|mp3|wav|ogg|opus|m4a|flac|audio|voice ?note)\\b", "i"),
    to: { pdf: "pdf", word: "docx", docx: "docx", excel: "xlsx", xlsx: "xlsx", spreadsheet: "xlsx", csv: "csv",
          powerpoint: "pptx", pptx: "pptx", slide: "pptx", slides: "pptx", markdown: "md", md: "md", text: "txt", txt: "txt",
          html: "html", webpage: "html", "web page": "html", png: "png", jpg: "jpg", jpeg: "jpg", webp: "webp",
          mp3: "mp3", wav: "wav", ogg: "ogg", opus: "ogg", m4a: "m4a", flac: "flac", audio: "mp3", "voice note": "ogg", voicenote: "ogg" },
    kinds: /\.(docx|docm|dotx|pptx|pptm|xlsx|xlsm|odt|ods|odp|csv|tsv|pdf|png|jpe?g|webp|gif|bmp|tiff?|mp3|wav|m4a|aac|ogg|oga|opus|flac|weba|amr|aiff?|wma|txt|md|markdown|json|xml|ya?ml|ini|toml|cfg|conf|py|m?js|cjs|ts|jsx|tsx|java|kts?|c|h|cpp|hpp|cs|go|rs|rb|php|swift|dart|scala|lua|r|m|pl|sql|html?|css|scss|less|sh|bash|zsh|ps1|bat|log|srt|vtt|svg|tex|ics|vcf|gpx|kml|gradle|properties|vue|svelte)$/i
  };
  function wantsEdit(text, attachedNow, picture, audio) {  // a picture or audio: changed only when the message says how
    var t = String(text || "").trim();
    if (!t || t.length > 4000 || !FE.edit.test(t) || FE.notEdit.test(t)) return false;
    if (FE.question.test(t) && !FE.askTo.test(t)) return false;
    if (picture && !FE.picture.test(t)) return false;
    if (audio && !FE.audio.test(t)) return false;
    return attachedNow !== false || FE.file.test(t);
  }
  function isPicture(name) { return /\.(png|jpe?g|webp|gif|bmp|tiff?)$/i.test(String(name || "")); }
  var AUDIO_NAME = /\.(mp3|wav|m4a|aac|ogg|oga|opus|flac|weba|amr|aiff?|wma)$/i, VIDEO_NAME = /\.(mp4|mov|m4v|webm|mkv|avi|3gp|wmv|mpe?g)$/i;
  function isAudio(name) { return AUDIO_NAME.test(String(name || "")); }
  function convertFor(name, text) {                   // audio becomes only audio (file_editor.convert_for, 0.1.172)
    var to = wantsConvert(text); if (!to) return "";
    var sound = isAudio(name) || VIDEO_NAME.test(String(name || ""));
    return sound === ["mp3", "wav", "ogg", "m4a", "flac"].indexOf(to) >= 0 ? to : "";
  }
  function wantsConvert(text) {
    var m = FE.convert.exec(String(text || ""));
    if (!m) return "";
    var w = m[1].toLowerCase().replace(/\s+/g, " ");
    return FE.to[w] || FE.to[w.replace(/ /g, "")] || "";
  }
  function namedIn(name, text) {
    var t = String(text || "").toLowerCase(), n = String(name || "").toLowerCase();
    if (!n) return false;
    if (t.indexOf(n) >= 0) return true;
    var stem = n.replace(/\.[^.]*$/, "");
    if (stem.length < 3) return false;
    return new RegExp("(?<![\\p{L}\\p{N}_])" + stem.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(?![\\p{L}\\p{N}_])", "u").test(t);
  }
  var REFER = "(?:the|this|that|my|our|your|his|her|their|le|la|les|ce|cette|mon|ma|mes|notre|votre|el|este|esta|mi|" +
              "tu|su|o|meu|minha|der|die|das|dieser|diese|dieses|mein|meine|unser|unsere)\\s+";
  function refersTo(name, text) {                   // "report.docx", "the report", "my report" -- not "a report"
    var t = String(text || "").toLowerCase(), n = String(name || "").toLowerCase();
    if (!n) return false;
    if (t.indexOf(n) >= 0) return true;
    var stem = n.replace(/\.[^.]*$/, "");
    if (stem.length < 3) return false;
    return new RegExp("(?<![\\p{L}\\p{N}_])" + REFER + stem.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(?![\\p{L}\\p{N}_])", "u").test(t);
  }
  window.ginkFileRules = { wantsEdit: wantsEdit, wantsConvert: wantsConvert, namedIn: namedIn, refersTo: refersTo,
                           convertFor: convertFor };   // parity tests

  // ---- a message that changes a file: the server makes the change (POST /files/edit, /files/convert)
  function fileOrChat(s, aid, text, atts, opts) {
    var to = wantsConvert(text);
    var here = atts.filter(function (a) {                // documents, and photos too ("crop it square", "make it a PDF")
      return (a.data || a.upload_id || (a.kind === "image" && a.data_url && !/^live-/.test(a.name || ""))) && FE.kinds.test(a.name || "");
    });
    if (here.length) {
      var a = here.filter(function (x) { return namedIn(x.name, text); })[0] || here[0];
      if (!(convertFor(a.name, text) || wantsEdit(text, true, isPicture(a.name), isAudio(a.name)))) return chat(s, aid, opts);
      return fileJob(s, aid, text, { name: a.name, data: a.data || a.data_url, upload_id: a.upload_id }, opts);
    }
    if (atts.length || !(to || FE.edit.test(text))) return spokenOr(s, aid, text, atts, opts);
    return chatFiles(s.id).then(function (files) {
      var kept = files.filter(function (f) { return (f.data || f.upload_id) && FE.kinds.test(f.name || ""); });
      var sure = kept.filter(function (f) { return refersTo(f.name, text); });      // "the report", "budget.xlsx"
      var named = sure.length ? sure : kept.filter(function (f) { return namedIn(f.name, text); });
      var pick = named.length ? named[named.length - 1] : (kept.length === 1 && FE.file.test(text) ? kept[0] : null);
      if (!pick || !(convertFor(pick.name, text) || wantsEdit(text, sure.length > 0, isPicture(pick.name), isAudio(pick.name)))) return spokenOr(s, aid, text, atts, opts);
      return fileJob(s, aid, text, { name: pick.name, data: pick.data, upload_id: pick.upload_id }, opts);
    });
  }
  // ---- audio Gink makes in its own voice (0.1.172; the apps: groq_worker._spoken_reply, rules: file_editor.py)
  var SPOKEN_MAKE = wordRe("\\b(make|create|record|generate|produce|give me|send me)\\b[^.?!\\n]{0,40}?\\b(mp3|wav|ogg|m4a|voice ?note|" +
    "voice message|audio(?: file| clip| message| version)?|recording|podcast intro|jingle)\\b", "i");
  var SPOKEN_WORDS = /["\u201c]([^"\u201d]{2,1500})["\u201d]|\b(?:saying|that says|which says|with the words|that goes)\s*:?\s*([\s\S]{2,1500})$/i;
  var SCRIPT_PROMPT = "Write only the words to be spoken aloud for this request -- no title, no notes, no stage directions, no " +
    "Markdown, no quotation marks around it. Natural spoken sentences, in the language of the request, under " +
    "180 words unless it asks for more.";
  function spokenRequest(text) {
    var t = String(text || "").trim();
    if (!t || t.length > 3000 || !SPOKEN_MAKE.test(t)) return ["", ""];
    var low = t.toLowerCase();
    var fmt = /\bwav\b/.test(low) ? "wav" : /\bm4a\b/.test(low) ? "m4a" : /voice ?note|voice message|\bogg\b/.test(low) ? "ogg" : "mp3";
    var m = SPOKEN_WORDS.exec(t);
    return [fmt, m ? String(m[1] || m[2] || "").trim() : ""];
  }
  window.ginkFileRules.spokenRequest = spokenRequest;
  function spokenOr(s, aid, text, atts, opts) {
    var sp = !atts.length ? spokenRequest(text) : ["", ""];
    return sp[0] ? makeSpoken(s, aid, text, sp[0], sp[1], opts) : chat(s, aid, opts);
  }
  function makeSpoken(s, aid, text, fmt, words, opts) {
    function json(r) { return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); }); }
    if (!words && /\b(it|this|that|your (?:answer|reply))\b/i.test(text)) {
      var prev = s.messages.slice(0, -1).filter(function (m) { return m.role === "assistant" && typeof m.content === "string" && m.content.trim(); }).pop();
      if (!prev) return chat(s, aid, opts);              // "make it an mp3" with nothing before it: not this
      words = plainForSpeech(prev.content).slice(0, 1500);
    }
    var ctrl = new AbortController(); W.busy = ctrl;
    setSpinLabel(aid, words ? "Recording it in Gink\u2019s voice\u2026" : "Writing the words\u2026");
    var script = words ? Promise.resolve(words) : api("/ai/openai/v1/chat/completions", { model: W.model || "gink-crystal",
        temperature: 0.7, max_tokens: 900, messages: [{ role: "system", content: SCRIPT_PROMPT }, { role: "user", content: text }] },
        { signal: ctrl.signal, patient: true }).then(json).then(function (j) {
          var m = ((j.choices || [])[0] || {}).message || {};
          return String(m.content || "").replace(/<think>[\s\S]*?(<\/think>|$)/g, "").trim().replace(/^["\u201c]|["\u201d]$/g, "");
        });
    return script.then(function (w) {
      if (!w) throw new Error("No words came back to record.");
      words = w; setSpinLabel(aid, "Recording it in Gink\u2019s voice\u2026");
      var title = words.replace(/[<>:"\/\\|?*#%{}\[\]^~`\u0000-\u001f]/g, " ").replace(/\s+/g, " ").slice(0, 48).trim() || "Gink voice";
      return api("/files/make", { format: fmt, title: title, content: words.slice(0, 1500), voice: W.prefs.voice || "" },
                 { signal: ctrl.signal, patient: true, timeout: 300000 }).then(json);
    }).then(function (f) {
      var out = { name: f.name, data: "data:" + f.mime + ";base64," + f.data, size: f.size };
      return madeFile(s.id, out).then(function (shown) {
        var said = words.length <= 600 ? words : words.slice(0, 600).replace(/\s+\S*$/, "") + "\u2026";
        var md = "Here it is in Gink\u2019s voice (" + fmt.toUpperCase() + "):\n\n> " + said.replace(/\n+/g, " ") + "\n\n[" +
                 fileIcon(shown.name) + " " + shown.name + " \u00b7 " + humanSize(shown.size) + "](gink://file/" + encodeURIComponent(shown.name) + ")";
        return finish(aid, md).then(function (t) {
          if (window.addVoiceNote) addVoiceNote(aid, out.data, { name: shown.name });
          return t;
        });
      });
    }).catch(function (e) {
      if (e && e.name === "AbortError") { setPlainText(aid, "Stopped."); return ""; }
      if (e && e.message === "signed out") return "";
      return finish(aid, "I couldn\u2019t make the audio: " + ((e && e.message) || "the voice service had a problem."));
    });
  }
  function fileJob(s, aid, text, target, opts) {
    var to = convertFor(target.name, text),
        edit = wantsEdit(to ? text.replace(FE.convert, " ") : text, true, isPicture(target.name), isAudio(target.name));
    if (!edit && !to) return chat(s, aid, opts);
    setSpinLabel(aid, edit ? "Changing " + target.name + "\u2026" : "Turning " + target.name + " into " + to.toUpperCase() + "\u2026");
    var ctrl = new AbortController(); W.busy = ctrl;
    var context = s.messages.slice(-4, -1).filter(function (m) { return m.role === "user" || m.role === "assistant"; })
      .map(function (m) { return (m.role === "user" ? "Person: " : "Gink: ") + String(typeof m.content === "string" ? m.content : "").slice(0, 1500); }).join("\n");
    function json(r) { return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); }); }
    var source = target.upload_id ? { upload_id: target.upload_id } : { data: target.data };    // a big file: already up (0.1.173)
    var edited = edit ? api("/files/edit", Object.assign({ name: target.name, instruction: text, context: context }, source),
                            { signal: ctrl.signal, patient: true, timeout: 300000 }).then(json) : Promise.resolve(null);
    return edited.then(function (ed) {
      if (ed && !ed.edited && (ed.answer || !to)) {
        if (!ed.answer && ed.problems && ed.problems.length) throw new Error("I couldn\u2019t change " + target.name + ": " + ed.problems.slice(0, 3).join(" "));
        return null;                                      // a question about the file after all: the normal answer
      }
      var cur = ed && ed.edited ? { name: ed.name, data: "data:" + ed.mime + ";base64," + ed.data, text: ed.text || "", size: ed.size } : target;
      if (!to) return [ed, cur, null];
      var from = cur.upload_id && cur === target ? { upload_id: cur.upload_id } : { data: cur.data };
      return api("/files/convert", Object.assign({ name: cur.name, to: to }, from), { signal: ctrl.signal, patient: true, timeout: 300000 })
        .then(json).then(function (cv) {
        return [ed, cur, { name: cv.name, data: "data:" + cv.mime + ";base64," + cv.data, size: cv.size }];
      });
    }).then(function (res) {
      if (res === null) return chat(s, aid, opts);
      var ed = res[0], cur = res[1], out = res[2] || cur;
      var keeping = ed && ed.edited && !s.temporary    // the chat's copy is the newest version: the next change builds on it
        ? chatFilesKeep(s.id, [{ name: target.name, kind: "file", text: cur.text, data: cur.data }]) : Promise.resolve();
      return keeping.then(function () { return madeFile(s.id, out); }).then(function (shown) {
        var lines = [];
        if (ed && ed.edited) {
          lines.push(ed.summary || "I changed " + target.name + ".");
          (ed.changes || []).slice(0, 10).forEach(function (c) { lines.push("- " + c); });
          if ((ed.changes || []).length > 10) lines.push("- and " + (ed.changes.length - 10) + " more changes");
          if (ed.problems && ed.problems.length) lines.push("\nI couldn\u2019t do everything: " + ed.problems.slice(0, 3).join(" "));
        }
        if (to) lines.push(lines.length ? "\nIt\u2019s a " + to.toUpperCase() + " now." : "Here it is as " + to.toUpperCase() + ".");
        lines.push("\n[" + fileIcon(shown.name) + " " + shown.name + " \u00b7 " + humanSize(shown.size) + "](gink://file/" +
                   encodeURIComponent(shown.name) + ")");
        return finish(aid, lines.join("\n").trim());
      });
    }).catch(function (e) {
      if (e && e.name === "AbortError") { setPlainText(aid, "Stopped."); return ""; }
      if (e && e.message === "signed out") return "";
      var msg = (e && e.message) || "Can\u2019t reach the Gink server.";
      return finish(aid, /^I couldn/.test(msg) ? msg : "I couldn\u2019t change " + target.name + ": " + msg);
    });
  }
  function chatFilesKeep(sid, atts) {               // a message's documents (and files Gink made from them) stay
    var docs = (atts || []).filter(function (a) { return a && a.name && (a.text || a.data || a.upload_id) && a.kind !== "image" && a.kind !== "video"; });
    if (!docs.length || !sid || /^tmp-/.test(sid)) return Promise.resolve();
    var gen = (CF.gen[sid] || 0) + ":" + CF.genAll;
    function gone() { return (CF.gen[sid] || 0) + ":" + CF.genAll !== gen; }   // the chat was deleted meanwhile
    function keep() {
      if (gone()) return Promise.resolve();
      return chatFiles(sid).then(function (files) {
        if (gone()) return;
        var names = docs.map(function (d) { return String(d.name).toLowerCase(); });
        var out = files.filter(function (f) { return names.indexOf(String(f.name).toLowerCase()) < 0; });
        docs.forEach(function (d) {
          out.push({ name: String(d.name).slice(0, 120), text: String(d.text || "").slice(0, 300000),
                     data: d.data && String(d.data).length <= CHAT_FILE_DATA_MAX ? String(d.data) : "", added: now(),
                     upload_id: d.upload_id || "", archive: !!d.archive });   // a big file: on the server for an hour (0.1.173)
        });
        return chatFilesSave(sid, out.slice(-CHAT_FILES_MAX));
      });
    }
    var done = (CF.chain[sid] || Promise.resolve()).then(keep, keep);    // one after another: the newest version wins
    CF.chain[sid] = done.catch(function () {});
    return done;
  }
  window.ginkChatFiles = chatFiles;                // the files a chat keeps (tests, and the page if it shows them)
  function chatFilesNote(files, question, attachedNow) {      // the parts that matter for this message
    var skip = (attachedNow || []).map(function (n) { return String(n).toLowerCase(); });
    var kept = (files || []).filter(function (f) { return f.text && skip.indexOf(String(f.name).toLowerCase()) < 0; });
    if (!kept.length || !window.GinkProjects) return "";
    return GinkProjects.filesNote({ files: kept.map(function (f) { return { name: f.name, text: f.text }; }) }, question || "",
                                  CHAT_FILES_CHARS, CHAT_FILES_HEAD, "this chat");
  }
  // ---- attachments: photos stay in the browser; documents are read by the server
  W.atts = [];
  function chipOf(a) { return { name: a.name, kind: a.kind, thumb: a.thumb || "", note: a.note || "", loading: !!a.loading }; }
  // ---- files of any kind (0.1.173): read by Gink's server two at a time (a slow line isn't flooded), retried by
  // themselves after a dropped connection. A file over UP_WHOLE goes up in parts that continue where they stopped
  // (POST /uploads, PUT /uploads/{id}?offset=N). Since 0.1.175 up to UP.max (2 GB, the server says): parts grow on a
  // fast line (up to 8 MB) and shrink on a slow one, the same file dropped again carries on where it stopped (its
  // fingerprint), the chip says how much is up and how long is left, and removing it stops and deletes the upload.
  var UP_WHOLE = 4 * 1024 * 1024, UP_PART = 512 * 1024;
  var UP = { max: 2 * 1024 * 1024 * 1024, min: 256 * 1024, top: 8 * 1024 * 1024 };
  window.ginkTakesFiles = true;
  var READS = { running: 0, waiting: [] };
  function nextRead() {
    while (READS.running < 2 && READS.waiting.length) {
      var job = READS.waiting.shift(); READS.running++;
      job().then(function () { READS.running--; nextRead(); }, function () { READS.running--; nextRead(); });
    }
  }
  function dropSlot(slot, why) {
    var i = W.atts.indexOf(slot); if (i >= 0) W.atts.splice(i, 1); showAtts();
    setStatus(why || "Gink can't read " + slot.name + "."); setTimeout(function () { setStatus(""); }, 5000);
  }
  function readSlot(slot, what) {
    READS.waiting.push(function () {
      return api("/attachments/read", what, { patient: true, timeout: 300000 }).then(function (r) {
        return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); });
      }).then(function (j) {
        if (W.atts.indexOf(slot) < 0) return;                 // removed meanwhile
        slot.loading = false;
        if (j.kind === "image" && j.data_url) {               // a TIFF, BMP, PSD...: a picture Gink can look at
          slot.kind = "image"; slot.thumb = j.thumb || j.data_url; slot.data_url = j.data_url; slot.data = ""; slot.note = "";
        } else {
          slot.text = j.text; slot.note = j.note || ""; slot.audio = j.kind === "audio";
          if (j.entries_total) slot.archive = true;          // an archive: any file in it can be read by name (0.1.175)
        }
        showAtts();
      }).catch(function (e) {
        dropSlot(slot, (e && e.message && e.message !== "signed out") ? e.message : "Gink can't read " + slot.name + ".");
      });
    });
    nextRead();
  }
  function sizeWords(n) {
    return n >= 1073741824 ? (n / 1073741824).toFixed(1) + " GB" : n >= 1048576 ? Math.max(1, Math.round(n / 1048576)) + " MB"
         : Math.max(1, Math.round(n / 1024)) + " KB";
  }
  function leftWords(secs) {
    if (!(secs >= 0)) return "";
    if (secs < 60) return "under a minute left";
    if (secs < 3600) return Math.ceil(secs / 60) + " min left";
    var h = Math.floor(secs / 3600), m = Math.round((secs - h * 3600) / 60);
    return h + " h" + (m ? " " + m + " min" : "") + " left";
  }
  function upNote(at, size, secs) {                  // "312 of 812 MB · 3 min left" (one line on the chip)
    if (size < 50 * 1048576) return "Uploading " + Math.floor(at * 100 / size) + "%";
    var left = leftWords(secs), done = sizeWords(at), all = sizeWords(size);
    if (done.slice(-3) === all.slice(-3)) done = done.slice(0, -3);   // "312 of 812 MB", not "312 MB of 812 MB"
    return done + " of " + all + (left ? " \u00b7 " + left : " uploaded");
  }
  function uploadParts(file, name, progress, slot) {
    var size = file.size, restarted = false, part = UP_PART, t0 = 0, base = 0;
    var top = dataSaver() ? Math.min(UP.top, 2 * 1048576) : UP.top;            // Data saver: smaller parts
    var fingerprint = name + "|" + size + "|" + (file.lastModified || 0);        // the same file again: carries on
    function json(r) { return r.ok || r.status === 409 ? r.json() : errorText(r).then(function (t) { throw new Error(t); }); }
    function start() {
      return api("/uploads", { name: name, size: size, mime: file.type || "", fingerprint: fingerprint }, { patient: true })
        .then(json).then(function (j) {
          if (j.max_chunk) top = Math.min(top, j.max_chunk);
          if (slot) slot.upload_id = j.id;                  // removing the chip deletes it
          base = j.received || 0; t0 = Date.now();
          return send(j.id, j.received || 0);
        });
    }
    function eta(at) {
      var secs = (Date.now() - t0) / 1000, done = at - base;
      return secs >= 3 && done > 0 ? (size - at) / (done / secs) : -1;
    }
    function send(id, at) {
      if (slot && slot.cancelled) return Promise.reject(new Error("cancelled"));
      if (at >= size) return Promise.resolve(id);
      progress(at, size, eta(at));
      var began = Date.now();
      return file.slice(at, Math.min(size, at + part)).arrayBuffer().then(function (buf) {
        return api("/uploads/" + encodeURIComponent(id) + "?offset=" + at, buf,
                   { method: "PUT", raw: true, patient: true, key: id + "-" + at, timeout: 180000 });
      }).then(function (r) {
        if (r.status === 404 && !restarted) { restarted = true; return start(); }       // the server restarted: again
        if (r.status === 413 && part > UP.min) { part = Math.max(UP.min, Math.floor(part / 2)); top = part; return send(id, at); }
        return json(r).then(function (j) {
          var took = (Date.now() - began) / 1000;      // a fast line: bigger parts (fewer requests); a slow one: smaller
          if (r.ok && took < 1.5 && part < top) part = Math.min(top, part * 2);
          else if (r.ok && took > 8 && part > UP.min) part = Math.max(UP.min, Math.floor(part / 2));
          return send(id, typeof j.received === "number" ? j.received : at);
        });
      });
    }
    return start();
  }
  // ---- the files inside an attached archive (0.1.175): a message that names one ("what does src/app.py do?") gets
  // it, read by Gink's server from the archive sent in parts -- this message's archives, and the chat's (an hour)
  var NAMES_A_FILE = /[\w\-]\.[A-Za-z0-9]{1,8}\b|[\w\-]\/[\w\-]/;
  function archiveParts(s, text, atts) {
    if (!text || !NAMES_A_FILE.test(text)) return Promise.resolve([]);
    var now = (atts || []).filter(function (a) { return a.upload_id && a.archive; });
    var kept = s && !s.temporary ? chatFiles(s.id) : Promise.resolve([]);
    return kept.then(function (files) {
      var names = now.map(function (a) { return String(a.name).toLowerCase(); });
      var all = now.concat((files || []).filter(function (f) {
        return f.upload_id && f.archive && names.indexOf(String(f.name).toLowerCase()) < 0; }));
      return Promise.all(all.slice(0, 3).map(function (a) {
        var base = "/uploads/" + encodeURIComponent(a.upload_id);
        return api(base + "/entries", { mentioned: text.slice(0, 4000), limit: 3 }).then(function (r) { return r.ok ? r.json() : { data: [] }; })
          .then(function (j) {
            return Promise.all((j.data || []).map(function (e) {
              return api(base + "/entry", { path: e.path }, { timeout: 120000 }).then(function (r) { return r.ok ? r.json() : null; })
                .catch(function () { return null; });
            }));
          }).catch(function () { return []; });
      }));
    }).then(function (lists) {
      var out = [];
      (lists || []).forEach(function (l) { (l || []).forEach(function (e) {
        if (e && e.kind === "text" && e.text) out.push({ name: e.name, kind: "text", text: e.text, note: e.note || "" }); }); });
      return out;
    }).catch(function () { return []; });
  }
  function showAtts() { setAttachments(W.atts.map(chipOf)); }
  function historyText(msg, atts) {             // synced history keeps file NAMES, never contents
    return atts.length ? (msg ? msg + "\n\n" : "") + "\uD83D\uDCCE " + atts.map(function (a) { return a.name; }).join(", ") : msg;
  }
  function mmss(t) { t = Math.max(0, Math.round(t || 0)); return Math.floor(t / 60) + ":" + ("0" + (t % 60)).slice(-2); }
  function buildContent(msg, atts) {             // what the AI receives (same format as the apps: attachments.picture_parts)
    var docs = atts.filter(function (a) { return a.kind === "text"; }), imgs = atts.filter(function (a) { return a.kind === "image"; });
    var vids = atts.filter(function (a) { return a.kind === "video" && a.frames && a.frames.length; });
    var t = msg;
    if (docs.length) {
      t = docs.map(function (a) {
        return '<attached_file name="' + a.name.replace(/"/g, "'") + '"' + (a.note ? " (" + a.note + ")" : "") + ">\n" + a.text + "\n</attached_file>";
      }).join("\n\n") + "\n\n" + (msg || "Please read the attached file(s) and summarise the important points.");
    }
    if (!imgs.length && !vids.length) return t;
    var budget = 5, urls = [], notes = [];        // photos first, then each video's frames in order: 5 pictures at most
    imgs.forEach(function (a) { if (budget && a.data_url) { urls.push(a.data_url); budget--; } });
    vids.forEach(function (a) {
      if (!budget) return;
      var take = a.frames.slice(0, budget); budget -= take.length;
      notes.push("The video \u201c" + a.name + "\u201d" + (a.duration ? " (" + mmss(a.duration) + " long)" : "") + " is attached as " +
                 take.length + " pictures: frames taken from it in order, at " + take.map(function (f) { return mmss(f.at); }).join(", ") +
                 ". Treat them as one moving scene and describe what happens across them.");
      take.forEach(function (f) { urls.push(f.data); });
    });
    var asked = t || (notes.length && !imgs.length ? "What happens in this video?" : "What's in this image?");
    return [{ type: "text", text: notes.length ? notes.concat([asked]).join("\n\n") : asked }].concat(urls.map(function (u) {
      return { type: "image_url", image_url: { url: u } };
    }));
  }

  function send(text, opts) {
    opts = opts || {};
    text = (text || "").trim();
    var atts = opts.voice ? [] : W.atts.slice();
    if ((!text && !atts.length) || W.busy) return Promise.resolve("");
    // "look at my screen": Live screen view starts by itself and asks with what's on the screen
    if (!opts.voice && !atts.length && window.GINK_SCREEN_RE && GINK_SCREEN_RE.test(text) && window.screenViewAvailable &&
        screenViewAvailable() && window.openScreenView) { openScreenView(text); return Promise.resolve(""); }
    if (atts.some(function (a) { return a.loading; })) {
      setStatus("Wait a moment: a file is still loading."); setTimeout(function () { setStatus(""); }, 3000);
      return Promise.resolve("");
    }
    if (!W.current) {
      W.current = W.tempMode ? "tmp-" + uid() : uid();
      W.sessions[W.current] = { id: W.current, messages: [], title: "", pinned: false, deleted: false, updated: now(),
                                temporary: !!W.tempMode, project: W.tempMode ? "" : (W.pendingProject || "") };
      W.pendingProject = "";
      save("gink_draft_new", "");
    }
    var s = W.sessions[W.current], asked = Date.now();
    if (!s.temporary) chatFilesKeep(s.id, atts);               // its files stay with the chat (0.1.170)
    hideWelcome(); addUserMessage(text, atts.map(chipOf));
    if (W.prefs.use_memory !== false && window.showRecalled) showRecalled(recallMemories(text));   // "Recalled memory"
    s.messages.push({ role: "user", content: historyText(text, atts), ts: stamp() }); touch(s.id); refreshSidebar();
    var content = buildContent(text, atts);
    var photos = atts.filter(function (a) { return a.kind === "image" && a.data_url && !/^live-/.test(a.name || ""); })
                     .map(function (a) { return a.data_url; });                 // never Live frames
    if (photos.length && !s.temporary && !W.care) {
      if (W.prefs.people_on && typeof peopleAuto === "function") photos.forEach(function (d) { peopleAuto(d, "chat"); });
      else if (typeof peoplePending === "function") peoplePending(photos);    // off: Gink offers once; a yes groups these too
    }
    W.atts = []; showAtts();
    var drafts = load("gink_drafts", {}); delete drafts[s.id]; save("gink_drafts", drafts);
    var aid = "a" + uid().slice(0, 12);
    addAssistantMessage(aid, "Thinking\u2026");
    setComposerBusy(true);
    var web = !atts.length && (W.model === "gink-search" || WEB_RE.test(text.replace(LINK_RE, " ")));   // a link's own words aren't a search
    var opening = !atts.length ? linkLabel(text) : "";
    if (opening) setSpinLabel(aid, opening);                 // the server opens the link first (0.1.164)
    else if (web) setSpinLabel(aid, "Searching the web\u2026");
    var job = !atts.length && siteFollowUp(s, text) ? makeSite(text, aid, true, s.site, s)
            : SITE_EDIT_RE.test(text) && !atts.length ? makeSite(text, aid, true, null, s)
            : SITE_RE.test(text) && !atts.length ? makeSite(text, aid, false, null, s)
            : IMAGE_RE.test(text) && (!atts.length || photoOf(atts)) ? makeImage(text, aid, photoOf(atts))
            : !atts.length && asksForNews(text) ? readNews(aid)
            : archiveParts(s, text, atts).then(function (more) {          // files inside an archive it names (0.1.175)
                return fileOrChat(s, aid, text, atts, { voice: opts.voice, last: more.length ? buildContent(text, atts.concat(more)) : content,
                                                        web: web, attached: atts.map(function (a) { return a.name; }) });
              });
    return job.then(function (reply) {
      if (reply) { s.messages.push({ role: "assistant", content: reply, ts: stamp() }); touch(s.id); }
      W.busy = null; setComposerBusy(false); refreshSidebar(); sync();
      // A lasting fact they mentioned is remembered BY ITSELF (the server uses the apps' rules: never health, never in
      // a healthcare workspace), with Undo in the notification. Never in a temporary chat, never when memory is off.
      if (reply && text && !atts.length && !s.temporary && W.prefs.use_memory !== false && W.prefs.memory_suggest !== false &&
          text.length <= 400) {
        api("/memory/auto", { text: text, sensitive: keepSensitive() }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
          if (j && j.saved) remembered(j.saved, "mem-auto");
        }).catch(function () {});
      }
      if (reply && !s.temporary && W.token && W.prefs.use_memory !== false && W.prefs.memory_suggest !== false) memgen(s);
      if (reply && !s.temporary && W.token && W.prefs.use_memory !== false && !W.care && W.prefs.chat_memory !== false) chatMemoryUpdate(s);
      // Settings > Notifications > "When an answer is ready" (0.1.167): a longer answer finished while this tab is hidden
      if (reply && document.hidden && W.prefs.notify_answers !== false && Date.now() - asked > 6000) {
        var said = (window.plainText ? plainText(reply, "") : reply).replace(/\s+/g, " ").trim();
        ginkNotify({ id: "answer-" + s.id, icon: "\u2713", title: titleOf(s) || "Gink answered", body: said.slice(0, 140) + (said.length > 140 ? "\u2026" : ""),
                     open: s.id, timeout: 9000, actions: [{ label: "Open", emit: "select_session", value: s.id, primary: true }] });
      }
      return reply;
    });
  }

  // ---- memory: "Generate memory from chats" and "Include sensitive topics in memory" (Settings > Memory)
  function keepSensitive() { return W.prefs.memory_sensitive === true && !W.teen && !W.care; }   // the server checks too
  function remembered(m, nid) {                    // a memory Gink kept by itself: in this browser too, with Undo
    var all = W.memories || {};
    Object.keys(all).forEach(function (id) { if (m.replaced && all[id].text === m.replaced) delete all[id]; });
    all[m.id] = { text: m.text, created: Date.now() / 1000 }; W.memories = all; save("gink_memories", all);
    if (typeof ginkNotify === "function") ginkNotify({ id: nid || "mem-auto", title: m.replaced ? "Updated" : "Remembered", body: m.text,
      icon: "\uD83E\uDDE0", timeout: 6000, actions: [{ label: "Undo", emit: "memory_undo", value: { id: m.id, replaced: m.replaced || "" } }] });
  }
  W.memgen = {};                                   // chat -> how many of the person's messages were looked at
  function memgen(s) {                             // every 4 messages they send: the AI's picks (server rules apply)
    var said = s.messages.filter(function (m) { return m.role === "user"; }).length;
    if (W.care || said - (W.memgen[s.id] || 0) < 4) return;
    W.memgen[s.id] = said;
    var msgs = s.messages.slice(-16).map(function (m) {
      return { role: m.role, content: typeof m.content === "string" ? m.content.slice(0, 1500) : "" }; });
    api("/memory/generate", { messages: msgs, sensitive: keepSensitive() }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { ((j && j.saved) || []).forEach(function (m, i) { remembered(m, "mem-gen-" + i); }); }).catch(function () {});
  }
  // ---- each chat's own memory (0.1.166; services/chat_memory.py): what Gink keeps about ONE chat, so a long chat
  // keeps its thread after older messages no longer fit -- and "continue" means this chat's work, never another's.
  // Updated every 6 messages by Gink's server (it keeps nothing: the chat has it and syncs it), shown in the chat's
  // menu (Chat memory) to read, forget or turn off.
  function chatMemoryNote(m) {
    if (W.prefs.chat_memory === false) return "";              // Settings > Memory > Chat memory off (0.1.167)
    if (!m || m.off || !(m.summary || (m.facts || []).length)) return "";
    return ["What you remember about THIS chat (from its earlier messages -- some may no longer be shown below; it " +
            "belongs to this chat only, so never bring other chats into it unless the person asks):"]
      .concat(m.summary ? ["About: " + m.summary] : []).concat((m.facts || []).map(function (f) { return "- " + f; })).join("\n");
  }
  function chatMemoryUpdate(s) {
    var m = s.memory || {}, n = (s.messages || []).length, upto = Math.min(m.upto || 0, n);
    if (m.off || n < 6 || n - upto < 6 || s.cmBusy) return;
    s.cmBusy = true;
    var fresh = s.messages.slice(upto).slice(-24).map(function (x) {
      return { role: x.role, content: typeof x.content === "string" ? x.content.slice(0, 3000) : "" }; });
    api("/memory/chat", { title: titleOf(s), memory: m, messages: fresh, count: n })
      .then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
        if (j && j.memory && !(s.memory && s.memory.off)) {
          s.memory = j.memory; touch(s.id); persist(); sync();
          if (window.setChatMemory) setChatMemory(s.id, s.memory);
        }
      }).catch(function () {}).then(function () { s.cmBusy = false; });
  }
  function chatMemoryForget(m, index) {
    m = JSON.parse(JSON.stringify(m || {}));
    if (index === null || index === undefined) return { summary: "", facts: [], upto: m.upto || 0, updated: Date.now() / 1000, off: !!m.off };
    if (index === -1) m.summary = ""; else if (m.facts && index >= 0 && index < m.facts.length) m.facts.splice(index, 1);
    m.updated = Date.now() / 1000; return m;
  }

  function importMemories(text) {                  // "Import memory from other AI providers": the other assistant's answer
    return api("/memory/import", { text: String(text || "").slice(0, 200000), sensitive: keepSensitive() }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.detail || "That didn\u2019t work. Please try again.");
        var all = W.memories || {};
        (j.saved || []).forEach(function (m) {
          Object.keys(all).forEach(function (id) { if (m.replaced && all[id].text === m.replaced) delete all[id]; });
          all[m.id] = { text: m.text, created: Date.now() / 1000 };
        });
        W.memories = all; save("gink_memories", all);
        var n = (j.saved || []).length, bits = [n ? "Added " + n + (n === 1 ? " memory." : " memories.") : "Nothing new to add."];
        if (j.skipped_sensitive) bits.push("Skipped " + j.skipped_sensitive + " about sensitive topics (turn on \u201cInclude sensitive topics in memory\u201d to keep them).");
        if (j.skipped) bits.push("Skipped " + j.skipped + " Gink never keeps (like passwords or numbers).");
        if (j.full) bits.push("Gink\u2019s memory is full: forget something first.");
        settingsToast(bits.join(" "));
      });
    }).catch(function (err) { settingsToast(err.message); });
  }

  function chat(s, aid, opts) {
    opts = opts || {};
    var ctrl = new AbortController(); W.busy = ctrl;
    return chatFiles(s.id).then(function (files) { return chatAsk(s, aid, opts, ctrl, files); });
  }
  function chatAsk(s, aid, opts, ctrl, files) {
    // the whole chat (0.1.170: it was the last 24 messages) -- Gink's server folds a long chat's older turns to fit
    // the model instead of leaving them out (services/chat_reader.py)
    var history = s.messages.slice(-WHOLE_CHAT).map(function (m) { return { role: m.role, content: m.content }; });
    if (opts.last !== undefined && history.length) history[history.length - 1].content = opts.last;   // files + photos
    var asked = (s.messages.filter(function (m) { return m.role === "user"; }).slice(-1)[0] || {}).content;
    var lead = [{ role: "system", content: systemPrompt(opts.voice) }]
      .concat(projectContext(s, typeof asked === "string" ? asked : "")), cm = chatMemoryNote(s.memory);   // its project
    if (cm) lead.push({ role: "system", content: cm });         // this chat's own memory: its thread (0.1.166)
    var fn = chatFilesNote(files, typeof asked === "string" ? asked : "", opts.attached);
    if (fn) lead.push({ role: "system", content: fn });         // files attached earlier in this chat (0.1.170)
    var body = { model: W.model || undefined, stream: true, messages: lead.concat(history) };
    if (/^openai\/gpt-oss/.test(W.model || "openai/gpt-oss")) {                 // the model menu's Effort
      var eff = W.prefs.effort || "medium";
      body.reasoning_effort = { low: "low", medium: "medium", high: "high", extra: "high", max: "high" }[eff] || "medium";
      if (eff === "max") body.max_tokens = 32000;
    }
    if (opts.web) body.gink_web = true;                       // the server runs it as a web search
    return streamAnswer(s, aid, body, ctrl, opts).then(function (text) { return text === null ? "" : finish(aid, text); });
  }

  // ---- answers that continue after a dropped connection (0.1.173). The answer has an id (gink_resume): when the
  // connection drops, the server keeps writing it, and this picks it up from the last piece that arrived
  // (GET /ai/resume/{id}?from=N) once the connection is back -- or, when the server no longer has it (it restarted),
  // asks for the rest (gink_resume_from) and the server joins it on without repeats. A message sent offline waits for
  // the connection the same way. Stop stops it on the server too. What's being answered is kept in this browser
  // (gink_inflight), so a reload picks it up when its chat opens.
  var CHAT_URL = "/ai/openai/v1/chat/completions";
  var STALL_FIRST = 240000, STALL_NEXT = 60000;   // no bytes this long: a dead line (the server sends a keep-alive every 15 s)
  function inflight(sid, it) {
    var all = load("gink_inflight", {});
    if (it) all[sid] = it; else delete all[sid];
    save("gink_inflight", all);
  }
  function stopOnServer(rid) {
    if (!rid || !W.token) return;
    try { fetch("/ai/resume/" + encodeURIComponent(rid), { method: "DELETE", keepalive: true,
                                                         headers: { Authorization: "Bearer " + W.token } }).catch(function () {}); } catch (e) {}
  }
  function streamAnswer(s, aid, body, ctrl, opts) {
    var st = { rid: opts.rid || uid().replace(/-/g, ""), events: 0, text: "", done: false, err: "", started: Date.now(),
               drops: 0, saved: 0, resuming: false };
    var keep = !s.temporary, files = !!(opts.attached && opts.attached.length);
    body.gink_resume = st.rid;
    W.live = st;
    function remember(force) {
      if (!keep || (!force && Date.now() - st.saved < 2000)) return;
      st.saved = Date.now();
      inflight(s.id, { rid: st.rid, at: Date.now(), text: st.text.slice(0, 200000), files: files });
    }
    remember(true);
    function onData(data) {
      st.events++;
      if (!data) return;
      if (data === "[DONE]") { st.done = true; return; }
      try {
        var d = JSON.parse(data);
        if (d.error) {                // the server says these in plain words now; an older one: never the raw slip
          var em = String(d.error.message || "") + " " + String(d.error.code || "");
          st.text += st.text ? "\n\n*The answer stopped early because the AI service had a problem. Ask again to get the rest.*"
            : /tool_use_failed|tool choice is none|called a tool/i.test(em)
              ? "The AI service tripped over that one. Please ask again — it usually works the second time."
              : (d.error.message || "The AI service had a problem.");
          setPlainText(aid, st.text); return;
        }
        if (d.gink_status === "searching") setSpinLabel(aid, "Searching the web…");   // automatic searches too
        if (d.gink_links && window.showLinks) showLinks(aid, d.gink_links, "");    // the links it opened (0.1.165)
        if (d.gink_steps && d.gink_steps.forEach) d.gink_steps.forEach(function (t) { setSpinLabel(aid, String(t)); });   // what it did (0.1.172)
        var piece = d.choices && d.choices[0] && d.choices[0].delta && d.choices[0].delta.content;
        if (piece) { st.text += piece; (window.setQuickText || setPlainText)(aid, narrow(st.text)); remember(false); }   // formatted as it arrives
      } catch (e) {}
    }
    function read(r, actrl) {                                  // -> "done", or "cut" (the line dropped or went quiet)
      var reader = r.body.getReader(), dec = new TextDecoder(), buf = "", last = Date.now();
      var wd = setInterval(function () {
        if (Date.now() - last > (st.events ? STALL_NEXT : STALL_FIRST)) { clearInterval(wd); actrl.abort(); }
      }, 5000);
      function pump() {
        return reader.read().then(function (part) {
          if (part.done) return st.done ? "done" : "cut";
          last = Date.now();
          buf += dec.decode(part.value, { stream: true });
          var lines = buf.split("\n"); buf = lines.pop();
          for (var i = 0; i < lines.length && !st.done; i++) {
            var line = lines[i].trim();
            if (line.indexOf("data:") === 0) onData(line.slice(5).trim());
          }
          return st.done ? "done" : pump();
        });
      }
      return pump().then(function (how) { clearInterval(wd); return how; }, function (e) {
        clearInterval(wd);
        if (ctrl.signal.aborted) throw e;
        return "cut";
      });
    }
    function attempt() {
      var actrl = new AbortController();
      if (ctrl.signal.aborted) actrl.abort(); else ctrl.signal.addEventListener("abort", function () { actrl.abort(); });
      var req = st.resuming
        ? api("/ai/resume/" + encodeURIComponent(st.rid) + "?from=" + st.events, undefined, { signal: actrl.signal, retry: false, timeout: 0 })
        : api(CHAT_URL, body, { signal: actrl.signal, idem: false, retry: false, timeout: 0, headers: { "X-Gink-Turn": st.rid } });
      return req.then(function (r) {
        if (r.status === 404 && st.resuming) return gone();
        if (!r.ok) {
          if (retryStatus(r)) return "cut";
          return errorText(r).then(function (t) { st.err = t; return "error"; });
        }
        return read(r, actrl);
      }, function (e) {
        if (ctrl.signal.aborted || (e && e.message === "signed out")) throw e;
        return "cut";
      }).then(function (how) {
        if (how !== "cut") return how;
        st.drops++;
        if (Date.now() - st.started > 30 * 60000) return "lost";
        st.resuming = st.events > 0;
        netTrouble();
        if (!st.text) setSpinLabel(aid, navigator.onLine === false ? "Waiting for the connection — Gink will send it when you’re back online…"
                                                                  : "Reconnecting…");
        return netWait(ctrl.signal).then(function () { return netSleep(netBackoff(Math.min(st.drops, 4)) / 2, ctrl.signal); }).then(attempt);
      });
    }
    function gone() {                                          // the server no longer has it: the rest, from what's here
      st.resuming = false; st.events = 0;
      st.rid = uid().replace(/-/g, ""); body.gink_resume = st.rid;
      if (st.text) body.gink_resume_from = st.text;
      remember(true);
      return attempt();
    }
    function end() { if (W.live === st) W.live = null; if (keep) inflight(s.id, null); }
    return attempt().then(function (how) {
      end();
      if (how === "error") { setPlainText(aid, st.err); return null; }
      if (how === "lost") {
        if (st.text) return st.text + "\n\n*The connection didn’t come back in time. Ask again to get the rest.*";
        setPlainText(aid, "Can't reach the Gink server. Check your connection and try again.");
        return null;
      }
      return st.text;
    }, function (e) {
      end();
      if (e && e.name === "AbortError") { stopOnServer(st.rid); return (st.text ? st.text + "\n\n" : "") + "*Stopped.*"; }
      if (e && e.message === "signed out") return null;
      setPlainText(aid, "Can't reach the Gink server. Check your connection and try again.");
      return null;
    });
  }
  // An answer that was still coming when the page was closed or reloaded: picked up when its chat opens -- the server
  // may have finished it (it's shown whole), or the message may never have left (it's sent now).
  function pickUpInflight(id) {
    var it = (load("gink_inflight", {}))[id], s = W.sessions[id];
    if (!it || !s || W.busy) return;
    var msgs = s.messages || [], lastMsg = msgs[msgs.length - 1];
    if (Date.now() - it.at > 20 * 60000 || !lastMsg || lastMsg.role !== "user") { inflight(id, null); return; }
    if (it.files) {
      inflight(id, null);
      setStatus("Your last message had files: send it again to get its answer."); setTimeout(function () { setStatus(""); }, 6000);
      return;
    }
    var aid = "a" + uid().slice(0, 12), ctrl = new AbortController();
    addAssistantMessage(aid, "Picking up where Gink left off…");
    W.busy = ctrl; setComposerBusy(true);
    chatFiles(s.id).then(function (files) { return chatAsk(s, aid, { rid: it.rid }, ctrl, files); }).then(function (reply) {
      if (reply) { s.messages.push({ role: "assistant", content: reply, ts: stamp() }); touch(s.id); }
      W.busy = null; setComposerBusy(false); refreshSidebar(); sync();
    }, function () { W.busy = null; setComposerBusy(false); });
  }
  function finish(aid, text) {
    if (!text) { setPlainText(aid, "No answer came back. Please try again."); return ""; }
    return api("/render", { markdown: text }).then(function (r) { return r.json(); }).then(function (j) {
      remember(text, j.html);
      finalizeMessage(aid, j.html);
      if (W.voiceReply) voiceNoteFor(aid, text, true);              // a voice message gets a voice note back (0.1.172)
      else if (W.prefs.read_aloud) readAloud(text);
      W.voiceReply = false;
      return text;
    }).catch(function () { setPlainText(aid, text); return text; });
  }
  // ---- websites: "make me a website for..." / "change my website: ..."
  var SITE_RE = /\b(make|build|create|design|generate|cr\u00e9e|fais)\b[^.?!]{0,50}\b(website|web site|site web|site internet|landing page|web ?page)\b/i;
  var SITE_EDIT_RE = /\b(change|edit|update|modify|modifie|change)\b[^.?!]{0,20}\b(my|the|mon|le) (website|site)\b/i;
  function siteLink(j, intro) {
    var url = String(j.url || ""), safe = /^https?:\/\//.test(url) ? url : "#";
    var a = document.createElement("a"); a.href = safe; a.target = "_blank"; a.rel = "noopener"; a.textContent = j.title || "your website";
    return "<p>" + intro + " " + a.outerHTML + "</p><p class=\"muted\">" + escHtml(url) +
           "</p><p>Ask me to change anything on it \u2014 for example \u201cmake the header green\u201d.</p>";
  }
  function escHtml(t) { var d = document.createElement("div"); d.textContent = t; return d.innerHTML; }
  // A follow-up right after Gink built or changed a website in this chat ("good, add more to it",
  // "make it blue") changes THAT website -- it used to go to the plain chat, which said it couldn't.
  var SITE_HINT_RE = /\b(add|change|make|remove|delete|put|include|update|edit|replace|use|set|move|insert|more|less|bigger|smaller|darker|lighter|colou?rs?|section|pages?|buttons?|images?|photos?|pictures?|logo|fonts?|text|title|header|footer|menu|gallery|contact|prices?|it)\b/i;
  var NOT_EDIT_RE = /^\s*(what|why|how|who|when|where|which|is|are|do|does|can you explain|explain|thanks?|thank you|merci|ok(ay)?|great|nice|cool|perfect)\b|\?\s*$/i;
  function siteFollowUp(s, text) {
    var last = null;
    (s.messages || []).forEach(function (m) { if (m.role === "assistant") last = m; });
    var afterSite = last && /^(Your website is live:|Updated your website:)/.test(String(last.content || ""));
    return !!afterSite && SITE_HINT_RE.test(text) && !NOT_EDIT_RE.test(text);
  }
  function makeSite(text, aid, editing, siteId, session) {
    W.busy = { abort: function () {} };
    setSpinLabel(aid, editing ? "Updating your website\u2026" : "Building your website\u2026 (about a minute)");
    var go = editing
      ? (siteId ? Promise.resolve(siteId) : api("/sites").then(function (r) { return r.json(); }).then(function (j) {
          if (!j.sites || !j.sites.length) throw new Error("You don\u2019t have a website yet \u2014 ask me to make one.");
          return j.sites[0].id;
        })).then(function (id) { return api("/sites/" + encodeURIComponent(id) + "/edit", { instruction: text }, { patient: true, timeout: 300000 }); })
      : api("/sites", { prompt: text }, { patient: true, timeout: 300000 });
    return go.then(function (r) {
      if (!r.ok) return errorText(r).then(function (t) { setPlainText(aid, t); return ""; });
      return r.json().then(function (j) {
        if (session && j.id) { session.site = j.id; touch(session.id); }         // the website of this chat
        finalizeMessage(aid, siteLink(j, editing ? "Updated:" : "Your website is live:"));
        return (editing ? "Updated your website: " : "Your website is live: ") + j.title + " " + j.url;
      });
    }).catch(function (e) { setPlainText(aid, (e && e.message && e.message !== "signed out") ? e.message : "Can't reach the Gink server."); return ""; });
  }

  // An image request with one photo attached starts from that photo (like Media Studio's "Use a photo")
  function photoOf(atts) {
    if (!atts || atts.length !== 1) return "";
    var a = atts[0], url = String(a.data_url || a.dataUrl || a.url || "");
    var m = /^data:image\/(jpeg|png|webp);base64,(.+)$/.exec(url);
    return m ? m[2] : "";
  }
  function makeImage(prompt, aid, photo) {
    W.busy = { abort: function () {} };
    setSpinLabel(aid, photo ? "Creating your image from the photo\u2026" : "Creating your image\u2026");
    var body = { prompt: prompt, aspect_ratio: photo ? "3:4" : "1:1" };
    if (photo) body.photo_b64 = photo;
    return api("/media/image", body, { patient: true, timeout: 300000 }).then(function (r) {
      if (!r.ok) return errorText(r).then(function (t) { setPlainText(aid, t); return ""; });
      return r.json().then(function (j) {
        var src = "data:" + (j.mime_type || "image/png") + ";base64," + j.image_b64;
        finalizeMessage(aid, '<p>Here\u2019s your image.</p><p><img alt="" style="max-width:100%;border-radius:14px" src="' + src + '"></p>');
        return "Here\u2019s your image (made on the web).";
      });
    }).catch(function () { setPlainText(aid, "Can't reach the Gink server."); return ""; });
  }

  // ---------------------------------------------------------------- voice in the browser
  var audio = null;
  function plainForSpeech(text) {             // code is never read aloud, nor ** or ``` (chat_extras plainText, 0.1.166)
    var t = window.plainText ? plainText(text, "(code shown on screen).")
                             : String(text).replace(/```[\s\S]*?(```|$)/g, " ").replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1");
    return t.replace(/https?:\/\/\S+/g, "").replace(/[*_#>`|~]{2,}/g, "").replace(/\s+/g, " ").trim().slice(0, 1400);
  }
  function speakThen(text, done, persona) {
    done = done || function () {};
    if (audio) { audio.pause(); audio = null; }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    var plain = plainForSpeech(text), finished = false;
    function end() { if (!finished) { finished = true; setSpeaking(false); done(); } }
    api("/voice/speak", { text: plain, persona: persona || W.prefs.voice || "Female (Jenny)" }).then(function (r) {
      if (!r.ok) throw new Error("voice");
      return r.json();
    }).then(function (j) {
      audio = new Audio("data:" + (j.mime_type || "audio/wav") + ";base64," + j.audio_b64);
      setSpeaking(true); audio.onended = end; audio.onerror = end; return audio.play();
    }).catch(function () {
      if ("speechSynthesis" in window) {                        // the browser's own voice instead
        var u = new SpeechSynthesisUtterance(plain); u.onend = end; u.onerror = end;
        setSpeaking(true); speechSynthesis.speak(u);
      } else end();
    });
  }
  function readAloud(text) { speakThen(text); }
  // ---- voice notes (0.1.172): a reply spoken in Gink's natural voice, as a player in the chat (play, waveform, speed,
  // download) -- for a voice message by itself, and for any reply from its "Voice note" button
  function voiceNoteFor(aid, text, autoplay) {
    var plain = plainForSpeech(text);
    if (!plain) return Promise.resolve();
    if (plain.length > 1500) plain = (plain.slice(0, 1500).match(/^[\s\S]*[.!?\u3002](?=\s|$)/) || [plain.slice(0, 1500)])[0];
    if (window.voiceNoteBusy) voiceNoteBusy(aid, true);
    return api("/voice/speak", { text: plain, persona: W.prefs.voice || "Female (Jenny)" }).then(function (r) {
      if (!r.ok) return errorText(r).then(function (t) { throw new Error(t); });
      return r.json();
    }).then(function (j) {
      if (window.voiceNoteBusy) voiceNoteBusy(aid, false);
      if (window.addVoiceNote) addVoiceNote(aid, "data:" + (j.mime_type || "audio/wav") + ";base64," + j.audio_b64,
                                            { autoplay: !!autoplay, name: "Gink voice note.wav" });
    }).catch(function (e) {
      if (window.voiceNoteBusy) voiceNoteBusy(aid, false, autoplay ? "" : ((e && e.message !== "signed out" && e.message) || "The voice isn\u2019t available right now."));
      if (autoplay) readAloud(text);                    // still heard: the browser's own voice
    });
  }
  // ---- Live News that shows what it says (0.1.166; services/news_stories.py): Gink reads today's stories one by
  // one and the player shows THAT story's video as it's read -- the article's own, or the same story on YouTube;
  // else its picture -- never a random channel. Same words as the apps (services/news.py NEWS_ASK).
  var NEWS_ASK = new RegExp("^(?:hey gink[, ]*)?(?:(?:what'?s|whats|what is|what are|tell me|give me|show me|read me|play|get me|catch me up on)\\s+)?" +
    "(?:the\\s+)?(?:(?:latest|today'?s|todays|world|top|breaking|live|morning|evening|main)\\s+)*(?:news|headlines|stories)" +
    "(?:\\s+(?:today|now|please|for today|this morning|tonight|from around the world|around the world))*$" +
    "|^(?:hey gink[, ]*)?what'?s\\s+(?:going on|happening)(?:\\s+in\\s+the\\s+world)?(?:\\s+today)?$", "i");
  function asksForNews(text) { return NEWS_ASK.test(String(text || "").trim().replace(/\u2019/g, "'").replace(/[\s.!?]+$/, "")); }
  W.news = { on: false, frame: null };
  function newsPanel(url) {
    var old = document.getElementById("gink-news"); if (old) old.remove();
    if (!document.getElementById("gink-news-css")) {
      var st = document.createElement("style"); st.id = "gink-news-css";
      st.textContent = "#gink-news{position:fixed;z-index:60;right:16px;bottom:96px;width:min(520px,calc(100vw - 32px));" +
        "height:min(560px,calc(100vh - 140px));border-radius:16px;overflow:hidden;background:#0f1210;" +
        "box-shadow:0 18px 50px rgba(0,0,0,.35)}#gink-news iframe{width:100%;height:100%;border:0}" +
        "#gink-news button{position:absolute;top:8px;right:8px;z-index:2;width:32px;height:32px;border:0;border-radius:50%;" +
        "background:rgba(0,0,0,.6);color:#fff;font-size:18px;cursor:pointer}#gink-news button:focus-visible{outline:2px solid #8fd14a}" +
        "@media (max-width:640px){#gink-news{right:0;bottom:0;width:100vw;height:100%;border-radius:0}}";
      document.head.appendChild(st);
    }
    var box = document.createElement("div"); box.id = "gink-news"; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Gink News");
    var f = document.createElement("iframe"); f.src = url; f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    f.title = "Gink News";
    var x = document.createElement("button"); x.type = "button"; x.setAttribute("aria-label", "Close the news"); x.textContent = "\u00d7";
    x.addEventListener("click", function () { W.news.on = false; stopSpeaking(); box.remove(); });
    box.appendChild(f); box.appendChild(x); document.body.appendChild(box);
    W.news.frame = f;
    return f;
  }
  function readNews(aid) {
    W.busy = { abort: function () { W.news.on = false; stopSpeaking(); } };
    setSpinLabel(aid, "Getting today\u2019s stories\u2026");
    return api("/news/stories", {}, { patient: true }).then(function (r) {
      if (!r.ok) return errorText(r).then(function (t) { setPlainText(aid, t); return ""; });
      return r.json().then(function (j) {
        var stories = j.stories || [], md = String(j.markdown || "");
        if (!stories.length || !j.player) { setPlainText(aid, "No stories came back just now. Please try again."); return ""; }
        return api("/render", { markdown: md }).then(function (x) { return x.json(); }).then(function (h) {
          finalizeMessage(aid, h.html);
        }).catch(function () { setPlainText(aid, md); }).then(function () {
          var frame = newsPanel(j.player), i = 0;
          W.news.on = true;
          function next() {
            if (!W.news.on || i >= stories.length || !document.getElementById("gink-news")) { W.news.on = false; return; }
            try { frame.contentWindow.postMessage({ gink: "news", show: i }, location.origin); } catch (e) {}
            var said = stories[i].spoken || stories[i].title; i += 1;
            speakThen(said, next);
          }
          frame.addEventListener("load", function () { setTimeout(next, 300); }, { once: true });
          return md;
        });
      });
    }).catch(function (e) { if (!(e && e.message === "signed out")) setPlainText(aid, "Can\u2019t reach the Gink server. Check your connection and try again."); return ""; });
  }
  function stopSpeaking() {
    if (W.news) W.news.on = false;                 // the news reading stops too (its next story isn't read)
    if (audio) { audio.pause(); audio = null; }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    setSpeaking(false);
  }
  var Rec = window.SpeechRecognition || window.webkitSpeechRecognition, rec = null;
  function dictate() {
    if (!Rec) { setStatus("Dictation needs Chrome, Edge or Safari."); setTimeout(function () { setStatus(""); }, 3000); return; }
    if (rec) { rec.stop(); return; }
    rec = new Rec(); rec.lang = navigator.language || "en-US"; rec.interimResults = false;
    setDictating(true);
    rec.onresult = function (e) {
      var said = e.results[0][0].transcript, box = document.getElementById("cin");
      setComposerText(((box && box.value) ? box.value + " " : "") + said);
    };
    rec.onend = function () { rec = null; setDictating(false); };
    rec.onerror = function () { rec = null; setDictating(false); };
    rec.start();
  }
  // ---- "Hey Gink" in the browser: the browser's speech recognition listens while this tab is visible
  // (Chrome sends what it hears to Google, Safari to Apple: Settings says so). On "Hey Gink", voice mode opens.
  var WK = { rec: null, status: "", blocked: false };
  var WAKE_RE = /\b(hey|hi|ok|okay)[ ,]+(gink|ginks|king|kink|jink|jinks|jinx|jing|ginkgo|ging)\b/i;
  var WAKE_SHORT_RE = /^\s*(gink|ginks|jink|jinks|jinx|ginkgo)\b/i;          // just "Gink" (Settings > Voice)
  function wakeHeard(t) { return WAKE_RE.test(t) || (W.prefs.wake_short !== false && WAKE_SHORT_RE.test(t)); }
  function wakeStatus(text) { if (WK.status !== text) { WK.status = text; pushSettings(); } }
  function wakeWanted() { return !!(W.prefs.wake_enabled && Rec && W.token && !V.on && !WK.blocked && !W.voiceOff && document.visibilityState === "visible"); }
  function wakeStart() {
    if (WK.rec) return;
    if (!wakeWanted()) {
      if (!W.prefs.wake_enabled) wakeStatus("Off");
      else if (!Rec) wakeStatus("Not available in this browser (try Chrome, Edge or Safari)");
      else if (!WK.blocked && !V.on) wakeStatus("Paused while this tab is in the background");
      return;
    }
    var r = new Rec(); r.lang = navigator.language || "en-US"; r.continuous = true; r.interimResults = true;
    r.onresult = function (e) {
      for (var i = e.resultIndex; i < e.results.length; i++) {
        if (wakeHeard(e.results[i][0].transcript)) {
          wakeStop();
          if (typeof wakeGlow === "function") wakeGlow("listening");      // the same glow as the apps
          if (typeof startVoice === "function") startVoice();
          return;
        }
      }
    };
    r.onerror = function (e) {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        WK.blocked = true; wakeStatus("Microphone blocked: allow the microphone for this site in your browser, then switch this on again");
      }
    };
    r.onend = function () { WK.rec = null; setTimeout(wakeStart, 400); };     // browsers stop after a while: carry on
    try { r.start(); WK.rec = r; wakeStatus("Listening for \u201cHey Gink\u201d in this browser tab"); }
    catch (err) { wakeStatus("Couldn\u2019t start listening (" + (err && err.message || err) + ")"); }
  }
  function wakeStop() { var r = WK.rec; WK.rec = null; if (r) { r.onend = null; try { r.abort(); } catch (e) {} } }
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") wakeStart(); else wakeStop(); });

  // ---- voice conversations in the browser: listen -> think -> speak -> listen again
  var V = { on: false, muted: false, rec: null, heard: "" };
  function voiceList() { return window.GINK_VOICES || []; }
  function vListen() {
    if (!V.on || V.muted || W.busy) return;
    if (!Rec) { voiceUiState("error", "Voice conversations need Chrome, Edge or Safari."); return; }
    V.heard = "";
    var r = new Rec(); V.rec = r; r.lang = navigator.language || "en-US"; r.interimResults = true; r.continuous = false;
    r.onresult = function (e) {
      var t = "";
      for (var i = 0; i < e.results.length; i++) t += e.results[i][0].transcript;
      voiceUiCaption(t, "");
      if (e.results[e.results.length - 1].isFinal) V.heard = t.trim();
    };
    r.onerror = function (e) {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        V.on = false; voiceUiState("error", "Allow microphone access for this page, then try again.");
      }
    };
    r.onend = function () {
      V.rec = null;
      if (!V.on || V.muted) return;
      if (V.heard) vRespond(V.heard); else setTimeout(vListen, 250);            // silence: keep listening
    };
    try { r.start(); voiceUiState("listening"); } catch (e) { setTimeout(vListen, 500); }
  }
  function vRespond(text) {
    voiceUiState("thinking");
    send(text, { voice: true }).then(function (reply) {
      if (!V.on) return;
      if (!reply) { voiceUiState("error", "Something went wrong. Say that again?"); setTimeout(vListen, 1500); return; }
      voiceUiCaption(null, plainForSpeech(reply)); voiceUiState("speaking");
      speakThen(reply, function () { if (V.on && !V.muted) vListen(); else if (V.on) voiceUiState("muted"); });
    });
  }
  function vStop() {
    V.on = false;
    if (V.rec) { try { V.rec.abort(); } catch (e) {} V.rec = null; }
    stopSpeaking();
  }

  // ---------------------------------------------------------------- sync with the desktop app
  // ---- memories (synced from the apps: "remember that ...")
  W.memories = load("gink_memories", null);
  // ---- the profile (name, what Gink calls you, work, photo): the same one as in the apps, synced both ways
  W.profile = load("gink_profile", null) || { updated: 0, payload: {}, dirty: false };
  var PROFILE_KEYS = ["full_name", "nickname", "work"];
  function applyProfile() {
    var p = W.profile.payload || {};
    PROFILE_KEYS.forEach(function (k) { if (typeof p[k] === "string") W.prefs[k] = p[k]; });
    var shown = p.full_name || p.nickname || W.name || W.email || "Gink user";
    setUser(shown, p.photo || "", (p.nickname || shown).split(/[\s@]/)[0]);
  }
  function takeProfile(docs) {
    (docs || []).forEach(function (d) {
      if (d.id !== "me" || d.deleted || !(d.updated > W.profile.updated)) return;      // newest copy wins
      W.profile = { updated: d.updated, payload: d.payload || {}, dirty: false };
      save("gink_profile", W.profile); applyProfile(); pushSettings();
    });
  }
  function profileEdit(key, value) {
    W.profile.payload = Object.assign({}, W.profile.payload, (function (o) { o[key] = String(value || "").replace(/\s+/g, " ").trim().slice(0, 120); return o; })({}));
    W.profile.updated = Date.now() / 1000; W.profile.dirty = true;
    save("gink_profile", W.profile); applyProfile();
    if (typeof sync === "function") sync();                       // send it to the other devices now
  }
  function seedProfile() {                       // services/profile.py seed_from_signin: only EMPTY fields, never a chosen name
    var full = String(W.name || "").replace(/\s+/g, " ").trim().slice(0, 120), p = W.profile.payload || {};
    if (!full || /@/.test(full) || (p.full_name && p.nickname)) return;
    W.profile.payload = Object.assign({}, p, { full_name: p.full_name || full, nickname: p.nickname || full.split(" ")[0] });
    W.profile.updated = W.profile.updated ? now() : 1;        // never edited here: older than a profile from another device
    W.profile.dirty = true; save("gink_profile", W.profile);
  }
  function profileNote() {
    var p = W.profile.payload || {}, bits = [];
    if (p.nickname || p.full_name) bits.push("Call the person " + (p.nickname || p.full_name) + ".");
    if (p.work) bits.push("Their work: " + p.work + " (pick examples that fit).");
    return bits.length ? "\n\n" + bits.join(" ") : "";
  }
  function takeMemories(docs) {
    var m = W.memories || {};
    (docs || []).forEach(function (d) { if (d.deleted) delete m[d.id]; else m[d.id] = { text: (d.payload || {}).text || "", created: (d.payload || {}).created || 0 }; });
    W.memories = m; save("gink_memories", m);
  }
  // ---- the tasks, reminders and events their devices sync (0.1.171: + > Tasks & reminders, the briefing's plans)
  W.items = load("gink_items", null);
  var ITEMS_FIRST = W.items === null;
  if (!W.items) W.items = {};
  W.idirty = load("gink_idirty", {});
  if ((W.memories === null || ITEMS_FIRST) && W.token) {  // first time: every memory and task, once (later: only changes)
    api("/sync", { since: 0, push: {} }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j) return;
        takeMemories((j.changes || {}).memories); takeProfile((j.changes || {}).profile); takeItems((j.changes || {}).items);
        if (ITEMS_FIRST) { ITEMS_FIRST = false; persistItems(); }
      }).catch(function () {});
  }
  var MEM_STOP = ("a an and are as at be but by can could did do does for from had has have how i if in into is it its me my no not of on or " +
    "our so than that the their them then there these they this to was we were what when where which who why will with would you your yes " +
    "please tell about just like some any also very really want need know").split(" ");
  function memWords(t) { return (String(t || "").toLowerCase().match(/[\p{L}\p{N}_']+/gu) || []).filter(function (w) { return w.length >= 3 && MEM_STOP.indexOf(w) < 0; }); }
  function recallMemories(text) {                           // shared meaningful words, best first, at most 3
    var q = memWords(text), out = [];
    if (!q.length || !W.memories) return [];
    Object.keys(W.memories).forEach(function (id) {
      var m = W.memories[id], mine = memWords(m.text), score = 0, seen = {};
      mine.forEach(function (w) { if (!seen[w] && q.indexOf(w) >= 0) { seen[w] = 1; score += 1 + w.length / 10; } });
      if (score) out.push({ score: score, created: m.created, text: m.text });
    });
    out.sort(function (a, b) { return (b.score - a.score) || (b.created - a.created); });
    return out.slice(0, 3);
  }
  function memoryNote() {
    if (W.prefs.use_memory === false || !W.memories) return "";
    var all = Object.keys(W.memories).map(function (k) { return W.memories[k]; }).sort(function (a, b) { return a.created - b.created; }).slice(-40);
    return all.length ? "\n\nThings the user asked you to remember about them (use them when relevant, don't recite them unprompted):\n" +
                        all.map(function (m) { return "- " + m.text; }).join("\n") : "";
  }
  function sync() {
    if (!W.token) return;
    if (W.syncing) { W.syncAgain = true; return; }    // a change made while a sync is on its way: right after it, not in a minute
    W.syncing = true;
    var push = Object.keys(W.dirty).map(function (id) {
      var s = W.sessions[id]; if (!s) return null;
      return { id: s.id, updated: s.updated, deleted: !!s.deleted,
               payload: { messages: s.deleted ? [] : s.messages, title: s.title || "", pinned: !!s.pinned, archived: !!s.archived,
                          memory: s.deleted ? undefined : s.memory, project: s.deleted ? "" : (s.project || "") } };
    }).filter(Boolean);
    var pushP = Object.keys(W.pdirty).map(function (id) {
      var d = W.projects[id]; if (!d) return null;
      return { id: id, updated: d.updated, deleted: !!d.deleted, payload: d.deleted ? {} : d.payload };
    }).filter(Boolean);
    var pushProfile = W.profile.dirty ? [{ id: "me", updated: W.profile.updated, deleted: false, payload: W.profile.payload }] : [];
    var pushI = Object.keys(W.idirty).map(function (id) {                     // tasks, reminders, events (0.1.171)
      var d = W.items[id]; if (!d) return null;
      return { id: id, updated: d.updated, deleted: !!d.deleted, payload: d.deleted ? {} : d.payload };
    }).filter(Boolean);
    api("/sync", { since: W.since, push: { chats: push, profile: pushProfile, projects: pushP, items: pushI } }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j) return;
      push.forEach(function (d) { delete W.dirty[d.id]; });
      pushI.forEach(function (d) { if (W.items[d.id] && W.items[d.id].updated === d.updated) delete W.idirty[d.id]; });
      persistItems();
      takeItems((j.changes || {}).items);
      pushP.forEach(function (d) { if (W.projects[d.id] && W.projects[d.id].updated === d.updated) delete W.pdirty[d.id]; });
      ((j.changes || {}).projects || []).forEach(function (d) {               // newest copy wins, like chats
        var mine = W.projects[d.id]; if (mine && mine.updated >= d.updated) return;
        W.projects[d.id] = { id: d.id, updated: d.updated, deleted: !!d.deleted,
                             payload: d.deleted || !window.GinkProjects ? {} : GinkProjects.clean(d.payload || {}) };
      });
      persistProjects();
      if (pushProfile.length && W.profile.updated === pushProfile[0].updated) { W.profile.dirty = false; save("gink_profile", W.profile); }
      takeProfile((j.changes || {}).profile);
      var changedCurrent = false;
      takeMemories((j.changes || {}).memories);
      var news = [];
      ((j.changes || {}).chats || []).forEach(function (d) {
        var mine = W.sessions[d.id];
        if (mine && mine.updated >= d.updated) return;                          // newest copy wins
        var p = d.payload || {};
        var pm = p.messages || [];                                              // a scheduled task's new result (0.1.161)
        if (/^task-/.test(d.id) && !d.deleted && W.since && pm.length > Math.max((mine && mine.messages || []).length, 1) &&
            (pm[pm.length - 1] || {}).role === "assistant") news.push({ id: d.id, title: p.title || "Scheduled task", text: pm[pm.length - 1].content || "" });
        W.sessions[d.id] = { id: d.id, updated: d.updated, deleted: !!d.deleted, messages: p.messages || [],
                             title: p.title || "", pinned: !!p.pinned, archived: !!p.archived,
                             memory: !d.deleted && p.memory && typeof p.memory === "object" ? p.memory : undefined,
                             // its project: as the newer copy says (a copy from an older Gink doesn't say: it stays)
                             project: d.deleted ? "" : typeof p.project === "string" ? p.project : ((mine && mine.project) || "") };
        if (d.deleted) chatFilesForget(d.id);                                   // deleted elsewhere: its files go here too
        if (d.id === W.current) changedCurrent = true;
      });
      W.since = j.now || W.since; LS.setItem("gink_since", String(W.since)); persist();
      W.syncNote = "Synced at " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });   // Settings > Sync
      refreshSidebar();
      if (W.current && W.sessions[W.current] && window.setChatProject) setChatProject(projectChatInfo(W.sessions[W.current].project));
      if (changedCurrent && !W.busy) openSession(W.current);
      news.forEach(taskNews);
      if (W.openAfterSync) {                                                   // "Open its chat": here now
        var want = W.openAfterSync; W.openAfterSync = "";
        if (W.sessions[want] && !W.sessions[want].deleted) openSession(want);
        else ginkNotify({ id: "task-action", icon: "\u23f0", title: "Scheduled task", body: "Its chat isn\u2019t here yet \u2014 try again in a moment.", timeout: 4000, system: false });
      }
      if (news.length) loadTasks();
      W.syncFails = 0;
    }).catch(function () {
      W.syncNote = "Offline \u2014 will sync later";
      // again soon (5 s, 10 s, 20 s... a minute at most), and at once when the connection is back (0.1.173)
      clearTimeout(W.syncRetry); W.syncRetry = setTimeout(sync, Math.min(60000, 5000 * Math.pow(2, W.syncFails || 0)));
      W.syncFails = (W.syncFails || 0) + 1;
    }).then(function () {
      W.syncing = false;
      if (W.syncAgain) { W.syncAgain = false; setTimeout(sync, 250); }
    });
  }

  // A scheduled task's new result: a notification in the page -- and the browser's own when Gink isn't in front
  // (ginkSystemNotify, below)
  function taskNews(n) {
    if (W.prefs.notify_tasks === false) return;                             // Settings > Notifications (0.1.167)
    if (n.id === W.current && !document.hidden) return;                     // on screen already
    var raw = String(n.text || "").replace(/^\*\*\u23f0[^\n]*\n+/, "");
    var body = (window.plainText ? plainText(raw, "") : raw.replace(/[*#>`_]+/g, " ")).replace(/\s+/g, " ").trim();
    body = body.length > 140 ? body.slice(0, 140) + "\u2026" : body;
    ginkNotify({ id: "task-" + n.id, icon: "\u23f0", title: n.title, body: body || "A new result is ready.", timeout: 12000, open: n.id,
                 actions: [{ label: "Open", emit: "select_session", value: n.id, primary: true }] });
  }
  // Every notification card also shows on the device when this tab isn't in front (0.1.162): the browser's own
  // notification (Notification Center on a Mac), if it's allowed and Settings > Notifications says so. The page's
  // ginkNotify calls this; system: false cards (quick confirmations) don't.
  window.ginkSystemNotify = function (o) {          // -> true when the browser took it (force: Settings' test, Gink in front)
    try {
      if ((!document.hidden || W.prefs.notify_system === false) && !o.force) return false;
      if (!window.Notification || Notification.permission !== "granted") return false;
      var note = new Notification(o.title || "Gink", { body: o.body || "", tag: "gink-" + (o.id || o.title || "") });
      note.onclick = function () { window.focus(); if (o.open) openSession(o.open); if (note.close) note.close(); };
      return true;
    } catch (e) { return false; }
  };

  // ---------------------------------------------------------------- settings (web subset)
  function pushSettings(lists, extra) {
    var shown = false;                             // "Browser notifications": on when wanted AND the browser allows them
    try { shown = W.prefs.notify_system !== false && !!window.Notification && Notification.permission === "granted"; } catch (e) {}
    var mems = Object.keys(W.memories || {}).map(function (id) { return { uid: id, text: W.memories[id].text, created: W.memories[id].created || 0 }; });
    var chats = Object.keys(W.sessions).filter(function (k) { var c = W.sessions[k]; return !c.deleted && !c.temporary && (c.messages || []).length; }).length;
    var tz = ""; try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) {}
    var area = W.prefs.use_location === false ? "Off \u2014 Gink won\u2019t use your location"
             : myCity() || ("Not set \u2014 Gink goes by your time zone" + (tz ? " (" + tz.replace(/_/g, " ") + ")" : ""));
    setSettingsState({ values: Object.assign({}, W.prefs, { model: W.model, notify_system: shown, city: W.prefs.briefing_city || "" }),
                       info: Object.assign({ name: W.name, email: W.email, version: window.GINK_VERSION || "web", plan: W.plan || "free", voices: [], models: W.models, web: true,
                                             server: location.origin, chat_count: chats, sync_status: W.syncNote || (W.since ? "Synced" : "Waiting to sync\u2026"),
                                             care: !!W.care, teen: !!W.teen, photo: (W.profile.payload || {}).photo || "", location_text: area,
                                             wake_supported: !!(window.SpeechRecognition || window.webkitSpeechRecognition), wake_web: true,
                                             wake_status: (typeof WK !== "undefined" && WK && WK.status) || "Off" }, W.info || {}, extra || {}),
                       lists: Object.assign({ prompts: myPrompts(), memories: mems }, lists || {}) });
  }
  function applyPagePrefs() { if (window.setPagePrefs) setPagePrefs(W.prefs); }   // text size, width, Run... (0.1.167)
  // Settings > Usage: the last 30 days; Settings > Help: Gink's status; Settings > Storage: this browser; Account: since when
  function loadUsage() {
    pushSettings({}, W.info);
    Promise.all([api("/ai/usage").then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }),
                 api("/ai/usage/history?days=30").then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })])
      .then(function (res) {
        var extra = {};
        if (res[0]) { extra.usage = res[0]; var left = Math.max(0, Math.round(res[0].resets_at - Date.now() / 1000));
                      extra.usage.resets_text = "in " + Math.floor(left / 3600) + " h " + Math.floor(left % 3600 / 60) + " min"; W.plan = res[0].plan; }
        else extra.usage_error = "Usage isn\u2019t available right now.";
        if (res[1]) extra.usage_days = res[1].days || []; else extra.usage_days_error = "The last 30 days aren\u2019t available right now.";
        pushSettings({}, Object.assign({}, W.info, extra));
      });
  }
  function loadHelp() {
    fetch("/status").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      pushSettings({}, Object.assign({}, W.info, { status_text: j ? (j.message || "Everything is working.") : "Couldn\u2019t check right now." }));
    }).catch(function () { pushSettings({}, Object.assign({}, W.info, { status_text: "Couldn\u2019t check right now (offline?)." })); });
  }
  function loadStorage() {
    var human = function (n) { var u = ["B", "KB", "MB", "GB"], i = 0; while (n >= 1024 && i < 3) { n /= 1024; i++; } return (i ? n.toFixed(1) : String(n)) + " " + u[i]; };
    pushSettings({}, W.info);
    try {
      navigator.storage.estimate().then(function (e) {
        pushSettings({}, Object.assign({}, W.info, { browser_storage: { used: human(e.usage || 0), quota: human(e.quota || 0),
                                                                      pct: e.quota ? Math.min(100, Math.round(1000 * (e.usage || 0) / e.quota) / 10) : 0 } }));
      });
    } catch (e) {}
  }
  function loadAccountInfo() {
    api("/account/info").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { if (j) { W.info.account = j; pushSettings({}, W.info); } }).catch(function () {});
  }
  // Settings > Privacy > "Delete chats automatically" (0.1.167): chats untouched for that long go, on every device
  // (deleted like one deleted by hand, so it syncs); pinned chats and the chat on screen stay
  function autoDelete() {
    var days = parseInt(W.prefs.auto_delete, 10); if (!days) return 0;
    var cutoff = now() - days * 86400, n = 0;
    Object.keys(W.sessions).forEach(function (k) {
      var c = W.sessions[k];
      if (c.deleted || c.temporary || c.pinned || k === W.current || (c.updated || 0) >= cutoff) return;
      c.deleted = true; c.messages = []; c.memory = undefined; touch(k); chatFilesForget(k); n++;
    });
    if (n) { refreshSidebar(); sync(); }
    return n;
  }
  // the newest chat still in Recents: Settings > General > "Open Gink with: My last chat"
  function latestChat() {
    var best = null;
    Object.keys(W.sessions).forEach(function (k) { var c = W.sessions[k];
      if (!c.deleted && !c.temporary && !c.archived && (c.messages || []).length && (!best || c.updated > best.updated)) best = c; });
    return best;
  }
  W.info = {};                                     // from /info: Gink's own policy pages, "Learn more" links
  function loadMemory() {                          // Settings > Memory: teens never keep sensitive topics
    pushSettings({}, W.info);
    api("/family").then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (j) { W.teen = !!j.teen; pushSettings({}, W.info); } }).catch(function () {});
  }
  // the prompt library ("/" menu), kept in this browser
  function myPrompts() { return load("gink_prompts", []); }
  function savePrompts(list, fromServer) {
    save("gink_prompts", list); setPrompts(list);
    if (!fromServer && W.token) putPrompts(list).catch(function () {});
  }
  function putPrompts(list) {
    return fetch("/account/prompts", { method: "PUT", body: JSON.stringify({ prompts: list }),
                                       headers: { "Content-Type": "application/json", Authorization: "Bearer " + W.token } });
  }
  function syncPrompts() {                               // signed in: the account holds the list
    if (!W.token) return;
    fetch("/account/prompts", { headers: { Authorization: "Bearer " + W.token } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(); }).then(function (j) {
        if (j.updated) savePrompts(j.prompts || [], true);
        else if (myPrompts().length) putPrompts(myPrompts()).catch(function () {});
      }).catch(function () {});
  }
  // signed-in devices (Settings > Account)
  function activeText(d) {
    if (d.current) return "This device";
    var ago = Date.now() / 1000 - (d.last_seen || 0);
    if (ago < 600) return "Active now";
    if (ago < 86400) return "Active today";
    var days = Math.floor(ago / 86400);
    return days === 1 ? "Last active yesterday" : "Last active " + days + " days ago";
  }
  W.twofa = {};                                    // setup in progress / codes shown once
  function loadDevices() {
    pushSettings({}, { twofa: W.twofa });
    var json = function (r) { return r.ok ? r.json() : Promise.reject(); };
    Promise.all([api("/account/sessions").then(json).catch(function () { return null; }),
                 api("/account/2fa").then(json).catch(function () { return {}; }),
                 api("/sites").then(json).catch(function () { return { sites: [] }; }),
                 api("/account/security-history").then(json).catch(function () { return { events: [] }; }),
                 api("/account/passkeys").then(json).catch(function () { return { passkeys: [] }; }),
                 api("/account/phone").then(json).catch(function () { return {}; })]).then(function (res) {
      var lists = { sessions: res[0] ? (res[0].sessions || []).map(function (d) { return Object.assign({}, d, { when: activeText(d) }); }) : [],
                    sites: (res[2].sites || []), security: (res[3].events || []), passkeys: (res[4].passkeys || []) };
      var extra = { twofa: Object.assign({}, res[1] || {}, W.twofa), phone: Object.assign({}, res[5] || {}, { pending: W.phonePending || "" }) };
      if (!res[0]) extra.sessions_error = "Your devices aren\u2019t available right now.";
      pushSettings(lists, extra);
    });
  }
  // Connected apps (Google Calendar, Gmail, Drive)
  function loadConnected() {
    pushSettings({}, {});
    api("/connected").then(function (r) { return r.ok ? r.json() : Promise.reject(); }).then(function (j) {
      pushSettings({ connected: j.services || [] }, { connected_configured: j.configured });
    }).catch(function () { pushSettings({ connected: [] }, { connected_error: "Connected apps aren\u2019t available right now." }); });
  }
  // Gink's status: the page's thin bar while something on Gink's side isn't working (checked every 5 minutes)
  function checkStatus() {
    fetch("/status").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (j && typeof statusBar === "function") statusBar(j.status, j.message);
    }).catch(function () {});
  }
  // The policies changed since this browser said OK: the page's notice, once per change
  function checkPolicies() {
    fetch("/info").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j) return;
      W.info = { policies: j.policies || [], memory_help_url: j.memory_help_url || "", location_help_url: j.location_help_url || "" };
      if (!j.policies_updated) return;
      var seen = ""; try { seen = LS.getItem("gink_policy_seen") || ""; } catch (e) {}
      if (j.policies_updated > seen && typeof policyNotice === "function") policyNotice(j.policies_updated, j.privacy_url, j.terms_url);
    }).catch(function () {});
  }
  // Settings > Scheduled tasks (0.1.161, server: /tasks: results in each task's own chat) and the scheduled agents
  // (/dev/schedules: files in a Genie project)
  function loadSchedules() {
    if (!W.token) return pushSettings({}, { tasks_error: "Sign in to Gink to schedule tasks." });
    var json = function (r) { return r.ok ? r.json() : Promise.reject(); };
    Promise.all([api("/tasks").then(json).catch(function () { return null; }),
                 api("/dev/schedules").then(json).catch(function () { return { data: [] }; })]).then(function (res) {
      if (!res[0]) return pushSettings({}, { tasks_error: "Scheduled tasks aren\u2019t available right now." });
      if (typeof setTasks === "function") setTasks(res[0].data || []);
      pushSettings({}, { tasks: res[0].data || [], tasks_limits: res[0].limits || {}, schedules: res[1].data || [] });
    });
  }
  function loadTasks() {                         // the chat's task cards: the tasks as they are now
    if (!W.token) { if (typeof setTasks === "function") setTasks([]); return Promise.resolve([]); }
    return api("/tasks").then(function (r) { return r.ok ? r.json() : Promise.reject(); })
      .then(function (j) { if (typeof setTasks === "function") setTasks(j.data || []); return j.data || []; })
      .catch(function () { return null; });
  }
  function taskCall(method, path, body) {
    return fetch(path, { method: method, headers: placeHeaders({ Authorization: "Bearer " + W.token, "Content-Type": "application/json" }),
                         body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "That didn\u2019t work. Please try again.");
        return j; }); });
  }
  function taskSoon() {                          // "Run now": its result in a minute or so -- look a few times
    [25000, 50000, 90000, 150000].forEach(function (ms) { setTimeout(sync, ms); });
  }
  function offerTaskNotifications() {            // once: the browser's own notification when a result arrives
    try {
      if (!window.Notification || Notification.permission !== "default" || LS.getItem("gink_task_notify_asked")) return;
      LS.setItem("gink_task_notify_asked", "1");
    } catch (e) { return; }
    ginkNotify({ id: "task-notify", icon: "\u23f0", title: "Get notified when results arrive?", timeout: 0,
                 body: "Your browser can tell you when a scheduled task has a new result, even when Gink is in another tab.",
                 actions: [{ label: "Turn on", primary: true, run: function () { try { Notification.requestPermission(); } catch (e) {} } },
                           { label: "Not now" }] });
  }
  function openTaskChat(chatId) {                // its chat is made by the server: sync, then open it
    if (W.sessions[chatId] && !W.sessions[chatId].deleted) return openSession(chatId);
    W.openAfterSync = chatId; sync();
  }
  function schCall(method, path, body, done) {
    return fetch(path, { method: method, headers: placeHeaders({ Authorization: "Bearer " + W.token, "Content-Type": "application/json" }),
                         body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.detail || "That didn\u2019t work. Please try again.");
        if (done) settingsToast(done); loadSchedules(); }); })
      .catch(function (err) { settingsToast(err.message); });
  }
  // A workspace in healthcare mode: the Live camera shows the patient-privacy reminder (the server's rules apply anyway)
  function careFrom(j) {
    var on = !!(j && j.org && j.org.healthcare && j.status === "active");
    W.care = on;
    if (typeof setCareMode === "function") setCareMode(on);
    if (typeof peopleSetOn === "function") peopleSetOn(!!W.prefs.people_on && !on);   // never in a healthcare workspace
  }
  function checkCare() {
    api("/org").then(function (r) { return r.ok ? r.json() : null; }).then(careFrom).catch(function () {});
  }
  // Settings > Workspace (server: /org)
  function loadOrg() {
    api("/org").then(function (r) { return r.ok ? r.json() : Promise.reject(); })
      .then(function (j) { careFrom(j); pushSettings({}, { org: j }); })
      .catch(function () { pushSettings({}, { org_error: "Workspaces aren\u2019t available right now." }); });
  }
  function orgCall(method, path, body, done) {
    return fetch(path, { method: method, headers: { Authorization: "Bearer " + W.token, "Content-Type": "application/json" },
                         body: JSON.stringify(body || {}) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.detail || "That didn\u2019t work. Please try again.");
        if (done) settingsToast(done); loadOrg(); }); })
      .catch(function (err) { settingsToast(err.message); });
  }
  // Settings > Parental controls (server: /family)
  function loadFamily() {
    pushSettings({}, {});
    api("/family").then(function (r) { return r.ok ? r.json() : Promise.reject(); }).then(function (j) {
      pushSettings({}, { family: j });
    }).catch(function () { pushSettings({}, { family_error: "Parental controls aren\u2019t available right now." }); });
  }
  function familyCall(path, body, done, method) {
    var req = method ? fetch(path, { method: method, headers: { Authorization: "Bearer " + W.token, "Content-Type": "application/json" },
                                     body: JSON.stringify(body) }) : api(path, body);
    return req.then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
      if (!r.ok) throw new Error(j.detail || "That didn\u2019t work. Please try again.");
      if (done) settingsToast(done); loadFamily(); }); })
      .catch(function (err) { settingsToast(err.message); });
  }
  function archivedList() {
    return Object.keys(W.sessions).map(function (k) { return W.sessions[k]; })
      .filter(function (s) { return s.archived && !s.deleted; }).map(function (s) { return { id: s.id, title: titleOf(s) }; });
  }
  function loadLockdown() {                              // Settings > Privacy (archived chats, shared links, Lockdown)
    pushSettings({ archived: archivedList() });
    api("/shared").then(function (r) { return r.ok ? r.json() : Promise.reject(); })
      .then(function (j) { pushSettings({ archived: archivedList(), shared: j.shared || [] }); }).catch(function () {});
    api("/account/lockdown").then(function (r) { return r.ok ? r.json() : Promise.reject(); })
      .then(function (j) { pushSettings({ archived: archivedList() }, { lockdown_on: !!j.on }); }).catch(function () {});
    api("/account/training").then(function (r) { return r.ok ? r.json() : Promise.reject(); })
      .then(function (j) { pushSettings({ archived: archivedList() }, { training: j }); }).catch(function () {});
  }
  function setTraining(genie, del, done) {                 // Settings > Privacy > Help improve Gink
    fetch("/account/training", { method: "PUT", headers: { Authorization: "Bearer " + W.token, "Content-Type": "application/json" },
                                 body: JSON.stringify({ genie: genie, "delete": del }) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.detail || "That didn\u2019t work. Please try again.");
        settingsToast(done); loadLockdown(); }); })
      .catch(function (err) { settingsToast(err.message); });
  }
  function connectApp(service) {
    var win = window.open("about:blank", "_blank");           // opened during the click, so it isn't blocked
    api("/connected/" + encodeURIComponent(service) + "/begin", {}).then(function (r) {
      return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); });
    }).then(function (j) {
      if (win) win.location.href = j.url; else window.location.href = j.url;
      settingsToast("Finish in the new window \u2014 Gink will notice when you\u2019re done.");
      var tries = 0, timer = setInterval(function () {
        if (++tries > 40) return clearInterval(timer);
        api("/connected").then(function (r) { return r.json(); }).then(function (j2) {
          if ((j2.services || []).some(function (s) { return s.id === service && s.connected; })) {
            clearInterval(timer); settingsToast("Connected."); loadConnected();
          }
        });
      }, 3000);
    }).catch(function (e) { if (win) win.close(); settingsToast(e.message); });
  }
  function twofaPost(path, body, then) {
    api(path, body || {}).then(function (r) {
      return r.ok ? r.json().then(then) : errorText(r).then(function (t) { settingsToast(t); });
    });
  }
  function applyAppearance() { setAppearance(W.prefs.theme, W.prefs.chat_font, W.prefs.motion); }
  // ---- settings on every device (the same list as the apps' prefs.SYNCED; a test keeps them equal)
  var SYNCED_PREFS = ["theme", "chat_font", "motion", "style_base", "style_warmth", "style_enthusiasm", "style_emoji", "style_headers",
    "reply_language", "voice_speed", "read_aloud", "speech_lang", "web_search", "use_memory", "memory_suggest", "video_suggestions",
    "notify_reminders", "agent_confirm", "send_key", "briefing_enabled", "briefing_time", "briefing_city",
    "briefing_speak", "wake_followup", "voice", "model", "genie_mode", "instructions", "effort", "memory_sensitive", "location_metadata",
    "open_with", "follow_answer", "code_wrap", "notify_answers", "notify_tasks", "quiet_on", "quiet_from", "quiet_to", "voice_sounds", "voice_captions", "auto_delete", "read_links", "watch_videos", "maps",
    "artifacts", "run_code", "chat_memory", "about_me", "units", "temp_unit", "time_format", "home_place", "work_place", "briefing_days", "briefing_weather", "briefing_plans", "briefing_news", "briefing_projects",
    "research", "live_keep_watching", "data_saver"];
  var PREFSYNC = { pending: {}, timer: null, seen: parseFloat(LS.getItem("gink_prefs_seen") || "0") };
  function queuePrefs(key, value) {
    PREFSYNC.pending[key] = value; clearTimeout(PREFSYNC.timer);
    PREFSYNC.timer = setTimeout(function () {
      var changes = PREFSYNC.pending; PREFSYNC.pending = {};
      if (!W.token) return;
      fetch("/account/preferences", { method: "PUT", body: JSON.stringify({ prefs: changes }),
                                      headers: { "Content-Type": "application/json", Authorization: "Bearer " + W.token } })
        .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
        .then(function (j) { PREFSYNC.seen = j.updated; LS.setItem("gink_prefs_seen", String(j.updated)); })
        .catch(function () { Object.keys(changes).forEach(function (k) { if (!(k in PREFSYNC.pending)) PREFSYNC.pending[k] = changes[k]; }); });
    }, 1000);
  }
  function pullPrefs() {
    if (!W.token) return;
    fetch("/account/preferences", { headers: { Authorization: "Bearer " + W.token } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(); }).then(function (j) {
        if (!j.updated || j.updated <= PREFSYNC.seen) return;
        PREFSYNC.seen = j.updated; LS.setItem("gink_prefs_seen", String(j.updated));
        var changed = false, remote = j.prefs || {};
        SYNCED_PREFS.forEach(function (k) {
          if (k in remote && k !== "model" && W.prefs[k] !== remote[k]) { W.prefs[k] = remote[k]; changed = true; }
        });
        if (changed) { save("gink_prefs", W.prefs); applyAppearance(); pushSettings(); if (window.setEffort) setEffort(W.prefs.effort); }
        if (remote.model && remote.model !== W.model && HANDLERS.model) HANDLERS.model(remote.model, true);
      }).catch(function () {});
  }
  setTimeout(function () { if (window.setEffort) setEffort(W.prefs.effort || "medium"); pullPrefs(); }, 0);
  W.prefTick = 0;                                   // every 2 minutes -- every 6 with Data saver (0.1.173)
  setInterval(function () { W.prefTick++; if (!dataSaver() || W.prefTick % 3 === 0) pullPrefs(); }, 120000);

  // ---------------------------------------------------------------- downloads (export / save code)
  function download(name, text, type) {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: type || "text/plain" }));
    a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }

  // ---------------------------------------------------------------- the events the page sends
  // ---- voice messages: hold the mic, let go to send (the page records: MediaRecorder); Gink answers out loud
  window.ginkVoiceRecorder = "page";
  function voiceMessage(v) {
    if (!v || v.action !== "done" || !v.data) return;
    if (W.busy) { if (window.lmSay) lmSay("Wait for Gink to finish, then send your voice message again."); return; }
    setStatus("Listening to your voice message\u2026");
    api("/voice/transcribe", { audio_b64: v.data, format: v.format || "webm",
                               language: W.prefs.speech_lang && W.prefs.speech_lang !== "auto" ? W.prefs.speech_lang : "" }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        setStatus("");
        if (!r.ok) throw new Error((j.error && j.error.message) || j.detail || "Gink couldn\u2019t hear that. Please try again.");
        var text = String(j.text || "").trim();
        if (!text) throw new Error("Gink didn\u2019t hear any words. Try again a little closer to the microphone.");
        W.voiceReply = true;
        var job = send(text, { voiceNote: true });
        if (typeof markVoiceMessage === "function") markVoiceMessage(v.url || "", v.secs || 0);
        return job;
      });
    }).catch(function (e) { setStatus(""); W.voiceReply = false; if (window.lmSay) lmSay(e.message || "Gink couldn\u2019t hear that."); });
  }

  // ---------------------------------------------------------------- the Workspace's projects (0.1.169)
  // Kept like chats -- in this browser and on the account (/sync, kind "projects"), the newest copy wins -- with the
  // apps' rules (GinkProjects, from the chat page, is services/projects.py in JavaScript).
  function persistProjects() {
    var ok = true;
    try { LS.setItem("gink_projects", JSON.stringify(W.projects)); } catch (e) { ok = false; }
    save("gink_pdirty", W.pdirty);
    save("gink_projects_partial", !ok);       // too big for this browser's storage: fetched whole at the next start
  }
  function projectAlive(id) { var d = id && W.projects[id]; return d && !d.deleted && d.payload ? d : null; }
  function projectChats(id, exclude) {
    return Object.keys(W.sessions).map(function (k) { return W.sessions[k]; })
      .filter(function (s) { return s.project === id && !s.deleted && !s.temporary && s.id !== exclude && (s.messages || []).length; })
      .sort(function (a, b) { return b.updated - a.updated; });
  }
  function pushProjects() {
    if (!window.setProjects || !window.GinkProjects) return;
    setProjects(Object.keys(W.projects).map(function (k) { return W.projects[k]; }).filter(function (d) { return !d.deleted; })
      .map(function (d) {
        var p = GinkProjects.summary(d.payload);
        p.id = d.id; p.updated = d.updated;
        p.chats = projectChats(d.id).filter(function (s) { return !s.archived; })
          .map(function (s) { return { id: s.id, title: titleOf(s), when: s.updated }; });
        return p;
      }).sort(function (a, b) { return (b.pinned - a.pinned) || (b.updated - a.updated); }));
  }
  function projectSave(id, payload) {                    // a change made here: newer than any copy, so it syncs
    var d = W.projects[id] || { id: id, updated: 0 };
    d.deleted = payload === null; d.payload = payload === null ? {} : GinkProjects.clean(payload);
    d.updated = Math.max(now(), (d.updated || 0) + 0.001);
    W.projects[id] = d; W.pdirty[id] = true; persistProjects(); pushProjects(); sync();
    return d;
  }
  function projectChatInfo(id) { var d = projectAlive(id); return d ? { id: id, name: d.payload.name, kind: d.payload.kind } : null; }
  function projectContext(s, question) {                 // what a project's chat starts with (projects.context_messages)
    var d = s && s.project ? projectAlive(s.project) : null;
    if (!d || !window.GinkProjects) return [];
    var others = projectChats(s.project, s.id).map(function (x) { return { title: titleOf(x), summary: (x.memory && x.memory.summary) || "" }; });
    return GinkProjects.contextMessages(d.payload, question, others);
  }
  function projectToast(text, kind) { if (window.settingsToast) settingsToast(text, kind); else setStatus(text); }
  function projectAddFile(id, name, text) {
    var d = projectAlive(id); if (!d) return projectToast("That project isn\u2019t here any more.", "err");
    var L = GinkProjects.LIMITS;
    name = GinkProjects.fileName(name); text = String(text || "");
    if (!name) return projectToast("A file needs a name.", "err");
    if (!text.trim()) return projectToast("There\u2019s no text in " + name + ".", "err");
    if (text.length > L.FILE_CHARS_MAX) return projectToast(name + " is too long for a project (" + Math.round(L.FILE_CHARS_MAX / 1000) + "k characters at most). Add the part you need.", "err");
    var others = d.payload.files.filter(function (f) { return f.name.toLowerCase() !== name.toLowerCase(); });
    if (others.length >= L.FILES_MAX) return projectToast("A project holds up to " + L.FILES_MAX + " files. Remove one first.", "err");
    if (others.reduce(function (a, f) { return a + f.text.length; }, 0) + text.length > L.TOTAL_CHARS_MAX)
      return projectToast(name + " doesn\u2019t fit: a project\u2019s files hold up to " + Math.round(L.TOTAL_CHARS_MAX / 1000) + "k characters together. Remove a file, or add the part you need.", "err");
    projectSave(id, Object.assign({}, d.payload, { files: others.concat([{ name: name, text: text, added: now() }]) }));
    projectToast("Added " + name + " to the project.");
  }
  function projectReadData(id, name, dataUrl) {          // a document's text, read like an attachment by Gink's server
    api("/attachments/read", { name: name, data: dataUrl }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.detail || ("Gink can\u2019t read " + name + "."));
        projectAddFile(id, j.name || name, j.text || "");
      });
    }).catch(function (e) { if (e && e.message !== "signed out") projectToast(e.message || "That didn\u2019t work.", "err"); });
  }
  var PROJECT_HANDLERS = {
    projects_open: function () { pushProjects(); },
    project_create: function (v) {
      if (!v || !String(v.name || "").trim()) return;
      var id = GinkProjects.newId(), k = GinkProjects.kind(v.kind);
      projectSave(id, { name: v.name, kind: k.id, instructions: v.instructions == null ? k.instructions : String(v.instructions),
                        created: now(), pinned: false });
      if (window.projectCreated) projectCreated(id);
    },
    project_update: function (v) {
      var d = v && projectAlive(v.id); if (!d) return;
      var p = Object.assign({}, d.payload);
      ["name", "kind", "instructions"].forEach(function (k) { if (v[k] != null) p[k] = String(v[k]); });
      if (v.pinned != null) p.pinned = !!v.pinned;
      projectSave(v.id, p);
      if (W.current && W.sessions[W.current] && W.sessions[W.current].project === v.id && window.setChatProject) setChatProject(projectChatInfo(v.id));
    },
    project_delete: function (v) {
      if (!v || !projectAlive(v.id)) return;
      var kept = 0;
      Object.keys(W.sessions).forEach(function (k) { var s = W.sessions[k]; if (s.project === v.id) { s.project = ""; kept++; touch(s.id); } });
      projectSave(v.id, null); refreshSidebar();
      if (window.setChatProject) setChatProject(W.current && W.sessions[W.current] ? projectChatInfo(W.sessions[W.current].project) : null);
      projectToast("Project deleted." + (kept ? " Its " + (kept === 1 ? "chat stayed" : kept + " chats stayed") + ", in Recents." : ""));
    },
    project_files_add: function () { if (window.projectsPickFiles) projectsPickFiles(); },
    project_file_data: function (v) { if (v && v.data && projectAlive(v.id)) projectReadData(v.id, String(v.name || "file"), String(v.data)); },
    project_text_add: function (v) { if (v) projectAddFile(v.id, v.name || "Notes.md", v.text); },
    project_file_remove: function (v) {
      var d = v && projectAlive(v.id); if (!d) return;
      projectSave(v.id, Object.assign({}, d.payload, { files: d.payload.files.filter(function (f) { return f.name !== v.name; }) }));
    },
    project_file_view: function (v) {
      var d = v && projectAlive(v.id); if (!d || !window.showProjectFile) return;
      var f = d.payload.files.filter(function (x) { return x.name === v.name; })[0];
      showProjectFile(v.id, v.name, f ? f.text : "");
    },
    project_chat: function (v) {
      if (!v || !projectAlive(v.id)) return;
      newChat(); W.pendingProject = v.id;
      if (window.setChatProject) setChatProject(projectChatInfo(v.id));
      if (String(v.text || "").trim()) send(String(v.text));
    },
    chat_project: function (v) {
      var s = v && W.sessions[v.id]; if (!s || s.temporary) return;
      s.project = v.project && projectAlive(v.project) ? String(v.project) : "";
      touch(s.id); refreshSidebar(); sync();
      if (s.id === W.current && window.setChatProject) setChatProject(projectChatInfo(s.project));
    }
  };

  // ================================================================ the rest of the apps, on the web (0.1.171)
  // Every item of the + menu works here as in the apps: Add photos or files (the browser's file picker), Morning
  // briefing (made by Gink's server), Tasks & reminders, Identify a song, Today's news, Media Studio and New chat.
  function note(text, ms) {                       // a word from Gink that shows wherever they are (home, a chat, a page)
    if (typeof ginkNotify === "function") ginkNotify({ id: "web-note", title: "Gink", body: text, timeout: ms || 4500, system: false });
    else { setStatus(text); setTimeout(function () { setStatus(""); }, ms || 4500); }
  }
  function detailText(r, fallback) {               // the server's own words ("That's 30 briefings today"...)
    return r.json().then(function (j) { return (j.error && (j.error.message || j.error)) || j.detail || fallback; },
                         function () { return fallback; });
  }
  function isoLocal(d) {                           // "2026-12-04 07:45:00": the person's own clock (the apps' to_iso)
    function p(n) { return ("0" + n).slice(-2); }
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
  }
  function ymd(d) { return isoLocal(d).slice(0, 10); }
  function capFirst(s) { s = String(s || ""); return s.charAt(0).toUpperCase() + s.slice(1); }

  // ---- + > Add photos or files: the browser's own file picker, then the same way as a paste or a drop (the chat
  // page's readAndEmit: photos made smaller, a video as a few frames, documents read by Gink's server)
  function pickFiles() {
    var old = document.getElementById("gink-pick"); if (old) old.remove();
    var inp = document.createElement("input"); inp.type = "file"; inp.multiple = true; inp.id = "gink-pick"; inp.style.display = "none";
    inp.addEventListener("change", function () {
      Array.prototype.forEach.call(inp.files || [], function (f) { if (window.readAndEmit) readAndEmit(f); });
      inp.remove();
    });
    inp.addEventListener("cancel", function () { inp.remove(); });
    document.body.appendChild(inp); inp.click();
  }

  // ---- pages of their own, as in the apps: Media Studio and Tasks (ui/media_studio_screen.py, ui/workspace_page.py,
  // built in by tools/build_web_app.py as window.GINK_PAGES), over the chat in a frame of this site. The page's
  // ginkEmit comes here instead of to Python, and its own functions (setGallery, setData...) are called directly.
  var SUB = { frame: null, kind: "" };
  var THEME_VARS = ["--bg", "--surface", "--elevated", "--border", "--text-main", "--text-muted", "--accent", "--accent-dim",
                    "--accent-soft", "--on-accent", "--danger", "--sidebar", "--logo-lime", "--logo-tile"];
  function subTheme() {                            // the chat's own colours, light or dark, as it is now
    var cs = getComputedStyle(document.body);
    return THEME_VARS.map(function (n) { var v = cs.getPropertyValue(n).trim(); return v ? n + ": " + v + ";" : ""; }).join(" ") +
           (document.body.classList.contains("theme-dark") ? " color-scheme: dark;" : "");
  }
  function subWin(kind) { return SUB.frame && SUB.kind === kind ? SUB.frame.contentWindow : null; }
  function closeSub() {
    var box = document.getElementById("gink-sub"); if (box) box.remove();
    SUB.frame = null; SUB.kind = "";
  }
  function openSub(kind, title, handle) {
    closeSub();
    var html = (window.GINK_PAGES || {})[kind];
    if (!html) return note(DESKTOP_ONLY, 3000);
    var box = document.createElement("div"); box.id = "gink-sub";
    box.style.cssText = "position:fixed;top:0;right:0;bottom:0;left:0;z-index:300;background:var(--bg)";
    var f = document.createElement("iframe"); f.title = title;
    f.style.cssText = "display:block;width:100%;height:100%;border:0;background:var(--bg)";
    f.addEventListener("load", function () {
      var w = f.contentWindow; if (!w || SUB.frame !== f) return;
      try {
        if (document.body.classList.contains("reduced-motion")) w.document.body.classList.add("reduced-motion");
        var queued = (w.ginkEvents || []).slice(); w.ginkEvents = [];
        w.ginkEmit = function (type, value) {
          try { handle(type, value === undefined ? null : value, w); } catch (e) { console.error("Gink web:", kind, type, e); }
        };
        w.addEventListener("keydown", function (e) {                  // Escape: the picture first, then the page
          if (e.key !== "Escape") return;
          var lb = w.document.getElementById("gink-lightbox"); if (lb) { lb.remove(); return; }
          closeSub();
        });
        queued.forEach(function (ev) { w.ginkEmit(ev.type, ev.value); });
        w.focus();
      } catch (e) { console.error("Gink web:", kind, e); }
    });
    f.srcdoc = html.replace("__THEME__", subTheme());
    SUB.frame = f; SUB.kind = kind;
    box.appendChild(f); document.body.appendChild(box);
  }

  // ---- Media Studio: the apps' page; images made by Gink's server (POST /media/image, the plan's daily images) and
  // kept in THIS browser like a chat's files (IndexedDB; gone when another account signs in here)
  var MS = { photo: "", busy: false }, MEDIA_KEEP = 120;
  function idbGet(key) { return cfDb().then(function (db) { return db ? cfStore(db, "readonly", function (st) { return st.get(key); }) : undefined; }); }
  function idbPut(key, val) {
    return cfDb().then(function (db) { if (db) return cfStore(db, "readwrite", function (st) { return val == null ? st.delete(key) : st.put(val, key); }); });
  }
  function mediaIndex() { return idbGet("media:index").then(function (v) { return Array.isArray(v) ? v : []; }); }
  function imageScaled(src, max, type, quality, square) {    // -> a data URL: smaller (or a centred square), on a canvas
    return new Promise(function (ok, bad) {
      var img = new Image();
      img.onload = function () {
        var w = img.naturalWidth, h = img.naturalHeight, sx = 0, sy = 0, sw = w, sh = h;
        if (!w || !h) return bad(new Error("unreadable"));
        if (square) { var side = Math.min(w, h); sx = (w - side) / 2; sy = (h - side) / 2; sw = sh = side; }
        var k = Math.min(1, max / Math.max(sw, sh)), c = document.createElement("canvas");
        c.width = square ? max : Math.max(1, Math.round(sw * k)); c.height = square ? max : Math.max(1, Math.round(sh * k));
        var g = c.getContext("2d");
        if (type === "image/jpeg") { g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); }
        g.drawImage(img, sx, sy, sw, sh, 0, 0, c.width, c.height);
        ok(c.toDataURL(type, quality));
      };
      img.onerror = function () { bad(new Error("unreadable")); };
      img.src = src;
    });
  }
  function mediaSave(prompt, aspect, style, dataUrl) {       // -> its name ("Sunset over the harbour (2).png" when taken)
    return mediaIndex().then(function (list) {
      var ext = /^data:image\/jpe?g/.test(dataUrl) ? ".jpg" : /^data:image\/webp/.test(dataUrl) ? ".webp" : ".png";
      var base = String(prompt).split(/\s+/).filter(Boolean).slice(0, 6).join(" ").replace(/[^\p{L}\p{N}\- ]+/gu, "").trim().slice(0, 60) || "Gink image";
      var taken = list.map(function (x) { return x.name; }), name = base + ext, n = 2;
      while (taken.indexOf(name) >= 0) { name = base + " (" + n + ")" + ext; n++; }
      return imageScaled(dataUrl, 480, "image/jpeg", 0.82).catch(function () { return dataUrl; }).then(function (thumb) {
        list.push({ name: name, prompt: prompt, aspect: aspect || "1:1", style: style || "", created: now() });
        var gone = list.length > MEDIA_KEEP ? list.splice(0, list.length - MEDIA_KEEP) : [];
        var jobs = [idbPut("media:img:" + name, dataUrl), idbPut("media:thumb:" + name, thumb)];
        gone.forEach(function (x) { jobs.push(idbPut("media:img:" + x.name, null), idbPut("media:thumb:" + x.name, null)); });
        return Promise.all(jobs).then(function () { return idbPut("media:index", list); }).then(function () { return name; });
      });
    });
  }
  function mediaGallery(w) {
    return mediaIndex().then(function (list) {
      var shown = list.slice().reverse().slice(0, 60);
      return Promise.all(shown.map(function (it) { return idbGet("media:thumb:" + it.name); })).then(function (thumbs) {
        if (w !== subWin("media")) return;
        w.setGallery(shown.map(function (it, i) { return { name: it.name, prompt: it.prompt || "", thumb: thumbs[i] || "" }; })
                          .filter(function (it) { return it.thumb; }));
      });
    });
  }
  function mediaUsage(w) {
    api("/ai/usage").then(function (r) { return r.ok ? r.json() : null; }).then(function (u) {
      if (!u || w !== subWin("media") || !("images_limit" in u)) return;
      var left = Math.max(0, u.images_limit - (u.images_used || 0));
      w.setUsage(left + " of " + u.images_limit + " images left today" + (u.plan === "pro" ? "" : " · more with Gink Pro"));
    }).catch(function () {});
  }
  function mediaOpen(w, name) {                              // a picture of the gallery, big (Escape or a tap closes it)
    idbGet("media:img:" + name).then(function (data) {
      if (!data || w !== subWin("media")) return;
      var d = w.document, old = d.getElementById("gink-lightbox"); if (old) old.remove();
      var box = d.createElement("div"); box.id = "gink-lightbox"; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", name);
      box.style.cssText = "position:fixed;top:0;right:0;bottom:0;left:0;z-index:50;background:rgba(0,0,0,.86);display:flex;" +
                          "align-items:center;justify-content:center;padding:24px;cursor:zoom-out";
      var img = d.createElement("img"); img.src = data; img.alt = "";
      img.style.cssText = "max-width:100%;max-height:100%;border-radius:12px;box-shadow:0 20px 60px rgba(0,0,0,.5)";
      box.appendChild(img); box.addEventListener("click", function () { box.remove(); }); d.body.appendChild(box);
    });
  }
  function mediaDelete(name) {
    return mediaIndex().then(function (list) {
      return Promise.all([idbPut("media:index", list.filter(function (x) { return x.name !== name; })),
                          idbPut("media:img:" + name, null), idbPut("media:thumb:" + name, null)]);
    });
  }
  function mediaCreate(v, w) {
    var prompt = String(v.prompt || "").trim();
    if (!prompt) return;
    if (MS.busy) { w.setBusy(true); return w.setMsg("Still making your last image — it’ll be in the gallery in a moment."); }
    MS.busy = true;
    var body = { prompt: prompt, aspect_ratio: v.aspect || "1:1", style: v.style || "" };
    if (MS.photo) body.photo_b64 = MS.photo;
    api("/media/image", body, { patient: true, timeout: 300000 }).then(function (r) {
      return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); });
    }).then(function (j) {
      if (!j || !j.image_b64) throw new Error("No image came back. Please try again.");
      return mediaSave(prompt, v.aspect, v.style, "data:" + (j.mime_type || "image/png") + ";base64," + j.image_b64);
    }).then(function () {
      MS.busy = false;
      var cur = subWin("media"); if (cur) { cur.setBusy(false); cur.setMsg("Done — saved to your gallery.", "ok"); mediaGallery(cur); mediaUsage(cur); }
    }, function (e) {
      MS.busy = false;
      var cur = subWin("media"); if (!cur) return;
      cur.setBusy(false); mediaUsage(cur);
      cur.setMsg(e && e.message && e.message !== "signed out" ? e.message : "The image couldn’t be created. Please try again.", "err");
    });
  }
  function mediaEvent(type, value, w) {
    if (type === "ready") { mediaGallery(w); mediaUsage(w); if (MS.busy) w.setBusy(true); }
    else if (type === "back") closeSub();
    else if (type === "pick_photo") {                        // the browser's picker (the page checks the photo, then "photo")
      var inp = w.document.createElement("input"); inp.type = "file"; inp.accept = "image/jpeg,image/png,image/webp";
      inp.addEventListener("change", function () { var f = inp.files && inp.files[0]; if (f && w.readPhoto) w.readPhoto(f); });
      inp.click();
    } else if (type === "photo") {                           // picked, pasted or dropped (null: removed): made smaller here
      MS.photo = "";
      if (value && value.data) {
        imageScaled("data:" + (value.mime || "image/jpeg") + ";base64," + value.data, 1536, "image/jpeg", 0.88)
          .then(function (d) { MS.photo = d.split(",")[1]; }, function () { if (w === subWin("media")) w.setMsg("That photo couldn’t be read.", "err"); });
      }
    } else if (type === "create" && value) mediaCreate(value, w);
    else if (type === "open" && value) mediaOpen(w, String(value));
    else if (type === "save" && value) idbGet("media:img:" + value).then(function (d) { if (d) downloadData(String(value), d); });
    else if (type === "delete" && value) mediaDelete(String(value)).then(function () { if (w === subWin("media")) mediaGallery(w); });
  }
  function openMedia() { MS.photo = ""; openSub("media", "Media Studio", mediaEvent); }

  // ---- Tasks & reminders: the apps' Tasks page, with the tasks, reminders and events your devices sync (kind "items",
  // the same as the apps'): add, tick off, delete. Alarms and timers ring on the device that set them (the apps).
  var TS = { kind: "", showDone: false, rows: [] };
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  function persistItems() { save("gink_items", W.items); save("gink_idirty", W.idirty); }
  function dueOf(p) {
    var m = /^(\d{4})-(\d\d)-(\d\d)[ T](\d\d):(\d\d)(?::(\d\d))?/.exec(String((p && p.due) || ""));
    return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0)) : null;
  }
  function itemList() {
    return Object.keys(W.items).map(function (k) {
      var d = W.items[k];
      return d && !d.deleted && d.payload && /^(task|reminder|event)$/.test(d.payload.kind) ? { uid: k, p: d.payload, due: dueOf(d.payload) } : null;
    }).filter(Boolean);
  }
  function itemSet(id, payload) {                            // null: deleted (a tombstone, so every device deletes it)
    W.items[id] = { id: id, updated: now(), deleted: !payload, payload: payload || {} }; W.idirty[id] = true;
    persistItems(); clearTimeout(W.itemSync); W.itemSync = setTimeout(sync, 1500);
  }
  function itemDelete(id) {                                  // a task goes with its steps
    itemList().forEach(function (x) { if (x.p.parent === id) itemSet(x.uid, null); });
    itemSet(id, null);
  }
  function takeItems(docs) {                                 // newest copy wins, like chats
    var changed = false;
    (docs || []).forEach(function (d) {
      if (!d || !d.id) return;
      var mine = W.items[d.id]; if (mine && mine.updated >= d.updated) return;
      W.items[d.id] = { id: d.id, updated: d.updated, deleted: !!d.deleted, payload: d.deleted ? {} : (d.payload || {}) };
      changed = true;
    });
    if (changed) { persistItems(); var w = subWin("tasks"); if (w) tasksDraw(w); }
  }
  function hhmm(d) { return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); }
  function sameDay(a, b) { return a.toDateString() === b.toDateString(); }
  function whenText(due, n) {                                // ui/tasks_screen.py _when, word for word
    var t = new Date(n.getTime()), y = new Date(n.getTime()); t.setDate(t.getDate() + 1); y.setDate(y.getDate() - 1);
    if (sameDay(due, n)) return "Today " + hhmm(due);
    if (sameDay(due, t)) return "Tomorrow " + hhmm(due);
    if (sameDay(due, y)) return "Yesterday " + hhmm(due);
    if (Math.abs(Math.floor((due - n) / 86400000)) < 7) return DAYS[due.getDay()].slice(0, 3) + " " + hhmm(due);
    return DAYS[due.getDay()].slice(0, 3) + " " + ("0" + due.getDate()).slice(-2) + " " + MONTHS[due.getMonth()].slice(0, 3) + " · " + hhmm(due);
  }
  function byDue(a, b) {                                     // the apps' order: dated first, by date; then oldest first
    return ((a.due ? 0 : 1) - (b.due ? 0 : 1)) || ((a.due ? a.due.getTime() : 0) - (b.due ? b.due.getTime() : 0)) ||
           String(a.p.created || "").localeCompare(String(b.p.created || "")) || (a.uid < b.uid ? -1 : a.uid > b.uid ? 1 : 0);
  }
  function tasksSnapshot() {                                 // ui/tasks_screen.py snapshot(): what the page draws
    var n = new Date(), all = itemList(), rows = [];
    function kids(id) {
      return all.filter(function (x) { return x.p.parent === id; })
        .sort(function (a, b) { return String(a.p.created || "").localeCompare(String(b.p.created || "")) || (a.uid < b.uid ? -1 : 1); });
    }
    function row(it, steps) {
      var p = it.p, overdue = !!(it.due && !p.done && !p.parent && it.due < n);
      rows.push(it.uid);
      var out = { id: rows.length - 1, title: p.title || "", kind: p.kind, done: !!p.done, overdue: overdue,
                  when: it.due && !p.parent ? whenText(it.due, n) : "", device: false };
      if (steps && steps.length) {
        out.steps_done = steps.filter(function (s) { return s.p.done; }).length; out.steps_total = steps.length;
        out.steps = steps.filter(function (s) { return TS.showDone || !s.p.done; }).map(function (s) { return row(s); });
      }
      return out;
    }
    var top = all.filter(function (x) { return !x.p.parent; }), open = top.filter(function (x) { return !x.p.done; });
    var stats = { task: open.filter(function (x) { return x.p.kind === "task"; }).length,
                  upcoming: open.filter(function (x) { return (x.p.kind === "reminder" || x.p.kind === "event") && (!x.due || x.due >= n); }).length,
                  event: open.filter(function (x) { return x.p.kind === "event"; }).length };
    var groups = { overdue: [], today: [], upcoming: [], anytime: [], finished: [] };
    top.filter(function (x) { return (!TS.kind || x.p.kind === TS.kind) && (TS.showDone || !x.p.done); }).sort(byDue).forEach(function (it) {
      var r = row(it, kids(it.uid));
      if (it.p.done) groups.finished.push(r); else if (r.overdue) groups.overdue.push(r);
      else if (it.due && sameDay(it.due, n)) groups.today.push(r); else if (it.due) groups.upcoming.push(r); else groups.anytime.push(r);
    });
    var titles = { overdue: "Overdue", today: "Today", upcoming: "Upcoming", anytime: "Anytime", finished: "Finished" };
    TS.rows = rows;
    return { date: DAYS[n.getDay()] + ", " + n.getDate() + " " + MONTHS[n.getMonth()], kind: TS.kind, show_done: TS.showDone, stats: stats,
             done_count: all.filter(function (x) { return x.p.done; }).length,
             groups: ["overdue", "today", "upcoming", "anytime", "finished"].filter(function (k) { return groups[k].length; })
                       .map(function (k) { return { key: k, title: titles[k], items: groups[k] }; }) };
  }
  function tasksDraw(w) { if (w && w === subWin("tasks")) w.setData(tasksSnapshot()); }
  // "Tell Gink" here: the apps' own quick rules (services/actions/quick_parse.py: reminders, "add ... to my list"), the
  // words kept as typed; a time or "in 20 minutes" makes a reminder; anything else is a task, word for word.
  var QP_TIME = "(\\d{1,2})(?:[:.](\\d{2}))?\\s*(a\\.?m\\.?|p\\.?m\\.?)?";
  function qpHm(h, m, ap) {
    h = +h; m = +(m || 0); ap = String(ap || "").replace(/\./g, "").toLowerCase();
    if (ap === "pm" && h < 12) h += 12;
    if (ap === "am" && h === 12) h = 0;
    return h >= 0 && h < 24 && m >= 0 && m < 60 ? [h, m] : null;
  }
  function qpDuration(t) {
    var total = 0, re = /(\d+)\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b/gi, x;
    while ((x = re.exec(t))) total += +x[1] * (/^h/i.test(x[2]) ? 3600 : /^m/i.test(x[2]) ? 60 : 1);
    return total || null;
  }
  function quickItem(text, n) {                              // -> {kind, title, due?} | {device} | {repeat} | null
    n = n || new Date();
    var raw = String(text || "").split(/\s+/).filter(Boolean).join(" "), low = raw.toLowerCase();
    if (/\b(timer|count ?down|wake me|alarm)\b/.test(low)) return { device: true };
    var m = /^remind me (?:to |about )?(.+)/i.exec(raw);
    if (m && /\b(every|each|daily|weekly|monthly|hourly|weekdays?|weekends?)\b/i.test(m[1])) return { repeat: true };
    var rest = m ? m[1] : raw, due = null, what = rest;
    var rel = /\bin\s+(\d+\s*(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)(?:\s*(?:and\s*)?\d+\s*(?:minutes?|mins?))?)/i.exec(rest);
    var at = new RegExp("\\bat\\s+" + QP_TIME, "i").exec(rest);
    if (at && !m && !(at[2] || at[3] || /^\s*(?:today|tomorrow|tonight)?\s*[.!]?$/i.test(rest.slice(at.index + at[0].length)))) at = null;
    if (rel) {
      due = new Date(n.getTime() + (qpDuration(rel[1]) || 0) * 1000);
      what = rest.slice(0, rel.index) + rest.slice(rel.index + rel[0].length);
    } else if (at) {
      var hm = qpHm(at[1], at[2], at[3]);
      if (hm) {
        due = new Date(n.getTime()); due.setHours(hm[0], hm[1], 0, 0);
        if (/\btomorrow\b/i.test(rest)) due.setDate(due.getDate() + 1);
        if (due <= n) due.setDate(due.getDate() + 1);
      }
      what = rest.slice(0, at.index) + rest.slice(at.index + at[0].length);
    }
    if (due) {
      what = what.trim().replace(/\b(tomorrow|today|tonight|to)\b\s*$/i, "").replace(/^[ ,.]+|[ ,.]+$/g, "") || "Reminder";
      return { kind: "reminder", title: capFirst(what.replace(/^to\s+/i, "")), due: due };
    }
    var a = /^(?:add|put)\s+(.+?)\s+(?:to|on)\s+my\s+(?:to-?do\s+)?(?:list|tasks?)$/i.exec(raw);
    if (a) return { kind: "task", title: capFirst(a[1]) };
    return null;
  }
  window.ginkQuickItem = function (text, at) {               // for tests: the same answer as quick_parse.parse
    var r = quickItem(text, at ? new Date(at) : new Date());
    return r && r.due ? Object.assign({}, r, { due: isoLocal(r.due).slice(0, 16) }) : r;
  };
  function tasksCommand(text, w) {
    var said = String(text || "").trim(), got = quickItem(said, new Date()), say;
    if (!said) return w.setStatus("", false);
    if (got && got.device) say = "Alarms and timers ring on the device that set them — set them in the Gink app on your phone or computer. Here you add tasks and reminders.";
    else if (got && got.repeat) say = "Something on a repeat is a scheduled task: ask for it in the chat (“every morning at 8, …”) or in Settings > Scheduled tasks.";
    else if (/\?\s*$/.test(said)) say = "Ask that in the chat — here you add tasks and reminders.";
    else {
      var it = got || { kind: "task", title: capFirst(said) }, made = new Date();
      itemSet(uid().replace(/-/g, ""), { kind: it.kind, title: String(it.title).slice(0, 200), notes: "", due: it.due ? isoLocal(it.due) : null,
                                         done: false, fired: false, parent: null, created: isoLocal(made) });
      say = it.kind === "reminder" ? "Reminder set: " + it.title + " — " + whenText(it.due, made) + "." : "Added: " + it.title + ".";
    }
    w.setStatus(say, false); tasksDraw(w);
  }
  function tasksEvent(type, value, w) {
    if (type === "ready") return tasksDraw(w);
    if (type === "back") return closeSub();
    if (type === "command") return tasksCommand(value, w);
    if (type === "filter") TS.kind = /^(task|reminder|event)$/.test(value || "") ? value : "";
    else if (type === "show_done") TS.showDone = !!value;
    else if (type === "done" || type === "undone") {
      var id = TS.rows[+value], d = id && W.items[id];
      if (d && !d.deleted) itemSet(id, Object.assign({}, d.payload, { done: type === "done" }));
    } else if (type === "delete") { if (TS.rows[+value]) itemDelete(TS.rows[+value]); }
    else if (type === "clear_done") {
      itemList().filter(function (x) { return x.p.done; }).forEach(function (x) { if (W.items[x.uid] && !W.items[x.uid].deleted) itemDelete(x.uid); });
      w.setStatus("Cleared finished items.", false);
    }
    tasksDraw(w);
  }
  function openTasks() { TS.kind = ""; TS.showDone = false; openSub("tasks", "Tasks & reminders", tasksEvent); }
  // A reminder that comes due while Gink is open in a tab: a notification here (and the browser's own when the tab
  // isn't in front). Only ones due in the last 10 minutes -- never a pile of old ones the first time.
  function remindersTick() {
    if (!W.token || W.prefs.notify_reminders === false) return;
    var t = Date.now();
    itemList().forEach(function (it) {
      if (it.p.kind !== "reminder" || it.p.done || it.p.fired || !it.due) return;
      var late = t - it.due.getTime();
      if (late < 0 || late > 600000) return;
      itemSet(it.uid, Object.assign({}, it.p, { fired: true }));
      ginkNotify({ id: "rem-" + it.uid, icon: "🔔", title: "Reminder", body: it.p.title || "Reminder", timeout: 0,
                   actions: [{ label: "Done", emit: "item_done", value: it.uid, primary: true }] });
    });
  }

  // ---- Morning briefing: made by Gink's server like the apps make theirs (POST /briefing) -- in its own chat, from the
  // + menu, Settings > Morning briefing > Try it now, and by itself each morning while Gink is open in a tab
  var BRIEF_ASK = "☀️ Morning briefing";
  function callName() {
    var p = W.profile.payload || {};
    return (p.nickname || String(p.full_name || "").split(" ")[0] || String(W.name || "").split(" ")[0] || "").trim();
  }
  // where they are: Settings > Location > City (briefing_city: the same on all their devices; the web has no other)
  function myCity() { return W.prefs.use_location === false ? "" : String(W.prefs.briefing_city || "").trim(); }
  function briefingChats() {                                 // the chats they were in the middle of (the apps' rule)
    var n = new Date(), out = [];
    Object.keys(W.sessions).map(function (k) { return W.sessions[k]; })
      .filter(function (s) { return !s.deleted && !s.temporary && !s.archived && s.id !== W.current &&
                                    (s.messages || []).some(function (m) { return m.role === "user"; }); })
      .sort(function (a, b) { return (b.updated || 0) - (a.updated || 0); })
      .forEach(function (s) {
        if (out.length >= 3) return;
        var title = titleOf(s).replace(/\s*\uD83D\uDCCE.*$/, "");      // without its files ("\uD83D\uDCCE notes.txt")
        if (!title || /briefing/i.test(title)) return;
        var days = Math.round((new Date(ymd(n)) - new Date(ymd(new Date((s.updated || 0) * 1000)))) / 86400000);
        var when = days <= 0 ? "earlier today" : days === 1 ? "yesterday" : days <= 3 ? days + " days ago" : "";
        if (when) out.push({ id: s.id, title: title.slice(0, 70), when: when });
      });
    return out;
  }
  function briefingBody() {
    return { now: isoLocal(new Date()).replace(" ", "T"), city: myCity(), name: callName(),
             prefs: { briefing_weather: W.prefs.briefing_weather !== false, briefing_plans: W.prefs.briefing_plans !== false,
                      briefing_news: W.prefs.briefing_news !== false, briefing_projects: W.prefs.briefing_projects !== false,
                      temp_unit: W.prefs.temp_unit || "auto" },
             chats: W.prefs.briefing_projects === false ? [] : briefingChats() };
  }
  function briefingChat() {                                  // its own chat, as in the apps
    newChat();
    var id = uid(); W.current = id;
    W.sessions[id] = { id: id, messages: [{ role: "user", content: BRIEF_ASK, ts: stamp() }], title: "", pinned: false, deleted: false,
                       updated: now(), project: "" };
    touch(id); refreshSidebar();
    return W.sessions[id];
  }
  function briefNow(auto) {
    if (!W.token) return Promise.resolve(false);
    if (W.busy) { if (!auto) note("Wait for Gink to finish, then ask again.", 3000); return Promise.resolve(false); }
    var body = briefingBody();
    if (auto) {                                              // by itself: only a briefing that came back makes a chat
      return api("/briefing", body).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
        if (!j || !j.markdown || W.busy) return false;
        var s = briefingChat(); s.messages.push({ role: "assistant", content: j.markdown, ts: stamp() }); touch(s.id);
        openSession(s.id); refreshSidebar(); sync();
        if (W.prefs.briefing_speak !== false && j.spoken && !W.voiceOff) speakThen(j.spoken);
        return true;
      }).catch(function () { return false; });
    }
    closeSub();
    var s = briefingChat(); hideWelcome(); addUserMessage(BRIEF_ASK);
    var aid = "a" + uid().slice(0, 12); addAssistantMessage(aid, "Thinking…"); setSpinLabel(aid, "Getting your briefing…");
    setComposerBusy(true); W.busy = { abort: function () {} };
    return api("/briefing", body).then(function (r) {
      return r.ok ? r.json() : detailText(r, "Your briefing couldn’t be made just now. Please try again.").then(function (t) { throw new Error(t); });
    }).then(function (j) {
      return api("/render", { markdown: j.markdown }).then(function (x) { return x.json(); })
        .then(function (h) { remember(j.markdown, h.html); finalizeMessage(aid, h.html); }, function () { setPlainText(aid, j.markdown); })
        .then(function () {
          s.messages.push({ role: "assistant", content: j.markdown, ts: stamp() }); touch(s.id);
          if (W.prefs.briefing_speak !== false && j.spoken && !W.voiceOff) speakThen(j.spoken);
          return true;
        });
    }).catch(function (e) {
      setPlainText(aid, e && e.message && e.message !== "signed out" ? e.message : "Can’t reach the Gink server.");
      return false;
    }).then(function (ok) { W.busy = null; setComposerBusy(false); refreshSidebar(); sync(); return ok; });
  }
  function briefingDue(d) {                                  // services/briefing.py is_due, with this browser's last day
    if (W.prefs.briefing_enabled === false) return false;
    var day = ymd(d), last = null;
    try { last = LS.getItem("gink_briefing_last"); } catch (e) { return false; }
    if (last === null) { try { LS.setItem("gink_briefing_last", day); } catch (e) {} return false; }   // a new browser: from tomorrow
    if (last === day) return false;
    var days = W.prefs.briefing_days || "every", wd = d.getDay();
    if ((days === "weekdays" && (wd === 0 || wd === 6)) || (days === "weekends" && wd !== 0 && wd !== 6)) return false;
    var hm = /^(\d{1,2}):(\d{2})$/.exec(String(W.prefs.briefing_time || "07:30")) || [0, "7", "30"];
    var start = new Date(d.getTime()); start.setHours(+hm[1], +hm[2], 0, 0);
    var noon = new Date(d.getTime()); noon.setHours(12, 0, 0, 0);
    return start <= d && d < new Date(Math.max(start.getTime() + 3600000, noon.getTime()));
  }
  window.ginkBriefingDue = function (at) { return briefingDue(at ? new Date(at) : new Date()); };   // for tests
  function briefingTick() {
    if (!W.token || document.hidden || (typeof LK !== "undefined" && LK.locked)) return;
    var d = new Date(); if (!briefingDue(d)) return;
    try { LS.setItem("gink_briefing_last", ymd(d)); } catch (e) { return; }
    briefNow(true);
  }

  // ---- + > Identify a song: 8 seconds through the microphone, made into a small WAV here and recognised by Gink's
  // server (POST /media/song, like the phone apps); the answer goes in the chat, as in the apps
  var SONG = { on: false };
  function songWav(chunks, rate) {                           // 16 kHz, 16-bit, mono (~256 KB for 8 seconds)
    var total = 0; chunks.forEach(function (c) { total += c.length; });
    var all = new Float32Array(total), o = 0; chunks.forEach(function (c) { all.set(c, o); o += c.length; });
    var out = 16000, n = Math.floor(total * out / rate), v = new DataView(new ArrayBuffer(44 + n * 2));
    function str(at, s) { for (var i = 0; i < s.length; i++) v.setUint8(at + i, s.charCodeAt(i)); }
    str(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); str(8, "WAVE"); str(12, "fmt "); v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, out, true); v.setUint32(28, out * 2, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, "data"); v.setUint32(40, n * 2, true);
    var step = rate / out;
    for (var i = 0; i < n; i++) {                            // each sample: the average of the ones it stands for
      var a = Math.floor(i * step), b = Math.min(total, Math.max(a + 1, Math.floor((i + 1) * step))), sum = 0;
      for (var j = a; j < b; j++) sum += all[j];
      var x = Math.max(-1, Math.min(1, sum / Math.max(1, b - a)));
      v.setInt16(44 + i * 2, x < 0 ? x * 32768 : x * 32767, true);
    }
    return new Uint8Array(v.buffer);
  }
  function b64Bytes(u8) { var s = ""; for (var i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); }
  function songSays(text, ms) {                  // what's happening, in a card that shows wherever they are
    if (typeof ginkNotify === "function") ginkNotify({ id: "song", icon: "\uD83C\uDFB5", title: "Identify a song", body: text, timeout: ms || 0, system: false });
  }
  function songDone(msg) {
    SONG.on = false;
    if (msg) songSays(msg, 6500); else if (typeof ginkDismiss === "function") ginkDismiss("song");
    setTimeout(function () { if (!W.voiceOff && typeof wakeStart === "function") wakeStart(); }, 800);   // "Hey Gink" again
  }
  function addExchange(ask, md, spoken) {                    // a question and its answer, made here, in the chat
    if (!W.current || !W.sessions[W.current]) {
      W.current = W.tempMode ? "tmp-" + uid() : uid();
      W.sessions[W.current] = { id: W.current, messages: [], title: "", pinned: false, deleted: false, updated: now(),
                                temporary: !!W.tempMode, project: W.tempMode ? "" : (W.pendingProject || "") };
      W.pendingProject = "";
    }
    var s = W.sessions[W.current]; hideWelcome(); addUserMessage(ask);
    var aid = "a" + uid().slice(0, 12); addAssistantMessage(aid, "…");
    s.messages.push({ role: "user", content: ask, ts: stamp() }, { role: "assistant", content: md, ts: stamp() });
    touch(s.id); refreshSidebar(); sync();
    api("/render", { markdown: md }).then(function (r) { return r.json(); })
      .then(function (h) { remember(md, h.html); finalizeMessage(aid, h.html); }, function () { setPlainText(aid, md); });
    if (spoken && !W.voiceOff) speakThen(spoken);
  }
  function songAsk(wav) {
    songSays("Finding the song\u2026");
    api("/media/song", { audio_b64: b64Bytes(wav), format: "wav" }, { patient: true }).then(function (r) {
      return r.ok ? r.json() : detailText(r, "Couldn’t recognise a song right now.").then(function (t) { throw new Error(t); });
    }).then(function (j) {
      if (!j || !j.match) return songDone("Couldn’t recognise a song — try closer to the music.");
      songDone("");
      var title = String(j.title || "a song").replace(/[*_`\[\]]/g, ""), who = j.artist ? " by " + String(j.artist).replace(/[*_`\[\]]/g, "") : "";
      var said = "I’m hearing " + title + who + " right now. Want to know more, or should I find where to listen to it?";
      var md = "I’m hearing **" + title + "**" + who + " right now. Want to know more, or should I find where to listen to it?" +
               (/^https:\/\/[^\s()]+$/.test(String(j.url || "")) ? "\n\n[Open it in Shazam](" + j.url + ")" : "");
      addExchange("🎵 Identify a song", md, said);
    }).catch(function (e) { songDone(e && e.message && e.message !== "signed out" ? e.message : ""); });
  }
  function identifySong() {
    if (SONG.on) return;
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return note("This browser can’t listen for songs. Try Chrome, Edge or Safari.");
    SONG.on = true; if (typeof wakeStop === "function") wakeStop();                       // the song takes the microphone
    songSays("Listening\u2026 hold your device near the music.");
    var ctx = new Ctx();                                     // made in the tap, so the browser lets it run
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }).then(function (stream) {
      var src = ctx.createMediaStreamSource(stream), proc = ctx.createScriptProcessor(4096, 1, 1), chunks = [], got = 0, rate = ctx.sampleRate,
          need = rate * 8, ended = false;
      function end(ok) {
        if (ended) return; ended = true;
        try { proc.disconnect(); src.disconnect(); } catch (e) {}
        stream.getTracks().forEach(function (t) { t.stop(); });
        try { ctx.close(); } catch (e) {}
        if (ok) songAsk(songWav(chunks, rate)); else songDone("The microphone didn’t give Gink any sound. Check it, then try again.");
      }
      proc.onaudioprocess = function (e) {
        if (ended) return;
        var d = e.inputBuffer.getChannelData(0); chunks.push(new Float32Array(d)); got += d.length;
        if (got >= need) end(true);
      };
      src.connect(proc); proc.connect(ctx.destination);
      if (ctx.resume) ctx.resume();
      setTimeout(function () { end(got > rate * 2); }, 12000);
    }).catch(function (err) {
      try { ctx.close(); } catch (e) {}
      songDone(err && (err.name === "NotAllowedError" || err.name === "SecurityError")
               ? "Gink isn’t allowed to use the microphone. Allow it for this site in your browser, then try again."
               : "Gink couldn’t use the microphone.");
    });
  }

  var HANDLERS = {
    send: function (v) { send(String(v || "")); },
    voice_message: voiceMessage,
    publish_design: function (v) {                                       // the code viewer's Publish
      api("/sites/publish", { html: (v || {}).html || "", title: (v || {}).title || "" }).then(function (r) {
        if (!r.ok) return errorText(r).then(function (t) { cvPublished(null, t); });
        return r.json().then(function (j) { cvPublished(j.url); });
      }).catch(function () { cvPublished(null, "Couldn\u2019t reach Gink. Check your connection."); });
    },
    stop: function () { if (W.busy && W.busy.abort) W.busy.abort(); stopSpeaking(); },
    new_chat: function () { closeSub(); newChat(); },
    temporary: function (on) { W.tempMode = !!on; setTemporary(!!on); },
    select_session: function (id) { closeSub(); openSession(id); },
    item_done: function (id) {                       // a reminder's notification: Done
      var d = id && W.items[id]; if (d && !d.deleted) itemSet(id, Object.assign({}, d.payload, { done: true, fired: true }));
      var w = subWin("tasks"); if (w) tasksDraw(w);
    },
    tasks_load: function () { loadTasks(); },                          // scheduled tasks (0.1.161): the cards
    task_create: function (v) {
      var src = String((v && v.source) || "");
      if (!W.token) return taskResult(src, null, "Sign in to Gink to schedule tasks.");
      var body = {}; ["title", "task", "every", "at", "day", "date", "source", "notify_email"].forEach(function (k) { if (v[k] !== undefined) body[k] = v[k]; });
      taskCall("POST", "/tasks", body).then(function (t) { taskResult(src, t); sync(); if (!t.existing) offerTaskNotifications(); })
        .catch(function (err) { taskResult(src, null, err.message); });
    },
    task_action: function (v) {
      if (!v || !v.id || !W.token) return;
      var id = encodeURIComponent(v.id), a = v.action;
      var call = a === "delete" ? taskCall("DELETE", "/tasks/" + id) : a === "run" ? taskCall("POST", "/tasks/" + id + "/run", {}) :
                 taskCall("PATCH", "/tasks/" + id, { enabled: a === "resume" });
      call.then(function () {
        if (a === "run") taskSoon();
        ginkNotify({ id: "task-action", icon: "\u23f0", title: "Scheduled task", timeout: 3500, system: false,
                     body: a === "delete" ? "Deleted. Its results stay in its chat." : a === "run" ? "Running now \u2014 the result will be in its chat in a minute." :
                           a === "pause" ? "Paused." : "Resumed." });
      }).catch(function (err) { ginkNotify({ id: "task-action", icon: "\u23f0", title: "Scheduled task", body: err.message, timeout: 5000, system: false }); })
        .then(loadTasks);
    },
    task_open: function (v) { if (v && v.chat_id) openTaskChat(String(v.chat_id)); },
    artifact_tab: function (v) {                    // an artifact on its own: the sealed page (/artifact/frame) gets its HTML
      if (!v || typeof v.html !== "string") return;
      var w = window.open("/artifact/frame", "_blank");
      if (!w) return;
      var html = v.html, tries = 0, timer = setInterval(function () {
        if (++tries > 40) { clearInterval(timer); return; }
        try { w.postMessage({ type: "gink-artifact", html: html }, "*"); } catch (e) {}
      }, 150);
      window.addEventListener("message", function ready(e) {
        if (e.source === w && e.data && e.data.type === "gink-artifact-ready") {
          try { w.postMessage({ type: "gink-artifact", html: html }, "*"); } catch (x) {}
          clearInterval(timer); window.removeEventListener("message", ready);
        }
      });
    },
    delete_session: function (id) {
      var s = W.sessions[id]; if (!s) return;
      s.deleted = true; s.messages = []; touch(id); chatFilesForget(id); if (W.current === id) newChat(); refreshSidebar(); sync();
    },
    rename_session: function (v) { var s = v && W.sessions[v.id]; if (s) { s.title = String(v.title || "").slice(0, 80); touch(s.id); refreshSidebar(); sync(); } },
    pin_session: function (v) { var s = v && W.sessions[v.id]; if (s) { s.pinned = !!v.pinned; touch(s.id); refreshSidebar(); sync(); } },
    map_problem: function (why) { reportError("MapProblem", "vector map unavailable (" + String(why || "").slice(0, 160) + ")", ""); },
    chat_memory_open: function (id) { var s = W.sessions[id]; if (window.showChatMemory) showChatMemory(id, (s && s.memory) || {}); },
    chat_memory_forget: function (v) { var s = v && W.sessions[v.id]; if (s) { s.memory = chatMemoryForget(s.memory, v.index); touch(s.id); persist(); sync(); } },
    chat_memory_off: function (v) {
      var s = v && W.sessions[v.id]; if (!s) return;
      s.memory = v.off ? chatMemoryForget(s.memory, null) : (s.memory || {}); s.memory.off = !!v.off;
      touch(s.id); persist(); sync();
    },
    share_session: function (id) {
      var s = W.sessions[id]; if (!s) return;
      var msgs = (s.messages || []).map(function (m) { return { role: m.role, content: m.content }; });
      api("/share", { title: titleOf(s), messages: msgs }).then(function (r) {
        return r.ok ? r.json().then(function (j) { showShareLink(j.url, j.title); })
                    : errorText(r).then(function (t) { showShareLink("", t); });
      }).catch(function () { showShareLink("", "Can\u2019t reach the Gink server."); });
    },
    archive_session: function (v) {
      var s = v && W.sessions[v.id]; if (!s) return;
      s.archived = v.archived !== false; touch(s.id);
      if (s.archived && W.current === s.id) newChat();
      refreshSidebar(); sync();
    },
    branch: function (i) {
      var s = W.sessions[W.current]; if (!s) return;
      var id = uid();
      W.sessions[id] = { id: id, messages: s.messages.slice(0, Number(i) + 1), title: titleOf(s) + " (branch)", pinned: false, deleted: false, updated: now() };
      W.dirty[id] = true; persist(); openSession(id); sync();
    },
    export_session: function (id) {
      var s = W.sessions[id]; if (!s) return;
      download(titleOf(s).replace(/[^\w\- ]+/g, "").slice(0, 50) + ".md", "# " + titleOf(s) + "\n\n" + s.messages.map(function (m) {
        return (m.role === "user" ? "**You:** " : "**Gink:** ") + m.content; }).join("\n\n"), "text/markdown");
    },
    draft: function (v) {
      if (W.current) { var d = load("gink_drafts", {}); if (v) d[W.current] = String(v); else delete d[W.current]; save("gink_drafts", d); }
      else save("gink_draft_new", String(v || ""));
    },
    read_aloud: function (v) { if (v) readAloud(String(v)); },
    voice_note: function (v) { if (v && v.id && v.text) voiceNoteFor(String(v.id), String(v.text), true); },
    dictate: dictate,
    model: function (v, fromSync) { W.model = String(v || ""); LS.setItem("gink_model", W.model); setModels(W.models, W.model);
                                    if (!fromSync && W.model) queuePrefs("model", W.model); },
    feedback: function (v) { if (v && typeof v === "object") api("/feedback", Object.assign({}, v, { model: W.model })).catch(function () {}); },
    memory_undo: function (v) {                      // "Remembered" -> Undo
      if (!v) return;
      var job = v.replaced ? api("/memory/remember", { text: v.replaced }) : api("/memory/forget", { id: v.id });
      job.then(function (r) { return r.json(); }).then(function (j) {
        var all = W.memories || {}; delete all[v.id];
        if (v.replaced && j && j.id) all[j.id] = { text: j.text, created: Date.now() / 1000 };
        W.memories = all; save("gink_memories", all);
        if (typeof ginkNotify === "function") ginkNotify({ id: "mem-auto", title: "Undone", body: "Gink won\u2019t remember that.", icon: "\u21A9\uFE0F", timeout: 2500, system: false });
      }).catch(function () {});
    },
    policy_seen: function (d) { try { LS.setItem("gink_policy_seen", String(d || "").slice(0, 20)); } catch (e) {} },
    open_url: function (u) {
      u = String(u || "");
      if (/^https?:\/\//i.test(u)) window.open(u, "_blank", "noopener");
      else if (/^(mailto|tel|sms):/i.test(u)) location.href = u;                 // email, call, text: the device's app
      else if (/^gink:\/\/pro/i.test(u)) window.open(PRICING, "_blank", "noopener");  // "Upgrade to Gink Pro"
      else if (/^gink:\/\/chat\//i.test(u)) {                                       // the briefing's "Continue"
        var cid = decodeURIComponent(u.slice(12));
        if (W.sessions[cid] && !W.sessions[cid].deleted) { closeSub(); openSession(cid); } else note("That chat isn\u2019t here any more.", 3000);
      }
      else if (/^gink:\/\/file\//i.test(u)) HANDLERS.file_open(decodeURIComponent(u.slice(12)));   // a file card's link
      else if (/^gink:\/\/open\//i.test(u)) note("That file is on the computer you were working on: open it in the Gink app there.");
      else if (/^gink:/i.test(u)) note(DESKTOP_ONLY, 3000);
    },
    play_video: function (v) { var u = (v && (v.url || v)) || ""; if (/^https?:\/\//i.test(u)) window.open(u, "_blank", "noopener"); },
    save_code: function (v) { if (v && v.code != null) download(String(v.name || "code.txt"), String(v.code)); },
    // files Gink made or changed here: their cards open (download) and save them; pictures show their preview (0.1.170)
    file_open: function (name) { HANDLERS.file_save(name); },
    file_save: function (name) {
      fileData(String(name || "")).then(function (f) {
        if (!f) { setStatus("That file isn\u2019t in this browser any more."); setTimeout(function () { setStatus(""); }, 3000); return; }
        return downloadData(f.name, f.data);
      });
    },
    file_thumb: function (name) {
      fileData(String(name || "")).then(function (f) { if (f && /^data:image\//.test(f.data) && window.setFileThumb) setFileThumb(f.name, f.data); });
    },
    // an artifact as Word, PDF, Excel or PowerPoint (the viewer's "Download as ..."): made by Gink's server
    make_file: function (v) {
      if (!v || !v.format) return;
      setStatus("Making the file\u2026");
      api("/files/make", v).then(function (r) { return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); }); })
        .then(function (f) { setStatus(""); return downloadData(f.name, "data:" + f.mime + ";base64," + f.data); })
        .catch(function (e) { setStatus((e && e.message) || "Couldn\u2019t make the file."); setTimeout(function () { setStatus(""); }, 4000); });
    },
    open: function (what) { if (what === "genie") { window.open("/genie", "_blank"); return; }
      if (what === "pro") { window.open(PRICING, "_blank", "noopener"); return; }           // Settings > Plan > Upgrade
      if (what === "media") return openMedia();                                             // Media Studio (0.1.171)
      if (what === "tasks") return openTasks();                                             // Tasks & reminders (0.1.171)
      if (what === "settings") { openSettings("general"); pushSettings(); } else note(DESKTOP_ONLY, 3000); },
    menu: function (what) {                          // the + menu: everything works here too (0.1.171)
      if (what === "attach") return pickFiles();
      if (what === "briefing") return briefNow(false);
      if (what === "song") return identifySong();
      if (what === "news") { closeSub(); return send("What's the news today?"); }
      if (what === "newchat") return HANDLERS.new_chat();
      HANDLERS.open(what);
    },
    projects_open: PROJECT_HANDLERS.projects_open, project_create: PROJECT_HANDLERS.project_create,
    project_update: PROJECT_HANDLERS.project_update, project_delete: PROJECT_HANDLERS.project_delete,
    project_files_add: PROJECT_HANDLERS.project_files_add, project_file_data: PROJECT_HANDLERS.project_file_data,
    project_text_add: PROJECT_HANDLERS.project_text_add, project_file_remove: PROJECT_HANDLERS.project_file_remove,
    project_file_view: PROJECT_HANDLERS.project_file_view, project_chat: PROJECT_HANDLERS.project_chat,
    chat_project: PROJECT_HANDLERS.chat_project,
    setting: function (v) {
      if (!v || !v.key) return;
      if (v.key === "app_lock") {                     // Lock Gink: a passkey proves it works (and that it's you) first
        return passkeyCheck().then(function () {
          W.prefs.app_lock = !!v.value; save("gink_prefs", W.prefs); lockMark();
          settingsToast(v.value ? "Gink now locks in this browser. Unlock with your passkey." : "Lock Gink is off in this browser.");
        }, function (e) { settingsToast(e.message || "Not changed.", "err"); }).then(function () { pushSettings(); });
      }
      W.prefs[v.key] = v.value; save("gink_prefs", W.prefs);
      if (/^(text_size|chat_width|follow_answer|code_wrap|spellcheck|run_code|notify_sound|quiet_on|quiet_from|quiet_to|voice_sounds|voice_captions|live_keep_watching|data_saver)$/.test(v.key))
        applyPagePrefs();                                                       // the page changes at once (0.1.167)
      if (v.key === "auto_delete" && v.value !== "never") {                     // old chats go now, and every few hours
        var gone = autoDelete();
        settingsToast("Chats untouched for " + v.value + " days are deleted on all your devices" + (gone ? " \u2014 " + gone + " just now." : ". Pinned chats stay."));
      }
      if (v.key === "people_on" && typeof peopleSetOn === "function") peopleSetOn(!!v.value && !W.care);
      if (PROFILE_KEYS.indexOf(v.key) >= 0) profileEdit(v.key, v.value);      // follows you to the apps too
      if (SYNCED_PREFS.indexOf(v.key) >= 0) queuePrefs(v.key, v.value);         // follows you to every device
      if (/^(theme|chat_font|motion)$/.test(v.key)) applyAppearance();
      if (v.key === "model") HANDLERS.model(v.value);
      if (v.key === "wake_enabled") { WK.blocked = false; if (v.value) wakeStart(); else { wakeStop(); wakeStatus("Off"); } }
      if (v.key === "notify_system" && v.value) {        // the browser asks first; a "no" there is the browser's to change
        try {
          if (window.Notification && Notification.permission === "default") {
            var asked = Notification.requestPermission(function () { pushSettings(); });      // older Safari: a callback
            if (asked && asked.then) asked.then(function () { pushSettings(); });
          }
        } catch (e) {}
        try { if (window.Notification && Notification.permission === "denied") settingsToast("Your browser blocks Gink\u2019s notifications: allow them in the site\u2019s settings (the icon by the address).", "err"); } catch (e) {}
      }
      pushSettings();
    },
    settings_action: function (v) {
      var name = v && v.name;
      if (name === "refresh" && v.value === "account") loadAccountInfo();
      if (name === "refresh") return (v.value === "account" ? loadDevices() : v.value === "connected" ? loadConnected()
                                      : v.value === "usage" ? loadUsage() : v.value === "help" ? loadHelp() : v.value === "storage" ? loadStorage()
                                      : v.value === "privacy" ? loadLockdown() : v.value === "family" ? loadFamily()
                                      : v.value === "memory" ? loadMemory()
                                      : v.value === "workspace" ? loadOrg() : v.value === "schedules" ? loadSchedules() : pushSettings({}, W.info));
      if (name === "memory_import") return importMemories(v.value);
      // Gink's memory (0.1.167): add, edit, forget -- on the account, so every device gets it
      if (name === "memory_add") {
        return api("/memory/remember", { text: String(v.value || "").slice(0, 300) }).then(function (r) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (!r.ok) throw new Error(j.detail || "That didn\u2019t work. Please try again.");
            var all = W.memories || {};
            Object.keys(all).forEach(function (id) { if (j.replaced && all[id].text === j.replaced) delete all[id]; });
            all[j.id] = { text: j.text, created: now() }; W.memories = all; save("gink_memories", all);
            settingsToast(j.replaced ? "Updated in memory." : "Added to memory."); pushSettings({}, W.info);
          });
        }).catch(function (err) { settingsToast(err.message, "err"); });
      }
      if (name === "memory_edit") {
        var me = {}; try { me = JSON.parse(v.value || "{}"); } catch (e) { return; }
        return api("/memory/edit", { id: me.id, text: String(me.text || "").slice(0, 300) }).then(function (r) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (!r.ok) throw new Error(j.detail || "That didn\u2019t work. Please try again.");
            var all = W.memories || {}; if (all[me.id]) all[me.id].text = j.text; W.memories = all; save("gink_memories", all);
            pushSettings({}, W.info);
          });
        }).catch(function (err) { settingsToast(err.message, "err"); pushSettings({}, W.info); });
      }
      if (name === "forget_memory" && v.value) {
        return api("/memory/forget", { id: v.value }).then(function () {
          var all = W.memories || {}; delete all[v.value]; W.memories = all; save("gink_memories", all); pushSettings({}, W.info);
        }).catch(function () {});
      }
      if (name === "forget_all") {
        var ids = Object.keys(W.memories || {});
        return Promise.all(ids.map(function (id) { return api("/memory/forget", { id: id }).catch(function () {}); })).then(function () {
          W.memories = {}; save("gink_memories", {}); settingsToast("Forgot " + ids.length + (ids.length === 1 ? " thing." : " things.")); pushSettings({}, W.info);
        });
      }
      if (name === "save_about_me") {
        W.prefs.about_me = String(v.value || "").slice(0, 2000); save("gink_prefs", W.prefs);
        queuePrefs("about_me", W.prefs.about_me); pushSettings({}, W.info);
        return settingsToast("Saved \u2014 Gink will keep it in mind in every chat.");
      }
      if (name === "receipt" && v.value) {                // Settings > Billing: a payment's receipt (an HTML page)
        return fetch("/billing/receipt/" + encodeURIComponent(v.value), { headers: { Authorization: "Bearer " + W.token } }).then(function (r) {
          if (!r.ok) throw new Error("Couldn\u2019t get the receipt.");
          return r.blob().then(function (b) {
            var a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "gink-receipt-" + String(v.value).slice(0, 24) + ".html";
            document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
            settingsToast("Your receipt is downloading.");
          });
        }).catch(function (err) { settingsToast(err.message, "err"); });
      }
      if (name === "delete_all_shared") {
        return api("/shared").then(function (r) { return r.ok ? r.json() : { links: [] }; }).then(function (j) {
          var list = j.links || j.shared || [];
          return Promise.all(list.map(function (x) { return fetch("/shared/" + encodeURIComponent(x.id), { method: "DELETE", headers: { Authorization: "Bearer " + W.token } }); }))
            .then(function () { settingsToast("Deleted " + list.length + (list.length === 1 ? " link" : " links") + ": they no longer work."); loadLockdown(); });
        }).catch(function () { settingsToast("Couldn\u2019t delete them right now.", "err"); });
      }
      if (name === "disconnect_all") {
        return api("/connected").then(function (r) { return r.ok ? r.json() : { services: [] }; }).then(function (j) {
          return Promise.all((j.services || []).filter(function (s) { return s.connected; }).map(function (s) {
            return fetch("/connected/" + encodeURIComponent(s.id), { method: "DELETE", headers: { Authorization: "Bearer " + W.token } }); }));
        }).then(function () { settingsToast("Disconnected. Gink can no longer use them."); loadConnected(); });
      }
      if (name === "sync_again") {                         // Settings > Sync: everything from the account again
        W.since = 0; LS.setItem("gink_since", "0"); sync();
        return settingsToast("Downloading everything from your account again\u2026");
      }
      if (name === "reset_settings") {                     // every setting back to how it started (the synced ones everywhere)
        var keep = {}; ["app_lock", "app_lock_after", "people_on", "voice", "voice_intro_seen"].forEach(function (k) { if (k in W.prefs) keep[k] = W.prefs[k]; });
        var fresh = { theme: "system", chat_font: "sans", motion: "system", read_aloud: false, reply_language: "auto", style_base: "default",
                      style_warmth: "default", style_enthusiasm: "default", style_emoji: "default", style_headers: "default", text_size: "default",
                      chat_width: "default", spellcheck: true, notify_sound: false, open_with: "new", follow_answer: true, code_wrap: false,
                      notify_answers: true, notify_tasks: true, quiet_on: false, quiet_from: "22:00", quiet_to: "07:00", voice_sounds: true,
                      voice_captions: true, auto_delete: "never", read_links: true, watch_videos: true, maps: true, artifacts: true, run_code: true,
                      chat_memory: true, units: "auto", temp_unit: "auto", time_format: "auto", briefing_days: "every", briefing_weather: true,
                      briefing_plans: true, briefing_news: true, web_search: true, use_memory: true, memory_suggest: true, memory_sensitive: false,
                      location_metadata: true, video_suggestions: true, notify_reminders: true, agent_confirm: true, send_key: "enter",
                      briefing_enabled: true, briefing_speak: true, wake_followup: true, effort: "medium" };
        W.prefs = Object.assign({}, fresh, keep); save("gink_prefs", W.prefs);
        Object.keys(fresh).forEach(function (k) { if (SYNCED_PREFS.indexOf(k) >= 0) queuePrefs(k, fresh[k]); });
        applyAppearance(); applyPagePrefs(); pushSettings({}, W.info);
        return settingsToast("Settings are back to how they started.");
      }
      if (name === "check_updates") return settingsToast("Gink on the web is always the newest version.");
      if (name === "copy_text") return settingsToast("Select the text and copy it (Cmd/Ctrl+C).", "err");
      if (name === "org_rename") return orgCall("PUT", "/org/settings", { name: String(v.value || "").trim() }, "Renamed.");
      if (name === "org_admin") {
        var oa = {}; try { oa = JSON.parse(v.value || "{}"); } catch (e) { return; }
        return orgCall("POST", "/org/admin", { email: oa.email || "", admin: !!oa.admin }, oa.admin ? "They\u2019re an admin now." : "They\u2019re a member now.");
      }
      if (name === "tsk_save") {                           // Scheduled tasks > Edit
        var tv2 = {}; try { tv2 = JSON.parse(v.value || "{}"); } catch (e) { return; }
        var tid = tv2.id; delete tv2.id;
        if (!tid || !String(tv2.task || "").trim()) return settingsToast("Write the task first.", "err");
        return taskCall("PATCH", "/tasks/" + encodeURIComponent(tid), tv2).then(function () { settingsToast("Saved."); loadSchedules(); })
          .catch(function (err) { settingsToast(err.message, "err"); loadSchedules(); });
      }
      if (name === "memory_import_copy") return settingsToast("Select the prompt and copy it (Cmd/Ctrl+C).", "err");   // the browser couldn't copy
      if (name === "people_delete") {                   // People: everything kept in this browser
        if (typeof peopleDeleteAll === "function") peopleDeleteAll();
        return settingsToast("People data deleted from this browser.");
      }
      if (name === "export_server") {                  // everything on the server, as a ZIP
        settingsToast("Preparing your data\u2026");
        return fetch("/account/export.zip", { headers: placeHeaders({ Authorization: "Bearer " + W.token }) }).then(function (r) {
          if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(j.detail || "Couldn\u2019t download your data."); });
          return r.blob().then(function (bl) {
            var a = document.createElement("a"); a.href = URL.createObjectURL(bl); a.download = "gink-data.zip";
            document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
            settingsToast("Your data is downloading.");
          });
        }).catch(function (err) { settingsToast(err.message); });
      }
      if (name === "tsk_add") {                         // Scheduled tasks (0.1.161)
        var tv = {}; try { tv = JSON.parse(v.value || "{}"); } catch (e) { return; }
        if (!String(tv.task || "").trim()) return settingsToast("Write the task first.");
        return taskCall("POST", "/tasks", tv).then(function () { settingsToast("Scheduled. Its results will be in its own chat."); loadSchedules(); sync(); offerTaskNotifications(); })
          .catch(function (err) { settingsToast(err.message); });
      }
      if (name === "tsk_pause" || name === "tsk_resume") {
        return taskCall("PATCH", "/tasks/" + encodeURIComponent(v.value), { enabled: name === "tsk_resume" })
          .then(function () { settingsToast(name === "tsk_pause" ? "Paused." : "Resumed."); loadSchedules(); }).catch(function (err) { settingsToast(err.message); });
      }
      if (name === "tsk_run") {
        return taskCall("POST", "/tasks/" + encodeURIComponent(v.value) + "/run", {})
          .then(function () { settingsToast("Running now \u2014 the result will be in its chat in a minute."); loadSchedules(); taskSoon(); })
          .catch(function (err) { settingsToast(err.message); });
      }
      if (name === "tsk_delete") {
        return taskCall("DELETE", "/tasks/" + encodeURIComponent(v.value)).then(function () { settingsToast("Deleted. Its results stay in its chat."); loadSchedules(); })
          .catch(function (err) { settingsToast(err.message); });
      }
      if (name === "tsk_open") { if (typeof closeSettings === "function") closeSettings(); return openTaskChat(String(v.value || "")); }
      if (name === "sch_add") {
        var sv = {}; try { sv = JSON.parse(v.value || "{}"); } catch (e) { return; }
        if (!String(sv.input || "").trim()) return settingsToast("Write the task first.");
        return schCall("POST", "/dev/schedules", { input: sv.input.trim(), every: sv.every || "daily", at: sv.at || "08:00",
                                                   notify_email: !!sv.notify_email }, "Scheduled.");
      }
      if (name === "sch_pause") return schCall("PATCH", "/dev/schedules/" + encodeURIComponent(v.value), { enabled: false }, "Paused.");
      if (name === "sch_resume") return schCall("PATCH", "/dev/schedules/" + encodeURIComponent(v.value), { enabled: true }, "Resumed.");
      if (name === "sch_delete") return schCall("DELETE", "/dev/schedules/" + encodeURIComponent(v.value), null, "Deleted.");
      if (name === "org_create") return orgCall("POST", "/org", { name: String(v.value || "").trim() }, "Workspace created.");
      if (name === "org_invite") return orgCall("POST", "/org/invite", { email: String(v.value || "").trim() }, "Invitation sent.");
      if (name === "org_accept") return orgCall("POST", "/org/respond", { accept: true }, "You joined the workspace.");
      if (name === "org_decline") return orgCall("POST", "/org/respond", { accept: false }, "Declined.");
      if (name === "org_leave") return orgCall("POST", "/org/leave", {}, "You left the workspace.");
      if (name === "org_remove") return orgCall("POST", "/org/remove", { email: v.value || "" }, "Removed.");
      if (name === "org_instructions") return orgCall("PUT", "/org/settings", { instructions: String(v.value || "") }, "Saved.");
      if (name === "org_usage") {                       // a CSV (no chats) for the admin's reports
        return fetch("/org/usage.csv?days=30", { headers: { Authorization: "Bearer " + W.token } }).then(function (r) {
          if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(j.detail || "Couldn\u2019t get the usage."); });
          return r.blob().then(function (b) {
            var a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "gink-workspace-usage.csv";
            document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
            settingsToast("Usage saved as a file.");
          });
        }).catch(function (err) { settingsToast(err.message); });
      }
      if (name === "org_safety") {                       // counts only (never words): healthcare mode's safety report
        return fetch("/org/safety.csv?days=30", { headers: { Authorization: "Bearer " + W.token } }).then(function (r) {
          if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(j.detail || "Couldn\u2019t get the safety report."); });
          return r.blob().then(function (b) {
            var a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "gink-workspace-safety.csv";
            document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
            settingsToast("Safety report saved as a file.");
          });
        }).catch(function (err) { settingsToast(err.message); });
      }
      if (name === "org_delete") return orgCall("POST", "/org/delete", { confirm: String(v.value || "").trim() }, "Workspace deleted.");
      if (name === "org_set") {
        var os_ = {}; try { os_ = JSON.parse(v.value || "{}"); } catch (e) { return; }
        var ob = {}; ob[os_.key] = os_.value;
        return orgCall("PUT", "/org/settings", ob, "Saved.");
      }
      if (name === "training_on") return setTraining(true, false, "Thank you \u2014 your Gink Genie sessions will help train Gink.");
      if (name === "training_off") return setTraining(false, false, "Stopped sharing.");
      if (name === "training_delete") return setTraining(false, true, "Stopped, and deleted what you shared.");
      if (name === "family_birth_year") return familyCall("/account/age", { birth_year: String(v.value || "").trim() }, "Saved.");
      if (name === "family_invite") return familyCall("/family/invite", { teen: String(v.value || "").trim() }, "Invitation sent. It applies once they accept.");
      if (name === "family_accept") return familyCall("/family/respond", { accept: true }, "Linked.");
      if (name === "family_decline") return familyCall("/family/respond", { accept: false }, "Declined.");
      if (name === "family_unlink") return familyCall("/family/unlink", v.value ? { teen: v.value } : {}, "Unlinked.");
      if (name === "family_set") {
        var fs = {}; try { fs = JSON.parse(v.value || "{}"); } catch (e) { return; }
        var ctl = {}; ctl[fs.key] = fs.value;
        if (String(fs.key || "").indexOf("quiet") === 0 && fs.tz) ctl.tz = fs.tz;
        return familyCall("/family/controls", { teen: fs.teen, controls: ctl }, "Saved.", "PUT");
      }
      if (name === "phone_send") {
        var num = String(v.value || "").trim();
        return api("/account/phone/send", { phone: num }).then(function (r) {
          if (!r.ok) return errorText(r).then(settingsToast);
          W.phonePending = num; settingsToast("Code sent by SMS."); loadDevices();
        });
      }
      if (name === "phone_verify") {
        return api("/account/phone/verify", { phone: W.phonePending || "", code: String(v.value || "").trim() }).then(function (r) {
          if (!r.ok) return errorText(r).then(settingsToast);
          W.phonePending = ""; settingsToast("Phone number added."); loadDevices();
        });
      }
      if (name === "phone_remove") {
        return fetch("/account/phone", { method: "DELETE", headers: { Authorization: "Bearer " + W.token } }).then(function (r) {
          if (!r.ok) return errorText(r).then(settingsToast);
          settingsToast("Phone number removed."); loadDevices();
        });
      }
      if (name === "passkey_add") {
        if (!WA.supported()) return settingsToast("This browser doesn\u2019t support passkeys.");
        return api("/account/passkeys/register/begin", {}).then(function (r) { return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); }); })
          .then(WA.create).then(function (cred) { return api("/account/passkeys/register/finish", { credential: cred }); })
          .then(function (r) { return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); }); })
          .then(function () { settingsToast("Passkey added. Next time, choose \u201cSign in with a passkey\u201d."); loadDevices(); })
          .catch(function (e) { settingsToast(WA.cancelled(e) ? "Cancelled." : e.message); });
      }
      if (name === "passkey_remove" && v.value) {
        return fetch("/account/passkeys/" + encodeURIComponent(v.value), { method: "DELETE", headers: { Authorization: "Bearer " + W.token } })
          .then(function () { settingsToast("Passkey removed."); loadDevices(); });
      }
      if (name === "add_prompt") {
        var text = String(v.value || "").trim(), list = myPrompts();
        var problem = !text ? "Write the prompt first." : text.length > 2000 ? "A prompt can be up to 2000 characters."
                    : list.some(function (x) { return x.text === text; }) ? "You already have this prompt."
                    : list.length >= 50 ? "You can keep up to 50 prompts. Delete one first." : "";
        if (problem) return settingsToast(problem, "error");
        list.push({ id: uid().slice(0, 10), text: text }); savePrompts(list);
        settingsToast("Added. Type / in a message to use it."); return pushSettings();
      }
      if (name === "delete_prompt") { savePrompts(myPrompts().filter(function (x) { return x.id !== v.value; })); return pushSettings(); }
      if (name === "delete_shared" && v.value) {
        return fetch("/shared/" + encodeURIComponent(v.value), { method: "DELETE", headers: { Authorization: "Bearer " + W.token } })
          .then(function () { settingsToast("Link deleted: it no longer works."); loadLockdown(); });
      }
      if (name === "unarchive_chat" && v.value && W.sessions[v.value]) {
        W.sessions[v.value].archived = false; touch(v.value); refreshSidebar(); sync(); settingsToast("Back in Recents."); return loadLockdown();
      }
      if (name === "archive_all") {
        var n = 0;
        Object.keys(W.sessions).forEach(function (k) { var x = W.sessions[k]; if (!x.deleted && !x.archived && (x.messages || []).length) { x.archived = true; touch(k); n++; } });
        if (W.sessions[W.current] && W.sessions[W.current].archived) newChat();
        refreshSidebar(); sync(); settingsToast("Archived " + n + " chat" + (n === 1 ? "" : "s") + "."); return loadLockdown();
      }
      if (name === "lockdown_on" || name === "lockdown_off") {
        return api("/account/lockdown", { on: name === "lockdown_on" }).then(function () {
          settingsToast(name === "lockdown_on" ? "Lockdown mode is on." : "Lockdown mode is off."); loadLockdown(); });
      }
      if (name === "upgrade") { window.open(PRICING, "_blank", "noopener"); return; }
      if (name === "people_open") { if (window.closeSettings) closeSettings(); if (window.openPeople) openPeople(); return; }
      if (name === "save_instructions") {
        W.prefs.instructions = String(v.value || "").slice(0, 2000); save("gink_prefs", W.prefs);
        queuePrefs("instructions", W.prefs.instructions); pushSettings();
        return settingsToast("Instructions saved \u2014 Gink will follow them in every chat, on all your devices.");
      }
      if (name === "open_url" && v.value) return HANDLERS.open_url(v.value);
      if (name === "sync_now") { sync(); return settingsToast("Syncing your chats\u2026"); }
      if (name === "export") {                                   // chats, prompts and settings from this browser, as a file
        var data = { exported: new Date().toISOString(), email: W.email, prefs: W.prefs, prompts: myPrompts(),
                     chats: Object.keys(W.sessions).map(function (k) { return W.sessions[k]; })
                       .filter(function (c) { return !c.deleted && !c.temporary; }) };
        var a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
        a.download = "gink-export-" + new Date().toISOString().slice(0, 10) + ".json";
        document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
        return settingsToast("Your data was saved as a file.");
      }
      if (name === "delete_chats") {
        // Settings already asked "Delete all chats?" (confirmDanger)
        Object.keys(W.sessions).forEach(function (k) { var c = W.sessions[k]; if (!c.temporary) { c.deleted = true; c.messages = []; touch(k); } });
        chatFilesForget(); refreshSidebar(); newChat(); sync();
        return settingsToast("All chats deleted.");
      }
      if (name === "delete_account") {
        // Settings already asked for DELETE to be typed (confirmDanger)
        return api("/account/delete", { confirm: "DELETE" }).then(function (r) {
          if (!r.ok) return errorText(r).then(function (t) { settingsToast(t, "err"); });
          ["gink_sessions", "gink_dirty", "gink_prompts", "gink_prefs", "gink_since", "gink_prefs_seen", "gink_projects",
           "gink_pdirty", "gink_projects_partial", "gink_memories", "gink_profile", "gink_items", "gink_idirty", "gink_briefing_last"]
            .forEach(function (k) { LS.removeItem(k); });
          W.sessions = {}; W.dirty = {}; W.projects = {}; W.pdirty = {}; chatFilesForget();
          signOut("Your account was deleted.");
        });
      }
      if (name === "log_out" || name === "logout") {             // end this browser's session on the server too
        return api("/auth/logout", {}, { noLogout: true }).catch(function () {}).then(function () { signOut(""); });
      }
      if (name === "revoke_session" && v.value) {
        return fetch("/account/sessions/" + encodeURIComponent(v.value), { method: "DELETE", headers: { Authorization: "Bearer " + W.token } })
          .then(function () { settingsToast("That device is signed out."); loadDevices(); });
      }
      if (name === "twofa_setup") return twofaPost("/account/2fa/setup", {}, function (j) { W.twofa = { setup: j }; loadDevices(); });
      if (name === "twofa_enable") return twofaPost("/account/2fa/enable", { code: String(v.value || "").trim() }, function (j) {
        W.twofa = { codes: j.recovery_codes || [] }; settingsToast("Two-step verification is on."); loadDevices(); });
      if (name === "twofa_disable") return twofaPost("/account/2fa/disable", { code: String(v.value || "").trim() }, function () {
        W.twofa = {}; settingsToast("Two-step verification is off."); loadDevices(); });
      if (name === "twofa_cancel" || name === "twofa_done") { W.twofa = {}; return loadDevices(); }
      if (name === "connect_app" && v.value) return connectApp(String(v.value));
      if (name === "disconnect_app" && v.value) {
        return fetch("/connected/" + encodeURIComponent(v.value), { method: "DELETE", headers: { Authorization: "Bearer " + W.token } })
          .then(function () { settingsToast("Disconnected. Gink can no longer use it."); loadConnected(); });
      }
      if (name === "delete_site" && v.value) {
        return fetch("/sites/" + encodeURIComponent(v.value), { method: "DELETE", headers: { Authorization: "Bearer " + W.token } })
          .then(function () { settingsToast("Website deleted."); loadDevices(); });
      }
      if (name === "sign_out_others") {
        return api("/account/sessions/sign-out-others", {}).then(function () { settingsToast("All your other devices are signed out."); loadDevices(); });
      }
      // ---- the rows that were only in the apps, on the web too (0.1.171)
      if (name === "test_notify") {                     // Notifications > Test notification: one now, even with Gink in front
        if (!window.Notification) return settingsToast("This browser can’t show notifications.", "err");
        var shown = false, show = function () {
          if (shown) return; shown = true; pushSettings();
          if (Notification.permission !== "granted")
            return settingsToast("Your browser blocks Gink’s notifications: allow them in the site’s settings (the icon by the address).", "err");
          if (window.ginkSystemNotify({ id: "test", title: "Notifications work", body: "This is how Gink\u2019s notifications look on this device.", force: true }))
            settingsToast("Sent to your browser \u2713");
          else settingsToast("This browser shows Gink\u2019s notifications only in the page. Install Gink on your phone for its own.", "err");
        };
        if (Notification.permission !== "default") return show();
        try { var asked = Notification.requestPermission(show); if (asked && asked.then) asked.then(show, show); } catch (e) { show(); }
        return;
      }
      if (name === "test_voice") {                      // Voice > Natural voice: Test
        settingsToast("Testing the natural voice…");
        return api("/voice/speak", { text: "Hi! This is how I sound.", persona: W.prefs.voice || "Female (Jenny)" }).then(function (r) {
          if (!r.ok) return detailText(r, "the voice service didn’t answer").then(function (t) { settingsToast("Natural voice not working: " + t, "err"); });
          return r.json().then(function (j) {
            if (audio) { audio.pause(); audio = null; }
            audio = new Audio("data:" + (j.mime_type || "audio/wav") + ";base64," + j.audio_b64);
            var played = audio.play(); if (played && played.catch) played.catch(function () {});
            settingsToast("The natural voice works ✓");
          });
        }).catch(function () { settingsToast("Natural voice not working: Gink’s server can’t be reached.", "err"); });
      }
      if (name === "set_photo" || name === "remove_photo") {   // Account > Profile photo: follows you to the apps too
        var setPhoto = function (photo) {
          W.profile.payload = Object.assign({}, W.profile.payload, { photo: photo }); W.profile.updated = now(); W.profile.dirty = true;
          save("gink_profile", W.profile); applyProfile(); sync(); pushSettings({}, W.info);
        };
        if (name === "remove_photo") { setPhoto(""); return settingsToast("Profile photo removed."); }
        if (!/^data:image\/(png|jpe?g|webp);base64,/.test(String(v.value || ""))) return settingsToast("Use a PNG, JPEG or WebP photo.", "err");
        return imageScaled(String(v.value), 256, "image/jpeg", 0.86, true).then(function (jpeg) { setPhoto(jpeg); settingsToast("Profile photo updated."); },
          function () { settingsToast("That file isn’t a photo Gink can read (use PNG, JPEG or WebP).", "err"); });
      }
      if (name === "save_city" || name === "detect_location") {   // Location > City, and Use my approximate location
        var useCity = function (label, said) {
          W.prefs.briefing_city = label; if (label) W.prefs.use_location = true; save("gink_prefs", W.prefs);
          queuePrefs("briefing_city", label); pushSettings({}, W.info); settingsToast(said);
        };
        if (name === "detect_location") {
          settingsToast("Estimating your location…");
          return api("/geo/approx").then(function (r) {
            return r.ok ? r.json() : detailText(r, "Couldn’t estimate your location right now. Type your city instead.").then(function (t) { throw new Error(t); });
          }).then(function (p) {
            var label = p.name + (p.country && p.country !== p.name ? ", " + p.country : "");
            useCity(label, "Location set to " + label + ".");
          }).catch(function (e) { if (e && e.message !== "signed out") settingsToast(e.message, "err"); });
        }
        var q = String(v.value || "").replace(/\s+/g, " ").trim().slice(0, 120);
        if (!q) return useCity("", "Cleared — Gink uses your time zone for where you are.");
        return fetch("/geo/search?limit=1&q=" + encodeURIComponent(q)).then(function (r) { return r.ok ? r.json() : { places: [] }; }).then(function (j) {
          var p = (j.places || [])[0];
          if (!p) return settingsToast("Couldn’t find “" + q + "”. Check the spelling.", "err");
          var country = String(p.display || "").split(",").pop().trim(), label = p.name + (country && country !== p.name ? ", " + country : "");
          useCity(label, "Saved: " + label);
        }).catch(function () { settingsToast("Couldn’t look that up right now. Please try again.", "err"); });
      }
      if (name === "save_briefing_time") {              // Morning briefing > Time
        var bt = /^\s*(\d{1,2})[:.](\d{2})\s*$/.exec(String(v.value || ""));
        if (!bt || +bt[1] > 23 || +bt[2] > 59) return settingsToast("Use a 24-hour time like 07:30.", "err");
        W.prefs.briefing_time = ("0" + (+bt[1])).slice(-2) + ":" + bt[2]; save("gink_prefs", W.prefs);
        queuePrefs("briefing_time", W.prefs.briefing_time); pushSettings({}, W.info);
        return settingsToast("Briefing time saved.");
      }
      if (name === "brief_now") { if (typeof closeSettings === "function") closeSettings(); return briefNow(false); }
      settingsToast(DESKTOP_ONLY);
    },
    // + menu > Camera (the page has written the mode's request into the box). Phones: the system camera, through a
    // file input with `capture`. Computers: a small window with the live picture and a Take photo button.
    camera: function () {
      function attach(dataUrl) { HANDLERS.attach_data({ name: "photo-" + new Date().toISOString().slice(11, 19).replace(/:/g, "") + ".jpg", data: dataUrl }); }
      function shrink(source, w, h) {                          // at most 1,600 px on the long side, JPEG
        var k = Math.min(1, 1600 / Math.max(w, h)), c = document.createElement("canvas");
        c.width = Math.round(w * k); c.height = Math.round(h * k);
        c.getContext("2d").drawImage(source, 0, 0, c.width, c.height);
        return c.toDataURL("image/jpeg", 0.88);
      }
      function fromFile() {                                    // phones (and the fallback everywhere)
        var inp = document.createElement("input"); inp.type = "file"; inp.accept = "image/*"; inp.setAttribute("capture", "environment");
        inp.onchange = function () {
          var f = inp.files && inp.files[0]; if (!f) return;
          var img = new Image();
          img.onload = function () { attach(shrink(img, img.naturalWidth, img.naturalHeight)); URL.revokeObjectURL(img.src); };
          img.onerror = function () { setStatus("That photo couldn\u2019t be read. Please try again."); };
          img.src = URL.createObjectURL(f);
        };
        inp.click();
      }
      var phone = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || "");
      if (phone || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return fromFile();
      navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1920 } }, audio: false }).then(function (stream) {
        var back = document.createElement("div"); back.id = "cam-live";
        back.style.cssText = "position:fixed;top:0;right:0;bottom:0;left:0;z-index:500;background:rgba(0,0,0,.72);display:grid;place-items:center;padding:16px";
        var box = document.createElement("div"); box.style.cssText = "background:#111;border-radius:20px;padding:12px;max-width:min(760px,96vw);box-shadow:0 30px 80px rgba(0,0,0,.5)";
        var video = document.createElement("video"); video.autoplay = true; video.playsInline = true; video.muted = true; video.srcObject = stream;
        video.style.cssText = "display:block;max-width:100%;max-height:70vh;border-radius:12px;background:#000";
        var row = document.createElement("div"); row.style.cssText = "display:flex;gap:10px;justify-content:center;margin-top:12px";
        function close() { stream.getTracks().forEach(function (t) { t.stop(); }); back.remove(); document.removeEventListener("keydown", onKey); }
        function onKey(e) { if (e.key === "Escape") close(); if (e.key === "Enter" || e.key === " ") { e.preventDefault(); snap(); } }
        function snap() { if (!video.videoWidth) return; var d = shrink(video, video.videoWidth, video.videoHeight); close(); attach(d); }
        [["Cancel", close, "background:#2b2b2e;color:#fff"], ["Take photo", snap, "background:#A8F03C;color:#10200a;font-weight:700"]].forEach(function (x) {
          var btn = document.createElement("button"); btn.type = "button"; btn.textContent = x[0]; btn.onclick = x[1];
          btn.style.cssText = "border:0;border-radius:999px;padding:11px 22px;font:inherit;font-size:15px;cursor:pointer;" + x[2];
          row.appendChild(btn);
        });
        box.appendChild(video); box.appendChild(row); back.appendChild(box); document.body.appendChild(back);
        document.addEventListener("keydown", onKey);
      }).catch(function (err) {
        if (err && (err.name === "NotAllowedError" || err.name === "SecurityError"))
          setStatus("Gink isn\u2019t allowed to use the camera. Allow it for this site in your browser, or choose a photo instead.");
        fromFile();
      });
    },
    live_ask: function (v) {                         // Live camera: what the camera sees now + the question
      if (!v || !v.data) return;
      if (v.spoken) W.voiceReply = true;               // asked out loud: answered out loud (0.1.172)
      HANDLERS.attach_data({ name: v.name || "live.jpg", data: v.data });
      send(String(v.question || "What is this?")).then(function () { if (window.liveDone) window.liveDone(); },
                                                     function () { if (window.liveDone) window.liveDone(); });
    },
    attach_data: function (v) {
      if (!v || !v.data) return;
      var name = String(v.name || "file");
      if (/^data:image\/(jpeg|png|webp|gif);/.test(v.data)) { W.atts.push({ name: name, kind: "image", thumb: v.data, data_url: v.data }); showAtts(); return; }
      var slot = { name: name, kind: "text", loading: true, data: String(v.data).length <= CHAT_FILE_DATA_MAX ? v.data : "" };
      W.atts.push(slot); showAtts();
      readSlot(slot, { name: name, data: v.data });
    },
    // any file the page hands over as itself (0.1.173, the web): a big one goes up in parts, with its progress
    attach_file: function (v) {
      var file = v && v.file; if (!file) return;
      var name = String(v.name || file.name || "file");
      if (file.size > UP.max) { setStatus(name + " is over " + sizeWords(UP.max) + ", the most Gink takes in one file."); setTimeout(function () { setStatus(""); }, 6000); return; }
      if (!file.size) { setStatus(name + " is empty."); setTimeout(function () { setStatus(""); }, 4000); return; }
      var slot = { name: name, kind: "text", loading: true, data: "", note: "" };
      W.atts.push(slot); showAtts();
      if (file.size <= UP_WHOLE) {
        var fr = new FileReader();
        fr.onload = function () {
          slot.data = String(fr.result).length <= CHAT_FILE_DATA_MAX ? fr.result : "";
          readSlot(slot, { name: name, data: fr.result });
        };
        fr.onerror = function () { dropSlot(slot, "Gink couldn\u2019t open " + name + " here."); };
        fr.readAsDataURL(file);
        return;
      }
      uploadParts(file, name, function (at, size, secs) { slot.note = upNote(at, size, secs); showAtts(); }, slot)
        .then(function (id) { slot.upload_id = id; slot.note = "Reading\u2026"; showAtts(); readSlot(slot, { name: name, upload_id: id }); },
              function (e) {
                if (slot.cancelled) return;                     // removed while it went up: deleted already
                dropSlot(slot, (e && e.message && e.message !== "signed out") ? e.message : "Gink couldn\u2019t send " + name + ".");
              });
    },
    attach_video: function (v) {                    // the page took a few frames from a video (0.1.162)
      if (!v) return;
      var name = String(v.name || "video");
      if (v.error || !v.frames || !v.frames.length) {
        showAtts();
        setStatus(v.error === "slow" ? name + " took too long to open. Try a shorter clip."
                  : "Gink couldn\u2019t play " + name + " here (its format). Try an .mp4 video, or send a photo of what you want to show.");
        setTimeout(function () { setStatus(""); }, 5000);
        return;
      }
      var frames = v.frames.filter(function (f) { return f && /^data:image\/(jpeg|png|webp);base64,/.test(String(f.data || "")); }).slice(0, 5);
      W.atts.push({ name: name, kind: "video", thumb: frames[0].data, frames: frames, duration: Number(v.duration) || 0,
                    note: frames.length + " frames" + (v.duration ? " \u00b7 " + mmss(v.duration) : "") });
      showAtts();
    },
    remove_attachment: function (i) {
      var gone = W.atts.splice(Number(i), 1)[0];
      if (gone) {                                    // a big file going up stops, and what's up is deleted (0.1.175)
        gone.cancelled = true;
        if (gone.upload_id) api("/uploads/" + encodeURIComponent(gone.upload_id), undefined, { method: "DELETE" }).catch(function () {});
      }
      showAtts();
    },
    voice_start: function (v) {
      wakeStop();                                                   // the conversation takes the microphone
      if (v && v.voice) { W.prefs.voice = v.voice; save("gink_prefs", W.prefs); }
      V.on = true; V.muted = false; vListen();
    },
    voice_end: function () { vStop(); if (typeof wakeGlow === "function") wakeGlow("off"); setTimeout(wakeStart, 800); },   // then listen for "Hey Gink" again
    voice_mute: function (v) {
      V.muted = !!(v && v.muted);
      if (V.muted) { if (V.rec) { try { V.rec.abort(); } catch (e) {} } stopSpeaking(); voiceUiState("muted"); }
      else vListen();
    },
    voice_intro_seen: function () { W.prefs.voice_intro_seen = true; save("gink_prefs", W.prefs); setVoiceConfig({ intro_seen: true }); },
    voice_preview: function (v) {
      var key = v && v.key, p = voiceList().filter(function (x) { return x.key === key; })[0];
      speakThen("Hi, I'm " + (p ? p.name : "Gink") + ". " + (p ? p.desc : "") + ".", null, key);
    },
    voice_preview_stop: stopSpeaking
  };
  HANDLERS.file_thumb = function () {};
  // Error reports (Settings > Privacy > Send error reports): what broke and where in Gink's code -- never chats.
  var ERR = { sent: {}, n: 0 };
  function reportError(kind, message, stack) {
    if ((W.prefs || {}).send_errors === false || ERR.n >= 20) return;
    var key = kind + "|" + String(stack || "").slice(0, 300); if (ERR.sent[key]) return;
    ERR.sent[key] = 1; ERR.n++;
    try {
      fetch("/errors", { method: "POST", headers: { "Content-Type": "application/json" }, keepalive: true,
        body: JSON.stringify({ kind: kind || "Error", message: String(message || "").slice(0, 300), stack: String(stack || "").slice(0, 6000),
                               platform: "web", version: (window.GINK_VERSION || "?") }) }).catch(function () {});
    } catch (e) {}
  }
  window.addEventListener("error", function (e) {
    if (!e || !e.message) return;                                   // a picture that didn't load isn't a bug
    reportError((e.error && e.error.name) || "Error", e.message, (e.error && e.error.stack) || (e.filename + ":" + e.lineno));
  });
  window.addEventListener("unhandledrejection", function (e) {
    var r = e && e.reason; if (!r || (r.message === "signed out")) return;
    reportError(r.name || "UnhandledRejection", r.message || String(r), r.stack || "");
  });
  // Age and parental controls: the one-time birth-year question; a parent can turn voice off.
  var VOICE_EVENTS = { voice_toggle: 1, voice_start: 1, dictate: 1, read_aloud: 1, voice_preview: 1, voice_message: 1, voice_note: 1 };
  function checkFamily() {
    var json = function (r) { return r.ok ? r.json() : Promise.reject(); };
    api("/account/age").then(json).then(function (a) {
      if (a.blocked) return askBirthYear("Gink is for people 13 and older.", true);
      if (a.needed) askBirthYear();
      return api("/family").then(json).then(function (f) {
        var off = ((f && f.my_controls) || {}).voice === false;
        W.voiceOff = off ? "Voice is turned off in your parental controls." : "";
        if (off) { try { stopSpeaking(); wakeStop(); } catch (e) {} }
      });
    }).catch(function () {});
  }
  HANDLERS.birth_year = function (year) {
    api("/account/age", { birth_year: String(year || "") }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) { var m = j.detail || "That didn\u2019t work. Please try again."; return askBirthYear(m, /13 and older/.test(m)); }
        birthYearDone(); checkFamily();
      });
    }).catch(function () { askBirthYear("Couldn\u2019t save that \u2014 check your connection and try again."); });
  };
  var LOCKED_OK = { unlock: 1, lock_signout: 1, page_visibility: 1 };
  window.ginkEmit = function (type, value) {
    if (LK.locked && !LOCKED_OK[type]) return;                 // locked: nothing behind the lock can be used
    if (VOICE_EVENTS[type] && W.voiceOff) { settingsToast(W.voiceOff); return; }
    var h = HANDLERS[type];
    if (h) { try { h(value); } catch (e) { console.error("Gink web:", type, e); } }
  };

  // ---------------------------------------------------------------- Lock Gink in this browser (a passkey)
  // Settings > Privacy > Lock Gink: the page is covered when Gink opens and after you've been away, until one of YOUR
  // passkeys says it's you (Face ID, Touch ID, Windows Hello, your phone). Shared with Gink Genie and the console in
  // this browser (web_app/lock.js reads the same gink_prefs and gink_unlocked_at).
  var LK = { locked: false, away: null, busy: false };
  function lockAfterMs() { var v = String(W.prefs.app_lock_after || "1"); return v === "launch" ? null : (parseFloat(v) || 1) * 60000; }
  function lockMark() { try { LS.setItem("gink_unlocked_at", String(Date.now())); } catch (e) {} }
  function lockLast() { try { return parseFloat(LS.getItem("gink_unlocked_at") || "0") || 0; } catch (e) { return 0; } }
  function lockNow() {
    if (LK.locked || !W.token) return;
    LK.locked = true;
    if (typeof appLock === "function") appLock(true, { label: "a passkey", message: "Use Face ID, Touch ID, Windows Hello or your phone to open Gink." });
  }
  function passkeyCheck() {                                   // one of this account's passkeys, on this device
    if (!WA.supported()) return Promise.reject(new Error("This browser doesn\u2019t support passkeys."));
    return api("/account/passkeys/verify/begin", {}).then(function (r) { return r.ok ? r.json() : errorText(r).then(function (t) { throw new Error(t); }); })
      .then(function (b) { return WA.get(b.options).then(function (cred) { return api("/account/passkeys/verify/finish", { request_id: b.request_id, credential: cred }); }); })
      .then(function (r) { if (!r.ok) return errorText(r).then(function (t) { throw new Error(t); }); })
      .catch(function (e) { throw (e && (e.name === "NotAllowedError" || e.name === "AbortError")) ? new Error("Cancelled.") : e; });
  }
  setInterval(function () { if (!LK.locked && !document.hidden && W.token) lockMark(); }, 20000);
  HANDLERS.unlock = function () {
    if (LK.busy) return;
    LK.busy = true; appLock(true, { label: "a passkey", busy: true });
    passkeyCheck().then(function () { LK.locked = false; LK.away = null; lockMark(); appLock(false); },
                        function (e) { appLock(true, { label: "a passkey", message: e.message || "Not unlocked." }); })
      .then(function () { LK.busy = false; });
  };
  HANDLERS.lock_signout = function () { LK.locked = false; if (typeof appLock === "function") appLock(false); signOut(""); };
  HANDLERS.page_visibility = function (v) {
    if (v === "hidden") { if (!LK.locked) LK.away = Date.now(); return; }
    setTimeout(briefingTick, 1500);                 // back in the tab in the morning: the briefing, if it's due
    var after = lockAfterMs();
    if (W.prefs.app_lock && after !== null && LK.away && Date.now() - LK.away >= after) lockNow();
    LK.away = null;
  };

  // ---------------------------------------------------------------- start
  // Links into Settings (0.1.167): /app#settings opens it, /app#settings/usage (or /privacy, /memory...) at that
  // section, and /app#memory opens Gink's memory. Gink Genie, the developer console and Gink's website link here; the
  // hash goes away once it's used, so a reload doesn't open Settings again.
  function openFromLink() {
    var m = /^#(settings(?:\/([a-z_]+))?|memory)$/.exec(location.hash || "");
    if (!m) return;
    try { history.replaceState(null, "", location.pathname + location.search); } catch (e) { /* the hash stays */ }
    setTimeout(function () {
      if (m[1] === "memory") { openSettings("memory"); if (typeof openMemory === "function") openMemory(); }
      else openSettings(m[2] || "general");
    }, 300);
  }
  function start() {
    setVoiceConfig({ voices: voiceList(), voice: W.prefs.voice || "Female (Jenny)", intro_seen: !!W.prefs.voice_intro_seen });
    var first = (W.name || W.email || "Gink").split(/[\s@]/)[0];
    setUser(W.name || W.email || "Gink user", "", first);
    seedProfile();
    if (W.profile.updated) applyProfile();                         // the synced profile: name and photo
    setTimeout(function () { if (!W.voiceOff) wakeStart(); }, 1500);   // "Hey Gink", if it's on (and voice is allowed)
    applyAppearance();
    api("/ai/usage").then(function (r) { return r.ok ? r.json() : null; }).then(function (u) { if (u) W.plan = u.plan; }).catch(function () {});
    api("/ai/openai/v1/models").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      var ids = ((j && j.data) || []).map(function (m) { return m.id; }).filter(function (id) {
        return !/whisper|tts|guard|embed|orpheus|compound|allam|playai/i.test(id) && /^Gink /.test(niceModel(id)) && id !== "gink-search";
      });                                                       // Gink's models only (not the provider's raw list)
      W.models = ids.map(function (id) { return { id: id, name: niceModel(id), tier: "" }; });
      if (!W.model || ids.indexOf(W.model) < 0) W.model = ids[0] || "";
      setModels(W.models, W.model);
    }).catch(function () {});
    applyPagePrefs();
    var lastOne = W.prefs.open_with === "last" ? latestChat() : null;
    if (lastOne) openSession(lastOne.id); else newChat();
    sync();
    setTimeout(autoDelete, 20000); clearInterval(W.cleanTimer); W.cleanTimer = setInterval(autoDelete, 6 * 3600 * 1000);
    checkFamily();
    checkPolicies();                                 // "we've updated our privacy policy and terms", once per change
    checkStatus(); clearInterval(W.statusTimer); W.statusTimer = setInterval(checkStatus, 300000);
    checkCare();
    openFromLink();                                  // /app#settings/usage, /app#memory: straight to that part of Settings
    // Lock Gink: opened after time away -> covered until a passkey says it's you
    var lockAfter = lockAfterMs();
    if (W.prefs.app_lock && Date.now() - lockLast() > (lockAfter === null ? 60000 : lockAfter)) lockNow(); else lockMark();
    // People: faces grouped in THIS browser (IndexedDB); never uploaded
    if (typeof peopleSetOn === "function") { peopleSetOn(!!W.prefs.people_on && !W.care); peopleConfigure({ base: "/app/faces/", native: false }); }
    clearInterval(W.timer); W.tick = 0;           // every minute -- every three with Data saver (changes still go at once)
    W.timer = setInterval(function () { W.tick++; if (!dataSaver() || W.tick % 3 === 0) sync(); }, 60000);
    // 0.1.171: the morning briefing by itself (at the briefing time, or the first time Gink opens that morning, until noon)
    // and reminders that come due, while Gink is open in a tab
    setTimeout(briefingTick, 8000); clearInterval(W.briefTimer); W.briefTimer = setInterval(briefingTick, 60000);
    setTimeout(remindersTick, 5000); clearInterval(W.remTimer); W.remTimer = setInterval(remindersTick, 30000);
    var tasksItem = document.querySelector('#plus-menu [data-act="tasks"]');
    if (tasksItem) tasksItem.textContent = "\u2705 Tasks & reminders";
    setTimeout(keepOffline, 3000);                   // the page kept here: Gink opens without internet (0.1.173)
    window.ginkStarted = true;                       // signed in and ready (tests wait for it before opening a chat)
  }
  function keepOffline() {
    if (!("serviceWorker" in navigator) || !/^\/app\/?$/.test(location.pathname)) return;
    try { navigator.serviceWorker.register("/app/sw.js", { scope: "/app" }).catch(function () {}); } catch (e) {}
  }
  document.addEventListener("DOMContentLoaded", function () {
    wireSignIn();
    applyAppearance();
    if (!W.token) return showSignIn("");
    // offline or slow: Gink starts anyway, with what this browser has (0.1.173) -- only a sign-in that ended stops it
    api("/ai/usage", undefined, { retry: false, timeout: 8000 }).then(function () { start(); },
                                                                         function (e) { if (!e || e.message !== "signed out") start(); });
  });
})();
