## ADDED Requirements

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
