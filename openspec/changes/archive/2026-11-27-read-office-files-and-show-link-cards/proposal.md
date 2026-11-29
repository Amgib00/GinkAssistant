## Why

The owner asked to "continue with progress and more". Gink read PDFs and Word files but not the spreadsheets and
slide decks people send most (Excel, PowerPoint, LibreOffice); the links Gink opened (0.1.164) were invisible in the
chat; developers had no API for files or websites (the backlog: "no /v1 for websites, song recognition, file
reading"); and "Search the web" off in Settings didn't stop the chat from searching or opening links.

## What Changes

- Excel (.xlsx/.xlsm), PowerPoint (.pptx) and LibreOffice (.odt/.ods/.odp) files are read wherever files are: the
  apps, the web app, links and the API -- every sheet row by row with dates as dates, every slide with its notes.
  Each part's unpacked size is checked first (zip bombs) and a hardened XML reader refuses entity tricks.
- Link cards: the answer starts with a card for each link Gink opened (what it is, title, who posted it, length,
  counts, the picture Gink looked at, why not); the picture is kept 15 minutes under an unguessable address.
- "Search the web" off: no automatic searching and no links opened in the apps and the web app.
- API: POST /v1/files/read and /v1/websites (create, publish, edit, list, get, delete); SDKs 0.3.20 and the CLI
  (`gink read FILE`, `gink site`, `gink sites`).
- Website: release notes built from the changelog; the privacy policy explains how shared links are opened.

## Out of scope

- Old binary Office formats (.doc, .xls, .ppt): Gink says how to save them as the new ones.
- Keeping link cards with a saved chat (their pictures expire with the server's 15-minute store).
- Song recognition in the API (it relies on an unofficial client).

## Platforms

Server, macOS (Catalina too), Windows, Linux, Android (64- and 32-bit), iOS, the web app, Gink Genie, the API, the CLI,
both SDKs (gink-ai 0.3.20) and the website.
