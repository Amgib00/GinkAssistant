## ADDED Requirements

### Requirement: Documents in projects
Gink Genie SHALL keep PDF, Word, Excel, PowerPoint and LibreOffice files added to a project unchanged and SHALL give their text when it reads them; it SHALL NOT edit them.

#### Scenario: A price list to build from
- **WHEN** someone adds prices.xlsx and asks for a price page from it
- **THEN** Genie reads the workbook's rows and builds the page, and prices.xlsx keeps its exact bytes

#### Scenario: Writing over a document
- **WHEN** Genie tries to write text into menu.pdf
- **THEN** it is refused and told to write a text file instead
