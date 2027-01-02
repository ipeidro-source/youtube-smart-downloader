## ADDED Requirements

### Requirement: Programs without their parent
On Linux and macOS, the system SHALL stop every program of the group of an external program when that one ends or is stopped.

#### Scenario: Parent already ended
- **WHEN** the user cancels, and the external program has ended but one that it started is still running
- **THEN** that one is stopped too.

#### Scenario: Normal end
- **WHEN** an external program ends and nothing that it started is running
- **THEN** its result is used without an error.
