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
