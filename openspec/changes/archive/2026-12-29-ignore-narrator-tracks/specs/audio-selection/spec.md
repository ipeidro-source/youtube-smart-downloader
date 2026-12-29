## ADDED Requirements

### Requirement: Narrator tracks
The system SHALL recognize the tracks that the extractor describes as descriptive audio, in which a narrator tells what happens on screen. While "Ignore narrator tracks" is on, the selection of audio and the names of the audio files SHALL work as if the source did not offer them. While it is off, they SHALL be treated as any other track of their language and region.

#### Scenario: Higher bitrate
- **WHEN** the option is on, and a requested language has a normal track and a narrator track with a higher bitrate
- **THEN** the normal track is selected, in a video and when only the audio is requested, with any audio quality.

#### Scenario: Normal track with compressed dynamic range
- **WHEN** the option is on, and the only track of the language that is not a narrator track has a compressed dynamic range
- **THEN** that track is selected.

#### Scenario: Only a narrator track
- **WHEN** the option is on, and every track of a requested language is a narrator track
- **THEN** the language counts as missing, also for the missing-audio policy.

#### Scenario: Original, Automatic and fallback
- **WHEN** the option is on, and Original or Automatic is requested, or the original audio is used because no requested language is available
- **THEN** a narrator track is never selected, even if there is no other one.

#### Scenario: Option off
- **WHEN** the option is off, and a requested language has a normal track and a narrator track
- **THEN** the rule of compressed dynamic range, the configured audio quality and the bitrate decide between them, without considering the narrator.

#### Scenario: Region with the option off
- **WHEN** the option is off, and the source offers a narrator track in Spanish from Spain
- **THEN** it is eligible for Spanish (Spain) and for Spanish (any region), and not for another region.

#### Scenario: Original and Automatic with the option off
- **WHEN** the option is off, and Original or Automatic is requested
- **THEN** the original marker and the language preference of the extractor still go first.

#### Scenario: Track without a mark
- **WHEN** the extractor does not describe a track as descriptive audio
- **THEN** it is treated as a normal track.

#### Scenario: Audio already archived
- **WHEN** a video or an audio language is archived and the user changes the option
- **THEN** it is still archived, and its file does not change.

### Requirement: Explanation of ignored narrator tracks
When a requested language is missing with "Ignore narrator tracks" on, and the same request would select a narrator track of that language with it off, the system SHALL say that the language is missing because its narrator tracks are ignored, and which advanced setting to turn off.

#### Scenario: Omitted video
- **WHEN** a video is omitted and a requested language is missing for that reason
- **THEN** the reason of the omitted video names that language and says it.

#### Scenario: Some languages available
- **WHEN** a requested language is missing for that reason, and another one is downloaded, is archived or was already in the folder, or the original audio is used instead
- **THEN** the log names the missing language and says it.

#### Scenario: Normal track in another format
- **WHEN** only the audio is requested, the normal track of the language has a format that is not supported and its narrator track has a supported one
- **THEN** the language is missing for that reason, and it is explained in the same way.

#### Scenario: Narrator track in another format
- **WHEN** only the audio is requested, and no track of the language, not even the narrator one, has a supported format
- **THEN** the reason is that the language is not available in a supported format, without mentioning the setting.

#### Scenario: Original and Automatic
- **WHEN** Original or Automatic is requested, and it is missing because all the tracks that it could select are ignored
- **THEN** it is explained in the same way as a language.

#### Scenario: Original audio as fallback
- **WHEN** a video is omitted because the missing-audio policy is to use the original audio, but all the tracks that it could select are ignored
- **THEN** the reason also says that this audio has a narrator, and which advanced setting to turn off to use it.

#### Scenario: Other missing languages
- **WHEN** a requested language is missing and turning the setting off would not make it available
- **THEN** the explanation does not say that turning it off helps with that language.

## MODIFIED Requirements

### Requirement: Missing audio explanation
The system SHALL explain why a video is omitted for lack of audio, distinguishing a video without independent audio tracks from one that lacks the requested languages.

#### Scenario: Requested languages not available
- **WHEN** a video is omitted because none of the requested audio languages is available, but it has independent audio tracks
- **THEN** the reason says that the requested languages are not available and lists each available audio language once, without the ones that only have ignored narrator tracks.

#### Scenario: Generic track of a regional language
- **WHEN** Spanish (Spain) is requested and the video offers a track labeled only as generic Spanish
- **THEN** the video is still omitted, and the reason also mentions the "Spanish (any region)" option.

#### Scenario: Tracks without language
- **WHEN** the requested languages are not available and some audio tracks have no language label
- **THEN** the reason lists them as unknown language.

#### Scenario: No independent audio
- **WHEN** a video has no independent audio tracks, not even ignored narrator tracks
- **THEN** the reason is that there are no independent audio tracks.

#### Scenario: What to change
- **WHEN** a video with independent audio tracks that are not ignored is omitted because none of the requested languages is available
- **THEN** the reason also says that "Use original/default", in "If no requested audio" of the advanced settings, downloads it with its original audio.

#### Scenario: Nothing to change
- **WHEN** the video has no independent audio tracks
- **THEN** the reason does not suggest that setting, because it would not help.

#### Scenario: Every track has a narrator
- **WHEN** a video is omitted, and all its independent audio tracks are ignored narrator tracks
- **THEN** the reason says that the requested languages are not available and that the only audio of the video has a narrator and is ignored, and does not suggest "Use original/default".
