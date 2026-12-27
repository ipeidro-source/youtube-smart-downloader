## ADDED Requirements

### Requirement: Advanced settings
The system SHALL provide a window, opened from the main one, to configure the missing-audio policy, impersonation, the wait before trying again (10 to 3600 seconds) and the pause between videos (0 to 600 seconds).

#### Scenario: Open
- **WHEN** the user selects "Advanced settings..."
- **THEN** the window shows the current values and the range of each wait; if it is already open, it is brought to the front.

#### Scenario: Save
- **WHEN** the user saves valid values
- **THEN** they are stored, the window closes and the next download uses them.

#### Scenario: Invalid wait
- **WHEN** the user tries to save a wait that is empty, is not a whole number or is out of range
- **THEN** the window stays open, says which field is wrong and its range, and no value is stored.

#### Scenario: Cancel
- **WHEN** the user cancels or closes the window
- **THEN** the previous values are kept.

#### Scenario: Restore defaults
- **WHEN** the user restores the defaults
- **THEN** the fields of this window show their default values, which are stored only if the user saves them.

#### Scenario: Changed values
- **WHEN** any stored value of this window is not its default
- **THEN** the main window shows "Custom values" next to the button; with all the defaults, it shows nothing.

#### Scenario: Active download
- **WHEN** the user saves changes while a download is running
- **THEN** that download keeps the values that it started with.

#### Scenario: Late profiles
- **WHEN** the available impersonation profiles are discovered while the window is open
- **THEN** they are added to the list without losing the changes of the user.

## MODIFIED Requirements

### Requirement: Desktop workflow
The system SHALL allow source entry/import, track selection and ordering, preferred audio selection, destination, quality, container, missing-audio policy, impersonation and applicable range configuration through the desktop interface. The missing-audio policy and impersonation are in the advanced settings.

#### Scenario: Last audio
- **WHEN** the user attempts to remove the last requested audio
- **THEN** at least one audio remains selected.

#### Scenario: TXT range
- **WHEN** a TXT queue is imported
- **THEN** manual range controls are disabled and imported ranges retained.

#### Scenario: Active job
- **WHEN** a download is already running
- **THEN** a second download is not started through the same interface.

#### Scenario: Language search
- **WHEN** the user types part of a name or a code in the language list
- **THEN** only the matching languages are shown.

#### Scenario: Repeated language
- **WHEN** the user adds a language already in the list
- **THEN** it is selected in the list and not added twice.

#### Scenario: Removed default
- **WHEN** the user removes the default audio language
- **THEN** the first remaining language becomes the default.

#### Scenario: Range controls
- **WHEN** the source is not an individual video or an ambiguous link
- **THEN** the start and end controls are disabled.

#### Scenario: Ambiguous link with range
- **WHEN** the user chooses the playlist of an ambiguous link with a range
- **THEN** the download does not start until the range is cleared.

#### Scenario: Source replaced after import
- **WHEN** the user edits the source after importing a TXT file
- **THEN** the imported queue is discarded.

### Requirement: Local preferences
The system SHALL retain supported download preferences locally, normalize invalid values and preserve supported earlier settings; source URLs and temporal ranges are not persistent preferences.

#### Scenario: Fresh settings
- **WHEN** no settings exist
- **THEN** Spanish (Spain) default audio and English second, Spanish/English subtitles, MKV, best quality, skip, automatic impersonation, automatic subtitles off, source subfolder enabled, a wait of 60 seconds before trying again, a pause of 10 seconds between videos and the user's Downloads directory as destination are used.

#### Scenario: Invalid settings
- **WHEN** stored preferences are invalid or unreadable
- **THEN** usable normalized defaults are restored.

#### Scenario: Source change
- **WHEN** the input source changes
- **THEN** manual temporal range fields are reset.

#### Scenario: Preference persistence error
- **WHEN** local preferences cannot be saved
- **THEN** the interface logs and displays a warning without aborting the callback solely because of that save error.

#### Scenario: When they are saved
- **WHEN** the user starts a download, saves the advanced settings or closes the application
- **THEN** the current preferences are saved.

#### Scenario: Settings of an earlier version
- **WHEN** the stored preferences do not include the waits
- **THEN** their defaults are used and the other preferences are kept.

#### Scenario: Wait out of range
- **WHEN** a stored wait is not a whole number within its range
- **THEN** its default is used and the other preferences are kept.

### Requirement: User feedback
The system SHALL present validation errors, status, progress and session results and allow cancellation through the interface.

#### Scenario: Invalid input
- **WHEN** the user attempts to start with invalid source or preferences
- **THEN** the error is displayed and download does not start.

#### Scenario: Close during work
- **WHEN** the user closes the application while work is active
- **THEN** cancellation and worker shutdown are coordinated.

#### Scenario: Session summary
- **WHEN** a session finishes
- **THEN** a dialog shows how many videos were downloaded, already archived, skipped and failed, and where the report is.

#### Scenario: Close declined
- **WHEN** work is active and the user does not confirm closing
- **THEN** the work continues.

#### Scenario: Incomplete results
- **WHEN** some videos were published without a selected subtitle, or some entries were not processed
- **THEN** the summary shows how many, and the reason for the entries not processed.
