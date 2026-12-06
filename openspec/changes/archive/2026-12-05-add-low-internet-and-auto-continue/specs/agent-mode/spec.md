## ADDED Requirements

### Requirement: Agents keep going when the connection drops
A managed agent run SHALL keep going on the server when the device that started it loses its connection, and its live
steps SHALL be picked up again from where they stopped (GET /v1/interactions/{id}/events?after=N; the console's
/dev/interactions/{id}/events). Starting a run again with the same Idempotency-Key SHALL give the same run.

#### Scenario: The console loses its connection mid-run
- **WHEN** the console's connection drops after 3 steps of a 7-step run and comes back
- **THEN** the timeline goes on from step 4 and shows the answer when the run ends

### Requirement: Agents carry on after a server restart
A run that a server restart interrupted SHALL carry on by itself from its last saved step, once and within 30
minutes; the apps' agent mode SHALL wait for the connection and go on with the same step.

#### Scenario: A deploy during a run
- **WHEN** the server restarts while a run is on its fifth step
- **THEN** the run goes on from that step and finishes, and its steps say it carried on after a restart
