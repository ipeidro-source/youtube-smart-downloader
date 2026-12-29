## ADDED Requirements

### Requirement: Startup check setting
The system SHALL let the user turn the check for new versions of the application at startup on or off in the advanced settings. It is on by default and SHALL be saved, cancelled and restored to its default like the other values of that window.

#### Scenario: Turned off
- **WHEN** the user turns off "Look for new versions at startup" and saves
- **THEN** the choice is stored and used from the next start, and "Check for updates" in the About window is still available.

#### Scenario: Missing or invalid value
- **WHEN** the stored preferences do not include a valid value for this choice
- **THEN** it is on, and the other preferences are kept.
