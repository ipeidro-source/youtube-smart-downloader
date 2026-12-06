# Technical Architecture

## Scope and stack

Local Windows desktop acquisition application, with no backend, accounts, application database or telemetry. Media assembly/conversion is limited to producing the requested download; general-purpose media editing belongs to other tools such as MediaTrack Forge. Python 3.11+, CustomTkinter/Tkinter, setuptools/pip, yt-dlp, FFmpeg/ffprobe, Deno, winget, pytest, Ruff, mypy, PyInstaller and GitHub Actions. Linux is a secondary shared-logic testing environment, not a supported desktop distribution.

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
| tools.py | Tool probing, impersonation and maintenance |
| about.py / release_metadata.py | Identity, notices and build metadata |

All modules reside under `src/youtube_smart_downloader/`. Pure planning is independent of GUI/network operations.

## Execution

Validate inputs/preferences, resolve source queue, inspect metadata, determine ranges and archive eligibility, plan independent video/audio and available subtitles, acquire selected media, assemble, validate staged result, publish without overwriting, record archive and report. Recoverable work can remain after failures. Individual failures are distinguished from session failures. GUI uses Tk event loop and worker events; each download engine has its own cancellation event. External process termination is managed by the process runner. Concurrent writers to one destination are not coordinated by an interprocess archive lock.

## Media policy

Current output requires independent video and audio streams, assembled into MKV or MP4. Compatible streams are copied where applicable; conversion supports the requested container. ffprobe verifies structure, not speech, complete decoding or universal playback. Subtitle tracks are embedded. See Specifications for observable rules.

## Persistence

`%APPDATA%/YouTubeSmartDownloader/settings.json` stores normalized preferences; `tool-updates.json` stores update discovery cache (six hours). Destination contains `.ytsd-work/` (partial work/metadata), `.ytsd-archive.txt` (whole-video identities), `.ytsd-clips.txt` (ranges), `.ytsd-reports/` (sessions), and `download-report.json` (latest report). Report schema 3. Archives do not distinguish output variants. No application database. Local writes use temporary files and replacement for each report or archive; media publication and archive update are separate operations.

## Tools and distribution

External tools are not bundled. Local probes and confirmed winget maintenance; discovery may contact external services. Global yt-dlp configuration is ignored. Impersonation uses installed tool profiles, not personal profiles. Synthetic local HTTP media tests avoid YouTube; Windows GUI and packaged startup require Windows. CI tests Windows Python 3.11–3.13 and Ubuntu 24.04 Python 3.12; builds portable PyInstaller executable and verifies metadata, notices, startup and packaging. Releases require matching version tag and main ancestry.

## SDD boundary

OpenSpec holds observable behavior and proposed deltas. The external development platform manages project registration, immutable Git references and agent execution. The downloader does not depend on its database or orchestrator. Use the approved standalone OpenSpec 1.15.0 distribution from the platform; it is not an application runtime dependency. The schema/configuration in this repository is copied from the approved platform baseline.
