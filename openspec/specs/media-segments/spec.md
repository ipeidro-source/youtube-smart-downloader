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

#### Scenario: Only start
- **WHEN** only the start is given
- **THEN** the fragment goes from it to the end of the video.

#### Scenario: Only end
- **WHEN** only the end is given
- **THEN** the fragment goes from the beginning to it.

#### Scenario: Component above 59
- **WHEN** `MM:SS` or `HH:MM:SS` has minutes or seconds above 59, such as `90:00`
- **THEN** the value is rejected, while the same time as `01:30:00` or `5400` is accepted.

#### Scenario: Decimals
- **WHEN** a time has decimals
- **THEN** it is rejected.

#### Scenario: Start at zero
- **WHEN** the start is zero and the end is blank
- **THEN** the whole video is requested, not a fragment.

#### Scenario: Invalid range in a queue
- **WHEN** the range of one entry does not fit its video
- **THEN** that entry fails and the following ones are processed.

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
