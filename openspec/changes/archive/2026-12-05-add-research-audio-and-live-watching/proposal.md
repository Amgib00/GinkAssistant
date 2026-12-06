## Why

The owner asked for agents whose code tools are on and that use the internet by themselves (and can be seen doing
it); Gink that sees the screen, listens and answers in real time; recognising real people through research, not only
pictures; whole videos from shared links; audio created, edited, read and voiced "like WhatsApp and more"; a developer
console without raw Markdown, with copy buttons and a premium look; and depth from professional sources beyond the
open web -- books, code with its full history, workflow records and media archives -- with metadata and relations
travelling with each record and a written licence for every source.

## What Changes

- Running code for agents is on by default, gated by each server's own self-check of its sandbox.
- Gink shows each step it takes for an answer (searched, opened, watched, looked in a source) as it happens.
- Research beyond the open web: scholarly papers, preprints, medicine, books, a repository's commit history, openly
  licensed media, country data and public figures, each record with its metadata, relations and licence -- in chat
  by itself, for agents (research_sources), and in the API (/v1/research, /v1/sources), CLI and SDKs.
- People: public figures researched by name; a person in a photo named only when the photo itself says who.
- A shared YouTube link is watched whole, with what's said and when.
- Audio: heard with times, changed in its own format, made in Gink's voice; replies as voice notes.
- Live keeps watching (opt-in) and answers out loud when asked out loud; its answer can be copied.
- The developer console is rebuilt: formatted answers, copy buttons, step timelines, Research and Audio pages.
- Gink's own model: a written register of licensed sources with a rights gate, provenance and credits.

## Out of scope

- Recognising a person from their face, by any route. Looking up private people or where anyone lives.
- Buying proprietary datasets on the owner's behalf: the pipeline takes what the owner licenses, with its paperwork.
- Whole videos from other platforms' links than YouTube (those keep moments + the first 30 minutes of sound).

## Platforms

Server (Render), the apps (macOS, Windows, Linux, Android, iOS -- shared chat page), the web app, the developer
console, the CLI and both SDKs (0.3.26), and tools/gink_model.
