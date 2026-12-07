## MODIFIED Requirements

### Requirement: Tool readiness
The system SHALL check availability and usable version responses for yt-dlp, FFmpeg, ffprobe and Deno before enabling downloads. On supported Ubuntu, it SHALL verify compatibility with the supported download workflow and use the same resolved executables for readiness, impersonation discovery, acquisition, assembly and validation, including tools started by yt-dlp.

#### Scenario: Missing tool
- **WHEN** a required tool is absent or unusable
- **THEN** downloads are blocked and installation guidance is offered.

#### Scenario: Working tools
- **WHEN** all required local tools are usable
- **THEN** downloads can proceed even when update discovery is unavailable.

#### Scenario: Incompatible Ubuntu tool
- **WHEN** an Ubuntu candidate is present but its version or required capabilities are incompatible
- **THEN** the interface identifies the affected tool and reason and keeps downloads blocked until a usable candidate is selected.

#### Scenario: Verified Ubuntu tool outside PATH
- **WHEN** a compatible app-managed Ubuntu tool is selected outside the system PATH
- **THEN** the application uses the verified executable for the workflow without requiring a system PATH change.

### Requirement: Tool maintenance
The system SHALL require user confirmation for installation and updates and limit Windows winget operations to the relevant packages. On supported Ubuntu it SHALL describe the affected tools, source, installation scope and any privilege requirement before maintenance. App-managed Ubuntu tools SHALL be verified before activation and shall be maintained separately from shared system installations.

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
- **WHEN** the appropriate maintenance provider is unavailable or the installed executable cannot be associated with its package or managed installation
- **THEN** working tools remain usable and unknown update status is not reported as current.

#### Scenario: Declined Ubuntu maintenance
- **WHEN** a user declines an Ubuntu tool installation or update
- **THEN** no maintenance action is run and the interface remains available with a recheck action and manual guidance.

#### Scenario: Interrupted or unverified Ubuntu installation
- **WHEN** an app-managed tool installation is interrupted or authenticity, integrity or compatibility verification fails
- **THEN** the staged candidate is not activated and any previous working managed version remains usable.

#### Scenario: Ubuntu maintenance completes
- **WHEN** an Ubuntu installation or update completes
- **THEN** the affected tools are rechecked and downloads are enabled only when all required tools are usable.

#### Scenario: Shared package requires privileges
- **WHEN** Ubuntu maintenance requires administrative privileges
- **THEN** the user must explicitly authorize the scoped operation and authenticate through the operating system before it can modify system packages.
