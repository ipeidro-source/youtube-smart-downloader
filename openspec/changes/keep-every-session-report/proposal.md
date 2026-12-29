## Why

`download-report.json` only has the last session ([#91](https://github.com/ipeidro-source/youtube-smart-downloader/issues/91)). A user who downloads a video, then its audio and then its subtitles finds only the last report, and believes that the others are lost. They are kept in `.ytsd-reports/`, but nothing in the visible files says so.

The owner asked that reports are not overwritten, with several files or with one that grows. How to do it is a proposal.

## What Changes

- **One visible folder:** every session saves its own report in `download-reports`, inside the destination folder.
- **Name:** `download-report 2026-12-29 09-15-30.json`, with the local date and time of the start.
- **Only one copy:** `download-report.json` and `.ytsd-reports/` are no longer written, neither in the destination nor in the subfolder of the source.
- **Earlier reports:** the ones that already exist are neither changed nor deleted.

## Proposals for the owner

Approving this Change approves them. The alternatives are in `design.md`.

| Subject | Proposal |
|---|---|
| Place | A visible folder, not loose files next to the videos |
| Name | Date and time, not a number |
| Copy in the subfolder of the source | Removed. The summary says where the report is |
| `download-report.json` that already exists | It stays as it is, with the last session of the earlier version |

## Capabilities

### Modified Capabilities

- output-management: one visible report for each session, without a copy of the last one.

## Impact

- `storage.py`, `engine.py` and their tests. No new dependencies or settings.
- The content of the report does not change, except its own path.
- `docs/product-requirements.md` changes together with this proposal. The implementation updates `docs/usage.md`, `docs/UNINSTALL.md` and, if they mention these files, `docs/PRIVACY.md`, `docs/architecture.md` and `docs/status.md`.
- A tool that reads `download-report.json` finds only the old one.

## Out of Scope

- Changing the content of the report.
- A viewer of reports, or a button that opens the folder.
- Deleting or moving old reports.

## Constraints

- No existing file is overwritten, also if two sessions start in the same second.
- The report on disk is still updated after each video, completely or not at all.
- A report that cannot be written is still an error of the session.

## Acceptance Criteria

- After three sessions in the same folder, the three reports are in `download-reports` and the first two have not changed.
- During a list, the report on disk already includes each finished video.
- The summary, and the log after a cancellation or an error, show the path of that report.
- With a subfolder for the source, there is one report and it is in the destination.
- `.ytsd-reports` and `download-report.json` of an earlier version do not change.

## Tests

- **Unit:** name with a fixed clock, two sessions in the same second, subfolder, report after each video, cancelled and failed sessions, old files without changes, and a folder that cannot be written.
- Ruff, mypy, pytest and OpenSpec validation.
- **Manual, on Windows:** two downloads to one folder and a look at the names, together with the check of `choose-audio-quality`.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the manual check accepted by the owner. Consolidating the deltas and archiving the Change happen after acceptance.
