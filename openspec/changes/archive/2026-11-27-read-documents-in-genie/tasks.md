## 1. Build
- [x] 1.1 Server: documents stored like pictures (checked by their first bytes, size-limited), read with the attachment reader once, off the event loop; read_file, list_files, the file API, renames, preview, ZIP/GitHub import, environments
- [x] 1.2 genie.html: documents uploaded as their bytes, marked in the file tree, opened read-only in the Code tab
- [x] 1.3 Genie's instructions and read_file's description; the agents page, OpenAPI, changelog, website

## 2. Check
- [x] 2.1 Tests: tests/test_genie_documents.py, the full suite on Python 3.11 and 3.13
- [x] 2.2 Real browser (Chromium): a spreadsheet opened in Genie's Code tab, read-only, then a code file editable again
