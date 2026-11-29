## ADDED Requirements

### Requirement: Projects of every kind in the Workspace
The sidebar's Workspace SHALL list the person's projects and let them create a project of any kind Gink offers, each
kind starting with instructions they can change, and SHALL keep a project's chats, instructions and files together
on every device they sign in on.

#### Scenario: A new travel project
- **WHEN** someone opens Workspace, picks Travel and names the project "Kyoto in April"
- **THEN** the project is created with the travel instructions and appears on their other devices after they sync

#### Scenario: Deleting a project
- **WHEN** someone deletes a project that has two chats
- **THEN** its instructions and files are deleted on all their devices and both chats stay, back in Recents

### Requirement: A project's chats know the project
A chat in a project SHALL start with the project's name, kind and instructions, what its other chats are about, and
its files -- whole when they fit, otherwise the parts most relevant to the question first and the names of the rest.

#### Scenario: A question about one file
- **WHEN** a project has long files about hotels and about trains and someone asks about the rail pass
- **THEN** the AI receives the parts of the trains file first and is told the names of the files left out

#### Scenario: A small model limit
- **WHEN** a model's limit can't fit the project's files with the conversation
- **THEN** the files message is shortened, keeping its most relevant parts, and no other system message is changed

### Requirement: Chats move between projects
Someone SHALL be able to move a chat into a project, or out of it, from the chat's menu, and a copy of the chat from
an older version of Gink SHALL NOT take it out of its project.

#### Scenario: Move to project
- **WHEN** someone opens a chat's menu and chooses Move to project, then a project
- **THEN** the chat shows the project's emoji in Recents and its next answers know the project
