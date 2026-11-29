## 1. Projects

- [x] 1.1 services/projects.py: kinds, limits, clean, summary, ProjectStore with sync, context_messages
- [x] 1.2 A chat's project in history.py, synced; older copies keep it; deleting a project keeps its chats
- [x] 1.3 Sync kind "projects" in the apps and the server; payloads measured as stored
- [x] 1.4 context_fit shortens a project's files message before giving up on a model
- [x] 1.5 The Workspace page in the shared chat page: list, new project, a project's page, crumb, Recents, Move to project
- [x] 1.6 Apps: store, events, files read like attachments, the AI reads the project
- [x] 1.7 Web app: projects in localStorage and /sync, the same rules in JavaScript (GinkProjects)
- [x] 1.8 API, CLI and both SDKs; the console's agent form

## 2. Smarter agents

- [x] 2.1 An expert's system prompt; calculate (safe_math.py) for agents and Genie
- [x] 2.2 effort (auto/low/medium/high) and the review of a substantial answer
- [x] 2.3 project for agents

## 3. Code sandbox (off until GitHub's tests pass)

- [x] 3.1 code_sandbox.py: worker, limits, read-only folders, output in memory
- [x] 3.2 tools/fetch_sandbox.py with pinned hashes; the server image fetches it; render.yaml keeps it off
- [x] 3.3 /v1/code/run, /v1/code/runtimes, the agents' code tool, SDKs and gink run
- [x] 3.4 Tests with WebAssembly written in the tests; GitHub's sandbox job with the real runtimes
- [ ] 3.5 Switch GINK_CODE_SANDBOX on once the sandbox job passes (the owner)
