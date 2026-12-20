# Technical Architecture

## Scope and stack

Local Windows desktop acquisition application, with no backend, accounts, application database or telemetry. Media assembly/conversion is limited to producing the requested download; general-purpose media editing belongs to other tools such as MediaTrack Forge. Python 3.11+, CustomTkinter/Tkinter, setuptools/pip, yt-dlp, FFmpeg/ffprobe, Deno, winget, pytest, Ruff, mypy, PyInstaller and GitHub Actions. Linux is a secondary shared-logic testing environment, not a supported desktop distribution.

## Modules

| Module | Responsibility |
|---|---|
| app.py | GUI and worker/event coordination |
| language_picker.py | Searchable language controls |
| languages.py | Language names and container tags |
| inputs.py | Source classification and TXT validation |
| requests.py | Download requests and temporal ranges |
| core.py | Preferences, format and track planning |
| engine.py | Metadata, acquisition, assembly and validation |
| subtitles.py | Cue clipping and timestamp adjustment |
| processes.py | External process execution and cancellation |
| storage.py | Atomic local persistence and output publication |
| settings.py | Preference normalization and migration |
| yt_dlp_source.py | Chosen yt-dlp source, state file, integrity and retention of managed copies |
| managed_yt_dlp.py | Official yt-dlp releases from GitHub, verification, activation and rollback |
| dialogs.py | Native dialogs that report whether one is open |
| tools.py | Active yt-dlp resolution, tool probing, impersonation and maintenance |
| tool_updates.py | winget pins, pending and confirmed updates, last update error |
| tools_view.py | Update notice, tool window and damaged copy dialog |
| about.py / release_metadata.py | Identity, notices and build metadata |

All modules reside under `src/youtube_smart_downloader/`. Pure planning is independent of GUI/network operations.

## Execution

Validate inputs/preferences, resolve source queue, inspect metadata, determine ranges and archive eligibility, plan independent video/audio and available subtitles, acquire selected media, assemble, validate staged result, publish without overwriting, record archive and report. Recoverable work can remain after failures. Individual failures are distinguished from session failures. GUI uses Tk event loop and worker events; each download engine has its own cancellation event. External process termination is managed by the process runner. Concurrent writers to one destination are not coordinated by an interprocess archive lock.

## Media policy

Current output requires independent video and audio streams, assembled into MKV or MP4. Compatible streams are copied where applicable; conversion supports the requested container. ffprobe verifies structure, not speech, complete decoding or universal playback. Subtitle tracks are embedded. See Specifications for observable rules.

## Persistence

`%APPDATA%/YouTubeSmartDownloader/settings.json` stores normalized preferences; `tool-updates.json` stores update discovery cache (six hours) and `tool-update-errors.json` the last failed update of each package. `%LOCALAPPDATA%/YouTubeSmartDownloader/tools/yt-dlp/` contains `state.json` (chosen and previous yt-dlp source, SHA-256 of each managed copy) and one folder per channel and version. An unreadable state blocks downloads until the user chooses, instead of falling back to PATH. Destination contains `.ytsd-work/` (partial work/metadata), `.ytsd-archive.txt` (whole-video identities), `.ytsd-clips.txt` (ranges), `.ytsd-reports/` (sessions), and `download-report.json` (latest report). Report schema 3. Archives do not distinguish output variants. No application database. Local writes use temporary files and replacement for each report or archive; media publication and archive update are separate operations.

## Tools and distribution

External tools are not bundled. Local probes and confirmed winget maintenance; discovery may contact external services. Each tool check resolves yt-dlp to one absolute path, which readiness, impersonation, metadata and downloads share and which stays fixed during a job. The source chosen by the user (none, winget or app-managed) takes precedence over PATH, which is never modified. "Try latest" resolves the tag from the redirect of the latest release page, downloads the executable and its checksums from that tag, only over HTTPS and allowed hosts, and activates it by replacing the state file after the SHA-256 and the reported version match. Every tool check verifies the SHA-256 of the active managed copy before running it; a damaged copy blocks downloads and the user chooses the replacement. The active and previous copies are kept. Other yt-dlp copies in PATH are listed with their origin, and the interface warns when the active one hides the winget copy. `winget pin list` is read after each discovery and again before updating, never from the cache; pinned packages are excluded and nothing is updated if the pins are unknown. Global yt-dlp configuration is ignored. Impersonation uses installed tool profiles, not personal profiles. Synthetic local HTTP media tests avoid YouTube; Windows GUI and packaged startup require Windows. CI tests Windows Python 3.11–3.13 and Ubuntu 24.04 Python 3.12; builds portable PyInstaller executable and verifies metadata, notices, startup and packaging. Releases require matching version tag and main ancestry.

## SDD boundary

OpenSpec holds observable behavior and proposed deltas. The external development platform manages project registration, immutable Git references and agent execution. The downloader does not depend on its database or orchestrator. Use the approved standalone OpenSpec 1.15.0 distribution from the platform; it is not an application runtime dependency. The schema/configuration in this repository is copied from the approved platform baseline.


## CI validation

The CI workflow remains subscribed to every pull request, pushes to main, manual runs and reusable calls. `changes` runs standard-library policy regression tests before emitting a plan. It checks full Git history, uses the PR merge base against the PR head (or push before/after), and reads a NUL-delimited diff with rename detection disabled so both rename paths are classified. Added, modified and deleted paths share the same conservative rules. Empty comparisons, missing commits, shallow history, invalid events or detection errors require full validation. If the detection job itself fails, full downstream validation is attempted and the final gate fails.

