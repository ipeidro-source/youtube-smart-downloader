## ADDED Requirements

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

## MODIFIED Requirements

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
