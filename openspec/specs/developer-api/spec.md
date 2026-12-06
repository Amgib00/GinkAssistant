# Developer API

## Purpose
An OpenAI-compatible API, with keys, limits, logs, batches and a console, for people building on Gink.

## Requirements

### Requirement: API keys
The system SHALL let a signed-in person create up to 10 keys (prefix gink_live_), show each key once, store only its hash, and revoke it at any time.

#### Scenario: Revoked key
- **WHEN** a revoked key is used
- **THEN** the request is refused with 401 and a message saying the key isn't valid

### Requirement: OpenAI-compatible chat
POST /v1/chat/completions SHALL accept the OpenAI request format (including stream: true and tools) and SHALL use Gink Crystal when no model is given.

#### Scenario: No model
- **WHEN** a request has messages but no model
- **THEN** it is answered with Gink Crystal (GPT-OSS 120B) instead of failing

#### Scenario: Malformed request
- **WHEN** the body has no messages list
- **THEN** the answer is 400 with a message saying what to send

### Requirement: Limits
API requests SHALL share the account's daily allowance with the apps, and each key SHALL be limited per minute (GINK_API_PER_MINUTE, default 30) with 429 and Retry-After.

#### Scenario: Per-minute limit
- **WHEN** a key makes more requests in a minute than allowed
- **THEN** it receives 429 with a Retry-After header

### Requirement: Published description
The server SHALL publish an OpenAPI 3.1 description of only the public /v1 endpoints at /v1/openapi.json, and SHALL NOT publish an automatic list of all its endpoints.

#### Scenario: Looking for internal endpoints
- **WHEN** someone opens /docs, /redoc or /openapi.json
- **THEN** they get 404, and /v1/openapi.json mentions no owner or admin endpoint

### Requirement: Request logs without contents
Every Developer API request SHALL be logged with its time, key, endpoint, model, status, duration and token counts (including for streamed answers), never its contents, and kept 30 days.

#### Scenario: Private message
- **WHEN** a request contains private text
- **THEN** the text appears nowhere in the logs or the database, while its tokens are counted

### Requirement: Developer console
/developers SHALL offer, to the signed-in person: Dashboard, Playground (with generated code), API keys, Usage per key, Metrics, Logs, Batches and Docs.

#### Scenario: Requests made with a key
- **WHEN** an app makes requests with a key created in the console
- **THEN** the Dashboard, Usage, Metrics and Logs show those requests

### Requirement: Batches
POST /v1/batches SHALL accept up to 100 chat requests (each with a unique custom_id and a body), run them in the background through the same code and limits as live requests, report progress, return results as JSONL, allow cancelling, and continue after a server restart.

#### Scenario: Mixed results
- **WHEN** a batch has two valid requests and one that fails
- **THEN** it completes with 2 completed and 1 failed, and the results file has all three

#### Scenario: Restart
- **WHEN** the server restarts while a batch is running
- **THEN** the batch resumes and finishes the remaining requests

#### Scenario: Someone else's batch
- **WHEN** another account asks for a batch's results or cancels it
- **THEN** the answer is 404

### Requirement: Device sign-in for the CLI
`gink login` SHALL sign in through the browser: the CLI shows a short code (no vowels, expiring in 10 minutes), the signed-in person sees at /device what is asking with a warning to continue only if they started it, and on approval the CLI receives a new API key exactly once; code guessing and starts SHALL be limited and approvals recorded in Security history.

#### Scenario: Someone else's code
- **WHEN** a person is asked by someone else to enter a code
- **THEN** the page tells them to choose Deny, and Deny gives the device nothing

### Requirement: Real-time information in answers
Every chat request through the server SHALL include the current date and time; when the newest message asks for live data (weather, time in a place, currency, crypto prices, air quality, sunrise and sunset, prayer times), the server SHALL fetch it with a short time limit and give it to the model, time-stamped.

#### Scenario: Weather through the API
- **WHEN** a developer's request asks "What's the weather in Dakar today?"
- **THEN** the model receives Dakar's current weather and today's date before answering

### Requirement: Developers control live data
Without a place the server SHALL tell the model to ask for one, and developers SHALL be able to turn the fetching off with "gink_live": false, which is never sent on to the AI service.

#### Scenario: Turning it off
- **WHEN** a request sets "gink_live": false
- **THEN** nothing is fetched, the date is still included, and the setting is removed before the AI service

### Requirement: Scheduled agents
Developers and console users SHALL be able to schedule an agent task hourly, daily or weekly at a time in a time zone; each due run SHALL start an ordinary interaction in the schedule's environment, and schedules SHALL be pausable, runnable on demand and deletable.

