# tool-management

## Purpose

Check the required external tools; download, verify, update and roll back managed copies from GitHub releases after confirmation; use the copies that the user already has; and expose available impersonation profiles.

## Requirements

### Requirement: Tool readiness
The system SHALL check availability and usable version responses for yt-dlp, FFmpeg, ffprobe and Deno before enabling downloads.

#### Scenario: Missing tool
- **WHEN** a required tool is absent or unusable
- **THEN** downloads are blocked and the application offers to download it from GitHub, if it can download it on this computer.

#### Scenario: Working tools
- **WHEN** all required local tools are usable
- **THEN** downloads can proceed even when update discovery is unavailable.

#### Scenario: Tool updated while running
- **WHEN** a managed tool is installed or updated while the application is running
- **THEN** the new copy is found and used without restarting the application.

### Requirement: Tool maintenance
The system SHALL require user confirmation for installation and updates and limit each operation to the tools named in the confirmation.

#### Scenario: Update unknown
- **WHEN** update discovery fails
- **THEN** the update state is unknown, not current.

#### Scenario: Confirmed maintenance
- **WHEN** the user confirms installation or update
- **THEN** only the named tools are operated on, in the app-managed folder, without elevation and without modifying PATH.

#### Scenario: Startup discovery and cache
- **WHEN** the application starts with working tools
- **THEN** update discovery can run automatically in the background, reuse valid cached information for six hours and leave working tools usable if discovery fails.

#### Scenario: Manual installation
- **WHEN** the active copy of a tool was installed outside the application
- **THEN** it remains usable, the application does not update it and its unknown update status is not reported as current.

#### Scenario: Not confirmed
- **WHEN** the user does not confirm
- **THEN** no tool is downloaded or changed.

### Requirement: Impersonation
The system SHALL offer Automatic and supported locally detected browser families and apply a selected forced family consistently during acquisition.

#### Scenario: Unavailable profile
- **WHEN** a saved forced family is unavailable
- **THEN** the request fails clearly instead of silently switching profile.

#### Scenario: Automatic
- **WHEN** Automatic is selected
- **THEN** network profile decisions remain with the acquisition tool.

#### Scenario: Forced family
- **WHEN** a browser family is selected
- **THEN** it is applied to metadata, media and subtitle requests.

#### Scenario: Listed families
- **WHEN** the installed yt-dlp reports the browsers that it can impersonate
- **THEN** only their families are offered, without using the network.

#### Scenario: List unavailable
- **WHEN** the families cannot be read
- **THEN** only Automatic is offered and downloads remain available.

#### Scenario: Limits
- **WHEN** a family or Automatic is used
- **THEN** no cookies, account or personal browser profile are used, and the IP address is not hidden.

### Requirement: Active tool resolution
The system SHALL resolve a single active copy of each tool, use it by absolute path for readiness, impersonation discovery, metadata, downloads, assembly and validation, and identify its path, version and origin as winget, app-managed or other PATH copy. FFmpeg and ffprobe SHALL share one source when it is app-managed.

#### Scenario: No source chosen
- **WHEN** the user has not chosen a source for a tool
- **THEN** the first copy of that tool in PATH is the active one.

#### Scenario: Managed source chosen
- **WHEN** the user has activated an app-managed tool and it is usable
- **THEN** it is used in preference to PATH without modifying PATH.

#### Scenario: winget source chosen
- **WHEN** the user has chosen the winget copy of yt-dlp and another yt-dlp comes first in PATH
- **THEN** the winget copy is the active executable.

#### Scenario: Chosen winget copy missing
- **WHEN** the user has chosen the winget copy of yt-dlp and it is absent or unusable
- **THEN** yt-dlp is handled as a missing tool instead of switching silently to another copy.

#### Scenario: Foreign copy
- **WHEN** the active executable was installed neither by winget nor by the application
- **THEN** it remains usable and its origin is reported as another PATH copy.

#### Scenario: Tools used by yt-dlp
- **WHEN** yt-dlp needs FFmpeg, ffprobe or Deno
- **THEN** it uses the active copies resolved by the application, even if PATH contains others or none.

### Requirement: Shadowed yt-dlp detection
While winget maintenance is enabled, the system SHALL detect distinct yt-dlp copies and warn when the active one is not the one that winget maintenance would update.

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
While winget maintenance is enabled, the system SHALL use the pins reported by winget as the only source of truth and exclude every pinned package from updates, regardless of who created the pin. It SHALL NOT create, change or remove pins.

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

### Requirement: App-managed tool installation
The system SHALL install yt-dlp and Deno from their official GitHub releases, and FFmpeg/ffprobe from the GitHub builds linked by ffmpeg.org on Windows and Linux and from the immutable GitHub releases of `jauderho/ffmpeg4apple` on macOS, only after user confirmation, and SHALL activate a tool only after the SHA-256 of the downloaded file matches the checksum published for the same release and its executables report a usable version.

