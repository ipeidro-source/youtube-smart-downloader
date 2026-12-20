# Design

## Evidence

Checked on DEV-01 on 2026-12-20 with read-only queries (winget 1.30.320):

- `winget show --versions` lists yt-dlp catalog versions, newest first.
- The yt-dlp in the development virtual environment is ahead of the winget copy in PATH, as reported in #14.
- According to its help, `winget install` tries to upgrade when the package is already installed, and `--force` performs a direct install.
- According to its help, a normal pin does not stop `winget upgrade` when the package is named explicitly. The application names it explicitly.
- The latest stable and nightly releases both publish `yt-dlp.exe` and `SHA2-256SUMS`. Nightlies come from the separate official repository `yt-dlp/yt-dlp-nightly-builds`.

Not tested, because it would modify the installation: a real downgrade, pin or reinstall.

## Decisions

### One resolved yt-dlp

`tools.py` resolves yt-dlp once and the rest of the application receives the absolute path. Today `probe()` uses `shutil.which`, while the engine and the impersonation query launch the bare name, so Windows may resolve it differently.

Order: the managed executable if the user activated it, otherwise the first copy in PATH. PATH itself is never modified. The path stays fixed during a download session.

If the active managed executable is missing or damaged, downloads are blocked and the user chooses between rollback, reinstallation and the PATH copy. Falling back silently would hide a version change.

### Origin

| Origin | Condition |
|---|---|
| App-managed | Inside the managed folder and recorded in its state file |
| winget | Inside the winget package folder for `yt-dlp.yt-dlp`, after resolving links (current rule) |
| Other PATH copy | Anything else, such as a virtual environment, pip or a manual copy |

All copies in PATH are listed, and entries that resolve to the same file count once. When the winget copy is not the active one, winget is still queried for it. Otherwise the DEV-01 case would show no notice at all.

### winget versions and holds

- Versions come from the exact package in the `winget` source and are passed back only if they appear in that list.
- The application records the installed version before each change. Rollback reinstalls that version with the same mechanism.
- Choosing a version older than the latest offers to hold it, enabled by default. The hold is a normal winget pin, which also protects against `winget upgrade --all`. The application must respect the hold itself, because its own explicit upgrade would bypass the pin.
- Choosing the latest version, or releasing the hold, removes only a pin created by the application. If the user already had a pin, the application shows it and does not replace it.
- To verify on Windows before implementing: the exact downgrade arguments (`--version` with or without `--force`), and whether `winget list` still reports the available version of a pinned package.

### Managed channel

- **Source.** Only `yt-dlp/yt-dlp` (stable) and `yt-dlp/yt-dlp-nightly-builds` (nightly), over HTTPS including redirects. The release tag is resolved first, and both files are downloaded from that tag so that they cannot belong to different releases.
- **Consent.** Choosing a channel queries GitHub. A confirmation then shows channel, version, source and destination before the executable is downloaded.
- **Verification.** Download to a temporary file in the managed folder with a size limit, timeouts and cancellation. Compare the SHA-256 with the exact `yt-dlp.exe` entry. Only then run `--version` and compare it with the release tag.
- **Location.** `%LOCALAPPDATA%\YouTubeSmartDownloader\tools\yt-dlp\`, with one folder per channel and version. The files are too large for the roaming `%APPDATA%`, and separate folders avoid replacing an executable that is in use.
- **Activation.** An atomic replacement of the state file, which records the active source, the previous source and the SHA-256 of each managed file. The hash is checked again before activating a kept version.
- **Retention.** The active and the previous managed versions are kept. Older ones are deleted only after a successful activation.
- **Rollback.** Returns to the previous source, which can be another managed version or the PATH copy. The replaced source becomes the previous one, so the action can be undone.
- **HTTP client.** Python standard library, so no new dependency.

**Limitation.** The checksum file comes from the same release as the executable. It detects corruption and partial tampering, but not a compromised upstream account. Upstream also publishes an OpenPGP signature; checking it would need a new dependency or tool and is left out.

### Update notice

- Shown once per session, when discovery finishes and no download or maintenance is running.
- It lists updates that change the executable in use. If winget has an update for a yt-dlp copy that is not active, the notice says so and does not present it as a fix.
- "Later" closes it until the next start. Held versions do not trigger it, but the tool view still shows the newer version.
- "Update now" counts as the confirmation, since the dialog names every package and version.

## Pull Request split

One Change and five Pull Requests: four for implementation and one to close, in this order. Each one works by itself and passes the full CI.

| PR | Scope | Covers | Depends on |
|---|---|---|---|
| 1 | Resolve yt-dlp once, use that path everywhere, show origin and warn about shadowed copies | Point 4 | This Change approved |
| 2 | Update notice | Point 1 | PR 1, to know what an update would really change |
| 3 | winget version selector, hold and rollback | Point 2 | PR 1 |
| 4 | Managed channel, rollback, hint wording, and privacy, third-party and uninstall documents | Point 3 | PR 1 |
| 5 | Consolidate the deltas and archive the Change | — | PR 1–4 accepted |

PR 2, 3 and 4 do not depend on each other, but all touch `app.py` and `tools.py`, so doing them in sequence avoids conflicts. If a fix for a broken player is urgent, PR 4 can go right after PR 1. PR 4 carries the most risk and should not be mixed with the others.

Until PR 5, the consolidated Specifications do not include behavior that is already in main. Releases should wait for PR 5, or state which parts they include.

## Relation to other work

- `linux-desktop-support` (unmerged branch, #9) also proposes a single resolved path and managed tools. PR 1 should leave a boundary it can reuse, without adding a provider abstraction now.
- #11 (Windows cancellation test failing only in the full suite) can affect the CI of these Pull Requests. It is not addressed here.

## Risks

| Risk | Response |
|---|---|
| A nightly contains a regression | Never preselected; rollback always available |
| Antivirus removes or blocks the executable | Reported as unusable; the user chooses rollback or another source |
| winget output format or behavior changes | Unrecognized output disables the selector and leaves the state unknown |
| The previous version is no longer in the catalog | Rollback reports it and changes nothing |
| GitHub is unavailable or limits requests | The action fails with a clear message; the active yt-dlp does not change |
