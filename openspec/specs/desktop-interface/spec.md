# desktop-interface

## Purpose

Provide a Windows desktop interface for configuring, starting and monitoring downloads and retaining local preferences.

## Requirements

### Requirement: Desktop workflow
The system SHALL allow source entry/import, track selection and ordering, preferred audio selection, destination, quality, container, missing-audio policy, impersonation and applicable range configuration through the desktop interface.

#### Scenario: Last audio
- **WHEN** the user attempts to remove the last requested audio
- **THEN** at least one audio remains selected.

#### Scenario: TXT range
- **WHEN** a TXT queue is imported
- **THEN** manual range controls are disabled and imported ranges retained.

#### Scenario: Active job
- **WHEN** a download is already running
- **THEN** a second download is not started through the same interface.

### Requirement: Local preferences
The system SHALL retain supported download preferences locally, normalize invalid values and preserve supported earlier settings; source URLs and temporal ranges are not persistent preferences.

#### Scenario: Fresh settings
- **WHEN** no settings exist
- **THEN** Spanish (Spain) default audio and English second, Spanish/English subtitles, MKV, best quality, skip, automatic impersonation, automatic subtitles off source subfolder enabled and the user's Downloads directory as destination are used.

#### Scenario: Invalid settings
- **WHEN** stored preferences are invalid or unreadable
- **THEN** usable normalized defaults are restored.

#### Scenario: Source change
- **WHEN** the input source changes
- **THEN** manual temporal range fields are reset.

#### Scenario: Preference persistence error
- **WHEN** local preferences cannot be saved
- **THEN** the interface logs and displays a warning without aborting the callback solely because of that save error.

### Requirement: User feedback
The system SHALL present validation errors, status, progress and session results and allow cancellation through the interface.

#### Scenario: Invalid input
- **WHEN** the user attempts to start with invalid source or preferences
- **THEN** the error is displayed and download does not start.

#### Scenario: Close during work
- **WHEN** the user closes the application while work is active
- **THEN** cancellation and worker shutdown are coordinated.
