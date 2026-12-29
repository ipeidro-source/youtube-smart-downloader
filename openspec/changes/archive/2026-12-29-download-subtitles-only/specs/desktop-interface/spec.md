## ADDED Requirements

### Requirement: What to download
The system SHALL let the user choose in the main window what to download: the video or only another content that the application offers. The choice applies to every kind of source and to the next download.

#### Scenario: Subtitles only
- **WHEN** the user opens the options of "What to download"
- **THEN** "Video" and "Subtitles only" are available.

#### Scenario: Startup
- **WHEN** the application starts
- **THEN** "Video" is selected, whatever was used the last time.

#### Scenario: Controls that do not apply
- **WHEN** the user selects "Subtitles only"
- **THEN** the controls of audio languages, maximum quality and format are disabled and still show their values.

#### Scenario: Back to video
- **WHEN** the user selects "Video" again
- **THEN** every control is enabled as before, with the values that it had.

#### Scenario: Values kept
- **WHEN** the preferences are saved while some controls are disabled
- **THEN** the values of those controls are saved without changes.

#### Scenario: Source and range
- **WHEN** the user changes what to download
- **THEN** the source, the imported list and the range do not change.

#### Scenario: Active download
- **WHEN** the user changes what to download while a download is running
- **THEN** that download continues with the choice that it started with.
