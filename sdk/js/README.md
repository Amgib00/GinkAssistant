# gink-ai (JavaScript / TypeScript)

The Gink API: managed agents with live steps, persistent workspaces, chat with live information, web search and
images. Node 18+, Deno, Bun (anything with `fetch`).

```js
import { Gink, videoFrames } from "gink-ai";

const gink = new Gink();                    // GINK_API_KEY (create one at https://gink-server.onrender.com/developers)
const it = await gink.interactions.create({
  input: "Plot solar energy growth in my country since 2015 and write slides in HTML",
  environment: "remote",
});
console.log(it.output_text, it.files_changed);

for await (const event of gink.interactions.stream({ input: "Add this year's numbers", previous_interaction_id: it.id })) {
  console.log(event.type, event.data);      // step, status, done
}

const env = await gink.environments.get(it.environment);
console.log(await env.text("slides.html"));
console.log(await gink.chat("What's the weather where I am right now?"));
const { answer, sources } = await gink.search("When is the next election in my country?", { withSources: true });
for (const s of sources) console.log(s.official ? "official" : "        ", s.title, s.url, s.icon);   // official first, real logos
const png = await gink.image("my dog", { idea: "statue", photo: dogPhotoBytes });   // see gink.imageIdeas()
console.log(await gink.see(photoBytes, { question: "what's wrong with this?" }));  // about a photo (Gink Pro)
const { frames, duration } = await videoFrames(fileInput.files[0]);                // in a browser: a video's frames
console.log(await gink.watch(frames, { duration, question: "what happens here?" })); // about a video (Gink Pro)
const news = await gink.news();                                                    // today's stories, with their videos
for (const n of news) console.log(n.source, n.title, n.video);                    // { kind: "youtube", id } | { kind: "file", url }...
const brief = await gink.briefing({ city: "Accra, Ghana" });                       // your morning briefing (0.1.171)
const papers = await gink.research("microplastics in drinking water", { kinds: "papers" });   // with licences (0.1.172)
for (const r of papers) console.log(r.title, r.url, r.license.name);
const note = await gink.audio.speech("See you at 6!", { format: "opus" });           // a voice note (Ogg/Opus)
console.log(brief.markdown);                                                       // weather, today's plans, a headline
const mem = await gink.chatMemory(messages, { memory: mem0 });                     // a conversation's own memory
// keep { role: "system", content: mem.system_message } at the top once older messages no longer fit
const reel = await gink.readLink("https://www.facebook.com/reel/2322629778521786");  // a link, opened by Gink
console.log(reel.kind, reel.author, reel.text, reel.seen);                           // "reel", who, caption, its picture
const sheet = await gink.readFile(fileInput.files[0]);                              // PDF, Word, Excel, PowerPoint...
const fixed = await gink.files.edit(docBytes, { name: "report.docx", instruction: "replace 2025 with 2026 everywhere" });
console.log(fixed.changes, fixed.summary); const newDoc = fixed.bytes();             // the same format, its look kept
const exact = await gink.files.edit(xlsxBytes, { name: "budget.xlsx", edits: [{ op: "set", at: "Budget!B4", value: "=SUM(B2:B3)" }] });
const pdf = (await gink.files.convert(docBytes, "pdf", { name: "report.docx" })).bytes();   // pdf, docx, pptx, md, csv, png...
const deck = await gink.files.make("pptx", "Harvest plan", { content: "## Week 1\n- Clear the field\n## Week 2\n- Plant" });
const site = await gink.websites.create("A page for Kofi's tailoring shop in Kumasi"); // hosted by Gink: site.url
const made = await gink.chat("Chart my sales by month", { gink_artifacts: true, gink_fit: true });
for (const a of gink.artifacts(made)) console.log(a.kind, a.filename);   // page, react, chart, table, slides, ...

// projects: the same as the Workspace in Gink's apps -- chats, files and instructions together
const trip = await gink.projects.create("Kyoto in April", { kind: "travel" });     // gink.projects.kinds() lists them
await gink.projects.addFile(trip.id, null, { name: "notes.md", text: "We like quiet temples." });
console.log(await gink.chat("Plan day two", { project: trip.id }));                  // an answer that knows the project
const check = await gink.interactions.create({ input: "Price the trip in yen", project: trip.id, effort: "high" });
// agents plan, check facts in more than one source, work out numbers exactly and review their answer first
const run = await gink.code.run("print(sum(range(10)))");                           // where the sandbox is switched on
```

Workspaces: `await gink.workspace.get()`; admins of one in healthcare mode: `await gink.workspace.safety({ days: 30 })`
(counts only: patient details removed or stopped, photos checked -- never words).

`see()` works like the Live camera: Gink works out what the photo needs and is careful with anything about health.
Agents check their whole environment before they finish and fix what they find (`env.check()` to check one yourself).

Scheduled agents: `await gink.schedules.create({ input: "Update report.md with today's news", every: "daily", at: "08:00" })`.

Webhooks: pass `webhook_url` to interactions or schedules; in your server,
`const event = await verifyWebhook(rawBody, req.headers["gink-signature"], secret)` (`import { verifyWebhook } from "gink-ai"`).

Places and the full map (0.1.174): `const found = await gink.places.nearby("pharmacies", { near: "Yaba, Lagos" })`
(real places from OpenStreetMap, nearest first, with whether each is open now), `await gink.places.details(found.places)`
(hours, address, phone, website, a photo with its credit -- a rating only when the server has a ratings source, never
made up) and `gink.places.mapUrl(found)` -- the full map in a browser (`import { mapUrl } from "gink-ai"` works too).

Slow or dropping connections: every call is tried again by itself after a dropped connection or while the server
restarts, with an `Idempotency-Key`, so the server does it once (`new Gink({ maxRetries: 6, retryFor: 600000 })` for
more patience). `for await (const piece of gink.chatStream("Explain how a mobile-money transfer works"))` picks up where
the answer stopped; `gink.interactions.events(id, { after: 12 })` gives an agent's steps after the 12th; files over
4 MB go up in parts that carry on (`await gink.uploads.create(file)`).

Big files and archives (0.1.175): any file up to 2 GB -- a File from an `<input>`, or in Node a path -- goes up piece by
piece (`onProgress(sent, total)`; the same file again carries on where it stopped) and is read in pieces on the server:

```js
const found = await gink.files.read("site-backup-2026.tar.gz", { onProgress: (sent, total) => console.log(sent, total) });
console.log(found.text);                                    // what's in it, its README read, the list of files
const named = await gink.uploads.entries(found.upload_id, { mentioned: "what does wp-config.php set?" });
const one = await gink.uploads.entry(found.upload_id, named.data[0].path);         // read the way Gink reads any file
const logo = await gink.uploads.download(found.upload_id, "backup/uploads/logo.png");   // a Blob, as it is
```

Keep your API key on your server: never in a web page anyone can open.
Guide: https://gink-server.onrender.com/developers/agents
