# Technical Architecture

## Scope and stack

Local desktop acquisition application, with no backend, accounts, application database or telemetry. Media assembly/conversion is limited to producing the requested download; general-purpose media editing belongs to other tools such as MediaTrack Forge. Python 3.11+, CustomTkinter/Tkinter, uv, yt-dlp, FFmpeg/ffprobe, Deno, pytest, Ruff, mypy, PyInstaller and GitHub Actions. The code is the same for Windows, Linux and macOS; each one has its own package, and the macOS one is a preview.

```text
app, dialogs, tools_view, app_update_view, about ... interface, on the Tk thread
 |            |
 |       managed_tools, tool_updates, tool_releases, winget    tool maintenance
 |       app_update                                            update of the application
 |            |
engine --- tools, tool_source                        one download job; copy of each tool in use
 |     \
 |      processes, storage                           external programs; local files
 |
core, inputs, requests, subtitles, languages         pure rules, without network, processes or interface
 |
platforms                                            system in use and its folders
```

The pure modules only import each other. The interface decides nothing about formats or tracks: it collects the choices and shows the results.

## Modules

| Module | Responsibility |
|---|---|
| app.py | GUI and worker/event coordination |
| language_picker.py | Searchable language controls |
| languages.py | Language names and container tags |
| inputs.py | Source classification and TXT validation |
| requests.py | Download requests and temporal ranges |
| core.py | Preferences, format and track planning |
| engine.py | One job: metadata, acquisition, assembly, validation and report |
| limits.py | Ranges and defaults of the waits; recognition of the limits of YouTube |
| subtitles.py | Cue clipping, timestamp adjustment and detection of subtitles without text |
| processes.py | External process execution and cancellation |
| ffmpeg_output.py | Reason of an FFmpeg failure, without private data |
| media_parts.py | Recognition of a part of the media that yt-dlp or FFmpeg could not acquire, and of the tracks that are certainly complete |
| storage.py | Atomic local persistence and output publication |
| settings.py | Preference normalization and migration |
| platforms.py | System in use and the folders that it reserves for each user |
| desktop.py | Icon, font of the lists, wheel and Quit command of each desktop |
| tool_source.py | Chosen source of each tool, state files, integrity and retention of managed copies |
| tool_releases.py | Releases on GitHub of yt-dlp, Deno, FFmpeg and the application: discovery, waiting period, cache, files and checksums |
| managed_tools.py | Verification, extraction, activation, rollback and alternatives to damaged copies |
| app_update.py | Update of the executable: newer version, other instances, verification, replacement, restoration and cleaning |
| app_update_view.py | Notice of a newer version and progress of its installation |
| advanced_view.py | Window of the advanced settings |
| dialogs.py | Native dialogs that report whether one is open |
| tools.py | Active tool resolution, tool probing and impersonation |
| tool_updates.py | Updates of the managed copies, pending updates and last update error |
| winget.py | winget maintenance and pins, disabled by the `WINGET_MAINTENANCE` constant |
| tools_view.py | Update notice, tool window and damaged copy dialog |
| about.py / release_metadata.py | Identity, notices, links and build metadata |

All modules reside under `src/youtube_smart_downloader/`. Pure planning is independent of GUI/network operations.

## Flow

