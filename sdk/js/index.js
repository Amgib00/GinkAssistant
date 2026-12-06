// The Gink API for JavaScript and TypeScript (Node 18+, Deno, Bun and browsers: it only needs fetch).
//
//   import { Gink } from "gink-ai";
//   const gink = new Gink();                                  // apiKey or process.env.GINK_API_KEY
//   const it = await gink.interactions.create({ input: "Write report.md on solar energy in my country", environment: "remote" });
//   console.log(it.output_text, it.files_changed);
//   for await (const event of gink.interactions.stream({ input: "Add this year's numbers", previous_interaction_id: it.id }))
//     console.log(event.type, event.data);                     // live: step, status, done
//
// In a browser, never put your API key in a page anyone can open: call Gink from your own server.

export const DEFAULT_BASE_URL = "https://gink-server.onrender.com/v1";

export class GinkAPIError extends Error {
  constructor(message, status = 0, code = "") {
    super(message);
    this.name = "GinkAPIError";
    this.status = status;
    this.code = code;
  }
}

// The clock's offset from UTC, like "+01:00" (no time zone name, no region).
export function utcOffset() {
  const m = -new Date().getTimezoneOffset(), a = Math.abs(m);
  return (m >= 0 ? "+" : "-") + String(Math.floor(a / 60)).padStart(2, "0") + ":" + String(a % 60).padStart(2, "0");
}

// The machine's time zone and language (no location lookup): answers fit the user's own country.
// location: false (or GINK_LOCATION=off) -- like Settings > Privacy > "Location metadata" off: the clock only.
function placeHeaders(location) {
  if (location === undefined || location === null) location = !/^(off|0|false|no)$/i.test(env("GINK_LOCATION"));
  if (!location) return { "X-Gink-Location": "off", "X-Gink-UTC-Offset": utcOffset() };
  const h = {};
  try { const tz = Intl.DateTimeFormat().resolvedOptions().timeZone; if (tz) h["X-Gink-TZ"] = tz; } catch (e) { /* none */ }
  try { const loc = Intl.DateTimeFormat().resolvedOptions().locale; if (loc) h["X-Gink-Locale"] = loc; } catch (e) { /* none */ }
  return h;
}

function env(name) {
  try { return (typeof process !== "undefined" && process.env && process.env[name]) || ""; } catch (e) { return ""; }
}

// 0.1.173: the server restarting or waking up (502, 504, a 503 that isn't Gink's own JSON) -- worth trying again
function waking(res) {
  if (res.status === 502 || res.status === 504) return true;
  return res.status === 503 && !/json/.test(res.headers.get("content-type") || "") && res.headers.get("x-should-retry") !== "false";
}
const pause = (tries) => new Promise((r) => setTimeout(r, Math.min(20000, 800 * 2 ** Math.min(tries, 5)) * (0.75 + Math.random() * 0.5)));
function newKey() {
  if (globalThis.crypto && globalThis.crypto.randomUUID) return globalThis.crypto.randomUUID().replace(/-/g, "");
  return Date.now().toString(16) + Math.random().toString(16).slice(2) + Math.random().toString(16).slice(2);
}
// Server-sent events from a response: { event, data } for each one (comments and keep-alives skipped)
async function* sseEvents(res) {
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "", event = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buf += decoder.decode(value, { stream: true });
    let nl;
    while ((nl = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, nl).replace(/\r$/, "");
      buf = buf.slice(nl + 1);
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) { yield { event, data: line.slice(5).trim() }; event = ""; }
    }
  }
}
export const UPLOAD_PART = 1024 * 1024;                // a large file goes up in parts, starting at this size (0.1.173)...
export const UPLOAD_PART_MAX = 8 * 1024 * 1024;        // ...growing on a fast line up to this (0.1.175)
export const UPLOAD_OVER = 4 * 1024 * 1024;            // ...when it's bigger than this

