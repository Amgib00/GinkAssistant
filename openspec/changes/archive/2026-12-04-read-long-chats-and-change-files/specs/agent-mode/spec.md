## ADDED Requirements

### Requirement: Any file on this computer
The apps' agent SHALL read any file in the person's home folder (a document's parts numbered, a picture described), change it in its own format only after keeping a backup, never in hidden or system folders, and make a copy in another format next to it.

#### Scenario: A budget on the computer
- **WHEN** someone asks the agent to add a taxi row to ~/Documents/budget.xlsx
- **THEN** the row is added, its formulas keep working, and the old version is kept in file backups
