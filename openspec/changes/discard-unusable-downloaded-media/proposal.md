## Why

A retry reuses what an earlier attempt downloaded. In two cases it reuses media that is not valid:

- **The finished file fails its validation**, for example because the server sent a video that is too short. The downloaded media is kept, so every retry fails with the same reason without asking the server again, and the user has to delete a hidden folder ([#90](https://github.com/ipeidro-source/youtube-smart-downloader/issues/90)).
- **FFmpeg, and not yt-dlp itself, downloads a track of a whole video and loses a part.** If FFmpeg finishes the file before the application stops it, a retry accepts that file and publishes the video with a gap ([#81](https://github.com/ipeidro-source/youtube-smart-downloader/issues/81)).

Both were reproduced only with a local server, and the second one also needs an artificial delay. No case is known with YouTube.

## Decided by the owner

- Both are solved in version 0.5.0, with one Change and one Pull Request.

## What Changes

- **Rejected result:** if the finished file fails its validation, the downloaded video and audio are deleted. The next attempt of the user downloads them again.
- **Track that may have a gap:** if the download of a whole video ends without success, a track finished in that attempt is only kept if the application has read that yt-dlp continued with the next step. Until then, FFmpeg can have written that a part was lost without the application having read it. The other finished tracks and any file already assembled are deleted. Partial downloads of yt-dlp are resumed as now.
- **If a file cannot be deleted**, for example because another program uses it, the next attempt deletes all the media of that work before downloading. If it still cannot, it fails and asks to close those programs, as ranges already do.

While preparing this Change, the same two faults were reproduced in more cases than the Issues describe. They have the same cause, so they are included:

| Fault | Also happens |
|---|---|
| Rejected result | With a temporal range, of a video and of only the audio |
| Track that may have a gap | If the user cancels at that moment. And with an HTTP 429 in a part: the automatic retry after the wait publishes the gap in the same session, without any failure |

## Proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| When it is downloaded again | Only when the user tries again. The application does not repeat the download by itself |
| What a rejected result deletes | All its video and audio, because the application does not know which track is wrong. The subtitles are kept |
| More cases than the Issues | The temporal ranges, the cancellation and the HTTP 429 of the table above are also corrected |
| Media that cannot be deleted | The next attempt deletes all the media of that work, also the valid tracks |
| Tracks without a gap | If the download stops just when a track ends, a complete track can also be deleted and downloaded again |
| Limits | It does not cover an unexpected stop of the application or the computer, or work left by version 0.4.2 or an earlier one. See "Out of Scope" |
| Cost of a rejected result | If a video is always rejected, each attempt of the user downloads it completely again. Today it fails without downloading |

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- download-execution: what a retry reuses after a rejected result, and after a limit of YouTube.
- media-download: which tracks of a whole video are reused after a download that did not end well.
- audio-files: the rejected result of only the audio.

## Impact

- `engine.py`, `media_parts.py` and their tests. No new dependencies, settings, controls or report fields.
- The implementation updates `docs/usage.md`, `docs/architecture.md` and `docs/status.md`.

## Out of Scope

- Repeating the download automatically after a rejected result.
- Changing what the validation checks, or its tolerances.
- A track that FFmpeg finished with a gap if the application or the computer stops unexpectedly at that moment. The next attempt can still reuse it.
- Work left by version 0.4.2 or an earlier one. A rejected result needs one more attempt, because the first one still finds the old media. A file with a gap can still be published, because nothing shows it.
- Finding gaps in files that are already published.

## Constraints

- Only media in the private work folder of that video can be deleted, never a published file or another file of the user.
- Media that did not cause the failure is still reused: after an assembly that fails or is cancelled, a cancelled validation, a final name already in use, or a failed subtitle.
- An unfinished download of yt-dlp itself is resumed as now, with its parts and its recovery from HTTP 416.
- The reported error is the original one, without private paths or media URLs.

## Acceptance Criteria

- After a rejected result, a retry requests the media again and publishes the right file: a video and only the audio, whole and in a range.
- After an assembly that fails or is cancelled, a retry requests no media.
- After FFmpeg loses a part of a whole video and finishes the file, neither a retry, nor the automatic one after an HTTP 429, nor one after a cancellation publishes a gap. It does not depend on which track it is, on how many there are, or on whether yt-dlp starts FFmpeg directly or its native downloader delegates to it.
- A finished track is not requested again if the application had read that yt-dlp continued with the next step.
- If the media cannot be deleted, it is never reused.

## Tests

- **Unit:** which files are deleted according to the output of yt-dlp; media that cannot be deleted; and that a cancelled validation deletes nothing, also if stopping the external program fails.
- **Integration**, with the real yt-dlp and FFmpeg and a local server:
  - A first answer that is too short and then the right one, with a video and with only the audio, whole and in a range.
  - A track with the protocol `m3u8` that loses a part, with a delay when reading the message so that FFmpeg finishes the file: failure and retry, cancellation and retry, and HTTP 429 with its automatic retry. Also with the lost part in the audio, whose video is not requested again.
  - The same failure with the protocol `m3u8_native` and an encryption that the native downloader does not support, which it delegates to FFmpeg.
  - A direct video and an `m3u8` audio that loses a part, cancelled when the application has only read the beginning of the video. And three tracks, a direct one between two of FFmpeg that lose a part.
  - A part lost by the native downloader: the finished track and the acquired parts are not requested again.
  - The existing tests of retries after a failed or cancelled assembly do not change.
- Ruff, mypy, pytest and OpenSpec validation. CI runs the tests on Windows and Linux, without YouTube requests.
- **Manual:** none. The failures cannot be provoked with YouTube, and the interface does not change.

## Definition of Done

Code, tests and this Change independently reviewed, and `CI result` green. Consolidating the deltas and archiving the Change happen after acceptance.
