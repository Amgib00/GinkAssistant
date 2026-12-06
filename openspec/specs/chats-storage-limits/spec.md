# Chats, storage and usage limits

## Purpose
People keep Recents tidy without losing chats, see and free what Gink stores on a device, and always know when a usage limit resets.

## Requirements

### Requirement: Archived chats
A chat SHALL be archivable from its menu (apps and web): it leaves Recents, stays in Settings > Privacy > Archived chats with Unarchive, syncs as archived to the person's other devices, and "Archive all chats" SHALL archive every chat without deleting anything.

#### Scenario: Archive on one device
- **WHEN** a chat is archived on the computer
- **THEN** it is archived on the phone after syncing, and Unarchive brings it back to Recents

### Requirement: Storage
On the apps, Settings > Storage SHALL show how much space Gink uses on the device and what remains free, by kind (chats, images, files, offline AI model, "Hey Gink" speech model, song data), and SHALL free one kind at a time after a second click, without touching the others.

#### Scenario: Freeing images
- **WHEN** the person deletes Images (clicking twice)
- **THEN** images Gink made are removed and files Gink made are kept

### Requirement: Usage-limit reset times
A daily-limit answer SHALL include the exact reset time (resets_at, plus Retry-After); the apps and web app SHALL show it in the person's local time, and the web app SHALL show a notice when the limit has reset, also after a reload.

#### Scenario: Limit reached
- **WHEN** the person sends a message after today's allowance is used
- **THEN** the message says when it resets in their own time (for example "12:00 AM tomorrow"), not "midnight (UTC)"

### Requirement: Shared chat links
A chat SHALL be shareable from its menu as a public, read-only snapshot at /c/<id> containing only the user's messages and Gink's answers (pictures become "[attachment]"), rendered without any scripts; Settings > Privacy > Shared links SHALL list them with views and let the owner delete them, after which the link stops working.

#### Scenario: A message contains a script
- **WHEN** a shared chat contains "<script>" in a message
- **THEN** the page shows it as text and runs nothing

### Requirement: Temporary chats
From the new-chat screen a person SHALL be able to start a temporary chat, shown with a notice and a dashed message box, that is never written to storage, never synced, never listed in Recents, and is discarded when they leave it; Gink still keeps its messages in mind while it lasts.

#### Scenario: Leaving a temporary chat
- **WHEN** a person has a temporary chat and starts a new chat
- **THEN** the temporary chat is gone and the new chat is a normal one

### Requirement: Code viewer
Code blocks of 15 lines or more SHALL offer "Open", showing the code in a side panel with a title (from a file name mentioned just before it, else the language), a language badge, Copy with a menu (Copy, Download), Expand, Close and line numbers aligned with the code; a new answer's longest code block of 30 lines or more SHALL open by itself on screens 900 px or wider, never for chats opened from history.

#### Scenario: A long file in an answer
- **WHEN** Gink answers with "Here's voice_bridge.py" and 40 lines of Python
- **THEN** the viewer opens titled "Voice bridge" with a PY badge and 40 numbered lines

### Requirement: Design preview
For HTML and SVG code the viewer SHALL offer Preview and Code, opening on Preview: the page or graphic rendered in a sandbox that runs its scripts but cannot reach Gink (no same-origin access).

#### Scenario: An HTML card
- **WHEN** Gink answers with an HTML card that runs a script and tries to read Gink's sign-in
- **THEN** the preview shows the card with its script's result, and the sign-in stays unreachable

### Requirement: Videos in a chat
A video attached or dragged into a chat SHALL be sent to the AI as a few frames taken in order (five pictures at most with any photos), with a sentence saying what they are; the video itself SHALL stay on the device, and one that can't be played SHALL be explained in plain words.

#### Scenario: A short clip
- **WHEN** someone drags a 10-second video into the message box and asks what happens
- **THEN** Gink answers from frames taken across the clip

#### Scenario: A format the device can't play
- **WHEN** the video can't be played on the device
- **THEN** Gink says so and suggests an .mp4 video or a photo

