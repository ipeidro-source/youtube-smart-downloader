# media-container

## Purpose

Produce a validated multimedia output with the selected container and expected video, audio and subtitle tracks.

## Requirements

### Requirement: Output container
When the video is downloaded, the system SHALL produce the requested MKV or MP4 container with one video stream and the selected audio and subtitle tracks, irrespective of track count.

#### Scenario: Multiple tracks
- **WHEN** multiple audio/subtitle tracks are selected for MP4 or MKV
- **THEN** the requested container and available selected tracks are retained.

#### Scenario: Compatible streams
- **WHEN** selected streams are compatible with the requested container
- **THEN** they are copied where applicable.

#### Scenario: Incompatible MP4 codecs
- **WHEN** selected media require conversion for MP4
- **THEN** necessary conversion is performed to produce the requested output.

#### Scenario: MP4 video
- **WHEN** MP4 is requested
- **THEN** H.264, H.265, AV1 and VP9 video is copied and any other codec is converted to H.264.

#### Scenario: MP4 audio
- **WHEN** MP4 is requested
- **THEN** AAC, Opus, MP3, AC-3, E-AC-3 and ALAC audio is copied and any other codec is converted to AAC, only for the tracks that need it.

#### Scenario: MKV streams
- **WHEN** MKV is requested
- **THEN** video and audio are copied without conversion.

### Requirement: Output validation
When the video is downloaded, the system SHALL structurally validate nonempty media, container, expected stream counts, language metadata, default audio and positive duration before successful publication. Structural validation does not establish full decodability, spoken language or universal playback compatibility.

#### Scenario: Invalid output
- **WHEN** the staged media lacks the required video/audio tracks or has incorrect expected structure
- **THEN** it is not accepted as a successful output.

#### Scenario: Short output
- **WHEN** known expected duration exceeds actual duration by more than the greater of two seconds or five percent
- **THEN** the result is rejected as incomplete.

#### Scenario: Language metadata
- **WHEN** the expected tracks are present
- **THEN** container language tags and full language identifiers are checked without claiming speech recognition.

#### Scenario: Track count
- **WHEN** the file has more than one video stream, or a number of audio or subtitle tracks different from the plan
- **THEN** it is rejected.

### Requirement: Track labels
When the video is downloaded, the system SHALL label each audio and subtitle track with its detected language, keeping the regional variant.

#### Scenario: Regional variant
- **WHEN** a track is `es-419`
- **THEN** the container language is `spa` and the title of the track is `es-419`.

#### Scenario: Unknown language
- **WHEN** the language of a track is not known
- **THEN** the container language is `und`.

#### Scenario: Default audio
- **WHEN** several audio tracks are included
- **THEN** only the playback preference is marked as default.

#### Scenario: Source metadata
- **WHEN** the output is assembled
- **THEN** the title, description and other global metadata of the source are not copied to the file.

#### Scenario: Audio files
- **WHEN** only the audio is requested
- **THEN** the validation and the labels are the ones of `audio-files`, without a track title.
