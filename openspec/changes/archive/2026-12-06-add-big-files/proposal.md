## Why

The owner asked Gink to "allow any files, Zip and more over 500 MB and more on the web app and more". Files over
4 MB already go up in parts, but only up to 100 MB, and the server reads an upload whole into memory -- a ZIP of a
project, a database or a long log over a few hundred MB can't be attached at all, and Gink's server (small Render
instances) can't hold one. The apps refuse files over 20 MB, and Gink Genie only takes ZIPs up to 10 MB.

## What Changes

- Uploads up to 2 GB by default (GINK_UPLOAD_MAX_MB), in parts of up to 8 MB, refused before a byte is sent when the
  server's disk wouldn't keep enough free (507). The same file again (its fingerprint) carries on the upload already
  started. An upload reads back in pieces that seek, decrypting only what's read -- never whole in memory.
- Big files are read in pieces (services/big_files.py): an archive's folders, kinds and files and the ones that
  explain it, big Office files' text without their media, a big PDF's first pages, a long text's start and end and
  its lines, a database's tables, a long recording heard (from a temporary copy for ffmpeg). Zip bombs are listed,
  never read.
- A message that names a file inside an attached archive gets that file read and sent with it -- on the web (this
  message's archives and the chat's, for an hour) and in the apps.
- The web app: parts that grow on a fast line and shrink on a slow one, the chip says how much is up and how long is
  left, removing it stops the upload and deletes it.
- The apps: any file from the + menu and big files dropped on the window, read where they are on the device; long
  recordings sent in parts to be heard.
- Gink Genie and agents' environments unpack a big ZIP sent in parts; GitHub imports up to 200 MB, spooled to disk.
- Developers: /v1/uploads/{id}/entries, /entry and /download; /v1/environments/{id}/import; the CLI (gink read --files,
  --entry) and both SDKs 0.3.29 stream files from the disk with progress.
- Privacy: paths and messages travel in request bodies; the server's access log drops what follows "?".

## Out of scope

- 7-Zip and RAR archives (described, not unpacked: no safe pure-Python reader in the server image).
- Editing or converting files over 100 MB (they are read, not rewritten).

## Impact

- New: services/big_files.py, tests/test_big_files.py, tests/test_web_175_browser.py.
- Changed: resumable.py (limits, part index, UploadFile, fingerprints), attachments.py (entries, path, size, big
  files, named archive files, SQLite by path), backend_server.py (big reads, archive endpoints, environment import,
  Genie import, GitHub spooling, the log filter, OpenAPI), bridge.js, web_chat_view.py, main_screen.py,
  groq_worker.py, genie.html, the CLI and both SDKs, Dockerfile (big_files.py), website pages, privacy policy.
