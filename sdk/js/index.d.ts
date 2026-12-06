export declare const DEFAULT_BASE_URL: string;
export interface Batch { id: string; object: "batch"; name: string | null; status: string; created_at: number;
  completed_at: number | null; request_counts: { total: number; completed: number; failed: number } }
/** category: food, cafe, bar, shop, museum, sight, park, beach, hotel, transport, health, school, worship or other. */
export interface MapPlace { name?: string; query?: string; lat?: number; lon?: number; category?: string; note?: string;
  /** What to do there, in a few words (the map's photo grid). */ tip?: string;
  /** "osm:node/123" or "fsq:..." when the place came from a search. */ ref?: string; map_url?: string }
/** A real place found near somewhere (0.1.174). rating only when the server has a ratings source (never made up). */
export interface NearbyPlace { object?: "place"; name: string; lat: number; lon: number; kind: string; label: string; ref: string;
  distance: number; address?: string; hours?: string; open_now: boolean | null; open_text: string; phone?: string; website?: string;
  rating?: number | null; rating_scale?: number | null; ratings?: number | null; rating_source?: string }
/** Everything known about a place (0.1.174): week is Monday first, [[start, end], ...] in minutes from midnight. */
export interface PlaceDetails { object?: "place_details"; name: string; found: boolean; kind: string; label: string; lat?: number;
  lon?: number; rating: number | null; rating_scale: number | null; ratings: number | null; rating_source: string; hours: string;
  week: number[][][] | null; utc_offset: number | null; open_now: boolean | null; open_text: string; address: string; phone: string;
  website: string; cuisine: string; photo: string; photo_credit: string; photo_page: string;
  links: { osm?: string; foursquare?: string }; sources: string[] }
/** The full map in a browser (0.1.174): Gink's /map with these places after the # (never sent to the server). */
export declare function mapUrl(places: MapPlace[] | NearbyPlace[] | { title?: string; places?: unknown[]; data?: unknown[] },
                               options?: { title?: string; base?: string }): string;
/** A picture of a place (Wikipedia's), as on Gink's map cards. */
export interface PlacePhoto { image: string; title: string; page: string; credit: string; object?: "place_photo" }
/** The maps in an answer (```map blocks; ask with { gink_maps: true }). */
export declare function maps(text: string): Array<{ title: string; places: MapPlace[] }>;
/** A finished thing in an answer (a titled block; ask with { gink_artifacts: true }). */
export interface Artifact { title: string; language: string;
  kind: "page" | "image" | "diagram" | "document" | "react" | "chart" | "table" | "slides" | "code";
  content: string; filename: string; version: number }
/** The finished things in an answer: each fenced block with a title (a later one with the same title is its next version). */
export declare function artifacts(text: string): Artifact[];
/** A schedule an answer offers (a ```schedule block; ask with { gink_tasks: true }), ready for gink.tasks.create(). */
export interface ScheduleOffer { title?: string; task: string; every?: Task["every"]; at?: string; day?: string | number; date?: string }
export declare function schedulesIn(text: string): ScheduleOffer[];
/** The clock's offset from UTC, like "+01:00". */
export declare function utcOffset(): string;

export declare class GinkAPIError extends Error {
  status: number;
  code: string;
}

export interface Step { tool: string; path?: string; query?: string; changed?: boolean; result?: string;
  plan?: Array<{ title: string; status: "todo" | "doing" | "done" }> }

export interface Interaction {
  id: string;
  object: "interaction";
  agent: string;
  status: "running" | "completed" | "incomplete" | "failed" | "cancelled";
  environment: string;
  output_text: string;
  steps: Step[];
  files_changed: string[];
  previous_interaction_id: string | null;
  created: number;
  finished: number | null;
  usage: { steps: number };
  /** The agent's plan (update_plan), as it last wrote it. */
  plan: Array<{ title: string; status: "todo" | "doing" | "done" }>;
  error?: { message: string };
}

