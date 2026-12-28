## Verified

With yt-dlp 2026.12.12 and FFmpeg 6.1 on Linux, the application and a local server with an HLS video of 60 parts of one second, where part 31 is answered with 404:

| Case | Result today | With `--abort-on-unavailable-fragments` |
|---|---|---|
| Whole video | Published with 1416 of 1440 frames and a duration of 60 seconds | Fails. When the part is available again, the retry requests only parts 31 to 60 |
| Range 25-40 | Published with 336 of 360 frames and a duration of 15 seconds | **The same: the option has no effect** |

- For a range, yt-dlp gives the HLS address to FFmpeg, which skips the part by itself, writes "Segment 30 of playlist 0 failed too many times, skipping" and ends successfully. FFmpeg 9.0 skips it and writes the same message.
- FFmpeg requests each part of a range only once. For whole videos, yt-dlp repeats it ten times, one second apart.
- When yt-dlp aborts, its error line is empty ("ERROR: ") and the cause comes in the next line ("Got error: HTTP Error 404"). Without more work, the user would see only "yt-dlp failed: ERROR:".

## Decisions

### Fail instead of publishing with a warning

A gap in the video or audio is damage that the user cannot repair, and a published video is archived, so repeating it would do nothing. A failure keeps the work and allows a retry. The cost: if YouTube never delivers that part, the video cannot be downloaded at that quality, and the user has to choose a lower one.

### Two detections

- **Whole videos:** the option of yt-dlp, which subtitles already use.
- **Ranges:** the message of FFmpeg, which the application already reads because it runs yt-dlp in verbose mode. Any skipped part makes the range fail.

If a future FFmpeg changes that message, ranges would go back to the current behavior. The integration test runs with the real FFmpeg, so it would detect the change when CI updates it.

Alternatives rejected for ranges:

- Counting frames or looking for jumps in the timestamps. It is slower, and videos with a variable frame rate would give false failures.
- Downloading the whole HLS video and cutting it later. It downloads much more than the user asked for.
- Asking FFmpeg for more attempts. Its option exists only for HLS inputs, while the same command also receives direct addresses. A range is short and can be retried by hand.
