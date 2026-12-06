## 1. Long chats read whole

- [x] 1.1 services/chat_reader.py: fold an older part of a chat (index, word for word by what matters, ranges),
      passages of a long message, the newest message's parts
- [x] 1.2 context_fit folds older turns instead of leaving them out; the newest message is shortened last; models'
      windows cap paid plans (Claude too)
- [x] 1.3 The apps, the web app, the CLI and the agent send and show the whole chat
- [x] 1.4 Chat memory keeps details exactly, with message numbers
- [x] 1.5 Files kept with a chat (history.py, the web app's IndexedDB) and read by later messages

## 2. Files of every kind

- [x] 2.1 services/file_editor.py: numbered views, exact edits for Word, Excel, PowerPoint, LibreOffice, CSV, text,
      PDF and pictures, the AI's edits with one retry, conversions; file_maker makes PowerPoint and JSON
- [x] 2.2 More files read: RTF, EPUB, notebooks, emails, ZIP archives
- [x] 2.3 Apps: a file attached or kept with the chat changed or converted from a message; the desktop agent's
      read_file, edit_file, convert_file; artifacts downloaded as Word, PDF, Excel or PowerPoint
- [x] 2.4 Web app: /files/edit and /files/convert from a message, file cards that download, the same rules as the apps
- [x] 2.5 Server and API: /files/* and /v1/files/*, view in /v1/files/read, OpenAPI
- [x] 2.6 Genie and agents: edit_document, make_document, convert_file, edit_picture, look_at_picture
- [x] 2.7 CLI gink edit / convert / make; Python and JavaScript SDKs files.edit / convert / make

## 3. Checks

- [x] 3.1 tests/test_long_chats.py (folding, the server, the apps, the agent, chat memory, the web app in Chromium)
- [x] 3.2 tests/test_files_everywhere.py (every kind of file, the AI's edits, conversions, server, API, CLI, SDKs,
      Genie, agents, apps, the desktop agent, the web app in Chromium with the rules compared to the apps')
- [x] 3.3 Edited Word, Excel, PowerPoint and LibreOffice files opened in LibreOffice and turned into PDFs
