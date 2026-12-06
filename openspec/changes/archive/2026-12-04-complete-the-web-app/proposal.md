## Why

The owner asked to "build the full web app, add all what is missing and fix all what is broken". An audit of Gink on
the web, in a real browser against a real server, found that most of the + menu (Add photos or files did nothing;
Morning briefing, Tasks & alarms, Identify a song, Today's news, Media Studio and New chat said "That's available in
the Gink app on your computer or phone"), the sidebar's Media Studio, the "Make an image" suggestion, the Workspace's
Tasks button, the briefing's Continue links and eight Settings rows only worked in the apps.

## What Changes

- Every item of the + menu works on the web: the browser's file picker; the morning briefing, made by the server from
  the account's synced tasks, reminders and events, the weather and a headline (and by itself each morning while
  Gink is open in a tab); Tasks & reminders (the apps' page, synced both ways, with reminders that notify while the
  tab is open); Identify a song (a WAV recorded in the browser); Today's news; Media Studio (the apps' page, images
  kept in the browser); New chat.
- Settings on the web: test notification, natural voice test, profile photo, city and approximate location, use
  memories, the briefing's time and Try it now. The web's AI knows the city, as the apps' does.
- Fixes found on the way: messages at the start screen were invisible; another account in the same browser saw the
  last one's memories and profile; a change made during a sync waited a minute; Settings could fail to draw a panel
  whose details hadn't come; the apps' Tasks page was titled "Workspace" like the projects page.
- Developers and agents: POST /v1/briefing, `gink briefing`, client.briefing() and gink.briefing() (CLI/SDK 0.3.25),
  and a morning_briefing tool for managed agents that use the web.

## Out of scope

- Alarms and timers on the web (they ring on the phone or computer that set them).
- Briefings delivered while no Gink tab is open (the web has no background).
- Syncing Media Studio's gallery between devices (it stays in the browser, like a chat's files).

## Platforms

Web app (all browsers; the song needs a microphone and a secure page), the server, the API, the CLI, the Python and
JavaScript SDKs, managed agents. The apps get the Tasks page's title and the Settings fix.
