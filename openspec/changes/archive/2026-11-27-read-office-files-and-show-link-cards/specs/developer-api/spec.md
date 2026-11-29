## ADDED Requirements

### Requirement: Files in the API
POST /v1/files/read (a multipart file, or JSON with a data: URL or base64) SHALL return a file's text -- PDF, Word, Excel, PowerPoint, LibreOffice, text and code -- with its name, size in characters, pages or slides; over 20 MB SHALL be a 413; photos and videos SHALL point to see() and watch(). The Python and JavaScript SDKs and `gink read FILE` SHALL use it.

#### Scenario: A slide deck
- **WHEN** a developer reads plan.pptx with client.files.read
- **THEN** they get every slide's text in order, with the number of slides

### Requirement: Websites in the API
/v1/websites SHALL make a website from a description, publish one from HTML, change one with an instruction, list them, show one with its HTML and take one down, with the apps' limits and cleaning; errors SHALL use the API's error shape. The SDKs and `gink site` / `gink sites` SHALL use it.

#### Scenario: A bakery's page
- **WHEN** a developer calls client.websites.create("A page for Ama's bakery in Accra")
- **THEN** they get its id, title and address under /s/
