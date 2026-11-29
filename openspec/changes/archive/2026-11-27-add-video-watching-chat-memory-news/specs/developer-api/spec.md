## ADDED Requirements

### Requirement: Chat memory and the news in the API
The API SHALL offer a conversation's own memory (POST /v1/chat/memory, with a system message to send back), today's news stories with their videos (GET /v1/news), and "gink_continue" for answers cut off by their length; both SDKs and the CLI SHALL offer the same.

#### Scenario: A developer keeps a long conversation on track
- **WHEN** a developer posts a conversation's newest messages and its memory to /v1/chat/memory
- **THEN** the reply has the updated summary, facts and a system message for the next request
