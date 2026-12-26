# Design

## Evidence

Checked on 2026-12-26 by downloading the published files:

| Tool | Release | Windows file | Download | Unpacked | Checksum file |
|---|---|---|---|---|---|
| yt-dlp | `2026.12.12` | `yt-dlp.exe` | about 23 MB | same file | `SHA2-256SUMS`, one line per file |
| Deno | `v2.9.10` | `deno-x86_64-pc-windows-msvc.zip` | 44 MB | 101 MB, one executable | One `.zip.sha256sum` per file, in PowerShell list format with an uppercase hash and a build path |
| FFmpeg shared | `latest`, branch 9.1 | `ffmpeg-n9.1-latest-win64-gpl-shared-9.1.zip` | 94 MB | about 200 MB without `ffplay` | `checksums.sha256`, one line per file |
| FFmpeg static | `latest`, branch 9.1 | `ffmpeg-n9.1-latest-win64-gpl-9.1.zip` | 206 MB | about 350 MB without `ffplay`, measured on a `master` build | same |

The yt-dlp size comes from #21. The hashes of the shared FFmpeg archive and of the Deno archive matched their published values.

From the upstream repositories:

- `BtbN/FFmpeg-Builds` builds `master` and the stable branches (8.1 and 9.1 at the time) every day into a dated `autobuild-YYYY-MM-DD-HH-MM` tag. It keeps the latest 14 and the last one of each month for two years. Its `latest` tag is rewritten by each build. The executable reports the stable version and the commits after it, such as `n9.1-63-g97bfcd7fe3-20261226`.
- `yt-dlp/FFmpeg-Builds` publishes only `master` builds. Its README states that no patches are currently applied, and yt-dlp describes them as equivalent to upstream FFmpeg.
- ffmpeg.org publishes no binaries. For Windows it links gyan.dev and BtbN.
- The release workflow of yt-dlp signs the checksum file with a key stored as a secret of the same GitHub repository.
- yt-dlp accepts `--ffmpeg-location` and `--js-runtimes deno:PATH`.

The GitHub API returns `tag_name`, `draft`, `prerelease` and `published_at` for the releases of the four repositories. The yt-dlp and Deno releases are marked immutable, so their files cannot change after publication; the FFmpeg ones are not.

## Decisions

### Sources

| Tool | Repository | Version |
|---|---|---|
| yt-dlp | `yt-dlp/yt-dlp`, or `yt-dlp/yt-dlp-nightly-builds` if chosen | Release tag |
| Deno | `denoland/deno` | Release tag |
| FFmpeg and ffprobe | `BtbN/FFmpeg-Builds`, newest stable branch, `win64-gpl-shared` | Stable version number and dated `autobuild` tag |

The maintainer chose stable FFmpeg builds. That rules out `yt-dlp/FFmpeg-Builds`, proposed in #21, because it has no stable ones. gyan.dev also publishes stable builds on GitHub, but no checksum file for them was confirmed. BtbN publishes one, and its layout and Linux builds also suit #9. The cost is trusting one more upstream.

A stable build is the tip of its release branch, so it can include fixes made after the numbered version. `master` files are never used.

The `latest` tag is not used: it does not identify a version, and its files can change between reading the checksum and downloading the archive.

FFmpeg and ffprobe are one unit: they are installed, checked and rolled back together.

### FFmpeg variant: shared

Both variants contain the same encoders. In the static one each executable carries its own copy of all the libraries. In the shared one the executables are small and use the DLL files next to them. Shared needs half the download and disk. Its cost is that the DLL files must stay with the executables, which the managed folder and its integrity check guarantee.

`ffplay` is not extracted, because the application does not use it.

### Trust: what the checksum proves

The checksum comes from the same release as the file. It detects corruption, truncation and a replaced file. It does **not** detect a compromised upstream account, because the attacker would publish a matching checksum.

| Measure | Effect | Decision |
|---|---|---|
| SHA-256 of the same release | Integrity | Required |
| Waiting period of three days | Gives time to find and withdraw a malicious or broken release. The only measure here that helps against a compromised account, and it covers all tools | Adopted |
| OpenPGP signature of yt-dlp | Little: the key is a secret of the same repository, so whoever controls its workflows can probably sign too. Needs a new dependency and does not cover Deno or FFmpeg | Rejected |
| GitHub attestations | Prove which repository and workflow built the file, not that the account is safe. Need a new dependency | Rejected |

The waiting period reduces the risk, it does not remove it. winget is not free of it either: its manifests are reviewed, but point to the same upstream files.

"Try latest" exists for every tool and ignores the waiting period, because its purpose is to get an urgent fix. It stays in the stable channel unless the user chose nightly for yt-dlp. It shows how long the release has been public and warns when that is less than three days.

### Discovery

