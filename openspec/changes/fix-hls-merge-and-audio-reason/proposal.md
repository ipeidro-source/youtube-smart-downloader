## Why

Two problems reach the user as a misleading or useless message:

- A download can fail while merging video and audio with only "Conversion failed!" ([#53](https://github.com/ipeidro-source/youtube-smart-downloader/issues/53)). The selected video is an HLS format, stored as MPEG-TS, and Matroska rejects its packets without timestamps ([yt-dlp#14697](https://github.com/yt-dlp/yt-dlp/issues/14697)). HLS wins the selection because it reports a higher bitrate than the direct format of the same resolution. MP4 output does not avoid it, because the intermediate file is always Matroska. The user downloads the whole video before the failure.
- When none of the requested audio languages is available, the video is skipped with "No independent audio tracks", even if it has them ([#54](https://github.com/ipeidro-source/youtube-smart-downloader/issues/54)).

## What Changes

- With the same height and frame rate, any other independent video format is preferred to an HLS one, whatever bitrate they report. HLS is still used when it is the only one that reaches the selected height or frame rate.
- When FFmpeg fails while merging or assembling a video, the error includes the reason given by FFmpeg, without private paths or media URLs.
- When no requested audio language is available, the reason says so and lists the audio languages of the video. If one of them is the generic form of a requested regional language, it mentions the "any region" option.

Both Issues are in one Change because they are small and independent, and are needed for the same release.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- media-download: the order of eligible video formats takes HLS into account.
- download-execution: adds the FFmpeg reason to merge failures.
- audio-selection: adds the explanation of a skipped video.

## Impact

- `core.py` (video order and reason of the missing audio), `engine.py` (merge errors and skip reason), and their tests. No new dependencies, settings, controls or report fields.
- Some videos will use a format with a lower bitrate than before. See the trade-off in `design.md`.
- A video that failed with HLS is downloaded again with the direct format. The partial files of the failed attempt are not reused or deleted.

## Out of Scope

- Repairing HLS timestamps. An HLS format that is the only option can still fail, now with its reason. See `design.md`.
- Changing the audio selection. Regional matching stays strict, and "any region" is only mentioned, never applied.
- Changing the warning shown when only some of the requested languages are missing.
- Failed subtitle downloads (#46) and retries of complete partial files (#26).

## Constraints

- A height or frame rate that is not reported keeps its current treatment.
- The quality limit still applies before the order.
- The FFmpeg reason depends on the output text of yt-dlp and FFmpeg. If no reason is recognized, the original error is kept.
- Errors reach the interface and the local reports, so they must not include private paths or signed media URLs.

## Acceptance Criteria

- With the same height and frame rate, a direct format with a lower reported bitrate is selected instead of an HLS one.
- An HLS format is selected when it is the only one with the highest eligible height, or the highest frame rate at that height.
- Merging an MPEG-TS video without timestamps reports the FFmpeg reason, without private paths or media URLs.
- A video without the requested languages is skipped with a reason that lists the available ones. "No independent audio tracks" appears only when there are none.
- The "any region" option is mentioned only when a generic track of a requested regional language exists.

## Tests

- Unit: order of video formats (HLS with a higher bitrate, height or frame rate, and HLS alone), extraction and cleaning of the FFmpeg reason, and the reasons for missing audio.
- Integration: a synthetic HLS video whose MPEG-TS packets have no timestamps, merged with the real yt-dlp and FFmpeg. No YouTube requests.
- Ruff, mypy, pytest and OpenSpec validation. Windows jobs in CI.
- Manual, on Windows: a video that failed because of this problem.

## Definition of Done

Code, tests and this Change reviewed and merged by a human, `CI result` green and the manual check accepted. Consolidating the deltas and archiving the Change happen after acceptance.
