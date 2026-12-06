# audio-selection

## Purpose

Select independent audio tracks using source metadata and preserve the requested order and playback preference.

## Requirements

### Requirement: Requested audio
The system SHALL require at least one requested audio language and select matching available independent audio tracks without silently substituting unrelated languages.

#### Scenario: Regional matching
- **WHEN** Spanish (Spain) is requested but only generic Spanish is labeled
- **THEN** that generic track does not satisfy the request.

#### Scenario: Partial availability
- **WHEN** some but not all requested languages are available
- **THEN** available tracks are included and missing languages are reported.

#### Scenario: Duplicate track
- **WHEN** two requests resolve to the same track
- **THEN** the track is included once.

#### Scenario: Matching tracks with different bitrates
- **WHEN** several independent tracks match a requested language
- **THEN** the track with the highest reported audio bitrate, using total bitrate to break ties, is selected.

#### Scenario: Generic Spanish
- **WHEN** Spanish (any region) is requested
- **THEN** a matching regional or generic Spanish track may be selected by bitrate without preferring Spain.

### Requirement: Playback preference
The system SHALL preserve requested track order and assign one default audio track, using the first available requested track if the preferred track is absent.

#### Scenario: Preferred audio missing
- **WHEN** the preferred requested audio is absent but another requested audio is available
- **THEN** the first available requested audio becomes default.

### Requirement: Missing audio policy
The system SHALL apply the skip or original-audio fallback policy only when no requested audio can be selected; fallback SHALL NOT establish verification of the missing requested language.

#### Scenario: Skip
- **WHEN** no requested track is available and skip is selected
- **THEN** the video is omitted.

#### Scenario: Fallback
- **WHEN** no requested track is available and fallback is selected
- **THEN** an available original/default choice may be used without claiming the requested language was verified.

### Requirement: Language evidence
The system SHALL use source metadata for language evidence; original-audio verification requires an explicit source marker.

#### Scenario: Unverified original
- **WHEN** no explicit original-audio marker is available
- **THEN** the original/default choice is not presented as verified original audio.

#### Scenario: Original marker
- **WHEN** Original is requested and explicitly marked original tracks exist
- **THEN** selection is restricted to those tracks and the selected original marker is reported as verified metadata evidence.

#### Scenario: Automatic audio
- **WHEN** Automatic is requested
- **THEN** the selected independent track follows the extractor's reported language preference, then audio bitrate and total bitrate, and is not reported as verified original audio.