The publication date is needed for the waiting period, and dated tags for FFmpeg, so discovery uses the public GitHub API (`api.github.com`) without an account. Only the release list of each managed tool is requested. The files still come from `github.com` and `release-assets.githubusercontent.com`, and redirects to any other origin are rejected.

- Candidate: the newest release of the channel, excluding drafts and, for stable channels, pre-releases, that has been public for at least three days. For FFmpeg, the newest dated tag that meets it, and inside it the highest stable branch.
- FFmpeg is announced only when its version number increases, for example from 9.1 to 9.1.1 or 9.2. Daily builds of the same version are not announced, but "Try latest" can install one.
- Reinstalling a damaged FFmpeg offers the newest eligible build and shows its version, because the dated tag of the damaged one may no longer exist upstream.
- Successful results are cached for six hours. Failures are retried at the next start and leave the state unknown.
- Tools that use an existing copy are not queried.
- The anonymous limit is 60 requests per hour and address. Three requests every six hours are far below it, and reaching it is a normal discovery failure.

### Storage

The folder stays `%LOCALAPPDATA%\YouTubeSmartDownloader\tools`, with one folder per tool and version. Each download (yt-dlp, Deno, FFmpeg with ffprobe) has its own state file, which records the chosen source, the previous one and the SHA-256 of **every** extracted file. Separate files keep a damaged record from affecting the other tools, and yt-dlp keeps the location of version 0.3, whose state is still read. Version 0.3 cannot read the new format: going back to it asks the user to choose yt-dlp again.

- Archives are extracted only after their checksum matches, to the folder of that version, which is not used until the state names it. Only the expected executables, DLL files and license are extracted; absolute paths, `..` and oversize entries reject the archive.
- A tool becomes active by replacing the state file atomically, after it has run and reported a version.
- When several tools are installed together, each one is activated on its own. If one fails, those already activated stay and the failure names the tool.
- The active and the previous versions are kept, which can reach about 700 MB for all tools. Older ones are deleted after a successful activation.

### Integrity in use

Every tool check compares each file with its recorded hash before running anything, and any unexpected file in the folder counts as altered, because Windows would load an added DLL and yt-dlp an added plugin. Only the files that Windows Explorer creates are ignored. This means hashing about 325 MB per check. It took 0.25 seconds in total on a Linux container; it must still be measured on Windows before PR 2 is accepted. If it delays startup noticeably, the tools are hashed in parallel; the check is not dropped.

### Absolute paths

All tools are resolved once per check and the engine receives their paths. yt-dlp gets `--ffmpeg-location` and `--js-runtimes deno:PATH`. This fixes #20: an update no longer depends on the PATH of the running process.

### winget: disabled, not deleted

The maintainer wants to be able to enable winget again. Its logic (installation, updates, catalog queries and pins) moves to one module behind a constant that is off in every build.

- While it is off, no winget process starts, and the interface shows no winget action or pin.
- Its tests run with the constant on, so the code does not decay unnoticed.
- Its requirements stay in the Specification, conditioned on that maintenance being enabled.
- Copies installed by winget are recognized by their location, without running winget, and can be used like any other existing copy.

The cost is code that nobody runs in production. If #9 or a later Change does not need it, removing it should be reconsidered.

Pins were also the way to hold back a version. While winget is off there is no equivalent: "Later" lasts until the next start.

### Migration

| Situation | Result |
|---|---|
| No usable copy of a tool | The application offers to download the missing ones |
| Usable existing copies | They stay active. The application offers the switch once, and it remains available in the tool view |
| yt-dlp already managed | It stays active and joins discovery |
| winget copy chosen explicitly in version 0.3 | It stays active |

Existing copies are never updated or removed by the application.

## Pull Request split

| PR | Scope | Depends on |
|---|---|---|
| 1 | Managed store for all tools, archives, integrity, absolute paths. Not offered in the interface yet | This Change approved |
| 2 | Discovery, waiting period, FFmpeg version rule, dialogs, tool view, migration, winget disabled and distributed documents | PR 1 |
| 3 | Consolidate the deltas, archive the Change and close #21 and #20 | PR 2 accepted |

PR 2 changes the channel in one step, so that no release mixes both.

## Risks

| Risk | Response |
|---|---|
| Upstream account compromised | Waiting period, confirmation and rollback. Residual risk accepted by the maintainer when approving this Change |
| Antivirus blocks or removes a file | Handled as a damaged copy |
| Upstream renames a file or changes its checksum format | Installation fails with an explanation; the active copy stays |
| GitHub unavailable or limiting requests | State unknown; working tools remain usable |
| An FFmpeg build has a regression | Stable branches only; one action goes back |
| yt-dlp needs a newer FFmpeg or Deno sooner | "Try latest" installs it without waiting |

## Overlap with #9

The unmerged Linux Change also requires resolved executables and app-managed tools. The one merged second must adapt. Asset names, archive type and executable names are kept in one table per platform, so that adding Linux does not change the mechanism.
