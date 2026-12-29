# subtitle-files Specification

## Purpose
Download only the subtitles of a source, as separate SubRip files, without its video or audio.

## Requirements

### Requirement: Subtitles only
When only the subtitles are requested, the system SHALL save each selected available subtitle as a SubRip file and SHALL NOT request video or audio. The language rules of `subtitle-selection` apply. The requirements about audio selection, video quality, output container and the archives of videos and audio do not apply.

#### Scenario: Two languages
- **WHEN** two available subtitle languages are selected
- **THEN** one SRT file is saved for each one, and no video or audio is requested.

#### Scenario: Video without the requested audio
- **WHEN** the video does not have the selected audio languages or quality
- **THEN** its subtitles are saved.

#### Scenario: No language selected
- **WHEN** the user starts the download without any subtitle language
- **THEN** the download does not start and the message asks for at least one.

#### Scenario: Sources
- **WHEN** the source is a video, a playlist or an imported TXT file
- **THEN** the subtitles of each video are saved, in the order of the source.

#### Scenario: Automatic subtitle
- **WHEN** a selected language only has an automatic subtitle and automatic subtitles are enabled
- **THEN** it is saved, and the log and the report say that it is automatic.

#### Scenario: Active live stream
- **WHEN** the source is actively live
- **THEN** its subtitles are not downloaded and the video is reported as failed.

### Requirement: Subtitle file
The system SHALL name each subtitle file like the video of the same request, followed by the language label of the subtitle, and SHALL publish it only complete, in UTF-8 and with at least one cue.

#### Scenario: Name
- **WHEN** Spanish (any region) is requested and the subtitle has the label `es-419`
- **THEN** the name ends in `[id].es-419.srt`, after the same title, position and range that the video would have.

#### Scenario: Only one language
- **WHEN** only one language is selected
- **THEN** its label is also in the name.

#### Scenario: Fragment
- **WHEN** a range is requested
- **THEN** the text is clipped to the range and moved to start at zero, as in a video fragment.

#### Scenario: Invalid range
- **WHEN** the range does not fit in the video, or the duration of the video is unknown
- **THEN** that entry fails before requesting any subtitle.

#### Scenario: No text
- **WHEN** a subtitle has no text, or none inside the range
- **THEN** no file is saved for that language, and it counts as failed with that reason.

#### Scenario: Conversion failure
- **WHEN** a downloaded subtitle cannot be converted to SRT
- **THEN** no file is saved for that language, it counts as failed, and the other languages continue.

### Requirement: Existing subtitle files
The system SHALL keep in each folder an archive of the subtitles obtained, by video or range and requested language, separate from the ones of videos and audio, and SHALL NOT overwrite existing files.

#### Scenario: Saved subtitle
- **WHEN** a subtitle file is saved
- **THEN** its language is archived as it was requested, such as Spanish (any region), whether the subtitle is published or automatic.

#### Scenario: Everything archived
- **WHEN** every selected language of an entry of a list is archived
- **THEN** the entry is reported as archived, without requesting the video and without a pause.

#### Scenario: Individual video
- **WHEN** every selected language of an individual video is archived
- **THEN** no subtitle is requested and the video is reported as archived.

#### Scenario: New language
- **WHEN** one selected language is archived and another one is not
- **THEN** only the second one is downloaded.

#### Scenario: Range
- **WHEN** the subtitles of the whole video are archived and a range is requested, or the reverse
- **THEN** they are downloaded.

#### Scenario: Deleted file
- **WHEN** a language is archived and its file was moved or deleted
- **THEN** it is not downloaded again and it is reported as archived.

#### Scenario: Two requests with one file
- **WHEN** two selected languages give the same file and it is saved
- **THEN** both are archived.

#### Scenario: Language no longer offered
- **WHEN** an archived language is not among the subtitles that the video offers now
- **THEN** it counts as archived, not as missing.

#### Scenario: File already in the folder
- **WHEN** the file of a language that is not archived already exists, for example because an earlier version saved it
- **THEN** it does not change, its subtitle is not requested, the log and the report say that it was already there, the language is not archived, and the other languages continue.

#### Scenario: File that appears later
- **WHEN** the file appears after the check and before publishing
- **THEN** it does not change either, and the result is the same.

#### Scenario: Not published
- **WHEN** a language fails, is missing or is cancelled
- **THEN** it is not archived.

#### Scenario: Archive that cannot be written
- **WHEN** a file is saved but the archive cannot be written
- **THEN** the file counts as saved and a warning is shown.

#### Scenario: Video already archived
- **WHEN** the video or the fragment is in the archive of videos of the folder
- **THEN** its subtitles are downloaded.

#### Scenario: Archive without changes
- **WHEN** the subtitles of a video are saved
- **THEN** the archive of videos does not change, and the video can be downloaded later to the same folder.

#### Scenario: Subtitles inside a video
- **WHEN** a video is downloaded with embedded subtitles
- **THEN** they are not added to the archive of subtitles, and their files can be downloaded later.

### Requirement: Subtitle file failures
The system SHALL save the subtitles that it can get when others fail, and SHALL apply the wait and the second request of the subtitle rate limit of `subtitle-selection`.

#### Scenario: One language fails
- **WHEN** one of the selected subtitles cannot be downloaded
- **THEN** the others are saved, and the log and the report say which one failed and why.

#### Scenario: Limit on some languages
- **WHEN** a subtitle is still limited after its second request, and YouTube delivers another one of the same video
- **THEN** the delivered one is saved and the list continues.

#### Scenario: Limit on every language
- **WHEN** a subtitle is still limited after its second request, and YouTube does not deliver any subtitle of that video
- **THEN** it is handled as a persistent block: the video is reported as failed, the following entries are not requested and are reported as not processed, and the message recommends trying again later.

#### Scenario: Stopped list
- **WHEN** the user repeats a stopped list with the same folder and options
- **THEN** the videos whose selected languages are all archived are not requested. The others are inspected again, and only the subtitles that are neither archived nor in the folder are requested.

#### Scenario: Cancellation
- **WHEN** the user cancels after some files were saved
- **THEN** those files are kept and archived, and no incomplete file is left with a final name.

#### Scenario: Temporary data
- **WHEN** the work of a video ends, successfully or not
- **THEN** its temporary data is deleted; if that is not possible, a warning is shown.

### Requirement: Subtitle file results
The system SHALL report the result of each video and of each selected subtitle.

#### Scenario: Saved
- **WHEN** at least one file is saved
- **THEN** the video counts as downloaded; if another language failed, the summary also counts it as incomplete.

#### Scenario: Nothing new
- **WHEN** nothing is saved or fails, and at least one selected language is archived or its file was already there
- **THEN** the video counts as already in the folder if any of those files was found there without being archived, and otherwise as archived.

#### Scenario: Nothing saved because of a failure
- **WHEN** no file is saved and at least one language failed
- **THEN** the video counts as failed, with the reason of each language.

#### Scenario: No requested language
- **WHEN** the video has none of the selected languages and none of them is archived
- **THEN** it is skipped, and the reason lists the languages of its published subtitles or says that it has none.

#### Scenario: Only automatic subtitles
- **WHEN** a video is skipped, but it has automatic subtitles in a selected language and they are not enabled
- **THEN** the reason also names the option "Allow automatic subtitles".

#### Scenario: Language not available
- **WHEN** some selected languages are available and others are not
- **THEN** the ones not available are reported as missing, separately from the ones that failed.

#### Scenario: Report
- **WHEN** a session with only subtitles ends
- **THEN** its report says that only the subtitles were requested and, for each language, whether its file was saved, was already there or archived, failed or is not available.
