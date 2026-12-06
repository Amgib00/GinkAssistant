## ADDED Requirements

### Requirement: Code tools on, checked first
Running code (Python and JavaScript in Gink's sealed sandbox) SHALL be on by default for agents, and SHALL run nothing
for anyone until the server's own self-check of each runtime has passed; the server owner can still turn it off.

#### Scenario: A fresh server
- **WHEN** a Gink server starts with its runtimes installed
- **THEN** it checks each runtime once, and agents get the code tool only for the languages that passed

### Requirement: Agents research by themselves
Agents that may use the web SHALL search, read pages and look in research sources (research_sources) by themselves
when a task needs it, and each step SHALL be shown as it happens.

#### Scenario: A report with sources
- **WHEN** an agent is asked for a report on rain gardens with sources
- **THEN** its steps show research_sources and web_search, and the report cites the records with their licences
