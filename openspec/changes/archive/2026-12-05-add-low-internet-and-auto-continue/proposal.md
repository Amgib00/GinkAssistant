## Why

The owner asked for Gink to work on low internet -- signing in, tasks, agents, long answers and long fixes -- and,
when the connection cuts while something is unfinished, for it to carry on by itself once the connection is back. On
patchy mobile data today an answer that is cut stops with "Can't reach the Gink server", a sign-in that times out has
to be typed again, and a long Genie fix or file change that loses its connection is simply lost on the device even
though the server finished it. The owner also asked that any file can be dragged and dropped on the web app.

## What Changes

- Answers continue after a dropped connection: the server keeps writing an answer the device stopped listening to
  (in memory, for a few minutes) and the device picks it up from where it stopped -- or, if the server restarted,
  asks for the rest of the answer, joined without repeats. The web app also picks an unfinished answer up after a
  reload.
- Every request from Gink's apps, web app, Genie, the console, the CLI and both SDKs is tried again by itself after
  a dropped connection or a server that is restarting, with an Idempotency-Key so the server does it once: sign-in,
  codes, file changes, Genie's fixes, tasks and agent runs are never done twice and never lost.
- Messages sent while offline wait and go when the connection is back (the web app keeps them across a reload);
  tasks and reminders are saved on the device and synced as soon as the connection returns.
- Agents: a run keeps going on the server when the device's connection drops; its live steps can be picked up again
  from where they stopped (GET .../interactions/{id}/events?after=N); a run that a server restart interrupted carries
  on by itself.
- Low data: responses are compressed (gzip), the web app's page is cached (ETag) and opens without internet (a small
  service worker); Data saver (Settings: Auto / On / Off) sends smaller photos and video frames and checks less often.
- A connection line on the chat page says when Gink is offline, reconnecting or back.
- Drag and drop: any file (and whole folders) anywhere on the page. Files Gink can't fully read are still attached,
  described (type, size, what's inside an archive or database, the words inside an old Office file); large files go
  up in parts that continue after a drop (POST /uploads), up to 100 MB.

## Out of scope

- Answering without any internet at all (the AI runs on Gink's server; the apps' offline commands stay as they are).
- Keeping answers or uploaded files on the server: the resumable answer lives in memory for 15 minutes at most; an
  upload is encrypted with a key that only the server's memory holds and is deleted when the device is done with it,
  after an hour unused, or when the server restarts.
- Pausing and resuming uploads across a server restart (the upload starts again).

## Platforms

Server (Render), the apps (macOS, Windows, Linux, Android 64/32-bit, iOS -- the shared chat page), the web app, Gink
Genie, the developer console, the CLI and both SDKs (0.3.27).
