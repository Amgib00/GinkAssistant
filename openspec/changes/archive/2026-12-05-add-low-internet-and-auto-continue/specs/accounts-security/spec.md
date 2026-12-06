## ADDED Requirements

### Requirement: Signing in on a slow or dropping connection
Signing in, creating an account, codes and two-step verification SHALL be tried again by themselves after a dropped
connection or a restarting server, with the same Idempotency-Key, so a code is never sent twice for one tap and a code
the server accepted is never refused on the retry. Offline, the sign-in page SHALL say so and go on once connected.

#### Scenario: The answer to a code is lost
- **WHEN** the server accepts a 6-digit code but the connection drops before the answer arrives
- **THEN** the retry signs the person in instead of saying the code was already used

### Requirement: Answers kept for a retry stay private
A server that keeps a request's answer for a retry SHALL keep it in memory only, for 10 minutes at most, and give it
only to the same caller (the same sign-in or API key) sending the same request.

#### Scenario: Someone else's key
- **WHEN** another account sends a request with an Idempotency-Key someone else used
- **THEN** it gets its own answer, never the other person's
