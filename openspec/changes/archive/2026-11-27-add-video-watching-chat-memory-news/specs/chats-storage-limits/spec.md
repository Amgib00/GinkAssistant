## ADDED Requirements

### Requirement: Each chat keeps its own memory
Every few messages, a chat SHALL keep a short memory of what it is about, what was decided and what is still to do, used in that chat only and synced with it. The chat's menu SHALL show it, with forgetting one line, forgetting all of it and turning it off for that chat. Temporary chats and healthcare workspaces SHALL keep none.

#### Scenario: A long chat stays on track
- **WHEN** a chat about a portfolio has grown past the messages the AI can take
- **THEN** Gink still knows what the chat is about and what was decided, from that chat's memory

#### Scenario: Turned off for one chat
- **WHEN** someone turns off "Keep a memory for this chat"
- **THEN** nothing is kept for that chat and nothing from it is sent as its memory

### Requirement: An answer stays in its chat
An answer SHALL be shown and saved only in the chat it was asked in, even when the person opens another chat while it is being written.

#### Scenario: Switching chats mid-answer
- **WHEN** someone asks in chat A and opens chat B before the answer is finished
- **THEN** the answer is saved in chat A and nothing appears in chat B
