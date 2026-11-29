## ADDED Requirements

### Requirement: Gink's memory
Settings SHALL have one place, opened from Settings > Memory with an eye button, where the person can see, search, add to, edit and forget everything Gink remembers, and an edit SHALL keep the memory's identity so it reaches every device.

#### Scenario: Changing a memory
- **WHEN** the person opens Gink's memory, edits "Lives in Accra" to "Lives in Kumasi" and saves
- **THEN** the memory reads "Lives in Kumasi" on this device and, after their next sync, on their other devices and the web

#### Scenario: A refresh while typing
- **WHEN** the person is changing a memory's words and the Settings state is refreshed
- **THEN** the words they typed stay in the editor

### Requirement: Icon buttons in Settings
Settings SHALL show icon buttons, each with words for screen readers and a tooltip, for sharing Gink Genie sessions (a share icon), opening each privacy choice (an open icon) and starting a memory import (a link icon).

#### Scenario: A screen reader on Privacy choices
- **WHEN** a screen reader reaches the button beside "Privacy policy"
- **THEN** it reads "Open: Privacy policy"

### Requirement: Complete Settings sections
Every Settings section SHALL offer the choices people expect there, each with a real effect in the apps and the web app, including text size and chat width, quiet hours, automatic chat deletion, units and time formats, saved places, briefing days, what answers include, receipts, usage over the last 30 days, syncing again, diagnostics, resetting every setting and the open-source licenses.

#### Scenario: Quiet hours
- **WHEN** quiet hours are on from 22:00 to 07:00 and a scheduled task finishes at 23:00
- **THEN** no banner or sound comes, the result waits in Gink, and a reminder due at 23:00 still comes

#### Scenario: Old chats deleted automatically
- **WHEN** "Delete chats automatically" is set to 90 days
- **THEN** chats untouched for 90 days are deleted on every device, except pinned chats and the chat that is open
