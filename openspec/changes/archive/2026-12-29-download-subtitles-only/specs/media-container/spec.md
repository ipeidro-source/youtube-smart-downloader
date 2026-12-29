## MODIFIED Requirements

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
