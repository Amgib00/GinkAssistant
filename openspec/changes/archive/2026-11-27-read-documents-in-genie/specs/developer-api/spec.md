## ADDED Requirements

### Requirement: Documents in environments
An environment SHALL accept PDF, Word, Excel, PowerPoint and LibreOffice uploads by their file ending, SHALL list them as documents, and agents SHALL read their text with read_file.

#### Scenario: An agent reads a menu
- **WHEN** a developer uploads menu.pdf to an environment and asks an agent about a price on it
- **THEN** the agent reads the PDF's text and answers from it
