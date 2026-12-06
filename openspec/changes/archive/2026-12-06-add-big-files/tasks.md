## 1. Uploads
- [x] 1.1 Limits from the environment (2 GB, per account, free disk), parts up to 8 MB, 507 when there's no room
- [x] 1.2 A part index; UploadFile that reads and seeks, decrypting only what's read; copy_to; read() up to 100 MB
- [x] 1.3 Fingerprints carry on an upload already started

## 2. Reading big files
- [x] 2.1 big_files.describe: archives, Office and EPUB, PDF, text, SQLite, pictures, audio, anything else
- [x] 2.2 Zip bombs listed, never read; no single read over 256 MB
- [x] 2.3 entries, read_entry, describe_entry, iter_entry, mentioned

## 3. Server
- [x] 3.1 /attachments/read and /v1/files/read read big uploads in pieces (audio from a temporary copy)
- [x] 3.2 /uploads/{id}/entries, /entry, /download (and /v1); OpenAPI
- [x] 3.3 Genie import and /v1/environments/{id}/import from an upload; GitHub ZIPs spooled to disk
- [x] 3.4 The access log drops query strings

## 4. Clients
- [x] 4.1 Web app: growing parts, fingerprint, progress and time left, cancel, files named inside archives
- [x] 4.2 Apps: any file from +, big dropped files in pieces, long recordings in parts, named archive files
- [x] 4.3 Genie: big ZIPs in parts
- [x] 4.4 CLI (gink read --files / --entry) and both SDKs 0.3.29

## 5. Docs and release
- [x] 5.1 Website, privacy policy, changelog, INTEGRATION.md, about; version 0.1.175
- [x] 5.2 Tests: uploads, big files, server, apps, SDKs, browser
