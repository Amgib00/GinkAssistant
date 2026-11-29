## ADDED Requirements

### Requirement: Quiet hours and notification choices
Notifications SHALL follow Settings: a banner when a longer answer finishes while Gink isn't in front, scheduled task results only when wanted, an optional sound, and quiet hours that hold banners and sounds back except for reminders, alarms and timers.

#### Scenario: An answer finishes in the background
- **WHEN** an answer that took ten seconds finishes while another app is in front and "When an answer is ready" is on
- **THEN** Gink shows a notification that the answer is ready