export class Gink {
  // maxRetries / retryFor (ms), 0.1.173: a dropped connection or a server that is restarting is tried again by itself,
  // with an Idempotency-Key (the server does it once); chatStream() and interactions.stream() pick up where they stopped.
  constructor({ apiKey, baseURL, fetch: fetchImpl, location, maxRetries = 4, retryFor = 300000 } = {}) {
    this.maxRetries = maxRetries;
    this.retryFor = retryFor;
    this.location = location;                          // false: no location metadata (city/region), the clock only
    this.apiKey = apiKey || env("GINK_API_KEY");
    if (!this.apiKey) throw new GinkAPIError("No API key: pass { apiKey } or set GINK_API_KEY.", 401, "invalid_api_key");
    this.baseURL = (baseURL || env("GINK_BASE_URL") || DEFAULT_BASE_URL).replace(/\/+$/, "");
    this._fetch = fetchImpl || globalThis.fetch.bind(globalThis);
    this.interactions = new Interactions(this);
    this.environments = new Environments(this);
    this.schedules = new Schedules(this);
    this.tasks = new Tasks(this);
    this.memories = {                                  // what Gink remembers about you (the same as your apps)
      list: async () => (await this.request("GET", "/memories")).data || [],
      add: (text) => this.request("POST", "/memories", { json: { text } }),
      forget: (id) => this.request("DELETE", `/memories/${encodeURIComponent(id)}`),
      // new words for a memory (0.1.167), like editing it in Settings > Memory: it keeps its id
      update: (id, text) => this.request("PATCH", `/memories/${encodeURIComponent(id)}`, { json: { text: String(text) } }),
      suggest: async (text, { sensitive = false } = {}) =>
        (await this.request("POST", "/memories/suggest", { json: { text, sensitive } })).fact || null,
      // "Generate memory from chats": the lasting facts in a conversation (a messages list), at most 5, saved unless save: false
      generate: async (messages, { save = true, sensitive = false } = {}) =>
        (await this.request("POST", "/memories/generate", { json: { messages, save, sensitive } })).data || [],
      // "Import memory from other AI providers": ask your other assistant importPrompt(), then pass its answer to import()
      importPrompt: async () => (await this.request("GET", "/memories/import-prompt")).prompt || "",
      import: (text, { sensitive = false } = {}) => this.request("POST", "/memories/import", { json: { text: String(text), sensitive } }),
      // a conversation's OWN memory (0.1.166): what it's about, decided, made, still to do -- send system_message once older
      // messages no longer fit; pass the last memory back to update it from the newest messages (nothing is saved)
      forChat: (messages, { memory, title } = {}) =>
        this.request("POST", "/chat/memory", { json: Object.assign({ messages }, memory ? { memory } : {}, title ? { title } : {}) }),
    };
    this.workspace = {                                 // your workspace; admins: healthcare mode's safety report (counts only)
      get: () => this.request("GET", "/workspace"),
      safety: ({ days = 30 } = {}) => this.request("GET", `/workspace/safety?days=${encodeURIComponent(days)}`),
    };
    this.webhooks = {
      secret: async () => (await this.request("GET", "/webhooks/secret")).secret,
      rotate: async () => (await this.request("POST", "/webhooks/secret/rotate")).secret,
    };
    this.batches = {                                   // many chat requests at once, answered in the background (up to 100)
      // requests: prompts (strings), message lists, or { custom_id, body: {chat request} } items
      create: (requests, { name = "", model = "" } = {}) => this.request("POST", "/batches", { json: {
        requests: requests.map((r, i) => (r && r.body ? { custom_id: String(r.custom_id || `request-${i + 1}`), body: r.body }
          : { custom_id: `request-${i + 1}`, body: { messages: Array.isArray(r) ? r : [{ role: "user", content: String(r) }], ...(model ? { model } : {}) } })),
        ...(name ? { name } : {}) } }),
      get: (id) => this.request("GET", `/batches/${encodeURIComponent(id)}`),
      list: async () => (await this.request("GET", "/batches")).data || [],
      cancel: (id) => this.request("POST", `/batches/${encodeURIComponent(id)}/cancel`),
      // [{ custom_id, response | error }], one per request
      results: async (id) => (await (await this.request("GET", `/batches/${encodeURIComponent(id)}/results`, { raw: true })).text())
        .split("\n").filter((l) => l.trim()).map((l) => JSON.parse(l)),
      wait: async (id, { every = 2000, timeout = 3600000 } = {}) => {
        const start = Date.now();
        for (;;) {
          const b = await this.batches.get(id);
          if (["completed", "failed", "cancelled", "expired"].includes(b.status) || Date.now() - start > timeout) return b;
          await new Promise((r) => setTimeout(r, every));
        }
      },
    };
    this.audio = {                                     // voice messages in your own app
      // speech to text in any language: a Blob/File, or bytes (Uint8Array / ArrayBuffer) with a filename
      transcribe: async (audio, { filename = "speech.webm", language = "" } = {}) => {
        const form = new FormData();
        const blob = audio instanceof Blob ? audio : new Blob([audio]);
        form.append("file", blob, (audio && audio.name) || filename);
        if (language) form.append("language", language);
        return (await this.request("POST", "/audio/transcriptions", { body: form })).text || "";
      },
      // Gink's natural voice: an ArrayBuffer of WAV audio
      // format (0.1.172): "wav" (the default), "mp3", "opus" (a voice note, Ogg), "aac" or "flac"
      speech: async (text, { voice, speed, format } = {}) =>
        (await this.request("POST", "/audio/speech", { json: { input: String(text), ...(voice ? { voice } : {}), ...(speed ? { speed } : {}),
                                                               ...(format ? { response_format: format } : {}) }, raw: true })).arrayBuffer(),
    };
    const fileForm = (file, name, fields = {}) => {
      const blob = file instanceof Blob ? file : new Blob([file]);
      const form = new FormData();
      form.append("file", blob, name || (typeof File !== "undefined" && file instanceof File ? file.name : "file"));
      for (const [k, v] of Object.entries(fields)) if (v !== undefined && v !== null && v !== "") form.append(k, String(v));
      return form;
    };
    this.files = {                                     // files, read like attachments in Gink's apps (0.1.165)
      // -> { name, kind, text, characters, pages, slides, note, view } -- view: its parts numbered for edit()
      read: async (file, { name } = {}) => this.request("POST", "/files/read", { body: fileForm(file, name) }),
      // The file changed in its own format, its look kept (0.1.170): Word, Excel, PowerPoint, LibreOffice, CSV, text
      // and code, PDF and pictures. instruction: Gink's AI works out the changes (counts as a message); edits: the
      // changes themselves, made exactly with no AI -- [{ op: "replace", find, with }, { op: "set", at: "¶12" |
      // "Budget!B4" | "S2¶3" | "L40", text | value }, ...]. -> a file: { name, mime, size, data, edited, changes,
      // problems, summary, answer?, bytes(), blob() }
      edit: async (file, { instruction, edits, name, context } = {}) => withBytes(await this.request("POST", "/files/edit", {
        body: fileForm(file, name, { instruction, context, edits: edits == null ? undefined : JSON.stringify(edits) }),
      })),
      // A copy in another format: pdf, docx, pptx, md, txt, html (documents), xlsx, csv (tables), png, jpg, webp
      // (pictures; a picture can become a pdf too).
      convert: async (file, to, { name, sheet } = {}) =>
        withBytes(await this.request("POST", "/files/convert", { body: fileForm(file, name, { to, sheet }) })),
      // A new file: docx, pptx ("# Title", then a slide for each "## Heading"), pdf, md, html, txt or json from
      // Markdown content -- or xlsx, csv from rows (an array of arrays, the first one the headers).
      make: async (format, title, { content, rows } = {}) => withBytes(await this.request("POST", "/files/make", {
        json: { format: String(format), title: String(title), ...(content == null ? {} : { content: String(content) }), ...(rows == null ? {} : { rows }) },
      })),
    };
    const enc = encodeURIComponent;
    // Large files in parts (0.1.173): each part sent again by itself after a dropped connection, and an upload that
    // stopped carries on from what the server has. -> { id, size, received, complete } -- use it as upload_id.
    // Since 0.1.175 any file up to 2 GB: a File/Blob is read piece by piece (in Node a path, or fs.openAsBlob(path)),
    // parts grow on a fast line, the same file sent again carries on where it stopped, onProgress(sent, total) after
    // each part -- and an archive can be looked into: entries(), entry(), download().
    const plainOpts = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== "" && v !== 0));
    this.uploads = {
      create: async (file, { name, mime, onProgress } = {}) => {
        let fname = name || (typeof File !== "undefined" && file instanceof File ? file.name : "file");
        let stamp = file && file.lastModified ? Math.floor(file.lastModified / 1000) : 0, blob;
        if (typeof file === "string") {                // Node: a path, read from the disk piece by piece
          const fs = await import("node:fs");
          blob = fs.openAsBlob ? await fs.openAsBlob(file) : new Blob([await fs.promises.readFile(file)]);
          fname = name || file.split(/[\\/]/).pop();
          stamp = Math.floor((await fs.promises.stat(file)).mtimeMs / 1000);
        } else blob = file instanceof Blob ? file : new Blob([file]);
        let up = await this.request("POST", "/uploads", { json: { name: fname, size: blob.size, mime: mime || blob.type || "",
                                                                    fingerprint: `${fname}|${blob.size}|${stamp}` } });
        let at = up.received || 0, part = UPLOAD_PART, top = Math.min(UPLOAD_PART_MAX, up.max_chunk || UPLOAD_PART_MAX);
        while (at < blob.size) {
          const began = Date.now();
          try {
            up = await this.request("PUT", `/uploads/${enc(up.id)}?offset=${at}`, { body: blob.slice(at, at + part), idempotencyKey: `${up.id}-${at}` });
          } catch (err) {
            if (err && err.status === 413 && part > 262144) { part = top = Math.max(262144, part >> 1); continue; }   // an older server
            if (!err || err.status !== 409) throw err;    // not "send it from where the server is": a real problem
            up = await this.uploads.get(up.id);
          }
          const took = (Date.now() - began) / 1000;      // a fast line: bigger parts; a slow one: smaller
          if (took < 1.5 && part < top) part = Math.min(top, part * 2);
          else if (took > 8 && part > 262144) part = Math.max(262144, part >> 1);
          at = up.received || 0;
          if (onProgress) onProgress(at, blob.size);
        }
        return up;
      },
      get: (id) => this.request("GET", `/uploads/${enc(id)}`),
      delete: (id) => this.request("DELETE", `/uploads/${enc(id)}`),
      // An archive's files: { format, data: [{ path, size, packed }], total, truncated, has_more } -- prefix: one
      // folder's; mentioned: the files a message names ("what does src/app.py do?")
      entries: (id, { prefix, mentioned, limit, offset } = {}) =>
        this.request("POST", `/uploads/${enc(id)}/entries`, { json: plainOpts({ prefix, mentioned, limit, offset }) }),
      // One file from inside it, read the way Gink reads any file: { name, path, kind, text, note, size }
      entry: (id, path) => this.request("POST", `/uploads/${enc(id)}/entry`, { json: { path: String(path) } }),
      // One file from inside it (or, without a path, the whole upload) as it is: a Blob
      download: async (id, path = "") =>
        (await this.request("POST", `/uploads/${enc(id)}/download`, { json: { path: String(path || "") }, raw: true })).blob(),
    };
    // Real places and what's known about them (0.1.174), from OpenStreetMap and Wikimedia (and Foursquare's ratings
    // when the server has them -- never made up): nearby("pharmacies", { near: "Yaba, Lagos" }) -> { title, places,
    // center, source }; details(places) -> what each is, open now, hours, address, phone, website, photo; mapUrl(places)
    // -> the full map in a browser.
    this.places = {
      nearby: async (what = "", { near = "", lat, lon, q = "", limit = 8, radius = 0, order = "" } = {}) => {
        let kind = String(what || "").trim().toLowerCase();
        kind = PLACE_KINDS.includes(kind) ? kind : (PLACE_WORDS[kind] || "");
        if (what && !kind && !q) q = near ? `${what} near ${near}` : String(what);
        const params = new URLSearchParams({ limit: String(limit) });
        if (q) params.set("q", q); else { if (kind) params.set("kind", kind); if (near) params.set("near", near); }
        if (lat != null && lon != null) { params.set("lat", String(lat)); params.set("lon", String(lon)); }
        if (radius) params.set("radius", String(radius));
        if (order) params.set("order", order);
        const j = await this.request("GET", `/places/nearby?${params}`);
        return { ...j, places: j.data || [] };
      },
      details: async (places) => {
        const keep = (places || []).slice(0, 10).map((p) => {
          const item = { name: p.name || p.query, lat: p.lat, lon: p.lon };
          if (p.ref) item.ref = p.ref;
          return item;
        });
        return (await this.request("POST", "/places/details", { json: { places: keep } })).data || [];
      },
      mapUrl: (places, { title = "" } = {}) => mapUrl(places, { title, base: this.baseURL }),
    };
    const big = (file) => typeof file === "string" ||
      (file instanceof Blob ? file.size : (file && (file.byteLength || file.length)) || 0) > UPLOAD_OVER;
    const upName = (file, name) => name || (typeof file === "string" ? file.split(/[\\/]/).pop()
      : typeof File !== "undefined" && file instanceof File ? file.name : "file");
    const upFirst = async (file, name, fields, onProgress) => ({ ...fields, name: upName(file, name),
      upload_id: (await this.uploads.create(file, { name: upName(file, name), onProgress })).id });
    const plainFields = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== ""));
    // a path (Node) or a file over 4 MB goes up in parts first -- up to 2 GB, read on the server in pieces (0.1.175):
    // an archive answers with its files (entries) and upload_id, to read any of them with uploads.entry()
    this.files.read = async (file, { name, onProgress } = {}) => big(file)
      ? this.request("POST", "/files/read", { json: await upFirst(file, name, {}, onProgress) })
      : this.request("POST", "/files/read", { body: fileForm(file, name) });
    this.files.edit = async (file, { instruction, edits, name, context } = {}) => withBytes(big(file)
      ? await this.request("POST", "/files/edit", { json: await upFirst(file, name, plainFields({ instruction, context, edits })) })
      : await this.request("POST", "/files/edit", { body: fileForm(file, name, { instruction, context, edits: edits == null ? undefined : JSON.stringify(edits) }) }));
    this.files.convert = async (file, to, { name, sheet } = {}) => withBytes(big(file)
      ? await this.request("POST", "/files/convert", { json: await upFirst(file, name, plainFields({ to, sheet })) })
      : await this.request("POST", "/files/convert", { body: fileForm(file, name, { to, sheet }) }));
    this.projects = {                                  // the Workspace's projects (0.1.169), the same as your apps'
      list: async () => (await this.request("GET", "/projects")).data || [],
      kinds: async () => (await this.request("GET", "/projects/kinds")).data || [],
      create: (name, { kind = "general", instructions, pinned = false } = {}) =>
        this.request("POST", "/projects", { json: { name: String(name), kind, pinned, ...(instructions == null ? {} : { instructions: String(instructions) }) } }),
      get: (id) => this.request("GET", `/projects/${enc(id)}`),
      update: (id, fields = {}) => {
        const json = {};
        for (const k of ["name", "kind", "instructions", "pinned"]) if (fields[k] != null) json[k] = fields[k];
        return this.request("PATCH", `/projects/${enc(id)}`, { json });
      },
      delete: (id) => this.request("DELETE", `/projects/${enc(id)}`),     // its chats stay, back in Recents
      // a file Gink reads in the project's chats: { text, name } or a Blob/File/bytes (PDF, Word, Excel... read like attachments)
      addFile: (id, file, { name, text } = {}) => {
        if (text != null) return this.request("POST", `/projects/${enc(id)}/files`, { json: { name: name || "Notes.md", text: String(text) } });
        const blob = file instanceof Blob ? file : new Blob([file]);
        const form = new FormData();
        form.append("file", blob, name || (typeof File !== "undefined" && file instanceof File ? file.name : "file.txt"));
        return this.request("POST", `/projects/${enc(id)}/files`, { body: form });
      },
      file: async (id, name) => (await this.request("GET", `/projects/${enc(id)}/files/${enc(name)}`)).text || "",
      removeFile: (id, name) => this.request("DELETE", `/projects/${enc(id)}/files/${enc(name)}`),
    };
    this.code = {                                      // code in Gink's WebAssembly sandbox (0.1.169), once it's switched on
      runtimes: () => this.request("GET", "/code/runtimes"),
      // -> { exit_code, stdout, stderr, timed_out, out_of_memory, truncated, duration_ms } (counts as a message)
      run: (code, { language = "python", stdin, files, environment, timeout = 10 } = {}) =>
        this.request("POST", "/code/run", { json: { code: String(code), language, timeout, ...(stdin ? { stdin } : {}),
                                                     ...(files ? { files } : {}), ...(environment ? { environment } : {}) } }),
    };
    this.websites = {                                  // websites Gink hosts at /s/<id> (0.1.165)
      create: (prompt) => this.request("POST", "/websites", { json: { prompt: String(prompt) } }),
      publish: (html, { title } = {}) => this.request("POST", "/websites/publish", { json: { html: String(html), ...(title ? { title } : {}) } }),
      edit: (id, instruction) => this.request("POST", `/websites/${encodeURIComponent(id)}/edit`, { json: { instruction: String(instruction) } }),
      list: async () => (await this.request("GET", "/websites")).sites || [],
      get: (id) => this.request("GET", `/websites/${encodeURIComponent(id)}`),
      delete: (id) => this.request("DELETE", `/websites/${encodeURIComponent(id)}`),
    };
    this.links = {                                     // links, opened by Gink (0.1.164): pages, PDFs, posts, reels
      // { url } | { urls } (up to 3) | { text } (every link in a message), look/listen: false to skip pictures / audio
      // -> { links: [{ url, site, kind, title, author, date, seconds, stats, text, body, seen, heard, note, error }], for_ai }
      read: async (url, { urls, text, look = true, listen = true } = {}) => {
        const json = { look: !!look, listen: !!listen };
        if (Array.isArray(url)) json.urls = url.map(String);
        else if (url) json.url = String(url);
        if (urls) json.urls = urls.map(String);
        if (text) json.text = String(text);
        const data = await this.request("POST", "/links/read", { json });
        return { links: data.links || [], for_ai: data.for_ai || "" };
      },
    };
  }

  /** A conversation's own memory (see memories.forChat). */
  chatMemory(messages, options = {}) { return this.memories.forChat(messages, options); }

  /** Today's top stories from newsrooms around the world, each with its own video when it has one (0.1.166). */
  async news() { return (await this.request("GET", "/news")).data || []; }

  /** Your morning briefing (0.1.171), as Gink's apps and the web make it: the weather in `city`, today's plans from the
   * tasks, reminders and events your Gink devices sync, and a headline. `now`: your local time (default: this clock). */
  async briefing({ city = "", now, name = "", weather = true, plans = true, news = true, units = "" } = {}) {
    const pad = (n) => String(n).padStart(2, "0"), d = now instanceof Date ? now : now ? null : new Date();
    const local = d ? `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}` : String(now);
    const body = { city, name, now: local, weather: !!weather, plans: !!plans, news: !!news };
    if (units) body.units = units;
    return this.request("POST", "/briefing", { json: body });
  }

  /** Research beyond the open web (0.1.172): scholarly papers, preprints, medicine, books, a GitHub repository's commit
   * history, openly licensed pictures and sounds, development data and public figures -- each record with its source,
   * metadata, relations and licence. kinds: "papers", "preprints", "medicine", "books", "code", "media", "people", "data"
   * (none: chosen by the query's words). */
  async research(query, { kinds, limit } = {}) {
    const body = { query: String(query) };
    if (kinds) body.kinds = Array.isArray(kinds) ? kinds : [kinds];
    if (limit) body.limit = Number(limit);
    return (await this.request("POST", "/research", { json: body })).data || [];
  }

  /** The written register of the sources research uses: each one's terms and what they allow (0.1.172). */
  async researchSources() { return (await this.request("GET", "/sources")).data || []; }

  /** Settings > Usage (0.1.167): today's allowance and the messages, images and songs of each of the last `days` days. */
  usage({ days = 30 } = {}) { return this.request("GET", `/usage?days=${encodeURIComponent(days)}`); }

  // A file's text (0.1.165): PDF, Word, Excel (every sheet, row by row), PowerPoint (every slide with its notes),
  // LibreOffice, text and code. file: a Blob/File, ArrayBuffer or Uint8Array; name says what it is ("plan.pptx").
  async readFile(file, { name } = {}) {
    return this.files.read(file, { name });
  }

  // A file changed by an instruction (0.1.170) -- e.g. await gink.editFile(bytes, "make the title Ghana's 2026 plan",
  // { name: "plan.docx" }) -> { name, data, changes, summary, bytes() }
  async editFile(file, instruction, { name, context } = {}) {
    return this.files.edit(file, { instruction, name, context });
  }

  // What one link is and says: its site, kind ("reel", "video", "post", "PDF", "page"...), caption (text), what its
  // picture shows (seen)... -- e.g. await gink.readLink("https://www.facebook.com/reel/2322629778521786")
  async readLink(url, { look = true, listen = true } = {}) {
    return (await this.links.read(url, { look, listen })).links[0];
  }

  // Places by name or address (OpenStreetMap): [{ name, display, lat, lon, type, map_url }]
  async geo(query, { limit = 5 } = {}) {
    return (await this.request("GET", `/geo/search?q=${encodeURIComponent(query)}&limit=${encodeURIComponent(limit)}`)).data || [];
  }

  // The maps in an answer (ask with { gink_maps: true }): [{ title, places: [{ name, query, lat, lon, category, note, map_url }] }]
  maps(text) { return maps(text); }
  artifacts(text) { return artifacts(text); }
  schedulesIn(text) { return schedulesIn(text); }

  // A picture of a place, like the ones on Gink's map cards (Wikipedia's): { image, title, page, credit } -- or null
  async placePhoto(name, lat, lon) {
    try {
      return await this.request("GET", `/places/photo?name=${encodeURIComponent(name)}&lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`);
    } catch (err) {
      if (err && err.status === 404) return null;
      throw err;
    }
  }

  async request(method, path, { json, body, raw, idempotencyKey } = {}) {
    const headers = { Authorization: `Bearer ${this.apiKey}`, ...placeHeaders(this.location) };
    if (json !== undefined) headers["Content-Type"] = "application/json";
    if (method !== "GET") headers["Idempotency-Key"] = idempotencyKey || newKey();     // done once, however often sent
    const started = Date.now();
    let res;
    for (let tries = 0; ; tries++) {
      try {
        res = await this._fetch(this.baseURL + path, { method, headers, body: json !== undefined ? JSON.stringify(json) : body });
      } catch (err) {
        if (tries >= this.maxRetries || Date.now() - started > this.retryFor)
          throw new GinkAPIError(`Couldn't reach Gink (${err && err.name ? err.name : "network error"}).`, 0, "network");
        await pause(tries);
        continue;
      }
      if (waking(res) && tries < this.maxRetries && Date.now() - started < this.retryFor) { await pause(tries); continue; }
      break;
    }
    if (!res.ok) throw await toError(res);
    return raw ? res : res.json();
  }

  // The answer as it's written, piece by piece (0.1.173): for await (const piece of gink.chatStream("...")). When the
  // connection drops, the server keeps writing it and this picks it up from the last piece that arrived -- or, when the
  // server no longer has it, asks for the rest (gink_resume_from), joined on without repeats.
  async *chatStream(message, { model, system, project, ...extra } = {}) {
    const messages = Array.isArray(message) ? message
      : [...(system ? [{ role: "system", content: system }] : []), { role: "user", content: String(message) }];
    if (project) extra.gink_project = project;
    const body = { messages, stream: true, ...(model ? { model } : {}), ...extra };
    let rid = newKey(), said = "", got = 0, tries = 0, resuming = false;
    const started = Date.now();
    body.gink_resume = rid;
    const headers = () => ({ Authorization: `Bearer ${this.apiKey}`, "Content-Type": "application/json", ...placeHeaders(this.location) });
    for (;;) {
      let res;
      try {
        res = resuming
          ? await this._fetch(`${this.baseURL}/chat/completions/resume/${rid}?from=${got}`, { headers: headers() })
          : await this._fetch(this.baseURL + "/chat/completions", { method: "POST", headers: headers(), body: JSON.stringify(body) });
        if (resuming && res.status === 404) {          // the server restarted: the rest, from what's here
          rid = newKey(); got = 0; resuming = false; body.gink_resume = rid; body.gink_resume_from = said;
          continue;
        }
        if (!res.ok && !waking(res)) throw await toError(res);
        if (!res.ok) throw new TypeError("the server is restarting");
        for await (const ev of sseEvents(res)) {
          got++;
          if (ev.data === "[DONE]") return;
          let chunk; try { chunk = JSON.parse(ev.data); } catch (e) { continue; }
          if (chunk.error) throw new GinkAPIError(String(chunk.error.message || chunk.error), 0, String(chunk.error.code || ""));
          const piece = (((chunk.choices || [])[0] || {}).delta || {}).content;
          if (piece) { said += piece; yield piece; }
        }
        throw new TypeError("the answer's stream ended early");
      } catch (err) {
        if (err instanceof GinkAPIError) throw err;
        if (tries >= this.maxRetries * 4 || Date.now() - started > Math.max(this.retryFor, 900000))
          throw new GinkAPIError(`Couldn't reach Gink (${err && err.name ? err.name : "network error"}).`, 0, "network");
        await pause(tries++);
        resuming = got > 0 || resuming;
      }
    }
  }

  async _chatData(message, { model, system, project, ...extra } = {}) {
    const messages = Array.isArray(message) ? message
      : [...(system ? [{ role: "system", content: system }] : []), { role: "user", content: String(message) }];
    if (project) extra.gink_project = project;         // a Workspace project: the answer knows it (0.1.169)
    return this.request("POST", "/chat/completions", { json: { messages, ...(model ? { model } : {}), ...extra } });
  }

  async chat(message, options = {}) {
    const data = await this._chatData(message, options);
    return (((data.choices || [])[0] || {}).message || {}).content || "";
  }

  // An answer from the web, its sources listed (official ones first). { withSources: true } ->
  // { answer, sources: [{ title, url, host, official, icon }] } -- icon: the site's real logo, served by Gink.
  async search(question, { withSources = false } = {}) {
    const data = await this._chatData(question, { model: "gink-search" });
    const text = (((data.choices || [])[0] || {}).message || {}).content || "";
    if (!withSources) return text;
    const found = sources(text, this.baseURL), byUrl = new Map(found.map((s) => [s.url, s]));
    for (const s of data.sources || []) {                     // the server's own list, when it sent one
      const f = s && byUrl.get(s.url);
      if (f) { f.official = !!s.official; f.icon = s.icon || f.icon; }
    }
    return { answer: text, sources: found.sort((a, b) => (b.official ? 1 : 0) - (a.official ? 1 : 0)) };
  }

  sources(text) { return sources(text, this.baseURL); }

  // An answer about a photo -- like the Live camera: Gink works out what it needs (reads text, finds what's wrong,
  // solves sums...) and is careful with anything about health. photo: Uint8Array, base64 or a data URL. (Gink Pro)
  see(photo, { question, model, ...extra } = {}) {
    const content = [{ type: "text", text: String(question || "").trim() || "What's this?" },
                     { type: "image_url", image_url: { url: imageDataURL(photo) } }];
    return this.chat([{ role: "user", content }], { model, ...extra });
  }

  // An answer about a video, like the apps' (0.1.162): frames in order (Uint8Array, base64 or data URLs -- in a
  // browser, videoFrames(file) takes them), with { question, name, duration, times }. (Gink Pro)
  watch(frames, { question, model, name, duration, times, ...extra } = {}) {
    return this.chat([{ role: "user", content: videoParts(frames, { question, name, duration, times }) }], { model, ...extra });
  }

  // { idea, subject, style, aspect_ratio, photo } -- photo: Uint8Array or base64, to start from someone's own photo
  async image(prompt = "", { idea, subject, style, aspect_ratio, photo } = {}) {
    const body = { prompt };
    if (idea) Object.assign(body, { idea, subject: subject || prompt });
    if (style) body.style = style;
    if (aspect_ratio) body.aspect_ratio = aspect_ratio;
    if (photo) body.photo = typeof photo === "string" ? photo : bytesToBase64(photo);
    const data = await this.request("POST", "/images/generations", { json: body });
    return base64ToBytes(data.data[0].b64_json);
  }

  imageIdeas() { return this.request("GET", "/images/ideas"); }

  async models() { return ((await this.request("GET", "/models")).data || []).map((m) => m.id); }

  // Is Gink working right now? { status: "ok" | "degraded" | "down" | "notice", message, components }
  async status() {
    const base = this.baseURL.replace(/\/v1$/, "");
    return (await this._fetch(base + "/status")).json();
  }

  // Everything Gink's server keeps for this account, as a ZIP (bytes). At most once every 10 minutes.
  async exportAccount() { return new Uint8Array(await (await this.request("GET", "/account/export.zip", { raw: true })).arrayBuffer()); }
}

