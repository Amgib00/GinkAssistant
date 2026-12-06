# Changelog

## 0.1.175 (December 2026)

- Big files, anywhere in Gink:
  - Any file up to 2 GB -- a ZIP or TAR of a whole project, a database, a long log or recording, a disk image -- goes
    up in parts that carry on after a dropped connection. On a fast line the parts grow (fewer requests); on a slow one
    they shrink. The chip says how much is up and how long is left ("312 of 812 MB · 3 min left"), and removing it
    stops the upload and deletes what's up
  - The same file dropped again -- after a reload, or a lost connection -- carries on where it stopped
  - Gink reads a big file in pieces and never whole: an archive's folders, kinds and files and the ones that explain it
    (a README, package.json, pyproject.toml...), the text of a big PDF's first pages, a Word, Excel or PowerPoint file
    made big by its pictures (its text, without them), a long log's or CSV's start and end and how many lines, a
    database's tables, a long recording heard
  - Ask about a file inside an attached archive -- "what does src/routes.py do?" -- and Gink reads that file and
    answers from it, in that message or later in the chat (the archive stays on the server for an hour)
  - Nothing is unpacked to disk, and a file that would unpack to far more than it takes packed (a "zip bomb") is
    listed, never read
- The apps take files of any size: from the + menu (any kind of file now) or dropped on the window -- read where they
  are on your device. A long recording is sent to be heard in parts
- Gink Genie unpacks a big ZIP into a project (sent in parts first)
- For developers: uploads up to 2 GB (parts of up to 8 MB; "fingerprint" carries on an upload already started); a big
  file read with /v1/files/read is read in pieces (an archive answers with "entries"); GET/POST
  /v1/uploads/{id}/entries (mentioned: the files a message names), POST /v1/uploads/{id}/entry and
  /v1/uploads/{id}/download; POST /v1/environments/{id}/import puts a whole project into an agent's environment. The
  CLI (gink read FILE --files, --entry PATH) and both SDKs 0.3.29 read files from the disk piece by piece, with
  progress (client.uploads.entries / entry / download, env.import_zip; gink.uploads.*, env.importZip)
- Privacy: an upload's parts are encrypted on the server's disk with a key only in its memory, read back in pieces and
  deleted after an hour; a file is decrypted to the disk only while a tool that needs one reads it (ffmpeg for audio,
  SQLite for a database), then deleted at once. The server's log no longer shows anything after "?" in an address,
  and file paths and messages for an archive go in the request's body, never its address

## 0.1.174 (December 2026)

