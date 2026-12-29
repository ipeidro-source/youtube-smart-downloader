## MODIFIED Requirements

### Requirement: Audio only
When only the audio is requested, the system SHALL save one file for each different track that the selected audio languages give, and SHALL NOT request video or subtitles. The language, missing-audio, evidence and explanation rules of `audio-selection` apply. The requirements about video quality, the container, validation and track labels of `media-container`, playback preference, subtitles and the archive of videos do not apply.

#### Scenario: One language
- **WHEN** one available language is selected
- **THEN** one audio file is saved and no video is requested.

#### Scenario: Two languages
- **WHEN** two available languages are selected
- **THEN** one file is saved for each one, in the selected order.

#### Scenario: Missing language
- **WHEN** some selected languages are available and others are not
- **THEN** the available ones are saved and the others are reported as missing.

#### Scenario: No requested language
- **WHEN** none of the selected languages is available
- **THEN** the video is skipped or its original audio is saved, according to the missing-audio policy, with the same explanation as in a video download.

#### Scenario: Same language twice
- **WHEN** two requests give the same track
- **THEN** one file is saved for both.

#### Scenario: Different tracks with the same language
- **WHEN** two requests, such as Original and Spanish (any region), give different tracks with the same language label, which are the ones that the source offers as separate formats
- **THEN** both are saved, the file of one does not archive the request of the other, and the log and the report identify each file by its language, its ending if it has one, and its format.

#### Scenario: No eligible video quality
- **WHEN** the video has no independent video stream within the selected quality
- **THEN** its audio is saved.

#### Scenario: No independent audio
- **WHEN** the video only has formats that combine video and audio
- **THEN** it is skipped, and the reason is that there are no independent audio tracks.

#### Scenario: Sources
- **WHEN** the source is a video, a playlist or an imported TXT file
- **THEN** the audio of each video is saved, in the order of the source.

#### Scenario: Active live stream
- **WHEN** the source is actively live
- **THEN** its audio is not downloaded and the video is reported as failed.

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
