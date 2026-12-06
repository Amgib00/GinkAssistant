## ADDED Requirements

### Requirement: Documents and pictures in their own format
Gink Genie and the managed agents SHALL read a document's numbered parts, change documents (edit_document) and pictures (edit_picture) in their own format, make Word, PowerPoint, Excel, PDF and other files (make_document), turn files into other formats (convert_file) and see what a picture shows (look_at_picture, allowed in plan mode); a file made from another SHALL be listed among the files changed.

#### Scenario: A board pack
- **WHEN** someone asks Genie to update docs/report.docx to 2026 and make a PDF of it
- **THEN** report.docx is changed in place and docs/report.pdf is created
