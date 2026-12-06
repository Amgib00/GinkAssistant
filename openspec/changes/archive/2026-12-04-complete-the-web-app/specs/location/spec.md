## ADDED Requirements

### Requirement: Location on the web
Settings > Location on the web SHALL save a city found by Gink's server or estimate it from the connection, and the web's answers and briefing SHALL use it like the apps' do. A local or private address SHALL never be looked up, and lockdown mode SHALL refuse the estimate.

#### Scenario: The approximate location
- **WHEN** someone in Kumasi chooses "Use my approximate location" on the web
- **THEN** their city becomes "Kumasi, Ghana" and their next briefing gives Kumasi's weather
