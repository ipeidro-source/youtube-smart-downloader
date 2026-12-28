## Why

When a video or audio is downloaded in parts, as HLS is, and one of them cannot be obtained, the video is published with a gap and without any warning ([#73](https://github.com/ipeidro-source/youtube-smart-downloader/issues/73)). The duration of the file does not change, so the current check does not detect it, and the archive records it as correct.

It is unlikely, because a direct format is preferred to HLS, but the user gets a damaged file and does not know it.

## What Changes

- A video that loses a part of its video or audio fails with a reason that says so. It is neither published nor archived.
- This applies to whole videos and to temporal ranges.
- When a whole video is retried, the parts already downloaded are reused. A range is downloaded again from the beginning.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- media-download: adds the requirement that the acquired media has all its parts.

## Impact

- `core.py` (yt-dlp arguments), `engine.py` (detection in ranges and reason of the failure), and their tests. No new dependencies, settings, controls or report fields.
- `docs/usage.md` and `docs/status.md`.
- Some downloads that used to finish with a gap will now fail.

## Out of Scope

- Publishing the damaged video with a warning, or completing it with another format.
- More attempts than the ones that yt-dlp and FFmpeg already make for each part.
- Finding gaps in files that are already published.
- Parts that the server delivers with damaged content.
- Subtitles, which already behave this way and are published as missing.

## Constraints

- The reason reaches the interface and the local reports, so it must not include private paths or media URLs.
- An HTTP 429 in a part keeps its current treatment: wait and one retry.
- In a range, the detection depends on a message of FFmpeg. See `design.md`.

## Acceptance Criteria

- A whole video that loses a part, of the video or of the audio, fails with a reason that says that a part is missing.
- A range that loses a part fails in the same way.
- In both cases nothing is published or archived, and the other entries of a queue are processed.
- When the part is available again, a retry publishes the complete video. For a whole video, the parts already downloaded are not requested again.
- A download that loses no part does not change.

## Tests

- Unit: arguments of yt-dlp, recognition of the FFmpeg message, and the reason without paths or URLs.
- Integration, with the real yt-dlp and FFmpeg and a local server: a part answered with 404 in a whole video and in a range, a part lost in the audio, and the retry when the part is available again. CI runs them on Windows and Linux. No YouTube requests.
- Ruff, mypy, pytest and OpenSpec validation.
- Manual, on Windows: none needed. The failure cannot be provoked with YouTube, and the interface does not change.

## Definition of Done

Code, tests and this Change independently reviewed, and `CI result` green. Consolidating the deltas and archiving the Change happen after acceptance.
