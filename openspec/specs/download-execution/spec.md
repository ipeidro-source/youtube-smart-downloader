# download-execution

## Purpose

Run an ordered download session with progress, cancellation, per-item results and conditional recovery.

## Requirements

### Requirement: Queue processing
The system SHALL process videos in queue order and report progress and individual outcomes.

#### Scenario: Entry failure
- **WHEN** an individual video fails but the session can continue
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
