## Why

When the installed yt-dlp cannot solve the JavaScript challenge of YouTube's current player, every web format loses its URL and yt-dlp ends with a generic error such as "This video is not available". The video plays normally in a browser, so the message points users at the wrong cause. The real signal (a failed player challenge) is only visible as earlier warnings that the application hides during metadata extraction. Reproduced on DEV-01 with yt-dlp stable 2026.10.26 (challenge solver 0.8.0); the same video downloaded correctly with a newer yt-dlp build (solver 0.9.0).

## What Changes

- Detect yt-dlp warnings that report a failed YouTube player challenge during any yt-dlp run (metadata extraction and download).
- When such a run fails, report an actionable message first (outdated yt-dlp versus current YouTube player; use Update tools and retry; winget may lag), followed by the original yt-dlp error.
- Runs that succeed despite challenge warnings and failures without challenge warnings keep their current behavior and messages.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- download-execution: adds actionable diagnosis of acquisition failures caused by an outdated extractor.

## Impact

`core.py` (pure detection helper and message), `engine.py` (yt-dlp run wrapper), unit tests. No new dependencies, settings or GUI controls.

## Out of Scope

- Changing how tools are installed or updated, update channels (stable/nightly), pinning or rollback. Tracked separately.
- Cookies, alternative player clients or other extractor arguments.
- Localizing messages.

## Constraints

- Detection relies on yt-dlp output text, which can change between versions; unmatched output falls back to the original error.
- Metadata runs must keep not writing yt-dlp lines to the status bar.

## Acceptance Criteria

- A failed yt-dlp run preceded by a player-challenge failure warning produces an error whose text starts with the actionable explanation and contains the original yt-dlp error.
- A failed run without such warnings produces exactly the previous error.
- A successful run with such warnings succeeds unchanged.

## Tests

Unit tests for the detection helper with sanitized yt-dlp lines and for the engine run wrapper with a fake process runner (metadata and download modes). Ruff, mypy and pytest; Windows runner jobs in CI.

## Definition of Done

Code, tests and this Change reviewed and merged by a human; CI result green. Consolidating the delta into `openspec/specs/download-execution/spec.md` and archiving the Change happen after acceptance.
