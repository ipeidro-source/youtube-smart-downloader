# Technical Architecture

## Scope and stack

Local Windows desktop acquisition application, with no backend, accounts, application database or telemetry. Media assembly/conversion is limited to producing the requested download; general-purpose media editing belongs to other tools such as MediaTrack Forge. Python 3.11+, CustomTkinter/Tkinter, uv, yt-dlp, FFmpeg/ffprobe, Deno, pytest, Ruff, mypy, PyInstaller and GitHub Actions. Linux is a secondary shared-logic testing environment, not a supported desktop distribution.

## Modules

| Module | Responsibility |
|---|---|
| app.py | GUI and worker/event coordination |
| language_picker.py | Searchable language controls |
| languages.py | Language names and container tags |
| inputs.py | Source classification and TXT validation |
| requests.py | Download requests and temporal ranges |
| core.py | Preferences, format and track planning |
| engine.py | Metadata, acquisition, assembly and validation |
| subtitles.py | Cue clipping and timestamp adjustment |
| processes.py | External process execution and cancellation |
| storage.py | Atomic local persistence and output publication |
| settings.py | Preference normalization and migration |
| tool_source.py | Chosen source of each tool, state files, integrity and retention of managed copies |
| tool_releases.py | yt-dlp, Deno and FFmpeg releases on GitHub: discovery, waiting period, cache, files and checksums |
| managed_tools.py | Verification, extraction, activation, rollback and alternatives to damaged copies |
| dialogs.py | Native dialogs that report whether one is open |
| tools.py | Active tool resolution, tool probing and impersonation |
| tool_updates.py | Updates of the managed copies, pending updates and last update error |
| winget.py | winget maintenance and pins, disabled by the `WINGET_MAINTENANCE` constant |
| tools_view.py | Update notice, tool window and damaged copy dialog |
| about.py / release_metadata.py | Identity, notices and build metadata |

All modules reside under `src/youtube_smart_downloader/`. Pure planning is independent of GUI/network operations.

## Execution

Validate inputs/preferences, resolve source queue, inspect metadata, determine ranges and archive eligibility, plan independent video/audio and available subtitles, acquire selected media, assemble, validate staged result, publish without overwriting, record archive and report. Recoverable work can remain after failures. Individual failures are distinguished from session failures. GUI uses Tk event loop and worker events; each download engine has its own cancellation event. External process termination is managed by the process runner. Concurrent writers to one destination are not coordinated by an interprocess archive lock.

## Media policy

Current output requires independent video and audio streams, assembled into MKV or MP4. Compatible streams are copied where applicable; conversion supports the requested container. ffprobe verifies structure, not speech, complete decoding or universal playback. Subtitle tracks are embedded. See Specifications for observable rules.

## Persistence

`%APPDATA%/YouTubeSmartDownloader/settings.json` stores normalized preferences; `tool-releases.json` stores the releases found on GitHub (six hours) and `tool-update-errors.json` the last failed update of each package. `%LOCALAPPDATA%/YouTubeSmartDownloader/tools/` has one folder per download (`yt-dlp`, `deno`, `ffmpeg`), each with its own `state.json` (chosen and previous source, SHA-256 of every file of each managed copy) and one folder per channel and version. The yt-dlp state of version 0.3, with a single SHA-256 per copy, is still read. An unreadable state blocks downloads until the user chooses, instead of falling back to PATH. Destination contains `.ytsd-work/` (partial work/metadata), `.ytsd-archive.txt` (whole-video identities), `.ytsd-clips.txt` (ranges), `.ytsd-reports/` (sessions), and `download-report.json` (latest report). Report schema 3. Archives do not distinguish output variants. No application database. Local writes use temporary files and replacement for each report or archive; media publication and archive update are separate operations.

## Tools and distribution

External tools are not bundled. Each tool check resolves every tool to one absolute path, which readiness, impersonation, metadata, downloads, assembly and validation share and which stays fixed during a job. yt-dlp receives the FFmpeg and Deno paths. The source chosen by the user (none, winget or app-managed) takes precedence over PATH, which is never modified. Releases are read from the public GitHub API; only stable ones (or nightly, for a nightly yt-dlp) that have been public for three days are offered, except with "Try latest". FFmpeg uses the highest stable branch of a dated build and is announced only when its version number increases. Copies that the application did not download are neither looked up nor updated. An installation downloads the file and its checksums from one tag, only over HTTPS and allowed hosts, and activates it by replacing the state file after the SHA-256 and the reported version match. Several tools are activated one by one. Every tool check verifies the SHA-256 of the active managed copy before running it; a damaged copy blocks downloads and the user chooses the replacement. The active and previous copies are kept. Other copies in PATH are listed with their origin. winget maintenance is disabled in every build, so no winget process starts; its tests run with it enabled. When enabled, the interface warns if the active yt-dlp hides the winget copy, and `winget pin list` is read after each discovery and again before updating, never from the cache; pinned packages are excluded and nothing is updated if the pins are unknown. Global yt-dlp configuration is ignored. Impersonation uses installed tool profiles, not personal profiles. Synthetic local HTTP media tests avoid YouTube; Windows GUI and packaged startup require Windows. CI tests Windows Python 3.11–3.13 and Ubuntu 24.04 Python 3.12; builds portable PyInstaller executable and verifies metadata, notices, startup and packaging. Releases require matching version tag and main ancestry.

## SDD boundary

OpenSpec holds observable behavior and proposed deltas. The external development platform manages project registration, immutable Git references and agent execution. The downloader does not depend on its database or orchestrator. OpenSpec is not an application runtime dependency; its pinned distribution and validation are described in [Development](development.md#openspec).
