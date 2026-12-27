## Why

YouTube limits how often a user can request subtitles and videos. The application makes it worse, because it keeps requesting:

- One subtitle answered with HTTP 429 makes the whole video fail, although its video and audio are already downloaded ([#46](https://github.com/ipeidro-source/youtube-smart-downloader/issues/46)).
- After any failed download, yt-dlp extracts the video again on its own, right after the limit and without the inspected metadata ([#63](https://github.com/ipeidro-source/youtube-smart-downloader/issues/63)).
- When YouTube asks to "confirm you're not a bot", a queue keeps requesting the remaining videos, which fail one after another. The message recommends browser cookies, which the application does not support ([#65](https://github.com/ipeidro-source/youtube-smart-downloader/issues/65)).

The three were seen in one session on Windows: a subtitle failed with 429, yt-dlp extracted the video again, and the next attempt was answered with the bot check.

## What Changes

- **Subtitles:** after a 429, wait 60 seconds and request only that subtitle again. If a selected subtitle cannot be downloaded, publish the video without it and say which one is missing and why.
- **No hidden attempts:** a failed download is reported without a new extraction by yt-dlp.
- **Block by YouTube:** recognize it, explain it in plain language and stop the queue. The entries that were not requested are reported as not processed.
- **Pace of a queue:** wait 10 seconds between videos that need requests to YouTube. Entries already in the archive are recognized without any request, so repeating a stopped list goes straight to the pending ones.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- subtitle-selection: a subtitle that cannot be downloaded no longer makes the video fail, and a rate limit is retried once.
- media-download: a failed acquisition is not repeated with new metadata.
- download-execution: adds the block by YouTube and the pace of a queue.
- output-management: archived entries of a queue are recognized before requesting them, and the report includes the new results.
- desktop-interface: the summary includes incomplete subtitles and entries not processed.

## Impact

- `engine.py`, `core.py`, `storage.py`, the summary in `app.py`, and their tests. No new dependencies, settings or controls.
- The session report gains fields for the subtitles that failed and the entries not processed, and one more final state. The existing fields do not change.
- `docs/product-requirements.md`: FR-08 (a subtitle can be missing), FR-15 (a block by YouTube stops the list) and a new acceptance scenario for each. `docs/usage.md` and `docs/status.md`.
- Queues take about 10 seconds more per video.

## Out of Scope

- Signing in, importing cookies, proxies or any way to avoid the limits of YouTube.
- Downloading later only the missing subtitles (#47), and resuming a stopped queue automatically.
- Settings for the waits.
- Retries of a complete partial file (#26).

## Constraints

- Every wait can be cancelled immediately and is shown in the status.
- A subtitle is never dropped silently.
- A subtitle that was downloaded but cannot be embedded still makes the video fail, because it indicates a problem of the file and not of YouTube.
- Recognition depends on the messages of yt-dlp. An unknown message keeps the current behavior: the entry fails and the queue continues.

## Acceptance Criteria

- A temporary 429 ends in a complete video with that subtitle, without manual steps.
- A persistent 429 ends in a published and validated video with the other subtitles, in their order, and a visible warning with the language and the reason.
- After a failure, no new extraction is requested and the reported error is the original one.
- After a block, no more videos are requested. The message does not mention cookies, and the report distinguishes failed and not processed entries.
- Repeating a list does not request the videos already archived in that folder.
- Cancelling during a wait stops the work immediately.

## Tests

- Unit: recognition of the messages, decisions about waits, results of a stopped queue, archived entries without requests and cancellation, with a simulated clock.
- Integration, with the real yt-dlp and FFmpeg and a local server: a subtitle that answers 429 once or always, the other subtitles embedded, and no request to the page of the video after a failure.
- Ruff, mypy, pytest and OpenSpec validation. Windows jobs in CI.
- Manual, on Windows: a short playlist with subtitles, and repeating it. A block will not be provoked on purpose.

## Definition of Done

Code, tests and this Change reviewed and merged by a human, `CI result` green and the manual check accepted. Consolidating the deltas and archiving the Change happen after acceptance.
