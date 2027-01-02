# download-execution

## Purpose

Run an ordered download session with progress, cancellation, per-item results and conditional recovery.

## Requirements

### Requirement: Queue processing
The system SHALL process videos in queue order and report progress and individual outcomes.

#### Scenario: Entry failure
- **WHEN** an individual video fails for a reason other than a persistent block by YouTube and the session can continue
- **THEN** the failure is reported and remaining entries are processed.

#### Scenario: Completed with failures
- **WHEN** the queue finishes with failed entries
- **THEN** the session reports completion with errors.

#### Scenario: Session failure
- **WHEN** a problem affects the whole session, such as a missing tool, an unavailable browser profile or a report that cannot be written
- **THEN** the session stops and is reported as failed.

#### Scenario: One at a time
- **WHEN** a queue has several videos
- **THEN** they are downloaded one after another.

#### Scenario: Progress
- **WHEN** a video of a queue is being downloaded
- **THEN** the progress bar represents the whole queue and the log identifies the position.

### Requirement: Cancellation and recovery
The system SHALL allow cancellation and retain compatible recoverable work where available, without discarding previously published results.

#### Scenario: Cancelled session
- **WHEN** the user cancels during processing
- **THEN** remaining work stops and earlier results are retained.

#### Scenario: Compatible retry
- **WHEN** the destination and selected work identity remain compatible
- **THEN** valid staged or partial work can be reused.

#### Scenario: Invalid staged file
- **WHEN** a retained result fails validation
- **THEN** it is regenerated rather than published.

#### Scenario: External programs
- **WHEN** the user cancels while an external program is running
- **THEN** that program and the ones it started are stopped.

#### Scenario: Pending entries
- **WHEN** a queue is cancelled
- **THEN** the entries that had not started are not reported as failed.

#### Scenario: Changed selection
- **WHEN** the user retries with other tracks, quality, container or range
- **THEN** the previous partial work is not mixed with the new one.

#### Scenario: Resumed file
- **WHEN** a compatible partial media file exists and the server supports it
- **THEN** only the remaining data is requested.

#### Scenario: Failure after acquisition
- **WHEN** assembly fails or is cancelled after acquiring video and audio
- **THEN** a compatible retry reuses them.

#### Scenario: Complete partial file
- **WHEN** a compatible partial media file already has all its data and the server answers that nothing is left to send
- **THEN** only the end of that file is requested again and the video continues, without manual steps.

#### Scenario: Partial file that does not match
- **WHEN** the server also rejects the request for the end of the partial file
- **THEN** that partial file is discarded and downloaded from the beginning, and the finished tracks are kept.

#### Scenario: Partial file of one part
- **WHEN** the media is downloaded in parts and the partial file of one of them is in either of those two cases
- **THEN** only that part is recovered in the same way, and the parts already joined are not requested again.

#### Scenario: Persistent rejection
- **WHEN** the server still answers that the requested range is not available after the partial file is discarded
- **THEN** the video fails with the original error.

#### Scenario: Rejected result
- **WHEN** the video and audio of a whole video or of a range were acquired, but the finished file fails its validation
- **THEN** the original error is reported and nothing is published, and a compatible retry acquires the video and audio again. The subtitles already downloaded are kept.

#### Scenario: Cancelled validation
- **WHEN** the user cancels while the finished file is being validated
- **THEN** a compatible retry reuses the acquired video and audio.

#### Scenario: Media that cannot be deleted
- **WHEN** the application cannot delete media that must not be reused, for example because another program is using it
- **THEN** the original result is reported, and the next attempt deletes all the acquired video and audio of that work before downloading. If it still cannot, it fails and asks the user to close the programs that use it.

### Requirement: Outdated extractor diagnosis
The system SHALL explain acquisition failures caused by yt-dlp being unable to solve the current YouTube player challenge, instead of presenting only the generic extractor error.

#### Scenario: Failed run after challenge failure
- **WHEN** a yt-dlp run reports a failed YouTube player challenge and then fails
- **THEN** the reported error first states that the installed yt-dlp is likely outdated for the current YouTube player, recommends updating tools and retrying, and keeps the original yt-dlp error.

