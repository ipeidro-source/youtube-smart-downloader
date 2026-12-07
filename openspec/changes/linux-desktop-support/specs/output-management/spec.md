## ADDED Requirements

### Requirement: Ubuntu destination publication
The system SHALL publish validated media on Ubuntu with an atomic no-overwrite operation supported by the selected destination filesystem.

#### Scenario: Unsupported or unwritable destination
- **WHEN** the destination cannot support safe publication due to filesystem capability or permissions
- **THEN** the failure is reported, an existing destination file is preserved, no successful archive entry is added for that item and compatible staged work remains recoverable where available.
