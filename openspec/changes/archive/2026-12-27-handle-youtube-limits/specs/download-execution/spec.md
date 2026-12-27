## ADDED Requirements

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
- **THEN** it is handled like the bot check, and the second attempt uses the metadata already inspected and keeps the partial download.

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
- **WHEN** the user repeats a stopped list later with the same folder and options
- **THEN** the videos already downloaded are skipped and the others are processed.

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

## MODIFIED Requirements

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
