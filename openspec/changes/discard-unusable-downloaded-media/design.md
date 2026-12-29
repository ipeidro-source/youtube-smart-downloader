## Verified

With the application at version 0.4.2, yt-dlp 2026.12.12 and FFmpeg 6.1.1 on Linux, and a local server:

| Case | Result today |
|---|---|
| First answer of 0.5 seconds, and then the right one. Video, whole and in a range | The first attempt is rejected. The retry makes no request and is rejected again |
| The same with only the audio, whole and in a range | The same |
| Part 2 of 3 answered with 404 in a video with the protocol `m3u8`, and a delay of 3 seconds when reading the message | The first attempt fails. The retry makes no request and publishes 48 of 72 frames |
| The same, and the user cancels at that moment | The same |
| The same with one HTTP 429 instead of 404 | The automatic retry publishes 48 of 72 frames in the same session, and nothing fails |
| The same with 404 in the audio | The retry publishes 88 audio packets; the complete audio of these files has about 130 |

- In the last four cases, yt-dlp had time to join the tracks, so the work folder also had the joined file.
- In these runs, yt-dlp wrote `[debug] Invoking ffmpeg downloader` and then `[download] Destination:` with the file, before the messages of FFmpeg about it.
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

### FFmpeg file in doubt until the next step

FFmpeg does not resume an HLS download, so its unfinished file has no value. The finished one is reliable only if the application has read all the output about it, which is certain when it reads that yt-dlp has started the next step (another track or joining them) or that it ended well. If the attempt ends before, for any reason, the file is deleted.

| Option | For | Against |
|---|---|---|
| **Delete the file in doubt after any unsuccessful end (proposed)** | It also covers the cancellation and the HTTP 429 | In a very short interval, it can delete a file that was complete |
| Delete it only when the lost part is reported, as #81 describes | The smallest change | The gap can still be published after a cancellation or an HTTP 429 |
| Delete all the media, as in a range | Simpler | It repeats tracks that yt-dlp downloaded well, which #81 excludes |

## Notes for the implementation

- Decide after each request, and not at the end of the session: the retry after a block by YouTube is made inside `_run_resuming`.
- `PartMonitor` already reads the line `Invoking … downloader`. The name of the file is in the next `Destination` line. If yt-dlp gives several tracks to one FFmpeg process, that file is already the joined one.
- Together with that file, delete its `.part` file and the files without a format identifier in the name, which are the joined ones.
- `_run_range` already has a mark in the work folder for media that could not be deleted, and its error message. Use the same idea for both cases. With the mark, the staged file is not reused either.
- With a range, `_run_range` removes its mark when the download ends, so it does not cover a rejected result.
- `Cancelled` is not a `RuntimeError`; keep it out of what counts as a rejected result.

## Relation with the other Changes

`avoid-compressed-dynamic-range` modifies other requirements of `audio-files`, and `update-application-from-github` does not modify `download-execution`, `media-download` or `audio-files`. They can be archived in any order.
