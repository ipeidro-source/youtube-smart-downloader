## Why

winget is the only maintenance channel for FFmpeg/ffprobe and Deno, and the default one for yt-dlp. [Issue #21](https://github.com/ipeidro-source/youtube-smart-downloader/issues/21) records its costs:

- Its catalog can lag behind yt-dlp by weeks, while a YouTube player change breaks downloads within days.
- It brings in pins, shadowed copies, PATH changes and elevation. After an FFmpeg update the running application can report the tool as missing ([#20](https://github.com/ipeidro-source/youtube-smart-downloader/issues/20)).
- It does not exist on Linux, which [#9](https://github.com/ipeidro-source/youtube-smart-downloader/issues/9) needs.

The application already downloads yt-dlp from GitHub on request. This Change extends that mechanism to every tool and makes it the default.

## What Changes

1. **One channel.** yt-dlp and Deno are downloaded from their official GitHub releases, and FFmpeg/ffprobe from the stable builds of `BtbN/FFmpeg-Builds`, which ffmpeg.org links for Windows. They are checked against the published SHA-256, stored in an app-managed folder and run by absolute path.
2. **Discovery on GitHub.** At startup, with the existing six-hour cache, the application looks for newer releases of the managed tools. Every download still needs confirmation.
3. **Stable releases with a waiting period.** Maintenance offers only stable releases that have been public for at least three days, so that a malicious or broken one can be found and withdrawn first.
4. **"Try latest" for every tool.** An explicit action installs the latest stable release without waiting, after showing how long it has been public. Nightly remains an advanced option of yt-dlp only.
5. **Rollback for every tool.** The active and the previous version are kept.
6. **Migration by consent.** Existing copies, including those installed by winget, keep working until the user accepts the switch.
7. **winget is disabled, not deleted.** Its installation, update and pin logic stays in the code base, tested but inactive, so that a later Change can enable it again. **BREAKING**: the application no longer updates copies installed by winget.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tool-management`: managed installation, integrity and rollback cover every tool; adds release discovery, the waiting period, the FFmpeg version rule, the switch to managed tools and the inactive state of winget maintenance.
- `desktop-interface`: the update notice, the damaged copy dialog and the tool view cover every managed tool; adds the offers to download missing tools and to switch.

## Impact

- `managed_tools.py`, `tool_source.py`: generalized to all tools, including archives with several files.
- `tool_releases.py`, `tool_updates.py`: discovery through GitHub.
- `winget.py`: winget logic isolated behind a constant that is off.
- `engine.py`: runs every tool by absolute path and passes the FFmpeg and Deno locations to yt-dlp.
- `app.py`, `tools_view.py`: dialogs and tool view.
- Local storage: the managed folder holds all tools. The state written by version 0.3 is still read.
- Distributed documents: `docs/PRIVACY.md` (GitHub is contacted at startup), `docs/THIRD_PARTY.md` (GPL terms of the FFmpeg builds) and `docs/UNINSTALL.md`. Also `README.md`, `docs/architecture.md` and `docs/status.md`.
- No new runtime dependency.

The technical decisions, evidence and proposed Pull Requests are in [design.md](design.md).

## Out of Scope

- Linux and macOS (#9). The design must not prevent them, but this Change neither implements nor accepts them.
- A user setting to turn winget maintenance on. Enabling it again needs its own Change.
- Verifying the OpenPGP signature of yt-dlp or GitHub attestations; see the design.
- Installing or updating any tool without confirmation, and choosing an arbitrary version.
- Bundling tools in the application release.
- Changing PATH, or updating or removing copies that the application did not download.
- An opt-out for startup discovery, which does not exist today either.

## Constraints

- Every download, update, switch and rollback needs an explicit user action. Nightly is never preselected.
- A failed or cancelled operation leaves the active copy of every tool usable.
- Maintenance and media downloads never run at the same time.
- Python standard library only. Windows x64 only.
- A checksum is described as proof of integrity, never of authorship.

## Acceptance Criteria

- On a computer without any tool and without winget, the user can install all of them from the application with one confirmation and then download a video, without a restart, elevation or PATH changes.
- With working winget or PATH copies, nothing changes until the user accepts the switch.
- A release that has been public for less than three days is not offered by maintenance. "Try latest" can install it, for any of the tools, after showing its age.
- FFmpeg is offered when its stable version number increases, not for each daily build.
- A checksum mismatch, a missing checksum, an unexpected archive, a network failure or a cancellation leaves every active tool unchanged.
- A managed file changed, removed or added after installation blocks downloads, and is not executed.
- Each tool can go back to its previous source with one action and without a network connection.
- The application starts no winget process. The tests of the winget logic still run and pass.
- After an FFmpeg update the missing tool dialog does not appear (#20).

## Tests

- Unit tests against a local HTTP server: discovery, cache, waiting period at its limit, checksum formats of the three projects, truncation, oversize, cancellation and rate limiting. No test contacts GitHub.
- Archive tests: path traversal, missing or unexpected entries, oversize content.
- Store tests: multi-file integrity, rollback per tool, state from version 0.3 and unreadable state.
- Command tests: every tool is started by absolute path with an empty PATH, and yt-dlp receives the FFmpeg and Deno locations.
- A test proves that no winget process starts while its maintenance is disabled. The existing winget tests run with it enabled.
- GUI tests for the new and changed dialogs.
- The canonical commands in `docs/development.md` and the full CI, including the Windows executable jobs.
- Manual acceptance with the packaged executable on Windows: installation without tools, switch from winget copies, an FFmpeg update, rollback and an altered copy.

## Definition of Done

Every Pull Request in the design is reviewed and merged by a human with a green `CI result`. The manual Windows acceptance is recorded in sanitized form and the distributed documents describe the new connections and storage. A final Pull Request consolidates the deltas, archives the Change and closes #21 and #20. Validating this Change does not approve its implementation.
