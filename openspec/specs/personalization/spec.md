# Personalization

## Purpose
People choose how Gink writes to them (style, warmth, enthusiasm, emoji, structure) without changing what Gink can do.

## Requirements

### Requirement: Style and tone
Settings > Personalization SHALL offer a base style (default, professional, friendly, concise, candid, playful) and Less / Default / More for warmth, enthusiasm, emoji and headers and lists; each non-default choice SHALL add one instruction to every chat and agent request (apps and web), and the defaults SHALL add nothing.

#### Scenario: Concise without emoji
- **WHEN** the person chooses Concise and less emoji
- **THEN** Gink's instructions include being brief and not using emoji

#### Scenario: New settings show their real value
- **WHEN** a person who never changed these settings opens the panel
- **THEN** every choice shows Default

### Requirement: Prompt library
Typing "/" at the start of a message SHALL open a menu of built-in prompts and the person's own (theirs first), filtered by what follows the "/", chosen with the arrow keys and Enter or Tab (which never sends the message) or a click, and closed with Escape; Settings > Personalization > Prompt library SHALL let them add (up to 50, 2000 characters each, no duplicates) and delete their own prompts.

#### Scenario: Picking a prompt
- **WHEN** the person types "/tra" and presses Enter
- **THEN** the message box contains "Translate this into French:" ready to complete, and nothing is sent

### Requirement: Prompts on every device
When signed in, the person's prompts SHALL be kept with their account: each device SHALL take the account's list when Gink starts, upload its own prompts the first time the account has none, and send every addition or deletion right away; signed out, prompts stay on the device; deleting the account deletes them.

#### Scenario: Deleting on another device
- **WHEN** a prompt is deleted on one device
- **THEN** it is gone from the "/" menu on the other devices the next time Gink starts there

### Requirement: Question cards
When Gink truly can't do a good job without something only the person knows it SHALL be able to ask 1 to 3 questions as a card with 2 to 4 tappable options each, a line to type their own answer, Skip and paging, sending all answers as the person's next message; what the person types SHALL be their answer (the send arrow lights up, Enter or the arrow sends it), and the AI's own "Other" options SHALL be left out.

#### Scenario: Typing an answer
- **WHEN** the person types "Any you choose" on a question card
- **THEN** the send arrow lights up and sending gives "My answers: ... -> Any you choose"

### Requirement: Recalled memories
Before each answer the memories matching the message (shared meaningful words, at most 3) SHALL be shown as "Recalled memory" and used, in the apps and on the web (memories reach the web through sync), unless memory is turned off.

#### Scenario: Asking about exams
- **WHEN** the person saved "My exams start on 12 November" and asks "When are my exams?"
- **THEN** "Recalled memory: My exams start on 12 November" appears above the answer

### Requirement: Gink just makes it
An open request -- "make me anything", "surprise me", "add more to it", "continue", "improve it" -- SHALL be made directly with sensible choices and one short line saying what was chosen, never answered with questions about which kind, style or colours.

#### Scenario: Make me anything
- **WHEN** someone says "make me anything"
- **THEN** Gink makes something complete and says in a line what it chose, without a question card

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

### Requirement: The whole app on the web
Every item of the web app's + menu, sidebar and start screen SHALL do on the web what it does in the apps: Add photos or files opens the browser's file picker, and Morning briefing, Tasks & reminders, Identify a song, Today's news, Media Studio and New chat work in the browser. Only alarms and timers stay in the apps, and the web SHALL say so where they're asked for.

#### Scenario: A file from the + menu
- **WHEN** someone on the web chooses + > Add photos or files and picks budget.pdf
- **THEN** the browser's file picker opened and budget.pdf is attached to the message, as when it's dropped

#### Scenario: Media Studio on the web
- **WHEN** someone opens Media Studio from the sidebar and creates "a sunset over the harbour" in the 16:9 shape
- **THEN** the image appears in the gallery, stays there after a reload in that browser, and can be opened, saved or deleted

### Requirement: Tasks and reminders on the web
The web app SHALL show the tasks, reminders and events the person's devices sync, in the apps' Tasks page, and SHALL let them add one in their own words, tick it off and delete it, syncing every change. A reminder that comes due while Gink is open in a tab SHALL notify them, with Done.

#### Scenario: A reminder added on the web
- **WHEN** someone types "remind me to call Ama at 5pm" in Tasks & reminders on the web
- **THEN** a reminder "Call Ama" at 17:00 is shown and synced, and their apps show it too

### Requirement: The morning briefing on the web
The web app SHALL give the morning briefing in its own chat from the + menu and Settings > Try it now, and by itself each morning while Gink is open in a tab (at the briefing time, or the first time Gink opens that morning, until noon), made by the server from the same parts as the apps' briefing.

#### Scenario: The briefing from the + menu
- **WHEN** someone with a reminder at 17:00 chooses + > Morning briefing on the web
- **THEN** a new chat shows the weather where they are, the reminder under Today, and a headline
