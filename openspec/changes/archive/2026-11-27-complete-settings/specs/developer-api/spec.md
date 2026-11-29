## ADDED Requirements

### Requirement: Memory edits and usage in the API
The API SHALL let developers change a memory's words while keeping its id, and read today's allowance with each of the last days' messages, images and songs, the same as Settings; the SDKs and the CLI SHALL offer both.

#### Scenario: Editing a memory
- **WHEN** a developer sends PATCH /v1/memories/{id} with new text
- **THEN** the memory keeps its id with the new words, and an unknown id gets a not_found error

#### Scenario: Usage over time
- **WHEN** a developer asks GET /v1/usage?days=14
- **THEN** they get today's used and limit, the plan, when it resets, and 14 days, oldest first and today last
