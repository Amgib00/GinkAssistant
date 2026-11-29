## ADDED Requirements

### Requirement: Projects in the API
The API SHALL let developers list, create, change and delete the account's projects and their files, and SHALL give
a chat completion with gink_project, or an interaction with project, the project's context.

#### Scenario: A chat that knows the project
- **WHEN** a developer sends a chat completion with gink_project set to their project's id
- **THEN** their own system message stays first and the AI also receives the project's brief and files

### Requirement: Agents check their work
A managed agent SHALL work out numbers with an exact calculator, think at high effort to plan and to check unless
told otherwise, and review a substantial answer against the task before returning it, unless review is false.

#### Scenario: A wrong first answer
- **WHEN** an agent's first answer after several tool calls has a wrong figure
- **THEN** the review step fixes it and the interaction returns the corrected answer, with a review step saying it improved it

### Requirement: Code runs only where it's switched on
The API SHALL run code only in the WebAssembly sandbox, without network access or the server's files, within time,
memory and output limits, and SHALL answer code_not_enabled where the server's owner hasn't switched it on.

#### Scenario: Not switched on
- **WHEN** a developer calls POST /v1/code/run on a server where GINK_CODE_SANDBOX is off
- **THEN** the response is 503 with the error code code_not_enabled
