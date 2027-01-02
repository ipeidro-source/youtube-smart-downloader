## Why

Only the Windows executable announces and installs its new versions. The Linux one needs the same, and the macOS one has to say at least that a newer version exists ([#127](https://github.com/ipeidro-source/youtube-smart-downloader/issues/127), part of [#9](https://github.com/ipeidro-source/youtube-smart-downloader/issues/9)).

## Decided by the owner

- On Linux, the application updates itself as on Windows.
- On macOS, it does not need to update itself.

## What Changes

- **Linux.** The same notice, confirmation, verification, test, replacement and recovery as on Windows, from the package of Linux.
- **macOS.** The same notice, but with a link to the page of the release instead of "Update now". The user replaces the application by hand.
- **Windows.** Nothing changes.

## Proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| Announce the new versions on macOS | Yes, only with the link. Without it, the users of the preview would not know that a correction exists |
| Documents next to the Linux executable | They are not updated, as on Windows |
| Executable in a folder without write permission, such as `/opt` | It explains it and links to the release. It never asks for the administrator password |

## Capabilities

### Modified Capabilities

- application-update: Linux and macOS.

## Impact

- `app_update.py`, `app_update_view.py`, `tool_releases.py`, `app.py`, `about.py`, the script that checks the update with packaged executables and their tests. Possibly `.github/workflows/ci.yml`, and then the owner merges the Pull Request.
- No new dependencies: the locks use `fcntl`, from the standard library.
- The implementation updates `docs/PRIVACY.md`, `docs/UNINSTALL.md`, `docs/architecture.md`, `docs/product-requirements.md` and `docs/status.md` in what it changes.

## Out of Scope

- Replacing the application on macOS, signing the files and updating the documents.
- Changes in the setting, the order of the notices or the cache.

## Constraints

- It starts after #126, which defines the packages.
- The options `--smoke-test` and `--after-update`, their file and the published names are a contract with the installed versions. On Linux it begins with version 0.6.0: an error there would force the users to install the next version by hand.
- Nothing is downloaded or replaced without confirmation.

## Acceptance Criteria

- On Linux, a newer version is installed after "Update now", keeps name, folder, permission to run and preferences, and opens.
- On Linux, each failure of the download, verification, test, replacement, start and restoration leaves the previous version working, or explains how to recover it.
- With another window of the application open on Linux, nothing is replaced.
- On macOS, the notice only has the link and "Later", and nothing is downloaded.
- Version 0.5.0 for Windows accepts version 0.6.0: same names, structure, checksums and contract.

## Tests

- **Unit**, on the three systems: the ones of the Windows update also run on Linux, with the same cases; locks between two real processes; package without the executable, with a link in its place or too large; symbolic link to the executable; names with dots and without an extension; notice of macOS.
- **CI with packaged executables:** on Linux, the same script as on Windows, which replaces an executable correctly and with each failure, and with the packaged application as the new version. On Windows, without changes.
- Ruff, mypy, pytest and OpenSpec validation on the three systems.
- **Manual, by the owner:** once, with the complete version: a correct update on WSL with a test executable and a local server, and the application on Windows.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the Change consolidated in the Pull Request of #127. The manual test of the version is done before the release. The first real update on Linux can only be seen with the version after 0.6.0.