### Requirement: Long chats keep working
A chat SHALL never fail because it has grown long: earlier versions of an artifact SHALL not be sent again (the newest stays), and every request SHALL fit the AI model's limit -- less room for the answer, then older turns folded, never left out -- or go to a model that takes more; only one message too long for any model SHALL be refused, in plain words; the model's real limits SHALL be learned from the AI service's own answers.

#### Scenario: A page made three times
- **WHEN** a chat that made a page three times asks for one more section
- **THEN** only the newest version of the page goes along and the answer comes, from a model that takes it if needed

### Requirement: Long chats are read whole
Every message SHALL carry the whole chat. When it doesn't all fit, the older turns SHALL be folded into one message: the person's own words and the details that matter for the newest message word for word, every other message by its number and how it starts; the newest version of every artifact and the last turns SHALL stay whole.

#### Scenario: A budget from the start of a long chat
- **WHEN** someone gave a budget of 1,850 euros in the first message of a 200-message chat and now asks what it was
- **THEN** the answer is 1,850 euros, read from the folded chat, not a guess

### Requirement: Plain words when the AI refuses
When the AI service still refuses a request, or is busy, the person SHALL see plain words -- the chat is too long, or Gink's AI is busy and when to try again -- never the service's own message or Gink's account details.

#### Scenario: Busy everywhere
- **WHEN** every model has used up this minute
- **THEN** the person reads that Gink's AI is busy and when to try again, without an organization id or an upgrade link

### Requirement: Opened chats on the web are readable at once
In the web app, an answer SHALL be formatted as it arrives and an opened chat SHALL show its answers formatted at once (no raw Markdown, no artifact code), then with the server's formatting; a question card answered by the next message SHALL show closed with its answer; a chat opened again SHALL show formatted without waiting; and an opened chat SHALL never make its scheduled task again.

#### Scenario: Opening a chat with a question card
- **WHEN** the person opens a chat where Gink asked a question and they answered it
- **THEN** the card shows their answer, closed, and the artifact that followed shows as its card

### Requirement: Spreadsheets and slide decks
Excel (.xlsx, .xlsm), PowerPoint (.pptx) and LibreOffice (.odt, .ods, .odp) files attached in the apps or the web app SHALL be read: every sheet row by row with dates shown as dates, every slide in the deck's order with its speaker notes. Each part SHALL be checked for its unpacked size before it is read, entity tricks SHALL be refused, and old formats (.doc, .xls, .ppt) SHALL be answered with how to save them in the new one.

#### Scenario: A budget workbook
- **WHEN** someone attaches budget.xlsx and asks when the school fees are due
- **THEN** the answer uses the sheet's rows, with the due date as a date

#### Scenario: A zip bomb
- **WHEN** an attached file would unpack to more than 40 MB in one part
- **THEN** it isn't read and the person is told it's too big

### Requirement: Link cards
When Gink's server opens the links in a message, the answer in the apps and the web app SHALL start with a card for each: what it is, its title, who posted it, its length and counts, and the picture Gink looked at, or why it couldn't be opened. The picture SHALL be served only under an unguessable address for 15 minutes; developers' streams SHALL never carry cards.

#### Scenario: A reel
- **WHEN** someone sends a Facebook reel link
- **THEN** a "Facebook reel" card with its title, who posted it and its picture shows above the answer

### Requirement: Each chat keeps its own memory
Every few messages, a chat SHALL keep a short memory of what it is about, what was decided and what is still to do, used in that chat only and synced with it. The chat's menu SHALL show it, with forgetting one line, forgetting all of it and turning it off for that chat. Temporary chats and healthcare workspaces SHALL keep none.

#### Scenario: A long chat stays on track
- **WHEN** a chat about a portfolio has grown past the messages the AI can take
- **THEN** Gink still knows what the chat is about and what was decided, from that chat's memory

#### Scenario: Turned off for one chat
- **WHEN** someone turns off "Keep a memory for this chat"
- **THEN** nothing is kept for that chat and nothing from it is sent as its memory

