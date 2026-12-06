# output-management

## Purpose

Manage destination naming, non-overwriting publication, download archives and local session reports.

## Requirements

### Requirement: Destination
The system SHALL support a user-selected destination and optional source-named subfolder for videos, playlists and TXT queues, using Windows-safe names.

#### Scenario: TXT subfolder
- **WHEN** subfolders are enabled for a TXT import
- **THEN** entries share a folder named after the TXT source.

#### Scenario: No subfolder
- **WHEN** subfolders are disabled
- **THEN** outputs go directly into the selected destination.

#### Scenario: Output filename
- **WHEN** a video is published
- **THEN** its filename includes a sanitized source title, video identifier and selected extension, with an ordered numeric prefix for playlist or TXT entries and a normalized range for fragments.

### Requirement: Publication and archive
The system SHALL protect existing destination media from overwrite and record successful archive entries only after validation and publication.

#### Scenario: Existing file
- **WHEN** the intended output already exists
- **THEN** existing user media is not overwritten.

#### Scenario: Archived video
- **WHEN** a whole-video identity is already archived
- **THEN** it is not claimed as a new download.

#### Scenario: Distinct fragment
- **WHEN** a whole video is archived but a fragment is requested
- **THEN** the whole-video archive does not skip the fragment.

#### Scenario: Different variant
- **WHEN** an archived identity is requested with different track or quality preferences
- **THEN** archive eligibility still depends on video identity or normalized range, not variant.

#### Scenario: Archived file absent
- **WHEN** an identity is present in the applicable destination archive but its previously downloaded file is missing or changed
- **THEN** the archive still prevents a new download; it does not certify the existence or integrity of that file.

### Requirement: Session reports
The system SHALL retain local session reports and a latest-report copy, distinguishing downloaded, archived, omitted, failed and cancelled outcomes and recording selected/missing tracks and diagnostic metadata where available.

#### Scenario: Interrupted session
- **WHEN** a session is cancelled after completed entries
- **THEN** the report preserves completed outcomes and cancellation state.

#### Scenario: Report persistence failure
- **WHEN** a report cannot be written
- **THEN** the error is surfaced rather than claiming successful persistence.
