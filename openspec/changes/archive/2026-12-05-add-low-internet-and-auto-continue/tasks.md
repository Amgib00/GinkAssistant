## 1. Server

- [x] 1.1 Resumable answers: gink_resume / X-Gink-Resume, GET+DELETE /ai/resume/{id} and /v1/chat/completions/resume/{id}, keep-alive comments, a retry of the same id joins the running answer, gink_resume_from joined without repeats
- [x] 1.2 Idempotency-Key middleware (memory only, 10 minutes, per caller, 422 for a different request, streams passed through)
- [x] 1.3 gzip for responses (not streams); ETag for the web app's page; /app/sw.js
- [x] 1.4 Agents: /events?after=N (API and console), keep-alives, the same run for the same Idempotency-Key, blocking runs shielded, interrupted runs carry on after a restart
- [x] 1.5 Uploads in parts (/uploads, /v1/uploads; encrypted, memory-held key, deleted once read or after an hour); upload_id in /attachments/read, /files/edit, /files/convert and /v1/files/*
- [x] 1.6 Any file described (attachments.describe_any: archives, SQLite, old Office words, type and size)

## 2. The web app and the chat page

- [x] 2.1 Requests retried with backoff and Idempotency-Keys; waiting for the connection; the connection line
- [x] 2.2 Answers resumed after a drop, a stall or a reload; Stop stops the server too
- [x] 2.3 Messages queued offline (kept across a reload); sync again as soon as the connection is back
- [x] 2.4 Sign-in (the /login page and the in-app form) retried and waiting for the connection
- [x] 2.5 Data saver (Auto / On / Off) on every device; the offline copy of the page (service worker)
- [x] 2.6 Drag and drop any file or folder anywhere; uploads in parts with progress

## 3. The apps, Genie and the console

- [x] 3.1 services/net.py; ApiClient retries with keys; sync retries soon after a failure
- [x] 3.2 groq_worker resumes answers; the agent mode's steps wait for the connection
- [x] 3.3 Genie: requests retried, a long fix re-joined, folders dropped
- [x] 3.4 Console: playground answers resumed, agent timelines resumed, requests retried

## 4. Developers

- [x] 4.1 CLI and both SDKs 0.3.27: retries with Idempotency-Keys, chat_stream()/chatStream() resumed, interactions streams resumed, uploads in parts

## 5. Checks

- [x] 5.1 Tests: resumable answers, idempotency, agents' events and restart, uploads, any-file reading, apps' resume and retries, CLI/SDKs
- [x] 5.2 Real-browser checks: an answer cut mid-way and resumed, a message sent offline, a reload mid-answer, sign-in retried, files and a folder dropped