// Uint8Array, base64 or a data URL -> a data URL Gink can look at (JPEG, PNG, WebP or GIF)
// The sources under a web answer's "Sources" (gink-search), official ones first:
// [{ title, url, host, official, icon }] -- icon: the site's real logo, served by Gink (<server>/icon/<host>).
export function sources(text, baseURL = DEFAULT_BASE_URL) {
  const root = String(baseURL || DEFAULT_BASE_URL).replace(/\/+$/, "").replace(/\/v1$/, "");
  const part = String(text || "").split("**Sources**");
  const out = [];
  for (const line of (part.length > 1 ? part[1] : "").split("\n")) {
    const m = /^\s*[-*]\s*\[([^\]]*)\]\((https?:\/\/[^)\s]+)\)(.*)$/.exec(line);
    if (!m) continue;
    let host = "";
    try { host = new URL(m[2]).hostname.toLowerCase().replace(/^www\./, ""); } catch (e) { host = ""; }
    out.push({ title: m[1].trim() || host, url: m[2], host, official: /\u00b7\s*official\s*$/.test(m[3]),
               icon: host ? `${root}/icon/${host}` : "" });
  }
  return out.sort((a, b) => (b.official ? 1 : 0) - (a.official ? 1 : 0));
}

const PLACE_KINDS = ["food", "cafe", "bar", "shop", "market", "museum", "sight", "park", "beach", "hotel", "transport", "health",
  "pharmacy", "hospital", "school", "worship", "money", "fuel"];
