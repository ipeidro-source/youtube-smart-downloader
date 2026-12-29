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
The system SHALL say that narrator tracks were ignored when a requested language is missing only for that reason.

#### Scenario: Omitted video
- **WHEN** a video is omitted, and a requested language only has narrator tracks, which are ignored
- **THEN** the reason names that language, says that it is only available with a narrator, and says which advanced setting to turn off to accept it.

#### Scenario: Some languages available
- **WHEN** a requested language is missing for that reason, and the video or another language is downloaded
- **THEN** the log says that the missing language is only available with a narrator.

#### Scenario: Available languages
- **WHEN** the reason lists the audio languages of the video
- **THEN** the ignored tracks are not listed as available.

#### Scenario: Every track has a narrator
- **WHEN** all the independent audio tracks of the video are narrator tracks, and they are ignored
- **THEN** the reason does not say that the video has no independent audio tracks, and does not suggest using its original audio.

#### Scenario: Other missing languages
- **WHEN** a requested language is missing and has no narrator track either
- **THEN** the explanation does not mention the narrator for it.
