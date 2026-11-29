## 1. Clean Markdown and answers in their chat

- [x] 1.1 md_fences: nested fences, cut-off blocks, widget JSON repair, plain text for speech, notifications, titles
- [x] 1.2 Server: long answers continued (apps, web app; developers with gink_continue); org ids hidden in errors
- [x] 1.3 Tables without stripes in the chat and the document viewer
- [x] 1.4 Answers saved and shown only in the chat they were asked in (apps; voice paths; briefing)
- [x] 1.5 Tests: tests/test_clean_formatting.py; tests/test_chat_memory.py (the chat-binding case); real-browser check

## 2. Chat memory

- [x] 2.1 chat_memory.py; history stores and syncs it; groq_worker and bridge.js send it with the chat
- [x] 2.2 Sidebar menu: Chat memory sheet (forget a line, forget all, off for this chat)
- [x] 2.3 Server /memory/chat (web app) and /v1/chat/memory; SDKs and CLI
- [x] 2.4 Tests: tests/test_chat_memory.py (with a real-browser check of the sheet)

## 3. Videos behind links

- [x] 3.1 video_watch.py (ffmpeg): frames across the video, contact sheets, audio for speech recognition
- [x] 3.2 web_reader downloads direct files, Dropbox/Drive shares and pages' own videos, then watches them
- [x] 3.3 Privacy policy: what is downloaded, where it goes, when it's deleted
- [x] 3.4 Tests: tests/test_watch_link_videos.py (a real ffmpeg on a generated clip)

## 4. The news, code blocks, maps

- [x] 4.1 news_stories.py; /news/stories, the player page, /v1/news; apps and web app read story by story
- [x] 4.2 Run (Python, JavaScript) and Preview (HTML, SVG) in code blocks; checked in a real browser
- [x] 4.3 MapLibre 1.15 for older engines; map problems reported
- [x] 4.4 Tests: tests/test_news_that_shows_what_it_says.py, tests/test_clean_formatting.py, tests/test_real_maps.py

## 5. Website and release

- [x] 5.1 The home page's live map from the website's own files (tools/make_hero_map.py); docs.html
- [x] 5.2 Tests: tests/test_website_map_and_docs.py (a real browser: pins in place, same-origin requests, drag)
- [x] 5.3 Versions 0.1.166 and gink-ai 0.3.21, changelog, features, developers, blog, privacy policy
