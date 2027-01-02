# application-packages Specification

## Purpose
Define the files that each release publishes for Windows, Linux and macOS, what they contain and how the packaged application works with the programs of the system.

## Requirements

### Requirement: Packages of each release
Each release SHALL include the application for Windows x64, Linux x64 and macOS arm64, built from the same commit, with a `SHA256SUMS.txt` that covers every other file.

#### Scenario: Windows
- **WHEN** a version is published
- **THEN** it includes `YouTubeSmartDownloader.exe` and `YouTubeSmartDownloader-X.Y.Z-Windows-x64.zip`, with the same names and structure as in version 0.5.0.

#### Scenario: Linux
- **WHEN** a version is published
- **THEN** it includes `YouTubeSmartDownloader-X.Y.Z-Linux-x64.tar.gz`, with a folder `YouTubeSmartDownloader` that contains the executable `YouTubeSmartDownloader` and the documents.

#### Scenario: macOS
- **WHEN** a version is published
- **THEN** it includes `YouTubeSmartDownloader-X.Y.Z-macOS-arm64-preview.zip`, with a folder `YouTubeSmartDownloader` that contains `YouTubeSmartDownloader.app` and the documents.

#### Scenario: One package fails
- **WHEN** one of the packages cannot be built or does not pass its checks
- **THEN** nothing is published.

### Requirement: Use of the packages
The system SHALL run from its extracted package without an installer, administrator permission or a Python installation.

#### Scenario: Extracted on Linux
- **WHEN** the user extracts the package on Ubuntu 24.04 x64 with a desktop and opens the executable
- **THEN** the application starts without changing permissions first.

#### Scenario: Extracted on macOS
- **WHEN** the package is extracted on macOS arm64
- **THEN** its ad hoc signature is valid and the application starts once the user has authorized it in the system.

### Requirement: macOS preview
The project SHALL identify the macOS package as a preview without an Apple signature, without marking the whole release as a pre-release.

#### Scenario: Release page
- **WHEN** the user reads the release
- **THEN** it says that the macOS package is a preview, that macOS can block it and that it has not been tested by hand.

#### Scenario: Other systems
- **WHEN** a release includes the macOS preview
- **THEN** it is still a stable release for Windows and Linux.

### Requirement: Documents of each package
Each package SHALL include the license, the privacy policy, the uninstallation instructions and the notices of the components that it really contains.

#### Scenario: Different components
- **WHEN** a component is only in the package of one system
- **THEN** only the generated notices of that package include it.

#### Scenario: Missing license
- **WHEN** the license text of an included component is not found
- **THEN** the package is not built.

### Requirement: Programs outside the package
The packaged application SHALL start external programs with the library environment of the user, not with its own one.

#### Scenario: External tool or browser
- **WHEN** the packaged application starts yt-dlp, FFmpeg, ffprobe, Deno or the browser
- **THEN** that program does not load the libraries of the application.

#### Scenario: Environment of the user
- **WHEN** the user had defined a library path before opening the application on Linux
- **THEN** the external programs receive that one.
