## MODIFIED Requirements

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
