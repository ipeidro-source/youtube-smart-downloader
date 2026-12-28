## Verified

With yt-dlp 2026.12.12 on Linux, the application and a local server that answers 416 when the requested range starts at the end of the file:

| Partial file | Result |
|---|---|
| Complete | Two requests, both answered with 416, and the video fails. The same with the division in blocks (`http_chunk_size`) |
| Complete, without its last byte | One request for that byte, and the video is published with all its frames |
| 5000 bytes larger than the file of the server | 416 with and without its last byte |
| Discarded | Downloaded from the beginning and published |
| Complete, of one HLS part, with `--abort-on-unavailable-fragments` | 416 in every attempt and in every retry |
| The same, without its last byte | The video is published complete, and only that part and the following ones are requested |
| 5000 bytes larger, of one HLS part | 416; after discarding it, the video is published complete |

After a 416, yt-dlp intends to repeat the request without the range and accept the file if the size matches. The second request still carries the range, so it gets another 416.

Not verified: the answer of the YouTube servers in this case. The recovery depends only on yt-dlp reporting HTTP 416.

## Decisions

### Request the end again before discarding

The partial file is shortened by one byte and the download is repeated. The server then confirms the size and yt-dlp finishes the file as in any other resumption. A complete file can be several gigabytes, and this avoids downloading it twice.

Alternative rejected: always discarding the file, as #26 proposes. It is simpler, but it repeats the whole download, which also brings the user closer to the limits of YouTube. It remains as the second step, for a file that does not match.

Alternative rejected: comparing the partial file with the size in the metadata before starting. Not every format reports it.

### Which file

yt-dlp downloads one file at a time and stops at the first error, so the file with the problem is the partial one in the work folder. In media in parts, that file is the one of the part (`.part-FragN.part`). The main partial file, with the parts already joined, and its state file (`.ytdl`) are never touched.

### No waiting

Unlike a block by YouTube, a 416 is not a limit, so the recovery starts immediately. yt-dlp repeats a rejected part ten times, one second apart; the application stops it at the first 416, as it does with 429.

## Implementation notes

- The part to recover is the one that yt-dlp names in its message about the rejected fragment.
- If a part is still rejected after the recovery, the original error also says that the part could not be downloaded.
