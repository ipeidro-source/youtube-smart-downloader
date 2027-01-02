## Why

On Linux and macOS, the application cannot download the tools that it needs: if one is missing, downloads stay blocked. This Change brings there what already works on Windows ([#125](https://github.com/ipeidro-source/youtube-smart-downloader/issues/125), part of [#9](https://github.com/ipeidro-source/youtube-smart-downloader/issues/9)).

## Decided by the owner

- Tools come only from GitHub. winget stays only on Windows, without an alternative.
- If no FFmpeg for macOS is suitable, macOS stops, the owner decides and Linux continues. [#123](https://github.com/ipeidro-source/youtube-smart-downloader/issues/123) compares the sources.

## What Changes

- yt-dlp, Deno, FFmpeg and ffprobe are downloaded, verified, updated and restored on Linux x64 and macOS arm64 with the same rules, windows and confirmations as on Windows.
- On other computers, such as Linux on ARM, the application uses the working copies in PATH and explains why it cannot download them.
- Windows keeps its files, its copies and its behavior. Only the address of FFmpeg is updated.

## Proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| **FFmpeg for macOS: who publishes it** | [`jauderho/ffmpeg4apple`](https://github.com/jauderho/ffmpeg4apple). **It is a personal repository, created in July 2026 and with very little use.** The SHA-256 is published by the same account, so it does not protect if that account is compromised. Only immutable releases are used, and the waiting period of three days also applies |
| **FFmpeg for macOS: version of the system** | **It declares macOS 26 as its minimum.** On an earlier one, the application still offers it and tests it before using it. If it does not work, it says so, and the user needs another FFmpeg in PATH. It works on macOS 15.8, but versions earlier than 26 are not supported |
| FFmpeg for Linux | The static variant of BtbN, with everything inside the two programs, instead of the one with separate libraries used on Windows. The download is 65 MB instead of 55 MB, but it is simpler and safer to extract |
| **FFmpeg for Linux and Windows: new address** | GitHub redirects `BtbN/FFmpeg-Builds` to `FFmpeg-Builds/FFmpeg-Builds`, **and there is no confirmation by BtbN of who controls that organization**. A change merged in [mpv](https://github.com/mpv-player/mpv/pull/18791) says that the project moved to its own one, which is a sign in favor and not a proof. The application would use the new address, which is where the files already come from, also on Windows, so the confirmation shows the real origin |
| Homebrew on macOS | An application opened from Finder does not see the tools installed with Homebrew. They are not looked for: the application offers its own download |

## Capabilities

### Modified Capabilities

- tool-management: files for each system, and computers for which there are none.

## Impact

- `tool_source.py`, `tool_releases.py`, `managed_tools.py`, `tools.py`, `app.py` and their tests. No new dependencies: Python reads `tar.xz` and `tar.gz`.
- The implementation updates `docs/PRIVACY.md`, `docs/THIRD_PARTY.md`, `docs/architecture.md`, `docs/product-requirements.md` and `docs/status.md` in what it changes.

## Out of Scope

- Package managers, such as APT or Homebrew.
- Linux on ARM, Linux without glibc, Intel Macs and downloads for Windows on ARM.
- Changes in the waiting period, the channels or the windows of the tools.

## Constraints

- It starts after #124, which decides the folders.
- A download is never run before its SHA-256 matches.
- The state file of the Windows copies does not change.

## Acceptance Criteria

- On Ubuntu 24.04 x64 and macOS arm64, without any tool, one confirmed step leaves the four tools working.
- Update, return to the previous copy, damaged copy, cancellation and checksum failure behave as on Windows.
- yt-dlp uses the FFmpeg and Deno of the application, also if PATH has others or none.
- On an architecture without files, four working copies in PATH allow downloads, and a missing one is explained.
- On the three systems, FFmpeg started by yt-dlp downloads a temporal range over HTTPS, and a server with a certificate that is not valid is rejected.
- The managed copies of version 0.5.0 on Windows are used without downloading them again.

## Tests

- **Unit**, with synthetic archives and a local server, for the three systems: file chosen for each system and architecture; checksums in each published format; ZIP, `tar.xz` and `tar.gz`; releases of FFmpeg for macOS that are not immutable or not in order; missing, repeated, linked and special files, paths outside the folder and sizes over the limit; permissions; state of version 0.5.0; computer without files.
- **Integration, on the three systems**, with the FFmpeg that the application downloads and a local server, without YouTube: reading over HTTPS and a temporal range started by yt-dlp, with a certificate in which the test trusts and with another one that has to be rejected. The current tests only use HTTP.
- **CI, on Linux and macOS:** the real download, verification and first run of each tool from GitHub, outside the tests that decide whether a Pull Request passes if the network makes them unstable, and always before the acceptance of this Change.
- Ruff, mypy, pytest and OpenSpec validation on the three systems.
- **Manual, by the owner:** once, with the complete version, on WSL and Windows.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the Change consolidated in the Pull Request of #125. The manual test of the version is done before the release.
