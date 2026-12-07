## MODIFIED Requirements

### Requirement: Cancellation and recovery
The system SHALL allow cancellation and retain compatible recoverable work where available, without discarding previously published results. On Ubuntu it SHALL stop the managed acquisition and assembly process group on cancellation or timeout, including descendants that remain in that group after the original process exits.

#### Scenario: Cancelled session
- **WHEN** the user cancels during processing
- **THEN** remaining work stops and earlier results are retained.

#### Scenario: Compatible retry
- **WHEN** the destination and selected work identity remain compatible
- **THEN** valid staged or partial work can be reused.

#### Scenario: Invalid staged file
- **WHEN** a retained result fails validation
- **THEN** it is regenerated rather than published.

#### Scenario: Ubuntu child still running
- **WHEN** cancellation or timeout occurs after the parent exits but a descendant still runs in the managed process group
- **THEN** that group is stopped, the outcome is surfaced and the desktop remains responsive during cleanup.
