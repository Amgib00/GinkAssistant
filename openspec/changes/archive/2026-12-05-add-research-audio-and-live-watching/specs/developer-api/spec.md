## ADDED Requirements

### Requirement: Research in the API
POST /v1/research SHALL return records from the research sources -- each with source, kind, title, url, authors,
date, summary, ids, license and relations -- choosing the sources from the query's words unless kinds are given; GET
/v1/sources SHALL return the written register of the sources and their terms. Chat SHALL take "gink_research". The CLI
(gink research, gink sources) and both SDKs (research(), researchSources()/research_sources()) SHALL use them.

#### Scenario: Papers with their licences
- **WHEN** a developer calls client.research("rain gardens", kinds="papers")
- **THEN** each record has its DOI link and its licence, such as CC BY 4.0

### Requirement: Audio in the API
/v1/audio/speech SHALL give WAV, MP3, Opus, AAC or FLAC; /v1/files/edit SHALL change audio files; /v1/files/convert
SHALL turn audio into another format and a video's sound into audio; /v1/files/make SHALL speak text as audio.

#### Scenario: A voice note
- **WHEN** a developer runs gink say "See you at 6" -o note.ogg
- **THEN** note.ogg is an Ogg/Opus voice note in Gink's voice

### Requirement: Licensed sources for Gink's model
Gink's own model SHALL learn only from sources in a written register whose licence allows training, each with a
written licence file; data the owner licenses or buys SHALL need a signed licence, records of conversations people's
opt-in, and nothing non-commercial, no-derivatives, unlicensed or another AI's output. Every record SHALL keep its
metadata and relations, and every training row SHALL be traceable to its source and licence.

#### Scenario: An unsigned licence
- **WHEN** the owner registers their company's manuals with the licence template but hasn't signed it
- **THEN** build_sources.py --check says the source is out because its licence isn't signed yet
