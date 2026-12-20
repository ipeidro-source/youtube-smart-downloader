## ADDED Requirements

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

### Requirement: Return to winget
The system SHALL offer to return to the winget copy when an app-managed yt-dlp is active and the winget catalog version is equal or newer, using only information obtained from winget, provided that any update it needs is not prevented by a pin.

#### Scenario: Catalog reaches the managed version
- **WHEN** the catalog version is equal to or newer than the active managed version and no pin prevents a needed update
- **THEN** the return to winget is offered without querying GitHub.

#### Scenario: Catalog behind
- **WHEN** the catalog version is older than the active managed version
- **THEN** the return to winget is not offered in the update notice.

#### Scenario: Nightly and stable with different dates
- **WHEN** a managed nightly `YYYY.MM.DD.HHMMSS` is compared with a stable `YYYY.MM.DD` of another date
- **THEN** the version with the later date is the newer one.

#### Scenario: Nightly and stable with the same date
- **WHEN** a managed nightly and the catalog stable have the same date
- **THEN** the nightly is considered newer and the return is not offered.

#### Scenario: Versions not comparable
- **WHEN** either version is unknown or does not have a recognized format
- **THEN** the return is not offered and no version is reported as newer.

#### Scenario: Return accepted
- **WHEN** the user accepts and the installed winget copy is usable and not older than the managed one
- **THEN** the winget copy becomes active, even if another copy comes first in PATH, and the managed copy is kept for rollback.

#### Scenario: winget copy missing or older
- **WHEN** the user accepts and the winget copy is missing or older than the managed one
- **THEN** it is installed or updated through winget first, and the managed copy remains active if that fails.

#### Scenario: Required update pinned
- **WHEN** the winget copy would need an update but is pinned or the pins are unknown
- **THEN** the return is not offered.

#### Scenario: Advanced action with an older winget copy
- **WHEN** the user chooses "Use the winget copy" while the active managed copy is usable and the winget copy is older
- **THEN** the winget copy is updated through winget after confirmation and becomes active only if it is then not older than the managed one.

#### Scenario: Advanced action cannot proceed
- **WHEN** the user chooses "Use the winget copy" while the active managed copy is usable and the winget copy cannot reach its version, because of the catalog, a pin, a failed update or versions that are not comparable
- **THEN** the managed copy remains active and the reason is shown.

### Requirement: Managed yt-dlp age warning
The system SHALL warn when the version date of the active app-managed yt-dlp is more than 90 days old, calculated locally and without network queries.

#### Scenario: Old managed copy
- **WHEN** the date of the active managed version, stable or nightly, is more than 90 days old
- **THEN** the tool view warns that it may stop working and suggests trying the latest version, and downloads remain available.

#### Scenario: Recent managed copy
- **WHEN** the date is 90 days old or less, or is in the future
- **THEN** no age warning is shown.
