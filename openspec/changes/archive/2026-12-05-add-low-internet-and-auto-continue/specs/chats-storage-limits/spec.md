## ADDED Requirements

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
On the web, files over 4 MB SHALL go up in parts that continue after a dropped connection, up to 100 MB; videos SHALL
still give their frames on the device.

#### Scenario: A 60 MB recording on mobile data
- **WHEN** the connection drops at 40% of a 60 MB upload and comes back
- **THEN** the upload goes on from 40% and the recording is heard
