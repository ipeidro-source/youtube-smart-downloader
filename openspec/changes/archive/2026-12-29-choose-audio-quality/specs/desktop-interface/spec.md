## MODIFIED Requirements

### Requirement: What to download
The system SHALL let the user choose in the main window what to download: the video or only another content that the application offers. The choice applies to every kind of source and to the next download.

#### Scenario: Subtitles only
- **WHEN** the user opens the options of "What to download"
- **THEN** "Video" and "Subtitles only" are available.

#### Scenario: Startup
- **WHEN** the application starts
- **THEN** "Video" is selected, whatever was used the last time.

#### Scenario: Controls that do not apply
- **WHEN** the user selects "Subtitles only"
- **THEN** the controls of audio languages, quality and format are disabled and still show their values.

#### Scenario: Back to video
- **WHEN** the user selects "Video" again
- **THEN** every control is enabled as before, with the values that it had.

#### Scenario: Values kept
- **WHEN** the preferences are saved while some controls are disabled
- **THEN** the values of those controls are saved without changes.

#### Scenario: Source and range
- **WHEN** the user changes what to download
- **THEN** the source, the imported list and the range do not change.

#### Scenario: Active download
- **WHEN** the user changes what to download while a download is running
- **THEN** that download continues with the choice that it started with.

### Requirement: Local preferences
The system SHALL retain supported download preferences locally, normalize invalid values and preserve supported earlier settings; source URLs and temporal ranges are not persistent preferences.

#### Scenario: Fresh settings
- **WHEN** no settings exist
- **THEN** Spanish (Spain) default audio and English second, Spanish/English subtitles, MKV, the best available video, "Most compatible (M4A)" for only the audio, "Best quality" for the audio of the videos, skip, automatic impersonation, automatic subtitles off, source subfolder enabled, a wait of 60 seconds before trying again, a pause of 10 seconds between videos and the user's Downloads directory as destination are used.

#### Scenario: Invalid settings
- **WHEN** stored preferences are invalid or unreadable
- **THEN** usable normalized defaults are restored.

#### Scenario: Source change
- **WHEN** the input source changes
- **THEN** manual temporal range fields are reset.

#### Scenario: Preference persistence error
- **WHEN** local preferences cannot be saved
- **THEN** the interface logs and displays a warning without aborting the callback solely because of that save error.

#### Scenario: When they are saved
- **WHEN** the user starts a download, saves the advanced settings or closes the application
- **THEN** the current preferences are saved.

#### Scenario: Settings of an earlier version
- **WHEN** the stored preferences do not include the waits or the qualities of the audio
- **THEN** their defaults are used and the other preferences are kept.

#### Scenario: Wait out of range
- **WHEN** a stored wait is not a whole number within its range
- **THEN** its default is used and the other preferences are kept.

#### Scenario: Unknown audio quality
- **WHEN** a stored quality of the audio is not one of its values
- **THEN** its default is used and the other preferences are kept.

### Requirement: Advanced settings
The system SHALL provide a window, opened from the main one, to configure the missing-audio policy, the audio quality of the videos, impersonation, the wait before trying again (10 to 3600 seconds) and the pause between videos (0 to 600 seconds).

#### Scenario: Open
- **WHEN** the user selects "Advanced settings..."
- **THEN** the window shows the current values and the range of each wait; if it is already open, it is brought to the front.

#### Scenario: Save
- **WHEN** the user saves valid values
- **THEN** they are stored, the window closes and the next download uses them.

#### Scenario: Invalid wait
- **WHEN** the user tries to save a wait that is empty, is not a whole number or is out of range
- **THEN** the window stays open, says which field is wrong and its range, and no value is stored.

#### Scenario: Cancel
- **WHEN** the user cancels or closes the window
- **THEN** the previous values are kept.

#### Scenario: Restore defaults
- **WHEN** the user restores the defaults
- **THEN** the fields of this window show their default values, which are stored only if the user saves them.

#### Scenario: Active download
- **WHEN** the user saves changes while a download is running
- **THEN** that download keeps the values that it started with.

#### Scenario: Late profiles
- **WHEN** the available impersonation profiles are discovered while the window is open
- **THEN** they are added to the list without losing the changes of the user.

#### Scenario: Audio of the videos
- **WHEN** the user opens "Audio in videos"
- **THEN** "Best quality", by default, and "Most compatible (AAC)" are available, and the window says that the choice does not affect "Audio only".

## ADDED Requirements

### Requirement: Quality option
The system SHALL offer in the main window one option called "Quality", whose values depend on what to download, and SHALL keep a separate value for the video and for only the audio.

#### Scenario: Video
- **WHEN** "Video" is selected
- **THEN** "Quality" offers best available, 1080p, 720p and 480p, as limits of the resolution.

#### Scenario: Audio only
- **WHEN** "Audio only" is selected
- **THEN** "Quality" is enabled and offers "Most compatible (M4A)", by default, and "Best quality".

#### Scenario: Subtitles only
- **WHEN** "Subtitles only" is selected
- **THEN** "Quality" is disabled and shows the value of the video.

#### Scenario: Values of each choice
- **WHEN** the user selects a quality, changes what to download and goes back
- **THEN** "Quality" shows the value that this choice had.

#### Scenario: Next start
- **WHEN** the application starts again
- **THEN** the values of the video and of only the audio are the ones used the last time.
