## ADDED Requirements

### Requirement: Recognized original marker
The system SHALL consider that a track is explicitly marked as original if its description has the original marker of the extractor, or if the extractor gives it the language preference that it reserves for original tracks. Any other preference SHALL NOT be a marker.

#### Scenario: Marked by its preference
- **WHEN** Original is requested and a track has the preference for original tracks, but its description does not have the marker
- **THEN** it is eligible as a marked original track and is reported as verified metadata evidence.

#### Scenario: One recording offered in several ways
- **WHEN** the source offers the original audio as several formats, all with the preference for original tracks, and there are no other tracks with that language
- **THEN** its language and Original select the same format, in a video and when only the audio is requested.

#### Scenario: Default track
- **WHEN** the extractor gives a track the preference of the default audio, but not the one of the original
- **THEN** it is not reported as verified original audio.
