## Verified

With yt-dlp 2026.12.12 and a local server:

- A subtitle answered with 429 is requested once. With `webpage_url` in the metadata file, yt-dlp then requests the page of the video.
- Without `webpage_url`, it does not. A media failure is still reported, but a subtitle failure ends **without any message**.
- With `--ignore-errors` in the subtitle run, the message comes back as a warning ("Unable to download video subtitles for 'en': HTTP Error 429"), without a new request.

In the code: each entry of a queue is inspected before looking at the archive, so repeating a finished list requests every video again.

## Decisions

### Waits

| Wait | Value | Reason |
|---|---|---|
| Before retrying a subtitle | 60 seconds, once | In [yt-dlp#13831](https://github.com/yt-dlp/yt-dlp/issues/13831), shorter waits still failed |
| Between videos of a queue | 10 seconds | Lower end of the 10 to 20 seconds of the `sleep` preset of yt-dlp |

YouTube does not publish its limits, so these values reduce the risk but do not guarantee anything. They are constants, not settings: the application is for users who should not need to know them.

If the retry also fails, the limit is considered persistent: the following subtitles of the session are requested once, without waiting. Otherwise, a long list could wait one minute per subtitle for nothing.

### The queue stops after a block

The bot check, the limited session and HTTP 429 while inspecting a video affect every entry. Continuing adds requests while YouTube is rejecting them. Waiting inside the application was rejected, because the block can last an hour or more and its duration is unknown.

The entry that received the block is reported as failed, and the following ones as not processed. Repeating the list later continues with them, because the finished ones are in the archive.

### A video without a subtitle is archived

It is published and recorded like any other. Not recording it would not help: the next attempt would find the existing file. Until #47 exists, the way to get the subtitle is to download the video to another folder, and the warning says so.

### No new extraction

`webpage_url` is removed from the metadata files that the application passes to yt-dlp. In the version checked, yt-dlp uses it only for that second attempt, the output templates that the application does not use, and one site that is not YouTube.

### Archived entries

The identity of an individual link or a playlist entry is known before any request, and the folder of a queue does not depend on each video. An individual download with a subfolder named after its title still needs the metadata first.
