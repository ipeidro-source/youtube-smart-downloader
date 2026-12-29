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
- **WHEN** the video is downloaded and several independent tracks match a requested language
- **THEN** the track with the highest reported audio bitrate, using total bitrate to break ties, is selected.

#### Scenario: Generic Spanish
- **WHEN** Spanish (any region) is requested
- **THEN** a matching regional or generic Spanish track may be selected by bitrate without preferring Spain.

#### Scenario: Any region
- **WHEN** a language is requested without region, such as English or Portuguese
- **THEN** tracks labeled with that language and any region are eligible.

#### Scenario: Specific region
- **WHEN** a regional variant is requested, such as English (United States), and only another region or the generic language exists
- **THEN** the request is not satisfied.

#### Scenario: Latin American Spanish
- **WHEN** Spanish (Latin America) is requested and the tracks are labeled with a country, such as `es-MX`
- **THEN** they do not satisfy the request; Spanish (any region) accepts them.

#### Scenario: Track without language
- **WHEN** an independent audio track has no language label
- **THEN** it does not satisfy a request for a specific language.

#### Scenario: Only the audio
- **WHEN** only the audio is requested, for a language, Original or Automatic
- **THEN** only the tracks in a supported format are eligible, and the codec is compared before the bitrate, as `audio-files` describes.

### Requirement: Playback preference
The system SHALL preserve requested track order and assign one default audio track, using the first available requested track if the preferred track is absent.

#### Scenario: Preferred audio missing
- **WHEN** the preferred requested audio is absent but another requested audio is available
- **THEN** the first available requested audio becomes default.

#### Scenario: Preferred audio shared by two requests
- **WHEN** the preferred language resolves to a track already selected by another request
- **THEN** that track is the default one.

### Requirement: Missing audio policy
The system SHALL apply the skip or original-audio fallback policy only when no requested audio can be selected; fallback SHALL NOT establish verification of the missing requested language.

#### Scenario: Skip
- **WHEN** no requested track is available and skip is selected
- **THEN** the video is omitted.

#### Scenario: Fallback
- **WHEN** no requested track is available and fallback is selected
- **THEN** an available original/default choice may be used without claiming the requested language was verified.

#### Scenario: Some audio available
- **WHEN** at least one requested language is available and fallback is selected
- **THEN** no original track is added.

#### Scenario: Fallback evidence
- **WHEN** fallback is used
- **THEN** the report marks the video as fallback, lists the missing languages and does not mark the audio as verified.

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
- **THEN** the selected independent track follows the extractor's reported language preference, then audio bitrate and total bitrate (when only the audio is requested, the codec is compared before both, as `audio-files` describes), and is not reported as verified original audio.

### Requirement: Missing audio explanation
The system SHALL explain why a video is omitted for lack of audio, distinguishing a video without independent audio tracks from one that lacks the requested languages.

#### Scenario: Requested languages not available
- **WHEN** a video is omitted because none of the requested audio languages is available, but it has independent audio tracks
- **THEN** the reason says that the requested languages are not available and lists each available audio language once.

#### Scenario: Generic track of a regional language
- **WHEN** Spanish (Spain) is requested and the video offers a track labeled only as generic Spanish
- **THEN** the video is still omitted, and the reason also mentions the "Spanish (any region)" option.

#### Scenario: Tracks without language
- **WHEN** the requested languages are not available and some audio tracks have no language label
- **THEN** the reason lists them as unknown language.

#### Scenario: No independent audio
- **WHEN** a video has no independent audio tracks
- **THEN** the reason is that there are no independent audio tracks.

#### Scenario: What to change
- **WHEN** a video with independent audio tracks is omitted because none of the requested languages is available
- **THEN** the reason also says that "Use original/default", in "If no requested audio" of the advanced settings, downloads it with its original audio.

#### Scenario: Nothing to change
- **WHEN** the video has no independent audio tracks
- **THEN** the reason does not suggest that setting, because it would not help.
