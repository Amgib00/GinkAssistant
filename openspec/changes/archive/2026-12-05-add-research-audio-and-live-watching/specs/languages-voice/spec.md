## ADDED Requirements

### Requirement: Audio heard, changed and made
Voice notes and audio files SHALL be heard line by line with their times; changed in their own format when the
message says how (trim, cut a part out, speed, volume, fade, less noise, mono, another format); and made in Gink's
natural voice on request ("make an MP3 saying ..."), as MP3, WAV, OGG, M4A or FLAC.

#### Scenario: Cut a cough out
- **WHEN** someone attaches memo.ogg and asks "cut out the part where I cough"
- **THEN** Gink finds the time from what's said and gives memo.ogg back without that part, saying what it changed

#### Scenario: A question about a voice note
- **WHEN** someone attaches a voice note and asks "what does she say?"
- **THEN** Gink answers from what's said and doesn't change the file

### Requirement: Replies as voice notes
Any reply SHALL be playable as a voice note (play, waveform, 1x/1.5x/2x, download), and on the web a voice message
SHALL get a voice note back.

#### Scenario: Voice note from a reply
- **WHEN** someone chooses Voice note under an answer
- **THEN** a player with the answer in Gink's voice appears in that message, ready to play or download

### Requirement: Live keeps watching
With Keep watching on, Live SHALL look again when the shared screen or camera changes clearly and has settled, and
speak up -- at most every 20 seconds, never while Gink is speaking, and only for 10 minutes after the person last
asked. A question asked out loud SHALL be answered out loud, and Live's answer SHALL have Copy.

#### Scenario: A new screen
- **WHEN** someone shares their screen with Keep watching on and opens a spreadsheet
- **THEN** Gink says briefly what's new on the screen, without being asked