### Requirement: An answer stays in its chat
An answer SHALL be shown and saved only in the chat it was asked in, even when the person opens another chat while it is being written.

#### Scenario: Switching chats mid-answer
- **WHEN** someone asks in chat A and opens chat B before the answer is finished
- **THEN** the answer is saved in chat A and nothing appears in chat B

### Requirement: Links into Settings on the web
The web app SHALL open Settings at a section from a link (/app#settings/<section>) and open Gink's memory from /app#memory, keeping the link through sign-in and removing it once used.

#### Scenario: Gink Genie's settings link
- **WHEN** someone chooses Gink's settings in Gink Genie
- **THEN** Gink on the web opens with Settings showing

### Requirement: Files stay with their chat
A document attached in a chat SHALL stay with that chat on the device (not synced; none for a temporary chat; deleted with the chat), and later messages in the chat SHALL get the parts of it that matter for them without attaching it again. A chat's memory SHALL copy names, numbers, amounts, dates and choices exactly, with the message each one came from.

#### Scenario: A question three messages later
- **WHEN** someone attached a menu earlier and now asks what time the restaurant opens
- **THEN** Gink answers from the menu kept with the chat

### Requirement: Files changed in their own format
When a message asks to change a file attached with it, or one kept with the chat that it points at, Gink SHALL change that file in its own format -- Word, Excel, PowerPoint, LibreOffice, CSV, text and code, PDF (pages, forms, details) and pictures -- keeping everything else exactly as it was, and SHALL give the new file as a card.

#### Scenario: A year changed everywhere
- **WHEN** someone attaches report.docx and writes "replace 2025 with 2026 everywhere"
- **THEN** every 2025 becomes 2026, in the body and the header, the bold words stay bold, and report.docx comes back as a card

#### Scenario: A question about the file
- **WHEN** the message asks what the file says rather than asking for a change
- **THEN** Gink answers it and no file is changed

### Requirement: Changes Gink can account for
After changing a file Gink SHALL say what it changed and what it couldn't, and the chat SHALL keep the newest version so the next change builds on it. The AI SHALL only give a list of edits; the file SHALL be changed by Gink's own code, which checks every changed part before the file is rebuilt.

#### Scenario: A change that can't be made
- **WHEN** someone asks to change "Lagos" in a document that never mentions it
- **THEN** Gink says it isn't in the document and still makes the other changes

### Requirement: Files in another format
A message such as "make it a PDF" or "turn it into Word" SHALL give the file in that format: documents as PDF, Word, PowerPoint, Markdown, text or a web page; tables as Excel or CSV; pictures as PNG, JPG, WebP or PDF. An artifact SHALL be downloadable as Word, PDF, Excel or PowerPoint.

#### Scenario: A deck as a PDF
- **WHEN** someone writes "make the slides a PDF" in a chat that has plan.pptx
- **THEN** plan.pdf comes back as a card

### Requirement: Answers continue after a dropped connection
When the connection drops while an answer is being written, the server SHALL keep writing it, in memory only and for
at most 15 minutes, and Gink's apps and web app SHALL pick it up from the last piece they received once the
connection is back (GET /ai/resume/{id}?from=N). Stopping an answer SHALL stop it on the server too.

#### Scenario: Wi-Fi drops halfway through a long answer
- **WHEN** the connection is lost after half of an answer has arrived and comes back a minute later
- **THEN** the answer goes on from where it stopped, with nothing repeated or missing, and is saved in the chat

### Requirement: The rest of an answer the server no longer has
When the server no longer has an unfinished answer (it restarted), the device SHALL ask for the rest of it with what
it already has (gink_resume_from), and the rest SHALL be joined on without repeats. The web app SHALL pick up an
unfinished answer after a reload.

#### Scenario: The page is reloaded mid-answer
- **WHEN** someone reloads the web app while an answer is still coming
- **THEN** the chat shows the whole answer when the server has finished it

### Requirement: Messages wait for the connection
A message sent while offline SHALL stay in the chat and be sent when the connection is back, and the web app SHALL
keep it across a reload. A line on the chat page SHALL say when Gink is offline, reconnecting or back online.

#### Scenario: Sending in a tunnel
- **WHEN** someone sends a message with no signal
- **THEN** the chat says it will be sent when they're back online, and it is answered then, once

### Requirement: Requests tried again, done once
Requests SHALL be tried again by themselves after a dropped connection or a restarting server (502, 503, 504), each
with an Idempotency-Key so that the server does it only once; tasks, reminders and other changes SHALL be saved on the
device and synced as soon as the connection returns.

#### Scenario: A reminder added offline
- **WHEN** someone adds a reminder with no connection and the connection comes back
- **THEN** the reminder syncs to their other devices within seconds, without waiting for the next minute

### Requirement: Low data
The server SHALL compress its responses (gzip) except live streams; the web app's page SHALL carry an ETag and open
without internet once it has been opened; Data saver (Auto, On, Off; Auto follows the browser's data saver and slow
connections) SHALL send smaller photos and video frames and check for changes less often.

#### Scenario: 2G
- **WHEN** the browser reports a 2G connection and Data saver is Auto
- **THEN** a photo is sent at most 1,024 pixels on its long side

### Requirement: Drag and drop any file
Any file, several files or whole folders SHALL be accepted when dropped anywhere on the chat page, with a clear drop
area while dragging. Files Gink can't fully read SHALL still be attached and described: their type and size, what an
archive or database holds, the words inside an old Office file.

#### Scenario: A folder of mixed files
- **WHEN** someone drops a folder holding a PDF, a .psd and an .apk
- **THEN** all three are attached: the PDF is read, the others are described by their type and size

### Requirement: Large files go up in parts
On the web, files over 4 MB SHALL go up in parts that continue after a dropped connection, up to 2 GB by default;
parts SHALL grow on a fast connection and shrink on a slow one, the file's chip SHALL say how much is up and how long
is left, removing it SHALL stop the upload and delete what's up, and the same file dropped again SHALL carry on where
it stopped; videos SHALL still give their frames on the device.

#### Scenario: A 60 MB recording on mobile data
- **WHEN** the connection drops at 40% of a 60 MB upload and comes back
- **THEN** the upload goes on from 40% and the recording is heard

#### Scenario: An 800 MB project archive after a reload
- **WHEN** the page reloads at 300 MB of an 800 MB ZIP and the same file is dropped again
- **THEN** the upload carries on from 300 MB, and the chip shows "312 of 800 MB · 3 min left" as it goes

### Requirement: Big files read in pieces
Gink SHALL read a big file in pieces, never whole in memory: an archive's folders, kinds and files and the ones that
explain it, big Office files' text without their media, a big PDF's first pages, a long text's start and end and how
many lines, a database's tables, a long recording; a file that would unpack to far more than its packed size SHALL be
listed and never read.

#### Scenario: A 1.2 GB backup
- **WHEN** someone attaches site-backup.tar.gz of 1.2 GB
- **THEN** Gink says what's in it, reads its README, and lists its files, without unpacking it to disk

### Requirement: Files inside an archive by name
A message that names a file inside an attached archive, by path or file name, SHALL get that file read and given to
the AI with the message, in the web app and the apps, for as long as the archive is kept.

#### Scenario: One file in a ZIP
- **WHEN** someone attaches harbour-app.zip and asks "what does routes.py do?"
- **THEN** Gink reads harbour-app/src/routes.py from the archive and answers from it

### Requirement: Any file in the apps
The apps SHALL take any kind of file from the + menu and files of any size dropped on the window, reading big ones
where they are on the device, and SHALL send long recordings to be heard in parts.

#### Scenario: A 300 MB log dropped on the desktop app
- **WHEN** someone drops a 300 MB server log on the desktop app
- **THEN** Gink gives its start, its end and how many lines it has
