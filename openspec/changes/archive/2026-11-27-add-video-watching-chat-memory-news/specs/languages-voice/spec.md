## ADDED Requirements

### Requirement: The news read story by story
When Gink reads the news aloud, it SHALL read one story at a time, saying where each comes from, with the player on that story, and stopping SHALL stop both the voice and the reading.

#### Scenario: Stopping the news
- **WHEN** someone presses the green ring while Gink reads the second story
- **THEN** Gink stops speaking and doesn't go on to the third