const PLACE_WORDS = { restaurant: "food", restaurants: "food", cafes: "cafe", "café": "cafe", "cafés": "cafe", coffee: "cafe",
  bars: "bar", pubs: "bar", shops: "shop", stores: "shop", markets: "market", museums: "museum", sights: "sight", parks: "park",
  beaches: "beach", hotels: "hotel", stations: "transport", pharmacies: "pharmacy", hospitals: "hospital", clinics: "hospital",
  schools: "school", mosques: "worship", churches: "worship", atm: "money", atms: "money", banks: "money", bank: "money",
  gas: "fuel" };

function b64url(text) {
  const bytes = new TextEncoder().encode(text);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  const b64 = typeof btoa === "function" ? btoa(bin) : Buffer.from(bytes).toString("base64");
  return b64.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

// The full map in a browser (0.1.174): Gink's map page with these places -- [{ name, lat, lon, category?, note?, tip?,
// ref? }], or a map from maps() / places.nearby(). The places travel after the # (browsers never send it to the server).
export function mapUrl(places, { title = "", base = DEFAULT_BASE_URL } = {}) {
  if (places && !Array.isArray(places)) { title = title || places.title || ""; places = places.places || places.data || []; }
  const keep = [];
  for (const p of (places || []).slice(0, 10)) {
    if (!p || typeof p.lat !== "number" || typeof p.lon !== "number") continue;
    const q = { name: String(p.name || p.query || "Place").slice(0, 120), lat: +p.lat.toFixed(6), lon: +p.lon.toFixed(6) };
    for (const k of ["category", "note", "tip", "ref"]) if (p[k]) q[k] = String(p[k]).slice(0, 240);
    if (!q.category && p.kind) q.category = String(p.kind);
    keep.push(q);
  }
  const root = String(base || "").replace(/\/+$/, "").replace(/\/v1$/, "");
  return `${root}/map#${b64url(JSON.stringify({ title: String(title || "").slice(0, 120), places: keep }))}`;
}

export function maps(text) {
  const out = [];
  for (const m of String(text || "").matchAll(/```map\s*\n([\s\S]*?)```/g)) {
    let data; try { data = JSON.parse(m[1]); } catch { continue; }
    const places = ((data && (data.places || data.markers)) || []).slice(0, 10)
      .filter((p) => p && (p.name || p.query)).map((p) => {
        const place = {};
        for (const k of ["name", "query", "lat", "lon", "category", "note", "tip", "ref"]) if (p[k] !== undefined && p[k] !== "") place[k] = p[k];
        if (typeof p.lat === "number" && typeof p.lon === "number")
          place.map_url = `https://www.openstreetmap.org/?mlat=${p.lat}&mlon=${p.lon}#map=16/${p.lat}/${p.lon}`;
        return place;
      });
    if (places.length) out.push({ title: String(data.title || ""), places });
  }
  return out;
}

// The finished things in an answer (ask with { gink_artifacts: true }): each fenced block with a title, like
// ```html title="Pomodoro timer" -> [{ title, language, kind, content, filename, version }]; kind is page, image (SVG),
// diagram (Mermaid), document (Markdown), react (jsx/tsx), chart (Chart.js JSON), table (CSV), slides (Markdown split
// by ---) or code; a later block with the same title is its next version.
const ARTIFACT_KINDS = { html: "page", htm: "page", svg: "image", mermaid: "diagram", document: "document", markdown: "document", md: "document",
  jsx: "react", tsx: "react", chart: "chart", csv: "table", tsv: "table", slides: "slides" };
const ARTIFACT_EXT = { python: "py", javascript: "js", typescript: "ts", html: "html", svg: "svg", mermaid: "mmd", document: "md",
  markdown: "md", md: "md", css: "css", json: "json", bash: "sh", shell: "sh", sql: "sql", java: "java", kotlin: "kt",
  swift: "swift", go: "go", rust: "rs", ruby: "rb", php: "php", csharp: "cs", cpp: "cpp", c: "c", yaml: "yaml", toml: "toml", dart: "dart",
  jsx: "jsx", tsx: "tsx", chart: "json", csv: "csv", tsv: "tsv", slides: "md" };
export function artifacts(text) {
  const out = [], seen = {};
  const re = /^([ \t]*)(```|~~~)[ \t]*([\w+#.\-]*)([^\n`]*)\n([\s\S]*?)\n?[ \t]*\2[ \t]*$/gm;
  for (const m of String(text || "").matchAll(re)) {
    const lang = m[3].toLowerCase(), t = /\btitle[ \t]*=[ \t]*(?:"([^"\n]{1,120})"|'([^'\n]{1,120})')/.exec(m[4]);
    if (!t) continue;
    const title = (t[1] || t[2]).trim(), key = title.toLowerCase().replace(/\s+/g, " ");
    seen[key] = (seen[key] || 0) + 1;
    const ext = ARTIFACT_EXT[lang] || lang || "txt";
    const filename = /\.[A-Za-z0-9]{1,6}$/.test(title) ? title
      : (title.replace(/[^\w.-]+/g, "-").replace(/^-+|-+$/g, "").toLowerCase() || "artifact") + "." + ext;
    out.push({ title, language: lang, kind: ARTIFACT_KINDS[lang] || "code", content: m[5], filename, version: seen[key] });
  }
  return out;
}

