## ADDED Requirements

### Requirement: Narrator tracks setting
The system SHALL let the user turn "Ignore narrator tracks" on or off in the advanced settings. It is on by default, applies to the videos and to "Audio only", and SHALL be saved, cancelled and restored to its default like the other values of that window.

#### Scenario: Turned off
- **WHEN** the user turns it off and saves
- **THEN** the choice is stored, and the next download accepts narrator tracks.

#### Scenario: Missing or invalid value
- **WHEN** the stored preferences do not include a valid value for this choice, for example because they are from an earlier version
- **THEN** it is on, and the other preferences are kept.

#### Scenario: Subtitles only
- **WHEN** only the subtitles are requested
- **THEN** the choice has no effect.
