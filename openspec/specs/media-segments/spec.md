# media-segments

## Purpose

Allow optional whole-second temporal ranges for individual videos and TXT entries, with approximate fast cuts.

## Requirements

### Requirement: Temporal range input
The system SHALL accept whole seconds, MM:SS or HH:MM:SS with valid minute/second components; blank start means zero and blank end means source end.

#### Scenario: Blank range
- **WHEN** both bounds are blank
- **THEN** the whole video is requested.

#### Scenario: Invalid bounds
- **WHEN** end is not later than start or a value is invalid
- **THEN** the range is rejected.

#### Scenario: Unknown duration
- **WHEN** a range is requested but source duration is unknown
- **THEN** the entry fails without acquiring an invalid range.

#### Scenario: Playlist
- **WHEN** a playlist download is requested with a range
- **THEN** the range must be cleared or the request is rejected.

#### Scenario: Range outside the video
- **WHEN** a requested start is at or beyond the known source duration or a requested end exceeds it
- **THEN** the entry fails before media acquisition.

### Requirement: Fragment output
The system SHALL produce approximate fast-cut fragments and validate their duration within the greater of two seconds or five percent of the requested duration; selected subtitle cues SHALL be clipped and shifted to fragment-relative time.

#### Scenario: Fragment duration
- **WHEN** the result differs from the requested duration beyond the stated tolerance
- **THEN** the result is rejected.

#### Scenario: Overlapping subtitle cue
- **WHEN** a subtitle cue crosses a fragment boundary
- **THEN** its surviving interval is clipped and shifted relative to fragment start.
