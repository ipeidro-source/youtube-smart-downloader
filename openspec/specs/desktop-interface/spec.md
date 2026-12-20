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

### Requirement: Tool update notice
The system SHALL show a modal notice when update discovery finds tool updates that are not pinned, listing installed and available versions and allowing the user to act now or later.

#### Scenario: Updates available
- **WHEN** startup discovery finds updates and no download or maintenance is running
- **THEN** the notice is shown once in that session.

#### Scenario: Update now
- **WHEN** the user chooses to update now
- **THEN** only the listed packages that are still not pinned are updated, the chosen source of yt-dlp does not change and the tools are checked again.

#### Scenario: Later
- **WHEN** the user chooses later or closes the notice
- **THEN** no tool changes, downloads remain available and the notice is not shown again until the next start.

#### Scenario: Previous update error
- **WHEN** the notice is shown and the last update of a tool failed
- **THEN** it includes that error, until that tool is updated or a later check finds it up to date.

#### Scenario: Download in progress
- **WHEN** discovery finishes while a download is running
- **THEN** the notice waits until the download ends.

#### Scenario: Update for a shadowed copy
- **WHEN** winget offers an update for a yt-dlp copy that is shadowed by a foreign one
- **THEN** the notice states that this update will not change the yt-dlp in use.

#### Scenario: Nothing to announce
- **WHEN** every available update is pinned or there are none
- **THEN** no modal notice is shown, even if a previous update failed.

### Requirement: Damaged managed copy dialog
The system SHALL explain that the app-managed yt-dlp is altered, missing or unusable and let the user choose another source before downloads are enabled again.

#### Scenario: winget copy available
- **WHEN** the managed copy is damaged and a usable winget copy exists
- **THEN** "Use the winget copy (version X)" is preselected with its real version and activates that copy with one click.

#### Scenario: winget copy unavailable
- **WHEN** the managed copy is damaged and there is no usable winget copy
- **THEN** the remaining alternatives are offered and none is preselected.

#### Scenario: Dialog closed
- **WHEN** the user closes the dialog without choosing
- **THEN** no source changes, downloads remain blocked and the alternatives are still accessible.

### Requirement: Tool view
The system SHALL provide a tool view that shows by default only the notices and the actions to try the latest yt-dlp and go back, and places technical details and options in an advanced section.

#### Scenario: Default view
- **WHEN** the user opens the tool view
- **THEN** it shows any notices in non-technical language and the "Try latest" and "Go back" actions, without paths, channels or pins.

#### Scenario: Advanced section
- **WHEN** the user opens the advanced section
- **THEN** it shows the version, origin and path of the active yt-dlp and of other copies, the stable or nightly channel and the pins reported by winget.

#### Scenario: No previous source
- **WHEN** there is no previous source to restore
- **THEN** "Go back" is unavailable.

#### Scenario: Work in progress
- **WHEN** a download or maintenance operation is running
- **THEN** actions that change tools are unavailable.

#### Scenario: Operation result
- **WHEN** a tool operation finishes, fails or is cancelled
- **THEN** the view shows the outcome and the yt-dlp version in use afterwards.
