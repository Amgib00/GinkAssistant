## Why

The owner asked for the full Settings: everything missing from General, Voice, Keyboard, Account, Parental controls,
Workspace, Scheduled tasks, Privacy, Billing, Usage, Capabilities, Memory, Personalization, Storage, Connected apps,
Location, Morning briefing, Sync, Advanced, Help and About. They also asked for icons in place of the "Share" button
on "Share my Gink Genie sessions", the "Open" buttons of the privacy choices and "Start import", and for the list of
memories to move into one place, "Gink's memory", opened with an eye button, where memories can be viewed, added,
edited and deleted.

## What Changes

- Every Settings section gets its missing rows, each with a real effect in the apps and the web app: text size, chat
  width, how Gink opens, following answers, code wrapping, spell checking, answer-ready and task notifications, a
  notification sound and quiet hours; voice sounds and captions; every keyboard shortcut; when the account was made
  and how to sign in; teens' messages this week; renaming a workspace and making admins; editing scheduled tasks;
  deleting chats automatically and all shared links; payment receipts; images and 30 days of usage; effort and what
  answers include; about you, units and formats; saved places and the time zone; briefing days and parts; storage
  details; disconnecting every app; syncing again; updates, diagnostics and resetting every setting; Gink's status
  and reporting a problem; device, version info and open-source licenses.
- Icon buttons, with words for screen readers, replace Share, Open and Start import.
- Gink's memory: search, add, edit and forget in one dialog; edits keep the memory's id, so they sync.
- Links into Settings on the web (/app#settings/<section>, /app#memory); Gink Genie links to Settings and follows
  "Open links in my messages".
- API: PATCH /v1/memories/{id}, GET /v1/usage; SDKs 0.3.22; CLI `gink memories edit` and `gink usage`.

## Out of scope

- New billing plans or prices; receipts are for payments that went through.
- Sharing settings between different accounts; device-only settings (text size, chat width, sounds) stay on each
  device.

## Platforms

Server, macOS (Catalina too), Windows, Linux, Android (64- and 32-bit), iOS, the web app, Gink Genie, the API, the CLI,
both SDKs (gink-ai 0.3.22) and the website.
