## Verified

With yt-dlp 2026.12.12 and FFmpeg 6.1 on Linux, the application and a local server with an HLS video of 60 parts of one second, where part 31 is answered with 404:

| Case | Result today | With `--abort-on-unavailable-fragments` |
|---|---|---|
| Whole video | Published with 1416 of 1440 frames and a duration of 60 seconds | Fails. When the part is available again, the retry requests only parts 31 to 60 |
| Range 25-40 | Published with 336 of 360 frames and a duration of 15 seconds | **The same: the option has no effect** |

- For a range, yt-dlp gives the HLS address to FFmpeg, which skips the part by itself, writes "Segment 30 of playlist 0 failed too many times, skipping" and ends successfully. FFmpeg 9.0 skips it and writes the same message.
- In a range, a part that the server cuts at a third of its size is also published with a gap (344 of 360 frames). FFmpeg only writes "Stream ends prematurely at 81466, should be 244400".
- With DASH the results are the same (336 and 343 of 360 frames). For a part answered with 404, the message is "Failed to open fragment of playlist". In a whole video, the option of yt-dlp works.
- If the connection of an HLS part is reset (TCP RST) at a third of its size, the range is published with a gap and FFmpeg writes none of these messages.
- The same ranges without failures write none of these messages, in HLS, DASH and direct formats.
- FFmpeg requests each part of a range only once. For whole videos, yt-dlp repeats it ten times, one second apart.
- When yt-dlp aborts, its error line is empty ("ERROR: ") and the cause comes in the next line ("Got error: HTTP Error 404"). Without more work, the user would see only "yt-dlp failed: ERROR:".

## Decisions

### Fail instead of publishing with a warning

A gap in the video or audio is damage that the user cannot repair, and a published video is archived, so repeating it would do nothing. A failure keeps the work and allows a retry. The cost: if YouTube never delivers that part, the video cannot be downloaded at that quality, and the user has to choose a lower one.

### Two detections

- **Whole videos:** the option of yt-dlp, which subtitles already use.
- **Ranges:** the three messages of FFmpeg: a skipped HLS part, a DASH part that cannot be opened and a stream that ends prematurely. The application already reads them because it runs yt-dlp in verbose mode.

FFmpeg also reads the beginning of the media and sometimes the part after the range. The messages do not say reliably whether the part belongs to the range, so any of them makes it fail. An unnecessary failure can be retried; a gap cannot be seen.

**Known limitation:** a connection that is reset in the middle of a part is not detected in a range. It needs a range, media in parts and that specific failure at the same time, and it is what already happens today. The only signs are a jump in the timestamps or fewer frames, whose cost is explained below.

If a future FFmpeg changes those messages, ranges would go back to the current behavior. The integration tests run with the real FFmpeg, so they would detect the change when CI updates it.

### Nothing is kept from a failed range

The application stops at the first message and deletes the media files of that attempt. FFmpeg can finish before it is stopped, and yt-dlp would take that file as already downloaded in the next attempt and publish the gap.

Alternatives rejected for ranges:

- Counting frames or looking for jumps in the timestamps. It is slower, and videos with a variable frame rate would give false failures.
- Downloading the whole HLS video and cutting it later. It downloads much more than the user asked for.
- Asking FFmpeg for more attempts. Its option exists only for HLS inputs, while the same command also receives direct addresses. A range is short and can be retried by hand.

## Implementation notes

- A range that starts leaves a mark in its work folder until it finishes successfully. If the media of a failed attempt cannot be deleted, the next attempt deletes it before downloading, or fails.
- That deletion covers only ranges. A whole HLS video that FFmpeg downloads, instead of the native downloader, could keep a gap after a retry. No case is known with YouTube, and it is recorded in [#81](https://github.com/ipeidro-source/youtube-smart-downloader/issues/81).
