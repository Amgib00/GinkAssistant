## ADDED Requirements

### Requirement: Research beyond the open web
When a question needs scholarly papers, preprints, medical literature, books, a code repository's history, openly
licensed media, country data or a public figure's profile, Gink SHALL look in those sources by itself and give the AI
each record with its source, metadata, relations and licence, as data to cite. It SHALL not do so in lockdown mode,
when parental controls turn the web off, when the person turned it off in Settings, or for messages with pictures.

#### Scenario: Studies about a topic
- **WHEN** someone asks "What do studies say about microplastics in drinking water?"
- **THEN** Gink looks in OpenAlex, its answer cites the papers with their links, and the steps above it say "Looked in OpenAlex"

#### Scenario: A public figure, never a face
- **WHEN** someone asks "Who is Wangari Maathai?"
- **THEN** the answer uses what Wikidata and Wikipedia say about her, with sources, and never where anyone lives
- **WHEN** someone sends a photo of a stranger and asks who it is
- **THEN** Gink says it doesn't recognise people by their faces and offers to look up a public figure they name

### Requirement: Steps shown as Gink works
The chat SHALL show, above an answer, the steps Gink took for it -- links opened, videos watched, sources looked in,
web searches -- each with its own mark, in the apps and on the web.

#### Scenario: A link and a search
- **WHEN** someone shares a YouTube link and asks about it
- **THEN** "Watched the whole YouTube video: <title>" shows in the answer's steps

### Requirement: Whole videos from links
A shared YouTube link SHALL be watched from start to end, with what's said and when, sending only the video's
address, within a daily allowance and only while "Watch videos from links" is on.

#### Scenario: A moment of a long video
- **WHEN** someone shares a YouTube cooking video and asks what the price of puff-puff was
- **THEN** the answer gives the price and when it's said
