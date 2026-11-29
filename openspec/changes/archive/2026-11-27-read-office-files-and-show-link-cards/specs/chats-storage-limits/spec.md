## ADDED Requirements

### Requirement: Spreadsheets and slide decks
Excel (.xlsx, .xlsm), PowerPoint (.pptx) and LibreOffice (.odt, .ods, .odp) files attached in the apps or the web app SHALL be read: every sheet row by row with dates shown as dates, every slide in the deck's order with its speaker notes. Each part SHALL be checked for its unpacked size before it is read, entity tricks SHALL be refused, and old formats (.doc, .xls, .ppt) SHALL be answered with how to save them in the new one.

#### Scenario: A budget workbook
- **WHEN** someone attaches budget.xlsx and asks when the school fees are due
- **THEN** the answer uses the sheet's rows, with the due date as a date

#### Scenario: A zip bomb
- **WHEN** an attached file would unpack to more than 40 MB in one part
- **THEN** it isn't read and the person is told it's too big

### Requirement: Link cards
When Gink's server opens the links in a message, the answer in the apps and the web app SHALL start with a card for each: what it is, its title, who posted it, its length and counts, and the picture Gink looked at, or why it couldn't be opened. The picture SHALL be served only under an unguessable address for 15 minutes; developers' streams SHALL never carry cards.

#### Scenario: A reel
- **WHEN** someone sends a Facebook reel link
- **THEN** a "Facebook reel" card with its title, who posted it and its picture shows above the answer