1. **Check the tools.** At startup, each tool is resolved to one absolute path and run once to get its version. Downloads stay disabled until all four work.
2. **Classify the source.** `inputs` turns a link into a video, a playlist or an ambiguous case, or a TXT file into an ordered list of requests.
3. **Validate.** `Preferences.validate()` rejects inconsistent choices. The job receives immutable values, so later changes in the window do not affect it.
4. **Expand.** A playlist is read once to get its entries. Then the videos are processed in order, one at a time, with a pause between the ones that need requests. An entry of a list already in the archive is recognized here, without any request.
5. **Inspect.** yt-dlp returns the metadata of the video. The range is checked against its duration, and the identity against the archive.
6. **Plan.** `select_video` and `resolve_tracks` choose the exact formats and subtitles, and record what is missing.
7. **Acquire.** yt-dlp downloads those formats, from the inspected metadata, into a private work folder. That metadata does not include the page of the video, so yt-dlp cannot extract it again after a failure. The intermediate file is always MKV. If the download of a whole video does not end well, a track finished in that attempt is kept only if the application had read that yt-dlp continued with the next step, because FFmpeg can finish a file with a gap before its message is read. Partial files are resumed.
8. **Assemble.** Subtitles are downloaded, converted to SubRip and, for fragments, clipped. One that cannot be downloaded is left out of the plan and reported. FFmpeg creates the final container with its labels.
9. **Validate.** ffprobe checks the result against the plan. If it rejects a file just assembled, its video and audio are deleted and the next attempt requests them again. Media that cannot be deleted is marked in the work folder, and no attempt continues until it is deleted.
10. **Publish.** The file gets its final name without replacing another one, the archive is updated and the work folder deleted.
11. **Report.** The session report is written after each video and at the end, also when the job fails or is cancelled.

With only the subtitles, steps 6 to 10 are different: `resolve_subtitles` plans only the subtitles, and each one is downloaded, checked, published as an SRT file and recorded in the archive of subtitles before requesting the next one. No format is tested or requested, and the work folder is always deleted, because nothing is resumed.

With only the audio, they are different too: `resolve_audio_files` plans one file for each different track, and each one is downloaded in its own work folder, copied by FFmpeg to M4A or Opus, checked, published and recorded in the audio archive before requesting the next one. The formats are not tested during the inspection, because that would request video. A failure only affects its file, except a block by YouTube.

The failure of one video is recorded and the queue continues. When YouTube limits or blocks a request, it is repeated once after the configured wait. If a video is still blocked, the queue stops and the remaining entries are reported as not processed; a limit of the subtitles does not stop it, unless only the subtitles are requested and YouTube does not deliver any of a video. A failure that affects all of them, such as a missing tool, an unavailable browser profile or a report that cannot be written, ends the session.

## Main types

| Type | Meaning |
|---|---|
| `YouTubeInput` | Kind of a link and its canonical addresses |
| `DownloadRequest`, `TimeRange` | A video and, optionally, its whole-second range |
| `TextImport` | Valid requests of a TXT file, invalid lines and duplicates |
| `Preferences` | Choices of the user for the whole job |
| `AudioChoice`, `TrackPlan` | Selected audio and its evidence; all the tracks of a video, and the missing ones |
| `AudioFile` | Track to save as an audio file, the requested languages that it satisfies and the ending of its name |
| `DownloadReport` | Result of the session, with one item per video |
| `ToolStatus`, `ToolPaths` | Result of checking a tool; the four paths fixed for a job |
| `Source`, `SourceState`, `ManagedCopy` | Chosen copy of a tool, the previous one and the hashes of the managed ones |
| `Release` | Version of a tool, or of the application, that can be downloaded from GitHub |

Requests, preferences, plans and tool states are frozen dataclasses. The report is a dictionary, because it is saved as JSON.

## Threads and cancellation

Tk runs on the main thread. A download or a tool operation runs in one worker thread, the tool check in another, and the check of new versions of the application in another. The files of an earlier update are deleted in a short thread at startup. They only communicate through an event queue that the window reads every 100 ms.

Each job has its own cancellation event and is never reused. `ProcessRunner` checks the event while a program runs and, when it is set, stops the whole process tree. Outside Windows, each program has its own process group, which is also stopped when the program ends, because one that it started could still be running. The application waits until no process of the group is running, for 5 seconds at most, because each one keeps its locks and files until it ends. Closing the window cancels the work and waits for the threads to finish.

Concurrent writers to one destination are not coordinated by an interprocess archive lock.

## Update of the application

The published packages look for newer versions (`app_update.can_look_for_versions()`), but only the ones of Windows and Linux, which are one file, replace themselves (`app_update.can_replace_itself()`). On macOS, the notice only opens the page of the release. The worker downloads the new version next to the current one and compares its SHA-256. On Linux the download is the `tar.gz`: only its executable is extracted, to another file there, with the permissions of the current one. Then it runs the new version with `--smoke-test`, cancels the background checks, closes the gate of the instances, asks the window to save the preferences and stop accepting actions, and renames both executables. The new version is started with `--after-update` and writes a file when its window is open; if it does not, the previous one gets its name back.

