## 1. Server

- [x] 1.1 POST /briefing from services/briefing.py with the account's synced items, the person's clock and toggles
- [x] 1.2 GET /geo/approx (the connection's city; never for local addresses; lockdown refuses)
- [x] 1.3 POST /v1/briefing, the OpenAPI entry, the managed agents' morning_briefing tool, the Docker image

## 2. Web app

- [x] 2.1 + menu: file picker, briefing, Tasks & reminders, song, news, Media Studio, new chat
- [x] 2.2 The apps' Media Studio and Tasks pages built in and opened over the chat with the chat's colours
- [x] 2.3 Synced tasks, reminders and events; reminders that come due while the tab is open
- [x] 2.4 The morning briefing by itself each morning while Gink is open in a tab
- [x] 2.5 gink://chat, gink://file and gink://open links
- [x] 2.6 Settings rows: test notification, voice test, profile photo, city, approximate location, memories, briefing

## 3. Developers

- [x] 3.1 gink briefing, client.briefing(), gink.briefing() (0.3.25)

## 4. Checks

- [x] 4.1 Server tests, quick-rule and briefing-time parity with the apps, browser tests of every new piece
