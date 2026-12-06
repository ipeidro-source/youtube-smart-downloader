# source-input

## Purpose

Accept and resolve supported YouTube sources into an ordered download request or queue.

## Requirements

### Requirement: Supported sources
The system SHALL accept supported HTTP(S) YouTube video and playlist links and reject unsupported or malformed inputs.

#### Scenario: Individual video
- **WHEN** a valid watch, short, embed, live-form or shortened video URL is supplied
- **THEN** the video identity is normalized for acquisition.

#### Scenario: Ambiguous link
- **WHEN** a valid link contains both video and playlist identities
- **THEN** the user is asked to choose video, playlist or cancel.

#### Scenario: Unsupported input
- **WHEN** a link does not identify a supported YouTube video or playlist
- **THEN** the request is rejected.

#### Scenario: URL time parameter
- **WHEN** a supported video URL includes a playback time parameter
- **THEN** the parameter is not used as a download range.

### Requirement: TXT import
The system SHALL accept UTF-8 TXT imports with optional BOM, individual video links and optional semicolon-delimited start/end fields, preserving order and reporting invalid and duplicate lines before proceeding.

#### Scenario: Reviewed import
- **WHEN** a file contains valid entries, invalid entries and duplicates
- **THEN** the user can review rejected entries before accepting the ordered valid queue.

#### Scenario: Distinct ranges
- **WHEN** two entries identify the same video with different normalized ranges
- **THEN** both requests are retained.

#### Scenario: Duplicate ranges
- **WHEN** two entries identify the same video and equivalent normalized ranges
- **THEN** the duplicate is reported.

#### Scenario: Invalid source
- **WHEN** a TXT entry identifies a playlist or ambiguous link
- **THEN** the entry is rejected.

#### Scenario: Ignored lines
- **WHEN** a TXT file contains blank lines or lines starting with #, ; or ]
- **THEN** those lines are ignored and do not become download requests.

#### Scenario: Empty valid queue
- **WHEN** no valid individual video requests remain after parsing a TXT file
- **THEN** no download queue is imported.
