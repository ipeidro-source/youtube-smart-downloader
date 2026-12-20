## ADDED Requirements

### Requirement: Active yt-dlp resolution
The system SHALL resolve a single active yt-dlp executable, use it for readiness, impersonation discovery, metadata and downloads, and identify its path, version and origin as winget, app-managed or other PATH copy.

#### Scenario: No managed executable activated
- **WHEN** the user has not activated an app-managed yt-dlp
- **THEN** the first yt-dlp in PATH is the active executable.

#### Scenario: Managed executable activated
- **WHEN** the user has activated an app-managed yt-dlp and it is usable
- **THEN** it is used in preference to PATH without modifying PATH.

#### Scenario: Managed executable unusable
- **WHEN** the active app-managed yt-dlp is missing, altered or unusable
- **THEN** downloads are blocked and the user is offered the available alternatives instead of being switched silently.

#### Scenario: Foreign copy
- **WHEN** the active executable was installed neither by winget nor by the application
- **THEN** it remains usable and its origin is reported as another PATH copy.

### Requirement: Shadowed yt-dlp detection
The system SHALL detect distinct yt-dlp copies and warn when the active one is not the one that winget maintenance would update.

#### Scenario: Foreign copy ahead of winget
- **WHEN** a foreign yt-dlp precedes the winget copy in PATH
- **THEN** the warning identifies both copies and states that winget maintenance will not change the active executable.

#### Scenario: Managed copy active
- **WHEN** an app-managed yt-dlp is active and a winget copy also exists
- **THEN** the interface states that winget maintenance affects only the inactive copy.

#### Scenario: Same file reached twice
- **WHEN** several PATH entries resolve to the same executable
- **THEN** they count as one copy and no warning is shown.

### Requirement: yt-dlp version selection through winget
The system SHALL allow the user to install a yt-dlp version offered by the winget catalog, hold it against updates and restore the previously installed version, with confirmation and without affecting other packages.

#### Scenario: Catalog version selected
- **WHEN** the user selects a catalog version and confirms
- **THEN** that version of yt-dlp is requested from winget, and the tools are checked again to report the resulting version.

#### Scenario: Version held
- **WHEN** the user holds the installed version
- **THEN** the update notice and the general update action leave yt-dlp unchanged until the user releases the hold or selects another version.

#### Scenario: Existing user pin
- **WHEN** yt-dlp has a winget pin that the application did not create
- **THEN** the pin is reported and is neither replaced nor removed.

#### Scenario: Previous version restored
- **WHEN** the user requests rollback and the previously installed version is in the catalog
- **THEN** that version is installed again through winget.

#### Scenario: Previous version unavailable
- **WHEN** the previously installed version is no longer in the catalog
- **THEN** the user is informed and the installation is not changed.

#### Scenario: Version list unavailable
- **WHEN** winget is unavailable, its output is not recognized or yt-dlp is not installed through winget
- **THEN** version selection is unavailable with an explanation and the active yt-dlp remains usable.

#### Scenario: Failed version change
- **WHEN** winget fails or is cancelled during a version change
- **THEN** the tools are checked again and the actual state is reported, without claiming that the change succeeded.

### Requirement: App-managed latest yt-dlp
The system SHALL install the latest official stable or nightly yt-dlp release from GitHub only on explicit user request, and SHALL activate it only after its SHA-256 matches the checksum published for the same release and it reports the expected version.

#### Scenario: Confirmation
- **WHEN** the user requests the latest yt-dlp
- **THEN** the channel, version, source and destination are shown, and the executable is downloaded only after confirmation.

#### Scenario: Nightly
- **WHEN** the channel choice is presented
- **THEN** stable is the default and nightly requires an explicit choice with a warning about possible regressions.

#### Scenario: Verified installation
- **WHEN** the checksum matches and the executable reports the expected version
- **THEN** it is stored in the app-managed folder and becomes active, and the previously active source is kept for rollback.

#### Scenario: Verification failure
- **WHEN** the checksum is missing or does not match
- **THEN** the downloaded file is discarded without being executed and the active yt-dlp does not change.

#### Scenario: Interrupted installation
- **WHEN** the download or installation fails or is cancelled
- **THEN** the previously active yt-dlp remains active and usable.

#### Scenario: Already installed
- **WHEN** the latest release of the chosen channel is already active
- **THEN** the user is informed and nothing is downloaded again.

#### Scenario: No automatic query
- **WHEN** the application starts or checks for updates automatically
- **THEN** GitHub is not queried.

#### Scenario: Other tools
- **WHEN** FFmpeg, ffprobe or Deno needs installation or an update
- **THEN** only winget maintenance is offered.

### Requirement: Managed yt-dlp rollback
The system SHALL keep the source that was active before a managed installation or switch and restore it with a single user action.

#### Scenario: Previous managed version
- **WHEN** the previous source is an app-managed version and the user requests rollback
- **THEN** its integrity is checked and it becomes active without a network connection.

#### Scenario: Return to PATH
- **WHEN** the previous source is the winget or another PATH copy and the user requests rollback
- **THEN** yt-dlp is resolved from PATH again and the resulting version and origin are shown.

#### Scenario: Previous source unusable
- **WHEN** the previous source is missing or fails its check
- **THEN** the rollback is rejected with an explanation and the current source does not change.
