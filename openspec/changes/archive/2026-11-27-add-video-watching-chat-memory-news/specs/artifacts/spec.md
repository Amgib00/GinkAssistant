## ADDED Requirements

### Requirement: Code in answers runs
Python and JavaScript code blocks in answers SHALL have Run, showing the code's output beside it in a sealed space on the person's device; HTML and SVG blocks SHALL have Preview.

#### Scenario: Running Python
- **WHEN** someone presses Run on a Python block that prints a greeting
- **THEN** the output tab shows the greeting

### Requirement: Answers without stray marks
Answers SHALL never show raw Markdown marks: a code block inside a Markdown example SHALL show as one block with its code, a block cut off SHALL say so, an answer stopped by its length SHALL continue by itself, and speech, notifications, chat titles and emails SHALL be plain text.

#### Scenario: A Markdown example with Python inside
- **WHEN** an answer has a markdown block that contains a python block
- **THEN** the chat shows one Markdown block with the Python code inside it, with no stray backticks after it
