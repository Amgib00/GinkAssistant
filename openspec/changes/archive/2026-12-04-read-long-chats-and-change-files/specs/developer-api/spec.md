## ADDED Requirements

### Requirement: Files changed in the API
POST /v1/files/edit SHALL change a file in its own format from an instruction (Gink's AI works out the edits; it counts as a message) or from exact edits (no AI), returning the file, what changed and what couldn't, with errors in the API's error shape. `gink edit` and both SDKs' files.edit SHALL use it.

#### Scenario: An exact edit
- **WHEN** a developer sends budget.xlsx with the edit {"op": "set", "at": "Budget!B4", "value": "=SUM(B2:B3)"}
- **THEN** the workbook comes back with that formula in B4 and its other cells, styles and tables as they were

### Requirement: Files converted and made in the API
POST /v1/files/convert SHALL give a copy of a file in another format, POST /v1/files/make SHALL make a new Word, PowerPoint, PDF, Excel, CSV, Markdown, web page or JSON file, and /v1/files/read SHALL add a document's numbered parts (view). `gink convert`, `gink make` and both SDKs' files.convert and files.make SHALL use them.

#### Scenario: A deck from Markdown
- **WHEN** a developer calls client.files.make("pptx", "Harvest plan", "# Harvest plan\n## Week 1\n- Plant")
- **THEN** they get Harvest plan.pptx with a slide for the title and one for Week 1
