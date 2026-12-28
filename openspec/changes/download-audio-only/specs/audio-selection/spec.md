## MODIFIED Requirements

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
