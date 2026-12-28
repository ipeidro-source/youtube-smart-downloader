## MODIFIED Requirements

### Requirement: Embedded subtitles
When the video is downloaded, the system SHALL embed selected available subtitles as selectable tracks, preserving selection order, without publishing subtitle sidecars or marking tracks forced.

#### Scenario: MKV subtitles
- **WHEN** an MKV is produced with subtitles
- **THEN** subtitle tracks use SubRip and are non-default and non-forced.

#### Scenario: MP4 subtitles
- **WHEN** an MP4 is produced with subtitles
- **THEN** tracks use mov_text and are selectable and non-forced; the first track may be enabled by the muxer and automatic display depends on the player.

#### Scenario: Subtitle not downloaded
- **WHEN** an available selected subtitle cannot be downloaded
- **THEN** the video is published with the other selected tracks, the log and the report say which subtitle is missing and why, and the summary counts the video.

#### Scenario: Subtitle failure
- **WHEN** a downloaded subtitle cannot be converted or embedded
- **THEN** the video fails rather than silently dropping the track.

#### Scenario: Origin
- **WHEN** subtitles are selected
- **THEN** the log and the report state whether each one is published or automatic.

#### Scenario: Subtitle files
- **WHEN** only the subtitles are requested
- **THEN** they are saved as files, as `subtitle-files` describes, and nothing is embedded.
