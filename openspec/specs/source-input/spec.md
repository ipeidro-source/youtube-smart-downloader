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

#### Scenario: Accepted hosts
- **WHEN** the link uses HTTP or HTTPS and belongs to `youtube.com`, `www.youtube.com`, `m.youtube.com`, `music.youtube.com` or `youtu.be`
- **THEN** it can be classified as a video or a playlist.

#### Scenario: Link without protocol
- **WHEN** the text has no `http://` or `https://`
- **THEN** it is rejected.

#### Scenario: Channel or search
- **WHEN** the link is a channel, a handle, a search or a playlist identity without a playlist page
- **THEN** it is rejected as neither a supported video nor a supported playlist.

#### Scenario: Malformed identity
- **WHEN** a video identity does not have 11 valid characters, or a playlist identity has invalid characters
- **THEN** the link is rejected.

#### Scenario: Shortened link with playlist
- **WHEN** a `youtu.be` link also contains a playlist identity
- **THEN** it is treated as ambiguous.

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

#### Scenario: Entry with one time field
- **WHEN** an entry has a link and only one more field, such as `URL;01:30`
- **THEN** it is rejected, because a range needs both semicolons.

#### Scenario: Entry with blank range
- **WHEN** both time fields of an entry are blank
- **THEN** the whole video is requested.

#### Scenario: Equivalent links
- **WHEN** two entries identify the same video through different link forms, without different ranges
- **THEN** the second one is reported as a duplicate of the first line.

#### Scenario: Review declined
- **WHEN** the user does not accept importing only the valid entries
- **THEN** nothing is imported and the previous source is retained.

#### Scenario: Other encoding
- **WHEN** the file cannot be read as UTF-8
- **THEN** the import fails with an explanation.

### Requirement: Playlist expansion
The system SHALL read the entries of a playlist when the download starts and process them in the order reported by YouTube.

#### Scenario: Empty playlist
- **WHEN** the playlist has no entries or cannot be read
- **THEN** the session fails with an explanation.

#### Scenario: Unavailable entry
- **WHEN** an entry has no valid video identity or its video is unavailable
- **THEN** it is reported as failed and the following entries are processed.

#### Scenario: Position
- **WHEN** some entries of the playlist fail
- **THEN** the other files keep the number of their original position.