#### Scenario: Every morning
- **WHEN** a schedule says daily at 08:00 in Europe/Berlin
- **THEN** at 08:00 Berlin time an interaction runs in its workspace and the next run is the following morning

#### Scenario: Paused
- **WHEN** a schedule is paused
- **THEN** it doesn't run until it's resumed

### Requirement: Signed webhooks
Interactions and schedules SHALL accept a webhook_url (https, public internet addresses only); when a run ends Gink SHALL POST the interaction to it, signed with the account's webhook secret in the Gink-Signature header, retrying a few times, without delaying the API's answer.

#### Scenario: A finished scheduled run
- **WHEN** a schedule with a webhook_url finishes a run
- **THEN** the URL receives {"type": "interaction.completed", "data": ...} with a signature the SDKs can verify

### Requirement: Scheduled tasks in the API
The API SHALL offer `/v1/tasks` to create, list, read (with the latest results), change, pause, resume, run (optionally waiting for the result) and delete scheduled tasks for the key's account, with the same limits as the apps; both SDKs (`tasks`) and the CLI (`gink tasks`) SHALL use it.

#### Scenario: Run and wait
- **WHEN** a developer runs a task with wait true
- **THEN** the answer has the task, its status and the result's text

### Requirement: Chat options that work like Gink's apps
Chat requests SHALL accept `gink_tasks` (a schedule block for later or repeated requests), `gink_artifacts` (finished things in titled blocks), `gink_code` (GitHub repositories read) and `gink_web: "auto"` (linked pages read and the web searched when needed); the SDKs SHALL read schedule blocks (`schedules_in` / `schedulesIn`) and artifacts (`artifacts()` with kind, file name and version).

#### Scenario: Saving artifacts
- **WHEN** `gink --save-artifacts site "make a landing page"` runs
- **THEN** the page is saved in the site folder under a file name from its title

### Requirement: Tool slips are asked again
When a model calls a tool it wasn't given, calls one that isn't in the request's list, or writes a broken call, the server SHALL ask again by itself (without tools as plain text when none were given, with a note when they were, then on another model) before answering -- for chat completions, streamed or not, managed agents and scheduled tasks; developers still get any other error in the OpenAI format.

#### Scenario: Tool choice is none
- **WHEN** the AI provider answers "Tool choice is none, but model called a tool"
- **THEN** the caller gets an answer, not that error

### Requirement: Videos in the SDKs
The SDKs SHALL send a video the way the apps do: up to five frames in order, after a sentence that says what they are and when they were taken (`watch()`, `video_parts()` / `videoParts()`, `videoFrames()` in a browser), and the CLI SHALL take the frames with ffmpeg (`gink watch`).

#### Scenario: A clip from the command line
- **WHEN** someone runs `gink watch clip.mp4 "what happens?"` with ffmpeg installed
- **THEN** a few frames go to Gink in order and the answer is streamed

### Requirement: Fitting to the model's limits
A chat completion SHALL fit the model's limit by shrinking only the room for the answer, or go to another model that takes it (saying which in X-Gink-Model); with "gink_fit": true, older messages and earlier versions of an artifact MAY be left out like in Gink's apps. When the AI service refuses, the developer SHALL get its error with its status but without Gink's own account details, and a 413 SHALL mention "gink_fit". The SDKs SHALL know the artifact kinds react, chart, table and slides.

#### Scenario: A long conversation
- **WHEN** a developer sends a conversation larger than the model's limit with "gink_fit": true
- **THEN** the answer comes, with the oldest turns left out

#### Scenario: A refusal
- **WHEN** the AI service refuses a request as too large
- **THEN** the error says so with the limit, and has no organization id or upgrade link

### Requirement: Links in the API
`POST /v1/links/read` ({"url"}, {"urls"} up to three, or {"text"}; "look" and "listen" false to skip pictures or audio) SHALL return each link's site, kind, title, author, date, length, counts, caption, words, what its picture shows, what's said in it and why not, with "for_ai", the note Gink's chat gives the AI. The Python and JavaScript SDKs and the CLI (`gink read URL`) SHALL use it, and "gink_web": "auto" SHALL open links in chat the same way.

#### Scenario: A reel through the API
- **WHEN** a developer reads https://www.facebook.com/reel/2322629778521786 with client.read_link
- **THEN** they get kind "reel", the site "Facebook" and what could be seen of it

#### Scenario: Too many links
- **WHEN** a developer sends four links at once
- **THEN** the answer is a 400 "too_many_links"

