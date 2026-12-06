## MODIFIED Requirements

### Requirement: Large files go up in parts
On the web, files over 4 MB SHALL go up in parts that continue after a dropped connection, up to 2 GB by default;
parts SHALL grow on a fast connection and shrink on a slow one, the file's chip SHALL say how much is up and how long
is left, removing it SHALL stop the upload and delete what's up, and the same file dropped again SHALL carry on where
it stopped; videos SHALL still give their frames on the device.

#### Scenario: A 60 MB recording on mobile data
- **WHEN** the connection drops at 40% of a 60 MB upload and comes back
- **THEN** the upload goes on from 40% and the recording is heard

#### Scenario: An 800 MB project archive after a reload
- **WHEN** the page reloads at 300 MB of an 800 MB ZIP and the same file is dropped again
- **THEN** the upload carries on from 300 MB, and the chip shows "312 of 800 MB · 3 min left" as it goes

## ADDED Requirements

### Requirement: Big files read in pieces
Gink SHALL read a big file in pieces, never whole in memory: an archive's folders, kinds and files and the ones that
explain it, big Office files' text without their media, a big PDF's first pages, a long text's start and end and how
many lines, a database's tables, a long recording; a file that would unpack to far more than its packed size SHALL be
listed and never read.

#### Scenario: A 1.2 GB backup
- **WHEN** someone attaches site-backup.tar.gz of 1.2 GB
- **THEN** Gink says what's in it, reads its README, and lists its files, without unpacking it to disk

### Requirement: Files inside an archive by name
A message that names a file inside an attached archive, by path or file name, SHALL get that file read and given to
the AI with the message, in the web app and the apps, for as long as the archive is kept.

#### Scenario: One file in a ZIP
- **WHEN** someone attaches harbour-app.zip and asks "what does routes.py do?"
- **THEN** Gink reads harbour-app/src/routes.py from the archive and answers from it

### Requirement: Any file in the apps
The apps SHALL take any kind of file from the + menu and files of any size dropped on the window, reading big ones
where they are on the device, and SHALL send long recordings to be heard in parts.

#### Scenario: A 300 MB log dropped on the desktop app
- **WHEN** someone drops a 300 MB server log on the desktop app
- **THEN** Gink gives its start, its end and how many lines it has