#### Scenario: Unrelated failure
- **WHEN** a yt-dlp run fails without reporting a failed player challenge
- **THEN** the original error is reported unchanged.

#### Scenario: Recovered run
- **WHEN** a yt-dlp run reports a failed player challenge but completes successfully
- **THEN** processing continues without an error.

### Requirement: Merge failure diagnosis
The system SHALL include the reason given by FFmpeg in the reported error when merging or assembling the selected tracks fails, without private paths or media URLs.

#### Scenario: Video packets without timestamps
- **WHEN** FFmpeg rejects the merge because video packets have no timestamps
- **THEN** the interface and the session report show that reason together with the original error.

#### Scenario: Private data in the FFmpeg output
- **WHEN** the FFmpeg reason contains a local path or a media URL
- **THEN** the reported error does not include the folders of the path or the URL.

#### Scenario: Unrecognized reason
- **WHEN** the merge fails and no FFmpeg reason is recognized
- **THEN** the original error is reported.

### Requirement: Block by YouTube
The system SHALL try a request that YouTube blocks once more after the configured wait and, if it is blocked again, stop requesting videos and explain it without recommending unsupported actions.

#### Scenario: Bot check
- **WHEN** YouTube asks to confirm that the user is not a bot
- **THEN** the status shows the wait, and the same video is requested once more when it ends.

#### Scenario: Temporary block
- **WHEN** the request after the wait succeeds
- **THEN** the video is processed and the queue continues normally.

#### Scenario: Persistent block
- **WHEN** the request after the wait is also blocked
- **THEN** no more requests are made, and the error says that YouTube is rejecting requests for now and recommends trying again later, without mentioning cookies.

#### Scenario: Too many requests
- **WHEN** inspecting a video or a playlist fails because of a limited session or HTTP 429
- **THEN** it is handled like the bot check.

#### Scenario: Limit while downloading
- **WHEN** downloading the video or audio is answered with HTTP 429
- **THEN** it is handled like the bot check, and the second attempt uses the metadata already inspected and keeps the partial download, except for a range, or for a track that FFmpeg downloads, which are acquired again from the beginning.

#### Scenario: Blocked individual video
- **WHEN** an individual video is still blocked after its retry
- **THEN** it is reported as failed and the session completes with errors.

#### Scenario: Blocked playlist
- **WHEN** reading a playlist is still blocked after its retry
- **THEN** the session is reported as failed with the same explanation, without entries.

#### Scenario: Remaining entries
- **WHEN** an entry of a queue is still blocked after its retry
- **THEN** that entry is reported as failed, and the following ones are not requested and are reported as not processed.

#### Scenario: Repeated list
- **WHEN** the user repeats a stopped list of videos later with the same folder and options
- **THEN** the videos already downloaded are skipped and the others are processed. With only the audio or the subtitles, `audio-files` and `subtitle-files` describe the repetition.

### Requirement: Pace of a queue
The system SHALL pause for the configured time between the entries of a queue that need requests to YouTube.

#### Scenario: Next video
- **WHEN** a video of a queue finishes, fails or is omitted and another one must be requested
- **THEN** the status shows the pause before the next one starts.

#### Scenario: Archived entries
- **WHEN** an entry is already archived
- **THEN** there is no pause for it.

#### Scenario: Individual video
- **WHEN** only one video is requested
- **THEN** there is no pause.

#### Scenario: Pause disabled
- **WHEN** the configured pause is 0 seconds
- **THEN** the next video starts immediately.

#### Scenario: Cancelled wait
- **WHEN** the user cancels during a pause or during the wait after a block
- **THEN** the session stops immediately and earlier results are retained.

### Requirement: Programs without their parent
On Linux and macOS, the system SHALL stop every program of the group of an external program when that one ends or is stopped.

#### Scenario: Parent already ended
- **WHEN** the user cancels, and the external program has ended but one that it started is still running
- **THEN** that one is stopped too.

#### Scenario: Normal end
- **WHEN** an external program ends and nothing that it started is running
- **THEN** its result is used without an error.
