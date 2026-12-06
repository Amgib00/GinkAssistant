# Languages and voice

## Purpose
Gink answers and listens in the person's language, on every platform.

## Requirements

### Requirement: Reply language
With the reply language "Same as my message" (the default), Gink SHALL be told to answer in the language the person writes in; with a chosen language, it SHALL always answer in that language.

#### Scenario: Writing in French
- **WHEN** a person writes in French with the default setting
- **THEN** the AI is instructed to reply in French

### Requirement: Automatic speech language
With the speech language "Automatic (any language)" (the default), the apps SHALL transcribe speech with Whisper on the Gink server (which detects the language), and SHALL fall back to Google recognition in the device's language when the server can't be used.

#### Scenario: The server is unreachable
- **WHEN** the transcription request fails
- **THEN** recognition falls back to Google with the device's language

### Requirement: Voice on Android
On Android, Gink SHALL ask for the microphone permission when first needed, listen with the phone's speech recognizer, speak with the natural Gink voices from the server and fall back to the phone's own voice, and declare the speech services Android 11+ requires.

#### Scenario: Microphone refused
- **WHEN** the person refuses the microphone permission
- **THEN** Gink says it needs the microphone and where to allow it

### Requirement: "Hey Gink"
On desktops Gink SHALL listen offline for "Hey Gink" (Vosk), and on Android while Gink is open (the phone's recognizer); a question said together with the wake phrase SHALL be answered without asking again.

#### Scenario: Said in one go
- **WHEN** a person says "Hey Gink, what's the weather in Dakar?"
- **THEN** Gink answers that question directly

### Requirement: Hey Gink keeps listening
Every app SHALL declare the microphone permission in the form its build tool reads (Briefcase: "permission", singular), and on Android the wake listener SHALL keep listening through busy, network and server hiccups (waiting longer each time, up to 30 seconds), switch to online recognition when the phone has no offline language, and stop only when the microphone permission is off or the phone has no speech service, saying why.

#### Scenario: A busy recognizer
- **WHEN** the phone's recognizer reports "busy" several times in a row
- **THEN** Hey Gink keeps listening and still wakes on "Hey Gink"

### Requirement: Wake on just "Gink"
Besides "Hey Gink", Gink SHALL wake when what it heard starts with "Gink", on computers, Android and the web app, unless the person turns that off in Settings > Voice.

#### Scenario: "Gink, what time is it?"
- **WHEN** someone says "Gink, what time is it?" with Hey Gink on
- **THEN** Gink wakes with the glow and answers

#### Scenario: Not at the start
- **WHEN** someone says "I think Gink is great"
- **THEN** Gink doesn't wake

### Requirement: The news read story by story
When Gink reads the news aloud, it SHALL read one story at a time, saying where each comes from, with the player on that story, and stopping SHALL stop both the voice and the reading.

#### Scenario: Stopping the news
- **WHEN** someone presses the green ring while Gink reads the second story
- **THEN** Gink stops speaking and doesn't go on to the third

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
