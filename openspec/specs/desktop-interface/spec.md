# desktop-interface

## Purpose

Provide a desktop interface on Windows, Linux and macOS for configuring, starting and monitoring downloads and retaining local preferences.

## Requirements

### Requirement: Desktop workflow
The system SHALL allow source entry/import, track selection and ordering, preferred audio selection, destination, quality, container, missing-audio policy, impersonation and applicable range configuration through the desktop interface. The missing-audio policy and impersonation are in the advanced settings.

#### Scenario: Last audio
- **WHEN** the user attempts to remove the last requested audio
- **THEN** at least one audio remains selected.

#### Scenario: TXT range
- **WHEN** a TXT queue is imported
- **THEN** manual range controls are disabled and imported ranges retained.

#### Scenario: Active job
- **WHEN** a download is already running
- **THEN** a second download is not started through the same interface.

#### Scenario: Language search
- **WHEN** the user types part of a name or a code in the language list
- **THEN** only the matching languages are shown.

#### Scenario: Repeated language
- **WHEN** the user adds a language already in the list
- **THEN** it is selected in the list and not added twice.

#### Scenario: Removed default
- **WHEN** the user removes the default audio language
- **THEN** the first remaining language becomes the default.

#### Scenario: Range controls
- **WHEN** the source is not an individual video or an ambiguous link
- **THEN** the start and end controls are disabled.

#### Scenario: Ambiguous link with range
- **WHEN** the user chooses the playlist of an ambiguous link with a range
- **THEN** the download does not start until the range is cleared.

#### Scenario: Source replaced after import
- **WHEN** the user edits the source after importing a TXT file
- **THEN** the imported queue is discarded.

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

### Requirement: User feedback
The system SHALL present validation errors, status, progress and session results and allow cancellation through the interface.

#### Scenario: Invalid input
- **WHEN** the user attempts to start with invalid source or preferences
- **THEN** the error is displayed and download does not start.

#### Scenario: Close during work
- **WHEN** the user closes the application while work is active
- **THEN** cancellation and worker shutdown are coordinated.

#### Scenario: Session summary
- **WHEN** a session finishes
- **THEN** a dialog shows how many videos were downloaded, already archived, skipped and failed, and where the report is.

#### Scenario: Close declined
- **WHEN** work is active and the user does not confirm closing
- **THEN** the work continues.

#### Scenario: Incomplete results
- **WHEN** some videos were published without a selected subtitle, or some entries were not processed
- **THEN** the summary shows how many, and the reason for the entries not processed.

### Requirement: Tool update notice
The system SHALL show a modal notice when update discovery finds eligible updates of app-managed tools, listing installed and available versions and allowing the user to act now or later.

#### Scenario: Updates available
- **WHEN** startup discovery finds updates and no download or maintenance is running
- **THEN** the notice is shown once in that session.

#### Scenario: Update now
- **WHEN** the user chooses to update now
- **THEN** only the listed tools are updated, to the listed versions, and the tools are checked again.

#### Scenario: Later
- **WHEN** the user chooses later or closes the notice
- **THEN** no tool changes, downloads remain available and the notice is not shown again until the next start.

#### Scenario: Previous update error
- **WHEN** the notice is shown and the last update of a tool failed
- **THEN** it includes that error, until that tool is updated or a later check finds it up to date.

#### Scenario: Download in progress
- **WHEN** discovery finishes while a download is running
- **THEN** the notice waits until the download ends.

#### Scenario: Update for a shadowed copy
- **WHEN** winget maintenance is enabled and offers an update for a yt-dlp copy that is shadowed by a foreign one
- **THEN** the notice states that this update will not change the yt-dlp in use.

#### Scenario: Nothing to announce
- **WHEN** there are no eligible updates
- **THEN** no modal notice is shown, even if a previous update failed.

### Requirement: Damaged managed copy dialog
The system SHALL explain which app-managed tool is altered, missing or unusable and let the user choose another source before downloads are enabled again.

#### Scenario: winget copy available
- **WHEN** the managed copy is damaged and a usable winget copy of that tool exists
- **THEN** "Use the winget copy (version X)" is preselected with its real version and activates that copy with one click.

#### Scenario: winget copy unavailable
- **WHEN** the managed copy is damaged and there is no usable winget copy
- **THEN** reinstalling and any other usable copy are offered and none is preselected.

#### Scenario: Dialog closed
- **WHEN** the user closes the dialog without choosing
- **THEN** no source changes, downloads remain blocked and the alternatives are still accessible.

### Requirement: Tool view
The system SHALL provide a tool view that shows by default only the notices and the actions to try the latest release of each tool, switch to app-managed tools and go back, and places technical details and options in an advanced section.

#### Scenario: Default view
- **WHEN** the user opens the tool view
- **THEN** it shows any notices in non-technical language and the available actions, without paths or channels.

#### Scenario: Advanced section
- **WHEN** the user opens the advanced section
- **THEN** it shows the version, origin and path of the active copy of each tool and of other copies, and the stable or nightly channel of yt-dlp.

#### Scenario: No previous source
- **WHEN** a tool has no previous source to restore
- **THEN** "Go back" is unavailable for that tool.