// The schedules an answer offers (ask with { gink_tasks: true }): each ```schedule block, ready for
// gink.tasks.create(s) -> [{ title, task, every, at, day?, date? }].
export function schedulesIn(text) {
  const out = [];
  for (const m of String(text || "").matchAll(/```schedule[^\n]*\n([\s\S]*?)```/g)) {
    let d; try { d = JSON.parse(m[1]); } catch { continue; }
    if (!d || typeof d !== "object" || !String(d.task || "").trim()) continue;
    const s = {};
    for (const k of ["title", "task", "every", "at", "day", "date"]) if (d[k] !== undefined && d[k] !== null && d[k] !== "") s[k] = d[k];
    out.push(s);
  }
  return out;
}

const MAX_PICTURES = 5;               // pictures in one question: photos first, then a video's frames
const mmss = (t) => { t = Math.max(0, Math.round(Number(t) || 0)); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };

// A video as Gink's apps send it (0.1.162): a sentence saying what the pictures are, then up to five frames in order.
// frames: Uint8Array, base64 or data URLs; times: their moments in seconds (default: spread over duration).
export function videoParts(frames, { question = "", name = "video", duration = 0, times } = {}) {
  const list = Array.from(frames || []).slice(0, MAX_PICTURES);
  if (!list.length) throw new GinkAPIError("A video needs at least one frame.", 400, "invalid_video");
  const at = times || list.map((_, i) => (duration ? (i + 0.5) * duration / list.length : i));
  const note = `The video \u201c${name}\u201d${duration ? ` (${mmss(duration)} long)` : ""} is attached as ${list.length} pictures: ` +
    `frames taken from it in order, at ${at.slice(0, list.length).map(mmss).join(", ")}. Treat them as one moving scene and ` +
    "describe what happens across them.";
  return [{ type: "text", text: note + "\n\n" + (String(question || "").trim() || "What happens in this video?") }]
    .concat(list.map((f) => ({ type: "image_url", image_url: { url: imageDataURL(f) } })));
}

