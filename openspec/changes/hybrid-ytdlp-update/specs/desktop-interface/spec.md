## ADDED Requirements

### Requirement: Tool update notice
The system SHALL show a modal notice when update discovery finds tool updates, listing each tool with its installed and available versions and offering to update now or later.

#### Scenario: Updates available
- **WHEN** startup discovery finds updates and no download or maintenance is running
- **THEN** the notice is shown once in that session.

#### Scenario: Update now
- **WHEN** the user chooses to update now
- **THEN** only the packages listed for update are updated and the tools are checked again.

#### Scenario: Later
- **WHEN** the user chooses later or closes the notice
- **THEN** no tool changes, downloads remain available and the update action stays accessible.

#### Scenario: Download in progress
- **WHEN** discovery finishes while a download is running
- **THEN** the notice waits until the download ends.

#### Scenario: Update for an inactive copy
- **WHEN** winget offers an update for a yt-dlp copy that is not the active one
- **THEN** the notice states that this update will not change the yt-dlp in use.

#### Scenario: Nothing to announce
- **WHEN** tools are current, held or have an unknown update state, and no inactive yt-dlp copy has an update
- **THEN** no modal notice is shown.

### Requirement: Tool management view
The system SHALL show the state of each tool and provide the yt-dlp version, latest release and rollback actions from the interface.

#### Scenario: Active yt-dlp details
- **WHEN** the user opens the tool view
- **THEN** it shows the version, path and origin of the active yt-dlp, its channel if app-managed, any hold and any warning about other copies.

#### Scenario: No previous source
- **WHEN** there is no previous version or source to restore
- **THEN** the rollback action is unavailable.

#### Scenario: Work in progress
- **WHEN** a download or maintenance operation is running
- **THEN** actions that change tools are unavailable.

#### Scenario: Operation result
- **WHEN** a tool operation finishes, fails or is cancelled
- **THEN** the view shows the outcome and the yt-dlp that is active afterwards.
