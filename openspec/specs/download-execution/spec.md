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
