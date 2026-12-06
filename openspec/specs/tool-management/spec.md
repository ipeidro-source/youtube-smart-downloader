# tool-management

## Purpose

Check required external tools, offer confirmed scoped maintenance, and expose available impersonation profiles.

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
