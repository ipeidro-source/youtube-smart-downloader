## ADDED Requirements

### Requirement: Tool update notice
The system SHALL show a modal notice when update discovery finds tool updates that are not pinned or a possible return to winget, listing installed and available versions and allowing the user to act now or later.

#### Scenario: Updates available
- **WHEN** startup discovery finds updates and no download or maintenance is running
- **THEN** the notice is shown once in that session.

#### Scenario: Update now
- **WHEN** the user chooses to update now
- **THEN** only the listed packages that are still not pinned are updated, the chosen source of yt-dlp does not change and the tools are checked again.

#### Scenario: Later
- **WHEN** the user chooses later or closes the notice
- **THEN** no tool changes, downloads remain available and the notice is not shown again until the next start.

#### Scenario: Return to winget
- **WHEN** the return to winget applies
- **THEN** the notice offers it as a separate action and explains in non-technical language that the application will stop using its own copy and go back to the one winget maintains, and that otherwise it stays on the current version without notices of newer versions until it fails.

#### Scenario: Previous update error
- **WHEN** the notice is shown and the last update of a tool failed
- **THEN** it includes that error, until an update of that tool succeeds.

#### Scenario: Download in progress
- **WHEN** discovery finishes while a download is running
- **THEN** the notice waits until the download ends.

#### Scenario: Update for a shadowed copy
- **WHEN** winget offers an update for a yt-dlp copy that is shadowed by a foreign one
- **THEN** the notice states that this update will not change the yt-dlp in use.

#### Scenario: Nothing to announce
- **WHEN** every available update is pinned or there are none, and the return to winget does not apply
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
- **THEN** it shows the version, origin and path of the active yt-dlp and of other copies, the stable or nightly channel, the pins reported by winget and the action to use the winget copy.

#### Scenario: No previous source
- **WHEN** there is no previous source to restore
- **THEN** "Go back" is unavailable.

#### Scenario: Work in progress
- **WHEN** a download or maintenance operation is running
- **THEN** actions that change tools are unavailable.

#### Scenario: Operation result
- **WHEN** a tool operation finishes, fails or is cancelled
- **THEN** the view shows the outcome and the yt-dlp version in use afterwards.