export interface InteractionParams {
  input: string;
  agent?: "gink-agent";
  environment?: string;            // "remote" for a new one, or an environment id
  previous_interaction_id?: string;
  background?: boolean;
  max_steps?: number;              // 1-60, default 30
  tools?: Array<"files" | "web_search" | "calculate" | "code">;   // code: when the server runs code (0.1.169)
  notify_email?: boolean;          // email the account the result when it ends
  webhook_url?: string;            // https: Gink POSTs {"type": "interaction.<status>", "data": Interaction} when it ends
  project?: string;                // a Workspace project's id: its instructions, files and chats (0.1.169)
  effort?: "auto" | "low" | "medium" | "high";   // auto: high to plan and to check, medium in between
  review?: boolean;                // default true: a substantial answer is checked against the task first
}

/** A Workspace project (0.1.169): the same as in Gink's apps. */
export interface Project {
  id: string; object: "project"; name: string; kind: string; emoji: string; instructions: string; pinned: boolean;
  created: number; updated: number; chars: number;
  files: Array<{ name: string; chars: number; added: number }>;
  chats?: Array<{ id: string; title: string; updated: number }>;
}
export interface ProjectKind { id: string; label: string; emoji: string; color: string; blurb: string; instructions: string;
  starters: string[] }
/** A run in Gink's WebAssembly sandbox (0.1.169). */
export interface CodeRun { object: "code_run"; language: "python" | "javascript"; exit_code: number | null; stdout: string;
  stderr: string; timed_out: boolean; out_of_memory: boolean; truncated: boolean; duration_ms: number }

/** Uint8Array, base64 or a data URL -> a data URL Gink can look at (JPEG, PNG, WebP or GIF). */
export declare function imageDataURL(photo: Uint8Array | ArrayBuffer | string): string;
/** A video as Gink's apps send it (0.1.162): a sentence saying what the pictures are, then up to five frames in order. */
export declare function videoParts(frames: Array<Uint8Array | ArrayBuffer | string>,
                                   options?: { question?: string; name?: string; duration?: number; times?: number[] }): unknown[];
/** In a browser: frames from a video File, Blob or URL (<video> + canvas), as data URLs, with their moments. */
export declare function videoFrames(video: Blob | string, options?: { count?: number }):
  Promise<{ frames: string[]; times: number[]; duration: number }>;
/** A source of a web answer: official = a government, an international body or the organisation's own site;
 *  icon = the site's real logo, served by Gink (<server>/icon/<host>). */
export interface Source { title: string; url: string; host: string; official: boolean; icon: string }
/** A file's text: every page of a PDF, every sheet of a workbook (rows, cells by tabs), every slide with its notes. */
/** A news story (0.1.166): GET /v1/news. video: the story's own video, when it has one. */
export interface NewsStory {
  object: "news.story";
  title: string;
  link: string;
  source: string;
  summary?: string;
  image?: string;
  published?: string;
  /** What Gink reads for it. */
  spoken?: string;
  video?: { kind: "youtube"; id: string } | { kind: "file"; url: string } | { kind: "embed"; url: string };
}

/** The morning briefing (0.1.171): POST /v1/briefing. markdown: as the chat shows it; spoken: what Gink reads aloud. */
export interface Briefing {
  object: "briefing";
  created: number;
  markdown: string;
  spoken: string;
}

/** A record research found (0.1.172): POST /v1/research. Every record carries its own licence. */
export interface ResearchRecord {
  source: string;
  kind: string;
  title: string;
  url: string;
  authors: string[];
  date: string;
  summary: string;
  ids: Record<string, string>;
  license: { name: string; url: string; credit?: string; spdx?: string };
  /** Citations and references, subjects and editions, commits' parents, a person's occupations and awards... */
  relations: Record<string, unknown>;
  retrieved: string;
}

/** A source research uses, with its terms (0.1.172): GET /v1/sources. */
export interface ResearchSource {
  id: string;
  name: string;
  kind: string;
  url: string;
  what: string;
  terms: string;
  terms_url: string;
  content: string;
  use: { read: boolean; quote: boolean | string; train: string };
}