### Requirement: Files in the API
POST /v1/files/read (a multipart file, or JSON with a data: URL or base64) SHALL return a file's text -- PDF, Word, Excel, PowerPoint, LibreOffice, text and code -- with its name, size in characters, pages or slides; over 20 MB SHALL be a 413; photos and videos SHALL point to see() and watch(). The Python and JavaScript SDKs and `gink read FILE` SHALL use it.

#### Scenario: A slide deck
- **WHEN** a developer reads plan.pptx with client.files.read
- **THEN** they get every slide's text in order, with the number of slides

### Requirement: Websites in the API
/v1/websites SHALL make a website from a description, publish one from HTML, change one with an instruction, list them, show one with its HTML and take one down, with the apps' limits and cleaning; errors SHALL use the API's error shape. The SDKs and `gink site` / `gink sites` SHALL use it.

#### Scenario: A bakery's page
- **WHEN** a developer calls client.websites.create("A page for Ama's bakery in Accra")
- **THEN** they get its id, title and address under /s/

### Requirement: Documents in environments
An environment SHALL accept PDF, Word, Excel, PowerPoint and LibreOffice uploads by their file ending, SHALL list them as documents, and agents SHALL read their text with read_file.

#### Scenario: An agent reads a menu
- **WHEN** a developer uploads menu.pdf to an environment and asks an agent about a price on it
- **THEN** the agent reads the PDF's text and answers from it

### Requirement: Chat memory and the news in the API
The API SHALL offer a conversation's own memory (POST /v1/chat/memory, with a system message to send back), today's news stories with their videos (GET /v1/news), and "gink_continue" for answers cut off by their length; both SDKs and the CLI SHALL offer the same.

#### Scenario: A developer keeps a long conversation on track
- **WHEN** a developer posts a conversation's newest messages and its memory to /v1/chat/memory
- **THEN** the reply has the updated summary, facts and a system message for the next request

### Requirement: Memory edits and usage in the API
The API SHALL let developers change a memory's words while keeping its id, and read today's allowance with each of the last days' messages, images and songs, the same as Settings; the SDKs and the CLI SHALL offer both.

#### Scenario: Editing a memory
- **WHEN** a developer sends PATCH /v1/memories/{id} with new text
- **THEN** the memory keeps its id with the new words, and an unknown id gets a not_found error

#### Scenario: Usage over time
- **WHEN** a developer asks GET /v1/usage?days=14
- **THEN** they get today's used and limit, the plan, when it resets, and 14 days, oldest first and today last

### Requirement: Files changed in the API
POST /v1/files/edit SHALL change a file in its own format from an instruction (Gink's AI works out the edits; it counts as a message) or from exact edits (no AI), returning the file, what changed and what couldn't, with errors in the API's error shape. `gink edit` and both SDKs' files.edit SHALL use it.

#### Scenario: An exact edit
- **WHEN** a developer sends budget.xlsx with the edit {"op": "set", "at": "Budget!B4", "value": "=SUM(B2:B3)"}
- **THEN** the workbook comes back with that formula in B4 and its other cells, styles and tables as they were

### Requirement: Files converted and made in the API
POST /v1/files/convert SHALL give a copy of a file in another format, POST /v1/files/make SHALL make a new Word, PowerPoint, PDF, Excel, CSV, Markdown, web page or JSON file, and /v1/files/read SHALL add a document's numbered parts (view). `gink convert`, `gink make` and both SDKs' files.convert and files.make SHALL use them.

#### Scenario: A deck from Markdown
- **WHEN** a developer calls client.files.make("pptx", "Harvest plan", "# Harvest plan\n## Week 1\n- Plant")
- **THEN** they get Harvest plan.pptx with a slide for the title and one for Week 1

### Requirement: The morning briefing in the API
POST /v1/briefing SHALL give the key owner's morning briefing (the weather in a given city, today's plans from the tasks, reminders and events their devices sync, a headline), at the time they send, with each part able to be left out. `gink briefing`, both SDKs' briefing() and a morning_briefing tool for managed agents that use the web SHALL use it.

#### Scenario: A briefing for Lagos
- **WHEN** a developer calls client.briefing(city="Lagos, Nigeria", units="f")
- **THEN** they get Markdown with Lagos' weather in Fahrenheit and their synced plans for today, and the words Gink reads aloud

