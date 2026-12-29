## MODIFIED Requirements

### Requirement: Audio only controls
The system SHALL offer "Audio only" in the option that chooses what to download, and SHALL disable the controls that do not apply without losing their values.

#### Scenario: Available option
- **WHEN** the user opens the options of "What to download"
- **THEN** "Audio only" is available together with the others.

#### Scenario: Controls that do not apply
- **WHEN** the user selects "Audio only"
- **THEN** the controls of subtitles, format and default audio are disabled and still show their values, and the list of audio languages and the quality can be changed.

#### Scenario: Another choice
- **WHEN** the user changes from "Audio only" to another choice
- **THEN** the controls that apply to it are enabled, with the values that they had.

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

### Requirement: Existing audio and archive
The system SHALL keep in each folder an archive of the audio obtained, by video or range, requested language and selected quality, separate from the one of videos, and SHALL NOT overwrite existing files.

#### Scenario: Audio and then video
- **WHEN** the audio of a video was downloaded and the video is requested to the same folder
- **THEN** the video is downloaded.

#### Scenario: Video and then audio
- **WHEN** the video is in the archive of videos and its audio is requested to the same folder
- **THEN** the audio is downloaded.

#### Scenario: Everything archived
- **WHEN** every selected language of an entry of a list is archived for the selected quality
- **THEN** the entry is reported as archived, without requesting the video and without a pause.

#### Scenario: New language
- **WHEN** one selected language is archived and another one is not
- **THEN** only the second one is downloaded.

#### Scenario: Another quality
- **WHEN** a language is archived for one quality, it is requested with the other one and that gives a different track
- **THEN** the new track is downloaded, and the file of the first one does not change.

#### Scenario: Another quality with the same track
- **WHEN** a language is archived for one quality and both qualities give the same track now
- **THEN** it is not downloaded again, it is reported as archived, and it is also archived for the new quality.

#### Scenario: Entry without quality
- **WHEN** an entry of the archive does not say its quality, because it was recorded before this option existed
- **THEN** it counts as "Most compatible (M4A)".

#### Scenario: Range
- **WHEN** the whole audio is archived and a range is requested, or the reverse
- **THEN** it is downloaded.

#### Scenario: Moved file
- **WHEN** a language is archived for the selected quality and its file was moved or deleted
- **THEN** it is not downloaded again.

#### Scenario: Two requests with one file
- **WHEN** two selected languages give the same file
- **THEN** both are archived.

#### Scenario: Original audio as fallback
- **WHEN** the original audio is saved because no selected language is available
- **THEN** it is archived as original audio for the selected quality, not as the missing languages.

#### Scenario: Repetition after a fallback
- **WHEN** that download is repeated and the selected languages are still not available
- **THEN** the video is inspected again to look for them, nothing is downloaded, and it is reported as archived.

#### Scenario: Entry that is not complete
- **WHEN** a list is repeated and some selected language of an entry is not archived, because it was missing, failed or its file was already in the folder
- **THEN** the video is inspected again, and only the audio that is neither archived nor in the folder is downloaded.

#### Scenario: File already in the folder
- **WHEN** the file of a language that is not archived already exists, or appears before publishing
- **THEN** it does not change, the log and the report say that it was already there, the language is not archived, and the others continue.

#### Scenario: Not published
- **WHEN** a language fails, is missing or is cancelled
- **THEN** it is not archived.