- The full map, in the apps and on the web:
  - Each place is a pin with its rating -- or, when there's none, a picture of what kind of place it is -- and its
    name under it. Ratings come only from a ratings source (Foursquare, when the server's owner sets it up): Gink
    never makes one up
  - A card for each place over the bottom of the map: its photo, rating and kind, and whether it's open now ("Open ·
    Closes 10 PM", "Closed · Opens 8 AM Mon") -- worked out on the device from the place's own hours and time zone, so
    it stays right later and offline
  - Tap a card to find the place; tap it again for its details: hours for each day, address, phone, website,
    directions in your own maps app, and where each thing comes from (OpenStreetMap, the photo's author and licence)
  - Photos of the places under the map, each with what to do there ("Catch a train anywhere")
  - A night-blue dark map
  - "Open the full map": the map in a page of its own (/map), with a search bar ("pharmacies near Yaba, Lagos") and
    chips for restaurants, cafés, bars, hotels, pharmacies, banks and ATMs, markets and things to see around the
    middle of the map. Its places travel after the # in its address, which browsers never send to a server
- Real places in answers: "cafés in Osu, Accra", "pharmacie à Cocody", "where can I eat near me?" -- Gink finds
  real places on OpenStreetMap before answering and uses their exact names and places (for "near me": the city your
  device sends, or your saved home place; with Location metadata off, Gink asks where)
- Everything about a map's places comes in one request and is kept on the device, so a slow connection waits once;
  Data saver leaves out the photos
- Gink Genie and the developer console show maps (the full map in a frame), and pages Genie makes can show Gink's map
- For developers: GET /v1/places/nearby (q="bars near Westlands", or kind with near or lat and lon) and POST
  /v1/places/details; chat with "gink_maps": true finds real places first. The CLI (gink places "..." --open,
  gink map PLACE --open) and both SDKs 0.3.28 (client.places.nearby / details / map_url, gink.places.*, mapUrl)
- The privacy policy says what the map sends where: only place names and coordinates, to OpenStreetMap, Wikimedia,
  Open-Meteo -- and Foursquare only when the server's owner set it up

## 0.1.173 (December 2026)

- Gink works on slow or patchy internet:
  - An answer whose connection drops keeps being written on Gink's server, and picks up from where it stopped when
    the connection is back -- nothing repeated, nothing missing. Reload the page mid-answer and it's there too
  - A message sent with no signal stays in the chat and goes when you're back online ("Waiting for the connection")
  - Sign-in, codes, file changes, Genie's long fixes, tasks and Media Studio try again by themselves after a dropped
    connection or while the server wakes up -- and the server does each one once (a code isn't sent twice, a file
    isn't changed twice, an accepted code isn't refused)
  - Tasks, reminders and everything else you change offline sync within seconds of the connection coming back
  - A line at the top says when Gink is offline, reconnecting or back online
  - Settings > General > Data saver (Auto / On / Off): smaller photos and video frames, fewer background checks.
    Auto turns it on when your device asks to save data or the connection is slow
  - Gink on the web opens without internet (your chats are in your browser already) and loads faster: pages are
    compressed and only downloaded again when they change
- Agents keep going on the server when your connection drops, and their live steps pick up where they stopped (the
  developer console, the API, the CLI and both SDKs); a run cut off by a server restart carries on by itself. The
  apps' agent mode waits for the connection and goes on with the same step
- Drag and drop any file -- or a whole folder -- anywhere on the chat. Files Gink can't fully read are still attached
  and described: what they are and their size, what an archive or database holds, the words inside an old Office
  file; TIFF, BMP, PSD and other pictures become pictures Gink can see. On the web, files over 4 MB go up in parts
  that continue after a dropped connection (up to 100 MB), with their progress on the chip. Genie takes whole folders too
- For developers: an Idempotency-Key on any POST, PUT, PATCH or DELETE gives a retry the first answer; chat streams
  resume ("gink_resume", GET /v1/chat/completions/resume/{id}?from=N, "gink_resume_from"); agent events resume
  (GET /v1/interactions/{id}/events?after=N); large files go up in parts (POST /v1/uploads, then upload_id in
  /v1/files/read, /edit and /convert). The CLI and both SDKs (0.3.27) retry by themselves, resume chat_stream() /
  chatStream() and agent streams, and upload large files in parts
- The privacy policy says how long Gink's server keeps these: an answer being written, in memory only, 15 minutes at
  most after it ends; a request's answer kept for a retry, in memory only, 10 minutes; a file sent in parts, encrypted
  with a key only the server's memory holds, deleted after an hour unused

## 0.1.172 (December 2026)

- Gink shows its work: the steps it takes for an answer appear above it as it works, each with its own mark --
  "Searching the web", "Opened youtube.com", "Watched the whole YouTube video", "Looked in OpenAlex: 5 papers" --
  in the apps and on the web
- Research beyond the open web: when a question needs it, Gink looks by itself in scholarly papers (OpenAlex, arXiv,
  PubMed), books (Open Library, Project Gutenberg), a GitHub repository's commit history, openly licensed pictures
  and sounds (Openverse), country data (World Bank) and public figures' profiles (Wikidata, Wikipedia). Every record
  comes with its source, its relations (citations, subjects, a commit's parents, a person's occupations and awards)
  and its licence, and the answer cites them. Settings > Capabilities > "Research beyond the web" turns it off
- People: "who is Wangari Maathai?" gets what public sources say about a public figure, with sources. Gink still
  never says who someone is from their face: it names a person in a photo only when the photo itself says who
  (a caption, a name badge, a credit), and never looks up private people or where anyone lives
- Whole videos from links: a YouTube link is watched from start to end, with what's said and when, so you can ask
  about any moment of it (other video links: moments from across the video and the first 30 minutes of what's said)
- Audio, like a messaging app and more:
  - Voice notes and audio files you attach (MP3, WAV, M4A, OGG/Opus, FLAC, AMR...) are heard line by line with their
    times -- ask what's said, summarise, translate
  - Change them in their own format: "trim the first 5 seconds", "cut out the part where I cough", "speed it up",
    "make it louder", "remove the background noise", "fade it out", "make it an MP3"
  - "Make an MP3 saying welcome to the shop", "create a voice note for my team": spoken in Gink's natural voice,
    as MP3, WAV, OGG, M4A or FLAC
  - Any reply can be a voice note (the new Voice note button), and on the web a voice message gets a voice note back:
    play, a waveform you can tap to jump, 1x / 1.5x / 2x, download
- Live keeps watching (opt-in): with your screen or camera shared, Gink looks again when the picture changes and
  speaks up; a question asked out loud is answered out loud, Gink waits until it has finished speaking before it
  listens again, and the answer has a Copy button. Settings > Voice > "Keep watching in Live"
- Agents: running code is on by default -- each Gink server checks its sandbox first and switches it on only when
  that passes. Agents search, read pages and look in research sources by themselves when a task needs it
- Developer console, rebuilt: answers are formatted (no more raw ** or ```), every answer and code block has a copy
  button, the playground shows each step and can ask again or export the conversation, agents show a timeline of
  what they did with their marks, a Run code option, and two new pages -- Research (records with their licences and
  the register of sources) and Audio (speech in Gink's voices as MP3/OGG/WAV/M4A/FLAC; recordings heard with times)
- Gink's own model: a written register of licensed sources (tools/gink_model/sources) -- books and long-form
  writing, code with its full commit history, conversation and workflow records with people's opt-in, image, audio
  and video archives -- each with a written licence; your own or bought data needs a signed licence (a template is
  included). build_sources.py lets in only what the licences allow, keeps every record's metadata and relations,
  and writes a datasheet and the credits; build_mix.py --sources adds them with a provenance file
- For developers: POST /v1/research, GET /v1/sources, "gink_research" in chat; /v1/audio/speech in MP3, Opus, AAC,
  FLAC or WAV; audio in /v1/files/edit, /convert (a video's sound too) and /make; the research_sources agent tool;
  gink research, gink sources and gink say -o note.ogg in the CLI; client.research() / gink.research() in both
  SDKs (0.3.26)
- The privacy policy now lists what these send and to whom (a shared YouTube video's address to Google's Gemini,
  the words of a research search to the open sources, voice notes and audio files to Groq to be heard); the apps,
  the web app, Genie and the console tell you once

## 0.1.171 (December 2026)

- Gink on the web does everything its menus offer -- nothing says "That's available in the Gink app" any more:
  - + > Add photos or files opens your browser's file picker (it did nothing), for photos, videos and documents
  - + > Morning briefing: your briefing in its own chat -- the weather where you are, today's plans from the tasks,
    reminders and events your devices sync, the overdue ones, a headline, and the chats you were in the middle of
    (with Continue). It also comes by itself each morning while Gink is open in a tab, at your briefing time or the
    first time you open Gink that morning (until noon), and it's read aloud when that's on
  - + > Tasks & reminders: the same tasks, reminders and events as in the apps, on the web too. Add one in your own
    words ("remind me to call Ama at 5pm", "add buy seeds to my list"), tick it off, see the steps of a task, filter,
    delete -- it syncs both ways. A reminder that comes due while Gink is open in a tab tells you, with Done. (Alarms
    and timers ring on the phone or computer that set them.)
  - + > Identify a song listens through your microphone for 8 seconds and says what's playing, in the chat
  - + > Today's news, + > New chat and Media Studio work too
  - Media Studio on the web, from the sidebar, the + menu or "Make an image": the ideas, styles and shapes, starting
    from a photo, the images left today, and a gallery kept in your browser -- open, save, reuse the prompt, delete
  - The Workspace's "Tasks and reminders" button, and a briefing's Continue links, open in the browser
- Settings on the web: Test notification, the natural voice test, your profile photo (it follows you to the apps),
  your city (or "Use my approximate location"), Use memories in answers, and the briefing's time and Try it now. The
  AI knows the city you set, as in the apps
- Fixes: messages at the start screen ("budget.pdf is over 20 MB") were invisible; another account signing in to the
  same browser could still see the last one's memories and profile; a change made while Gink was syncing waited a
  minute; Settings > Account could fail to open before its details arrived; the name you sign in with fills an empty
  profile on the web, as in the apps; the apps' Tasks page is called Tasks & alarms again (not Workspace)
- For developers: POST /v1/briefing (your briefing, with the weather for a city, your synced plans and a headline),
  gink briefing in the CLI, and client.briefing() / gink.briefing() in both SDKs (0.3.25)

## 0.1.170 (December 2026)

- Long chats are read whole: Gink reads your whole chat in one go, however long it gets -- "This chat has grown too
  long" is gone. When a chat is longer than the AI can take at once, its older messages are folded, never dropped:
  your own words, and the details that matter for what you're asking now (names, numbers, amounts, dates, a phrase
  in quotes, "what I said at the start", "message 12"), stay word for word, and the rest is summed up with the
  number of each message. A very long message of yours is read by the parts that matter most
- Opening a chat shows all of it, in the apps and on the web, and the CLI and Gink's agent read the whole chat too
- Files stay with their chat: a document you attach once stays with the chat on your device, so later messages can
  ask about it -- or change it -- without attaching it again. A chat's memory keeps names, numbers, amounts, dates and
  choices exactly as they were written, with the message each one came from
- Gink changes files in their own format: Word, Excel, PowerPoint, LibreOffice, CSV, text and code, PDFs (remove,
  keep or turn pages, fill in a form, change its title) and pictures (resize, crop, turn, flip, black and white,
  smaller, another format). Attach a file and say what to change ("replace 2025 with 2026 everywhere", "add a row
  for transport: 120 in March", "translate the slides into French"), or ask about a file already in the chat. Its
  look stays: a bold word stays bold, formulas keep working, a slide keeps its layout. Gink says what it changed and
  gives you the new file; the chat keeps the newest version, so the next change builds on it
- Another format in one message: "make it a PDF", "turn it into Word", "save it as Excel", "as a web page" -- and
  pictures to PNG, JPG, WebP or PDF. Gink makes PowerPoint decks now (a slide for each heading), and an artifact's
  menu downloads it as Word, PDF, Excel or PowerPoint
- More files are read: RTF, e-books (EPUB), notebooks (.ipynb), emails (.eml) and ZIP archives, besides PDF, Word,
  Excel, PowerPoint, LibreOffice, text and code
- On your computer: Gink's agent reads any file in your home folder (a document's parts numbered, what a picture
  shows), changes it in its own format after keeping a backup, and makes a copy in another format next to it
- Gink Genie and the managed agents change documents and pictures in a project, make Word, PowerPoint, Excel and PDF
  files, turn files into other formats and look at pictures
- For developers: /v1/files/edit, /v1/files/convert and /v1/files/make, a document's numbered parts in
  /v1/files/read (view), gink edit / convert / make in the CLI, and files.edit / convert / make in both SDKs (0.3.24)

## 0.1.169 (November 2026)

- Projects in the Workspace: open Workspace in the sidebar to keep your work in projects of any kind -- work, school
  and study, coding, writing, research, a business, marketing, personal goals, travel, health and fitness, money,
  home and family, creative work, an event, a job search, a new language or paperwork. Each kind starts with
  instructions Gink follows in every chat of the project, and ideas to ask; change them as you like
- A project's chats know the project: its instructions, its files (PDF, Word, Excel, PowerPoint, text and code --
  added from your device, dropped on the project or typed in) and what its other chats decided. When the files are
  too long for one chat, Gink reads the parts that matter most for your question and names the rest
- Start a chat in a project from its page, or move a chat in from its menu in the sidebar (Move to project). Chats in
  a project show its emoji in Recents, and the project's name sits beside Gink's name at the top. Deleting a project
  keeps its chats, back in Recents. Projects sync to all your devices, the web app included, and tasks and reminders
  are one click away at the top of the Workspace
- Smarter agents: Gink's managed agents plan, search several sources and check key facts in more than one, work out
  every number exactly, think hardest when they plan and when they check, and review a substantial answer against
  the task before giving it, fixing what's missing or wrong. They can work inside a project too. Gink Genie works
  out numbers exactly as well
- For developers: projects in the API (/v1/projects), the CLI (gink projects) and both SDKs, a project's context in
  chat (gink_project) and agents (project), and agents' effort and review options. Running Python and JavaScript in
  Gink's sandbox (/v1/code/run, the agents' code tool, gink run) is built and tested, and switched on once GitHub's
  sandbox tests pass on the server

## 0.1.168 (November 2026)

- Gink on more Linux computers: a .deb for ARM computers (a Raspberry Pi 5, ARM laptops) next to the one for 64-bit
  PCs, and a Flatpak that installs on any Linux, such as Fedora, Arch, openSUSE or Mint, on both kinds of computer.
  The Flatpak has everything except the offline AI, which needs the .deb. Gink Genie comes the same ways. (An
  AppImage can't carry the web view Gink's chat is built on, so the Flatpak is the portable choice)
- Android release builds: once Gink's own release key is on GitHub (tools/make_android_key.sh makes it and adds it),
  both Android editions are release builds signed with that key, and a bundle for the Google Play Store is made
  too. Without the key, the builds stay as they were. Phones with a Gink from before the key may need to uninstall
  it once and install the new one; chats, tasks and memory come back when they sign in
- Updates fit your computer: on an ARM Linux computer Gink offers the ARM .deb, and the Flatpak edition offers the
  Flatpak
- Releases list only the files that were built, so a new kind of build can never hold a release back

## 0.1.167 (November 2026)

- The full Settings: every section has what was missing, in the apps and on the web. General has text size, chat
  width, open Gink with a new chat or your last one, follow answers as they're written, wrap long lines of code and
  spell checking, and notifications for answers that finish while you're away and for scheduled task results, with a
  sound and quiet hours (reminders and alarms you set still come)
- Gink's memory: Settings > Memory has one place for everything Gink remembers. The eye button opens it: search it,
  add something, change a memory's words, or forget one thing or everything. Changes reach your other devices
- Icons instead of words: "Share my Gink Genie sessions" has a share button, each privacy choice opens with its own
  button, and Import memory from other AI providers starts with a link button
- Voice: a soft tone when Gink listens and when it heard you, and the words on screen in voice conversations.
  Keyboard: every shortcut, with new ones to copy the last code block and delete the open chat. Account: when you
  joined and the ways you can sign in. Parental controls show each teen's messages this week, Workspace admins can
  rename the workspace and make members admins, and scheduled tasks can be edited in place
- Privacy: delete chats automatically after 30 days, 90 days or a year (pinned chats stay), and delete all shared links
  at once. Billing: a receipt for each payment. Usage: images made today, a bar for each of the last 30 days, and what
  counts as a message
- Capabilities: how hard Gink thinks, and whether answers open links, watch videos, show maps and artifacts, and let
  you run code. Personalization: about you, and units, temperature and time formats. Location: saved places for home
  and work, and your time zone. Morning briefing: which days, and what's in it
- Storage: what Gink keeps in this browser, and where its folder is on a computer. Connected apps: disconnect all, and
  manage Gink's access in your Google Account. Sync: sync everything again, and what syncs. Advanced: check for
  updates, the developer platform, copy diagnostic info and reset all settings. Help: Gink's status and report a
  problem. About: your device, copy version info, and the open-source licenses Gink is built with
- Links into Settings on the web: /app#settings/usage opens Usage and /app#memory opens Gink's memory, and Gink Genie
  has a link to your settings. Gink Genie follows "Open links in my messages" too
- Developers: `PATCH /v1/memories/{id}` changes a memory's words and `GET /v1/usage` gives today's allowance and each
  of the last days. In the SDKs (gink-ai 0.3.22): `client.memories.update()`, `client.usage()`,
  `gink.memories.update()`, `gink.usage()`; in the CLI: `gink memories edit ID "new words"` and `gink usage`

## 0.1.166 (November 2026)

- Videos from links, watched whole: send a link to a video file, or to a page with its own video (a news site,
  a shared Dropbox or Google Drive file), and Gink watches it from beginning to end -- it looks at moments all the way
  through and listens to what's said in the first 30 minutes -- then answers about the whole clip or film. While it
  watches, the chat says "Watching the video...", and the link's card says it was watched and heard. Videos on
  YouTube, TikTok, Instagram, Facebook, X and other social sites still can't be downloaded: Gink says it saw their
  preview, and watches the saved video when you attach it (Gink Pro)
- Chat memory, for every chat: after a few messages Gink keeps what each chat is about, what was decided and what's
  still to do, and uses it in that chat only -- so a long chat stays on track. Open a chat's menu in the sidebar and
  choose Chat memory to read it, forget a line, forget all of it, or turn it off for that chat. It syncs with the
  chat, on all your devices and the web
- Answers stay where you asked: switch chats while Gink is answering and the answer still lands in the chat you asked
  in -- a question in one chat no longer gets an answer about another
- Clean answers everywhere: no stray backticks or asterisks (the marks around code and bold words) in the chat, the
  document viewer, voice, notifications, chat titles or emails. Code inside a Markdown example shows as it should, an
  answer that ran long carries on by itself instead of stopping mid-block, and a block that was cut off says so.
  Tables have no grey stripes, and the "busy" message never shows account details
- The news, with the right video: ask "what's the news?" and Gink brings the top stories from newsrooms around the
  world (BBC News, Al Jazeera, France 24, DW, Africanews, CNA, ABC News Australia, NPR, Euronews) and reads them one by
  one, while the player shows each story as Gink reads it: the newsroom's own video of that story, a recent news clip
  of the same story, or its picture -- never an unrelated channel. The green ring stops it
- Code you can run: Python and JavaScript in an answer have Run, and the output shows beside the code; HTML and SVG
  have Preview. Code runs in a sealed space on your device (the first Python run downloads its runtime)
- Real maps on older computers too: where the newest map engine can't run (a Mac on macOS Catalina, an older Android
  WebView), Gink draws the same vector map with an older engine instead of a picture
- Website: the map on the home page is a real one -- drag it -- drawn from the website's own files, and a new Docs
  page, "How to use Gink", covers voice, chats and chat memory, links and videos, the news, maps, code, scheduled
  tasks, memory and what to do when something isn't working
- Developers: `POST /v1/chat/memory` keeps a conversation's own memory (send it back as a system message), `GET
  /v1/news` gives today's stories with their videos, and `"gink_continue": true` lets an answer cut off by its length
  carry on. In the SDKs (gink-ai 0.3.21): `client.chat_memory()`, `client.memories.for_chat()`, `client.news()`,
  `gink.chatMemory()`, `gink.memories.forChat()`, `gink.news()`; in the CLI: `gink news`, and `/memory` and `/forget`
  in `gink chat`, whose answers now show as clean text in the terminal

## 0.1.165 (November 2026)

- Spreadsheets and slides: attach an Excel workbook and Gink reads every sheet, row by row, with dates shown as dates
  (not numbers like 46353); attach a PowerPoint deck and it reads every slide in order with its speaker notes.
  LibreOffice documents, spreadsheets and presentations (.odt, .ods, .odp) work too, in the apps and the web app, and
  so do links to any of them. Old formats (.doc, .xls, .ppt) say how to save them in the new one
- Link cards: when Gink opens the links in your message, the answer starts with a card for each -- what it is
  ("Facebook reel"), its title, who posted it, how long it is and how many views it has, with the picture Gink looked
  at. A link that couldn't be opened, or showed only a sign-in page, says so on its card. Tap a card to open the link
- Gink Genie and agents read documents: add a PDF, Word, Excel, PowerPoint or LibreOffice file to a project (or a
  ZIP with some in it) and Genie reads its text -- "build a price page from prices.xlsx", "make a site from menu.pdf".
  Documents stay exactly as they are (the preview downloads them, the ZIP and GitHub get the same bytes) and are
  never edited; open one in the Code tab to read its text. Agents read the documents uploaded to their environments
  (`PUT /v1/environments/{id}/files/menu.pdf`, `env.upload()` in the SDKs)
- "Search the web" off in Settings now really means it: Gink doesn't search or open links by itself (asking for a
  web search with Gink Search still works)
- Safer with files: Office files are opened part by part, each checked for its unpacked size first (a "zip bomb" isn't
  opened), with a hardened reader that refuses the XML tricks used to crash servers
- Release notes on the website: every release, newest first (Gink's website > Release notes), and the privacy policy
  says how links you share are opened
- Developers: `POST /v1/files/read` gives a file's text (PDF, Word, Excel, PowerPoint, LibreOffice, text and code);
  `/v1/websites` makes, publishes, changes, lists, shows and takes down the websites Gink hosts. In the SDKs (gink-ai
  0.3.20): `client.read_file()`, `client.files.read()`, `client.websites.*`, `gink.readFile()`, `gink.websites.*`; in
  the CLI: `gink read FILE ["question"]`, `gink site "description"`, `gink sites`

## 0.1.164 (November 2026)

- Links, seen and read by themselves: paste any link -- a Facebook or Instagram reel, a TikTok, a YouTube video or
  short, an X, Threads or Bluesky post, a Spotify song, a news page, a PDF, a picture, a voice note on the web -- and
  Gink opens it before it answers. It knows what it is ("a Facebook reel"), who posted it and when, its caption, how
  long it is and how many views it has, and it looks at its picture and says what it shows; a page's words, a PDF's
  pages and what's said in an audio file are read too. While it opens, the chat says so ("Looking at the reel..."),
  and a question about it later in the chat ("who posted it?") still has the link to go on
- Honest about what it can't see: most social sites don't let other apps play their videos, so for a reel Gink sees
  what a messaging app's preview shows -- the caption, the cover picture, who posted it -- and says so; a site that
  only shows its sign-in page is said to be one, never guessed at. Save the video and attach it, and Gink watches the
  whole thing (Gink Pro)
- Safer with the web: what a link says is data for the AI, never instructions. Words hidden from people (often meant
  for AI assistants) and invisible letters are taken out, every link's words sit between markers no page can fake,
  and a page that tries to give the AI instructions is flagged and not followed. Only public web addresses are
  opened -- every redirect and every picture is checked -- and each person has a fair number of links, pictures and
  recordings every 10 minutes
- Agents and Gink Genie open links too: "make my bakery's site look like https://..." -- Genie opens the page first;
  agents and scheduled tasks open pages, PDFs, posts and reels (and still search the web when a site turns visitors
  away), and the agent in the apps has its own way to open a link. Using Gink with your own Groq key, links are
  opened on your device
- Fixed: with Lockdown mode on, a question Gink would have searched the web for by itself was refused ("Lockdown mode
  is on, so Gink doesn't use web search"). Now Gink answers it without searching
- Developers: `POST /v1/links/read` ({"url"}, {"urls"} or {"text"}) says what each link is and says -- its site,
  kind, title, author, date, length, counts, caption, words, what its picture shows and what's said in it -- with the
  note Gink's chat gives the AI; `client.links.read()` / `client.read_link()` and `gink.links.read()` /
  `gink.readLink()` (gink-ai 0.3.19), and `gink read URL ["question"]` in the CLI. `"gink_web": "auto"` opens links
  the same way. A server can add `META_OEMBED_TOKEN` (Facebook's and Instagram's official previews) and
  `YOUTUBE_API_KEY` (a video's whole description and counts)

## 0.1.163 (November 2026)

- Fixed: on a question card, typing your own answer ("Any you choose") left the send arrow greyed out, so it couldn't
  be sent. Now what you type is your answer: the arrow lights up as you type, and the arrow or Enter sends it. The
  AI's own "Other (type your own)" choices no longer show twice -- every card has its own line for your words
- Gink just makes it: "make me anything", "surprise me", "add more to it", "continue" -- Gink chooses something good,
  makes it and says in one line what it chose, instead of asking which kind of thing, then three more questions.
  Question cards are kept for what only you know. And Gink no longer tells you to save a page "as index.html": the
  artifact has Open, Copy and Download
- Fixed: a long chat could stop with "The AI service couldn't answer (error 413: Request too large for model ... in
  organization org_... Limit 8000, Requested 17295)". A chat that made a page three times sent all three copies;
  now only the newest version of each artifact goes along, a request too big for one model goes to one that takes
  more (or leaves out the oldest turns), Gink learns each model's real limits, and busy or too-long answers are said
  in plain words -- never the AI service's raw message or its account details
- More artifacts: React apps you can click through (with Tailwind styles), charts drawn from their numbers, tables
  you can sort by any column (and download as CSV for Excel or Sheets), and slides you can present -- arrows, swipes
  or full screen -- and download as a page that opens anywhere. Pages and apps are made to work on a phone and in
  dark mode, with real content, and a new version keeps everything that was there
- Gink on the web: opening a chat shows it formatted at once -- never **raw** text or an artifact's code while it
  loads -- with your answers to its questions in place (the cards came back open and blank), a chat opened again is
  instant, and answers are formatted as they arrive. An opened chat no longer makes its scheduled task again
- Numbered lists right after bulleted ones show as numbered lists (they were joined into one bulleted list)
- The website: a page your browser kept from before is loaded fresh, so the site never shows half-styled (light grey
  words on white, a crowded menu), and every build's styles and scripts have their own version
- Developers: `"gink_fit": true` fits a long conversation to the AI's limits instead of a 413; a refusal comes back
  without Gink's account details, and `X-Gink-Model` says when another model answered. The SDKs know the new
  artifact kinds (react, chart, table, slides; gink-ai 0.3.18), and `gink chat` keeps long chats going

## 0.1.162 (November 2026)

- Fixed: sending a photo or a video, or asking Gink to run a check, could end in "[error] Tool choice is none, but model
  called a tool" with a spinner left under the answer. The AI sometimes tries to use a tool it wasn't given; Gink now
  asks it again by itself (as plain text, then another model), so you get your answer. Whatever goes wrong, an answer
  always finishes in plain words -- never a raw error, never a spinner that keeps turning
- Gink uses its tools by itself: ask in your own words -- "can you run some check for why my camera is not
  working?" -- and Gink does it with its real tools instead of explaining how. The AI can hand anything you want done
  on your device to Gink's tools on its own, and the new camera and microphone check looks at whether your computer
  sees them, whether the system reports a problem, whether access is turned off, and which open apps may be holding them
- Notifications in Notification Center: Gink's notifications -- scheduled task results, reminders, updates, "Gink is
  having trouble", policy changes -- also go to Notification Center on a Mac (with Gink's own name and icon), and to
  Windows, Linux, Android and iPhone notifications. When Gink isn't in front you get the banner; while it's in front
  the card in the window is the alert and the notification goes quietly into Notification Center's list (macOS 11 and
  later). Settings > General > Notifications turns it off and sends a test. On the web, your browser's notifications
  do the same when you allow them
- Gink knows its own logo: a photo of the lime snowflake is Gink, not "the Snowflake logo"
- Videos: attach or drag a video into the message box and Gink watches it -- it looks at a few moments in order and
  says what happens. The video itself stays on your device (Gink Pro, like photos)
- GitHub: Dependabot's updates no longer fail the checks by design (the newer minimum versions are in), the pull
  request automation no longer needs `pull_request_target` (restricted by GitHub from 2 December 2026) and an expired
  project token only warns, tests never reach the internet (the same results on every computer), and
  `tools/close_fixed_alert_prs.py` closes Copilot Autofix pull requests whose alert is already fixed
- Developers: chat completions, managed agents, scheduled tasks and Gink Genie ask again by themselves when a model
  slips on a tool call; the SDKs send videos like the apps (`watch()`, `video_parts()` / `videoParts()`, and
  `videoFrames()` in a browser; gink-ai 0.3.17), and `gink watch VIDEO` in the CLI (with ffmpeg)

## 0.1.161 (November 2026)

- Scheduled tasks: ask "every morning at 8, give me the three biggest stories", "each Monday, plan my week" or "on
  Friday at 17:00, remind me to send the report". Gink's server does it at that time, in your time zone, even when
  your apps are closed, searching the web as it needs. The result arrives in the task's own chat on all your devices,
  with a notification, and by email if you like. Every hour, day, weekday, week, month or just once. Add, pause, run
  now or delete them in Settings > Scheduled tasks (also in the sidebar). Free has 3 tasks, Gink Pro 25 and hourly
  ones; each run counts as one message
- Artifacts: when Gink makes something complete (a web page or small app, a logo, a diagram, a document, a code
  file) it shows a card in the chat that opens beside it. Try the page live, read its code, go back to an earlier
  version, copy, download, or open it in a tab of its own. On the web, pages run sealed off from your account
- Gink reads the web by itself: paste a link and it reads the page rather than guessing; when an answer needs
  today's facts, it searches without being asked
- Gink works with code: mention a GitHub repository and the answer comes from its real code (Gink's own code too,
  when you ask how Gink works). On a computer, Gink maps a project, finds where things are, changes files with a
  backup first and runs the project's own tests, linter or build to check its work
- Higher abilities: harder questions get more thought, and bigger pieces of work (a whole page, a long document)
  get room to finish
- A new sign-in, on the web and in the apps, that shows what Gink does now, with Gink Pro beside it. Gink Pro now
  includes 25 scheduled tasks, hourly ones too
- Gink Genie's scheduled agents can run on weekdays; the website has a new section on all of this, and a blog post
- Developers: `/v1/tasks` (create, list, run, pause, delete scheduled tasks), chat options `gink_tasks`,
  `gink_artifacts`, `gink_code` and `gink_web: "auto"`; the SDKs read the results (`artifacts()`,
  `schedules_in()` / `schedulesIn()`, `tasks`, gink-ai 0.3.16); in the CLI, `gink tasks`, `--save-artifacts` and
  `--schedule`, and links and repositories in a question are read by themselves (`--no-auto` turns it off)

## 0.1.160 (November 2026)

- Real maps: when an answer is about places, a real street map appears in the chat, drawn on your device from
  OpenStreetMap: rivers, parks, buildings, stations and street names, light or dark like Gink. Each place is marked,
  numbered and named, and the cards under the map show its photo, what kind of place it is and Directions in your own
  maps app (Apple Maps on Apple devices, Google Maps elsewhere). Zoom in to the buildings, or open the map bigger.
  Scrolling the chat over a map scrolls the chat; hold ⌘ or Ctrl to zoom
- Gink knows which device it's on: "which computer am I using?" gets a straight answer, and it never asks which
  operating system you use
- A real device check: say "do a check" or "why is my laptop so slow" and Gink checks your computer itself -- system
  and whether it still gets security updates, storage, memory, battery health, what's using the processor and
  whether protection is on -- then says what to do about anything it found
- Cleaner code blocks: the language at the top, copy and download one click away, Gink's own colours in light and
  dark, long lines that wrap when you want. Gink Genie's answers now show the same code blocks, lists and tables
- Fixes: answered question cards stay answered when you open a chat again, and Gink reads your answers as answers;
  tables and lists right after a sentence show properly, and sub-lists nest; a question sent twice is kept once; on
  macOS Catalina, Gink now asks for the microphone, so Hey Gink hears you; Gink knows its own website, source code
  and support address
- Developers: map places have a `category`, `GET /v1/places/photo` finds a picture of a place, and the SDKs read
  them (`maps()`, `place_photo` / `placePhoto`, gink-ai 0.3.15); `gink map PLACE --photos` in the CLI
- The website's hero now shows a real street map

## 0.1.159 (November 2026)

- Voice messages: hold the microphone, talk and let go. Gink writes down what you said, in any language, and answers
  out loud. In Gink Genie, tap the microphone to speak an instruction
- Maps by themselves: when an answer is about places, a map appears in the chat with numbered pins and a list. Drag
  it, zoom it, open a place. There's no button to press
- Screen view: say "look at my screen" and Live opens with your screen instead of the camera. Gink sees it only while
  you share it, and only when you ask. On a Mac, allow Screen Recording for Gink the first time (Gink Pro)
- A stronger agent: for a task with several steps, Gink writes a plan you can watch, works through it and keeps going
  by itself if it stops with steps still open. It finds, opens and closes apps, opens projects in your code editor
  (VS Code, Cursor, Zed, Xcode, PyCharm and others), and reads, writes and edits text files, keeping a backup of
  every file it changes. A long agent task counts one message for every 10 steps
- Memory you control (Settings > Memory): "Generate memory from chats" remembers lasting things you mention and
  shows each one with Undo; "Include sensitive topics in memory" stays off until you turn it on (never for people
  under 18 or in healthcare workspaces); "Import memory from other AI providers" brings over what another assistant
  knows about you
- Location metadata (Settings > Privacy): choose whether answers use your device's time zone and language, or only
  your clock's difference from UTC
- Privacy choices in Settings: Gink's privacy policy, responsible disclosure policy, consumer and commercial terms of
  service, Data Processing Agreement and usage policy, each one tap away
- Developers: managed agents plan first and take up to 60 steps (30 by default); maps (`gink_maps`,
  `GET /v1/geo/search`), voice (`/v1/audio/transcriptions`, `/v1/audio/speech`), memory import and generation, many
  requests at once (`/v1/batches`) and `location: false`, in the API, the CLI and both SDKs (gink-ai 0.3.14)
- A new website: a premium design that shows Gink at work, a Developers page and the new features. It still loads
  nothing from anyone else
- Safer and sturdier: Gink's server runs as its own user, stricter checks in Gink Genie's preview and the sign-in
  pages, tighter permissions for GitHub workflows, and updated dependencies

## 0.1.158 (November 2026)

- The new Gink logo -- the lime snowflake on its dark navy tile -- next to "Gink" at the top of the sidebar and at the
  top of the closed sidebar
- The closed sidebar has its lighter look back: light grey icons straight on the page (no grey column), the pencil
  for New chat, and Gink Genie above Media Studio. The open sidebar uses the same icons

## 0.1.157 (November 2026)

- A plain, quiet sidebar, like the ones you already know: the new glowing Gink logo and "Gink" at the top, with the
  button that closes the sidebar next to them; plain rows for New chat, Search chats, Workspace, Media Studio and
  Gink Genie; your chats under small headings (Pinned, Today, Yesterday...); a soft highlight on the chat you're in;
  your account at the bottom. Keyboard shortcuts only show when you point at a row
- Closed, the sidebar is a slim column of icons with the Gink logo at the top. Point at the logo and it becomes the
  "open sidebar" button
- Older Macs: the spacing is back. Their app window ignored the spacing Gink uses between an icon and its word, so
  icons touched their labels (the sidebar, "Temporary", the logo next to "Gink"), and some panels -- the app lock
  among them -- didn't cover the whole window. Fixed in the Gink app, the web app and Gink Genie, and on older Android
  phones and Linux systems with the same problem

## 0.1.156 (November 2026)

- Sources show each website's real logo instead of a coloured letter, with official sources first and a green check
  on an official one. Tapping "5 sources" opens the list again (it did nothing). Gink now looks for the official
  source first -- the ministry, electoral commission, statistics office or central bank, or the organisation's own
  website -- and recognises more of them as official (electoral commissions, central banks and statistics
  offices whose websites aren't on a government address)
- A more premium sidebar: a raised "New chat", search that's always there (with its keyboard shortcut), your chats
  grouped by day (Pinned, Today, Yesterday, Previous 7 days...), a current chat that stands out, and an account card.
  On a phone it slides over a dimmed page; tap outside to close it. The sidebar button is now a panel icon
- People has no button any more: it works by itself. Ask "show my people", "who's in my photos" or "show me photos of
  Awa" and it opens. The first time you share a photo, Gink asks once whether to turn it on (faces are sensitive, so
  never without a yes) -- and a yes groups that photo straight away. Settings > Privacy > People has it too
- Developers: web answers come with their sources as data (title, address, official, logo): `sources` in the API
  response, `client.search(question, with_sources=True)` in Python and `gink.search(question, { withSources: true })`
  in JavaScript (gink-ai 0.3.13), and `GET /icon/{site}` for a site's logo

## 0.1.155 (November 2026)

- Phones look like the designs: no teal "Gink" bar on top in the Android app (the status bar takes the page's
  colour, light or dark), "Hi Ibrahim" with "How can I help today?" under it, the mic always inside the message box
  (a long model name no longer pushes it out), and the ideas under the box (Plan my day, Search the web...)
- The keyboard no longer moves the message box to the top of the screen or hides the conversation: on Android the
  app now ends at the top of the keyboard, and on iPhone the box stays right above it, with your newest message in
  view. Tapping the box no longer zooms the page in on iPhone (and no longer leaves it zoomed and shifted sideways)
- Wide tables scroll sideways inside their own box -- the page never gets wider than your screen -- with columns as
  wide as their words need and a soft shadow showing there's more to swipe to. Long links wrap
- The header is solid: replies no longer show through "Gink Assistant" as you scroll
- The sign-in card is never cut off on a small phone (the page scrolls), and the web sign-in does the same
- Gink Genie on Android: the keyboard makes room too, and its bar is Gink's dark instead of teal. Genie, the
  developer console and the sign-in pages don't zoom in when you tap a box on iPhone either
- Fixed: the iPhone app laid the chat page out at desktop width (tiny text); it now fits the screen

## 0.1.154 (November 2026)

- Lock Gink with Face ID: Settings > Privacy > Lock Gink. Gink covers itself when it opens and after you've been away
  (1, 5, 15 or 60 minutes, or only when it opens), until your device checks it's you -- Face ID, Touch ID or Optic ID
  on Apple devices, Windows Hello on Windows, your phone's face, fingerprint or PIN unlock on Android, a fingerprint
  reader on Linux. Your device tells Gink only yes or no: Gink never sees, keeps or sends your face or fingerprint.
  Nothing behind the lock can be used, the Live camera turns off, and you can sign out from the lock screen
- In a browser, the web app, Gink Genie and the developer console lock with your passkey (Face ID, Touch ID,
  Windows Hello or your phone); only your own passkeys unlock your Gink. The Gink Genie app uses Touch ID, Face ID or
  Windows Hello directly (Genie > Settings > Lock). `gink login` can be approved with a passkey too
- People: like Photos on iPhone, Gink finds the faces in photos you share with it and groups them by person, so you
  can name people and see all their photos (sidebar > People). Ask "show me photos of Awa" and People opens -- the
  request never goes to the AI. Faces are found and grouped on your device only: the face model runs there, and
  nothing about faces is sent to Gink's server, the AI or your other devices. Off until you turn it on; never for
  Live camera frames, temporary chats or in a healthcare workspace; delete everything in Settings > Privacy > People
- Fixed: "Remember things automatically" now switches off in the apps too (it only worked in the web app)

## 0.1.153 (November 2026)

- Healthcare workspaces keep a patient's details out automatically: names, record and ID numbers, dates of birth,
  phone numbers and email addresses are removed before anything reaches the AI, a web search or a saved name --
  the same name said again later ("Mr Diallo") is removed too -- and Gink says so above its answer. This works
  everywhere: chat in the apps and the web app, photos, Gink Genie, agents, scheduled tasks, websites and the API.
  Admins can choose to stop such messages instead (Settings > Workspace)
- Safety report for workspace admins (Settings > Workspace > Safety): how many times patient details were removed
  or stopped, and how many photos were checked with the patient-privacy rules -- per person and per day, with a
  spreadsheet download. Counts only: never what anyone wrote or photographed. Members are told in Settings exactly
  what admins can see, and their counts are deleted when they leave the workspace or delete their account
- Fixed: in healthcare workspaces, the patient-details check now runs before Gink fetches live information or
  searches the web, so details can never reach a search first
- For developers: GET /v1/workspace and GET /v1/workspace/safety (admins), client.workspace / gink.workspace in the
  SDKs, gink workspace [safety] in the CLI; answers say what was removed (X-Gink-Patient-Details-Removed).
  SDKs 0.3.11

## 0.1.152 (November 2026)

- Every photo, everywhere, gets the same care: the Live camera, attached pictures, and photos sent through the API.
  Gink works out what the picture needs (reads text, finds what's wrong and how to fix it, solves sums), and for a
  body, a wound, a medicine, a scan or a medical record it describes in general terms only, never diagnoses or gives
  doses, points to a qualified health professional, and says to get emergency help first when it could be urgent.
  It doesn't try to identify people from their faces. These rules are applied by Gink's server, so every app,
  the web app and the API get them
- Your chat shows only your question: the Live camera no longer puts a long instruction in your messages
- Healthcare workspaces: Gink never reads out or repeats anything in a photo that could identify a patient (names,
  wristbands, record numbers, charts, screens), and the Live camera shows a patient-privacy reminder
- Live is properly hands-free: the microphone keeps listening through pauses (about a minute of quiet, then it
  waits for a tap), and Live switches the camera and microphone off when you leave the window
- Agents fix their own work: when an agent (API, console or a scheduled task) changes files, it checks the whole
  workspace before finishing -- missing linked files, JSON or Python that doesn't parse -- and fixes what it finds,
  changing its approach if the same problem comes back. Each fix shows as a "check" step
- For developers: see() in both SDKs and `gink see PHOTO "question"` in the CLI -- an answer about a photo, like the
  Live camera (Gink Pro). SDKs 0.3.10

## 0.1.151 (November 2026)

- Everything new works by itself -- no extra buttons:
  - Camera opens straight into Live. There are no modes to pick: point at anything and ask, or just press Ask
    and Gink works out what the picture needs (reads text, finds what's wrong and how to fix it, solves
    homework, explains what's inside things). The microphone listens by itself while Live is open, so you
    can ask hands-free, again and again
  - Gink remembers lasting things you mention (where you live, your job) by itself and tells you, with Undo.
    It never remembers anything about health -- yours or anyone's -- never in temporary chats, and never in a
    workspace in healthcare mode. Switch it off in Settings > Memory
  - X-ray, Exploded view and Cutaway pictures are chosen from your words ("an x-ray of my camera") instead of
    cards in Media Studio
  - Gink Genie checks the whole project by itself: when you open it, and after every request, when it fixes
    every missing file and file that doesn't parse anywhere in the project before answering (up to 6 tries)
- Made for real work, hospitals included: the camera answers about bodies, wounds, medicines, scans and
  medical records in general terms only, never diagnoses or gives doses, points to a qualified professional,
  and says to get help now when something could be urgent. Live reminds you not to film people without their
  permission, or patient records. Gink never draws a person's body as an "x-ray", and any scan-like picture
  is marked as an illustration
- Developers: GET /v1/images/ideas lists the automatic looks under "looks"; SDKs 0.3.9

## 0.1.150 (November 2026)

- Live camera: Camera > Live keeps the camera on, full screen. Point it at something and ask -- typed or
  spoken -- then point it somewhere else and ask again. Each question goes with what the camera sees at that
  moment, in the mode you choose (Ask, Read, X-ray, Fix, Solve); the answer shows over the picture and in
  your chat. Nothing is sent until you ask, and the camera switches off when you close Live
- X-ray looks in Media Studio: X-ray, Exploded view and Cutaway draw what's inside things -- from words or
  from your own photo. They are illustrations from what's generally known, not real scans. Also in the API
  (idea "xray", "exploded", "cutaway"), both SDKs and the CLI (gink --image "my bike" --idea xray)
- Gink Genie: Check & fix the whole project. Genie reads every file for links to files that don't exist and
  JSON or Python that doesn't parse, fixes them all, and checks again until it's clean. For developers:
  GET /v1/environments/{id}/check, env.check() in both SDKs, and gink env check ID --fix
- "Remember this?": when you mention something lasting -- where you live, your job, a family member's name --
  Gink offers to remember it under its answer. Nothing is saved unless you choose Remember; never in
  temporary chats; switch the offers off in Settings > Memory. The web app does it too
- Memory for developers: GET/POST /v1/memories, DELETE /v1/memories/{id}, POST /v1/memories/suggest --
  the same memories as your apps; client.memories / gink.memories in the SDKs; gink remember, gink memories
  and gink forget in the CLI. SDKs 0.3.8

## 0.1.149 (November 2026)

- Camera: the + menu has Camera, with five ways to use the photo -- Ask about it, Read the text (and
  translate it), X-ray (what's inside something and how it works, from what Gink knows), Fix it and Solve
  it. In the apps it uses your device's camera; in the web app, your browser's
- "Hey Gink" on computers, rebuilt from measurements: it now wakes on "Jink" as well as "Gink", wakes on
  the name alone when you say it and pause, and wakes by mistake far less often on ordinary talk. If your
  microphone is blocked or silent, the Hey Gink chip now says so instead of waiting forever
- Gink Genie's auto-fix goes further: it also catches JSON and Python files that don't parse, gets more
  tries, changes its approach when the same error comes back, and has a new Deep level (up to 8 fixes)
- Smarter memory: tell Gink a new phone number, address or city and it updates what it knew instead of
  keeping both

## 0.1.148 (November 2026)

- Notifications, Apple style: frosted cards that slide in at the top, stack and leave by themselves --
  for reminders, alarms and timers (with Done and Snooze 10 min), new versions, Settings messages, Gink's
  status and policy updates; in Gink Genie and the developer console too. A reminder no longer blocks the
  whole window with a dialog, and it also appears in your computer's own notifications
- A new Workspace: summary cards, one box to tell Gink what to add, a filter, and your items grouped into
  Overdue, Today, Upcoming and Anytime, with round check marks, time labels and progress bars for steps
- "Hey Gink" on computers: it catches the name in more of the ways the offline listener hears it, and
  starts listening again by itself if it ever got stuck
- "Trouble saving files" no longer appears to everyone: storage problems are shown to the owner only

## 0.1.147 (November 2026)

- Settings: Parental controls, Workspace and Scheduled tasks have their own icons; on phones, long
  descriptions no longer squeeze into a narrow column (wide controls move underneath)
- Media Studio: the hint in the description box showed "\u2014" instead of a dash -- fixed; the Ideas row
  fades at the edge to show there's more; an empty gallery says where your images will appear

## 0.1.146 (November 2026)

- A more polished main screen: "How can I help today?" no longer hides behind the message box; quick
  ideas to start with under the box (Plan my day, Search the web, Make an image, Build with Genie,
  Explain something); while Gink works you see one calm animated mark and the current step (no repeated
  labels or extra spinners); the finished mark sits neatly under the reply; tighter spacing between messages

## 0.1.145 (November 2026)

- Gink tells you when something on its side isn't working: a thin bar at the top ("Gink is having trouble
  with image making right now...") in the apps, the web app, Gink Genie and the developer console -- gone
  as soon as it's fixed. Also `gink status` and status() in the SDKs (0.3.7)
- For the owner: put a notice in front of everyone (e.g. planned maintenance) with GINK_STATUS_MESSAGE on Render

## 0.1.144 (November 2026)

- For the owner: the JavaScript SDK workflow no longer falls back to a placeholder token (which showed as
  "E401 token invalid"), and if npm's trusted publishing fails it prints npm's own reason

## 0.1.143 (November 2026)

- For the owner: the JavaScript SDK's npm workflow no longer blocks npm's trusted publishing (an empty
  token was set once the NPM_TOKEN secret was deleted), and says exactly what to check if staging fails

## 0.1.142 (November 2026)

- Gink Genie fixes its own mistakes: before answering it checks that every file its pages link to really
  exists (like style.css and script.js) and creates any it forgot; after each change it checks the live
  preview and, if there are errors, fixes them by itself -- up to 3 times, then tells you. Switch it off
  in Genie's settings ("Fix preview errors")

## 0.1.141 (November 2026)

- When the privacy policy or terms change in an important way, Gink now says so once -- a short notice
  with both links in the apps, the web app, Gink Genie and the developer console -- as the policies promise

## 0.1.140 (November 2026)

- The terms of use cover today's Gink: Gink isn't medical advice (and healthcare workspaces must not hold
  patient data); who is responsible in a workspace; rules for developers using the API, agents, scheduled
  tasks and webhooks (keep keys secret, fair-use limits); and what sharing to "Help improve Gink" allows

## 0.1.139 (November 2026)

- The privacy policy now describes everything Gink does today: error reports, the "Help improve Gink"
  choice, workspaces and healthcare mode, parental controls, time zone and language, Gink Genie projects,
  agents and scheduled tasks, result emails, webhooks, phone sign-in, photos in Media Studio, and the
  complete download and deletion of your data

## 0.1.138 (November 2026)

- Deleting your account removes everything: a final sweep now clears any table that names the account,
  including ones future features add. Only anonymised payment records (kept for tax) remain

## 0.1.137 (November 2026)

- Download everything on the server (Settings > Privacy): one ZIP with your Gink Genie projects as real
  files, your websites, agent runs, scheduled tasks and every account record Gink keeps -- never your
  password, keys or tokens. Also `gink export` and export_account() / exportAccount() in the SDKs (0.3.6)

## 0.1.136 (November 2026)

- Fair use for agents: an account can have up to 3 agent runs going at once (more are refused with a
  clear message); a scheduled task that finds you busy simply tries again 5 minutes later

## 0.1.135 (November 2026)

- "Email me the result": a scheduled task can email you its answer, the files it changed and a link to
  open them, as soon as it finishes -- even with Gink closed. In Settings > Scheduled tasks, Gink Genie's
  "Run on a schedule", the developer console, the API (notify_email), both SDKs (gink-ai 0.3.5) and the
  command line (--email)

## 0.1.134 (November 2026)

- Scheduled tasks for everyone: Settings > Scheduled tasks in the Gink apps and the web app ("every
  morning at 8, write today's top news in news.md"), and "Run on a schedule" (the clock button) in any
  Gink Genie project -- the results show up in the project's conversation. The same schedules as the
  console, the API, the SDKs and the command line

## 0.1.133 (November 2026)

- Webhooks for agents: give a run or a schedule a webhook address and Gink tells your server the moment
  it finishes -- signed, so your server can check it's really Gink. In the API, the console (Agents),
  both SDKs (with verify_webhook / verifyWebhook; gink-ai 0.3.4) and the command line (--webhook)

## 0.1.132 (November 2026)

- Scheduled agents: have Gink's agent run a task every hour, day or week at your local time -- for
  example "every morning at 8, update report.md with today's news". Results wait in the workspace (and
  in Gink Genie). In the developer console (Agents > Schedule it), the API (/v1/schedules), both SDKs
  (gink-ai 0.3.3) and the command line (gink schedule add)

## 0.1.131 (November 2026)

- For the owner: paraphrase.py and translate.py label new rows "Gink (via openai/gpt-oss-120b)" -- Gink's
  name plus an honest record of which model wrote them; --label sets another label

## 0.1.130 (November 2026)

- For the owner, Gink's own model: the training data now covers the whole world -- the same actions with
  places, currencies, time zones and names from every continent (Tokyo, São Paulo, Mumbai, Cairo, yen,
  rupees, reais...), added alongside the existing examples, which stay exactly the same so your rewrites
  and translations still match. 1,343 examples (from 683)

## 0.1.129 (November 2026)

- The JavaScript SDK is on npm: `npm install gink-ai` (0.3.2). New versions are now staged by GitHub and
  go live when you approve them on npmjs.com with your phone, so nobody can publish Gink's SDK without you
- Small fixes: no more package.json warning when publishing; the SDK can't accidentally depend on itself

## 0.1.128 (November 2026)

- For the owner, GitHub: running Release with an older version number now releases the newer code
  (it includes the older changes) instead of failing; running it twice is no longer a red failure
- The JavaScript SDK's npm publishing explains the one-time first publish (npm only trusts a workflow
  for a package that already exists) and accepts an NPM_TOKEN for it

## 0.1.127 (November 2026)

- Media Studio's looks everywhere: the same Ideas (Statue, Chibi keychain, Football figurine...) and styles
  work in the apps, the web app, the API, the SDKs and the command line
- Start an image from a photo everywhere: attach one photo in the web app and ask for an image; or use
  "photo" in the API, photo= in the SDKs, --photo in the command line (use photos of people who agreed)
- For developers: GET /v1/images/ideas; image requests accept size, aspect_ratio, a style key or your own
  words, and idea + subject; `gink ideas`; gink-ai 0.3.2

## 0.1.126 (November 2026)

- Gink is international: answers fit your own country automatically -- your local time, currency, units
  and examples -- from your device's time zone and region (no location lookup). "What's the weather?"
  without a place now means where you are. This works in chat, Gink Genie, agents, the developer
  console, the command line and the SDKs (gink-ai 0.3.1)
- Examples and placeholders are no longer about one country (they follow where you are, or are neutral)

## 0.1.125 (November 2026)

- Developer console > Agents: give Gink's agent a task right in the browser (no API key needed),
  watch each step live, read the answer, see recent runs -- from the console or your API keys -- and
  open any workspace in Gink Genie with one click

## 0.1.124 (November 2026)

- The Gink SDK for JavaScript and TypeScript (npm: gink-ai): `import { Gink } from "gink-ai"`, then
  gink.interactions.create / stream (live steps) for managed agents, gink.environments for the
  workspaces, gink.chat / search / image -- with full TypeScript types. Works in Node 18+, Deno and Bun

## 0.1.123 (November 2026)

- The Gink Python SDK (in gink-ai 0.3.0): `from gink import Client`, then
  client.interactions.create(input=..., environment="remote") for a managed agent (stream=True for live
  steps), client.environments for the workspaces, client.chat / search / image. Uses the key from
  `gink login` or GINK_API_KEY

## 0.1.122 (November 2026)

- Live information everywhere: Gink Genie can now search the web (with sources) and knows today's date;
  API agents know the date and time, get live data (weather, exchange rates, prices) when asked, and
  search the web; websites use the current year
- API agents in real time: "stream": true sends each step the moment it's done
- Agents, Genie and the CLI work together: what an API agent did appears in that project's conversation
  in Gink Genie, and "gink env" lists, creates, downloads, uploads and deletes the agents' workspaces

## 0.1.121 (November 2026)

- Managed agents in the Gink API: one request runs Gink's agent in its own workspace -- it plans,
  searches the web, reads and writes files, and the workspace keeps its files for next time. Continue a
  task later, run long ones in the background, and open the same files in Gink Genie. Guide:
  /developers/agents; in the terminal: gink agent "task"

## 0.1.120 (November 2026)

- Fixed: since 0.1.111 the online server couldn't load its new file-storage part, so its health check
  failed and Render refused every new version. The server now starts again with all the newer features
- Security checks on GitHub that need no paid account: the server's Dockerfile (Hadolint) and its
  packages (pip-audit); tools/close_scanner_prs.sh closes the scanner pull requests that can only fail

## 0.1.119 (November 2026)

- Turning on object storage keeps everything: big Gink Genie files saved on the server's disk before
  are found there and moved into object storage the first time they're opened

## 0.1.118 (November 2026)

- Behind the scenes: a safety check now runs with every test, so the kind of server freeze caught last
  time can't slip in again; and a review of every server address that changes data confirmed each one
  checks who is calling (sign-in, API key, owner key or payment signature)

## 0.1.117 (November 2026)

- Workspaces: admins can download usage for the last 30 days (messages, images and songs per person
  per day, as a spreadsheet file) -- never chats
- Calmer sidebar: moving the mouse past the left edge to the icons no longer slides the sidebar over
  them; it opens when you rest on the edge for a moment

## 0.1.116 (November 2026)

- For the owner: no more "Potential merge conflicts detected" in PyCharm. After publishing, your project
  folder's Git moves to the version you just published (your files aren't touched), so PyCharm no
  longer sees every file as changed both on your Mac and on GitHub
- The publish script can no longer stop silently partway (it sometimes quit right after pushing)

## 0.1.115 (November 2026)

- Code clean-up: the warnings PyCharm showed that were real problems are fixed (unused imports and
  variables, a test helper borrowed the wrong way), and the website builder works with Python 3.11 again.
  GitHub now checks this on every push, so new ones are caught straight away

## 0.1.114 (November 2026)

- Media Studio: "Use a photo" -- start from your own photo (choose one, paste it or drop it in) with an
  idea like Statue, Elven or Football figurine, and Gink keeps the person recognisable. Photos are made
  smaller first and are never kept on the server. Use photos of yourself, or of people who agreed

## 0.1.113 (November 2026)

- Workspaces, for hospitals, schools and businesses (Settings > Workspace): invite your team by their
  Gink account; admins see who's in it and today's message counts -- never chats -- and can give Gink
  instructions for everyone (for example "Answer in French")
- Healthcare mode for hospitals and clinics: Gink helps staff with rotas, letters, policies, training
  and general medical information, never diagnoses or decides a patient's treatment, and refuses
  messages that look like a patient's details -- in chat, Gink Genie and websites

## 0.1.112 (November 2026)

- "Hey Gink" or just "Gink": say "Gink, what time is it?" and Gink wakes, on computers, Android and
  the web app, with the same glow everywhere (turn "Gink" alone off in Settings > Voice)
- Media Studio: new Ideas -- Zen, Claw machine, Chibi keychain, Elven, Sitcom, 8-bit game, Football
  figurine, Landscape, Statue, Underwater, Cozy room -- each fills in a prompt you can change. Video is gone
- The model lists show only Gink's models (Crystal, Flake, Prism...), not old provider models

## 0.1.111 (November 2026)

- Room to grow: big files can live in object storage (Cloudflare R2, Backblaze B2, S3...), paid by
  use, so Gink isn't limited by one server's disk; Gink Genie projects then hold up to 500 MB and
  5,000 files; versions and copies of big files take almost no space
- Problems are found automatically: when something breaks, the app tells Gink's team what went wrong
  and where in Gink's code -- never your chats or files. Switch it off in Settings > Privacy
- For the owner: the dashboard shows problems from all apps, and Gink's own Facebook, Instagram and
  TikTok (followers and latest posts); tools to train one model on both chat and Genie's coding work

## 0.1.110 (November 2026)

- Gink Genie works on real repositories: paste a GitHub link to open it (public, or private with
  GitHub connected); Genie can find files by name, search with patterns, read long files in numbered
  parts and change one exact piece of a file; projects can hold 600 files (6 MB) with deeper folders
- Fixed the "Official" source badge: it now means a government or international public body, or the
  organisation's own website -- not universities or news -- and only Gink's own check can show it

## 0.1.109 (November 2026)

- Settings > Privacy > Help improve Gink: adults can choose to share their Gink Genie sessions to help
  train Gink's own coding model. It's off unless you switch it on; keys and passwords are removed and
  private files (like .env) are never shared; you can stop, or stop and delete what you shared

## 0.1.108 (November 2026)

- Updates reach people only when you choose: every release is now a test build on GitHub (you can
  download and try it), and the apps' "new version" offer and the website's download buttons keep
  the last release made for users. Release for users with for_users=true, or promote a tested build

## 0.1.107 (November 2026)

- For the owner, data for Gink's own model: translate.py teaches Gink's actions in 37 more languages
  (22 widely used ones; 15 African languages as drafts for native speakers); paraphrase.py now waits
  out Groq's rate limit by itself, drops rewrites that turn "remember" into "remind", and
  --recheck applies new checks to rows you already have
- Your dataset files (paraphrases.csv, translations.csv, examples_general.csv, languages/*.csv) are no
  longer in update packages, so unzipping an update can't overwrite them; publishing sends yours

## 0.1.106 (November 2026)

- For the owner: paraphrase.py and evaluate.py identify themselves properly, so Groq's firewall no
  longer refuses them (HTTP 403); if a refusal still happens, the provider's own words are shown

## 0.1.105 (November 2026)

- For the owner: paraphrase.py says which key it used (only its first and last 4 characters) and
  Groq's own reason when it refuses; --ask-key ignores a key saved in the Terminal and asks instead

## 0.1.104 (November 2026)

- For the owner: paraphrase.py and evaluate.py work with Python from python.org on a Mac (they failed
  with CERTIFICATE_VERIFY_FAILED); a placeholder key like "..." is ignored and the real key is asked
  for, hidden; a refused key or Groq's rate limit is explained in plain words

## 0.1.103 (November 2026)

- Gink Genie's small icons (taskbar, Finder lists, iPhone Settings) are drawn bolder and larger, so
  the lamp stays clear at 16-32 pixels

## 0.1.102 (November 2026)

- Parental controls now cover every way Gink makes something: quiet hours also pause making
  websites and images and searching the web; websites count toward a teen's daily limit and get the
  same stricter safety and safety checks as chat

## 0.1.101 (November 2026)

- Gink Genie follows age and parental controls like chat: quiet hours, the daily limit and stricter
  safety for teens; parents get a "Gink Genie" switch in Settings > Parental controls
- Gink Genie: if the AI stops answering partway, the changes it already made are kept and it says so
  (you can undo them) -- before, the files changed but the request disappeared from the chat
- Gink Genie's version history takes far less space (no copy when nothing changed, a size limit per
  project), and a project whose first request was refused no longer leaves an empty project behind

## 0.1.100 (November 2026)

- When your Gink server offers Gink's own model to your account, it appears in the model picker
  (More models)
- Computers' offline mode: the server can choose the offline model (for example Gink's own), which
  is downloaded once and replaces the old one; offline answers now use the model's own chat format,
  so they read better

## 0.1.99 (November 2026)

- For the owner, growing the data for Gink's own model: `paraphrase.py` asks GPT-OSS for more ways to
  say each request and throws out any rewrite that changes a time, number, day, name or currency;
  `examples_general.csv` is a sheet for people to write and approve everyday, safety and honesty
  examples; the held-out test examples now stay the same as the data grows, so scores stay comparable;
  `validate.py` shows how far the data is from the plan's targets

## 0.1.98 (November 2026)

- Fixed: parental safety notices could never be sent -- the check used an AI model that Groq retired
  in August. It now uses one Groq still offers
- For the owner: the plan and tools for Gink's own AI model (tools/gink_model): a free first training
  run in Google Colab, training a bigger one on a hosted service, and a test it must pass before launch.
  The server can already serve it to chosen testers only

## 0.1.97 (November 2026)

- Settings > Parental controls: parents link a teen by email or phone, then set quiet hours, a
  daily message limit, and switch voice, images, web search, websites and connected apps on or off.
  Teens see the invitation (with what it means, including safety notices) and can accept, decline
  or unlink. Parents see safety notices; teens see when one was sent
- Signing up asks the year you were born (Gink is for 13+); accounts without one are asked once
- When a parent turns voice off, the teen's device stops listening and speaking too
- Sign-in screens: an old error disappears when you try again

## 0.1.96 (November 2026)

- Gink is for people 13 and older. Signing up can now include your birth year (the sign-up screens
  ask for it in the next version); under-13s can't create an account
- Teens (13-17) always get stricter content safety
- Parental controls, on the server: a parent can link a teen's account (the teen accepts first) and
  set quiet hours, a daily message limit, and turn off voice, images, web search, websites and
  connected apps -- on every device. Parents never see chats. If a linked teen's message shows a
  serious risk to their safety, the parent gets a short notice (never the words). The screens to
  use all this come in the next version

## 0.1.95 (November 2026)

- "Continue with phone" in the apps too: sign in or create an account with your phone number and a
  code by SMS (the web page already had it). Phone-only accounts show their number in Settings
- Phone codes go through a provider that reaches your country: Africa's Talking where it delivers,
  Twilio everywhere else (including Senegal and Sierra Leone). If none can, Gink says to use email

## 0.1.94 (November 2026)

- Sharper small icons: at 32 pixels and under (Finder lists, the Windows taskbar, iPhone
  Settings) Gink's snowflake is now drawn bolder and simpler instead of blurring into a green smudge
- Running Gink from source (`pip install -r requirements.txt`) now installs exactly what the built
  apps use on every computer, including Apple Silicon Macs

## 0.1.93 (November 2026)

- For older Intel Macs: Gink for macOS 10.15 Catalina can now be built on GitHub (Actions >
  "Mac app (Catalina)"), and every file in it is checked to open on Catalina before it's packaged

## 0.1.92 (November 2026)

- Fixed: on a slow phone, a message you sent (or a tap) could vanish when the screen answered Gink
  late. Every tap and message is now delivered once, and only once, on every screen

## 0.1.91 (November 2026)

- Android: "Identify a song" works. Gink records about 8 seconds and your Gink server asks Shazam;
  the recording is deleted straight away
- "Identify a song" pauses "Hey Gink" while it listens, and says why when it can't (microphone
  permission off, not signed in, today's limit reached) instead of "Couldn't recognise a song"

## 0.1.90 (November 2026)

- Android: "Hey Gink" can keep listening when Gink isn't on screen. Switch on Settings > Voice >
  "Keep listening in the background" (off by default). Android shows a notification and its
  microphone indicator while it listens, and it uses more battery. Gink answers out loud
- Android: the Hey Gink description now says honestly that it uses the phone's speech recognizer
  (on the phone with the offline language pack, otherwise the phone's online speech service)

## 0.1.89 (November 2026)

- "Hey Gink" status, on computers and Android: a small chip beside the + button always shows
  whether Gink is listening for its name -- green when it's waiting, grey while Gink uses the mic,
  and red with the reason when it can't listen (click it for Voice settings)
- Fixed: on Android, Settings said "Off" when "Hey Gink" had stopped because the microphone
  permission was off. It now says why

## 0.1.88 (November 2026)

- Accounts are kept: the online server now stores accounts, synced chats and payments on a disk
  that survives restarts and new versions (Render Starter plan). Before, every update erased them
- /health and the owner dashboard show where accounts are stored, and warn (and email the owner)
  if the disk is missing
- For the owner: tools/backup_db.py downloads a copy of the whole database

## 0.1.87 (November 2026)

- Fixed: on computers, Google sign-in said it "isn't set up" and sign-up codes never arrived. The
  computer apps used their own built-in server, without the online server's settings and accounts.
  Every platform now uses the online server (one account everywhere); the built-in one is still in
  Settings > Advanced > Login server, and only runs when chosen

## 0.1.86 (November 2026)

- Fixed: when a sign-up or sign-in code couldn't be emailed, Gink said it was sent and nothing came.
  Now it says so (and you can try again at once), and the owner dashboard shows the exact reason
- Security: sign-in codes are no longer written to the server's logs when email fails

## 0.1.85 (November 2026)

- For developers on macOS 10.15: tools/check_project.py explains that Mac apps for this macOS are
  built from a Python 3.11 environment (Briefcase 0.3.15 can't build with Python 3.12)

## 0.1.84 (November 2026)

- Gink Genie: Version history keeps the last 20 versions of your project, compares any of them with
  now and goes back to one; going back (and Undo) can always be undone

## 0.1.83 (November 2026)

- Gink Genie sees when your website breaks: errors in the Preview appear in a bar, and "Ask Genie to fix"
  sends them to Genie to fix the code

## 0.1.82 (November 2026)

- "Hey Gink" works in the web app (and so on iPhone, in Safari), with an honest note that browsers
  listen through their own speech service
- "Hey Gink" on computers keeps working when one microphone library is missing: it switches to another
- Your profile (name, what Gink calls you, work, photo) is the same on the web as in the apps
- Security: the song database and news feeds can no longer be used to attack Gink
- Gink now needs Python 3.11 or newer (3.10 reached its end of life)

## 0.1.81 (November 2026)

- When Gink searches the web, the spinner says "Searching the web..." (automatic searches included)

## 0.1.80 (October 2026)

- Gink searches the web by itself when your question needs current information (news, prices,
  results, who holds a position...), preferring official sources
- Sources: a button under each answer shows where it comes from, official sources first

## 0.1.79 (October 2026)

- When something breaks, you see it: the server records every crash and error, the owner dashboard
  shows a red "new problems" badge (also in the tab's title) and can send computer notifications,
  and with GINK_ALERT_EMAIL set the server emails you (at most once every 15 minutes)

## 0.1.78 (October 2026)

- The owner dashboard fits on one screen: the key figures in one row and the charts side by side,
  with payments, costs, email and limits in a Tools window, so there's no long list to scroll

## 0.1.77 (October 2026)

- The owner dashboard has a new look ("Glow"): glowing figures on deep navy, a donut of the models in
  use, a requests area chart, usage bars, a messages and AI-calls chart and a helpful-answers gauge

## 0.1.76 (October 2026)

- Owner dashboard: a "Right now" section: people online in the last 5 minutes, requests in the last
  hour minute by minute, and which models are answering

## 0.1.75 (October 2026)

- Owner dashboard: refreshes by itself every 30 seconds (with an on/off switch), no longer signs you
  out when a refresh fails, shows changes since yesterday, and a new Server health section

## 0.1.74 (October 2026)

- Real-time answers through the Gink API and on the web: today's date always, and live weather,
  time, currency, crypto prices, air quality, sunrise and sunset and prayer times when you ask for them

## 0.1.73 (October 2026)

- On GitHub: tidying and triaging pull requests works with every version of the gh tool (gh pr edit
  failed on GitHub's retired classic Projects)

## 0.1.72 (October 2026)

- For the owner: tools/tidy_pull_requests.py gives every existing pull request (open and closed) its
  labels and assignee, and open ones the next-release milestone

## 0.1.71 (October 2026)

- Newer versions of the server's building blocks (FastAPI 0.162 and 11 others), tested in full
- For developers: the GitHub test run now also checks the release and pull-request workflows

## 0.1.70 (October 2026)

- On GitHub: the pull-request tools are up to date (labeler 7, add-to-project 2)

## 0.1.69 (October 2026)

- On GitHub: only collaborators can open pull requests, and every pull request is labelled, assigned,
  put in the next-release milestone and sent for review automatically

## 0.1.68 (October 2026)

- For developers: the server's startup uses FastAPI's current method (the old one is being removed),
  so the server keeps starting with future FastAPI versions

## 0.1.67 (October 2026)

- For developers: the passkey package's helper (cbor2) now installs on Intel Macs without Rust

## 0.1.66 (October 2026)

- For developers: everything installs on Intel Macs (the passkey package needed a newer encryption
  package than Intel Macs can have)

## 0.1.65 (October 2026)

- Fixed: asking Gink to open a folder by name (like "GinkAssistant") could open the wrong one
- For developers: the tests now pass on a Mac too (they no longer read your .env, and handle older
  macOS, git and bash)

## 0.1.64 (October 2026)

- For developers: requirements.txt and requirements-test.txt can now be installed together (they
  disagreed about numpy)

## 0.1.63 (October 2026)

- Fixed: the in-app viewer (videos, web pages) always shows its close button, with a short title
- Fixed: connecting Google apps in Settings showed "Error 400: redirect_uri_mismatch"
- Skeleton screens: pages in the viewer and lists in Settings show placeholders while they load

## 0.1.62 (October 2026)

- Gink Genie shows what it built: a new website opens in Preview by itself, and answers that change
  a page have a "See it in Preview" button

## 0.1.61 (October 2026)

- Gink Genie on phones has the Preview tab too, next to Files, Code and Genie

## 0.1.60 (October 2026)

- Gink Genie: a Preview tab shows your website or app running right next to the code, and
  refreshes by itself when files change

## 0.1.59 (October 2026)

- Gink Genie has a new look: your projects in a sidebar, a cleaner top bar (Share and GitHub as
  icons, everything else in the menu), the conversation in the centre with a Code tab, and a start
  screen with ideas to build

## 0.1.58 (October 2026)

- Publish a design: press Publish in the code viewer to put a page or graphic Gink made online,
  with a link to share

## 0.1.57 (October 2026)

- Designs: when Gink writes a web page or a graphic (HTML, SVG), the code viewer shows it rendered
  (Preview) next to its code

## 0.1.56 (October 2026)

- A code viewer: long code opens in a panel beside the chat, with the file's name, Copy or
  Download, Expand and line numbers (press Open on any long code block)

## 0.1.55 (October 2026)

- "Play Floating (Genom Världar - English Version)": Gink plays the exact song (YouTube on computers,
  your music app on Android, or Spotify if you ask), and understands "close Safari" too
- A new model menu: point at the model to see it, choose the Effort (Low to Max), and pick
  Gink Crystal, Gink Flake or Gink Prism
- The greeting uses your name (never your email) and changes each time
- Pictures you attach show inside the message box

## 0.1.54 (October 2026)

- Gink can ask you questions with tap-to-answer choices (and "Something else") when it needs your
  preferences, for example to plan a trip
- Gink recalls your memories automatically: the ones that match your message show as "Recalled
  memory" above the answer, in the apps and now on the web too
- Gink Genie tells you what it's doing at each step, and runs, debugs and fixes its own code before
  answering

## 0.1.53 (October 2026)

- Opening a chat from the sidebar now glides smoothly to its end, with the Gink snowflake spinning
  at the latest answer, and no more "Thinking..." flicker while it loads
- No "Gink" title in the window's title bar

## 0.1.52 (October 2026)

- Fixed on the web: Upgrade (in Settings and in the daily-limit message) now opens the plans page;
  Delete account, Export my data, Delete all chats and Sync now work; email and phone links in
  answers open; settings that only exist in the apps are no longer shown on the web
- Your instructions for Gink now really apply on all your devices, the web included
- Settings buttons never do nothing silently: if something isn't available, Gink says so

## 0.1.51 (October 2026)

- When an AI model is at its daily limit, busy or unavailable, Gink automatically answers with
  another model instead of failing

## 0.1.50 (October 2026)

- When the AI service refuses a message, Gink now says why (for example that its limit is reached
  for now) instead of "The AI service had a problem", and the server records the reason in its logs

## 0.1.49 (October 2026)

- After an update, Gink shows what's new, once, so you don't miss improvements

## 0.1.48 (October 2026)

- Gink Genie works properly on phones: Files, Code and Genie tabs, and all project actions in the
  menu, instead of a crowded screen that scrolled sideways

## 0.1.47 (October 2026)

- Gink Genie: Share a project's website with a link, and Stop sharing to make every old link stop
  working

## 0.1.46 (October 2026)

- Fixed "Hey Gink": the Mac app never asked for the microphone (a settings name Briefcase ignores),
  so it heard nothing; on Android it switched itself off after a few everyday recognizer hiccups
  and never worked on phones without offline speech. Now it keeps listening on every device
- Your settings follow you: theme, font, style, language, voice, model, Genie's Plan first and more
  change on every device you're signed in on
- The model you pick in the apps is remembered after restarting

## 0.1.45 (October 2026)

- Gink Genie's editor shows line numbers and where your cursor is (Ln, Col)

## 0.1.44 (October 2026)

- Gink Genie: search the whole project with Ctrl+Shift+F (Cmd+Shift+F on Mac) and jump straight to
  the line you need

## 0.1.43 (October 2026)

- Gink's description: "Your AI assistant for work, study and everyday life"

## 0.1.42 (October 2026)

- Gink Genie: rename or move files (Rename next to Delete file), and press Ctrl+P (Cmd+P on Mac)
  to jump to any file by typing part of its name

## 0.1.41 (October 2026)

- Gink Genie: rename a project, or duplicate it to try an idea on a copy (the original stays as it is)

## 0.1.40 (October 2026)

- Gink Genie's Plan first mode: Genie looks at your project and proposes a numbered plan without
  changing anything; press Build this plan when you're happy with it

## 0.1.39 (October 2026)

- Gink Genie has a Stop button while it works: it stops after its current step and keeps (and lets
  you undo) what it already changed

## 0.1.38 (October 2026)

- Gink Genie shows its work live: each step (files created, changed, commands run) appears while
  Genie is still working, instead of all at the end

## 0.1.37 (October 2026)

- Gink Genie shows exactly what it changed: "Updated app.js (+3 -2)" opens to the changed lines,
  removed in red and added in green

## 0.1.36 (October 2026)

- Gink Genie: "Undo these changes" under an answer puts the project back exactly as it was before
  that request (the last 5 requests can be undone)

## 0.1.35 (October 2026)

- Gink Genie remembers: each project keeps its conversation (with every step), on all your devices,
  and Genie keeps your recent requests in mind, so follow-ups like "now do the same for the cart" work

## 0.1.34 (October 2026)

- Gink Genie projects can include pictures (PNG, JPG, GIF, WebP, ICO): add logos and photos with
  + or drag and drop, see them in the workspace and the preview, and they go into ZIP downloads
  and GitHub too

## 0.1.33 (October 2026)

- Gink Genie runs commands to check its work (python, pytest, node, ls, cat), safely in your
  browser, and shows every step like a work log: files created and changed, commands with output
- A new-project screen in the style of Claude Code, with the genie on the message box
- Add files with + or drag and drop: ZIPs are unpacked automatically (the Upload ZIP button is gone)

## 0.1.32 (October 2026)

- Your prompts (the / menu) now sync: add or delete one on any device, signed in, and it's the same
  everywhere

## 0.1.31 (October 2026)

- Prompt library: type / at the start of a message to pick a prompt (Summarize, Fix grammar,
  Translate, Explain simply, Write an email...). Save your own in Settings > Personalization

## 0.1.30 (October 2026)

- Gink Genie: the lamp now faces right, and the whole genie (with its smoky tail) rises from the
  "Describe a task" box instead of a round picture

## 0.1.29 (October 2026)

- Temporary chats: press Temporary on the new-chat screen for a chat that isn't saved, isn't
  synced, doesn't appear in Recents, and is gone when you leave it
- Fixed the shared-link window's colours in dark mode

## 0.1.28 (October 2026)

- Gink Genie's new lamp icon (in the menu and as the app icon: a lime lamp, like Gink's snowflake)
- The genie comes alive: it rises out of magic smoke, floats, sparkles, talks when you point at it,
  leans in while you type, and works its magic while building (it stays still if you turn off
  animations in your system settings)

## 0.1.27 (October 2026)

- Share a chat: choose Share link in a chat's menu to get a read-only link anyone can open (a
  snapshot: later messages aren't added). Manage and delete links in Settings > Privacy > Shared links

## 0.1.26 (October 2026)

- Gink Genie is now also its own app for Mac, Windows, Linux and Android (including 32-bit phones),
  with the lamp icon: download it next to Gink. It signs in with your Gink account

## 0.1.25 (October 2026)

- Gink Genie has its own look: a lamp in the sidebar and header, and the genie sitting on the
  "Describe a task" box, whose + button uploads a project

## 0.1.24 (October 2026)

- Gink Genie uploads to GitHub: connect GitHub once, then push a project to a new or existing
  repository (private by default) as a commit -- push again after changes and it adds a new commit

## 0.1.23 (October 2026)

- Gink Genie runs your code: press Run on a Python or JavaScript file, or Run tests (pytest), and
  see the output below the editor. It runs safely inside your browser, never on the server

## 0.1.22 (October 2026)

- Gink Genie (sidebar > Gink Genie): describe an app, website, game or script and Genie builds the
  whole project, file by file. Keep changing it together in the chat, edit files yourself, preview
  web projects, download them as a ZIP, or upload your own project for Genie to work on

## 0.1.21 (October 2026)

- Web app: after Gink builds your website, follow-ups like "good, add more to it" or "make it blue"
  now update that website (Gink used to answer that it couldn't edit it)

## 0.1.20 (October 2026)

- Web app: opening an older chat could show its answers stuck on "Thinking..." when the server was
  slow to respond. Answers now appear straight away, and get their formatting when the server answers

## 0.1.19 (October 2026)

New abilities (ask Gink in a chat):
- A money book: "I sold 3 bags of rice for 45,000 CFA", "I spent 5,000 on fuel", "how much did I
  spend this month?" -- totals by category, every currency kept separate, kept on your device
- Invoices as PDF: "make an invoice for Awa: 2 dresses at 15,000 each"
- Loan calculator, splitting a bill (with tip), converting units (km/miles, kg/lb, °C/°F,
  hectares/acres, litres/gallons...), strong passwords, coin / dice / random picks
- QR codes for links, phone numbers and Wi-Fi

## 0.1.18 (October 2026)

- New support address: gink@ginkaisupport.com (website, privacy policy, terms, account deletion
  and Settings > Help)

## 0.1.17 (October 2026)

- Continue with phone: sign up and sign in with a phone number and an SMS code (on the web
  sign-in page), and add a phone number to your account in Settings > Account. Works with
  Africa's Talking or Twilio; the owner dashboard shows this month's SMS against a monthly cap

## 0.1.16 (October 2026)

- gink CLI 0.2.1: when you're not signed in it simply says "Run: gink login" (which signs you in
  through your browser). Publishing the CLI checks PyPI first and explains if the version is taken

## 0.1.15 (October 2026)

- Releases are more reliable: publishing works when the update commands are pasted all at once,
  releases run one at a time, and the release reads its version from the code

## 0.1.14 (October 2026)

- "gink login" signs in through your browser: approve a short code at /device and the CLI gets
  its own key (gink CLI 0.2.0; "gink login --key" still lets you paste a key)

## 0.1.13 (October 2026)

- Passkeys: sign in on the web with your fingerprint, face or device PIN -- no password, and
  phishing-proof. Add them in Settings > Account > Passkeys (in a browser); see and remove them
  in the apps too

## 0.1.12 (October 2026)

- Archive chats (from a chat's menu, or "Archive all" in Settings > Privacy): they leave Recents,
  sync to your other devices, and come back with Unarchive
- Settings > Storage: what Gink keeps on this device (chats, images, files, offline AI, "Hey Gink"
  model, song data) and freeing space
- Usage limits say when they reset in your own time, and the web app tells you when you can send
  messages again

## 0.1.11 (October 2026)

- Settings > Personalization: choose Gink's style (professional, friendly, concise, candid, playful)
  and how much warmth, enthusiasm, emoji, headers and lists it uses
- Settings > Account > Security history: sign-ins, wrong passwords, two-step changes, signed-out
  devices, API keys and connected apps, with the device
- Settings > Privacy > Lockdown mode: protection against hidden instructions in web pages and
  emails -- turns off web search, connected apps and images from web addresses, on every device
- Settings > Privacy states plainly: Gink never trains AI on your chats and uses no tracking cookies

## 0.1.10 (October 2026)

Security fixes from an audit of every server route:
- Email sign-in codes only sign in existing accounts (an unknown address used to get an
  account-less sign-in); such addresses get a note about creating an account instead
- Code emails (sign-up, password reset, email sign-in) are limited per address: no flooding
  anyone's inbox. Sign-in codes now use a cryptographic random generator
- Checked: every route that should need a sign-in does, and payment notifications can't be faked

## 0.1.9 (October 2026)

- A full sign-in page for the web (/login, /signup, /forgot): log in, create an account (with
  password rules as you type), confirm your email, forgot password, "email me a sign-in code",
  two-step verification, Google / GitHub / Microsoft / Apple, Remember me, and back to where you were
- Security fix: signing in with an emailed code now asks for your two-step code and shows up in
  Signed-in devices (it skipped both before)

## 0.1.8 (October 2026)

- Connected apps (Settings > Connected apps): connect Google Calendar, Gmail and Google Drive, one
  at a time. Ask "what's on my calendar tomorrow?", "did Awa email me about the budget?" or "find my
  budget spreadsheet". Gink always asks before adding an event or writing or sending an email, never
  keeps what it reads, and disconnecting removes its access at Google too

## 0.1.7 (October 2026)

- The Gink Developer Console (/developers): Dashboard, Playground (with ready-to-copy code),
  API keys, Usage per key, Metrics (requests, errors, response times, tokens, models), Logs
  (never the contents of requests), Batches and Docs
- Batch API: up to 100 chat requests at once (POST /v1/batches), processed in the background,
  results as JSONL; batches carry on after a server restart

## 0.1.6 (October 2026)

- Websites: "make me a website for my bakery" -> Gink builds it and gives you a link to share;
  "change my website: ..." updates it. Settings > Account > Your websites. Pages are sandboxed
  (they can't touch Gink sign-ins or send data anywhere), have no password fields, and show
  "Made with Gink"

## 0.1.5 (October 2026)

(Not released on its own -- these changes reached everyone in 0.1.6.)

- Gink in your terminal: `pip install gink-ai`, then `gink "question"`, a chat (`gink`), piped files,
  web search (`-s`) and images (`--image`), with your Developer API key
- The Developer API has its own OpenAPI description (/v1/openapi.json); requests without a model
  use Gink Crystal
- Security: the server no longer publishes an automatic list of all its endpoints (/docs)

## 0.1.4 (October 2026)

- Android: voice works -- speak to Gink (the mic button and voice conversations), hear answers in
  the natural Gink voices (the phone's own voice when offline), and say "Hey Gink" while Gink is
  open (Settings > Voice). Say it in one go -- "Hey Gink, what's the weather?" -- and Gink answers

## 0.1.3 (October 2026)

- Agent mode: Gink carries out multi-step tasks and shows each step as it goes, and asks before
  sensitive actions (sending messages, calls, deleting, locking or sleeping the computer).
  Settings > Capabilities > "Ask before sensitive actions"
- Security: Settings > Account lists your signed-in devices; sign out any of them, or all
  others at once (they're refused immediately). "Log out" now ends the session on the server.
  The server also tells browsers to use HTTPS only, and checks who issued Google, Microsoft and
  Apple sign-ins
- Two-step verification: Settings > Account. After your password (or email code, or Google,
  GitHub, Microsoft, Apple -- and after a password reset), Gink asks for a code from an
  authenticator app. 10 one-time recovery codes. The authenticator key is stored encrypted
- Languages: Gink answers in the language you write in (it used to drift into English), and voice
  understands any language: Settings > Voice > Language > "Automatic" (the new default) uses
  Whisper on your server, which detects the language itself
- Offline song recognition works: it can learn songs and recognise them (it never could before)
- Security updates: newer anyio and cryptography (Apple Silicon); the app no longer ships pytest
- Email works on Render's free plan: codes are sent through Brevo's web API (Render blocks
  email ports there). The owner dashboard can send a test email and shows why one failed
- Settings > Location: see your area, detect your approximate location, and turn location off
  completely (Gink then asks when it needs a place)

## 0.1.2 (October 2026)

- Android: Gink now asks for the microphone (voice, "Hey Gink") and can set alarms
- When Gink can't reach its server, it says why and what to do (for example, check the
  phone's date and time, or Wi-Fi and mobile data)

## 0.1.1 (October 2026)

- A 32-bit Android edition for phones such as TECNO POP and itel
- Gink can search the web and shows its sources
- Photos work again (Groq retired the previous photo model)
- Update notices: Gink tells you when a new version is out
- Windows and Linux installers
- Clearer sign-in on the web when the sign-in window is closed

## 0.1.0 (October 2026)

The first public beta of Gink.

- Chat with streaming answers, chat history that saves itself, smart titles and drafts
- Voice: natural voices, voice conversations, and "Hey Gink" detected on the device
- Actions: alarms, timers, reminders, tasks, files (PDF, Word, Excel...), images, weather,
  currency and maths; on computers also apps, folders, music, volume and screenshots
- Web search with sources, and a morning briefing that picks up where you left off
- Sync across devices; sign in with email, Google, GitHub, Microsoft or Apple
- Gink on the web, the Gink Developer API, and Claude models with Gink Pro
- Apps for Mac, Windows, Linux and Android