export type ResearchKind = "papers" | "preprints" | "medicine" | "books" | "code" | "media" | "people" | "data";

/** Settings > Usage (0.1.167): GET /v1/usage. Days run oldest first, today last; resets_at is Unix time. */
export interface Usage {
  object: "usage";
  plan: string;
  used: number;
  limit: number;
  images_used: number;
  images_limit: number;
  resets_at: number;
  days: Array<{ day: string; messages: number; images: number; songs: number }>;
}

/** A conversation's own memory (0.1.166): POST /v1/chat/memory. */
export interface ChatMemory {
  object: "chat.memory";
  summary: string;
  facts: string[];
  /** How many messages it has read (pass the memory back with the newer ones). */
  upto: number;
  updated: number;
  /** Ready to send as a system message with the chat. */
  system_message: string;
  note?: string;
}

/** view: a document's parts numbered for files.edit (¶12 a paragraph, S2¶3 a slide's, Budget!B4 a cell). */
export interface FileText { name: string; kind: string; text: string; characters: number; pages?: number | null;
  slides?: number | null; note?: string; view?: string;
  /** A big file (0.1.175): its size, the upload it was read from -- and an archive's file paths (the first 2,000;
   *  all of them: uploads.entries) and how many there are. A picture: data_url, thumb. */
  size?: number; upload_id?: string; entries?: string[]; entries_total?: number; data_url?: string; thumb?: string }
/** One file inside an archive sent in parts (0.1.175). */
export interface ArchiveEntry { path: string; size: number; packed?: number }
/** An archive's files (0.1.175). */
export interface EntryList { object: "list"; upload_id: string; name: string; format: "zip" | "tar"; data: ArchiveEntry[];
  total: number; truncated: boolean; has_more: boolean }
/** A file Gink changed, converted or made (0.1.170): data is base64; bytes() and blob() give the file itself. */
export interface GinkFile { object?: "file"; name: string; mime: string; size: number; data?: string;
  /** edit only: what was done, what couldn't be, the AI's one-line summary -- and an answer when it was a question. */
  kind?: string; format?: string; edited?: boolean; changes?: string[]; problems?: string[]; summary?: string;
  answer?: string; text?: string;
  bytes(): Uint8Array; blob(): Blob }
/** One exact change for files.edit (no AI). at: a part from FileText.view -- "¶12", "S2¶3", "Budget!B4", "L40-L42". */
export type FileEdit =
  | { op: "replace"; find: string; with: string; all?: boolean }
  | { op: "set"; at: string; text?: string; value?: string | number | boolean | null }
  | { op: "insert_after"; at: string; text?: string; row?: unknown[] }
  | { op: "delete"; at: string }
  | { op: "append"; text?: string; row?: unknown[]; sheet?: string }
  | { op: "clear"; at: string }
  | { op: "add_slide"; after?: number; title?: string; text?: string }
  | { op: "delete_slide"; slide: number }
  | { op: "delete_pages" | "keep_pages"; pages: string }
  | { op: "rotate"; degrees: number; pages?: string }
  | { op: "fill"; fields: Record<string, string> }
  | { op: "set_info"; title?: string; author?: string; subject?: string }
  | { op: "resize"; width?: number; height?: number }
  | { op: "crop"; box: [number, number, number, number] }
  | { op: "flip"; direction: "horizontal" | "vertical" }
  | { op: "grayscale" }
  | { op: "compress"; quality: number }
  | { op: "format"; to: string };
/** A website Gink hosts (url: /s/<id>); html only from websites.get(). */
export interface Website { id: string; title: string; url: string; created?: number; updated?: number; views?: number;
  html?: string }
/** A link Gink opened: what it is ("reel", "video", "short video", "post", "song", "PDF", "picture", "page"...) and says.
 *  text: its caption or description; body: a page's or a PDF's words; seen: what its picture shows (Gink looked);
 *  heard: what's said in an audio or video file; note: what couldn't be opened, and why. */