A one-file executable reads its modules from its own file, so nothing can be imported between the first renaming and the end of the process or of the restoration. `app_update` imports at its beginning what it needs, and the progress window creates all its controls before.

`--smoke-test <file>` and `--after-update <file>` are a contract with the versions already installed: each writes `{"status": "ok", "version": "X.Y.Z"}` completely or not at all. Do not change them, the names of the published files, the `vX.Y.Z` tags or the immutable releases. The reasons are in the archived Change [`update-application-from-github`](../openspec/changes/archive/2026-12-29-update-application-from-github/design.md), and the ones of Linux and macOS in [`update-application-on-linux`](../openspec/changes/archive/2027-01-02-update-application-on-linux/design.md).

`instances.lock` has 65 bytes: a gate, which is locked while a process starts, cleans or updates, and one for each open window. The system releases them at the end of the process. Outside Windows they are `fcntl` locks, which belong to the process: closing the file anywhere in it releases all of them, so only the `Instances` object of the process can open it. On a disk without locks, the application works but does not update itself.

The temporary files are `<name>.ytsd-previous` and `<name>.ytsd-update-<random>`, with `.exe` at the end if the executable has it. The cleaning deletes only those.

## Media policy

When the video is downloaded, the output has one independent video stream and at least one independent audio stream. Formats that YouTube offers only combined are not used. The video is chosen by height, frame rate and bitrate; at the same height and frame rate, HLS goes after the other formats, because FFmpeg can fail to merge its MPEG-TS packets.

| Stream | MKV | MP4 |
|---|---|---|
| Video | Copied | H.264, H.265, AV1 and VP9 copied; others converted to H.264 |
| Audio | Copied | AAC, Opus, MP3, AC-3, E-AC-3 and ALAC copied; others converted to AAC |
| Subtitles | SubRip | `mov_text` |

The audio track of each language is chosen by one of two qualities: the best one is the highest bitrate, and the most compatible one is AAC first and then the highest bitrate. They only decide between tracks that satisfy the requested language, and a track that yt-dlp marks with a compressed dynamic range (DRC) goes after any other one, before comparing codecs or bitrates. Before any of these rules, `accepted_formats` removes the tracks that yt-dlp describes as descriptive audio, with a narrator, unless the user turns off `ignore_narrator_tracks`; all the offered formats are only used to explain a missing language. There are two independent quality preferences: `video_audio_quality`, the best one by default, and `audio_quality`, for only the audio, the most compatible one by default.

When only the audio is downloaded, AAC is copied to `.m4a` and Opus to `.opus`; other codecs are not eligible and nothing is converted. Each file has one track with its ISO 639-2 code, without title, and its full label is in the name. If the video offers several tracks with the same label and format, the best one by DRC and bitrate has that name, and another one adds `original` or `automatic`, according to the request that gives it. This depends on the tracks of the video, not on the requests or the folder, so each track always has the same name.

A track is considered original if its note has the marker of yt-dlp, or if yt-dlp gives it the language preference that it reserves for the original audio.

In a video, the language of each track is written twice: the ISO 639-2 code for the players, which has no region, and the full code, such as `es-419`, in the title. The metadata of the source is not copied. ffprobe verifies structure, not speech, complete decoding or universal playback.

## Rules

- Never replace a requested language or quality with another one silently.
- Download exactly the formats that were inspected and planned.
- Never overwrite a file of the user. Only the private work folder is cleaned.
- Record a video in the archive only after validating and publishing it.
- Programs run with argument lists, without a shell, and by absolute path.
- Ignore the personal yt-dlp configuration.
- Download or change a tool, or the application, only after the user confirms it.
- When a program fails, the error names it without its path. The errors of FFmpeg are shown without folders or URLs.

## Differences between systems