### Requirement: Research in the API
POST /v1/research SHALL return records from the research sources -- each with source, kind, title, url, authors,
date, summary, ids, license and relations -- choosing the sources from the query's words unless kinds are given; GET
/v1/sources SHALL return the written register of the sources and their terms. Chat SHALL take "gink_research". The CLI
(gink research, gink sources) and both SDKs (research(), researchSources()/research_sources()) SHALL use them.

#### Scenario: Papers with their licences
- **WHEN** a developer calls client.research("rain gardens", kinds="papers")
- **THEN** each record has its DOI link and its licence, such as CC BY 4.0

### Requirement: Audio in the API
/v1/audio/speech SHALL give WAV, MP3, Opus, AAC or FLAC; /v1/files/edit SHALL change audio files; /v1/files/convert
SHALL turn audio into another format and a video's sound into audio; /v1/files/make SHALL speak text as audio.

#### Scenario: A voice note
- **WHEN** a developer runs gink say "See you at 6" -o note.ogg
- **THEN** note.ogg is an Ogg/Opus voice note in Gink's voice

### Requirement: Licensed sources for Gink's model
Gink's own model SHALL learn only from sources in a written register whose licence allows training, each with a
written licence file; data the owner licenses or buys SHALL need a signed licence, records of conversations people's
opt-in, and nothing non-commercial, no-derivatives, unlicensed or another AI's output. Every record SHALL keep its
metadata and relations, and every training row SHALL be traceable to its source and licence.

#### Scenario: An unsigned licence
- **WHEN** the owner registers their company's manuals with the licence template but hasn't signed it
- **THEN** build_sources.py --check says the source is out because its licence isn't signed yet

### Requirement: Idempotency keys in the API
The Developer API SHALL accept an Idempotency-Key on POST, PUT, PATCH and DELETE and give a retry the first answer; a
key used again with a different request SHALL get 422.

#### Scenario: A retried file edit
- **WHEN** a developer's /v1/files/edit request is sent twice with the same key
- **THEN** the file is changed once and both answers are the same

### Requirement: Resumable chat streams in the API
Chat streams SHALL be resumable: "gink_resume" names the answer, GET /v1/chat/completions/resume/{id}?from=N gives the
rest and DELETE stops it; "gink_resume_from" asks for the rest of a partial answer, joined without repeats.

#### Scenario: A stream cut by a train tunnel
- **WHEN** a developer's chat_stream() loses its connection halfway
- **THEN** the SDK resumes it from the last piece it received and the text has nothing repeated or missing

### Requirement: Uploads in parts
Large files SHALL go up in parts (POST /v1/uploads, PUT /v1/uploads/{id}?offset=N, GET /v1/uploads/{id}), up to
2 GB by default in parts of up to 8 MB, and be used with "upload_id" by /v1/files/read (a big file read in pieces),
/v1/files/edit and /v1/files/convert (up to 100 MB); the same "fingerprint" and size SHALL carry on an upload already
started.

#### Scenario: An upload that picks up again
- **WHEN** an upload stops at 3 of 10 parts
- **THEN** GET /v1/uploads/{id} says 3 parts arrived and the next PUT continues from there

### Requirement: Resilient CLI and SDKs
The CLI and both SDKs (0.3.27) SHALL retry by themselves with an Idempotency-Key, resume chat and agent streams, and
upload large files in parts.

#### Scenario: A server restarting during a call
- **WHEN** the server answers 503 while it restarts
- **THEN** the SDK waits and tries again, and the call succeeds once the server is back

### Requirement: Places API
The Developer API SHALL offer GET /v1/places/nearby (q, or kind with near or lat and lon) and POST /v1/places/details (up to 10 places), and chat with "gink_maps" SHALL find real places first; the CLI and both SDKs (0.3.28) SHALL offer them and a link to the full map.

#### Scenario: Pharmacies near Pikine
- **WHEN** a developer calls client.places.nearby("pharmacies", near="Pikine, Senegal")
- **THEN** real pharmacies come back nearest first with whether each is open now, and map_url opens them on the full map

### Requirement: Archives in the API
The Developer API SHALL list an uploaded archive's files (GET/POST /v1/uploads/{id}/entries, with prefix or
mentioned), read one (POST /v1/uploads/{id}/entry) and give one as it is (POST /v1/uploads/{id}/download), with paths
in the request body; POST /v1/environments/{id}/import SHALL put a ZIP sent in parts into an agent's environment. The
CLI and both SDKs (0.3.29) SHALL stream files from the disk with progress.

#### Scenario: One file from a backup
- **WHEN** a developer reads site-backup.tar.gz with client.files.read and calls client.uploads.entry(id, "backup/wp-config.php")
- **THEN** the file's text comes back, read from the archive on the server
