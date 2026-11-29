## Why

Office files became readable everywhere in the chat (0.1.165), but Gink Genie skipped them: dropping a price list,
a menu PDF or a brief into a project said "not a text file or picture", and agents couldn't use the documents
uploaded to their environments. People build sites from exactly these files.

## What Changes

- Gink Genie keeps PDF, Word, Excel, PowerPoint and LibreOffice files added to a project (one by one, in a ZIP or
  from GitHub) exactly as they are, and read_file gives their text -- read once, off the server's event loop.
- Documents are never edited; renames keep their ending; the preview hands them over as downloads; the Code tab
  shows their text read-only.
- Agents read the documents uploaded to their environments; the environments API tells documents and pictures apart.

## Out of scope

- Editing documents, or making new ones inside a project (Genie writes text files; the chat makes documents).
- Old binary Office formats (.doc, .xls, .ppt): Genie says how to save them as the new ones.

## Platforms

Server, Gink Genie (web and app), the Developer API (environments and agents), both SDKs and the CLI (their uploads
already send any file).
