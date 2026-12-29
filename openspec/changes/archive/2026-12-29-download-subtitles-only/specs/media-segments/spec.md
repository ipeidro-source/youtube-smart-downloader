## MODIFIED Requirements

### Requirement: Fragment output
When video or audio is downloaded, the system SHALL produce approximate fast-cut fragments and validate their duration within the greater of two seconds or five percent of the requested duration; selected subtitle cues SHALL be clipped and shifted to fragment-relative time.

#### Scenario: Fragment duration
- **WHEN** the result differs from the requested duration beyond the stated tolerance
- **THEN** the result is rejected.

#### Scenario: Overlapping subtitle cue
- **WHEN** a subtitle cue crosses a fragment boundary
- **THEN** its surviving interval is clipped and shifted relative to fragment start.

#### Scenario: No subtitle cues in the fragment
- **WHEN** the video is downloaded and a selected subtitle has no text inside the range
- **THEN** the fragment is still produced with that track.

#### Scenario: Several fragments
- **WHEN** several ranges of the same video are requested
- **THEN** each one is produced independently and, in a video download, archived independently.
