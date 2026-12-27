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
- **WHEN** no subtitle language is selected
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
The system SHALL embed selected available subtitles as selectable tracks, preserving selection order, without publishing subtitle sidecars or marking tracks forced.

#### Scenario: MKV subtitles
- **WHEN** an MKV is produced with subtitles
- **THEN** subtitle tracks use SubRip and are non-default and non-forced.

#### Scenario: MP4 subtitles
- **WHEN** an MP4 is produced with subtitles
- **THEN** tracks use mov_text and are selectable and non-forced; the first track may be enabled by the muxer and automatic display depends on the player.

#### Scenario: Subtitle failure
- **WHEN** an available selected subtitle cannot be downloaded or embedded
- **THEN** the video fails rather than silently dropping the track.

#### Scenario: Origin
- **WHEN** subtitles are selected
- **THEN** the log and the report state whether each one is published or automatic.
