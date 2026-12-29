# subtitle-files Specification

## Purpose
Download only the subtitles of a source, as separate SubRip files, without its video or audio.

## Requirements

### Requirement: Subtitles only
When only the subtitles are requested, the system SHALL save each selected available subtitle as a SubRip file and SHALL NOT request video or audio. The language rules of `subtitle-selection` apply. The requirements about audio selection, video quality, output container and the archive of videos do not apply.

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
The system SHALL decide whether a subtitle is needed by its file in the destination, and SHALL NOT overwrite it.

#### Scenario: File already in the folder
- **WHEN** the file of a language already exists
- **THEN** it does not change, its subtitle is not requested, the log and the report say that it was already there, and the other languages continue.

#### Scenario: File that appears later
- **WHEN** the file appears after the check and before publishing
- **THEN** it does not change either, and the result is the same.

#### Scenario: Video already archived
- **WHEN** the video or the fragment is in the archive of the folder
- **THEN** its subtitles are downloaded.

#### Scenario: Archive without changes
- **WHEN** the subtitles of a video are saved
- **THEN** the archive does not change, and the video can be downloaded later to the same folder.

#### Scenario: Deleted file
- **WHEN** the user deletes a subtitle file and repeats the download
- **THEN** it is downloaded again.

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
- **THEN** each video is inspected again, but the files already saved are not requested.

#### Scenario: Cancellation
- **WHEN** the user cancels after some files were saved
- **THEN** those files are kept, and no incomplete file is left with a final name.

#### Scenario: Temporary data
- **WHEN** the work of a video ends, successfully or not
- **THEN** its temporary data is deleted; if that is not possible, a warning is shown.

### Requirement: Subtitle file results
The system SHALL report the result of each video and of each selected subtitle.

#### Scenario: Saved
- **WHEN** at least one file is saved
- **THEN** the video counts as downloaded; if another language failed, the summary also counts it as incomplete.

#### Scenario: Nothing new
- **WHEN** every selected subtitle that the video offers was already in the folder
- **THEN** the summary counts the video as already in the folder, not as archived or downloaded.

#### Scenario: Nothing saved because of a failure
- **WHEN** no file is saved and at least one language failed
- **THEN** the video counts as failed, with the reason of each language.

#### Scenario: No requested language
- **WHEN** the video has none of the selected languages
- **THEN** it is skipped, and the reason lists the languages of its published subtitles or says that it has none.

#### Scenario: Only automatic subtitles
- **WHEN** a video is skipped, but it has automatic subtitles in a selected language and they are not enabled
- **THEN** the reason also names the option "Allow automatic subtitles".

#### Scenario: Language not available
- **WHEN** some selected languages are available and others are not
- **THEN** the ones not available are reported as missing, separately from the ones that failed.

#### Scenario: Report
- **WHEN** a session with only subtitles ends
- **THEN** its report says that only the subtitles were requested and, for each language, whether its file was saved, was already there, failed or is not available.
