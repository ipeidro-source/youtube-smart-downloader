## MODIFIED Requirements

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
