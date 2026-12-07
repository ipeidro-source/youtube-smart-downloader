## ADDED Requirements

### Requirement: Ubuntu desktop support
The system SHALL provide the desktop workflow on native Ubuntu 24.04 LTS x86-64, including a distributable application launchable by an unprivileged user, file and directory selection, keyboard navigation and interaction with the desktop session.

#### Scenario: Fresh desktop launch
- **WHEN** a user extracts the Ubuntu distribution and starts it in a supported desktop session with the documented runtime prerequisites
- **THEN** the interface opens, presents tool readiness and provides access to local license notices even if external download tools are absent.

#### Scenario: Ubuntu preference and cache isolation
- **WHEN** the application runs on Ubuntu with valid absolute XDG configuration and cache locations
- **THEN** persistent preferences use the configuration location and disposable tool-update state uses the cache location, with documented home-directory defaults when those locations are unset or invalid.

#### Scenario: Ubuntu download directory
- **WHEN** the application starts on Ubuntu without a saved destination
- **THEN** it uses the configured XDG Downloads location when available or the documented home Downloads fallback.

#### Scenario: Legacy Ubuntu preferences
- **WHEN** the new Ubuntu preference file is absent and valid legacy Linux preferences exist under the home configuration directory
- **THEN** supported values are preserved without overwriting an existing new-format preference file.
