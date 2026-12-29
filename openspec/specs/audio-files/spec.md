# audio-files Specification

## Purpose
Download only the audio of a source, as one file for each different track that the selected languages give, without its video and without converting it.

## Requirements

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

### Requirement: Audio failures and recovery
The system SHALL save the languages that it can get when others fail, and SHALL apply to the audio the cancellation, recovery, complete media and block rules of a video download.

#### Scenario: One language fails
- **WHEN** the audio of one language cannot be downloaded or validated, for a reason other than a block by YouTube
- **THEN** the others are saved, and the log and the report say which one failed and why.

#### Scenario: Limit of YouTube
- **WHEN** YouTube rejects the audio because of too many requests
- **THEN** it is requested once more after the configured wait. If it is rejected again, the video is reported as failed, its files already saved are kept and archived, and the list stops.

#### Scenario: Missing part
- **WHEN** a part of the audio could not be acquired completely
- **THEN** that language fails and no file with a gap is published.

#### Scenario: Retry
- **WHEN** the user repeats an interrupted download of a whole audio with the same folder and options
- **THEN** the finished languages are not requested again, and the partial one continues where possible.

#### Scenario: Partial work of another choice
- **WHEN** partial work of the video exists in the folder
- **THEN** it is not mixed with the one of the audio.

#### Scenario: Cancellation
- **WHEN** the user cancels after some files were saved
- **THEN** those files are kept and archived.

#### Scenario: Rejected file
- **WHEN** the audio of a language was acquired, but its finished file fails the validation
- **THEN** that language fails, and a compatible retry acquires its audio again. The languages already saved do not change.

### Requirement: Audio results
The system SHALL report the result of each video and of each selected language.

#### Scenario: Saved
- **WHEN** at least one file is saved and there is no persistent block
- **THEN** the video counts as downloaded; if another language failed, the summary also counts it as incomplete.

#### Scenario: Nothing new
- **WHEN** nothing is saved or fails, and at least one selected language, or the original audio used as fallback, is archived or its file was already there
- **THEN** the video counts as already in the folder if any of those files was found there without being archived, and otherwise as archived.

#### Scenario: Nothing saved because of a failure
- **WHEN** no file is saved and at least one language failed
- **THEN** the video counts as failed, with the reason of each language.

#### Scenario: Progress
- **WHEN** a video has several languages
- **THEN** the progress bar advances with each one and does not go back.

#### Scenario: Report
- **WHEN** a session with only audio ends
- **THEN** its report says that only the audio was requested and, for each file, its language, codec, bitrate and result.
