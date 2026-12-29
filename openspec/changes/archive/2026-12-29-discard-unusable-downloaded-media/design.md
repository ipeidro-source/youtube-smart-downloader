## Verified

With the application at version 0.4.2, yt-dlp 2026.12.12 and FFmpeg 6.1.1 on Linux, and a local server:

| Case | Result today |
|---|---|
| First answer of 0.5 seconds, and then the right one. Video, whole and in a range | The first attempt is rejected. The retry makes no request and is rejected again |
| The same with only the audio, whole and in a range | The same |
| Part 2 of 3 answered with 404 in a video with the protocol `m3u8`, and a delay of 3 seconds when reading the message | The first attempt fails. The retry makes no request and publishes 48 of 72 frames |
| The same, and the user cancels at that moment | The retry makes no request and publishes 48 of 72 frames |
| The same with one HTTP 429 instead of 404 | The automatic retry publishes 48 of 72 frames in the same session, and nothing fails |
| The same with 404 in the audio | The retry publishes 88 audio packets; the complete audio of these files has 131 |

- In the last four cases, yt-dlp had time to join the tracks, so the work folder also had the joined file.
- In these runs, yt-dlp wrote `[download] Destination:` with the file before the messages of FFmpeg about it.
- The tolerance of the duration was reduced in the test of the short answer, because the synthetic media lasts 3 seconds.

Not verified: any of these cases with YouTube.

## Decisions

### Only a rejected result deletes the media

The validation that counts is the one of a file that has just been assembled. The one at the beginning of an attempt, of a file left by an earlier one, does not delete media: that file can be incomplete because the assembly was interrupted, and its media is valid.

| Option | For | Against |
|---|---|---|
| **Delete it and download it again when the user retries (proposed)** | Simple, and the user decides whether to spend the time and the requests | The user has to retry |
| Download it again in the same attempt | Nothing to do if the second answer is right | If the video is always rejected, for example because its declared duration is wrong, every download is done twice. It also brings the user closer to the limits of YouTube |
| Delete only the wrong track | Less to download | The validation checks the finished file, so it does not know which one it is |

The subtitles are kept because they are separate files, already converted, and YouTube limits their requests more often.

### A finished track is in doubt until the next step

A finished file is reliable only if the application has read all the output about it, which is certain when it reads that yt-dlp continued with the next step (another track, or joining them) or when the download ends well. The application can stop with output still unread, and yt-dlp may have finished more tracks by then. So the decision is not about the track being downloaded, but about every track finished in that attempt.

| After a download that does not end well | Decision |
|---|---|
| Track finished before that attempt | Kept |
| Track finished in it, and its next step was read | Kept |
| Track finished in it, and its next step was not read | Deleted |
| File assembled in it | Deleted. Making it again needs no request |
| Partial file or parts of yt-dlp itself | Kept, and resumed as now |

| Option | For | Against |
|---|---|---|
| **Delete every finished track in doubt (proposed)** | It covers the cancellation, the HTTP 429 and the output not read, without having to know which program downloads each track | In a very short interval, it can delete a complete track |
| Delete only the track that FFmpeg is downloading | It never deletes a track of yt-dlp itself | It fails in the last two rows of the table below, and FFmpeg has to be recognized also when the native downloader delegates to it |
| Delete it only when the lost part is reported, as #81 describes | The smallest change | The gap can still be published after a cancellation or an HTTP 429 |
| Delete all the media, as in a range | Simpler | It repeats tracks that yt-dlp downloaded well, which #81 excludes |

A temporary prototype of this rule, which is not part of this Change, was tried with the same server and delay. The complete files have 72 frames and 131 audio packets:

| Case | Video and audio published today after the retry | With the prototype |
|---|---|---|
| `m3u8` video with a part answered with 404 | 48, 131 | 72, 131 |
| The same with HTTP 429 and its automatic retry | 48, 131 | 72, 131 |
| `m3u8_native` video with an encryption that yt-dlp delegates to FFmpeg | 48, 131 | 72, 131 |
| Direct video and `m3u8` audio, cancelled when only the start of the video was read | 72, 88 | 72, 131 |
| `m3u8` video, direct audio and `m3u8` audio | 48, 131, 88 | 72, 131, 131 |

With a part lost by the native downloader, the prototype deletes nothing: the retry only requests the pending parts, as today.

## Notes for the implementation

- Decide after each request, and not at the end of the session: the retry after a block by YouTube is made inside `_run_resuming`. Compare the finished files with the ones that existed before that request.
- The next step of a track is the `[debug] Invoking … downloader` or `[download] Destination:` line of the following track, or the `[Merger]` one. `Destination` is not enough: yt-dlp only writes it when it receives data, so it is missing if the first request of the following track fails. The line `Invoking … downloader` still does not identify FFmpeg: if the native downloader delegates to it, it says `hlsnative`.
- A file with the extension `.part` or `.ytdl`, or of a part (`.part-Frag`), is not finished.
- `_run_range` already has a mark in the work folder for media that could not be deleted, and its error message. Use the same idea for both cases. With the mark, the staged file is not reused either.
- With a range, `_run_range` removes its mark when the download ends, so it does not cover a rejected result.
- A cancelled validation is not a rejected result. `Cancelled` is not a `RuntimeError`, but if `ProcessRunner` cannot stop the program, its `RuntimeError` replaces it. Look also at the cancellation event before deleting anything.

## Relation with the other Changes

`avoid-compressed-dynamic-range` modifies other requirements of `audio-files`, and `update-application-from-github` does not modify `download-execution`, `media-download` or `audio-files`. They can be archived in any order.