| Changes / invocation | Policy tests | OpenSpec | Four test environments | Windows executable, startup and packaging |
|---|---|---|---|---|
| Only README.md, AGENTS.md, docs/architecture.md, docs/project-status.md, docs/LIMITATIONS.md | Yes | No | No | No |
| Only recognized OpenSpec documents (approved config/schema/templates, capability spec.md, Change proposal/design/tasks/.openspec.yaml and delta specs, including archives) | Yes | Yes | No | No |
| General documents plus openspec/ | Yes | Yes | No | No |
| LICENSE, docs/PRIVACY.md, docs/THIRD_PARTY.md, docs/UNINSTALL.md | Yes | Yes | Yes | Yes |
| Source, tests, scripts, dependencies, workflows, assets or any unlisted file | Yes | Yes | Yes | Yes |
| Mixed with any full-validation path, detection uncertainty or empty comparison | Yes | Yes | Yes | Yes |
| Manual, reusable (including release), tags or unsupported event | Yes | Yes | Yes | Yes |

README.md is an explicit exception: setuptools reads it as package description, but the Windows build consumes notices from LICENSE and docs/{PRIVACY,THIRD_PARTY,UNINSTALL}. Changes to README prose do not affect runtime or the portable release contract. No blanket docs/, openspec/ or Markdown extension exemption exists. Unrecognized files even inside openspec/ require full CI; recognized documentary paths are explicit contract files or the standard capability/Change layouts. Reusable calls are recognized by the presence of the declared input context, even if a caller supplies `full-validation: false`; they always run fully.

The `CI result` job runs with `always()` after all jobs. It requires successful detection, valid plan outputs and success from every required job. A required failure, cancellation, missing result or skip fails the gate. Optional jobs may succeed or be skipped; optional failures/cancellations also fail. Matrix fail-fast remains disabled, preserving all four environment results. The release workflow and `windows-artifact-id` output are unchanged; a failed OpenSpec or final gate prevents the reusable workflow from succeeding and blocks publication.

OpenSpec installation copies only the standalone installer, version and SHA-256 pin from AI-Development-platform commit `91254f3a6555d95f314a892b97604cbc1180dc5a`. The public Fission-AI/OpenSpec release asset is downloaded over HTTPS; no platform credentials, global CLI or alternate distribution are used. The installer verifies checksum before execution and exact version. `scripts/validate_openspec.py` rechecks both and invokes the executable by absolute path with telemetry disabled. It validates `platform-minimal`, consolidated specs with strict JSON validation, and `validate --changes --strict --json --no-interactive` only if active change directories exist. It never applies or archives Changes.

`tools/openspec/platform-contract.json` records the four approved config/schema/template Git blob identities from that same immutable platform baseline. Validation requires identical file membership and content (normalizing checkout CRLF); schema/config/template drift fails, even if the CLI accepts its syntax. Approved platform contract changes require explicit review and a corresponding manifest/provenance update. There is no runtime dependency on the private platform repository.

Existing Actions versions remain pinned: checkout 7.0.1, setup-python 7.1.0, upload-artifact 7.0.2, download-artifact 8.0.2 and softprops/action-gh-release 3.0.4. Their published action.yml files all declare Node.js 24. Ubuntu remains 24.04. CI pins Windows Server 2025 instead of the moving windows-latest alias; the [runner image support table](https://github.com/actions/runner-images#available-images) confirms windows-2025 is available. The release publisher retains its existing runner to avoid unrelated publication changes.

### Branch protection transition

Read on 2026-12-06: active repository ruleset [Protect main branch](https://github.com/ipeidro-source/youtube-smart-downloader/rules/27265192) requires `test (windows-latest, 3.11)`, `test (windows-latest, 3.12)`, `test (windows-latest, 3.13)`, `test (ubuntu-24.04, 3.12)` and `windows-executable`, from GitHub Actions (integration 15368). It also prevents deletion/force-push and requires a PR. The integration could read this ruleset; legacy branch-protection inspection returned HTTP 403, so additional legacy requirements could not be excluded. No remote protection changes are part of this PR.

Safe maintainer sequence, requiring separate authorization:

1. Run this infrastructure PR's full CI and inspect the new Windows 2025 matrix, OpenSpec, artifact and `CI result` results. A workflow change always forces the full plan.
2. Before removing any existing requirement, add `CI result` from GitHub Actions as a required check after it has appeared successfully on this PR. Retain all other protection rules. Verify any legacy protection separately with administrator access.
3. While `CI result` is required, remove the five old required contexts in the same controlled transition. The old Windows names will not appear with the explicit runner pin; documentation-only PRs also intentionally skip matrix/build jobs. Keeping them required would block valid PRs or rely on GitHub accepting skipped checks without evaluating the plan.
4. Confirm the full PR gate, obtain human review and merge manually. Then verify a general-doc-only PR runs just changes/result and an OpenSpec-only PR also runs OpenSpec. Manual/reusable/release invocation must still run everything. Keep this PR unmerged if the protection transition has not been authorized and verified.

Linux checks do not establish Windows GUI/build correctness. Syntax validation and policy tests supplement actual hosted runner evidence; historical CI runs are not evidence for the new workflow.
