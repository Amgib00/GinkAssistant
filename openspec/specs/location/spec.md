# Location

## Purpose
Local answers (weather, briefing) without surprises.

## Requirements

### Requirement: Location settings
Settings > Location SHALL show the area in use (set by the person, or estimated from the IP address), let the person set a city or detect their approximate one, and offer "Use location in answers".

#### Scenario: Location turned off
- **WHEN** "Use location in answers" is off
- **THEN** Gink uses no city and makes no IP-based estimate, and asks when it needs a place

### Requirement: Location on the web
Settings > Location on the web SHALL save a city found by Gink's server or estimate it from the connection, and the web's answers and briefing SHALL use it like the apps' do. A local or private address SHALL never be looked up, and lockdown mode SHALL refuse the estimate.

#### Scenario: The approximate location
- **WHEN** someone in Kumasi chooses "Use my approximate location" on the web
- **THEN** their city becomes "Kumasi, Ghana" and their next briefing gives Kumasi's weather