#### Scenario: Confirmation
- **WHEN** the user requests an installation or the latest release of a tool
- **THEN** the tools, versions, source and approximate download size are shown, and they are downloaded only after confirmation.

#### Scenario: Nightly
- **WHEN** the user wants a nightly release of yt-dlp
- **THEN** it must be chosen explicitly instead of the default stable channel, with a warning about possible regressions.

#### Scenario: Verified installation
- **WHEN** the checksum matches and the executables report a usable version, which for yt-dlp and Deno must be the expected one
- **THEN** the tool is stored in the app-managed folder and becomes active, and the previously active source is kept for rollback.

#### Scenario: Verification failure
- **WHEN** the checksum is missing or does not match
- **THEN** the downloaded file is discarded without being unpacked or executed and the active tool does not change.

#### Scenario: Unexpected archive content
- **WHEN** a downloaded archive lacks an expected executable or contains a path outside its own folder
- **THEN** it is discarded and the active tool does not change.

#### Scenario: Interrupted installation
- **WHEN** the download or installation fails or is cancelled
- **THEN** the previously active tool remains active and usable.

#### Scenario: Already installed
- **WHEN** the requested release is already active
- **THEN** the user is informed and nothing is downloaded again.

#### Scenario: No automatic query
- **WHEN** the application starts or checks for updates automatically
- **THEN** GitHub can be queried only for release information, and no tool is downloaded.

#### Scenario: Other tools
- **WHEN** FFmpeg, ffprobe or Deno needs installation or an update
- **THEN** it follows the same confirmation and verification as yt-dlp, without a choice of channel.

### Requirement: Managed tool integrity
The system SHALL compare the SHA-256 of every file of the active app-managed tools with the one recorded at installation in every tool check, before running them, and block downloads when a file differs, is missing, was added or is unusable.

#### Scenario: Intact copy
- **WHEN** a tool check finds that every SHA-256 matches and the executables work
- **THEN** the managed tool is reported as usable.

#### Scenario: Manual self-update
- **WHEN** the managed yt-dlp was changed outside the application, for example with `yt-dlp -U`
- **THEN** it is considered altered even if it would work, it is not executed and downloads are blocked.

#### Scenario: Missing or unusable copy
- **WHEN** a managed executable is missing or cannot run
- **THEN** downloads are blocked and the available alternatives are offered without switching silently.

#### Scenario: Unreadable source record
- **WHEN** the record of the chosen tool sources exists but cannot be read
- **THEN** the tools are handled as damaged managed copies instead of falling back to PATH silently.

#### Scenario: Added library
- **WHEN** an executable or library that the application did not install appears in the folder of a managed tool
- **THEN** the tool is considered altered and is not executed.

### Requirement: Managed tool rollback
The system SHALL keep the source that was active before a managed installation or source change and restore it with a single user action, independently for each tool.

#### Scenario: Previous managed version
- **WHEN** the previous source is an app-managed version and the user requests rollback
- **THEN** its integrity is checked and it becomes active without a network connection.

#### Scenario: Previous installed copy
- **WHEN** the previous source is the winget or another PATH copy and the user requests rollback
- **THEN** that source is active again and the resulting version and origin are reported.

#### Scenario: Previous source unusable
- **WHEN** the previous source is missing or fails its check
- **THEN** the rollback is rejected with an explanation and the current source does not change.

#### Scenario: FFmpeg and ffprobe
- **WHEN** the user goes back to the previous FFmpeg
- **THEN** ffprobe goes back with it.

### Requirement: Managed yt-dlp age warning
The system SHALL warn when the version date of the active app-managed yt-dlp is more than 90 days old, calculated locally and without network queries.

#### Scenario: Old managed copy
- **WHEN** the date of the active managed version, stable or nightly, is more than 90 days old
- **THEN** the tool view warns that it may stop working and suggests trying the latest version, and downloads remain available.

#### Scenario: Recent managed copy
- **WHEN** the date is 90 days old or less, or is in the future
- **THEN** no age warning is shown.

### Requirement: Release discovery
The system SHALL look for newer GitHub releases of the active app-managed tools at startup, in the background, and reuse successful results for six hours.

#### Scenario: Newer release
- **WHEN** discovery finds an eligible release newer than the active managed version
- **THEN** the tool is reported with its installed and available versions, and nothing is downloaded.

#### Scenario: Nightly in use
- **WHEN** the active managed yt-dlp is a nightly release
- **THEN** newer releases are looked for in the nightly channel.

#### Scenario: Recent result
- **WHEN** the application starts less than six hours after a successful discovery and the managed tools have not changed
- **THEN** GitHub is not queried again.

#### Scenario: Discovery fails
- **WHEN** GitHub is unreachable, limits requests or returns unrecognized data
- **THEN** the update state is unknown, not current, and working tools remain usable.

