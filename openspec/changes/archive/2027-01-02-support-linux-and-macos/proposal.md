## Why

The application is only published for Windows, although most of it already works on Linux. This Change covers how it behaves and how it is published on Linux and macOS, with the same features and one code base ([#124](https://github.com/ipeidro-source/youtube-smart-downloader/issues/124), [#126](https://github.com/ipeidro-source/youtube-smart-downloader/issues/126), part of [#9](https://github.com/ipeidro-source/youtube-smart-downloader/issues/9)).

## Decided by the owner

- The same features on the three systems and nothing new. One code base with short conditions, without duplicated functions.
- Linux x64 is supported and published as a `tar.gz`, checked on Ubuntu 24.04.
- macOS is only for Apple Silicon (arm64). It is a preview, without an Apple signature, as a `.app` in a ZIP. Nobody tests it by hand: the evidence comes from CI.
- winget stays only on Windows, without an alternative.

## What Changes

- **Folders.** Preferences, caches and the default destination use the folders of each system.
- **Names.** A long title in any script gives a valid name.
- **Publication.** A file is also published on a disk without hard links, such as exFAT, and never replaces another one.
- **Cancellation.** On Linux and macOS, it also stops a program whose parent has already ended.
- **Interface.** The controls work on the three systems, and the texts do not name Windows or winget on the others.
- **Packages.** Each release adds a package for Linux and another for macOS.

## Proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| Characters in the names | The same rules on the three systems, so that a file can be copied to Windows |
| Length of the names | On Linux and macOS, 255 bytes at most, besides the current limit. Names on Windows do not change |
| Default destination | On Linux, the downloads folder configured in the desktop, such as `~/Descargas`. On Windows and macOS, `Downloads` of the user, as today |
| Linux menu | No installer and no menu entry. The icon is in the window, but some desktops show a generic one in their bar |
| Name of the macOS file | It ends in `-preview.zip`. The release itself is not a pre-release, because the installed Windows versions would ignore it |
| Links without a browser | If the system cannot open the browser, as can happen in WSL, the address is shown |

## Capabilities

### New Capabilities

- application-packages: files that each release publishes for each system, and how the packaged application behaves with the programs of the system.

### Modified Capabilities

- desktop-interface: folders, texts and controls of each system.
- output-management: length of the names, and publication on disks without hard links.
- download-execution: programs that are still running when their parent has ended.

## Impact

- Issue 124: `settings.py`, `tool_source.py`, `tool_releases.py`, `app_update.py` (only the folder of its cache), `core.py`, `engine.py`, `storage.py`, `processes.py`, `app.py`, `about.py`, `advanced_view.py`, `tools_view.py`, `language_picker.py` and their tests.
- Issue 126: the scripts that build, check and package the executable, `release_metadata.py`, `pyproject.toml`, the licenses and `.github/`.
- No new dependencies in the application.
- The implementation updates the documents that describe what it changes. The general documentation of the three systems is in #122 and #9.

## Out of Scope

- Download of the external tools (#125) and update of the application (#127) on these systems.
- Apple signature and notarization, Intel Macs, Linux on ARM, and other formats such as DEB, AppImage or Flatpak.
- Changes of behavior on Windows, such as looking for a downloads folder that the user has moved.

## Constraints

- The names of the Windows files, `SHA256SUMS.txt` and the `vX.Y.Z` tag do not change: the installed versions depend on them.
- The names and the structure of the Linux package are a contract from version 0.6.0, because #127 depends on them.
- The Pull Request of #126 changes `.github/`, so the owner merges it.

## Acceptance Criteria

- Preferences of Windows are read from the same place, and every name on Windows is the one of version 0.5.0.
- On Linux and macOS, a title of 100 Japanese characters is published, as a video, audio, subtitle, fragment and list entry, and as a subfolder.
- On a disk without hard links, a file is published and an existing one never changes.
- After a cancellation, no program started by the application is running, also if its parent had ended.
- On Linux and macOS, no text names Windows or winget.
- Each package starts in CI on its system and contains its own notices. The release publishes the same files that CI tested.
- A program started by the packaged application does not receive its libraries.

## Tests

- **Unit:** folders with and without the XDG variables; the downloads folder in another language, missing and invalid; names at the limit in bytes with each ending; names on Windows; publication with a simulated disk without hard links, with an existing file and with a failure; a child that outlives its parent; texts on each system.
- **GUI in CI, on the three systems:** language list, scrolling, dialogs, icon and, on macOS, the Quit command.
- **Packages in CI:** start, content, permissions, notices, checksums and environment of a started program on each system; on macOS, also the integrity of the ad hoc signature after extracting the ZIP.
- Ruff, mypy, pytest and OpenSpec validation on the three systems.
- **Manual, by the owner:** once, with the complete version, on WSL and Windows.

## Definition of Done

Code, tests and this Change independently reviewed and `CI result` green. The Change is consolidated in the Pull Request of #126, which completes it. The manual test of the version is done before the release.
