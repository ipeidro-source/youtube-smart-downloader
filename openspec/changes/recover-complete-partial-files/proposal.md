## Why

If a download stops after receiving the last byte of a file but before yt-dlp gives it its final name, every retry fails with "HTTP Error 416: Requested Range Not Satisfiable" ([#26](https://github.com/ipeidro-source/youtube-smart-downloader/issues/26)). The only way out is to delete hidden files by hand, and the message does not say so.

It needs a cancellation, a crash or a power loss at that moment, so it is rare, but the user cannot recover alone.

## What Changes

- When the server answers that there is nothing left to send for a partial file, the application recovers in the same attempt, without asking the user.
- It first requests only the end of the file again. If the server rejects that too, the partial file does not match the one of the server, so it is discarded and downloaded from the beginning.
- Incomplete partial files are still resumed as now.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- download-execution: adds the recovery of a complete partial file to "Cancellation and recovery".

## Impact

- `engine.py` and its tests. No new dependencies, settings, controls or report fields.
- `docs/status.md`, if it describes the limitation.

## Out of Scope

- Correcting yt-dlp, where the error comes from. If a later version solves it, this recovery is simply not used.
- Temporal ranges and media in parts, such as HLS, which are not resumed with this request.
- Checking the content of the partial files. As now, a resumed file is validated after assembly.

## Constraints

- Only partial files in the private work folder of that video can be shortened or deleted, never a finished track or a file of the user.
- The recovery is limited: each partial file is shortened once and discarded once per attempt. After that, the original error is reported.
- Cancellation and the treatment of HTTP 429 also apply during the recovery.

## Acceptance Criteria

- A retry with a complete partial file, of the video or of the audio, finishes without manual steps and requests only its end.
- A retry with a partial file larger than the one of the server finishes by downloading that file again.
- An incomplete partial file is resumed from its last byte.
- An HTTP 416 that remains after the recovery is reported, without an endless loop.

## Tests

- Unit: which files can be shortened or discarded, and the limit of attempts.
- Integration, with the real yt-dlp and a local server that answers 416 as the standard says: complete partial file of the video and of the audio, partial file that is too large, permanent 416, and the existing test of an incomplete one. With and without the division in blocks that YouTube formats use. CI runs them on Windows and Linux. No YouTube requests.
- Ruff, mypy, pytest and OpenSpec validation.
- Manual, on Windows: none needed. The moment of the failure is too short to provoke it by hand, and the interface does not change.

## Definition of Done

Code, tests and this Change independently reviewed, and `CI result` green. Consolidating the deltas and archiving the Change happen after acceptance.