`platforms.system()` is the only place that decides the system for folders, names and texts. The rest of the code has short conditions, not a version of each function for each system.

| Folder of `YouTubeSmartDownloader` | Windows | Linux | macOS |
|---|---|---|---|
| Preferences and last update errors | `%APPDATA%` | `$XDG_CONFIG_HOME` or `~/.config` | `~/Library/Application Support` |
| Caches of releases | `%APPDATA%` | `$XDG_CACHE_HOME` or `~/.cache` | `~/Library/Caches` |
| Tools and `instances.lock` | `%LOCALAPPDATA%` | `$XDG_DATA_HOME` or `~/.local/share` | `~/Library/Application Support` |

- The default destination on Linux is the downloads folder in `user-dirs.dirs`, which is read as text and never executed.
- Outside Windows, preferences that version 0.5.0 left in `~/.config` are copied to the new folder if it has none.
- Names avoid the characters and reserved names of Windows on the three systems. `core.FileName` joins their parts: outside Windows, the title is also shortened until the complete name has 255 bytes in UTF-8.
- Windows publishes with a rename, which fails if the name exists. The others use a hard link and, on a disk that does not have them, reserve the name with an empty file and then replace it. If the computer stops between both steps, the empty file remains.
- winget copies are only recognized on Windows.
- `Distribution.downloads` in `tool_source.py` has, for each system, the repository of each tool, its file, its checksums and what is extracted. `platforms.can_download_tools()` says whether they are for this processor: x64 on Linux and arm64 on macOS. Windows is not checked. Without downloads, the copies in PATH are used and nothing is offered.
- On macOS, the external programs receive `SSL_CERT_FILE` with the certificates of the system, unless the user has defined it, because FFmpeg does not find them by itself.
- Packages are one file on Windows and Linux, and a `.app` folder on macOS, which needs it for its signature. `scripts/application.spec` is the only recipe. At startup, a packaged application gives back the library path of the user (`platforms.release_library_path()`), so that the external programs do not load its libraries.

The reasons are in the Changes [`support-linux-and-macos`](../openspec/changes/archive/2027-01-02-support-linux-and-macos/design.md) and [`manage-tools-on-linux-and-macos`](../openspec/changes/archive/2027-01-02-manage-tools-on-linux-and-macos/design.md).

## Persistence

These are the folders of Windows; the previous section has the ones of the other systems. `%APPDATA%/YouTubeSmartDownloader/settings.json` stores normalized preferences; `tool-releases.json` stores the releases of the tools found on GitHub (six hours), `application-release.json` the ones of the application (six hours) and `tool-update-errors.json` the last failed update of each package. `%LOCALAPPDATA%/YouTubeSmartDownloader/tools/` has one folder per download (`yt-dlp`, `deno`, `ffmpeg`), each with its own `state.json` (chosen and previous source, SHA-256 of every file of each managed copy) and one folder per channel and version. The yt-dlp state of version 0.3, with a single SHA-256 per copy, is still read. `%LOCALAPPDATA%/YouTubeSmartDownloader/instances.lock` has the locks of the open windows. An unreadable state blocks downloads until the user chooses, instead of falling back to PATH. Destination contains `.ytsd-work/` (partial work/metadata), `.ytsd-video.txt` (whole videos and ranges), `.ytsd-audio.txt` and `.ytsd-subtitles.txt` (by video or range and requested language; the audio also by quality, with `best` at the end of the line for the best one and nothing for the most compatible one), and `download-reports/` (one report for each session, always in the destination chosen by the user). `.ytsd-archive.txt` and `.ytsd-clips.txt` of version 0.4.1 or earlier are read together with `.ytsd-video.txt`. When a video is recorded, that file is saved with every entry and only then the old ones are deleted. `.ytsd-reports/` and `download-report.json` of those versions are not used. Report schema 3; `content` says what was requested and `subtitle_files` and `audio_files` the result of each file. Archives do not distinguish other output variants. No application database. Local writes use temporary files and replacement for each report or archive; media publication and archive update are separate operations.

## Tools and distribution