// In a browser: frames from a video File, Blob or URL, the way Gink's chat page takes them (<video> + canvas).
// -> { frames: [data URLs], times: [seconds], duration }. Only in a browser (Node has no video decoder).
export function videoFrames(video, { count = MAX_PICTURES } = {}) {
  if (typeof document === "undefined") return Promise.reject(new GinkAPIError("videoFrames() works in a browser.", 0, "no_browser"));
  return new Promise((resolve, reject) => {
    const v = document.createElement("video"), url = typeof video === "string" ? video : URL.createObjectURL(video);
    const frames = [], times = []; let k = 0;
    const done = (err) => {
      if (typeof video !== "string") URL.revokeObjectURL(url);
      if (err) reject(new GinkAPIError(err, 400, "invalid_video"));
      else resolve({ frames, times: times.slice(0, frames.length), duration: Number.isFinite(v.duration) ? v.duration : 0 });
    };
    v.muted = true; v.playsInline = true; v.preload = "auto";
    v.onerror = () => done("That video can't be played here (its format).");
    v.onloadedmetadata = () => {
      const d = Number.isFinite(v.duration) && v.duration > 0 ? v.duration : 1, n = Math.max(1, Math.min(MAX_PICTURES, count));
      for (let i = 0; i < n; i++) times.push(Math.min(Math.max(0, d - 0.1), (i + 0.5) * d / n));
      v.currentTime = times[0];
    };
    v.onseeked = () => {
      const s = Math.min(1, 960 / Math.max(v.videoWidth, v.videoHeight)), c = document.createElement("canvas");
      c.width = Math.round(v.videoWidth * s); c.height = Math.round(v.videoHeight * s);
      c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
      frames.push(c.toDataURL("image/jpeg", 0.82));
      if (++k < times.length) v.currentTime = times[k]; else done();
    };
    v.src = url;
  });
}

