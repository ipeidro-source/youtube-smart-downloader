## Verified

With yt-dlp 2026.12.12 and a local server:

- A subtitle answered with 429 is requested once. With `webpage_url` in the metadata file, yt-dlp then requests the page of the video.
- Without `webpage_url`, it does not. A media failure is still reported, but a subtitle failure ends **without any message**.
- With `--ignore-errors` in the subtitle run, the message comes back as a warning ("Unable to download video subtitles for 'en': HTTP Error 429"), without a new request.

In the code: each entry of a queue is inspected before looking at the archive, so repeating a finished list requests every video again.

## Decisions

### Waits

| Setting | Default | Range | Reason |
|---|---|---|---|
| Wait before trying again | 60 seconds | 10 to 3600 | In [yt-dlp#13831](https://github.com/yt-dlp/yt-dlp/issues/13831), shorter waits still failed; a block can last an hour |
| Pause between videos | 10 seconds | 0 to 600 | Lower end of the 10 to 20 seconds of the `sleep` preset of yt-dlp |

YouTube does not publish its limits, so the defaults reduce the risk but do not guarantee anything. That is why both are settings. They are whole seconds.

One value serves the retry of a subtitle and the retry of a blocked video: both answer the same question, how long to leave YouTube alone, and two almost equal fields would be harder to understand.

If the retry of a subtitle also fails, the limit is considered persistent: the following subtitles of that video are requested once, without waiting. The next video starts again with its own retry: a limit can end during a long list, and a video published without a subtitle is not requested again. The cost is one wait per video, at most, while the limit lasts.

### One retry after a block, and then stop

The bot check, the limited session and HTTP 429 while inspecting a video or a playlist, or while downloading the video or audio, are handled like the 429 of a subtitle: wait, and try the same request again, once. An immediate retry is not used, because it adds a request while YouTube is rejecting them.

If the retry is also blocked, the queue stops: the block affects every entry, and each new request can extend it. That entry is reported as failed and the following ones as not processed. Repeating the list later continues with them, because the finished ones are in the archive.

The number of retries is a named constant and not a setting: it is a limit that protects the user, because more attempts can extend the block.

If the retry succeeds, the queue continues normally, and a later block of another entry has its own retry.

### Advanced settings

- **Same Change:** the waits must be configurable, so they need the window, and the window has little reason to exist without them. The implementation can still be divided into two Pull Requests: first the window with the two existing controls, then the limits and their settings.
- **Button:** "Advanced settings..." takes the place that the two controls leave, next to "Maximum quality" and "Format". These are options of the download, while the buttons of the header are about the application. The header was the alternative.
- **Where to change it:** the setting is no longer visible in the main window, so the reason of an omitted video names it, after the suggestion of "any region", which keeps the requested language. The message is a list of what the user can do:

  > This video has no Spanish (Spain) audio. It has: Spanish (no region).
  > To download it, do one of these:
  > • Choose "Spanish (any region)" as the audio language.
  > • In Advanced settings, set "If no requested audio" to "Use original/default".

  A mark next to the button was rejected: the message appears when the setting matters.
- **Save and Cancel:** the number fields can hold an invalid value while the user types, so the changes are applied together with "Save". "Restore defaults" only fills in the four fields; nothing changes until "Save".
- **During a download:** the window can be used, but a session keeps the values that it started with.
- **Impersonation profiles:** they are known some seconds after startup. An open window receives them without losing the changes of the user.

### A video without a subtitle is archived

It is published and recorded like any other. Not recording it would not help: the next attempt would find the existing file. Until #47 exists, the way to get the subtitle is to download the video to another folder, and the warning says so.

### No new extraction

`webpage_url` is removed from the metadata files that the application passes to yt-dlp. In the version checked, yt-dlp uses it only for that second attempt, the output templates that the application does not use, and one site that is not YouTube.

### Archived entries

The identity of an individual link or a playlist entry is known before any request, and the folder of a queue does not depend on each video. An individual download with a subfolder named after its title still needs the metadata first.

## Implementation notes

- yt-dlp repeats a rejected fragment ten times without waiting. The application stops it at the first 429, for the media and for the subtitles, and makes the only retry itself.
- yt-dlp also skips a lost fragment and ends successfully. For subtitles, `--abort-on-unavailable-fragments` avoids publishing an incomplete one. The same gap in HLS video already existed and is recorded in [#73](https://github.com/ipeidro-source/youtube-smart-downloader/issues/73).
- The delta of `subtitle-selection` asked the summary for the missing subtitle and its reason, while `desktop-interface` asked only for how many videos. The owner chose the count, so the consolidated Specification of `subtitle-selection` differs from the delta in that sentence.

## Acceptance on Windows

- Two subtitles were answered with a real 429. The application waited 60 seconds, tried the first one again and published the video without them, with the expected warning, summary and report.
- A long list, cancelled at the fifth video and repeated, continued from there.
- A real bot check was not provoked. Its recognition and results are covered by tests with simulated messages.
- Waiting 60 seconds was not enough for those subtitles. Whether the cause is requesting them in a row, automatic translation or an earlier limit of the connection is not known.
