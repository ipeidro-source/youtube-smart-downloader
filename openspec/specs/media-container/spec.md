# media-container

## Purpose

Produce a validated multimedia output with the selected container and expected video, audio and subtitle tracks.

## Requirements

### Requirement: Output container
The system SHALL produce the requested MKV or MP4 container with one video stream and the selected audio and subtitle tracks, irrespective of track count.

#### Scenario: Multiple tracks
- **WHEN** multiple audio/subtitle tracks are selected for MP4 or MKV
- **THEN** the requested container and available selected tracks are retained.

#### Scenario: Compatible streams
- **WHEN** selected streams are compatible with the requested container
- **THEN** they are copied where applicable.

#### Scenario: Incompatible MP4 codecs
- **WHEN** selected media require conversion for MP4
- **THEN** necessary conversion is performed to produce the requested output.

### Requirement: Output validation
The system SHALL structurally validate nonempty media, container, expected stream counts, language metadata, default audio and positive duration before successful publication. Structural validation does not establish full decodability, spoken language or universal playback compatibility.

#### Scenario: Invalid output
- **WHEN** the staged media lacks the required video/audio tracks or has incorrect expected structure
- **THEN** it is not accepted as a successful output.

#### Scenario: Short output
- **WHEN** known expected duration exceeds actual duration by more than the greater of two seconds or five percent
- **THEN** the result is rejected as incomplete.

#### Scenario: Language metadata
- **WHEN** the expected tracks are present
- **THEN** container language tags and full language identifiers are checked without claiming speech recognition.
