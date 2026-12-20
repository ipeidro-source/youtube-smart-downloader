## Why

YouTube player changes can break an installed yt-dlp within days. [Issue #14](https://github.com/ipeidro-source/youtube-smart-downloader/issues/14) records these gaps in the current maintenance flow:

- Available updates are announced only in the status line, which is easy to miss.
- winget is the only channel. The user cannot get a fix that upstream has released but the winget catalog does not carry yet.
- The application does not show which yt-dlp it runs. On DEV-01 a copy from a development virtual environment came first in PATH and shadowed the winget copy, so updating through winget would not have changed the executable that was failing.

## What Changes

1. **Update notice.** A modal dialog at startup lists the tools with updates, with installed and available versions, and offers "Update now" or "Later". Packages pinned in winget are excluded, whoever pinned them.
2. **"Try latest yt-dlp".** An explicit action downloads the latest official stable or nightly release from GitHub, verifies it against the published `SHA2-256SUMS`, and installs it in an app-managed folder. The previous source is kept for one-click rollback.
3. **Return to winget.** Once the winget catalog reaches the version of the active app-managed copy, the notice offers to go back to winget and explains the consequences in plain language. The application also warns when the managed copy is old.
4. **Active executable and origin.** The application uses one resolved yt-dlp, knows its origin (winget, app-managed or other PATH copy) and warns when the active copy is not the one maintenance would update.

winget remains the default channel. FFmpeg/ffprobe and Deno continue to use winget only.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tool-management`: adds active executable resolution, shadowed copy detection, pin handling, the app-managed yt-dlp channel, its rollback and the return to winget.
- `desktop-interface`: adds the update notice, the damaged copy dialog and the tool view with an advanced section.

Both deltas only add requirements. Existing requirements, including confirmation, winget scope and the six-hour discovery cache, stay in force unchanged.

## Impact

- `tools.py`: resolution, origin, pins, version comparison and managed channel.
- `engine.py`, `core.py`: run the resolved yt-dlp path instead of the bare name; update the wording of the outdated-extractor hint.
- `app.py`: notice, damaged copy dialog and tool view.
- Local storage: a new app-managed tools folder and its state file.
- Distributed documents: `docs/PRIVACY.md`, `docs/THIRD_PARTY.md` and `docs/UNINSTALL.md`. Also `README.md`, `docs/architecture.md` and `docs/project-status.md`.
- No new runtime dependency is expected.

The technical decisions and the proposed split into Pull Requests are in [design.md](design.md).

## Out of Scope

- **winget version selector, creating or releasing holds, and rollback through winget.** They continue in [#17](https://github.com/ipeidro-source/youtube-smart-downloader/issues/17) with their own Change, pending a real rollback test on DEV-02 or Windows Sandbox. This Change only reads existing pins.
- Channels other than winget for FFmpeg/ffprobe and Deno.
- Automatic or background installation of any tool, and GitHub queries at startup.
- Choosing an arbitrary GitHub release: the managed channel offers only the latest stable or nightly.
- Bundling tools in the release, or changing the system or user PATH.
- Removing or modifying yt-dlp copies that the application did not install, except through confirmed winget maintenance.
- Linux and macOS maintenance (#9), cookies and alternative player clients.
- Verifying the OpenPGP signature of the checksum file (known limitation, see the design).

## Constraints

- Every installation, update, source change and rollback requires an explicit user action. Nightly is never preselected.
- Maintenance and downloads do not run at the same time.
- A failed or cancelled operation in the managed channel leaves the previously active executable usable.
- winget operations are not transactional. After one fails, the application checks the tools again and reports the real state.
- Windows only. The overlaps with the pending `linux-desktop-support` Change are listed in the design and must be resolved in whichever Change is merged second.

## Acceptance Criteria

- With updates available, the notice appears once per session and never over an active download. "Later" changes nothing and lasts until the next start.
- The notice shows the last update error, if there was one.
- "Update now" never touches a package that winget reports as pinned, or any package if the pins cannot be read.
- The latest stable or nightly can be installed only after confirmation, and only if its SHA-256 matches. A mismatch, network failure or cancellation leaves the active yt-dlp unchanged.
- One action restores the source that was active before, without a network connection if its executable is still present.
- The return to winget is offered only when it does not lower the version, and it activates the winget copy even if another copy comes first in PATH. "Use the winget copy" in the advanced section follows the same rules.
- Every tool check verifies the SHA-256 of the active managed copy. If it was altered, including by a manual `yt-dlp -U`, downloads are blocked and the usable winget copy can be activated with one click.
- The path reported as active is the one used for readiness, impersonation discovery, metadata and downloads.
- Without opening the advanced section, the tool view shows only the notices and the "Try latest" and "Go back" actions.
- FFmpeg/ffprobe and Deno maintenance behaves as before, apart from the notice and the exclusion of pinned packages.

## Tests

- Unit tests with synthetic PATH folders, fake winget output and a fake process runner: resolution, origin, shadowing, pins (present, absent, unreadable, unexpected columns and longer ids) and return to winget.
- Version comparison table: stable against stable, and nightly against stable on the same and on different dates, plus unrecognized values. Age tests use a fixed clock.
- Managed channel tests against a local HTTP server: valid download, checksum mismatch, missing checksum entry, truncation, oversize, cancellation, unusable binary and interrupted activation. Also a file altered after activation. No test contacts GitHub or runs a real winget operation.
- GUI tests for the notice, the damaged copy dialog and the tool view, following the existing pattern.
- `ruff check .`, `ruff format --check .`, `python -m mypy`, `pytest -q` and the full CI, including the Windows executable jobs.
- Manual acceptance with the packaged executable on Windows: real stable and nightly installation, rollback, return to winget, a managed copy altered with `yt-dlp -U`, and a user pin. Runs from a development environment are not valid evidence for winget maintenance, because its yt-dlp can shadow the installed one.

## Definition of Done

Every Pull Request in the design is reviewed and merged by a human with a green `CI result`. The manual Windows acceptance is recorded in sanitized form, and the distributed documents describe the new connections and storage. Consolidating the deltas and archiving the Change happen in a final Pull Request, after acceptance, which also closes #14. Validating this Change does not approve its implementation.