#### Scenario: Existing copy in use
- **WHEN** the active copy of a tool was not downloaded by the application
- **THEN** GitHub is not queried for that tool, and its update state is reported as not managed by the application.

### Requirement: Release waiting period
The system SHALL offer in installation and updates only stable releases that have been public for at least three days, or nightly ones for a yt-dlp in the nightly channel, except when the user explicitly requests the latest release of a tool.

#### Scenario: Recent release
- **WHEN** the newest release of a tool has been public for less than three days
- **THEN** the newest one that has been public for at least three days is considered instead.

#### Scenario: Only recent releases are newer
- **WHEN** every release newer than the active version has been public for less than three days
- **THEN** no update is offered for that tool.

#### Scenario: Latest release requested
- **WHEN** the user requests the latest release of yt-dlp, Deno or FFmpeg and it has been public for less than three days
- **THEN** the confirmation states how long it has been public and warns about the risk, and the user can still install it.

### Requirement: FFmpeg stable versions
The system SHALL use only stable FFmpeg builds and SHALL offer an update only when the stable version number is higher than the active app-managed one.

#### Scenario: New stable version
- **WHEN** an eligible build has a higher stable version, for example 9.1.1 when 9.1 is active
- **THEN** the update is offered for FFmpeg and ffprobe together.

#### Scenario: New build of the same version
- **WHEN** a newer build exists with the same stable version number
- **THEN** no update is offered, and the user can still request it with "Try latest".

#### Scenario: Development builds
- **WHEN** upstream publishes development builds next to the stable ones
- **THEN** they are never offered or installed.

### Requirement: Switch to managed tools
The system SHALL keep using the working copies the user already has until the user accepts replacing them with app-managed ones.

#### Scenario: First start with existing copies
- **WHEN** the application starts with working winget or PATH copies and no source chosen
- **THEN** those copies are used and downloads are available.

#### Scenario: Switch accepted
- **WHEN** the user accepts the switch
- **THEN** each managed tool becomes active once it is verified, and the copy it replaces is kept as the previous source and is not modified or removed.

#### Scenario: One tool fails
- **WHEN** one tool cannot be installed during the switch
- **THEN** that tool keeps its existing copy, the tools already activated stay active and the failed tool is named.

### Requirement: Inactive winget maintenance
The system SHALL be distributed with winget maintenance disabled and SHALL NOT start winget while it is disabled.

#### Scenario: Startup and maintenance
- **WHEN** the application starts, looks for updates, or installs or updates tools
- **THEN** no winget process is started, whether or not winget is installed.

#### Scenario: Copy installed by winget
- **WHEN** a working tool was installed by winget
- **THEN** it can be used, its origin is reported as winget, and the user is told that the application does not update it.

### Requirement: Tools of each system
The system SHALL download, verify, update and restore the tools on Windows x64, Linux x64 and macOS arm64 with the same rules, using the files that each project publishes for that system.

#### Scenario: Linux and macOS
- **WHEN** a tool is installed, updated or restored on Linux x64 or macOS arm64
- **THEN** the confirmation, checksum, waiting period, size limits, first run, integrity checks and return to the previous copy are the same as on Windows.

#### Scenario: Permission to run
- **WHEN** a downloaded tool is stored on Linux or macOS
- **THEN** only the current user can change it, and its programs can be run without any action of the user.

#### Scenario: Unsafe archive
- **WHEN** an archive has one of the expected programs as a link or a special file, or two files with the same expected name
- **THEN** it is discarded and the active tool does not change.

#### Scenario: Secure connections of FFmpeg on macOS
- **WHEN** FFmpeg requests media over HTTPS on macOS, also when yt-dlp starts it
- **THEN** it verifies the server with the certificates of the system, and a server whose certificate is not valid is rejected.

#### Scenario: FFmpeg for macOS that can change
- **WHEN** a release of FFmpeg for macOS is not immutable
- **THEN** it is not offered or installed, also if its version is the highest one.

#### Scenario: Tool that does not work in this version of the system
- **WHEN** a downloaded tool does not pass its first run, for example FFmpeg in a macOS earlier than the one that it declares
- **THEN** it is deleted and not activated, the message says that it does not work on this computer, and a working copy in PATH can still be used.

#### Scenario: Windows copies of earlier versions
- **WHEN** the application is updated on Windows from version 0.5.0
- **THEN** the managed copies, the chosen source and the previous one are still valid, and nothing is downloaded again.

### Requirement: Computers without tool downloads
On a system or architecture for which the application has no tool files, the system SHALL use the working copies in PATH and explain why it cannot download them.

#### Scenario: Working copies
- **WHEN** the four tools in PATH work on such a computer, for example Linux on ARM
- **THEN** downloads are available, and neither the switch to managed tools nor their updates are offered.

#### Scenario: Missing tool
- **WHEN** a tool is missing or does not work on such a computer
- **THEN** downloads are blocked, and the message names the tool, says that the application cannot download it for this computer and asks the user to install it and restart.
