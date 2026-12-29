## Why

Users of the portable executable cannot know from the application that a newer version exists, and they replace the file by hand. Only the latest release receives fixes, so they can stay on an unsupported version without noticing ([#49](https://github.com/ipeidro-source/youtube-smart-downloader/issues/49)).

## Decided by the owner

- The executable is still unsigned in version 0.5.0. The download is verified without a signature.
- The application looks for new versions at startup, and the user can turn it off in the advanced settings.
- The previous version is kept only until the new one has started.

## What Changes

- **Notice.** At startup, the application asks GitHub whether a newer stable version exists. If so, a notice shows both versions, the size and a link to what is new, with "Update now" and "Later". It appears once per session and never during a download.
- **Update.** After "Update now", the application downloads the new executable, verifies it, tests that it starts, replaces the current one and opens the new version. The preferences are kept.
- **Recovery.** If anything fails, the current version continues. If the new version does not start after the replacement, the previous one is restored automatically.
- **About.** This window has a "Check for updates" button, which asks GitHub again.
- **Setting.** "Look for new versions at startup", on by default, in the advanced settings.

## Proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| Waiting period | None. The three days of the external tools do not apply to the application, so a correction arrives at once |
| "Later" | The notice appears again at the next start. There is no "skip this version" |
| Order of the notices | The one of the application goes before the update notice of the tools and the offer of managed copies, because updating restarts it. The dialogs of missing or damaged tools do not wait |
| Several windows of the application open | It does not update; it asks the user to close the others. If the user opens the application while it is being replaced, it says so and ends |
| Renamed executable | The new version keeps the name and folder that the user chose |
| Folder without write permission | It explains it and links to the release. It never asks for administrator permission |
| Documents extracted from the ZIP | They are not updated. The executable includes the current license, and About links to the privacy policy |

## Capabilities

### New Capabilities

- application-update: discovery, notice, verification, replacement and recovery of the application itself.

### Modified Capabilities

- desktop-interface: the advanced settings include the check at startup.

## Impact

- New modules `app_update.py` (logic) and `app_update_view.py` (notice). Changes in `app.py`, `about.py`, `advanced_view.py`, `settings.py`, `tool_releases.py`, `processes.py`, `scripts/smoke_windows.py`, `scripts/build_windows.py`, `scripts/check_windows_exe.py` and the Windows job of the CI. New `scripts/check_update_windows.py`. No new dependencies.
- Every user of the executable contacts the GitHub API at startup, also the ones who use their own tools, unless they turn the check off.
- `docs/product-requirements.md` changes together with this proposal. The implementation updates `docs/PRIVACY.md`, `docs/UNINSTALL.md`, `docs/architecture.md`, `docs/development.md`, `docs/usage.md`, `docs/status.md` and `README.md`.
- Version 0.4.2 and earlier ones do not have this function: they are updated by hand once.

## Out of Scope

- Signing the executable. It can be added later without changing this behavior.
- Silent or forced updates, elevation, an installer and going back to an earlier version from the application.
- Linux, macOS and the application run from its source code.
- Updates of the external tools, which do not change.
- Changes in how a release is started or published.

## Constraints

- Nothing is downloaded or replaced without confirmation.
- The names of the published files, `SHA256SUMS.txt`, the `vX.Y.Z` tag and immutable releases become a contract that installed versions depend on.
- The options `--smoke-test` and `--after-update` of the executable become a contract too: an older version uses them to start a newer one. `design.md` defines them completely.
- The published executable has no way to change where the updates come from.

## Acceptance Criteria

- With a newer stable version, the notice shows both versions. With the same, an older one, a draft, a pre-release or a release that is not immutable, nothing is offered.
- "Later" changes nothing.
- After a confirmed update, the application opens in the new version, under the same name and with the same preferences, and no file of the update remains once the application has been opened again.
- A missing or different checksum, an unexpected version, a cancelled or interrupted download or a full disk leaves the current version working, and the downloaded file is deleted.
- A new version that does not start leaves the previous one working under the original name.
- A folder without write permission gives an explanation and a link, without asking for elevation.
- With the setting off, the application does not ask GitHub for its own versions at startup.

## Tests

- **Unit**, with a local server and synthetic files: eligible and rejected releases; the highest version; cache and manual check; the order of the notices, also with missing tools, a slow check and a failed one; checksum, size and version errors; cancellation; full disk; folder without permission; the gate, another instance, no free byte and an unusable lock file; each failure of the replacement and of the restoration, with its retries; an earlier previous version that remains; the content of the two files of the contract; cleaning only after the window is open and without touching other files; closing during the replacement; and the setting.
- **Unit, in a new process:** no module is imported between the first renaming and the end of the process or of the restoration.
- **Windows in CI**, with packaged executables: one that replaces itself correctly, the restoration when the new one does not start, ends or does not confirm, and the packaged application as the new version. `design.md` has the details.
- Ruff, mypy, pytest and OpenSpec validation.
- **Manual, by the owner on Windows**, with two test executables that use a local server and are never published: a correct update, "Later", a cancelled download, a folder without write permission, another window open and a new version that does not start.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the manual test accepted by the owner. Consolidating the delta and archiving the Change happen after acceptance. The first real update can only be seen with the version published after this one.
