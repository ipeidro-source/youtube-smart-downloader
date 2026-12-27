## MODIFIED Requirements

### Requirement: User feedback
The system SHALL present validation errors, status, progress and session results and allow cancellation through the interface.

#### Scenario: Invalid input
- **WHEN** the user attempts to start with invalid source or preferences
- **THEN** the error is displayed and download does not start.

#### Scenario: Close during work
- **WHEN** the user closes the application while work is active
- **THEN** cancellation and worker shutdown are coordinated.

#### Scenario: Session summary
- **WHEN** a session finishes
- **THEN** a dialog shows how many videos were downloaded, already archived, skipped and failed, and where the report is.

#### Scenario: Close declined
- **WHEN** work is active and the user does not confirm closing
- **THEN** the work continues.

#### Scenario: Incomplete results
- **WHEN** some videos were published without a selected subtitle, or some entries were not processed
- **THEN** the summary shows how many, and the reason for the entries not processed.
