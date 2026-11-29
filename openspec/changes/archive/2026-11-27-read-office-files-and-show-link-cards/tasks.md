## 1. Build
- [x] 1.1 attachments.py: Excel, PowerPoint and LibreOffice readers (dates, slide order, notes), size-checked parts, the hardened XML reader on the server too; the apps' file picker; links to Office files
- [x] 1.2 Link cards: web_reader.card and the picture store, the stream's first chunk, GET /links/picture/{token}, the apps (groq_worker -> main_screen -> chat page) and the web app
- [x] 1.3 The chat honours "Search the web" off (no automatic search, no links opened)
- [x] 1.4 API: /v1/files/read and /v1/websites with OpenAPI entries; SDKs and CLI; READMEs
- [x] 1.5 Website: release notes page from CHANGELOG.md; privacy policy; features, developers and blog

## 2. Check
- [x] 2.1 Tests: tests/test_office_files.py, tests/test_api_files_and_websites.py, tests/test_link_cards.py, the full suite on Python 3.11 and 3.13
- [x] 2.2 Real browser (Chromium): link cards above an answer and after it; real Office and LibreOffice files read the same
