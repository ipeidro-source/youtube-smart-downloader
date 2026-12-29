# subtitle-selection

## Purpose

Select optional published or automatically provided subtitles and embed available selected tracks in the downloaded media.

## Requirements

### Requirement: Subtitle preference
The system SHALL select matching requested subtitle languages, prefer published captions and use automatic captions only when enabled.

#### Scenario: Published captions available
- **WHEN** published and automatic matching captions exist
- **THEN** published captions take precedence.

#### Scenario: Automatic disabled
- **WHEN** only automatic captions exist and automatic subtitles are disabled
- **THEN** the language is reported missing.

#### Scenario: No matching caption
- **WHEN** a requested caption language is unavailable
- **THEN** available selected subtitles remain eligible and the missing language is reported.

#### Scenario: Live chat
- **WHEN** source metadata includes live-chat captions
- **THEN** live chat is not selected as a subtitle track.

#### Scenario: No subtitles requested
- **WHEN** the video is downloaded and no subtitle language is selected
- **THEN** the video is downloaded without subtitles, even if they exist.

#### Scenario: Exact variant first
- **WHEN** a language is requested without region and captions exist with the exact label and with regional labels
- **THEN** the exact label is selected.

#### Scenario: Published regional caption
- **WHEN** a language is requested without region, only a regional caption is published and an automatic one has the exact label
- **THEN** the published one is selected.

#### Scenario: Regional request
- **WHEN** a regional variant is requested and only the generic caption exists
- **THEN** the language is reported missing.

#### Scenario: Same caption twice
- **WHEN** two requests resolve to captions with the same language label
- **THEN** the caption is included once.

#### Scenario: Independence from audio
- **WHEN** the subtitle languages differ from the audio languages
- **THEN** both selections are applied independently.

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

### Requirement: Subtitle rate limit
The system SHALL request a subtitle again once, after the configured wait, when YouTube rejects it because of too many requests.

#### Scenario: Temporary limit
- **WHEN** a subtitle is answered with HTTP 429 and the request after the wait succeeds
- **THEN** that subtitle is obtained; in a video download, the video includes it in the selected order.

#### Scenario: Persistent limit
- **WHEN** the second request is also answered with HTTP 429
- **THEN** the following subtitles of that video are requested once, without waiting; in a video download, the video is published without the ones not obtained.

#### Scenario: Next video after a persistent limit
- **WHEN** a subtitle of a later video of the queue is answered with HTTP 429
- **THEN** it has its own wait and second request.

#### Scenario: Cancelled wait
- **WHEN** the user cancels during the wait
- **THEN** the work stops immediately and the media already downloaded is kept.

#### Scenario: Subtitles already downloaded
- **WHEN** a compatible retry finds subtitles downloaded by the previous attempt
- **THEN** they are not requested again.

#### Scenario: Only the subtitles
- **WHEN** only the subtitles are requested and YouTube does not deliver any subtitle of a video because of a persistent limit
- **THEN** the list stops, as `subtitle-files` describes.
