## Why

The owner asked for the sidebar's Workspace to hold projects of every kind, and for Gink's agents to be far more
capable. People keep coming back to the same piece of work across chats (a trip, an exam, a business, an app), and
each new chat starts from nothing; agents answered without checking their work or their numbers.

## What Changes

- Projects in the Workspace: a project of any of 18 kinds keeps its chats, instructions Gink follows in each of them,
  and files Gink reads there; a project's chat starts with the project's brief and the parts of its files that
  matter for the question. Projects sync everywhere; deleting one keeps its chats.
- The same projects in the apps, the web app, the API (/v1/projects; gink_project in chat; project in agents), the
  CLI and both SDKs.
- Smarter agents: an expert's method, exact numbers (calculate), high effort to plan and to check, a review of a
  substantial answer before it's given; Genie gets calculate.
- A WebAssembly code sandbox for agents and the API, built and tested but switched off on the server until GitHub's
  sandbox tests pass with the real runtimes.

## Out of scope

- Sharing a project with other people (projects are personal for now).
- Images and videos as project files (they stay in chats).
- Switching the sandbox on: the owner does that after the sandbox job passes.

## Platforms

macOS, Windows, Linux, Android, iOS (the shared chat page), the web app, Gink Genie, Gink's server and API, the CLI,
the Python and JavaScript SDKs, the website.
