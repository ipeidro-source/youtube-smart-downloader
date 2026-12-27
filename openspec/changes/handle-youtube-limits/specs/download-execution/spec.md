## ADDED Requirements

### Requirement: Block by YouTube
The system SHALL stop requesting videos when YouTube rejects the requests of the user, and explain it without recommending unsupported actions.

#### Scenario: Bot check
- **WHEN** YouTube asks to confirm that the user is not a bot
- **THEN** the error says that YouTube is rejecting requests for now and recommends trying again later, without mentioning cookies.

#### Scenario: Too many requests
- **WHEN** inspecting a video or a playlist fails because of a limited session or HTTP 429
- **THEN** it is handled like the bot check.

#### Scenario: Remaining entries
- **WHEN** an entry of a queue receives the block
- **THEN** that entry is reported as failed, and the following ones are not requested and are reported as not processed.

#### Scenario: Repeated list
- **WHEN** the user repeats a stopped list later with the same folder and options
- **THEN** the videos already downloaded are skipped and the others are processed.

### Requirement: Pace of a queue
The system SHALL wait 10 seconds between the entries of a queue that need requests to YouTube.

#### Scenario: Next video
- **WHEN** a video of a queue finishes, fails or is omitted and another one must be requested
- **THEN** the status shows the wait before the next one starts.

#### Scenario: Archived entries
- **WHEN** an entry is already archived
- **THEN** there is no wait for it.

#### Scenario: Individual video
- **WHEN** only one video is requested
- **THEN** there is no wait.

#### Scenario: Cancelled wait
- **WHEN** the user cancels during the wait
- **THEN** the session stops immediately and earlier results are retained.

## MODIFIED Requirements

### Requirement: Queue processing
The system SHALL process videos in queue order and report progress and individual outcomes.

#### Scenario: Entry failure
- **WHEN** an individual video fails for a reason other than a block by YouTube and the session can continue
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
