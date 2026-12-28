## Why

When a video or audio is downloaded in parts, as in HLS or DASH, and one of them cannot be obtained, the video is published with a gap and without any warning ([#73](https://github.com/ipeidro-source/youtube-smart-downloader/issues/73)). The duration of the file does not change, so the current check does not detect it, and the archive records it as correct.

It is unlikely, because a direct format is preferred to HLS, but the user gets a damaged file and does not know it.

## What Changes

- A video that loses a part of its video or audio fails with a reason that says so. It is neither published nor archived.
- This applies to whole videos and to temporal ranges. In a range, a part that FFmpeg reports as incomplete also counts as lost.
- When a whole video is retried, the parts already downloaded are reused. A range is downloaded again from the beginning.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- media-download: adds the requirement that the acquired media has all its parts.

## Impact

- `core.py` (yt-dlp arguments), `engine.py` (detection in ranges and reason of the failure), and their tests. No new dependencies, settings, controls or report fields.
- `docs/usage.md` and `docs/status.md`, which will also state the limitation of ranges.
- Some downloads that used to finish with a gap will now fail.

## Out of Scope

- Publishing the damaged video with a warning, or completing it with another format.
- More attempts than the ones that yt-dlp and FFmpeg already make for each part.
- Finding gaps in files that are already published.
- Parts that the server delivers with damaged content.
- In a range, a part whose connection is reset before its end. FFmpeg says nothing recognizable, so the range is still published with a gap, as now. Whole videos do not have this limitation. See `design.md`.
- Partial or finished work that version 0.4.0 or an earlier one left with a gap. It can still be resumed and published, because nothing in it shows the gap.
- Subtitles, which already behave this way and are published as missing.

## Constraints

- The reason reaches the interface and the local reports, so it must not include private paths or media URLs.
- An HTTP 429 in a part keeps its current treatment: wait and one retry.
- In a range, the detection depends on the messages of FFmpeg. See `design.md`.
- A range can fail because of a part next to it that FFmpeg also reads, even if the result would have no gap.
- It must not be released without `recover-complete-partial-files`: without that Change, a complete partial file of one part would make every retry fail.

## Acceptance Criteria

- A whole video that loses a part, of the video or of the audio, fails with a reason that says that a part is missing.
- A range fails when FFmpeg reports that a part was skipped or ended before its full size, in HLS and in DASH.
- In both cases nothing is published or archived, and the other entries of a queue are processed.
- When the part is available again, a retry publishes the complete video or range. For a whole video, the parts already downloaded are not requested again.
- A download that loses no part does not change.

## Tests

- Unit: arguments of yt-dlp, recognition of the FFmpeg messages, and the reason without paths or URLs.
- Integration, with the real yt-dlp and FFmpeg and a local server: a part answered with 404 in a whole video and in a range, a part cut by the server in a range, both with HLS and DASH, a part lost in the audio, and the retry of a whole video and of a range when the part is available again. CI runs them on Windows and Linux. No YouTube requests.
- Ruff, mypy, pytest and OpenSpec validation.
- Manual, on Windows: none needed. The failure cannot be provoked with YouTube, and the interface does not change.

## Definition of Done

Code, tests and this Change independently reviewed, and `CI result` green. Consolidating the deltas and archiving the Change happen after acceptance.
