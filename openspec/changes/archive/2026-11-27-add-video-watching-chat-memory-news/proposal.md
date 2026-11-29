## Why

The owner's screen recordings showed answers full of raw ``` and ** marks (a Markdown example holding Python code,
blocks cut off mid-answer), grey stripes in tables, a question in one chat answered with another chat's work, the
live news playing an unrelated channel's video while reading a different story, and maps drawn as pictures on the
Mac. They asked for Gink to watch a whole clip or film from its link, for a memory for every chat in the sidebar, for
the news to show what it says, and for the earlier plan's open items: real maps, better code blocks, a real map and
docs on the website, and a release across the suite.

## What Changes

- Videos behind links are watched whole: a video file, a page with its own video, or a shared Dropbox or Google Drive
  file is downloaded (up to 250 MB), looked at across its length (18 moments) and heard (its first 30 minutes).
  Social sites stay previews, said honestly.
- Chat memory: every chat keeps what it is about, what was decided and what's left, used in that chat only; read,
  forget or turn it off from the chat's menu. Never in temporary chats or healthcare workspaces.
- An answer always lands in the chat it was asked in.
- Clean Markdown everywhere: fences nest inside Markdown examples, a cut-off block says so, long answers continue by
  themselves, speech and notifications carry no marks, tables have no stripes, errors show no account ids.
- The news: stories from newsrooms around the world, each played with its own video (the article's, a matching
  recent clip of the same story, or its picture) while Gink reads it.
- Code blocks: Run for Python and JavaScript, Preview for HTML and SVG.
- Maps: older engines get a vector map from MapLibre 1.15 instead of picture squares.
- Website: the home page's map is live and comes from the website's own files; a docs page.
- API: POST /v1/chat/memory, GET /v1/news, "gink_continue"; SDKs 0.3.21; CLI `gink news`, /memory and /forget.

## Out of scope

- Downloading videos from social sites (YouTube, TikTok, Instagram, Facebook, X, Vimeo...): they don't allow it.
- Hearing more than a video's first 30 minutes, or videos over 250 MB beyond their start.
- Chat memory in temporary chats or healthcare workspaces; sharing one chat's memory with another.

## Platforms

Server, macOS (Catalina too), Windows, Linux, Android (64- and 32-bit), iOS, the web app, the API, the CLI, both SDKs
(gink-ai 0.3.21) and the website.
