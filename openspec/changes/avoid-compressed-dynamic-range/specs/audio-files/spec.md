## MODIFIED Requirements

### Requirement: Audio format
The system SHALL copy the audio without conversion, to M4A if the codec is AAC and to an Opus file (`.opus`) if it is Opus. Tracks with any other codec SHALL be discarded before the selection. The selected quality SHALL decide which track is preferred whenever the rules of `audio-selection` compare bitrates, also for Original and Automatic: with "Most compatible (M4A)", AAC goes before Opus and then the highest bitrate; with "Best quality", only the highest bitrate counts.

#### Scenario: AAC and Opus
- **WHEN** "Most compatible (M4A)" is selected and the language has AAC and Opus tracks
- **THEN** the AAC track with the highest bitrate is saved as `.m4a`, also if an Opus one has a higher bitrate.

#### Scenario: Best quality
- **WHEN** "Best quality" is selected and the language has AAC and Opus tracks
- **THEN** the one with the highest reported bitrate is saved without converting it, as `.opus` or `.m4a` according to its codec.

#### Scenario: Only Opus
- **WHEN** the selected language only has Opus tracks
- **THEN** the one with the highest bitrate is saved as `.opus`, with any quality.

#### Scenario: Language before codec
- **WHEN** another language has a more compatible track, or one with a higher bitrate, than the requested one
- **THEN** a track of the requested language is saved.

#### Scenario: Original audio
- **WHEN** Original is requested, and the marked original track is Opus while another one is AAC
- **THEN** the original one is saved.

#### Scenario: Other codecs
- **WHEN** a selected language has Opus and another codec, such as E-AC-3, with a higher bitrate
- **THEN** the Opus track is saved.

#### Scenario: No supported codec
- **WHEN** a selected language has neither AAC nor Opus
- **THEN** nothing is converted and the language counts as missing, also for the missing-audio policy, and the reason says that it is not available in a supported format.

#### Scenario: Automatic
- **WHEN** Automatic is requested and the tracks with the highest preference of the extractor are AAC and Opus
- **THEN** the selected quality decides between them, and a track with a lower preference is never saved.

#### Scenario: Compressed dynamic range
- **WHEN** some of the tracks of the selected language, in a supported format, have a compressed dynamic range (DRC) and others do not
- **THEN** the selected quality only decides between the others, also in the other scenarios of this requirement, as `audio-selection` describes.

### Requirement: Audio file
The system SHALL name each audio file like the video of the same request, followed by the language label of the track. If the video offers several tracks with the same label and format, only the one with the highest bitrate SHALL have that name, and any other one SHALL add an ending: `original` if it is the track that Original gives, and otherwise `automatic`. The system SHALL validate each file before publishing it.

#### Scenario: Name
- **WHEN** Spanish (any region) is requested and the track has the label `es-419`
- **THEN** the name ends in `[id].es-419` and the extension, after the same title, position and range that the video would have.

#### Scenario: Original with the name of another track
- **WHEN** Spanish (any region) and Original give two different M4A tracks with the label `es`
- **THEN** the names end in `[id].es.m4a` and `[id].es.original.m4a`.

#### Scenario: Automatic with the name of another track
- **WHEN** Automatic gives a third M4A track with the label `es`
- **THEN** its name ends in `[id].es.automatic.m4a`.

#### Scenario: Original and Automatic with the same track
- **WHEN** Original and Automatic give the same track, and it is not the one with the highest bitrate of its label and format
- **THEN** there is one file with the ending `original`, also if only Automatic was requested.

#### Scenario: Equal or unknown bitrates
- **WHEN** several tracks with the same label and format have the same audio bitrate, or it is not known
- **THEN** the total bitrate decides, an unknown bitrate is the lowest one and, if they are still equal, the last one that the source offers has the name without ending, as in the selection of a language.

#### Scenario: Compressed dynamic range
- **WHEN** several tracks have the same label and format, and some of them have a compressed dynamic range (DRC)
- **THEN** any track without DRC counts as having a higher bitrate than the ones with it, also in the other scenarios of this requirement.

#### Scenario: Original with compressed dynamic range
- **WHEN** Spanish (any region) gives an M4A track without DRC, and Original gives another M4A track with the same label, with DRC and a higher bitrate, because it is the only one with an original marker
- **THEN** the first name has no ending, and the second one has the ending `original`.

#### Scenario: Different formats
- **WHEN** two selected tracks have the same label and one is AAC and the other one Opus, each with the highest bitrate of its format
- **THEN** the names only differ in the extension.

#### Scenario: Order and sessions
- **WHEN** the same languages are requested in another order, or in several sessions, and the tracks of the video have not changed
- **THEN** each track has the same name.

#### Scenario: Only one of the tracks
- **WHEN** only Original, also as fallback, or only Automatic is requested, and the video offers a track with a higher bitrate and the same label and format
- **THEN** the name has the ending.

#### Scenario: Name of an earlier file
- **WHEN** the resulting name already exists in the folder
- **THEN** no other ending or number is tried, and the rule for a file already in the folder applies.

#### Scenario: Unknown language
- **WHEN** the track has no language label
- **THEN** the name has no language, but it has the ending if the track needs one, and the log and the report say that it is unknown.

#### Scenario: Valid file
- **WHEN** the file is ready
- **THEN** it is published only if it has exactly one stream, which is audio with the expected codec and language code, the expected container and a positive duration.

#### Scenario: Duration
- **WHEN** the duration is shorter than the expected one, or a fragment is also longer, beyond the greater of two seconds or five percent
- **THEN** the file is not published.

#### Scenario: Fragment
- **WHEN** a range is requested
- **THEN** the file only has that part, with the same approximate cut and the same checks of the range as in a video.

#### Scenario: Metadata
- **WHEN** the file is created
- **THEN** it has the language code of the track, and no title or other metadata of the source.
