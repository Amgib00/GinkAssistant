# Releases

## Purpose
Every release builds all installers and publishes them together.

## Requirements

### Requirement: Release checks
Before building, the Release workflow SHALL check that the version looks like vX.Y.Z, matches pyproject.toml, and hasn't been released, and SHALL stop with a clear message otherwise.

#### Scenario: Version already released
- **WHEN** someone runs Release with an existing version
- **THEN** the check job fails within seconds, before any build

### Requirement: Installers
A release SHALL publish Gink-mac-arm64.dmg, Gink-mac-x86_64.dmg, Gink-windows-x64.msi, Gink-linux-amd64.deb, Gink-android.apk and Gink-android-32bit.apk.

#### Scenario: Download page
- **WHEN** the release is published
- **THEN** every button on the website's Download page downloads its file

### Requirement: Pull requests
Only collaborators (and Dependabot) SHALL be able to keep a pull request open: others SHALL get a friendly comment and the pull request closed. Accepted pull requests SHALL be labelled from their changed files, assigned to the owner, put in the "Next release" milestone, added to the project when one is configured, and send the owner a review request; the workflow SHALL never run the pull request's own code.

#### Scenario: A pull request from an outsider
- **WHEN** someone who isn't a collaborator opens a pull request
- **THEN** it is closed with a comment inviting them to open an issue instead

### Requirement: The website is always whole
Every build of the website SHALL name its styles and scripts with that build's version and mark each page with it; a page the browser kept from an earlier build SHALL be loaded fresh once, so the site never shows half-styled.

#### Scenario: A tab brought back
- **WHEN** a browser shows a page it kept from before a new build
- **THEN** the page loads fresh with the new build, once

### Requirement: Release notes on the website
The website SHALL have a release notes page built from CHANGELOG.md -- every release, newest first, the same notes the apps show -- linked from the footer, and rebuilt whenever the changelog changes.

#### Scenario: A new release
- **WHEN** the changelog gets a new release
- **THEN** the website's release notes show it first

### Requirement: Docs on the website
The website SHALL have a docs page, linked from every page's menu and footer, that explains how to use Gink and what to do when something isn't working.

#### Scenario: Finding help
- **WHEN** someone opens Docs from the website's menu
- **THEN** they find how to use voice, chats and chat memory, links and videos, the news, maps, code and scheduled tasks
