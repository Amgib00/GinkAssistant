## ADDED Requirements

### Requirement: Search the web off means no web
With "Search the web" off in Settings, the apps and the web app SHALL neither search the web by themselves nor open the links in a message; a search asked for (Gink Search) SHALL still run.

#### Scenario: A link with Search the web off
- **WHEN** someone with "Search the web" off sends a link
- **THEN** the link isn't opened and nothing is searched

### Requirement: Office files behind links
A link to a Word, Excel, PowerPoint or LibreOffice file SHALL be read like an attached one, also when the site sends it as plain bytes and only its name says what it is.

#### Scenario: A linked workbook
- **WHEN** someone links https://files.example.org/budget.xlsx
- **THEN** the answer uses the workbook's rows
