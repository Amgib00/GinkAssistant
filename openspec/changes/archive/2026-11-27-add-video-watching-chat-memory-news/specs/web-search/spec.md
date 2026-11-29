## ADDED Requirements

### Requirement: Videos behind links are watched whole
When a link leads to a video file, to a page with its own video, or to a shared Dropbox or Google Drive video, Gink SHALL download it (up to 250 MB), look at moments from across its whole length and hear what is said in its first 30 minutes before answering, and the link's card SHALL say it was watched. Videos on social sites SHALL stay previews, said honestly.

#### Scenario: A news page with its own video
- **WHEN** someone sends a link to a news article whose page carries its own video file
- **THEN** Gink answers about what happens in the whole video, from beginning to end

#### Scenario: A reel on a social site
- **WHEN** someone sends a link to an Instagram reel
- **THEN** Gink uses the reel's preview and says it only saw the preview

### Requirement: The news shows what it says
Asked for the news, Gink SHALL read the top stories from newsrooms around the world one by one while the player shows the story being read: the newsroom's own video of it, else a recent news video whose title matches the story, else its picture -- never an unrelated channel or live stream.

#### Scenario: A story without its own video
- **WHEN** a story's article has no video and no recent video matches its headline
- **THEN** the player shows the story's picture while Gink reads it