export interface LinkInfo { url: string; site?: string; kind?: string; title?: string; author?: string; date?: string;
  seconds?: number; stats?: Record<string, number>; text?: string; body?: string; image?: string; seen?: string;
  heard?: string; transcript?: string; pages?: number; note?: string; official?: boolean; error?: string }
export declare function sources(text: string, baseURL?: string): Source[];
export declare function verifyWebhook(body: string, signature: string, secret: string,
  options?: { tolerance?: number }): Promise<{ type: string; data: Interaction }>;

export type InteractionEvent =
  | { type: "step"; data: Step }
  | { type: "status"; data: { id: string; status: Interaction["status"] } }
  | { type: "done"; data: Interaction };

export declare class Environment {
  id: string;
  name: string;
  files: Array<{ path: string; size: number }>;
  preview_url: string;
  upload(path: string, content: string | Uint8Array | Blob): Promise<Environment>;
  download(path: string): Promise<Uint8Array>;
  text(path: string): Promise<string>;
  /** A whole project into this environment: a ZIP (File/Blob, or in Node a path) sent in parts (0.1.175). */
  importZip(file: Blob | ArrayBuffer | Uint8Array | string, options?: { onProgress?: (sent: number, total: number) => void }): Promise<{ object: "import"; imported: string[]; skipped: string[]; environment: unknown }>;
  check(): Promise<{ ok: boolean; files: number; problems: string[]; missing: string[]; broken: string[]; fix_request: string }>;
  refresh(): Promise<Environment>;
  delete(): Promise<{ id: string; deleted: true }>;
}

export interface SafetyCounts { patient_details_removed: number; patient_details_stopped: number; photo_checked: number }
export interface SafetyReport {
  object: "safety_report"; days: number; since: string; totals: SafetyCounts;
  by_day: Array<SafetyCounts & { day: string }>; by_person: Array<SafetyCounts & { account: string; name: string }>;
  by_feature: Record<string, number>; workspace?: { id: string; name: string; healthcare: boolean };
}

/** A scheduled task: Gink does it by itself at its time; the result lands in its own chat in your Gink apps. */
export interface Task {
  id: string; object: "task"; title: string; task: string;
  every: "once" | "hourly" | "daily" | "weekdays" | "weekly" | "monthly"; at: string;
  /** weekly: 0 = Monday ... 6 = Sunday; monthly: 1-31 */
  day?: number; date?: string; timezone: string; when: string; chat_id: string; enabled: boolean; notify_email: boolean;
  next_run: number | null; last_run: number | null; last_status: "ok" | "skipped" | "failed" | "retrying" | null;
  last_note: string; runs: number; created: number; source?: string; existing?: boolean;
  results?: Array<{ text: string; created: number }>;
}
export interface Schedule {
  id: string; object: "schedule"; input: string; every: "hourly" | "daily" | "weekdays" | "weekly"; at: string; timezone: string;
  environment: string; tools: Array<"files" | "web_search">; enabled: boolean; next_run: number; last_run: number | null;
  last_interaction_id: string | null; created: number; notify_email: boolean; webhook_url?: string;
}

/** A file sent in parts (0.1.173): POST /v1/uploads, PUT /v1/uploads/{id}?offset=N -- its id is an upload_id. */
export interface Upload {
  id: string; object: "upload"; name: string; mime: string; size: number; received: number; complete: boolean;
  chunk_size: number; expires: number; max_chunk?: number; max_size?: number;
}

