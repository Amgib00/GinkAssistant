## MODIFIED Requirements

### Requirement: Long chats keep working
A chat SHALL never fail because it has grown long: earlier versions of an artifact SHALL not be sent again (the newest stays), and every request SHALL fit the AI model's limit -- less room for the answer, then older turns folded, never left out -- or go to a model that takes more; only one message too long for any model SHALL be refused, in plain words; the model's real limits SHALL be learned from the AI service's own answers.

#### Scenario: A page made three times
- **WHEN** a chat that made a page three times asks for one more section
- **THEN** only the newest version of the page goes along and the answer comes, from a model that takes it if needed

## ADDED Requirements

### Requirement: Long chats are read whole
Every message SHALL carry the whole chat. When it doesn't all fit, the older turns SHALL be folded into one message: the person's own words and the details that matter for the newest message word for word, every other message by its number and how it starts; the newest version of every artifact and the last turns SHALL stay whole.

#### Scenario: A budget from the start of a long chat
- **WHEN** someone gave a budget of 1,850 euros in the first message of a 200-message chat and now asks what it was
- **THEN** the answer is 1,850 euros, read from the folded chat, not a guess

### Requirement: Files stay with their chat
A document attached in a chat SHALL stay with that chat on the device (not synced; none for a temporary chat; deleted with the chat), and later messages in the chat SHALL get the parts of it that matter for them without attaching it again. A chat's memory SHALL copy names, numbers, amounts, dates and choices exactly, with the message each one came from.

#### Scenario: A question three messages later
- **WHEN** someone attached a menu earlier and now asks what time the restaurant opens
- **THEN** Gink answers from the menu kept with the chat

### Requirement: Files changed in their own format
When a message asks to change a file attached with it, or one kept with the chat that it points at, Gink SHALL change that file in its own format -- Word, Excel, PowerPoint, LibreOffice, CSV, text and code, PDF (pages, forms, details) and pictures -- keeping everything else exactly as it was, and SHALL give the new file as a card.

#### Scenario: A year changed everywhere
- **WHEN** someone attaches report.docx and writes "replace 2025 with 2026 everywhere"
- **THEN** every 2025 becomes 2026, in the body and the header, the bold words stay bold, and report.docx comes back as a card

#### Scenario: A question about the file
- **WHEN** the message asks what the file says rather than asking for a change
- **THEN** Gink answers it and no file is changed

### Requirement: Changes Gink can account for
After changing a file Gink SHALL say what it changed and what it couldn't, and the chat SHALL keep the newest version so the next change builds on it. The AI SHALL only give a list of edits; the file SHALL be changed by Gink's own code, which checks every changed part before the file is rebuilt.

#### Scenario: A change that can't be made
- **WHEN** someone asks to change "Lagos" in a document that never mentions it
- **THEN** Gink says it isn't in the document and still makes the other changes

### Requirement: Files in another format
A message such as "make it a PDF" or "turn it into Word" SHALL give the file in that format: documents as PDF, Word, PowerPoint, Markdown, text or a web page; tables as Excel or CSV; pictures as PNG, JPG, WebP or PDF. An artifact SHALL be downloadable as Word, PDF, Excel or PowerPoint.

#### Scenario: A deck as a PDF
- **WHEN** someone writes "make the slides a PDF" in a chat that has plan.pptx
- **THEN** plan.pdf comes back as a card
