## MODIFIED Requirements

### Requirement: Uploads in parts
Large files SHALL go up in parts (POST /v1/uploads, PUT /v1/uploads/{id}?offset=N, GET /v1/uploads/{id}), up to
2 GB by default in parts of up to 8 MB, and be used with "upload_id" by /v1/files/read (a big file read in pieces),
/v1/files/edit and /v1/files/convert (up to 100 MB); the same "fingerprint" and size SHALL carry on an upload already
started.

#### Scenario: An upload that picks up again
- **WHEN** an upload stops at 3 of 10 parts
- **THEN** GET /v1/uploads/{id} says 3 parts arrived and the next PUT continues from there

## ADDED Requirements

### Requirement: Archives in the API
The Developer API SHALL list an uploaded archive's files (GET/POST /v1/uploads/{id}/entries, with prefix or
mentioned), read one (POST /v1/uploads/{id}/entry) and give one as it is (POST /v1/uploads/{id}/download), with paths
in the request body; POST /v1/environments/{id}/import SHALL put a ZIP sent in parts into an agent's environment. The
CLI and both SDKs (0.3.29) SHALL stream files from the disk with progress.

#### Scenario: One file from a backup
- **WHEN** a developer reads site-backup.tar.gz with client.files.read and calls client.uploads.entry(id, "backup/wp-config.php")
- **THEN** the file's text comes back, read from the archive on the server
