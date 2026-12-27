## ADDED Requirements

### Requirement: Subtitle rate limit
The system SHALL request a subtitle again once, after the configured wait, when YouTube rejects it because of too many requests.

#### Scenario: Temporary limit
- **WHEN** a subtitle is answered with HTTP 429 and the request after the wait succeeds
- **THEN** the video includes that subtitle, in the selected order.

#### Scenario: Persistent limit
- **WHEN** the second request is also answered with HTTP 429
- **THEN** the video is published without that subtitle, and its following subtitles are requested once, without waiting.

#### Scenario: Next video after a persistent limit
- **WHEN** a subtitle of a later video of the queue is answered with HTTP 429
- **THEN** it has its own wait and second request.

#### Scenario: Cancelled wait
- **WHEN** the user cancels during the wait
- **THEN** the work stops immediately and the media already downloaded is kept.

#### Scenario: Subtitles already downloaded
- **WHEN** a compatible retry finds subtitles downloaded by the previous attempt
- **THEN** they are not requested again.

## MODIFIED Requirements

### Requirement: Embedded subtitles
The system SHALL embed selected available subtitles as selectable tracks, preserving selection order, without publishing subtitle sidecars or marking tracks forced.

#### Scenario: MKV subtitles
- **WHEN** an MKV is produced with subtitles
- **THEN** subtitle tracks use SubRip and are non-default and non-forced.

#### Scenario: MP4 subtitles
- **WHEN** an MP4 is produced with subtitles
- **THEN** tracks use mov_text and are selectable and non-forced; the first track may be enabled by the muxer and automatic display depends on the player.

#### Scenario: Subtitle not downloaded
- **WHEN** an available selected subtitle cannot be downloaded
- **THEN** the video is published with the other selected tracks, and the log, the summary and the report say which subtitle is missing and why.

#### Scenario: Subtitle failure
- **WHEN** a downloaded subtitle cannot be converted or embedded
- **THEN** the video fails rather than silently dropping the track.

#### Scenario: Origin
- **WHEN** subtitles are selected
- **THEN** the log and the report state whether each one is published or automatic.
