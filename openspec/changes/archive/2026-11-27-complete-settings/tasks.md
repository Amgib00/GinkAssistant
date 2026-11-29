## 1. Settings sections

- [x] 1.1 PANELS: the missing rows in every section, the 'bars' row, icon buttons (iconBtn, ICON_WORDS)
- [x] 1.2 New preferences in prefs.DEFAULTS and the three synced lists; page prefs applied as body classes
- [x] 1.3 Apps: settings_controller actions and hooks; main screen (answer ready, quiet hours, auto-delete, last chat)
- [x] 1.4 Web app: bridge.js handlers, page prefs, usage, account info, storage, auto-delete, links into Settings
- [x] 1.5 Checked in a real browser: every section, light and dark, desktop and phone widths

## 2. Gink's memory

- [x] 2.1 The dialog: search, add, edit in place (kept across refreshes), forget, forget everything
- [x] 2.2 MemoryStore.update, POST /memory/edit, PATCH /v1/memories/{id}; synced by id
- [x] 2.3 SDKs and CLI: memories.update, `gink memories edit`

## 3. Server, API, Genie

- [x] 3.1 Usage history, account info, receipts, teens' messages this week, workspace "me"
- [x] 3.2 Links and video watching follow the account's Capabilities (chat and Genie); developers keep their parameters
- [x] 3.3 GET /v1/usage; client.usage(), gink.usage(), `gink usage`; OpenAPI
- [x] 3.4 Gink Genie links to Settings

## 4. Docs, tests, release

- [x] 4.1 Website: docs Settings section, memory page, developers page; Gink's own knowledge (about_gink = bridge)
- [x] 4.2 Tests: tests/test_full_settings.py (with a real-browser check); older tests follow the new Settings
- [x] 4.3 Versions 0.1.167 and gink-ai 0.3.22; changelog (both copies), INTEGRATION.md
