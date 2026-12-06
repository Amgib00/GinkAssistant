## ADDED Requirements

### Requirement: The morning briefing in the API
POST /v1/briefing SHALL give the key owner's morning briefing (the weather in a given city, today's plans from the tasks, reminders and events their devices sync, a headline), at the time they send, with each part able to be left out. `gink briefing`, both SDKs' briefing() and a morning_briefing tool for managed agents that use the web SHALL use it.

#### Scenario: A briefing for Lagos
- **WHEN** a developer calls client.briefing(city="Lagos, Nigeria", units="f")
- **THEN** they get Markdown with Lagos' weather in Fahrenheit and their synced plans for today, and the words Gink reads aloud
