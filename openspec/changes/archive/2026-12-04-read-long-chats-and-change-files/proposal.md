## Why

The owner asked for Gink's AI to read long, large chats in one go with no mistakes, and for Gink to see, read, write
and edit any file, everywhere. In a long chat Gink sent only the last 24 messages and dropped the oldest turns when
even those didn't fit, so it lost what was said at the start (a budget, a name, a requirement) or answered "This chat
has grown too long for Gink's AI to read in one go". Files could be read but never changed: a Word report, a budget
workbook or a slide deck had to be rewritten by hand from Gink's answer.

## What Changes

- Every client sends the whole chat; what doesn't fit the model is folded into one message instead of being left
  out: the person's own words and the details that matter for the newest message stay word for word, the rest is
  summed up with message numbers. Only a single message too long for the model is refused.
- Files attached in a chat stay with it on the device; later messages read the parts that matter. A chat's memory
  keeps names, numbers, amounts, dates and choices exactly, with the message each came from.
- One file engine (services/file_editor.py) changes Word, Excel, PowerPoint, LibreOffice, CSV, text and code, PDF
  and pictures in their own format, keeping their look; the AI only gives a list of edits, which the engine makes
  exactly. Files turn into other formats; Gink makes PowerPoint decks.
- The same in the apps (a file attached or kept with the chat; the desktop agent's read_file, edit_file and
  convert_file), the web app, Gink Genie and the managed agents, the API (/v1/files/edit, /convert, /make; view in
  /v1/files/read), the CLI and both SDKs.

## Out of scope

- Changing the words inside a PDF in place (a PDF is converted to Word, changed, and made a PDF again).
- Old binary formats (.doc, .xls, .ppt) and drawings (.odg, .dwg).
- Syncing a chat's files between devices (they stay on the device where they were attached).

## Platforms

macOS, Windows, Linux, Android (64 and 32-bit: pictures and PDFs need Pillow and pypdf, so the 32-bit edition says
it can't change those), iOS (the shared chat page), the web app, Gink Genie, Gink's server and API, the CLI, the
Python and JavaScript SDKs, the website.
