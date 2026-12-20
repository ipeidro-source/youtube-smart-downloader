# tool-management

## Purpose

Check required external tools, offer confirmed scoped maintenance, manage an optional verified yt-dlp downloaded from its official releases, and expose available impersonation profiles.

## Requirements

### Requirement: Tool readiness
The system SHALL check availability and usable version responses for yt-dlp, FFmpeg, ffprobe and Deno before enabling downloads.

#### Scenario: Missing tool
- **WHEN** a required tool is absent or unusable
- **THEN** downloads are blocked and installation guidance is offered.

#### Scenario: Working tools
- **WHEN** all required local tools are usable
- **THEN** downloads can proceed even when update discovery is unavailable.

### Requirement: Tool maintenance
The system SHALL require user confirmation for installation and updates and limit winget operations to the relevant packages.

#### Scenario: Update unknown
- **WHEN** update discovery fails or cannot identify the installed executable
- **THEN** the update state is unknown, not current.

#### Scenario: Confirmed maintenance
- **WHEN** the user confirms installation or update
- **THEN** only the relevant packages are operated on.

#### Scenario: Startup discovery and cache
- **WHEN** the application starts with working tools
- **THEN** update discovery can run automatically in the background, reuse valid cached information for six hours and leave working tools usable if discovery fails.

#### Scenario: Manual installation
- **WHEN** winget is unavailable or the installed executable cannot be associated with its package
- **THEN** working tools remain usable and unknown update status is not reported as current.

### Requirement: Impersonation
The system SHALL offer Automatic and supported locally detected browser families and apply a selected forced family consistently during acquisition.

#### Scenario: Unavailable profile
- **WHEN** a saved forced family is unavailable
- **THEN** the request fails clearly instead of silently switching profile.

#### Scenario: Automatic
- **WHEN** Automatic is selected
- **THEN** network profile decisions remain with the acquisition tool.

### Requirement: Active yt-dlp resolution
The system SHALL resolve a single active yt-dlp executable, use it for readiness, impersonation discovery, metadata and downloads, and identify its path, version and origin as winget, app-managed or other PATH copy.

#### Scenario: No source chosen
- **WHEN** the user has not chosen a yt-dlp source
- **THEN** the first yt-dlp in PATH is the active executable.

#### Scenario: Managed source chosen
- **WHEN** the user has activated an app-managed yt-dlp and it is usable
- **THEN** it is used in preference to PATH without modifying PATH.

#### Scenario: winget source chosen
- **WHEN** the user has chosen the winget copy and another yt-dlp comes first in PATH
- **THEN** the winget copy is the active executable.

#### Scenario: Chosen winget copy missing
- **WHEN** the user has chosen the winget copy and it is absent or unusable
- **THEN** yt-dlp is handled as a missing tool instead of switching silently to another copy.

#### Scenario: Foreign copy
- **WHEN** the active executable was installed neither by winget nor by the application
- **THEN** it remains usable and its origin is reported as another PATH copy.

### Requirement: Shadowed yt-dlp detection
The system SHALL detect distinct yt-dlp copies and warn when the active one is not the one that winget maintenance would update.

#### Scenario: Foreign copy ahead of winget
- **WHEN** a foreign yt-dlp is active because it precedes the winget copy in PATH
- **THEN** the warning states that winget maintenance will not change the yt-dlp in use, and both copies can be identified.

#### Scenario: Managed copy active
- **WHEN** an app-managed yt-dlp is active and a winget copy also exists
- **THEN** the interface states that winget maintenance affects only the inactive copy.

#### Scenario: Same file reached twice
- **WHEN** several PATH entries resolve to the same executable
- **THEN** they count as one copy and no warning is shown.

### Requirement: Pinned package exclusion
The system SHALL use the pins reported by winget as the only source of truth and exclude every pinned package from updates, regardless of who created the pin. It SHALL NOT create, change or remove pins.

#### Scenario: User pin
- **WHEN** the user has pinned a package with winget outside the application and an update exists
- **THEN** the package is not offered or updated by "Update now", its pin does not change and the remaining packages can be updated.

#### Scenario: Pin added after the notice
- **WHEN** a listed package is pinned after the notice is shown and before the update runs
- **THEN** that package is not updated and the user is informed.

#### Scenario: Unexpected pin list format
- **WHEN** the winget pin list contains the exact package id as a whole word, whatever its columns or language
- **THEN** the package counts as pinned.

#### Scenario: Similar package id
- **WHEN** the pin list contains only a longer id that includes the package id
- **THEN** the package does not count as pinned.

#### Scenario: Pins unknown
- **WHEN** the pins cannot be read from winget
- **THEN** no package is updated, the reason is reported and working tools remain usable.

### Requirement: App-managed latest yt-dlp
The system SHALL install the latest official stable or nightly yt-dlp release from GitHub only on explicit user request, and SHALL activate it only after its SHA-256 matches the checksum published for the same release and it reports the expected version.

#### Scenario: Confirmation
- **WHEN** the user requests the latest yt-dlp
- **THEN** the channel, version and source are shown, and the executable is downloaded only after confirmation.

#### Scenario: Nightly
- **WHEN** the user wants a nightly release
- **THEN** it must be chosen explicitly instead of the default stable channel, with a warning about possible regressions.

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

### Requirement: Managed yt-dlp integrity
The system SHALL compare the SHA-256 of the active app-managed yt-dlp with the one recorded at installation in every tool check, before running it, and block downloads when they differ or the file is missing or unusable.

#### Scenario: Intact copy
- **WHEN** a tool check finds that the SHA-256 matches and the executable works
- **THEN** the managed yt-dlp is reported as usable.

#### Scenario: Manual self-update
- **WHEN** the managed executable was changed outside the application, for example with `yt-dlp -U`
- **THEN** it is considered altered even if it would work, it is not executed and downloads are blocked.

#### Scenario: Missing or unusable copy
- **WHEN** the managed executable is missing or cannot run
- **THEN** downloads are blocked and the available alternatives are offered without switching silently.

#### Scenario: Unreadable source record
- **WHEN** the record of the chosen yt-dlp source exists but cannot be read
- **THEN** it is handled as a damaged managed copy instead of falling back to PATH silently.

### Requirement: Managed yt-dlp rollback
The system SHALL keep the source that was active before a managed installation or source change and restore it with a single user action.

#### Scenario: Previous managed version
- **WHEN** the previous source is an app-managed version and the user requests rollback
- **THEN** its integrity is checked and it becomes active without a network connection.

#### Scenario: Previous installed copy
- **WHEN** the previous source is the winget or another PATH copy and the user requests rollback
- **THEN** that source is active again and the resulting version and origin are reported.

#### Scenario: Previous source unusable
- **WHEN** the previous source is missing or fails its check
- **THEN** the rollback is rejected with an explanation and the current source does not change.

### Requirement: Managed yt-dlp age warning
The system SHALL warn when the version date of the active app-managed yt-dlp is more than 90 days old, calculated locally and without network queries.

#### Scenario: Old managed copy
- **WHEN** the date of the active managed version, stable or nightly, is more than 90 days old
- **THEN** the tool view warns that it may stop working and suggests trying the latest version, and downloads remain available.

#### Scenario: Recent managed copy
- **WHEN** the date is 90 days old or less, or is in the future
- **THEN** no age warning is shown.