export function imageDataURL(photo) {
  if (typeof photo === "string" && photo.startsWith("data:image/")) return photo;
  const bytes = typeof photo === "string" ? base64ToBytes(photo) : new Uint8Array(photo);
  const is = (sig, at = 0) => sig.every((b, i) => bytes[at + i] === b);
  const mime = is([0xff, 0xd8, 0xff]) ? "image/jpeg" : is([0x89, 0x50, 0x4e, 0x47]) ? "image/png"
    : is([0x52, 0x49, 0x46, 0x46]) && is([0x57, 0x45, 0x42, 0x50], 8) ? "image/webp" : is([0x47, 0x49, 0x46, 0x38]) ? "image/gif" : "";
  if (!mime) throw new GinkAPIError("That isn't a JPEG, PNG, WebP or GIF photo.", 400, "invalid_image");
  return `data:${mime};base64,` + (typeof photo === "string" ? photo : bytesToBase64(bytes));
}

async function toError(res) {
  let message = `HTTP ${res.status}`, code = "";
  try {
    const j = await res.json();
    const e = j.error || {};
    message = e.message || j.detail || message;
    code = e.code || "";
  } catch (e) { /* not JSON */ }
  return new GinkAPIError(String(message), res.status, code);
}

function bytesToBase64(bytes) {
  if (typeof Buffer !== "undefined") return Buffer.from(bytes).toString("base64");
  let bin = ""; for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin);
}

// A file from /files/edit, /files/convert or /files/make, with its bytes at hand (0.1.170).
function withBytes(file) {
  if (!file || typeof file !== "object") return file;
  Object.defineProperty(file, "bytes", { value: () => base64ToBytes(file.data || ""), enumerable: false });
  Object.defineProperty(file, "blob", {
    value: () => new Blob([base64ToBytes(file.data || "")], { type: file.mime || "application/octet-stream" }),
    enumerable: false,
  });
  return file;
}

