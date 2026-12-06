## ADDED Requirements

### Requirement: Idempotency keys in the API
The Developer API SHALL accept an Idempotency-Key on POST, PUT, PATCH and DELETE and give a retry the first answer; a
key used again with a different request SHALL get 422.

#### Scenario: A retried file edit
- **WHEN** a developer's /v1/files/edit request is sent twice with the same key
- **THEN** the file is changed once and both answers are the same

### Requirement: Resumable chat streams in the API
Chat streams SHALL be resumable: "gink_resume" names the answer, GET /v1/chat/completions/resume/{id}?from=N gives the
rest and DELETE stops it; "gink_resume_from" asks for the rest of a partial answer, joined without repeats.

#### Scenario: A stream cut by a train tunnel
- **WHEN** a developer's chat_stream() loses its connection halfway
- **THEN** the SDK resumes it from the last piece it received and the text has nothing repeated or missing

### Requirement: Uploads in parts
Large files SHALL go up in parts (POST /v1/uploads, PUT /v1/uploads/{id}?offset=N, GET /v1/uploads/{id}) and be used
with "upload_id" by /v1/files/read, /v1/files/edit and /v1/files/convert.

#### Scenario: An upload that picks up again
- **WHEN** an upload stops at 3 of 10 parts
- **THEN** GET /v1/uploads/{id} says 3 parts arrived and the next PUT continues from there

### Requirement: Resilient CLI and SDKs
The CLI and both SDKs (0.3.27) SHALL retry by themselves with an Idempotency-Key, resume chat and agent streams, and
upload large files in parts.

#### Scenario: A server restarting during a call
- **WHEN** the server answers 503 while it restarts
- **THEN** the SDK waits and tries again, and the call succeeds once the server is back