#### Scenario: Work in progress
- **WHEN** a download or maintenance operation is running
- **THEN** actions that change tools are unavailable.

#### Scenario: Operation result
- **WHEN** a tool operation finishes, fails or is cancelled
- **THEN** the view shows the outcome and the version of the affected tools in use afterwards.

### Requirement: Missing tools dialog
The system SHALL offer to download the missing or unusable tools in one step, listing each tool with its version, source and approximate download size.

#### Scenario: Accepted
- **WHEN** the user accepts
- **THEN** the listed tools are installed with visible progress, can be cancelled, and downloads are enabled when all tools are usable.

#### Scenario: Declined
- **WHEN** the user declines or closes the dialog
- **THEN** nothing is downloaded, downloads remain blocked and the offer is still accessible.

#### Scenario: Versions unavailable
- **WHEN** GitHub cannot be queried
- **THEN** the dialog explains it and allows retrying or using tools installed by the user.

### Requirement: Managed tools offer
The system SHALL offer the switch from existing copies to app-managed tools once, and keep it available in the tool view.

#### Scenario: Offer declined
- **WHEN** the user declines the offer
- **THEN** no source changes, the offer is not shown again at startup and the switch remains available in the tool view.

#### Scenario: Offer accepted
- **WHEN** the user accepts the offer
- **THEN** the tools, versions, source and approximate download size are shown before anything is downloaded.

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

### Requirement: Startup check setting
The system SHALL let the user turn the check for new versions of the application at startup on or off in the advanced settings. It is on by default and SHALL be saved, cancelled and restored to its default like the other values of that window.

#### Scenario: Turned off
- **WHEN** the user turns off "Look for new versions at startup" and saves
- **THEN** the choice is stored and used from the next start, and "Check for updates" in the About window is still available.

#### Scenario: Missing or invalid value
- **WHEN** the stored preferences do not include a valid value for this choice
- **THEN** it is on, and the other preferences are kept.

### Requirement: Narrator tracks setting
The system SHALL let the user turn "Ignore narrator tracks" on or off in the advanced settings. It is on by default, applies to the videos and to "Audio only", and SHALL be saved, cancelled and restored to its default like the other values of that window.

#### Scenario: Turned off
- **WHEN** the user turns it off and saves
- **THEN** the choice is stored, and the next download accepts narrator tracks.

#### Scenario: Missing or invalid value
- **WHEN** the stored preferences do not include a valid value for this choice, for example because they are from an earlier version
- **THEN** it is on, and the other preferences are kept.

#### Scenario: Subtitles only
- **WHEN** only the subtitles are requested
- **THEN** the choice has no effect.

### Requirement: Folders of each system
The system SHALL keep its preferences, caches and managed tools in the folders that each operating system reserves for each user, and propose the downloads folder of the user as the default destination.

#### Scenario: Windows
- **WHEN** the application runs on Windows
- **THEN** every folder is the one of version 0.5.0, and the existing preferences and tools are used.

#### Scenario: Linux
- **WHEN** the application runs on Linux
- **THEN** it uses the configuration, cache and data folders of the XDG specification, or their defaults if they are not defined or not absolute.

#### Scenario: macOS
- **WHEN** the application runs on macOS
- **THEN** it uses `Library/Application Support` and `Library/Caches` of the user.

#### Scenario: Downloads folder in another language
- **WHEN** there is no saved destination and the Linux desktop has a downloads folder configured, such as `~/Descargas`
- **THEN** that one is proposed.

#### Scenario: Downloads folder not configured
- **WHEN** the configuration of the Linux desktop is missing, is not valid or gives the home folder itself
- **THEN** `Downloads` in the home folder is proposed.

#### Scenario: Earlier preferences outside Windows
- **WHEN** there are no preferences in the folder of the system and an earlier version left them in `~/.config`
- **THEN** they are used and saved in the folder of the system, and the earlier file is not deleted.

### Requirement: Texts of each system
The system SHALL show only texts that apply to the operating system in use.

#### Scenario: Outside Windows
- **WHEN** the application runs on Linux or macOS
- **THEN** no window, message or log line of the application names the Windows system or winget, and no option of winget is shown.

#### Scenario: On Windows
- **WHEN** the application runs on Windows
- **THEN** the origin and the alternatives of a copy installed by winget are shown as before.

### Requirement: Controls of each system
The system SHALL offer the same controls on Windows, Linux and macOS.

#### Scenario: Language list
- **WHEN** the user opens the language list, searches, moves with the wheel or the keyboard, chooses a language or clicks outside
- **THEN** the list works in the same way on the three systems, and the click outside does not press another control.

#### Scenario: Scrolling
- **WHEN** the user moves the wheel or the touchpad over a list
- **THEN** it moves in the direction that the system indicates.

#### Scenario: Dialogs and icon
- **WHEN** a window or dialog opens
- **THEN** it appears over the main one, and the windows have the icon of the application where the system shows it.

#### Scenario: Quit on macOS
- **WHEN** the user chooses Quit in the macOS menu or presses Command+Q
- **THEN** the same happens as when closing the window, including the question if work is active.

#### Scenario: Link without a browser
- **WHEN** the user opens a link and the system cannot open a browser
- **THEN** the address is shown so that the user can copy it.
