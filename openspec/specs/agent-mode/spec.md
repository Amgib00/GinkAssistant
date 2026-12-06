# Agent mode

## Purpose
Gink carries out multi-step tasks with its tools, shows what it is doing, and asks before anything sensitive happens.

## Requirements

### Requirement: Multi-step tasks
The agent SHALL be able to use tools over up to 12 rounds for one request, and SHALL show each step as it runs (running, done, failed, skipped) in typed chats.

#### Scenario: Several actions
- **WHEN** a person asks to set an alarm and message someone
- **THEN** the checklist shows both steps and their outcome

### Requirement: Approval before sensitive actions
In typed chats with "Ask before sensitive actions" on, the agent SHALL ask the person before sending a message, making a call, deleting an item or forgetting a memory, and before quitting an app, locking or sleeping the computer, reading the clipboard or taking a screenshot when it chose that step itself as part of a longer task; no answer within 2 minutes SHALL count as no.

#### Scenario: Declined
- **WHEN** the person taps Don't allow
- **THEN** the step is not done, the AI is told, and the final answer says it wasn't done

#### Scenario: Asked for directly
- **WHEN** the person directly asks "lock my screen"
- **THEN** it happens without an approval question

### Requirement: Knowing the device
The apps SHALL tell the AI which device they run on (model, system, chip, memory, laptop or phone), and the web app SHALL describe the browser and system it sees; asked which device or system they're using, Gink SHALL answer, and it SHALL never ask the person which operating system they use.

#### Scenario: Which device
- **WHEN** someone on a MacBook Air with macOS Catalina asks "which device am I using?"
- **THEN** Gink answers that it's a MacBook Air with macOS 10.15 Catalina

### Requirement: Checking the device itself
On computers, "do a check", "check my computer" or "why is my laptop so slow" SHALL run a read-only device check (system and whether it still gets security updates, time since restart, processor and memory, storage, battery health, the busiest apps, protection, and updates when asked) and Gink SHALL explain what it found and what to do, instead of giving steps to check by hand.

#### Scenario: Do a check now
- **WHEN** someone types "do a check now please"
- **THEN** the device check runs and the answer lists what it found and what to do about each issue

### Requirement: Working on code projects
On a computer, Gink's agent SHALL be able to map a code project in the home folder, find where something is in its code, change files with a backup first, and run the project's own tests, linter or build.

#### Scenario: Fix and check
- **WHEN** someone asks Gink to fix the failing test in their project
- **THEN** Gink finds the code, changes it, runs the project's tests and says which files changed and whether the tests pass

#### Scenario: A phone
- **WHEN** the app runs on a phone
- **THEN** the code project tools are not offered

### Requirement: Only the project's own checks
The checks SHALL run only a command chosen from the project's own files (never one written by the AI or found in the conversation), without a shell and with a time limit, and the agent SHALL ask first when it runs them inside a longer task.

#### Scenario: Asked first in a chain
- **WHEN** the agent decides to run the tests while fixing code
- **THEN** it asks "Run the tests of shop?" before running them

### Requirement: Reading repositories
GitHub repositories mentioned in a chat, and Gink's own source when asked how Gink works, SHALL be read by the server so answers come from the real code, the source files before their tests.

#### Scenario: Where is sign-in
- **WHEN** someone asks where sign-in is handled in github.com/owner/app
- **THEN** the answer names the files from that repository

### Requirement: Scheduling from the agent
The apps' agent SHALL be able to schedule a task for Gink's server (schedule_task), which appears in its answer as the same task card as in a chat.

#### Scenario: Every day at 9
- **WHEN** someone tells the agent "every day at 9 remind me to drink water"
- **THEN** the answer has a task card and the task is made on Gink's server

### Requirement: More room and thought
For something being built (a page, an app, a long document) the apps and the web app SHALL allow a longer answer, and for hard questions (proofs, step-by-step problems) more reasoning.

#### Scenario: A landing page
- **WHEN** someone asks for a complete landing page
- **THEN** the answer has room to finish the page

