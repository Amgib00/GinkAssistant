## ADDED Requirements

### Requirement: Big ZIPs in Genie
Gink Genie SHALL import a ZIP over 8 MB by sending it in parts first and unpacking it on the server, as big as an
upload, within the project's own limits; GitHub imports SHALL be spooled to disk past 16 MB, up to 200 MB.

#### Scenario: A 300 MB project
- **WHEN** someone adds a 300 MB ZIP of a website to a Genie project
- **THEN** it goes up in parts with its progress and its files are imported, node_modules and build folders left out