function base64ToBytes(b64) {
  if (typeof Buffer !== "undefined") return new Uint8Array(Buffer.from(b64, "base64"));
  const bin = atob(b64), out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function body(params, extra = {}) {
  const b = { agent: params.agent || "gink-agent", input: params.input, max_steps: params.max_steps ?? 30, ...extra };
  if (params.previous_interaction_id) b.previous_interaction_id = params.previous_interaction_id;
  else b.environment = params.environment || "remote";
  if (params.tools) b.tools = params.tools;
  if (params.project) b.project = params.project;          // a Workspace project's instructions, files and chats
  if (params.effort) b.effort = params.effort;             // "auto" | "low" | "medium" | "high"
  if (params.review === false) b.review = false;           // no check of the answer against the task first
  if (params.background) b.background = true;
  if (params.webhook_url) b.webhook_url = params.webhook_url;
  if (params.notify_email) b.notify_email = true;
  return b;
}

class Interactions {
  constructor(client) { this.c = client; }

  create(params) { return this.c.request("POST", "/interactions", { json: body(params) }); }

  // Live events. A dropped connection (0.1.173): the run goes on on the server and its events pick up from the last
  // step that arrived (/interactions/{id}/events?after=N); before its id is known, the start is sent again with the
  // same Idempotency-Key -- the same run.
  async *stream(params) {
    const key = newKey(), started = Date.now();
    let id = "", steps = 0, tries = 0;
    for (;;) {
      try {
        const res = id
          ? await this.c.request("GET", `/interactions/${encodeURIComponent(id)}/events?after=${steps}`, { raw: true })
          : await this.c.request("POST", "/interactions", { json: body(params, { stream: true }), raw: true, idempotencyKey: key });
        for await (const ev of sseEvents(res)) {
          const data = JSON.parse(ev.data);
          if (ev.event === "status") id = data.id || id;
          else if (ev.event === "step") steps++;
          yield { type: ev.event, data };
          if (ev.event === "done") return;
        }
        throw new TypeError("the run's events ended early");
      } catch (err) {
        if (err instanceof GinkAPIError && err.code !== "network") throw err;
        if (tries >= this.c.maxRetries * 4 || Date.now() - started > 1800000) throw err;
        await pause(tries++);
      }
    }
  }

  // A run's live events again, from step `after` on (0.1.173)
  async *events(id, { after = 0 } = {}) {
    const res = await this.c.request("GET", `/interactions/${encodeURIComponent(id)}/events?after=${after}`, { raw: true });
    for await (const ev of sseEvents(res)) yield { type: ev.event, data: JSON.parse(ev.data) };
  }

  get(id) { return this.c.request("GET", `/interactions/${encodeURIComponent(id)}`); }
  cancel(id) { return this.c.request("POST", `/interactions/${encodeURIComponent(id)}/cancel`); }

  async wait(id, { every = 1500, timeout = 1800000 } = {}) {
    const end = Date.now() + timeout;
    for (;;) {
      const it = await this.get(id);
      if (it.status !== "running" || Date.now() > end) return it;
      await new Promise((r) => setTimeout(r, every));
    }
  }
}

export class Environment {
  constructor(data, client) { Object.assign(this, data); Object.defineProperty(this, "_c", { value: client }); }
  path(p) { return `/environments/${encodeURIComponent(this.id)}/files/${p.split("/").map(encodeURIComponent).join("/")}`; }
  async upload(path, content) {
    Object.assign(this, await this._c.request("PUT", this.path(path), { body: content }));
    return this;
  }
  async download(path) { return new Uint8Array(await (await this._c.request("GET", this.path(path), { raw: true })).arrayBuffer()); }
  async text(path) { return new TextDecoder().decode(await this.download(path)); }
  // the whole environment checked (nothing runs): { ok, problems, missing, broken, fix_request }
  // A whole project into this environment (0.1.175): a ZIP (a File/Blob, or in Node a path) of any size up to an
  // upload's, sent in parts and unpacked on the server -> { imported: [paths], skipped: [why] }
  async importZip(file, { onProgress } = {}) {
    const up = await this._c.uploads.create(file, { onProgress });
    const out = await this._c.request("POST", `/environments/${encodeURIComponent(this.id)}/import`, { json: { upload_id: up.id } });
    if (out.environment) Object.assign(this, out.environment);
    return out;
  }
  check() { return this._c.request("GET", `/environments/${encodeURIComponent(this.id)}/check`); }
  async refresh() { Object.assign(this, await this._c.request("GET", `/environments/${encodeURIComponent(this.id)}`)); return this; }
  delete() { return this._c.request("DELETE", `/environments/${encodeURIComponent(this.id)}`); }
}

class Environments {
  constructor(client) { this.c = client; }
  async create({ name = "Agent environment" } = {}) { return new Environment(await this.c.request("POST", "/environments", { json: { name } }), this.c); }
  async list() { return ((await this.c.request("GET", "/environments")).data || []).map((e) => new Environment(e, this.c)); }
  async get(id) { return new Environment(await this.c.request("GET", `/environments/${encodeURIComponent(id)}`), this.c); }
}

// Scheduled agents: gink.schedules.create({ input: "Update report.md with today's news", every: "daily", at: "08:00" })
class Schedules {
  constructor(client) { this.c = client; }
  create({ input, every = "daily", at = "08:00", timezone, environment = "remote", tools, webhook_url, notify_email } = {}) {
    const body = { input, every, at, environment };
    if (webhook_url) body.webhook_url = webhook_url;
    if (notify_email) body.notify_email = true;
    if (timezone) body.timezone = timezone;
    if (tools) body.tools = tools;
    return this.c.request("POST", "/schedules", { json: body });
  }
  async list() { return (await this.c.request("GET", "/schedules")).data || []; }
  run(id) { return this.c.request("POST", `/schedules/${encodeURIComponent(id)}/run`); }
  pause(id) { return this.c.request("PATCH", `/schedules/${encodeURIComponent(id)}`, { json: { enabled: false } }); }
  resume(id) { return this.c.request("PATCH", `/schedules/${encodeURIComponent(id)}`, { json: { enabled: true } }); }
  delete(id) { return this.c.request("DELETE", `/schedules/${encodeURIComponent(id)}`); }
}

// Scheduled tasks for your account: at its time Gink does the task by itself (searching the web as it needs) and the
// result lands in the task's own chat in your Gink apps (and by email with notify_email: true).
//   const t = await gink.tasks.create({ task: "Give me the three biggest news stories", every: "daily", at: "08:00" });
//   (await gink.tasks.run(t.id)).text      // now, and wait for the result
// every: once (date), hourly (Gink Pro), daily, weekdays, weekly (day: "monday"), monthly (day: 1-31).
class Tasks {
  constructor(client) { this.c = client; }
  create({ task, every = "daily", at = "08:00", title, day, date, timezone, notify_email } = {}) {
    const body = { task, every, at };
    for (const [k, v] of Object.entries({ title, day, date, timezone })) if (v !== undefined && v !== null && v !== "") body[k] = v;
    if (notify_email) body.notify_email = true;
    return this.c.request("POST", "/tasks", { json: body });
  }
  async list() { return (await this.c.request("GET", "/tasks")).data || []; }
  get(id, { results = 5 } = {}) { return this.c.request("GET", `/tasks/${encodeURIComponent(id)}?results=${encodeURIComponent(results)}`); }
  update(id, fields) { return this.c.request("PATCH", `/tasks/${encodeURIComponent(id)}`, { json: fields || {} }); }
  pause(id) { return this.update(id, { enabled: false }); }
  resume(id) { return this.update(id, { enabled: true }); }
  run(id, { wait = true } = {}) { return this.c.request("POST", `/tasks/${encodeURIComponent(id)}/run`, { json: { wait: !!wait } }); }
  delete(id) { return this.c.request("DELETE", `/tasks/${encodeURIComponent(id)}`); }
}

// Check a webhook really came from Gink, then get its JSON. body: the raw request body (string, exactly as received);
// signature: the Gink-Signature header; secret: from gink.webhooks.secret(). Uses Web Crypto (Node 18+, Deno, Bun).
export async function verifyWebhook(body, signature, secret, { tolerance = 300 } = {}) {
  const parts = Object.fromEntries(String(signature || "").split(",").map((p) => p.split("=")).filter((p) => p.length === 2));
  const ts = parseInt(parts.t, 10);
  if (!ts) throw new GinkAPIError("Bad Gink-Signature header.", 400, "bad_signature");
  if (Math.abs(Date.now() / 1000 - ts) > tolerance) throw new GinkAPIError("The webhook is too old (or the clocks differ).", 400, "stale_signature");
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(`${ts}.${body}`)));
  const hex = Array.from(mac, (b) => b.toString(16).padStart(2, "0")).join("");
  let diff = hex.length ^ String(parts.v1 || "").length;
  for (let i = 0; i < hex.length; i++) diff |= hex.charCodeAt(i) ^ String(parts.v1 || "").charCodeAt(i);
  if (diff) throw new GinkAPIError("The webhook's signature doesn't match.", 400, "bad_signature");
  return JSON.parse(body);
}

export default Gink;