export declare class Gink {
  /** location: false -- no location metadata (city/region) is sent, only the clock's UTC offset (or GINK_LOCATION=off).
   *  maxRetries / retryFor (ms, 0.1.173): a dropped connection or a restarting server is tried again by itself, with an
   *  Idempotency-Key (the server does it once). */
  constructor(options?: { apiKey?: string; baseURL?: string; fetch?: typeof fetch; location?: boolean; maxRetries?: number;
                          retryFor?: number });
  maxRetries: number;
  retryFor: number;
  interactions: {
    create(params: InteractionParams): Promise<Interaction>;
    /** Live events; after a dropped connection they pick up from the last step that arrived (0.1.173). */
    stream(params: InteractionParams): AsyncIterable<InteractionEvent>;
    /** A run's live events again, from step `after` on (0.1.173). */
    events(id: string, options?: { after?: number }): AsyncIterable<InteractionEvent>;
    get(id: string): Promise<Interaction>;
    cancel(id: string): Promise<Interaction>;
    wait(id: string, options?: { every?: number; timeout?: number }): Promise<Interaction>;
  };
  environments: {
    create(options?: { name?: string }): Promise<Environment>;
    list(): Promise<Environment[]>;
    get(id: string): Promise<Environment>;
  };
  schedules: {
    create(params: { input: string; every?: Schedule["every"]; at?: string; timezone?: string; environment?: string;
      tools?: Array<"files" | "web_search">; webhook_url?: string; notify_email?: boolean }): Promise<Schedule>;
    list(): Promise<Schedule[]>;
    run(id: string): Promise<{ schedule: Schedule; interaction_id: string | null }>;
    pause(id: string): Promise<Schedule>;
    resume(id: string): Promise<Schedule>;
    delete(id: string): Promise<{ id: string; deleted: true }>;
  };
  /** Scheduled tasks: Free 3, Pro 25 (and hourly); each run counts as one message. */
  tasks: {
    create(params: { task: string; every?: Task["every"]; at?: string; title?: string; day?: string | number; date?: string;
      timezone?: string; notify_email?: boolean }): Promise<Task>;
    list(): Promise<Task[]>;
    get(id: string, options?: { results?: number }): Promise<Task>;
    update(id: string, fields: Partial<Pick<Task, "title" | "task" | "every" | "at" | "day" | "date" | "timezone" | "notify_email" | "enabled">>): Promise<Task>;
    pause(id: string): Promise<Task>;
    resume(id: string): Promise<Task>;
    /** Run it now; wait (default): its result in the answer. */
    run(id: string, options?: { wait?: boolean }): Promise<{ task: Task; status: string; text?: string; note?: string }>;
    delete(id: string): Promise<{ id: string; deleted: true }>;
  };
  webhooks: { secret(): Promise<string>; rotate(): Promise<string> };
  workspace: {
    get(): Promise<{ workspace: { id: string; name: string; healthcare: boolean; patient_details: "remove" | "stop" } | null;
      role?: "admin" | "member"; status?: "active" | "invited" }>;
    /** Admins: healthcare mode's safety report -- counts only, never words. */
    safety(options?: { days?: number }): Promise<SafetyReport>;
  };
  /** Many chat requests at once, answered in the background (up to 100). */
  batches: {
    create(requests: Array<string | Array<{ role: string; content: string }> | { custom_id?: string; body: object }>,
           options?: { name?: string; model?: string }): Promise<Batch>;
    get(id: string): Promise<Batch>;
    list(): Promise<Batch[]>;
    cancel(id: string): Promise<Batch>;
    results(id: string): Promise<Array<{ custom_id: string; response?: any; error?: { message: string } }>>;
    wait(id: string, options?: { every?: number; timeout?: number }): Promise<Batch>;
  };
  /** Voice messages in your own app. */
  audio: {
    /** Speech to text in any language (WAV, WebM, OGG, M4A/MP4, MP3, FLAC). */
    transcribe(audio: Blob | ArrayBuffer | Uint8Array, options?: { filename?: string; language?: string }): Promise<string>;
    /** Gink's natural voice: WAV audio -- or MP3, Opus (a voice note), AAC or FLAC with format (0.1.172). */
    speech(text: string, options?: { voice?: string; speed?: "slow" | "fast"; format?: "wav" | "mp3" | "opus" | "aac" | "flac" }):
      Promise<ArrayBuffer>;
  };
  /** Large files in parts (0.1.173): each part again after a dropped connection; use the id as upload_id. */
  /** Real places and what's known about them (0.1.174). */
  places: {
    /** what: "pharmacies", "bar", ... (or q: the whole question, like "bars near Westlands, Nairobi"); nearest first. */
    nearby(what?: string, options?: { near?: string; lat?: number; lon?: number; q?: string; limit?: number; radius?: number;
                                      order?: "near" | "notable" }):
      Promise<{ title: string; places: NearbyPlace[]; center: { lat: number; lon: number; name: string }; source: string; kind: string }>;
    details(places: Array<{ name?: string; query?: string; lat?: number; lon?: number; ref?: string }>): Promise<PlaceDetails[]>;
    mapUrl(places: MapPlace[] | NearbyPlace[] | { title?: string; places?: unknown[] }, options?: { title?: string }): string;
  };
  /** Any file up to 2 GB in parts (0.1.175): a File/Blob read piece by piece (in Node a path, or fs.openAsBlob(path));
   *  the same file again carries on where it stopped; an archive can be looked into. */
  uploads: {
    create(file: Blob | ArrayBuffer | Uint8Array | string, options?: { name?: string; mime?: string;
                                                                       onProgress?: (sent: number, total: number) => void }): Promise<Upload>;
    get(id: string): Promise<Upload>;
    delete(id: string): Promise<{ id: string; object: "upload"; deleted: boolean }>;
    entries(id: string, options?: { prefix?: string; mentioned?: string; limit?: number; offset?: number }): Promise<EntryList>;
    entry(id: string, path: string): Promise<FileText & { object: "entry"; path: string }>;
    download(id: string, path?: string): Promise<Blob>;
  };
  /** Files: read like attachments in Gink's apps, changed in their own format, converted and made (0.1.170). Files
   *  over 4 MB go up in parts first (uploads) -- any file up to 2 GB, read in pieces (0.1.175); edit and convert take
   *  files up to 100 MB. */
  files: {
    read(file: Blob | ArrayBuffer | Uint8Array | string, options?: { name?: string;
                                                                    onProgress?: (sent: number, total: number) => void }): Promise<FileText>;
    /** instruction: Gink's AI works out the changes (counts as a message); edits: made exactly, with no AI. */
    edit(file: Blob | ArrayBuffer | Uint8Array, options: { instruction?: string; edits?: FileEdit[]; name?: string;
                                                           context?: string }): Promise<GinkFile>;
    /** pdf, docx, pptx, md, txt, html (documents), xlsx, csv (tables), png, jpg, webp (pictures; a picture -> pdf too). */
    convert(file: Blob | ArrayBuffer | Uint8Array, to: string, options?: { name?: string; sheet?: string }): Promise<GinkFile>;
    /** docx, pptx, pdf, md, html, txt, json from Markdown content -- xlsx, csv from rows (the first one the headers). */
    make(format: string, title: string, options?: { content?: string; rows?: unknown[][] }): Promise<GinkFile>;
  };
  /** A file's text. */
  readFile(file: Blob | ArrayBuffer | Uint8Array, options?: { name?: string }): Promise<FileText>;
  /** A file changed by an instruction. */
  editFile(file: Blob | ArrayBuffer | Uint8Array, instruction: string, options?: { name?: string; context?: string }):
    Promise<GinkFile>;
  /** Today's top stories from newsrooms around the world, each with its own video when it has one. */
  news(): Promise<NewsStory[]>;
  /** Your morning briefing: the weather in `city`, today's plans from your synced tasks, a headline. units "f": Fahrenheit. */
  briefing(options?: { city?: string; now?: Date | string; name?: string; weather?: boolean; plans?: boolean; news?: boolean;
                       units?: "c" | "f" | "" }): Promise<Briefing>;
  /** Today's allowance, and the messages, images and songs of each of the last `days` days (1-90, default 30). */
  usage(options?: { days?: number }): Promise<Usage>;
  /** Research beyond the open web: records with their source, metadata, relations and licence (0.1.172). */
  research(query: string, options?: { kinds?: ResearchKind | ResearchKind[]; limit?: number }): Promise<ResearchRecord[]>;
  /** The sources research uses, their terms and what they allow. */
  researchSources(): Promise<ResearchSource[]>;
  /** A conversation's own memory (see memories.forChat). */
  chatMemory(messages: Array<{ role: string; content: string }>,
             options?: { memory?: Partial<ChatMemory>; title?: string }): Promise<ChatMemory>;
  /** The Workspace's projects: chats, files and instructions together (then chat(..., { project: id })). */
  projects: {
    list(): Promise<Project[]>;
    kinds(): Promise<ProjectKind[]>;
    create(name: string, options?: { kind?: string; instructions?: string; pinned?: boolean }): Promise<Project>;
    get(id: string): Promise<Project>;
    update(id: string, fields: { name?: string; kind?: string; instructions?: string; pinned?: boolean }): Promise<Project>;
    delete(id: string): Promise<{ id: string; deleted: boolean; chats_kept: number }>;
    addFile(id: string, file: Blob | ArrayBuffer | Uint8Array | null, options?: { name?: string; text?: string }):
      Promise<{ name: string; chars: number }>;
    file(id: string, name: string): Promise<string>;
    removeFile(id: string, name: string): Promise<{ deleted: boolean }>;
  };
  /** Code in Gink's WebAssembly sandbox (no internet; files read-only at /work). Error code_not_enabled until it's on. */
  code: {
    runtimes(): Promise<{ enabled: boolean; languages: Array<{ id: string; name: string }>; limits: Record<string, unknown> }>;
    run(code: string, options?: { language?: "python" | "javascript"; stdin?: string; files?: Record<string, string>;
                                 environment?: string; timeout?: number }): Promise<CodeRun>;
  };
  /** Websites Gink hosts at /s/<id>: made from a description, published from your HTML, changed with an instruction. */
  websites: {
    create(prompt: string): Promise<Website>;
    publish(html: string, options?: { title?: string }): Promise<Website>;
    edit(id: string, instruction: string): Promise<Website>;
    list(): Promise<Website[]>;
    get(id: string): Promise<Website>;
    delete(id: string): Promise<{ ok: boolean }>;
  };
  /** Links, opened by Gink: pages, PDFs, pictures, social media posts and reels (their caption, what their picture shows). */
  links: {
    read(url: string | string[] | null, options?: { urls?: string[]; text?: string; look?: boolean; listen?: boolean }):
      Promise<{ links: LinkInfo[]; for_ai: string }>;
  };
  /** What one link is and says. */
  readLink(url: string, options?: { look?: boolean; listen?: boolean }): Promise<LinkInfo>;
  /** Places by name or address (OpenStreetMap). */
  geo(query: string, options?: { limit?: number }): Promise<Array<{ name: string; display: string; lat: number; lon: number;
    type: string; map_url: string }>>;
  /** The maps in an answer (ask with { gink_maps: true }). */
  maps(text: string): Array<{ title: string; places: MapPlace[] }>;
  /** The finished things in an answer (ask with { gink_artifacts: true }). */
  artifacts(text: string): Artifact[];
  /** The schedules an answer offers (ask with { gink_tasks: true }). */
  schedulesIn(text: string): ScheduleOffer[];
  /** A picture of a place, like the ones on Gink's map cards -- null when there's none. */
  placePhoto(name: string, lat: number, lon: number): Promise<PlacePhoto | null>;
  memories: {
    list(): Promise<Array<{ id: string; text: string; created: number }>>;
    add(text: string): Promise<{ id: string; text: string; replaced: string | null }>;
    forget(id: string): Promise<{ id: string; deleted: true }>;
    /** New words for a memory (0.1.167): it keeps its id. */
    update(id: string, text: string): Promise<{ id: string; object: "memory"; text: string; created: number }>;
    suggest(text: string, options?: { sensitive?: boolean }): Promise<string | null>;
    /** "Generate memory from chats": the lasting facts in a conversation (at most 5), saved unless save: false.
     *  sensitive: also health, religion and other sensitive topics (never for teens' accounts). */
    generate(messages: Array<{ role: string; content: string }>, options?: { save?: boolean; sensitive?: boolean }):
      Promise<Array<{ id?: string; text: string; replaced?: string | null }>>;
    /** What to ask your other AI assistant so it lists what it remembers about you. */
    importPrompt(): Promise<string>;
    /** "Import memory from other AI providers": its answer (one fact per line), added to memory. */
    import(text: string, options?: { sensitive?: boolean }): Promise<{ data: Array<{ id: string; text: string; replaced: string | null }>;
      skipped: number; skipped_sensitive: number; memory_full: boolean }>;
    /** A conversation's OWN memory (0.1.166): what it's about, decided, made, still to do -- send system_message once
     *  older messages no longer fit; pass the last memory back to update it from the newest messages. */
    forChat(messages: Array<{ role: string; content: string }>,
            options?: { memory?: Partial<ChatMemory>; title?: string }): Promise<ChatMemory>;
  };
  /** gink_maps: true -- answers about places end with a ```map block (read it with maps()); gink_artifacts: finished
   *  things in titled blocks (artifacts()); gink_tasks: "every morning..." gets a ```schedule block (schedulesIn());
   *  gink_web: "auto" opens the links in the question (pages, PDFs, posts, reels) and searches when needed;
   *  gink_code: GitHub repositories are read;
   *  gink_fit: a long conversation is fitted to the AI's limits (earlier versions of an artifact left out, older
   *  turns folded into one message that keeps their details) instead of a 413 "too large"; gink_continue: an answer
   *  cut off by its length goes on by itself. */
  chat(message: string | Array<{ role: string; content: string | Array<Record<string, unknown>> }>,
       options?: { model?: string; system?: string; gink_maps?: boolean; gink_artifacts?: boolean; gink_tasks?: boolean;
                   gink_web?: boolean | "auto"; gink_code?: boolean; gink_fit?: boolean; gink_continue?: boolean;
                   project?: string }): Promise<string>;
  /** The answer as it's written, piece by piece (0.1.173). After a dropped connection it picks up from the last piece
   *  that arrived; if the server restarted, the rest is asked for and joined on without repeats. */
  chatStream(message: string | Array<{ role: string; content: string | Array<Record<string, unknown>> }>,
             options?: { model?: string; system?: string; gink_maps?: boolean; gink_artifacts?: boolean; gink_tasks?: boolean;
                         gink_web?: boolean | "auto"; gink_code?: boolean; gink_fit?: boolean; gink_continue?: boolean;
                         project?: string }): AsyncIterable<string>;
  /** An answer from the web, its sources listed (official ones first); { withSources: true } adds them as data. */
  search(question: string): Promise<string>;
  search(question: string, options: { withSources: true }): Promise<{ answer: string; sources: Source[] }>;
  /** The sources under an answer's "Sources", each with its site's real logo. */
  sources(text: string): Source[];
  /** An answer about a photo (like the Live camera); careful with anything about health. Gink Pro. */
  see(photo: Uint8Array | ArrayBuffer | string, options?: { question?: string; model?: string }): Promise<string>;
  /** An answer about a video from its frames (in a browser, videoFrames() takes them). Gink Pro. */
  watch(frames: Array<Uint8Array | ArrayBuffer | string>,
        options?: { question?: string; model?: string; name?: string; duration?: number; times?: number[] }): Promise<string>;
  image(prompt?: string, options?: { idea?: string; subject?: string; style?: string;
    aspect_ratio?: "1:1" | "16:9" | "9:16" | "4:3" | "3:4"; photo?: Uint8Array | string }): Promise<Uint8Array>;
  imageIdeas(): Promise<{ styles: Array<{ id: string; description: string }>;
    ideas: Array<{ id: string; title: string; prompt: string; example_subject: string; style: string; aspect_ratio: string }>;
    looks: Array<{ id: string; title: string; prompt: string; example_subject: string; style: string; aspect_ratio: string }> }>;
  models(): Promise<string[]>;
  exportAccount(): Promise<Uint8Array>;
  status(): Promise<{ status: "ok" | "degraded" | "down" | "notice"; message: string;
    components: Record<"chat" | "images" | "search" | "email" | "storage", "ok" | "degraded" | "down">; checked: number }>;
}

export default Gink;
