## ADDED Requirements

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