### Requirement: Using its tools by itself
In the apps' chats (typed or spoken, without photos) the AI SHALL be able to hand a request to Gink's own tools by itself, and the agent SHALL then do it in the same reply; a request about a device part that isn't working, or to run a check, SHALL go to the tools directly.

#### Scenario: A camera that isn't working
- **WHEN** someone asks "can you run some check for why my camera is not working"
- **THEN** Gink runs the device check focused on the camera and says what it found and what to do

#### Scenario: The AI chooses
- **WHEN** a request in other words needs something done on the device and the AI hands it over
- **THEN** the agent does it in the same reply, with its steps shown

### Requirement: Camera and microphone checks
The device check SHALL be able to focus on the camera or the microphone: whether the system sees it, whether it reports a problem, whether access is turned off (and Gink's own permission on a Mac), and which open apps may be holding it -- read-only, like the rest of the check.

#### Scenario: Another app holds the camera
- **WHEN** a video-call app is open during a camera check
- **THEN** the check names it and suggests quitting the ones not in use

### Requirement: Answers always finish
A chat answer SHALL always end in plain words: when the AI service fails or a model slips on a tool call, the reply keeps what was written and says what happened, and its spinner stops; a raw error is never shown.

#### Scenario: A slip in the middle of an answer
- **WHEN** the answer stops because of an error
- **THEN** the reply ends with a sentence saying it stopped early, and nothing keeps spinning

### Requirement: Agents open links
Agents (managed agents, scheduled tasks and the apps' agent) SHALL open links with Gink's link reader -- pages, PDFs, posts and reels, as data between markers -- and only when it can't, search the web for the page. The apps' agent SHALL have read_link, off when "Search the web" is off; with the person's own Groq key the apps SHALL open links on the device.

#### Scenario: An agent opens a PDF
- **WHEN** a managed agent is asked to summarise a linked PDF
- **THEN** its read_page step returns the PDF's text

### Requirement: Any file on this computer
The apps' agent SHALL read any file in the person's home folder (a document's parts numbered, a picture described), change it in its own format only after keeping a backup, never in hidden or system folders, and make a copy in another format next to it.

#### Scenario: A budget on the computer
- **WHEN** someone asks the agent to add a taxi row to ~/Documents/budget.xlsx
- **THEN** the row is added, its formulas keep working, and the old version is kept in file backups

### Requirement: Code tools on, checked first
Running code (Python and JavaScript in Gink's sealed sandbox) SHALL be on by default for agents, and SHALL run nothing
for anyone until the server's own self-check of each runtime has passed; the server owner can still turn it off.

#### Scenario: A fresh server
- **WHEN** a Gink server starts with its runtimes installed
- **THEN** it checks each runtime once, and agents get the code tool only for the languages that passed

### Requirement: Agents research by themselves
Agents that may use the web SHALL search, read pages and look in research sources (research_sources) by themselves
when a task needs it, and each step SHALL be shown as it happens.

#### Scenario: A report with sources
- **WHEN** an agent is asked for a report on rain gardens with sources
- **THEN** its steps show research_sources and web_search, and the report cites the records with their licences

### Requirement: Agents keep going when the connection drops
A managed agent run SHALL keep going on the server when the device that started it loses its connection, and its live
steps SHALL be picked up again from where they stopped (GET /v1/interactions/{id}/events?after=N; the console's
/dev/interactions/{id}/events). Starting a run again with the same Idempotency-Key SHALL give the same run.

#### Scenario: The console loses its connection mid-run
- **WHEN** the console's connection drops after 3 steps of a 7-step run and comes back
- **THEN** the timeline goes on from step 4 and shows the answer when the run ends

### Requirement: Agents carry on after a server restart
A run that a server restart interrupted SHALL carry on by itself from its last saved step, once and within 30
minutes; the apps' agent mode SHALL wait for the connection and go on with the same step.

#### Scenario: A deploy during a run
- **WHEN** the server restarts while a run is on its fifth step
- **THEN** the run goes on from that step and finishes, and its steps say it carried on after a restart
