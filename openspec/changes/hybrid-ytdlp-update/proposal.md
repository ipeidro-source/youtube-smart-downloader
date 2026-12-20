## Why

YouTube player changes can break an installed yt-dlp within days. [Issue #14](https://github.com/ipeidro-source/youtube-smart-downloader/issues/14) records three gaps in the current maintenance flow:

- Available updates are announced only in the status line, which is easy to miss.
- winget is the only channel. The user cannot choose or return to a version, and cannot get a fix that upstream has released but the winget catalog does not carry yet.
- The application does not show which yt-dlp it runs. On DEV-01 a copy from a development virtual environment came first in PATH and shadowed the winget copy, so updating through winget would not have changed the executable that was failing.

## What Changes

1. **Update notice.** A modal dialog at startup lists the tools with updates, with installed and available versions, and offers "Update now" or "Later".
2. **yt-dlp version selector through winget.** The user can install a specific catalog version, hold it so that it is not updated by accident, and return to the previously installed version.
3. **"Try latest yt-dlp".** An explicit action downloads the latest official stable or nightly release from GitHub, verifies it against the published `SHA2-256SUMS`, and installs it in an app-managed folder. The previous executable is kept for one-click rollback.
4. **Active executable and origin.** The interface shows the path, version and origin of the yt-dlp in use (winget, app-managed or other PATH copy). It warns when several copies exist and the active one is not the one maintenance would update.

winget remains the default channel. FFmpeg/ffprobe and Deno continue to use winget only, without a version selector.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tool-management`: adds active executable resolution, shadowed copy detection, winget version selection and the app-managed yt-dlp channel.
- `desktop-interface`: adds the update notice and the tool management view.

Both deltas only add requirements. Existing requirements, including confirmation, winget scope and the six-hour discovery cache, stay in force unchanged.

## Impact

- `tools.py`: resolution, origin, winget versions and holds, managed channel.
- `engine.py`, `core.py`: run the resolved yt-dlp path instead of the bare name; update the wording of the outdated-extractor hint.
- `app.py`: update notice and tool management view.
- Local storage: a new app-managed tools folder and its state file.
- Distributed documents: `docs/PRIVACY.md`, `docs/THIRD_PARTY.md` and `docs/UNINSTALL.md`. Also `README.md`, `docs/architecture.md` and `docs/project-status.md`.
- No new runtime dependency is expected.

The technical decisions and the proposed split into Pull Requests are in [design.md](design.md).

## Out of Scope

- Channels other than winget for FFmpeg/ffprobe and Deno.
- Automatic or background installation of any tool, and GitHub queries at startup.
- Choosing an arbitrary GitHub release: the managed channel offers only the latest stable or nightly.
- Bundling tools in the release, or changing the system or user PATH.
- Removing or modifying yt-dlp copies that the application did not install.
- Linux and macOS maintenance (#9), cookies and alternative player clients.
- Verifying the OpenPGP signature of the checksum file (see the limitation in the design).

## Constraints

- Every installation, update, version change and rollback requires an explicit user action. Nightly is never preselected.
- Maintenance and downloads do not run at the same time.
- A failed or cancelled operation in the managed channel leaves the previously active executable usable.
- winget operations are not transactional. After one fails, the application checks the tools again and reports the real state.
- Windows only. The pending `linux-desktop-support` Change modifies `Tool readiness` and `Tool maintenance`; this Change leaves those requirements untouched to avoid conflicting deltas.

## Acceptance Criteria

- With updates available, the modal appears once per session, never over an active download, and "Later" changes nothing.
- A catalog version of yt-dlp can be installed and held, and the previously installed version can be restored with one action.
- The latest stable or nightly can be installed only after confirmation, and only if its SHA-256 matches. A mismatch, network failure or cancellation leaves the active yt-dlp unchanged.
- One action restores the source that was active before the managed installation or switch, without a network connection if its executable is still present.
- The path shown as active is the one used for readiness, impersonation discovery, metadata and downloads.
- With a foreign copy ahead of the winget copy in PATH, the application warns that winget maintenance will not change the active executable.
- FFmpeg/ffprobe and Deno maintenance behaves as before, apart from the notice.

## Tests

- Unit tests with synthetic PATH folders, fake winget output and a fake process runner: resolution, origin, shadowing, version list, hold and rollback.
- Managed channel tests against a local HTTP server: valid download, checksum mismatch, missing checksum entry, truncation, oversize, cancellation, unusable binary and interrupted activation. No test contacts GitHub or runs a real winget operation.
- GUI tests for the notice and the tool view, following the existing pattern.
- `ruff check .`, `ruff format --check .`, `python -m mypy`, `pytest -q` and the full CI, including the Windows executable jobs.
- Manual acceptance with the packaged executable on Windows: real winget version change, hold and rollback, plus a real stable and nightly installation. Runs from a development environment are not valid evidence for winget maintenance, because its yt-dlp can shadow the installed one.

## Definition of Done

Every Pull Request in the design is reviewed and merged by a human with a green `CI result`. The manual Windows acceptance is recorded in sanitized form, and the distributed documents describe the new connections and storage. Consolidating the deltas and archiving the Change happen in a final Pull Request, after acceptance. Validating this Change does not approve its implementation.
