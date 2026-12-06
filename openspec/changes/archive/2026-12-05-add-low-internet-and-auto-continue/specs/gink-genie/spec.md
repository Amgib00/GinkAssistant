## ADDED Requirements

### Requirement: Long fixes survive a dropped connection
A Genie request whose connection drops while Genie works SHALL be picked up again by itself when the connection is
back (the same Idempotency-Key gives the request's own result, without doing the work twice), with its live steps
shown meanwhile. Files and whole folders SHALL be accepted by dropping them anywhere on Genie.

#### Scenario: Fixing a big project on mobile data
- **WHEN** the connection drops for two minutes while Genie fixes 12 files
- **THEN** Genie shows the finished fix when the connection is back, and nothing is changed twice