External tools are not bundled. Each tool check resolves every tool to one absolute path, which readiness, impersonation, metadata, downloads, assembly and validation share and which stays fixed during a job. yt-dlp receives the FFmpeg and Deno paths. The source chosen by the user (none, winget or app-managed) takes precedence over PATH, which is never modified. Releases are read from the public GitHub API; only stable ones (or nightly, for a nightly yt-dlp) that have been public for three days are offered, except with "Try latest". FFmpeg uses the highest stable branch of a dated build, or on macOS the highest immutable release, and is announced only when its version number increases. Copies that the application did not download are neither looked up nor updated. An installation downloads the file and its checksums from one tag, only over HTTPS and allowed hosts, and activates it by replacing the state file after the SHA-256 and the reported version match. Several tools are activated one by one. Every tool check verifies the SHA-256 of the active managed copy before running it; an archive is only unpacked after checking it, file by file and never with its links or permissions; a damaged copy blocks downloads and the user chooses the replacement. The active and previous copies are kept. Other copies in PATH are listed with their origin. winget maintenance is disabled in every build, so no winget process starts; its tests run with it enabled. When enabled, the interface warns if the active yt-dlp hides the winget copy, and `winget pin list` is read after each discovery and again before updating, never from the cache; pinned packages are excluded and nothing is updated if the pins are unknown. Global yt-dlp configuration is ignored. Impersonation uses installed tool profiles, not personal profiles. Synthetic local HTTP media tests avoid YouTube; each package is only built and started on its own system. CI tests Windows Python 3.11–3.13, and Ubuntu 24.04 and macOS 26 Python 3.12; builds the package of each system with PyInstaller, and verifies its metadata, notices, startup and the libraries that an external program receives. Releases require the project version, a commit in main, a tag that does not exist and the three packages of the same CI run.

## Trust limits

- YouTube and yt-dlp are trusted for languages, durations and formats. A wrong label cannot be detected.
- Tools in PATH are trusted, because the user installed them. The managed ones are checked against the SHA-256 published in the same release, which does not protect from a compromised upstream account.
- The update of the application is checked against the SHA-256 of the same immutable release. The executable is not signed, so nothing protects from somebody who can publish a release in this repository.
- The application is not a sandbox: yt-dlp and FFmpeg process untrusted media with the permissions of the user.
- Impersonation changes the network characteristics that yt-dlp presents. It gives neither anonymity nor access to an account.
- The archive proves that a download finished, not that its file still exists.
- Reports, logs and partial work contain titles, links and local paths. They stay on the computer, and the user must review them before sharing.

## Specifications

| Specification | Subject |
|---|---|
| [source-input](../openspec/specs/source-input/spec.md) | Links and TXT files |
| [media-segments](../openspec/specs/media-segments/spec.md) | Start and end times, and fragments |
| [audio-selection](../openspec/specs/audio-selection/spec.md) | Audio languages, variants, default and fallback |
| [subtitle-selection](../openspec/specs/subtitle-selection/spec.md) | Published and automatic subtitles |
| [media-download](../openspec/specs/media-download/spec.md) | Video quality and acquisition |
| [media-container](../openspec/specs/media-container/spec.md) | MKV and MP4, labels and validation |
| [output-management](../openspec/specs/output-management/spec.md) | Names, publication, archive and reports |
| [download-execution](../openspec/specs/download-execution/spec.md) | Queue, progress, cancellation and recovery |
| [desktop-interface](../openspec/specs/desktop-interface/spec.md) | Window, preferences and dialogs |
| [tool-management](../openspec/specs/tool-management/spec.md) | External tools and impersonation |
| [application-packages](../openspec/specs/application-packages/spec.md) | Published packages, their documents and the programs that they start |

The scope and its reasons are in the [product requirements](product-requirements.md).

## SDD boundary

OpenSpec holds observable behavior and proposed deltas. The external development platform manages project registration, immutable Git references and agent execution. The downloader does not depend on its database or orchestrator. OpenSpec is not an application runtime dependency; its pinned distribution and validation are described in [Development](development.md#openspec).
